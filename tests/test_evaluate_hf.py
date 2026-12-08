from __future__ import annotations

import importlib.util
import sys
from dataclasses import replace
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


evaluation = load_module("evaluate_hf", ROOT / "scripts" / "evaluate_hf.py")


def intent_spec() -> dict:
    return {
        "analysis_type": "rnaseq",
        "dataset_ids": ["DS-1"],
        "organism": "human",
        "design": {},
        "unresolved": [],
        "confidence": {},
    }


def test_parse_json_object_ignores_surrounding_text():
    expected = intent_spec()
    text = f"result:\n{evaluation.json.dumps(expected)}\nfinished"
    assert evaluation.parse_json_object(text) == expected


def test_score_prediction_reports_field_and_exact_results():
    expected = intent_spec()
    predicted = intent_spec()
    predicted["organism"] = "mouse"

    score = evaluation.score_prediction(predicted, expected)

    assert score["schema_valid"] is True
    assert score["exact_match"] is False
    assert score["fields"]["analysis_type"] is True
    assert score["fields"]["organism"] is False


def test_shared_scoring_in_script_and_package_imports():
    from scripts import evaluate_hf, evaluate_mlx

    assert evaluate_hf.score_prediction is evaluate_mlx.score_prediction
    assert evaluation.score_prediction is evaluation._scoring.score_prediction
    assert evaluation.load_jsonl is evaluation._scoring.load_jsonl
    assert evaluation.parse_json_object('{"score": NaN}') is None
    invalid = intent_spec()
    invalid["confidence"] = {"organism": float("inf")}
    assert evaluation.score_prediction(invalid, intent_spec())["schema_valid"] is False


@pytest.mark.parametrize("converted", [False, True])
def test_qpissa_selects_matching_base(tmp_path, converted):
    config = evaluation.load_training_config(ROOT / "configs/hf/qpissa.json", tmp_path)
    raw = config.output_dir / "adapter"
    raw.mkdir(parents=True)
    config.pissa_residual_dir.mkdir(parents=True)
    (config.pissa_residual_dir / "config.json").write_text("{}")
    if converted:
        (config.output_dir / "adapter_standard_lora").mkdir()
    selected = evaluation.adapter_path(config)
    assert evaluation.evaluation_model_path(config, selected) == (
        config.model_id if converted else config.pissa_residual_dir
    )


def test_raw_qpissa_rejects_missing_residual(tmp_path):
    config = evaluation.load_training_config(ROOT / "configs/hf/qpissa.json", tmp_path)
    with pytest.raises(FileNotFoundError, match="residual"):
        evaluation.evaluation_model_path(config, config.output_dir / "adapter")


def test_empty_evaluation_does_not_load_model_or_overwrite_results(
    tmp_path, monkeypatch
):
    config = replace(
        evaluation.load_training_config(ROOT / "configs/hf/qlora.json", tmp_path),
        data_dir=tmp_path / "data",
        output_dir=tmp_path / "output",
    )
    config.data_dir.mkdir()
    (config.data_dir / "test.jsonl").write_text("")
    (config.output_dir / "adapter").mkdir(parents=True)
    results = config.output_dir / "evaluation"
    results.mkdir()
    predictions = results / "test_predictions.jsonl"
    predictions.write_text("previous results")
    monkeypatch.setattr(
        evaluation,
        "parse_args",
        lambda: SimpleNamespace(
            config=tmp_path / "config.json",
            max_new_tokens=256,
        ),
    )
    monkeypatch.setattr(evaluation, "load_training_config", lambda *_: config)
    # Any accidental heavy import fails: validation must finish before imports.
    monkeypatch.setitem(sys.modules, "torch", None)
    with pytest.raises(ValueError, match="no evaluation records"):
        evaluation.main()
    assert predictions.read_text() == "previous results"
