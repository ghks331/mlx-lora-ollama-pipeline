#!/usr/bin/env python3
"""Build a source-traceable 300-case IntentSpec dataset.

The scientific dimensions used in the requests come from the source registry below.
The expected IntentSpec is derived only from facts written in each request or its
confirmed answers; citations are review metadata and are never shown to the model.
"""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "data" / "source_v2"
SPLITS = ("train", "valid", "test")

SOURCES = [
    {
        "source_id": "RNASEQ_NFCORE_USAGE",
        "analysis_family": "rnaseq",
        "kind": "official_documentation",
        "title": "nf-core/rnaseq: Usage",
        "url": "https://nf-co.re/rnaseq/latest/docs/usage/",
        "supports": [
            "samplesheet fields",
            "single-end versus paired-end input",
            "library strandedness",
            "reference FASTA and annotation inputs",
        ],
    },
    {
        "source_id": "RNASEQ_CONESA_2016",
        "analysis_family": "rnaseq",
        "kind": "peer_reviewed_paper",
        "title": "A survey of best practices for RNA-seq data analysis",
        "doi": "10.1186/s13059-016-0881-8",
        "url": "https://doi.org/10.1186/s13059-016-0881-8",
        "supports": [
            "experimental design and replication",
            "read layout and stranded protocols",
            "reference genome or transcriptome choices",
        ],
    },
    {
        "source_id": "RNASEQ_LOVE_2014",
        "analysis_family": "rnaseq",
        "kind": "peer_reviewed_paper",
        "title": "Moderated estimation of fold change and dispersion for RNA-seq data with DESeq2",
        "doi": "10.1186/s13059-014-0550-8",
        "url": "https://doi.org/10.1186/s13059-014-0550-8",
        "supports": ["condition and contrast information for differential expression"],
    },
    {
        "source_id": "SCRNASEQ_NFCORE_USAGE",
        "analysis_family": "scrnaseq",
        "kind": "official_documentation",
        "title": "nf-core/scrnaseq: Usage",
        "url": "https://nf-co.re/scrnaseq/latest/docs/usage/",
        "supports": [
            "samplesheet fields",
            "10x, Drop-seq, and Smart-seq protocol selection",
            "expected cell count",
            "reference genome inputs",
        ],
    },
    {
        "source_id": "SCRNASEQ_LUECKEN_2019",
        "analysis_family": "scrnaseq",
        "kind": "peer_reviewed_paper",
        "title": "Current best practices in single-cell RNA-seq analysis: a tutorial",
        "doi": "10.15252/msb.20188746",
        "url": "https://doi.org/10.15252/msb.20188746",
        "supports": [
            "quality control, normalization, batch correction, and downstream analysis"
        ],
    },
    {
        "source_id": "SCRNASEQ_TUNG_2017",
        "analysis_family": "scrnaseq",
        "kind": "peer_reviewed_paper",
        "title": "Batch effects and the effective design of single-cell gene expression studies",
        "doi": "10.1038/srep39921",
        "url": "https://doi.org/10.1038/srep39921",
        "supports": ["batch-aware and non-confounded experimental design"],
    },
    {
        "source_id": "ATACSEQ_NFCORE_USAGE",
        "analysis_family": "atacseq",
        "kind": "official_documentation",
        "title": "nf-core/atacseq: Usage",
        "url": "https://nf-co.re/atacseq/docs/usage/",
        "supports": [
            "samplesheet fields",
            "replicate and control relationships",
            "single-end versus paired-end input",
            "reference FASTA and annotation inputs",
        ],
    },
    {
        "source_id": "ATACSEQ_ENCODE_STANDARDS",
        "analysis_family": "atacseq",
        "kind": "consortium_standard",
        "title": "ENCODE ATAC-seq Data Standards and Processing Pipeline",
        "url": "https://www.encodeproject.org/atac-seq/",
        "supports": [
            "biological replicates, library metadata, and reference alignment"
        ],
    },
    {
        "source_id": "ATACSEQ_BUENROSTRO_2013",
        "analysis_family": "atacseq",
        "kind": "peer_reviewed_paper",
        "title": "Transposition of native chromatin for fast and sensitive epigenomic profiling",
        "doi": "10.1038/nmeth.2688",
        "url": "https://doi.org/10.1038/nmeth.2688",
        "supports": ["ATAC-seq as an assay of accessible chromatin"],
    },
    {
        "source_id": "ATACSEQ_YAN_2020",
        "analysis_family": "atacseq",
        "kind": "peer_reviewed_paper",
        "title": "From reads to insight: a hitchhiker's guide to ATAC-seq data analysis",
        "doi": "10.1186/s13059-020-1929-3",
        "url": "https://doi.org/10.1186/s13059-020-1929-3",
        "supports": ["ATAC-seq quality control, alignment, and peak calling"],
    },
    {
        "source_id": "SAREK_NFCORE_USAGE",
        "analysis_family": "sarek",
        "kind": "official_documentation",
        "title": "nf-core/sarek: Usage",
        "url": "https://nf-co.re/sarek/latest/docs/usage/",
        "supports": [
            "WGS, WES, and targeted sequencing inputs",
            "patient, sample, lane, and tumor-normal status",
            "reference genome and samplesheet inputs",
        ],
    },
    {
        "source_id": "SAREK_NYSTEDT_2020",
        "analysis_family": "sarek",
        "kind": "peer_reviewed_paper",
        "title": "Sarek: A portable workflow for whole-genome sequencing analysis of germline and somatic variants",
        "doi": "10.12688/f1000research.16665.2",
        "url": "https://doi.org/10.12688/f1000research.16665.2",
        "supports": ["germline and somatic variant workflow scenarios"],
    },
    {
        "source_id": "SAREK_GATK_2013",
        "analysis_family": "sarek",
        "kind": "peer_reviewed_protocol",
        "title": "From FastQ data to high confidence variant calls: the GATK best practices pipeline",
        "doi": "10.1002/0471250953.bi1110s43",
        "url": "https://doi.org/10.1002/0471250953.bi1110s43",
        "supports": ["reference-based preprocessing and germline variant discovery"],
    },
    {
        "source_id": "SAREK_MUTECT2_2019",
        "analysis_family": "sarek",
        "kind": "primary_preprint",
        "title": "Calling Somatic SNVs and Indels with Mutect2",
        "doi": "10.1101/861054",
        "url": "https://doi.org/10.1101/861054",
        "supports": ["somatic SNV and indel calling, including tumor-normal contexts"],
    },
]

PIPELINES: dict[str, dict[str, Any]] = {
    "rnaseq": {
        "terms": ("bulk RNA-seq", "RNA sequencing", "transcriptome analysis"),
        "other": "ATAC-seq",
        "technical_path": "design.strandedness",
        "technical_values": ("forward", "reverse"),
        "technical_text": "strandedness",
        "sources": ["RNASEQ_NFCORE_USAGE", "RNASEQ_CONESA_2016"],
        "design_source": "RNASEQ_LOVE_2014",
        "special": ("biological replicates", 3),
    },
    "scrnaseq": {
        "terms": ("single-cell RNA-seq", "single-cell transcriptomics", "scRNA-seq"),
        "other": "bulk RNA-seq",
        "technical_path": "design.params.chemistry",
        "technical_values": ("10x Chromium v3", "Smart-seq2"),
        "technical_text": "library chemistry",
        "sources": ["SCRNASEQ_NFCORE_USAGE", "SCRNASEQ_LUECKEN_2019"],
        "design_source": "SCRNASEQ_TUNG_2017",
        "special": ("expected cells", 6000),
    },
    "atacseq": {
        "terms": ("ATAC-seq", "chromatin accessibility sequencing", "ATAC sequencing"),
        "other": "RNA-seq",
        "technical_path": "design.paired_end",
        "technical_values": (True, False),
        "technical_text": "read layout",
        "sources": ["ATACSEQ_NFCORE_USAGE", "ATACSEQ_ENCODE_STANDARDS"],
        "design_source": "ATACSEQ_YAN_2020",
        "special": ("biological replicates", 2),
    },
    "sarek": {
        "terms": ("WGS variant calling", "WES variant analysis", "DNA variant calling"),
        "other": "RNA-seq",
        "technical_path": "design.params.assay",
        "technical_values": ("WGS", "WES"),
        "technical_text": "sequencing assay",
        "sources": ["SAREK_NFCORE_USAGE", "SAREK_NYSTEDT_2020"],
        "design_source": "SAREK_GATK_2013",
        "special": ("variant mode", "tumor-normal"),
    },
}

ORGANISMS = ("human", "mouse", "zebrafish", "arabidopsis")
DATASET_STEMS = (
    "QZ",
    "LM",
    "NX",
    "BK",
    "RV",
    "TD",
    "HP",
    "WG",
    "CY",
    "FA",
    "JU",
    "EK",
    "OS",
    "VI",
    "MP",
)


def empty_expected() -> dict[str, Any]:
    return {
        "analysis_type": "",
        "dataset_ids": [],
        "organism": "",
        "design": {},
        "unresolved": [],
        "confidence": {},
    }


def set_path(target: dict[str, Any], dotted_path: str, value: Any) -> None:
    parts = dotted_path.split(".")
    cursor = target
    for part in parts[:-1]:
        cursor = cursor.setdefault(part, {})
    cursor[parts[-1]] = value


def get_path(target: dict[str, Any], dotted_path: str) -> Any:
    cursor: Any = target
    for part in dotted_path.split("."):
        if not isinstance(cursor, dict) or part not in cursor:
            return None
        cursor = cursor[part]
    return cursor


def apply_confirmed(base: dict[str, Any], confirmed: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(base)

    def merge(target: dict[str, Any], update: dict[str, Any]) -> None:
        for key, value in update.items():
            if isinstance(value, dict) and isinstance(target.get(key), dict):
                merge(target[key], value)
            else:
                target[key] = deepcopy(value)

    merge(result, confirmed)
    unresolved = []
    for path in result["unresolved"]:
        if get_path(result, path) in (None, "", [], {}):
            unresolved.append(path)
    for field in ("analysis_type", "dataset_ids", "organism"):
        if result[field] in ("", []):
            if field not in unresolved:
                unresolved.append(field)
        elif field in unresolved:
            unresolved.remove(field)
    result["unresolved"] = unresolved
    result["confidence"] = {}
    return result


def apply_selected_datasets(
    base: dict[str, Any],
    confirmed: dict[str, Any],
    selected_dataset_ids: list[str],
) -> dict[str, Any]:
    result = apply_confirmed(base, confirmed)
    result["dataset_ids"] = [*selected_dataset_ids]
    result["unresolved"] = [
        path for path in result["unresolved"] if path != "dataset_ids"
    ]
    if not selected_dataset_ids:
        result["unresolved"].append("dataset_ids")
    return result


def source_note(family: str, topic: str) -> str:
    notes = {
        "rnaseq": "RNA-seq requests vary by library layout, strandedness, reference, samplesheet, and experimental contrast.",
        "scrnaseq": "Single-cell requests vary by capture chemistry, expected cells, reference, samplesheet, and batch design.",
        "atacseq": "ATAC-seq requests vary by read layout, reference, replicates, controls, and peak-calling intent.",
        "sarek": "Variant requests vary by WGS/WES assay, reference, intervals, patient status, and tumor-normal pairing.",
    }
    return f"{notes[family]} This case exercises {topic}."


def split_for_scenario(family_index: int, scenario_index: int) -> str:
    if scenario_index < 12:
        return "train"
    if (family_index + scenario_index) % 2 == 0:
        return "valid"
    return "test"


def split_for_direct(family_index: int, direct_index: int) -> str:
    if direct_index < 24:
        return "train"
    remaining = direct_index - 24
    valid_count = 4 if family_index % 2 == 0 else 2
    return "valid" if remaining < valid_count else "test"


def make_case(
    *,
    case_id: str,
    scenario_id: str,
    item_format: str,
    stage: str,
    category: str,
    family: str,
    source_ids: list[str],
    evidence_note: str,
    request_text: str,
    selected_dataset_ids: list[str],
    confirmed_answers: dict[str, Any],
    expected: dict[str, Any],
) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "scenario_id": scenario_id,
        "item_format": item_format,
        "stage": stage,
        "category": category,
        "analysis_family": family,
        "source_ids": source_ids,
        "evidence_note": evidence_note,
        "request_text": request_text,
        "selected_dataset_ids": selected_dataset_ids,
        "confirmed_answers": confirmed_answers,
        "expected": expected,
    }


def scenario_spec(
    family: str, family_index: int, index: int
) -> tuple[
    str,
    dict[str, Any],
    list[dict[str, Any]],
    list[list[str]],
    str,
]:
    cfg = PIPELINES[family]
    dataset = f"{DATASET_STEMS[index]}-{family_index + 1}{index + 11:02d}"
    alternate = f"{DATASET_STEMS[(index + 4) % 15]}-{family_index + 6}{index + 31:02d}"
    organism = ORGANISMS[(family_index + index) % len(ORGANISMS)]
    other_organism = ORGANISMS[(family_index + index + 1) % len(ORGANISMS)]
    term = cfg["terms"][index % 3]
    tech_path = cfg["technical_path"]
    tech_one, tech_two = cfg["technical_values"]
    reference = {
        "human": "GRCh38",
        "mouse": "GRCm39",
        "zebrafish": "GRCz11",
        "arabidopsis": "TAIR10",
    }[organism]
    base = empty_expected()
    base.update({"analysis_type": family, "dataset_ids": [], "organism": organism})
    category = "progressive_clarification"
    selections = [[dataset], [dataset], [dataset]]

    if index == 0:
        request = f"선택한 {organism} 데이터로 {term} 분석을 하려는데 {cfg['technical_text']}와 reference는 아직 확인 전이야."
        base["unresolved"] = [tech_path, "design.params.reference"]
        confirmations = [
            {},
            path_dict(tech_path, tech_one),
            merge_dicts(
                path_dict(tech_path, tech_one),
                path_dict("design.params.reference", reference),
            ),
        ]
    elif index == 1:
        request = (
            f"{organism} {term} 분석을 하려고 하지만 데이터는 아직 선택하지 않았어."
        )
        confirmations = [{}, {}, {}]
        selections = [[], [alternate], [dataset]]
    elif index == 2:
        request = f"선택한 데이터의 생물 종이 {organism}, {other_organism}으로 서로 다르게 기록돼 있어. {term} 분석을 진행할 거야."
        base["organism"] = ""
        base["unresolved"] = ["organism"]
        confirmations = [{}, {"organism": organism}, {"organism": other_organism}]
    elif index == 3:
        request = f"선택한 {organism} 데이터에 대해 {term} 또는 {cfg['other']} 중 하나를 하려는데 아직 결정하지 않았어."
        base["analysis_type"] = ""
        base["unresolved"] = ["analysis_type"]
        confirmations = [
            {},
            {"analysis_type": family},
            merge_dicts({"analysis_type": family}, path_dict(tech_path, tech_one)),
        ]
    elif index == 4:
        request = f"처음에는 {cfg['other']}를 생각했지만 선택한 {organism} 데이터에 최종적으로 적용할 분석은 아직 확정 전이야."
        base["analysis_type"] = ""
        base["unresolved"] = ["analysis_type"]
        confirmations = [{}, {"analysis_type": family}, {"analysis_type": family}]
        selections = [[dataset], [dataset], [alternate]]
    elif index == 5:
        request = f"현재 선택한 {organism} 데이터로 {term} 분석을 해줘. 필요하면 선택한 데이터를 바꿀게."
        confirmations = [
            {},
            {},
            path_dict(tech_path, tech_one),
        ]
        selections = [[dataset], [alternate], [alternate]]
    elif index == 6:
        request = f"선택한 데이터는 {organism}으로 표시돼 있지만 종 정보는 재확인 중이야. {term} 분석으로 처리할 거야."
        base["organism"] = ""
        base["unresolved"] = ["organism"]
        confirmations = [{}, {"organism": other_organism}, {"organism": organism}]
    elif index == 7:
        request = f"선택한 두 개의 {organism} 데이터를 함께 {term} 분석으로 처리해줘."
        confirmations = [
            {},
            path_dict(tech_path, tech_one),
            path_dict(tech_path, tech_two),
        ]
        selections = [[dataset, alternate], [dataset, alternate], [dataset, alternate]]
    elif index == 8:
        request = (
            f"샘플시트와 함께 업로드한 {organism} 데이터를 {term} 분석으로 처리해줘."
        )
        confirmations = [
            {},
            path_dict("design.params.reference", reference),
            merge_dicts(
                path_dict("design.params.reference", reference),
                path_dict(tech_path, tech_one),
            ),
        ]
    elif index == 9:
        request = f"선택한 {organism} 데이터의 control과 treated 조건을 비교하는 {term} 분석을 해줘."
        set_path(base, "design.control", "control")
        set_path(base, "design.condition", "treated")
        confirmations = [
            {},
            path_dict("design.params.reference", reference),
            merge_dicts(
                path_dict("design.params.reference", reference),
                path_dict(tech_path, tech_one),
            ),
        ]
    elif index == 10:
        request = f"{organism} {term} 분석을 먼저 준비하고 데이터는 나중에 업로드할게."
        confirmations = [{}, {}, path_dict(tech_path, tech_one)]
        selections = [[], [dataset], [dataset]]
    elif index == 11:
        request = f"방금 업로드한 {organism} 데이터로 {term} 분석을 해줘."
        confirmations = [
            {},
            path_dict(tech_path, tech_one),
            merge_dicts(
                path_dict(tech_path, tech_one),
                path_dict("design.params.reference", reference),
            ),
        ]
    elif index == 12:
        request = f"선택한 {organism} 데이터에 {term} 분석을 적용해. reference는 다시 확인해야 해."
        base["unresolved"] = ["design.params.reference"]
        confirmations = [
            {},
            path_dict("design.params.reference", reference),
            path_dict("design.params.reference", f"custom-{index}"),
        ]
    elif index == 13:
        request = f"선택한 {organism} 데이터의 {term} 분석에서 {cfg['technical_text']} 값이 두 기록에서 서로 달라."
        base["unresolved"] = [tech_path]
        confirmations = [
            {},
            path_dict(tech_path, tech_one),
            path_dict(tech_path, tech_two),
        ]
    else:
        special_name, special_value = cfg["special"]
        request = f"선택한 {organism} 데이터로 {term} 분석을 수행하고 {special_name} 정보도 반영해줘. 구체 값은 확인 중이야."
        special_path = "design.params." + special_name.replace(" ", "_")
        base["unresolved"] = [special_path]
        confirmations = [
            {},
            path_dict(special_path, special_value),
            merge_dicts(
                path_dict(special_path, special_value),
                path_dict("design.params.reference", reference),
            ),
        ]

    return request, base, confirmations, selections, category


def path_dict(path: str, value: Any) -> dict[str, Any]:
    result: dict[str, Any] = {}
    set_path(result, path, value)
    return result


def merge_dicts(*values: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}

    def merge(target: dict[str, Any], update: dict[str, Any]) -> None:
        for key, value in update.items():
            if isinstance(value, dict) and isinstance(target.get(key), dict):
                merge(target[key], value)
            else:
                target[key] = deepcopy(value)

    for value in values:
        merge(result, value)
    return result


def flatten_values(value: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flattened: dict[str, Any] = {}
    for key, child in value.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(child, dict):
            flattened.update(flatten_values(child, path))
        else:
            flattened[path] = child
    return flattened


def follow_up_message(
    previous: dict[str, Any],
    current: dict[str, Any],
    previous_selection: list[str],
    current_selection: list[str],
) -> str:
    previous_values = flatten_values(previous)
    current_values = flatten_values(current)
    changes = [
        (path, value, path in previous_values and previous_values[path] != value)
        for path, value in current_values.items()
        if previous_values.get(path) != value
    ]
    selection_message = ""
    if previous_selection != current_selection:
        if not previous_selection and current_selection:
            count = "두 개의 " if len(current_selection) > 1 else ""
            selection_message = f"분석할 {count}데이터를 선택했어."
        elif previous_selection and not current_selection:
            selection_message = "데이터 선택을 해제했어."
        else:
            selection_message = "선택한 데이터를 변경했어."
    if not changes:
        return selection_message or "이전 확인 내용을 그대로 사용할게."
    prefix = (
        "정정할게. "
        if any(changed for _, _, changed in changes)
        else "추가 확인 결과, "
    )
    details = ", ".join(
        f"{field_label(path)} 값을 {format_value(value)}로"
        for path, value, _ in changes
    )
    confirmation_message = f"{prefix}{details} 확정했어."
    if selection_message:
        return f"{selection_message} {confirmation_message}"
    return confirmation_message


def field_label(path: str) -> str:
    labels = {
        "analysis_type": "분석 유형",
        "dataset_ids": "데이터셋",
        "organism": "생물 종",
        "design.strandedness": "strandedness",
        "design.paired_end": "read layout",
        "design.resource_profile": "resource profile",
        "design.params.reference": "reference",
        "design.params.chemistry": "library chemistry",
        "design.params.assay": "sequencing assay",
        "design.params.biological_replicates": "biological replicates",
        "design.params.expected_cells": "expected cells",
        "design.params.variant_mode": "variant mode",
    }
    return labels.get(path, path)


def build_scenarios() -> list[dict[str, Any]]:
    scenarios: list[dict[str, Any]] = []
    stages = ("initial", "partially_confirmed", "fully_confirmed")
    for family_index, (family, cfg) in enumerate(PIPELINES.items()):
        for scenario_index in range(15):
            split = split_for_scenario(family_index, scenario_index)
            scenario_id = f"{family}-scenario-{scenario_index + 1:02d}"
            request, base, confirmations, selections, category = scenario_spec(
                family, family_index, scenario_index
            )
            source_ids = [*cfg["sources"]]
            if scenario_index in (9, 14):
                source_ids.append(cfg["design_source"])
            turns: list[dict[str, Any]] = []
            previous: dict[str, Any] = {}
            previous_selection: list[str] = []
            for turn_index, (stage, confirmed, selected_dataset_ids) in enumerate(
                zip(stages, confirmations, selections, strict=True), start=1
            ):
                turns.append(
                    {
                        "turn_index": turn_index,
                        "stage": stage,
                        "user_message": (
                            request
                            if turn_index == 1
                            else follow_up_message(
                                previous,
                                confirmed,
                                previous_selection,
                                selected_dataset_ids,
                            )
                        ),
                        "selected_dataset_ids": selected_dataset_ids,
                        "cumulative_confirmed_answers": confirmed,
                        "expected": apply_selected_datasets(
                            base, confirmed, selected_dataset_ids
                        ),
                    }
                )
                previous = confirmed
                previous_selection = selected_dataset_ids
            scenarios.append(
                {
                    "scenario_id": scenario_id,
                    "split": split,
                    "category": category,
                    "analysis_family": family,
                    "source_ids": source_ids,
                    "evidence_note": source_note(
                        family, "multi-turn clarification and field precedence"
                    ),
                    "initial_request": request,
                    "turns": turns,
                    "final_expected": turns[-1]["expected"],
                }
            )
    return scenarios


def expand_scenario(scenario: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        make_case(
            case_id=f"{scenario['scenario_id']}-{turn['turn_index']}",
            scenario_id=scenario["scenario_id"],
            item_format="scenario",
            stage=turn["stage"],
            category=scenario["category"],
            family=scenario["analysis_family"],
            source_ids=scenario["source_ids"],
            evidence_note=scenario["evidence_note"],
            request_text=scenario["initial_request"],
            selected_dataset_ids=turn["selected_dataset_ids"],
            confirmed_answers=turn["cumulative_confirmed_answers"],
            expected=turn["expected"],
        )
        for turn in scenario["turns"]
    ]


def direct_case(family: str, family_index: int, index: int) -> dict[str, Any]:
    cfg = PIPELINES[family]
    term = cfg["terms"][index % 3]
    organism = ORGANISMS[(family_index + index) % 4]
    dataset = f"{DATASET_STEMS[index % 15]}-{family_index + 2}{index + 51:02d}"
    second = f"{DATASET_STEMS[(index + 7) % 15]}-{family_index + 7}{index + 71:02d}"
    tech_path = cfg["technical_path"]
    tech_value = cfg["technical_values"][index % 2]
    reference = {
        "human": "GRCh38",
        "mouse": "GRCm39",
        "zebrafish": "GRCz11",
        "arabidopsis": "TAIR10",
    }[organism]
    expected = empty_expected()
    selected_dataset_ids = [dataset]
    expected.update(
        {
            "analysis_type": family,
            "dataset_ids": selected_dataset_ids,
            "organism": organism,
        }
    )
    mode = index % 10
    category = "complete"

    if mode == 0:
        request = f"선택한 {organism} 데이터에 {term} 분석을 적용해줘."
    elif mode == 1:
        request = (
            f"Run {term} on the selected {organism} data using reference {reference}."
        )
        set_path(expected, "design.params.reference", reference)
    elif mode == 2:
        request = f"샘플시트와 함께 업로드한 {organism} 데이터로 {term} 분석을 진행해."
    elif mode == 3:
        request = f"선택한 {organism} 데이터에 {term} 분석을 적용할 건데 {cfg['technical_text']}는 아직 몰라."
        expected["unresolved"] = [tech_path]
        category = "explicit_unknown"
    elif mode == 4:
        request = (
            f"선택한 두 개의 {organism} 데이터를 모두 사용해 {term} 분석을 실행해줘."
        )
        selected_dataset_ids = [dataset, second]
        expected["dataset_ids"] = selected_dataset_ids
        category = "multiple_datasets"
    elif mode == 5:
        request = f"선택한 {organism} 데이터의 control과 treatment를 비교하는 {term} 분석을 해줘."
        expected["design"] = {"control": "control", "condition": "treatment"}
        category = "experimental_design"
    elif mode == 6:
        request = (
            f"선택한 데이터로 {term} 분석을 하려는데 organism은 아직 확인되지 않았어."
        )
        expected["organism"] = ""
        expected["unresolved"] = ["organism"]
        category = "missing_core_field"
    elif mode == 7:
        request = (
            f"{organism} 데이터로 {term} 분석을 하려지만 데이터는 아직 선택하지 않았어."
        )
        selected_dataset_ids = []
        expected["dataset_ids"] = []
        expected["unresolved"] = ["dataset_ids"]
        category = "unchosen_alternative"
    elif mode == 8:
        request = f"선택한 {organism} 데이터를 분석하려고 해. {term} 또는 {cfg['other']} 중 최종 선택은 아직이야."
        expected["analysis_type"] = ""
        expected["unresolved"] = ["analysis_type"]
        category = "ambiguous_analysis"
    else:
        request = f"선택한 {organism} 데이터에 {term} 분석을 적용해. {cfg['technical_text']}는 {format_value(tech_value)}이고 reference는 {reference}야."
        set_path(expected, tech_path, tech_value)
        set_path(expected, "design.params.reference", reference)
        category = "explicit_design"

    source_ids = [*cfg["sources"]]
    if mode in (5, 9):
        source_ids.append(cfg["design_source"])
    return make_case(
        case_id=f"{family}-direct-{index + 1:02d}",
        scenario_id=f"{family}-direct-{index + 1:02d}",
        item_format="direct_qa",
        stage="single_turn",
        category=category,
        family=family,
        source_ids=source_ids,
        evidence_note=source_note(family, category.replace("_", " ")),
        request_text=request,
        selected_dataset_ids=selected_dataset_ids,
        confirmed_answers={},
        expected=expected,
    )


def format_value(value: Any) -> str:
    if value is True:
        return "paired-end"
    if value is False:
        return "single-end"
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)
    return str(value)


def build_direct_cases() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for family_index, family in enumerate(PIPELINES):
        for direct_index in range(30):
            split = split_for_direct(family_index, direct_index)
            case = direct_case(family, family_index, direct_index)
            case["split"] = split
            records.append(case)
    return records


def build_training_records(
    scenarios: list[dict[str, Any]], direct_cases: list[dict[str, Any]]
) -> list[tuple[str, dict[str, Any]]]:
    records = [
        (scenario["split"], case)
        for scenario in scenarios
        for case in expand_scenario(scenario)
    ]
    records.extend(
        (case["split"], {key: value for key, value in case.items() if key != "split"})
        for case in direct_cases
    )
    return records


def validate_source(
    scenarios: list[dict[str, Any]], direct_cases: list[dict[str, Any]]
) -> None:
    if len(scenarios) != 60:
        raise ValueError(f"expected 60 scenarios, found {len(scenarios)}")
    if len(direct_cases) != 120:
        raise ValueError(f"expected 120 direct cases, found {len(direct_cases)}")
    source_ids = {source["source_id"] for source in SOURCES}
    scenario_ids: set[str] = set()
    for scenario in scenarios:
        if scenario["scenario_id"] in scenario_ids:
            raise ValueError(f"duplicate scenario_id: {scenario['scenario_id']}")
        scenario_ids.add(scenario["scenario_id"])
        if scenario["split"] not in SPLITS:
            raise ValueError(f"invalid split: {scenario['scenario_id']}")
        if not scenario["source_ids"] or not set(scenario["source_ids"]) <= source_ids:
            raise ValueError(f"invalid sources: {scenario['scenario_id']}")
        if len(scenario["turns"]) != 3:
            raise ValueError(
                f"scenario must contain three turns: {scenario['scenario_id']}"
            )
        if scenario["final_expected"] != scenario["turns"][-1]["expected"]:
            raise ValueError(f"final expected mismatch: {scenario['scenario_id']}")
        previous_paths: set[str] = set()
        for turn_index, turn in enumerate(scenario["turns"], start=1):
            if turn["turn_index"] != turn_index:
                raise ValueError(f"invalid turn order: {scenario['scenario_id']}")
            if not turn["user_message"].strip():
                raise ValueError(f"blank user message: {scenario['scenario_id']}")
            if not isinstance(turn["selected_dataset_ids"], list):
                raise ValueError(
                    f"selected_dataset_ids must be a list: {scenario['scenario_id']}"
                )
            for dataset_id in turn["selected_dataset_ids"]:
                if (
                    dataset_id in scenario["initial_request"]
                    or dataset_id in turn["user_message"]
                ):
                    raise ValueError(
                        f"internal dataset ID leaked into user text: {scenario['scenario_id']}"
                    )
            if turn["expected"]["dataset_ids"] != turn["selected_dataset_ids"]:
                raise ValueError(
                    f"selected datasets and expected output differ: {scenario['scenario_id']}"
                )
            current_paths = set(flatten_values(turn["cumulative_confirmed_answers"]))
            if "dataset_ids" in current_paths:
                raise ValueError(
                    f"dataset selection must not be a confirmed answer: {scenario['scenario_id']}"
                )
            if not previous_paths <= current_paths:
                raise ValueError(
                    f"confirmed state lost a field: {scenario['scenario_id']}"
                )
            previous_paths = current_paths
    if len({case["case_id"] for case in direct_cases}) != len(direct_cases):
        raise ValueError("duplicate direct case_id")
    for case in direct_cases:
        if case["expected"]["dataset_ids"] != case["selected_dataset_ids"]:
            raise ValueError(f"selected datasets differ: {case['case_id']}")
        if any(
            dataset_id in case["request_text"]
            for dataset_id in case["selected_dataset_ids"]
        ):
            raise ValueError(
                f"internal dataset ID leaked into user text: {case['case_id']}"
            )


def validate(records: list[tuple[str, dict[str, Any]]]) -> None:
    if len(records) != 300:
        raise ValueError(f"expected 300 records, found {len(records)}")
    source_ids = {source["source_id"] for source in SOURCES}
    seen_case_ids: set[str] = set()
    scenario_splits: dict[str, str] = {}
    counts = {split: 0 for split in SPLITS}
    format_counts = {"scenario": 0, "direct_qa": 0}
    family_counts = {family: 0 for family in PIPELINES}
    for split, case in records:
        if case["case_id"] in seen_case_ids:
            raise ValueError(f"duplicate case_id: {case['case_id']}")
        seen_case_ids.add(case["case_id"])
        prior_split = scenario_splits.setdefault(case["scenario_id"], split)
        if prior_split != split:
            raise ValueError(f"scenario leakage: {case['scenario_id']}")
        if not case["source_ids"] or not set(case["source_ids"]) <= source_ids:
            raise ValueError(f"invalid sources: {case['case_id']}")
        expected = case["expected"]
        if set(expected) != {
            "analysis_type",
            "dataset_ids",
            "organism",
            "design",
            "unresolved",
            "confidence",
        }:
            raise ValueError(f"invalid expected keys: {case['case_id']}")
        if expected["confidence"] != {}:
            raise ValueError(f"confidence must be empty: {case['case_id']}")
        if expected["dataset_ids"] != case["selected_dataset_ids"]:
            raise ValueError(f"selected datasets differ: {case['case_id']}")
        counts[split] += 1
        format_counts[case["item_format"]] += 1
        family_counts[case["analysis_family"]] += 1
    if counts != {"train": 240, "valid": 30, "test": 30}:
        raise ValueError(f"unexpected split counts: {counts}")
    if format_counts != {"scenario": 180, "direct_qa": 120}:
        raise ValueError(f"unexpected format counts: {format_counts}")
    if set(family_counts.values()) != {75}:
        raise ValueError(f"unbalanced families: {family_counts}")


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(
            json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
            for record in records
        )
    )


def remove_deprecated_generated_files() -> None:
    deprecated = (
        OUTPUT_DIR / "train_cases.jsonl",
        OUTPUT_DIR / "valid_cases.jsonl",
        OUTPUT_DIR / "test_cases.jsonl",
        OUTPUT_DIR / "by_format" / "scenario_cases.jsonl",
        OUTPUT_DIR / "by_format" / "direct_qa_cases.jsonl",
    )
    for path in deprecated:
        path.unlink(missing_ok=True)


def main() -> None:
    scenarios = build_scenarios()
    direct_cases = build_direct_cases()
    validate_source(scenarios, direct_cases)
    records = build_training_records(scenarios, direct_cases)
    validate(records)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    remove_deprecated_generated_files()
    write_jsonl(OUTPUT_DIR / "scenarios.jsonl", scenarios)
    write_jsonl(OUTPUT_DIR / "direct_qa.jsonl", direct_cases)
    (OUTPUT_DIR / "sources.json").write_text(
        json.dumps(SOURCES, ensure_ascii=False, indent=2) + "\n"
    )
    manifest = {
        "dataset_version": "source-v2",
        "source_objects": 180,
        "training_examples_after_expansion": 300,
        "training_splits_after_expansion": {
            "train": 240,
            "valid": 30,
            "test": 30,
        },
        "formats": {"scenario_objects": 60, "direct_qa_objects": 120},
        "analysis_families": {family: 75 for family in PIPELINES},
        "source_count": len(SOURCES),
        "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "review_status": "requires_domain_review_before_training",
    }
    (OUTPUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )
    print("created source_v2: scenarios=60, direct_qa=120")
    print("training expansion: train=240, valid=30, test=30")
    print("expanded families: rnaseq=75, scrnaseq=75, atacseq=75, sarek=75")


if __name__ == "__main__":
    main()
