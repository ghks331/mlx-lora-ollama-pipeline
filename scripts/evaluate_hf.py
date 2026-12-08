#!/usr/bin/env python3
"""Generate and deterministically score IntentSpec outputs from an HF adapter."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

if __package__:
    from . import evaluate_mlx as _scoring
    from .hf_training_config import (
        TrainingConfig,
        load_training_config,
        require_quantization_backend,
    )
else:
    import evaluate_mlx as _scoring
    from hf_training_config import (
        TrainingConfig,
        load_training_config,
        require_quantization_backend,
    )


ROOT = Path(__file__).resolve().parents[1]
FIELDS = _scoring.FIELDS
load_jsonl = _scoring.load_jsonl
parse_json_object = _scoring.parse_json_object
is_valid_intent_spec = _scoring.is_valid_intent_spec
score_prediction = _scoring.score_prediction
summarize = _scoring.summarize


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--max-new-tokens", type=int, default=256)
    return parser.parse_args()


def adapter_path(config: TrainingConfig) -> Path:
    if config.method == "qpissa":
        converted = config.output_dir / "adapter_standard_lora"
        if converted.is_dir():
            return converted
    return config.output_dir / "adapter"


def evaluation_model_path(config: TrainingConfig, selected_adapter: Path) -> str | Path:
    """Raw PiSSA factors belong to the residual; converted factors use the base."""
    if config.method == "qpissa" and selected_adapter == config.output_dir / "adapter":
        residual = config.pissa_residual_dir
        if residual is None or not (residual / "config.json").is_file():
            raise FileNotFoundError(
                "raw QPiSSA evaluation requires the residual model; "
                "restore it or provide adapter_standard_lora"
            )
        return residual
    return config.model_id


def select_runtime(torch: Any) -> tuple[str, str, Any]:
    if torch.cuda.is_available():
        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        return "cuda", "auto", dtype
    if torch.backends.mps.is_available():
        return "mps", "mps", torch.float16
    return "cpu", "cpu", torch.float32


def main() -> None:
    args = parse_args()
    if args.max_new_tokens <= 0:
        raise ValueError("max_new_tokens must be positive")
    config = load_training_config(args.config, ROOT)
    test_path = config.data_dir / "test.jsonl"
    selected_adapter = adapter_path(config)
    if not test_path.is_file():
        raise FileNotFoundError(f"missing test data: {test_path}")
    if not selected_adapter.is_dir():
        raise FileNotFoundError(f"missing trained adapter: {selected_adapter}")
    model_path = evaluation_model_path(config, selected_adapter)
    test_records = load_jsonl(test_path)
    output_dir = config.output_dir / "evaluation"
    output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = output_dir / "test_summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "status": "running",
                "method": config.method,
                "model_path": str(model_path),
                "adapter": str(selected_adapter),
            },
            indent=2,
        )
        + "\n"
    )

    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    import torch

    backend, device_map, compute_dtype = select_runtime(torch)
    print(f"evaluation backend: {backend}")
    require_quantization_backend(config.method, backend)
    if config.method == "lora" and backend == "cpu":
        raise RuntimeError(
            "standard LoRA evaluation requires CUDA or Apple MPS; "
            "PyTorch did not detect an accelerator, so refusing the CPU fallback."
        )
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    tokenizer_path = (
        selected_adapter
        if (selected_adapter / "tokenizer_config.json").is_file()
        else model_path
    )
    tokenizer = AutoTokenizer.from_pretrained(tokenizer_path)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    model_kwargs = {
        "device_map": device_map,
        "attn_implementation": "sdpa",
        "low_cpu_mem_usage": True,
    }
    if config.method == "lora":
        model_kwargs["dtype"] = compute_dtype
    else:
        quantization_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=compute_dtype,
        )
        model_kwargs["quantization_config"] = quantization_config
    model = AutoModelForCausalLM.from_pretrained(model_path, **model_kwargs)
    model = PeftModel.from_pretrained(model, selected_adapter)
    model.eval()

    predictions_path = output_dir / "test_predictions.jsonl"
    records: list[dict[str, Any]] = []
    with predictions_path.open("w") as output_file:
        for index, record in enumerate(test_records, start=1):
            messages = record["messages"]
            expected = json.loads(messages[-1]["content"])
            prompt_messages = messages[:-1]
            encoded = tokenizer.apply_chat_template(
                prompt_messages,
                tokenize=True,
                add_generation_prompt=True,
                enable_thinking=False,
                return_tensors="pt",
                return_dict=True,
            ).to(model.device)
            input_length = encoded["input_ids"].shape[-1]
            started = time.perf_counter()
            with torch.inference_mode():
                generated = model.generate(
                    **encoded,
                    max_new_tokens=args.max_new_tokens,
                    do_sample=False,
                    pad_token_id=tokenizer.pad_token_id,
                    eos_token_id=tokenizer.eos_token_id,
                )
            raw_output = tokenizer.decode(
                generated[0, input_length:], skip_special_tokens=True
            ).strip()
            # Decode materializes accelerator output on the host before timing ends.
            latency = time.perf_counter() - started
            parsed = parse_json_object(raw_output)
            result = {
                "index": index,
                "user": json.loads(prompt_messages[-1]["content"]),
                "expected": expected,
                "raw_output": raw_output,
                "parsed": parsed,
                "score": score_prediction(parsed, expected),
                "latency_seconds": latency,
            }
            records.append(result)
            output_file.write(json.dumps(result, ensure_ascii=False) + "\n")
            output_file.flush()
            print(
                f"[{index:02d}/{len(test_records)}] "
                f"exact={result['score']['exact_match']} latency={latency:.2f}s"
            )

    summary = summarize(records)
    summary.update(
        {
            "status": "completed",
            "method": config.method,
            "model_id": config.model_id,
            "model_path": str(model_path),
            "adapter": str(selected_adapter),
            "backend": backend,
            "compute_dtype": str(compute_dtype),
        }
    )
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"saved predictions to {predictions_path}")


if __name__ == "__main__":
    main()
