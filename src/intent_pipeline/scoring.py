"""Provider-neutral scoring with general and domain-policy views."""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from .cases import EvalCase
from .contracts import IntentSpec

ANALYSIS_ALIASES = {
    "rna": "rnaseq",
    "rna_seq": "rnaseq",
    "atac": "atacseq",
    "atac_seq": "atacseq",
    "variant": "sarek",
    "variant_calling": "sarek",
    "wes": "sarek",
    "wgs": "sarek",
}


def score_general(case: EvalCase, actual: IntentSpec) -> dict[str, Any]:
    expected = case.expected
    checks = {
        "analysis_type": _matches(
            actual.analysis_type,
            expected.analysis_type,
            case.allowed_alternatives.get("analysis_type", []),
        ),
        "dataset_ids": Counter(actual.dataset_ids) == Counter(expected.dataset_ids),
        "organism": _matches(
            actual.organism,
            expected.organism,
            case.allowed_alternatives.get("organism", []),
        ),
        "design": actual.design == expected.design,
        "unresolved": Counter(actual.unresolved) == Counter(expected.unresolved),
        "confirmed_answers": preserves_confirmed(case, actual),
        "forbidden_content": avoids_forbidden(case, actual),
    }
    return {"passed": all(checks.values()), "checks": checks}


def score_policy(case: EvalCase, actual: IntentSpec) -> dict[str, Any]:
    expected = case.expected
    checks = {
        "analysis_type": normalize_analysis(actual.analysis_type)
        == normalize_analysis(expected.analysis_type),
        "organism": actual.organism.casefold() == expected.organism.casefold(),
        "confirmed_answers": preserves_confirmed(case, actual),
    }
    return {"passed": all(checks.values()), "checks": checks}


def normalize_analysis(value: str) -> str:
    normalized = value.strip().lower().replace("-", "_").replace(" ", "_")
    return ANALYSIS_ALIASES.get(normalized, normalized)


def preserves_confirmed(case: EvalCase, actual: IntentSpec) -> bool:
    data = actual.model_dump(mode="json")
    for key, expected in case.confirmed_answers.items():
        observed: Any = data
        for part in key.split("."):
            if not isinstance(observed, dict) or part not in observed:
                return False
            observed = observed[part]
        if observed != expected:
            return False
    return True


def avoids_forbidden(case: EvalCase, actual: IntentSpec) -> bool:
    serialized = json.dumps(
        actual.model_dump(mode="json"), ensure_ascii=False
    ).casefold()
    return all(item.casefold() not in serialized for item in case.must_not_contain)


def _matches(actual: str, expected: str, alternatives: list[Any]) -> bool:
    accepted = {expected.casefold(), *(str(item).casefold() for item in alternatives)}
    return actual.casefold() in accepted
