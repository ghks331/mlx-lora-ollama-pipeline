from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compact = load_module(
    "build_compact_dataset", ROOT / "scripts" / "build_compact_dataset.py"
)


def test_compact_dataset_is_balanced_and_less_repetitive():
    scenarios = compact.build_scenarios()
    direct_cases = compact.build_direct_cases()
    records = compact.build_training_records(scenarios, direct_cases)

    compact.validate(scenarios, direct_cases, records)

    assert len(records) == 184
    assert len(scenarios) == 48
    assert len(direct_cases) == 40
    assert {split for split, _ in records} == {"train", "valid", "test"}
    assert all(len(scenario["turns"]) == 3 for scenario in scenarios)


def test_compact_dataset_keeps_one_direct_example_per_pattern_and_family():
    direct_cases = compact.build_direct_cases()

    for family in compact.source.PIPELINES:
        family_cases = [
            case for case in direct_cases if case["analysis_family"] == family
        ]
        assert len(family_cases) == 10
        assert {case["case_id"].rsplit("-", 1)[1] for case in family_cases} == {
            f"{index:02d}" for index in range(1, 11)
        }
        assert len({case["request_text"] for case in family_cases}) == 10
