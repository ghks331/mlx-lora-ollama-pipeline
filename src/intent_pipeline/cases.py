"""Evaluation case loading independent of a model provider."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from .contracts import IntentSpec


class EvalCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    category: str = Field(min_length=1)
    request_text: str = Field(min_length=1)
    confirmed_answers: dict[str, JsonValue] = Field(default_factory=dict)
    expected: IntentSpec
    allowed_alternatives: dict[str, list[JsonValue]] = Field(default_factory=dict)
    must_not_contain: list[str] = Field(default_factory=list)
    notes: str = ""


def load_cases(path: Path) -> list[EvalCase]:
    cases: list[EvalCase] = []
    seen: set[str] = set()
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip():
            continue
        try:
            case = EvalCase.model_validate_json(line)
        except Exception as exc:
            raise ValueError(f"{path}:{line_number}: invalid case: {exc}") from exc
        if case.id in seen:
            raise ValueError(f"{path}:{line_number}: duplicate id: {case.id}")
        seen.add(case.id)
        cases.append(case)
    if not cases:
        raise ValueError(f"{path}: no cases")
    return cases


def jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))
