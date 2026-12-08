from __future__ import annotations

import importlib.util
import json
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "prepare_data.py"
SPEC = importlib.util.spec_from_file_location("prepare_data", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
prepare_data = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prepare_data)


def test_source_cases_are_valid_and_disjoint():
    seen_ids: set[str] = set()
    seen_requests: set[str] = set()
    for split in prepare_data.SPLITS:
        path = prepare_data.SOURCE_DIR / f"{split}_cases.jsonl"
        for index, case in enumerate(prepare_data.load_jsonl(path), start=1):
            prepare_data.validate_case(case, f"{path}:{index}")
            assert case["case_id"] not in seen_ids
            assert case["request_text"] not in seen_requests
            seen_ids.add(case["case_id"])
            seen_requests.add(case["request_text"])


def test_prepare_builds_mlx_chat_records(tmp_path: Path):
    counts = prepare_data.prepare(output_dir=tmp_path)
    assert counts == {"train": 12, "valid": 4, "test": 4}

    for split, expected_count in counts.items():
        path = tmp_path / f"{split}.jsonl"
        records = [json.loads(line) for line in path.read_text().splitlines()]
        assert len(records) == expected_count
        for record in records:
            assert [message["role"] for message in record["messages"]] == [
                "system",
                "user",
                "assistant",
            ]
            json.loads(record["messages"][1]["content"])
            json.loads(record["messages"][2]["content"])


def test_generated_manifest_tracks_active_prompt(tmp_path: Path):
    prepare_data.prepare(output_dir=tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["prompt_version"] == "intent-v21"
    assert len(manifest["prompt_sha256"]) == 64


def copy_source_cases(source_dir: Path) -> dict[str, list[dict]]:
    source_dir.mkdir()
    cases_by_split = prepare_data.load_cases_by_split(prepare_data.SOURCE_DIR)
    for split, cases in cases_by_split.items():
        write_cases(source_dir / f"{split}_cases.jsonl", cases)
    return cases_by_split


def write_cases(path: Path, cases: list[dict]) -> None:
    path.write_text("".join(json.dumps(case) + "\n" for case in cases))


@pytest.mark.parametrize("invalid_split", ["valid", "test"])
def test_validation_failure_preserves_existing_outputs(
    tmp_path: Path, invalid_split: str
):
    source_dir = tmp_path / "source"
    output_dir = tmp_path / "mlx"
    cases = copy_source_cases(source_dir)
    prepare_data.prepare(source_dir, output_dir)
    before = {path.name: path.read_bytes() for path in output_dir.iterdir()}
    cases["train"][0]["request_text"] += " revised"
    cases[invalid_split][0]["expected"]["confidence"] = {"organism": 1.0}
    for split, records in cases.items():
        write_cases(source_dir / f"{split}_cases.jsonl", records)

    with pytest.raises(ValueError, match="confidence must be an empty object"):
        prepare_data.prepare(source_dir, output_dir)

    assert {path.name: path.read_bytes() for path in output_dir.iterdir()} == before


def test_absent_and_empty_dataset_selection_are_distinct_inputs(tmp_path: Path):
    source_dir = tmp_path / "source"
    cases = copy_source_cases(source_dir)
    legacy = cases["train"][0]
    assert "selected_dataset_ids" not in legacy
    assert legacy["expected"]["dataset_ids"]
    explicit_empty = deepcopy(legacy)
    explicit_empty["case_id"] += "-empty-selection"
    explicit_empty["selected_dataset_ids"] = []
    explicit_empty["expected"]["dataset_ids"] = []
    explicit_empty["expected"]["unresolved"].append("dataset_ids")
    cases["train"].append(explicit_empty)
    write_cases(source_dir / "train_cases.jsonl", cases["train"])

    output_dir = tmp_path / "mlx"
    counts = prepare_data.prepare(source_dir, output_dir)
    assert counts["train"] == 13
    records = prepare_data.load_jsonl(output_dir / "train.jsonl")
    assert "selected_dataset_ids" not in json.loads(
        records[0]["messages"][1]["content"]
    )
    assert (
        json.loads(records[-1]["messages"][1]["content"])["selected_dataset_ids"] == []
    )


def test_duplicate_model_inputs_are_still_rejected(tmp_path: Path):
    source_dir = tmp_path / "source"
    cases = copy_source_cases(source_dir)
    duplicate = deepcopy(cases["train"][0])
    duplicate["case_id"] += "-duplicate"
    cases["train"].append(duplicate)
    write_cases(source_dir / "train_cases.jsonl", cases["train"])

    with pytest.raises(ValueError, match="duplicate request and confirmed answers"):
        prepare_data.prepare(source_dir, tmp_path / "mlx")


def test_canonical_source_cannot_silently_produce_empty_splits(tmp_path: Path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    canonical_dir = ROOT / "data" / "source_v2"
    for name in ("scenarios.jsonl", "direct_qa.jsonl"):
        records = prepare_data.load_jsonl(canonical_dir / name)
        for record in records:
            record["split"] = "train"
        write_cases(source_dir / name, records)

    output_dir = tmp_path / "mlx"
    with pytest.raises(ValueError, match="no cases found for valid split"):
        prepare_data.prepare(source_dir, output_dir)
    assert not output_dir.exists()


@pytest.mark.parametrize(
    "source_name",
    [
        "source",
        "source_v2",
        "source_v3_compact",
        "source_v4_scenarios",
        "source_feedback",
    ],
)
def test_preparation_is_reproducible(tmp_path: Path, source_name: str):
    source_dir = ROOT / "data" / source_name
    first, second = tmp_path / "first", tmp_path / "second"
    assert prepare_data.prepare(source_dir, first) == prepare_data.prepare(
        source_dir, second
    )
    assert {p.name: p.read_bytes() for p in first.iterdir()} == {
        p.name: p.read_bytes() for p in second.iterdir()
    }
