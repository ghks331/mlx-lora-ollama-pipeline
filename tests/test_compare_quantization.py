import json
import sys

import pytest

from scripts.compare_quantization import (
    parse_args,
    parse_model_spec,
    quantization_label,
    render_markdown,
    weights_disk_bytes,
)
from scripts.evaluate_mlx import FIELDS


def test_parse_model_spec_accepts_repo_and_path():
    assert parse_model_spec("small=Qwen/Qwen3-0.6B") == ("small", "Qwen/Qwen3-0.6B")
    assert parse_model_spec(" q2 = artifacts/x ") == ("q2", "artifacts/x")


@pytest.mark.parametrize("spec", ["no-separator", "=model", "label=", "a/b=model"])
def test_parse_model_spec_rejects_invalid(spec):
    with pytest.raises(ValueError):
        parse_model_spec(spec)


def write_config(tmp_path, config):
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")
    return tmp_path


def test_quantization_label_variants(tmp_path):
    assert quantization_label(write_config(tmp_path, {"torch_dtype": "bfloat16"})) == (
        "bfloat16"
    )
    assert quantization_label(
        write_config(tmp_path, {"quantization": {"bits": 2, "group_size": 64}})
    ) == ("2bit/g64")
    mixed = {
        "quantization": {
            "bits": 2,
            "group_size": 64,
            "model.layers.0.mlp.down_proj": {"bits": 6, "group_size": 64},
        }
    }
    assert quantization_label(write_config(tmp_path, mixed)) == "2bit/g64+mixed"


def test_weights_disk_bytes_counts_only_safetensors(tmp_path):
    (tmp_path / "model.safetensors").write_bytes(b"x" * 10)
    (tmp_path / "tokenizer.json").write_bytes(b"x" * 99)
    assert weights_disk_bytes(tmp_path) == 10


def test_render_markdown_reports_counts():
    summary = {
        "label": "q2",
        "quantization": "2bit/g64",
        "total": 4,
        "exact_match_rate": 0.5,
        "schema_valid_rate": 1.0,
        "weights_disk_gb": 1.3,
        "weights_memory_gb": 1.3,
        "peak_memory_gb": 1.6,
        "generation_tokens_per_second": 40.0,
        "average_latency_seconds": 2.0,
        "field_accuracy": {field: 0.75 for field in FIELDS},
    }
    text = render_markdown([summary], "data/test.jsonl")
    assert "| q2 | 2bit/g64 | - | 1.30 | 1.30 | 1.60 | 2/4 | 100% |" in text
    assert "(4건)" in text
    with_adapter = render_markdown(
        [summary | {"adapter": "/x/adapters/mlx_qwen3_4b"}], "data/test.jsonl"
    )
    assert "| q2 | 2bit/g64 | mlx_qwen3_4b | 1.30 |" in with_adapter


def run_parse_args(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["compare_quantization.py", *argv])
    return parse_args()


BASE_ARGV = ["--test-data", "t.jsonl", "--output-dir", "out"]


def test_parse_args_maps_adapters_to_labels(monkeypatch):
    args = run_parse_args(
        monkeypatch,
        ["--model", "a=repo/a", "--model", "b=dir/b", "--adapter", "b=adp", *BASE_ARGV],
    )
    assert args.models == [("a", "repo/a"), ("b", "dir/b")]
    assert args.adapters == {"b": "adp"}


@pytest.mark.parametrize(
    "extra",
    [
        ["--adapter", "missing=adp"],
        ["--adapter", "a=x", "--adapter", "a=y"],
        ["--model", "a=repo/other"],
    ],
)
def test_parse_args_rejects_bad_labels(monkeypatch, extra):
    with pytest.raises(SystemExit):
        run_parse_args(monkeypatch, ["--model", "a=repo/a", *extra, *BASE_ARGV])
