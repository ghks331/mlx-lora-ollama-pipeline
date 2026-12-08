import json
import sys
from types import SimpleNamespace

import pytest

from scripts.evaluate_mlx import load_jsonl, parse_json_object, summarize
from scripts.evaluate_mlx_graph import run_graph
from scripts.structured_loop import validation_errors


def intent(**updates):
    return (
        dict(
            analysis_type="rnaseq",
            dataset_ids=[],
            organism="human",
            design={},
            unresolved=[],
            confidence={},
        )
        | updates
    )


@pytest.mark.parametrize("unresolved", [[{}], [[]], [1], [None]])
def test_invalid_unresolved_reports_errors_without_crashing(unresolved):
    assert "unresolved must be a list of strings" in validation_errors(
        intent(unresolved=unresolved)
    )


@pytest.mark.parametrize("score", [True, "0.5", float("nan"), float("inf"), -1, 2])
def test_confidence_rejects_invalid_values(score):
    assert validation_errors(intent(confidence={"organism": score}))


def test_prompt_supported_fields_and_domain_independent_mode():
    assert not validation_errors(intent(design={"samplesheet_ref": "sheet.csv"}))
    candidate = intent(design={"new_field": "value"})
    assert validation_errors(candidate)
    assert not validation_errors(candidate, enforce_domain_fields=False)
    candidate["unresolved"] = ["design.new_field"]
    assert validation_errors(candidate, enforce_domain_fields=False)


def test_null_params_are_rejected():
    assert "design.params must be an object" in validation_errors(
        intent(design={"params": None})
    )


def test_empty_evaluation_fails_before_model_loading(tmp_path):
    path = tmp_path / "empty.jsonl"
    path.write_text("\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no evaluation records"):
        load_jsonl(path)
    with pytest.raises(ValueError, match="empty evaluation"):
        summarize([])


def test_malformed_chat_fails_preflight(tmp_path):
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps({"messages": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="expected user/assistant"):
        load_jsonl(path)


def test_parser_rejects_nonfinite_json():
    assert parse_json_object('{"score": NaN}') is None


def test_repair_messages_alternate_roles_and_retries_are_bounded():
    calls = []

    class Tokenizer:
        def apply_chat_template(self, messages, **kwargs):
            calls.append(messages)
            roles = [message["role"] for message in messages]
            assert roles in (["user"], ["user", "assistant", "user"])
            return "prompt"

    result = run_graph(
        user_payload={},
        base_messages=[{"role": "user", "content": "input"}],
        tokenizer=Tokenizer(),
        generate_once=lambda _: "invalid",
        max_retries=1,
    )
    assert len(result["attempts"]) == len(calls) == 2
    assert result["stop_reason"] == "repeated_invalid_output"
    calls.clear()
    result = run_graph(
        user_payload={},
        base_messages=[{"role": "user", "content": "input"}],
        tokenizer=Tokenizer(),
        generate_once=lambda _: "invalid",
        max_retries=10,
    )
    assert len(result["attempts"]) == 2
    with pytest.raises(ValueError, match="nonnegative"):
        run_graph(
            user_payload={},
            base_messages=[],
            tokenizer=Tokenizer(),
            generate_once=lambda _: "",
            max_retries=-1,
        )


def test_base_evaluation_preserves_partial_results_on_interruption(
    tmp_path, monkeypatch
):
    from scripts import evaluate_mlx

    expected = intent()
    data = tmp_path / "cases.jsonl"
    record = {
        "messages": [
            {"role": "user", "content": '{"request_text": "RNA-seq"}'},
            {"role": "assistant", "content": json.dumps(expected)},
        ]
    }
    data.write_text((json.dumps(record) + "\n") * 2, encoding="utf-8")
    out = tmp_path / "results"
    calls = []

    def load(model, adapter_path):
        assert adapter_path is None
        return object(), SimpleNamespace(apply_chat_template=lambda *a, **k: "prompt")

    def generate(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise KeyboardInterrupt
        return json.dumps(expected)

    monkeypatch.setitem(
        sys.modules, "mlx_lm", SimpleNamespace(load=load, generate=generate)
    )
    monkeypatch.setitem(
        sys.modules,
        "mlx_lm.sample_utils",
        SimpleNamespace(make_sampler=lambda **k: None),
    )
    monkeypatch.setattr(
        evaluate_mlx,
        "parse_args",
        lambda: SimpleNamespace(
            model="test",
            adapter_path=None,
            test_data=data,
            output_dir=out,
            max_tokens=256,
        ),
    )
    with pytest.raises(KeyboardInterrupt):
        evaluate_mlx.main()
    rows = (out / "test_predictions.jsonl").read_text().splitlines()
    assert len(rows) == 1
    assert json.loads(rows[0])["score"]["exact_match"] is True
    assert json.loads((out / "test_summary.json").read_text())["status"] == "running"
