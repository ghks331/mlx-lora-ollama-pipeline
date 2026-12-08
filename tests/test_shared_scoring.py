import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from intent_pipeline.cases import EvalCase  # noqa: E402
from intent_pipeline.contracts import IntentSpec  # noqa: E402
from intent_pipeline.scoring import score_general  # noqa: E402


def test_unordered_lists_accept_reordering_but_not_duplicates():
    expected = IntentSpec(
        analysis_type="rnaseq",
        dataset_ids=["a", "b"],
        organism="human",
        unresolved=["design.control"],
    )
    case = EvalCase(id="1", category="test", request_text="test", expected=expected)
    actual = expected.model_copy(update={"dataset_ids": ["b", "a"]})
    assert score_general(case, actual)["passed"]
    actual = expected.model_copy(
        update={
            "dataset_ids": ["a", "b", "a"],
            "unresolved": ["design.control", "design.control"],
        }
    )
    checks = score_general(case, actual)["checks"]
    assert not checks["dataset_ids"]
    assert not checks["unresolved"]
