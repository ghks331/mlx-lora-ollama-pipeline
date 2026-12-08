#!/usr/bin/env python3
"""Train standard LoRA or quantized PEFT variants under matched conditions."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path

if __package__:
    from .hf_training_config import (
        TrainingConfig,
        load_training_config,
        require_quantization_backend,
    )
else:
    from hf_training_config import (
        TrainingConfig,
        load_training_config,
        require_quantization_backend,
    )


ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    return parser.parse_args()


def require_training_files(config: TrainingConfig) -> None:
    for split in ("train", "valid", "test"):
        path = config.data_dir / f"{split}.jsonl"
        if not path.is_file():
            raise FileNotFoundError(f"missing prepared dataset: {path}")
    if config.method == "qpissa":
        assert config.pissa_residual_dir is not None
        if not (config.pissa_residual_dir / "pissa_init").is_dir():
            raise FileNotFoundError(
                "QPiSSA decomposition is missing; run scripts/prepare_qpissa.py first"
            )


def main() -> None:
    args = parse_args()
    config = load_training_config(args.config, ROOT)
    require_training_files(config)

    # Let unsupported MPS operations fall back to CPU instead of aborting the run.
    # CUDA runs are unaffected by this environment variable.
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

    import torch

    if torch.cuda.is_available():
        backend = "cuda"
        device_map = "auto"
        use_bf16 = torch.cuda.is_bf16_supported()
        use_fp16 = not use_bf16
        compute_dtype = torch.bfloat16 if use_bf16 else torch.float16
    elif torch.backends.mps.is_available():
        backend = "mps"
        device_map = "mps"
        use_bf16 = False
        use_fp16 = True
        compute_dtype = torch.float16
    else:
        backend = "cpu"
        device_map = "cpu"
        use_bf16 = False
        use_fp16 = False
        compute_dtype = torch.float32
        print("warning: no CUDA or MPS device found; CPU training will be slow")
    print(f"training backend: {backend}")
    require_quantization_backend(config.method, backend)

    if config.method == "lora" and backend == "cpu":
        raise RuntimeError(
            "standard LoRA requires CUDA or Apple MPS in this workflow; "
            "PyTorch did not detect an accelerator, so refusing the very slow "
            "CPU fallback. Use the MLX LoRA script on Apple Silicon or enable "
            "a supported accelerator."
        )

    from datasets import load_dataset
    from peft import (
        LoraConfig,
        PeftModel,
        get_peft_model,
        prepare_model_for_kbit_training,
    )
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        set_seed,
    )
    from trl import SFTConfig, SFTTrainer

    # Trainer seeds too late for the adapter we construct before passing it in.
    set_seed(config.seed)
    model_path: str | Path = config.model_id
    if config.method == "qpissa":
        assert config.pissa_residual_dir is not None
        model_path = config.pissa_residual_dir

    tokenizer = AutoTokenizer.from_pretrained(model_path)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    model_kwargs = {
        "device_map": device_map,
        "attn_implementation": "sdpa",
        "low_cpu_mem_usage": True,
    }
    if config.method == "lora":
        # Standard LoRA deliberately keeps the base model in its original precision.
        # This is the clean comparison point before introducing QLoRA or other
        # quantization-aware methods.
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
    model.config.use_cache = False
    if config.method != "lora":
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)

    if config.method == "qpissa":
        assert config.pissa_residual_dir is not None
        model = PeftModel.from_pretrained(
            model,
            config.pissa_residual_dir,
            subfolder="pissa_init",
            is_trainable=True,
        )
    else:
        options = config.lora_options
        peft_config = LoraConfig(
            r=config.rank,
            lora_alpha=config.alpha,
            lora_dropout=config.dropout,
            target_modules=config.target_modules,
            bias="none",
            task_type="CAUSAL_LM",
            init_lora_weights=options["init_lora_weights"],
            use_rslora=options["use_rslora"],
            use_dora=options["use_dora"],
        )
        model = get_peft_model(model, peft_config)

    model.print_trainable_parameters()
    dataset = load_dataset(
        "json",
        data_files={
            "train": str(config.data_dir / "train.jsonl"),
            "validation": str(config.data_dir / "valid.jsonl"),
        },
    )
    optimizer_steps = math.ceil(
        len(dataset["train"])
        / (config.train_batch_size * config.gradient_accumulation_steps)
    )
    warmup_steps = math.ceil(
        math.ceil(optimizer_steps * config.epochs) * config.warmup_ratio
    )
    training_args = SFTConfig(
        output_dir=str(config.output_dir / "checkpoints"),
        seed=config.seed,
        data_seed=config.seed,
        num_train_epochs=config.epochs,
        learning_rate=config.learning_rate,
        per_device_train_batch_size=config.train_batch_size,
        per_device_eval_batch_size=config.eval_batch_size,
        gradient_accumulation_steps=config.gradient_accumulation_steps,
        max_length=config.max_length,
        warmup_steps=warmup_steps,
        weight_decay=config.weight_decay,
        optim="adamw_torch",
        lr_scheduler_type="cosine",
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        assistant_only_loss=True,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        save_total_limit=1,
        logging_steps=1,
        bf16=use_bf16,
        fp16=use_fp16,
        report_to="none",
    )
    trainer = SFTTrainer(
        model=model,
        args=training_args,
        train_dataset=dataset["train"],
        eval_dataset=dataset["validation"],
        processing_class=tokenizer,
    )
    trainer.train()

    adapter_dir = config.output_dir / "adapter"
    trainer.model.save_pretrained(adapter_dir)
    tokenizer.save_pretrained(adapter_dir)
    if config.method == "qpissa":
        assert config.pissa_residual_dir is not None
        converted_dir = config.output_dir / "adapter_standard_lora"
        trainer.model.save_pretrained(
            converted_dir,
            path_initial_model_for_weight_conversion=(
                str(config.pissa_residual_dir / "pissa_init")
            ),
        )
        tokenizer.save_pretrained(converted_dir)

    run_manifest = {
        "method": config.method,
        "model_id": config.model_id,
        "data_dir": str(config.data_dir),
        "seed": config.seed,
        "rank": config.rank,
        "alpha": config.alpha,
        "dropout": config.dropout,
        "target_modules": config.target_modules,
        "epochs": config.epochs,
        "learning_rate": config.learning_rate,
        "effective_batch_size": (
            config.train_batch_size * config.gradient_accumulation_steps
        ),
        "backend": backend,
        "compute_dtype": str(compute_dtype),
        "best_metric": trainer.state.best_metric,
        "best_checkpoint": trainer.state.best_model_checkpoint,
    }
    config.output_dir.mkdir(parents=True, exist_ok=True)
    (config.output_dir / "run_manifest.json").write_text(
        json.dumps(run_manifest, ensure_ascii=False, indent=2) + "\n"
    )
    print(f"saved {config.method} adapter to {adapter_dir}")


if __name__ == "__main__":
    main()
