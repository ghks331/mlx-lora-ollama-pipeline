#!/usr/bin/env python3
"""Validate reviewable source cases and build MLX-LM chat JSONL files."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "data" / "source"
OUTPUT_DIR = ROOT / "data" / "mlx"
PROMPT_PATH = ROOT / "prompts" / "intent-v21.txt"
PROMPT_VERSION = "intent-v21"
SPLITS = ("train", "valid", "test")
EXPECTED_KEYS = {
    "analysis_type",
    "dataset_ids",
    "organism",
    "design",
    "unresolved",
    "confidence",
}
CORE_FIELDS = ("analysis_type", "dataset_ids", "organism")
BASE_CASE_KEYS = {
    "case_id",
    "category",
    "request_text",
    "confirmed_answers",
    "expected",
}
SELECTED_DATASET_KEY = {"selected_dataset_ids"}
SOURCE_METADATA_KEYS = {
    "scenario_id",
    "item_format",
    "stage",
    "analysis_family",
    "source_ids",
    "evidence_note",
}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line_number, raw_line in enumerate(path.read_text().splitlines(), start=1):
        if not raw_line.strip():
            continue
        try:
            value = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise TypeError(f"{path}:{line_number}: each line must be an object")
        records.append(value)
    if not records:
        raise ValueError(f"{path}: no cases found")
    return records


def _has_design_value(design: dict[str, Any], dotted_path: str) -> bool:
    value: Any = design
    for part in dotted_path.split("."):
        if not isinstance(value, dict) or part not in value:
            return False
        value = value[part]
    return value not in (None, "", [], {})


def validate_case(case: dict[str, Any], location: str) -> None:
    keys = set(case)
    accepted_keys = (
        BASE_CASE_KEYS,
        BASE_CASE_KEYS | SELECTED_DATASET_KEY,
        BASE_CASE_KEYS | SOURCE_METADATA_KEYS,
        BASE_CASE_KEYS | SOURCE_METADATA_KEYS | SELECTED_DATASET_KEY,
    )
    if keys not in accepted_keys:
        raise ValueError(
            f"{location}: keys must be the base case fields, with either all or none "
            "of the source metadata fields"
        )
    if not all(
        isinstance(case[key], str) and case[key].strip()
        for key in ("case_id", "category", "request_text")
    ):
        raise ValueError(f"{location}: string fields must not be blank")
    if not isinstance(case["confirmed_answers"], dict):
        raise TypeError(f"{location}: confirmed_answers must be an object")
    if "selected_dataset_ids" in case and (
        not isinstance(case["selected_dataset_ids"], list)
        or not all(
            isinstance(value, str) and value for value in case["selected_dataset_ids"]
        )
    ):
        raise ValueError(
            f"{location}: selected_dataset_ids must contain non-empty strings"
        )
    if SOURCE_METADATA_KEYS <= keys:
        for key in (
            "scenario_id",
            "item_format",
            "stage",
            "analysis_family",
            "evidence_note",
        ):
            if not isinstance(case[key], str) or not case[key].strip():
                raise ValueError(f"{location}: {key} must be a non-empty string")
        if not isinstance(case["source_ids"], list) or not all(
            isinstance(value, str) and value for value in case["source_ids"]
        ):
            raise ValueError(f"{location}: source_ids must contain non-empty strings")

    expected = case["expected"]
    if not isinstance(expected, dict) or set(expected) != EXPECTED_KEYS:
        raise ValueError(
            f"{location}: expected must contain exactly {sorted(EXPECTED_KEYS)}"
        )
    if not isinstance(expected["analysis_type"], str):
        raise TypeError(f"{location}: analysis_type must be a string")
    if not isinstance(expected["dataset_ids"], list) or not all(
        isinstance(value, str) and value for value in expected["dataset_ids"]
    ):
        raise ValueError(f"{location}: dataset_ids must contain non-empty strings")
    if not isinstance(expected["organism"], str):
        raise TypeError(f"{location}: organism must be a string")
    if not isinstance(expected["design"], dict):
        raise TypeError(f"{location}: design must be an object")
    if not isinstance(expected["unresolved"], list) or not all(
        isinstance(value, str) and value for value in expected["unresolved"]
    ):
        raise ValueError(f"{location}: unresolved must contain non-empty strings")
    if expected["confidence"] != {}:
        raise ValueError(f"{location}: confidence must be an empty object")
    if "selected_dataset_ids" in case and (
        expected["dataset_ids"] != case["selected_dataset_ids"]
    ):
        raise ValueError(
            f"{location}: expected dataset_ids must equal selected_dataset_ids"
        )

    unresolved = expected["unresolved"]
    if len(unresolved) != len(set(unresolved)):
        raise ValueError(f"{location}: unresolved must not contain duplicates")
    if "design" in unresolved:
        raise ValueError(f"{location}: use a precise design.<key> path")
    for field in CORE_FIELDS:
        has_value = bool(expected[field])
        if (field in unresolved) == has_value:
            raise ValueError(
                f"{location}: {field} must be unresolved exactly when its value is empty"
            )
    for field in unresolved:
        if field.startswith("design.") and _has_design_value(
            expected["design"], field.removeprefix("design.")
        ):
            raise ValueError(
                f"{location}: resolved design path appears in unresolved: {field}"
            )


def build_record(case: dict[str, Any], system_prompt: str) -> dict[str, Any]:
    user_payload = {
        "prompt_version": PROMPT_VERSION,
        "request_text": case["request_text"],
        "confirmed_answers": case["confirmed_answers"],
    }
    if "selected_dataset_ids" in case:
        user_payload["selected_dataset_ids"] = case["selected_dataset_ids"]
    return {
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": json.dumps(
                    user_payload, ensure_ascii=False, separators=(",", ":")
                ),
            },
            {
                "role": "assistant",
                "content": json.dumps(
                    case["expected"], ensure_ascii=False, separators=(",", ":")
                ),
            },
        ]
    }


def load_cases_by_split(source_dir: Path) -> dict[str, list[dict[str, Any]]]:
    scenarios_path = source_dir / "scenarios.jsonl"
    direct_path = source_dir / "direct_qa.jsonl"
    if not scenarios_path.exists() and not direct_path.exists():
        return {
            split: load_jsonl(source_dir / f"{split}_cases.jsonl") for split in SPLITS
        }
    if not scenarios_path.exists() or not direct_path.exists():
        raise ValueError(
            f"{source_dir}: canonical source requires both scenarios.jsonl "
            "and direct_qa.jsonl"
        )

    cases_by_split = {split: [] for split in SPLITS}
    for index, scenario in enumerate(load_jsonl(scenarios_path), start=1):
        location = f"{scenarios_path}:{index}"
        split = scenario.get("split")
        if split not in SPLITS:
            raise ValueError(f"{location}: invalid split")
        turns = scenario.get("turns")
        if not isinstance(turns, list) or not turns:
            raise ValueError(f"{location}: turns must be a non-empty list")
        if scenario.get("final_expected") != turns[-1].get("expected"):
            raise ValueError(f"{location}: final_expected must match the last turn")
        for turn_index, turn in enumerate(turns, start=1):
            if turn.get("turn_index") != turn_index:
                raise ValueError(f"{location}: turns must be sequential")
            case = {
                "case_id": f"{scenario['scenario_id']}-{turn_index}",
                "scenario_id": scenario["scenario_id"],
                "item_format": "scenario",
                "stage": turn["stage"],
                "category": scenario["category"],
                "analysis_family": scenario["analysis_family"],
                "source_ids": scenario["source_ids"],
                "evidence_note": scenario["evidence_note"],
                "request_text": scenario["initial_request"],
                "selected_dataset_ids": turn["selected_dataset_ids"],
                "confirmed_answers": turn["cumulative_confirmed_answers"],
                "expected": turn["expected"],
            }
            cases_by_split[split].append(case)

    for index, source_case in enumerate(load_jsonl(direct_path), start=1):
        location = f"{direct_path}:{index}"
        split = source_case.get("split")
        if split not in SPLITS:
            raise ValueError(f"{location}: invalid split")
        case = {key: value for key, value in source_case.items() if key != "split"}
        cases_by_split[split].append(case)
    return cases_by_split


def prepare(
    source_dir: Path = SOURCE_DIR, output_dir: Path = OUTPUT_DIR
) -> dict[str, int]:
    system_prompt = PROMPT_PATH.read_text().strip()
    if not system_prompt:
        raise ValueError(f"{PROMPT_PATH}: prompt is blank")

    all_case_ids: set[str] = set()
    request_splits: dict[str, str] = {}
    all_examples: set[str] = set()
    counts: dict[str, int] = {}
    serialized_splits: dict[str, str] = {}
    cases_by_split = load_cases_by_split(source_dir)

    for split in SPLITS:
        source_path = source_dir
        cases = cases_by_split[split]
        if not cases:
            raise ValueError(f"{source_dir}: no cases found for {split} split")
        output_records: list[dict[str, Any]] = []
        for index, case in enumerate(cases, start=1):
            location = f"{source_path}:{index}"
            validate_case(case, location)
            if case["case_id"] in all_case_ids:
                raise ValueError(f"{location}: duplicate case_id across splits")
            request_split = request_splits.setdefault(case["request_text"], split)
            if request_split != split:
                raise ValueError(f"{location}: duplicate request_text across splits")
            example_signature = json.dumps(
                [
                    case["request_text"],
                    "selected_dataset_ids" in case,
                    case.get("selected_dataset_ids", []),
                    case["confirmed_answers"],
                ],
                ensure_ascii=False,
                sort_keys=True,
            )
            if example_signature in all_examples:
                raise ValueError(f"{location}: duplicate request and confirmed answers")
            all_case_ids.add(case["case_id"])
            all_examples.add(example_signature)
            output_records.append(build_record(case, system_prompt))

        serialized_splits[split] = "".join(
            json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
            for record in output_records
        )
        counts[split] = len(output_records)

    manifest = {
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": hashlib.sha256(system_prompt.encode()).hexdigest(),
        "counts": counts,
        "note": "Generated files. Review data/source instead of editing data/mlx directly.",
    }
    try:
        manifest_source = source_dir.relative_to(ROOT)
    except ValueError:
        manifest_source = source_dir
    manifest["source_dir"] = str(manifest_source)
    # Validate every split before replacing any existing training artifacts.
    output_dir.mkdir(parents=True, exist_ok=True)
    for split, content in serialized_splits.items():
        (output_dir / f"{split}.jsonl").write_text(content)
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )
    return counts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=SOURCE_DIR,
        help="directory containing train/valid/test_cases.jsonl",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help="directory for generated MLX chat JSONL",
    )
    args = parser.parse_args()
    source_dir = (
        args.source_dir if args.source_dir.is_absolute() else ROOT / args.source_dir
    )
    output_dir = (
        args.output_dir if args.output_dir.is_absolute() else ROOT / args.output_dir
    )
    counts = prepare(source_dir=source_dir, output_dir=output_dir)
    print(f"prepared MLX data: {counts}")


if __name__ == "__main__":
    main()
