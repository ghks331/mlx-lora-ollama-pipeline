"""State and validation helpers for the generate-validate-repair loop.

The functions in this module intentionally have LangGraph-like node boundaries:
each node receives a state and returns a partial state update.  Keeping the
contract independent from a graph package lets the MLX evaluator run in the
current lightweight environment and makes a later StateGraph migration small.
"""

from __future__ import annotations

import json
import math
from typing import Any

FIELDS = (
    "analysis_type",
    "dataset_ids",
    "organism",
    "design",
    "unresolved",
    "confidence",
)
DIRECT_DESIGN_FIELDS = {
    "condition",
    "control",
    "paired_end",
    "strandedness",
    "samplesheet_ref",
    "resource_profile",
}
PARAM_DESIGN_FIELDS = {
    "assay",
    "biological_replicates",
    "chemistry",
    "expected_cells",
    "reference",
    "variant_mode",
}
ALLOWED_DESIGN_PATHS = {
    *(f"design.{field}" for field in DIRECT_DESIGN_FIELDS),
    *(f"design.params.{field}" for field in PARAM_DESIGN_FIELDS),
}


def validation_errors(value: Any, *, enforce_domain_fields: bool = True) -> list[str]:
    """Return deterministic errors instead of silently repairing model output."""

    if not isinstance(value, dict):
        return ["output is not a JSON object"]
    errors: list[str] = []
    if set(value) != set(FIELDS):
        missing = sorted(set(FIELDS) - set(value))
        extra = sorted(set(value) - set(FIELDS))
        if missing:
            errors.append(f"missing top-level fields: {', '.join(missing)}")
        if extra:
            errors.append(f"unexpected top-level fields: {', '.join(extra)}")
    if not isinstance(value.get("analysis_type"), str):
        errors.append("analysis_type must be a string")
    if not isinstance(value.get("dataset_ids"), list) or not all(
        isinstance(item, str) for item in value.get("dataset_ids", [])
    ):
        errors.append("dataset_ids must be a list of strings")
    if not isinstance(value.get("organism"), str):
        errors.append("organism must be a string")
    if not isinstance(value.get("design"), dict):
        errors.append("design must be an object")
    if not isinstance(value.get("unresolved"), list) or not all(
        isinstance(item, str) for item in value.get("unresolved", [])
    ):
        errors.append("unresolved must be a list of strings")
    if not isinstance(value.get("confidence"), dict):
        errors.append("confidence must be an object")
    elif any(
        isinstance(score, bool)
        or not isinstance(score, (int, float))
        or not math.isfinite(score)
        or not 0 <= score <= 1
        for score in value["confidence"].values()
    ):
        errors.append("confidence values must be finite numbers between 0 and 1")
    design = value.get("design")
    if isinstance(design, dict):
        if "unresolved" in design:
            errors.append("unresolved must be a top-level field, not inside design")
        unknown_direct = sorted(set(design) - DIRECT_DESIGN_FIELDS - {"params"})
        if enforce_domain_fields and unknown_direct:
            errors.append("unknown design fields: " + ", ".join(unknown_direct))
        params = design.get("params", {})
        if not isinstance(params, dict):
            errors.append("design.params must be an object")
        elif isinstance(params, dict):
            unknown_params = sorted(set(params) - PARAM_DESIGN_FIELDS)
            if enforce_domain_fields and unknown_params:
                errors.append(
                    "unknown design.params fields: " + ", ".join(unknown_params)
                )
    if isinstance(value.get("unresolved"), list) and all(
        isinstance(path, str) for path in value["unresolved"]
    ):
        unresolved = value["unresolved"]
        if len(unresolved) != len(set(unresolved)):
            errors.append("unresolved must not contain duplicates")
        if "design" in unresolved:
            errors.append("use a precise design.<field> path, not design")
        for path in unresolved:
            if (
                enforce_domain_fields
                and path.startswith("design.")
                and path not in ALLOWED_DESIGN_PATHS
            ):
                errors.append(f"unknown unresolved path: {path}")
            if path.startswith("design.") and _has_path_value(
                design, path.removeprefix("design.")
            ):
                errors.append(f"resolved field must not remain unresolved: {path}")
    return errors


def _has_path_value(value: Any, dotted_path: str) -> bool:
    for part in dotted_path.split("."):
        if not isinstance(value, dict) or part not in value:
            return False
        value = value[part]
    return value not in (None, "", [], {})


def make_repair_instruction(
    user_payload: dict[str, Any],
    candidate: dict[str, Any] | None,
    errors: list[str],
) -> str:
    """Build a self-critique prompt that preserves the original request."""

    return (
        "검증 단계에서 아래 IntentSpec 출력이 거부되었습니다. 원래 요청을 다시 "
        "해석하고, 오류 목록을 반영해 수정된 JSON 객체 하나만 출력하세요. "
        "원래 요청에 없는 값을 추측하지 마세요. 최상위 키는 정확히 "
        "analysis_type, dataset_ids, organism, design, unresolved, confidence "
        "6개만 사용하세요.\n\n"
        f"원래 입력:\n{json.dumps(user_payload, ensure_ascii=False)}\n\n"
        f"이전 출력:\n{json.dumps(candidate, ensure_ascii=False)}\n\n"
        f"검증 오류:\n{json.dumps(errors, ensure_ascii=False)}\n\n"
        "수정된 JSON:"
    )


def make_feedback_record(
    result: dict[str, Any],
    *,
    review_status: str = "pending",
) -> dict[str, Any]:
    """Create a reviewable record; it is not training data until approved."""

    return {
        "case_index": result["index"],
        "user": result["user"],
        "initial_output": result["attempts"][0]["parsed"],
        "final_output": result["parsed"],
        "validation_errors": result["validation_errors"],
        "attempts": len(result["attempts"]),
        "expected": result.get("expected"),
        "review_status": review_status,
        "corrected_output": None,
        "review_note": "",
    }
