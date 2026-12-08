#!/usr/bin/env python3
"""Build a less repetitive training candidate from the sourced v2 dataset.

The v2 dataset is intentionally left untouched. This builder keeps scenario
families that exercise distinct state transitions, removes three overlapping
scenario patterns, and keeps one direct example per decision pattern and
pipeline instead of three surface-level variants.
"""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import build_sourced_dataset as source


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "data" / "source_v3_compact"

# Zero-based scenario patterns retained from v2. Removed patterns overlap with
# analysis ambiguity + dataset replacement (4), organism conflict (6), and
# uploaded-data enrichment (11), which are already covered by other scenarios.
SCENARIO_INDICES = (0, 1, 2, 3, 5, 7, 8, 9, 10, 12, 13, 14)
SCENARIO_SPLITS = {
    **{index: "train" for index in SCENARIO_INDICES[:8]},
    **{index: "valid" for index in SCENARIO_INDICES[8:10]},
    **{index: "test" for index in SCENARIO_INDICES[10:]},
}

# One example for each direct decision pattern. The older dataset generated
# three paraphrases of every pattern for each pipeline.
DIRECT_SPLITS = {
    **{index: "train" for index in range(6)},
    **{index: "valid" for index in range(6, 8)},
    **{index: "test" for index in range(8, 10)},
}


def build_scenarios() -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for scenario in source.build_scenarios():
        scenario_index = int(scenario["scenario_id"].rsplit("-", 1)[1]) - 1
        if scenario_index not in SCENARIO_SPLITS:
            continue
        record = deepcopy(scenario)
        record["split"] = SCENARIO_SPLITS[scenario_index]
        selected.append(record)
    return selected


def build_direct_cases() -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for family_index, family in enumerate(source.PIPELINES):
        for direct_index, split in DIRECT_SPLITS.items():
            record = source.direct_case(family, family_index, direct_index)
            record["split"] = split
            selected.append(record)
    return selected


def build_training_records(
    scenarios: list[dict[str, Any]], direct_cases: list[dict[str, Any]]
) -> list[tuple[str, dict[str, Any]]]:
    records = [
        (scenario["split"], case)
        for scenario in scenarios
        for case in source.expand_scenario(scenario)
    ]
    records.extend(
        (case["split"], {key: value for key, value in case.items() if key != "split"})
        for case in direct_cases
    )
    return records


def validate(
    scenarios: list[dict[str, Any]],
    direct_cases: list[dict[str, Any]],
    records: list[tuple[str, dict[str, Any]]],
) -> None:
    if len(scenarios) != 48:
        raise ValueError(f"expected 48 scenarios, found {len(scenarios)}")
    if len(direct_cases) != 40:
        raise ValueError(f"expected 40 direct cases, found {len(direct_cases)}")
    if len(records) != 184:
        raise ValueError(f"expected 184 records, found {len(records)}")

    counts = {split: 0 for split in source.SPLITS}
    family_counts = {family: 0 for family in source.PIPELINES}
    case_ids: set[str] = set()
    scenario_splits: dict[str, str] = {}
    request_keys: set[tuple[str, str, str]] = set()

    for split, case in records:
        case_id = case["case_id"]
        if case_id in case_ids:
            raise ValueError(f"duplicate case_id: {case_id}")
        case_ids.add(case_id)

        prior_split = scenario_splits.setdefault(case["scenario_id"], split)
        if prior_split != split:
            raise ValueError(f"scenario leakage: {case['scenario_id']}")

        request_key = (
            case["request_text"],
            json.dumps(case["selected_dataset_ids"], sort_keys=True),
            json.dumps(case["confirmed_answers"], sort_keys=True),
        )
        if request_key in request_keys:
            raise ValueError(f"duplicate model input: {case_id}")
        request_keys.add(request_key)

        counts[split] += 1
        family_counts[case["analysis_family"]] += 1

    if counts != {"train": 120, "valid": 32, "test": 32}:
        raise ValueError(f"unexpected split counts: {counts}")
    if set(family_counts.values()) != {46}:
        raise ValueError(f"unbalanced families: {family_counts}")


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(
            json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
            for record in records
        )
    )


def main() -> None:
    scenarios = build_scenarios()
    direct_cases = build_direct_cases()
    records = build_training_records(scenarios, direct_cases)
    validate(scenarios, direct_cases, records)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    write_jsonl(OUTPUT_DIR / "scenarios.jsonl", scenarios)
    write_jsonl(OUTPUT_DIR / "direct_qa.jsonl", direct_cases)
    (OUTPUT_DIR / "sources.json").write_text(
        json.dumps(source.SOURCES, ensure_ascii=False, indent=2) + "\n"
    )
    manifest = {
        "dataset_version": "source-v3-compact",
        "source_objects": 88,
        "training_examples_after_expansion": 184,
        "training_splits_after_expansion": {
            "train": 120,
            "valid": 32,
            "test": 32,
        },
        "formats": {"scenario_objects": 48, "direct_qa_objects": 40},
        "analysis_families": {family: 46 for family in source.PIPELINES},
        "source_count": len(source.SOURCES),
        "selection": {
            "scenario_patterns_retained": list(SCENARIO_INDICES),
            "direct_patterns_retained": list(DIRECT_SPLITS),
            "policy": "retain distinct decision patterns, not surface paraphrases",
        },
        "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "review_status": "requires_domain_review_before_training",
    }
    (OUTPUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )
    print("created source_v3_compact: scenarios=48, direct_qa=40")
    print("training expansion: train=120, valid=32, test=32")
    print("expanded families: rnaseq=46, scrnaseq=46, atacseq=46, sarek=46")


if __name__ == "__main__":
    main()
