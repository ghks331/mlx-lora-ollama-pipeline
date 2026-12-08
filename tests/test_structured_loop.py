from __future__ import annotations

from scripts.evaluate_mlx_graph import run_graph
from scripts.structured_loop import make_repair_instruction, validation_errors


def test_validation_errors_accepts_intent_spec_shape() -> None:
    value = {
        "analysis_type": "rnaseq",
        "dataset_ids": ["ds-1"],
        "organism": "human",
        "design": {},
        "unresolved": [],
        "confidence": {},
    }
    assert validation_errors(value) == []


def test_validation_errors_reports_shape_and_duplicate_errors() -> None:
    value = {
        "analysis_type": "rnaseq",
        "dataset_ids": ["ds-1"],
        "organism": "human",
        "design": {"unresolved": ["design.paired_end"]},
        "unresolved": ["design", "design"],
        "confidence": {},
    }
    errors = validation_errors(value)
    assert "unresolved must not contain duplicates" in errors
    assert "use a precise design.<field> path, not design" in errors


def test_validation_errors_rejects_noncanonical_design_aliases() -> None:
    value = {
        "analysis_type": "atacseq",
        "dataset_ids": ["ds-1"],
        "organism": "human",
        "design": {"read_layout": "single-end"},
        "unresolved": ["design.params.read_layout"],
        "confidence": {},
    }
    errors = validation_errors(value)
    assert "unknown design fields: read_layout" in errors
    assert "unknown unresolved path: design.params.read_layout" in errors


def test_repair_instruction_contains_candidate_and_errors() -> None:
    instruction = make_repair_instruction(
        {"request_text": "human 데이터로 RNA-seq", "confirmed_answers": {}},
        {"analysis_type": "rnaseq"},
        ["missing top-level fields: confidence"],
    )
    assert "human 데이터로 RNA-seq" in instruction
    assert "missing top-level fields" in instruction


class FakeTokenizer:
    def apply_chat_template(self, messages, **_kwargs):
        return messages[-1]["content"]


def test_graph_retries_invalid_output_and_stops_after_valid_output() -> None:
    outputs = iter(
        [
            '{"analysis_type": "rnaseq"}',
            '{"analysis_type":"rnaseq","dataset_ids":[],"organism":"human",'
            '"design":{},"unresolved":[],"confidence":{}}',
        ]
    )
    result = run_graph(
        user_payload={"request_text": "human RNA-seq", "confirmed_answers": {}},
        base_messages=[{"role": "user", "content": "human RNA-seq"}],
        tokenizer=FakeTokenizer(),
        generate_once=lambda _prompt: next(outputs),
        max_retries=2,
    )
    assert len(result["attempts"]) == 2
    assert result["validation_errors"] == []
