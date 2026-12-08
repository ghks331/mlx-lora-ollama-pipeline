from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = load_module(
    "build_sourced_dataset", ROOT / "scripts" / "build_sourced_dataset.py"
)
prepare_data = load_module("prepare_data_v2", ROOT / "scripts" / "prepare_data.py")


def test_sourced_dataset_is_balanced_and_traceable():
    scenarios = builder.build_scenarios()
    direct_cases = builder.build_direct_cases()
    builder.validate_source(scenarios, direct_cases)
    records = builder.build_training_records(scenarios, direct_cases)
    builder.validate(records)

    assert len(records) == 300
    assert len(scenarios) == 60
    assert len(direct_cases) == 120
    assert sum(case["item_format"] == "scenario" for _, case in records) == 180
    assert sum(case["item_format"] == "direct_qa" for _, case in records) == 120
    assert {source["source_id"] for source in builder.SOURCES}
    assert all(case["source_ids"] for _, case in records)


def test_scenario_families_do_not_cross_splits():
    scenarios = builder.build_scenarios()
    assert len({scenario["scenario_id"] for scenario in scenarios}) == 60
    assert all(len(scenario["turns"]) == 3 for scenario in scenarios)
    assert all(
        scenario["final_expected"] == scenario["turns"][-1]["expected"]
        for scenario in scenarios
    )


def test_source_metadata_is_not_sent_to_model(tmp_path: Path):
    counts = prepare_data.prepare(
        source_dir=ROOT / "data" / "source_v2", output_dir=tmp_path
    )
    assert counts == {"train": 240, "valid": 30, "test": 30}

    first_record = json.loads((tmp_path / "train.jsonl").read_text().splitlines()[0])
    user_payload = json.loads(first_record["messages"][1]["content"])
    assert set(user_payload) == {
        "prompt_version",
        "request_text",
        "selected_dataset_ids",
        "confirmed_answers",
    }
    assert "source_ids" not in user_payload
    assert "analysis_family" not in user_payload


def test_internal_dataset_ids_are_never_written_as_user_text():
    scenarios = builder.build_scenarios()
    direct_cases = builder.build_direct_cases()

    for scenario in scenarios:
        for turn in scenario["turns"]:
            for dataset_id in turn["selected_dataset_ids"]:
                assert dataset_id not in scenario["initial_request"]
                assert dataset_id not in turn["user_message"]
    for case in direct_cases:
        for dataset_id in case["selected_dataset_ids"]:
            assert dataset_id not in case["request_text"]
