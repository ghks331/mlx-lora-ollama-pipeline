"""The shared IntentSpec contract used by Ollama and MLX experiments."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, JsonValue

Confidence = Annotated[float, Field(ge=0, le=1)]


class IntentSpec(BaseModel):
    """A model output at the intent-extraction boundary.

    This file contains the shape of the contract only.  Domain policies such as
    canonical analysis aliases and unresolved consistency are evaluated separately.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    analysis_type: str
    dataset_ids: list[str]
    organism: str
    design: dict[str, JsonValue] = Field(default_factory=dict)
    unresolved: list[str] = Field(default_factory=list)
    confidence: dict[str, Confidence] = Field(default_factory=dict)
