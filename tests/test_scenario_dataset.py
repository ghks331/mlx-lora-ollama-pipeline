from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


builder = load_module(
    "build_scenario_dataset", ROOT / "scripts" / "build_scenario_dataset.py"
)
prepare_data = load_module("prepare_data_v4", ROOT / "scripts" / "prepare_data.py")


def test_scenario_dataset_has_unique_balanced_full_requests():
    records = builder.build_cases()

    builder.validate(records)

    assert len(records) == 96
    assert len({record["request_text"] for record in records}) == 96
    assert {
        split: sum(r["split"] == split for r in records) for split in builder.SPLITS
    } == {
        "train": 72,
        "valid": 12,
        "test": 12,
    }
    assert {
        family: sum(r["analysis_family"] == family for r in records)
        for family in builder.FAMILY_SOURCES
    } == {"rnaseq": 24, "scrnaseq": 24, "atacseq": 24, "sarek": 24}


def test_scenario_dataset_does_not_expose_internal_dataset_ids():
    for record in builder.build_cases():
        for dataset_id in record["selected_dataset_ids"]:
            assert dataset_id not in record["request_text"]


def test_scenario_dataset_prepares_one_chat_record_per_source_case(tmp_path: Path):
    counts = prepare_data.prepare(
        source_dir=ROOT / "data" / "source_v4_scenarios", output_dir=tmp_path
    )

    assert counts == {"train": 72, "valid": 12, "test": 12}
    records = [
        json.loads(line) for line in (tmp_path / "train.jsonl").read_text().splitlines()
    ]
    assert len(records) == 72
    assert all(
        [message["role"] for message in record["messages"]]
        == [
            "system",
            "user",
            "assistant",
        ]
        for record in records
    )
