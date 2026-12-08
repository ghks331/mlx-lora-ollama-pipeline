from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


training_config = load_module(
    "hf_training_config", ROOT / "scripts" / "hf_training_config.py"
)


def load(method: str):
    return training_config.load_training_config(
        ROOT / "configs" / "hf" / f"{method}.json", ROOT
    )


def test_method_specific_lora_options():
    assert load("lora").lora_options == {
        "init_lora_weights": True,
        "use_rslora": False,
        "use_dora": False,
    }
    assert load("qlora").lora_options == {
        "init_lora_weights": True,
        "use_rslora": False,
        "use_dora": False,
    }
    assert load("rslora").lora_options["use_rslora"] is True
    assert load("qdora").lora_options["use_dora"] is True
    assert load("qpissa").lora_options["init_lora_weights"] == "pissa_niter_16"


def test_comparison_configs_keep_shared_training_conditions_equal():
    # Standard LoRA is intentionally a separate 4B experiment. The quantized
    # adapter comparison remains matched on the original 0.6B base model.
    configs = [load(method) for method in ("qlora", "rslora", "qdora", "qpissa")]
    shared_fields = (
        "model_id",
        "data_dir",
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
    )
    for field in shared_fields:
        assert len({getattr(config, field) for config in configs}) == 1


def test_standard_lora_uses_the_larger_base_model():
    assert load("lora").model_id == "Qwen/Qwen3-4B"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("rank", True),
        ("alpha", 1.5),
        ("train_batch_size", 0),
        ("eval_batch_size", -1),
        ("gradient_accumulation_steps", 0),
        ("max_length", "2048"),
        ("seed", -1),
        ("dropout", float("nan")),
        ("epochs", float("inf")),
        ("learning_rate", True),
        ("warmup_ratio", 1.1),
        ("weight_decay", -0.1),
        ("model_id", " "),
        ("data_dir", []),
        ("output_dir", None),
        ("target_modules", []),
        ("target_modules", ["q_proj", None]),
        ("pissa_residual_dir", 123),
    ],
)
def test_invalid_config_fails_before_model_loading(tmp_path, field, value):
    payload = json.loads((ROOT / "configs/hf/qlora.json").read_text())
    payload[field] = value
    path = tmp_path / "config.json"
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match=field):
        training_config.load_training_config(path, tmp_path)


def test_config_accepts_zero_warmup_and_explicit_targets(tmp_path):
    payload = json.loads((ROOT / "configs/hf/qlora.json").read_text())
    payload.update(warmup_ratio=0, target_modules=["q_proj", "v_proj"])
    path = tmp_path / "config.json"
    path.write_text(json.dumps(payload))
    config = training_config.load_training_config(path, tmp_path)
    assert config.warmup_ratio == 0
    assert config.target_modules == ["q_proj", "v_proj"]


@pytest.mark.parametrize("supported", [set(), {"cpu", "cuda"}, {"mps"}])
def test_mps_quantization_support_check(monkeypatch, supported):
    monkeypatch.setitem(
        sys.modules,
        "bitsandbytes",
        SimpleNamespace(
            supported_torch_devices=supported,
        ),
    )
    if "mps" in supported:
        training_config.require_quantization_backend("qlora", "mps")
    else:
        with pytest.raises(RuntimeError, match="MLX"):
            training_config.require_quantization_backend("qlora", "mps")


def test_nonquantized_mps_does_not_require_bitsandbytes(monkeypatch):
    monkeypatch.setitem(sys.modules, "bitsandbytes", None)
    training_config.require_quantization_backend("lora", "mps")
    with pytest.raises(RuntimeError, match="MLX"):
        training_config.require_quantization_backend("qpissa", "mps")
