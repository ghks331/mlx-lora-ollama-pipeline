#!/usr/bin/env python3
"""Create the full-precision PiSSA decomposition required before QPiSSA."""

from __future__ import annotations

import argparse
from pathlib import Path

if __package__:
    from .hf_training_config import load_training_config
else:
    from hf_training_config import load_training_config


ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        type=Path,
        default=ROOT / "configs" / "hf" / "qpissa.json",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_training_config(args.config, ROOT)
    if config.method != "qpissa" or config.pissa_residual_dir is None:
        raise ValueError("prepare_qpissa.py requires a qpissa config")

    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer, set_seed

    output_dir = config.pissa_residual_dir
    initial_adapter_dir = output_dir / "pissa_init"
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(
            f"{output_dir} is not empty; remove or choose another directory"
        )

    # Fast PiSSA uses randomized SVD, so seed before creating the adapter.
    set_seed(config.seed)
    tokenizer = AutoTokenizer.from_pretrained(config.model_id)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token

    if torch.cuda.is_available():
        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        device_map = "auto"
        backend = "cuda"
    else:
        # PiSSA initialization performs an SVD. CPU float32 is the portable path
        # when CUDA is absent; the resulting residual is trained on MPS later.
        dtype = torch.float32
        device_map = "cpu"
        backend = "cpu"
    print(f"QPiSSA decomposition backend: {backend}")

    model = AutoModelForCausalLM.from_pretrained(
        config.model_id,
        dtype=dtype,
        device_map=device_map,
        attn_implementation="sdpa",
        low_cpu_mem_usage=True,
    )
    peft_config = LoraConfig(
        r=config.rank,
        lora_alpha=config.alpha,
        lora_dropout=config.dropout,
        target_modules=config.target_modules,
        bias="none",
        task_type="CAUSAL_LM",
        init_lora_weights=config.lora_options["init_lora_weights"],
    )
    model = get_peft_model(model, peft_config)

    # Save the untouched PiSSA factors for later conversion to a standard LoRA.
    model.peft_config["default"].init_lora_weights = True
    model.save_pretrained(initial_adapter_dir)

    # unload() leaves the residual W - BA as the new frozen base model.
    residual_model = model.unload()
    residual_model.save_pretrained(output_dir)
    tokenizer.save_pretrained(output_dir)
    print(f"saved QPiSSA residual model to {output_dir}")


if __name__ == "__main__":
    main()
