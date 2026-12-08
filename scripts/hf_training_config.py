"""Configuration validation shared by the Hugging Face training scripts."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any


METHODS = ("lora", "qlora", "rslora", "qdora", "qpissa")


def require_quantization_backend(method: str, backend: str) -> None:
    """Reject unsupported MPS wheels before any tokenizer/model downloads."""
    if method == "lora" or backend != "mps":
        return
    message = (
        "This bitsandbytes installation does not support MPS NF4. "
        "Use the MLX workflow (scripts/train.sh), or a supported CUDA environment."
    )
    try:
        import bitsandbytes
    except (ImportError, OSError, RuntimeError) as error:
        raise RuntimeError(message) from error
    if "mps" not in getattr(bitsandbytes, "supported_torch_devices", set()):
        raise RuntimeError(message)


@dataclass(frozen=True)
class TrainingConfig:
    method: str
    model_id: str
    data_dir: Path
    output_dir: Path
    seed: int
    rank: int
    alpha: int
    dropout: float
    target_modules: str | list[str]
    epochs: float
    learning_rate: float
    train_batch_size: int
    eval_batch_size: int
    gradient_accumulation_steps: int
    max_length: int
    warmup_ratio: float
    weight_decay: float
    pissa_residual_dir: Path | None

    @property
    def lora_options(self) -> dict[str, Any]:
        """Return only the method-dependent PEFT options."""
        return {
            "init_lora_weights": "pissa_niter_16" if self.method == "qpissa" else True,
            "use_rslora": self.method == "rslora",
            "use_dora": self.method == "qdora",
        }


def _project_path(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def load_training_config(path: Path, root: Path) -> TrainingConfig:
    payload = json.loads(path.read_text())
    if not isinstance(payload, dict):
        raise ValueError("training config must be a JSON object")
    required = {
        "method",
        "model_id",
        "data_dir",
        "output_dir",
        "seed",
        "rank",
        "alpha",
        "dropout",
        "target_modules",
        "epochs",
        "learning_rate",
        "train_batch_size",
        "eval_batch_size",
        "gradient_accumulation_steps",
        "max_length",
        "warmup_ratio",
        "weight_decay",
        "pissa_residual_dir",
    }
    if set(payload) != required:
        missing = sorted(required - set(payload))
        extra = sorted(set(payload) - required)
        raise ValueError(f"invalid config keys; missing={missing}, extra={extra}")
    if payload["method"] not in METHODS:
        raise ValueError(f"method must be one of {METHODS}")
    for field in (
        "rank",
        "alpha",
        "train_batch_size",
        "eval_batch_size",
        "gradient_accumulation_steps",
        "max_length",
    ):
        if type(payload[field]) is not int or payload[field] <= 0:
            raise ValueError(f"{field} must be a positive integer")
    if type(payload["seed"]) is not int or payload["seed"] < 0:
        raise ValueError("seed must be a nonnegative integer")
    for field in (
        "dropout",
        "epochs",
        "learning_rate",
        "warmup_ratio",
        "weight_decay",
    ):
        if type(payload[field]) not in (int, float) or not math.isfinite(
            payload[field]
        ):
            raise ValueError(f"{field} must be a finite number")
    if not 0 <= payload["dropout"] < 1:
        raise ValueError("dropout must be in [0, 1)")
    if payload["epochs"] <= 0 or payload["learning_rate"] <= 0:
        raise ValueError("epochs and learning_rate must be positive")
    if not 0 <= payload["warmup_ratio"] <= 1:
        raise ValueError("warmup_ratio must be in [0, 1]")
    if payload["weight_decay"] < 0:
        raise ValueError("weight_decay must be nonnegative")
    for field in ("model_id", "data_dir", "output_dir"):
        if not isinstance(payload[field], str) or not payload[field].strip():
            raise ValueError(f"{field} must be a nonempty string")
    targets = payload["target_modules"]
    if not (
        isinstance(targets, str)
        and targets.strip()
        or isinstance(targets, list)
        and targets
        and all(isinstance(item, str) and item.strip() for item in targets)
    ):
        raise ValueError("target_modules must be a nonempty string or list of strings")
    residual = payload["pissa_residual_dir"]
    if residual is not None and (not isinstance(residual, str) or not residual.strip()):
        raise ValueError("pissa_residual_dir must be null or a nonempty string")
    if payload["method"] == "qpissa" and not payload["pissa_residual_dir"]:
        raise ValueError("qpissa requires pissa_residual_dir")
    if payload["method"] != "qpissa" and payload["pissa_residual_dir"] is not None:
        raise ValueError("pissa_residual_dir is only valid for qpissa")

    return TrainingConfig(
        method=payload["method"],
        model_id=payload["model_id"],
        data_dir=_project_path(root, payload["data_dir"]),
        output_dir=_project_path(root, payload["output_dir"]),
        seed=payload["seed"],
        rank=payload["rank"],
        alpha=payload["alpha"],
        dropout=payload["dropout"],
        target_modules=payload["target_modules"],
        epochs=payload["epochs"],
        learning_rate=payload["learning_rate"],
        train_batch_size=payload["train_batch_size"],
        eval_batch_size=payload["eval_batch_size"],
        gradient_accumulation_steps=payload["gradient_accumulation_steps"],
        max_length=payload["max_length"],
        warmup_ratio=payload["warmup_ratio"],
        weight_decay=payload["weight_decay"],
        pissa_residual_dir=_project_path(root, residual) if residual else None,
    )
