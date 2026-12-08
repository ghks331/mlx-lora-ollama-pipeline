#!/usr/bin/env python3
"""Create a pipeline-oriented domain-review packet from source cases."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "source"
OUTPUT = SOURCE / "REVIEW_PACKET.md"

PIPELINES = {
    "rnaseq": (
        "Bulk RNA-seq",
        [
            ("dataset_ids", "데이터셋 식별자"),
            ("organism", "생물 종"),
            ("design.strandedness", "stranded / unstranded"),
            ("design.paired_end", "single-end / paired-end"),
            ("design.params.reference", "reference genome / transcriptome"),
            ("design.samplesheet_ref", "샘플시트 위치"),
        ],
    ),
    "scrnaseq": (
        "Single-cell RNA-seq",
        [
            ("dataset_ids", "데이터셋 식별자"),
            ("organism", "생물 종"),
            ("design.params.chemistry", "single-cell chemistry / kit"),
            ("design.params.reference", "reference genome / transcriptome"),
            ("design.params.expected_cells", "예상 세포 수"),
            ("design.samplesheet_ref", "샘플시트 위치"),
        ],
    ),
    "atacseq": (
        "ATAC-seq",
        [
            ("dataset_ids", "데이터셋 식별자"),
            ("organism", "생물 종"),
            ("design.paired_end", "single-end / paired-end"),
            ("design.params.reference", "reference genome"),
            ("design.params.biological_replicates", "biological replicates"),
            ("design.samplesheet_ref", "샘플시트 위치"),
        ],
    ),
    "sarek": (
        "WGS/WES variant calling",
        [
            ("dataset_ids", "데이터셋 식별자"),
            ("organism", "생물 종"),
            ("design.params.assay", "WGS / WES"),
            ("design.params.reference", "reference genome"),
            ("design.params.intervals", "WES target intervals"),
            ("design.samplesheet_ref", "샘플시트 및 sample/normal 관계"),
        ],
    ),
}

EXTRA_REQUESTS = {
    "rnaseq": [
        "human sampleSet_A를 bulk RNA-seq로 분석하고 reference는 GRCh38을 사용해.",
        "mouse liverBatch7의 RNA-seq 결과를 분석해줘. paired-end인지 확인되지 않았어.",
        "RNA-seq 데이터 tumor_01과 tumor_02를 비교해줘.",
        "human cohortA와 cohortB를 RNA-seq로 처리하고 batch 정보를 반영해줘.",
        "plantSet9로 stranded RNA-seq 분석을 해. reference는 아직 정하지 않았어.",
        "data_red 또는 data_blue 중 하나로 transcriptome 분석을 하고 싶은데 선택 전이야.",
        "샘플시트 /data/rna_samples.csv에 있는 사람 샘플을 RNA-seq로 분석해줘.",
        "rat brain RNA-seq를 실행하고 differential expression까지 진행해.",
        "human normal_01과 tumor_01의 bulk RNA-seq 발현량을 비교해.",
        "RNA-seq를 진행할 건데 organism은 아직 확인하지 못했어.",
        "paired-end human RNA-seq 데이터에 대해 batch_1과 batch_2를 함께 처리해.",
        "transcriptome reference를 hg19와 GRCh38 중 어느 것으로 할지 미정이야.",
        "세 개의 환자 샘플을 RNA-seq로 분석하고 성별 정보를 결과에 반영해.",
        "unstranded library인 sampleSet_9를 RNA-seq로 정렬해.",
        "control_group과 treatment_group의 RNA-seq 차등 발현을 분석해.",
        "데이터셋 rnaArchive_22의 품질관리와 RNA-seq 정량화를 실행해.",
    ],
    "scrnaseq": [
        "human PBMC_batch1을 single-cell RNA-seq로 분석해.",
        "mouse brainSet를 10x single-cell transcriptomics로 처리해줘.",
        "scRNA-seq 데이터 sample_A와 sample_B를 함께 분석하되 chemistry는 확인되지 않았어.",
        "human cells_2024로 cell clustering을 진행하고 reference는 GRCh38을 사용해.",
        "세 개의 single-cell 데이터셋을 통합 분석해줘.",
        "sample sheet /data/sc_samples.csv를 사용해서 mouse scRNA-seq를 실행해.",
        "single-cell 분석에서 예상 세포 수는 8,000개야.",
        "human scRNA-seq를 할지 spatial transcriptomics를 할지 아직 결정하지 않았어.",
        "PBMC 샘플 pbmc_A와 pbmc_B를 통합해서 cell type annotation을 해.",
        "mouse scRNA-seq 데이터의 chemistry는 10x v2인지 v3인지 모르겠어.",
        "세포 수가 적은 sample_lowcell을 single-cell 분석에 포함해도 되는지 확인해.",
        "human sampleSet_4의 mitochondrial read 비율을 기준으로 QC해.",
        "reference transcriptome 없이 scRNA-seq clustering을 먼저 진행해.",
        "donor_1, donor_2, donor_3의 single-cell 데이터를 비교해줘.",
        "single-cell 데이터의 doublet 제거 단계까지 포함해 분석해.",
        "scRNA-seq와 bulk RNA-seq 중 어떤 파이프라인을 써야 할지 모르겠어.",
    ],
    "atacseq": [
        "human cellLine_A를 ATAC-seq로 분석해.",
        "mouse brain ATAC-seq 데이터 brain_atac_01의 peak를 찾아줘.",
        "ATAC-seq sample_1과 sample_2를 비교하고 biological replicate로 처리해.",
        "zebrafish chromatin accessibility 분석을 하고 reference는 danRer11이야.",
        "human ATAC-seq 데이터의 read layout은 아직 확인하지 않았어.",
        "batch_red 또는 batch_blue 중 하나를 ATAC-seq에 사용하려고 해.",
        "샘플시트 /project/atac_samples.csv의 모든 샘플을 처리해줘.",
        "ATAC-seq와 ChIP-seq 중 어느 분석을 할지 아직 결정하지 않았어.",
        "human atac_control과 atac_treated의 chromatin accessibility를 비교해.",
        "ATAC-seq sample_atac7의 reference genome은 아직 정하지 않았어.",
        "paired-end ATAC-seq 데이터 두 개를 biological replicate로 묶어줘.",
        "mouse ATAC-seq에서 peak calling과 motif analysis를 모두 실행해.",
        "zebrafish ATAC-seq의 library complexity를 먼저 확인해.",
        "ATAC-seq 데이터에서 mitochondrial reads를 제외하고 분석해.",
        "control과 drug-treated chromatin 데이터를 각각 다른 그룹으로 처리해.",
        "ATAC-seq를 할지 DNase-seq를 할지 아직 결정하지 않았어.",
    ],
    "sarek": [
        "human patient_01의 WGS variant calling을 실행해.",
        "sampleNormal과 sampleTumor의 WES 변이를 비교해줘.",
        "mouse genomeBatch5를 variant calling하고 reference는 mm10을 사용해.",
        "WES 데이터에 맞는 target intervals 파일은 아직 없어.",
        "샘플시트 /data/variants.csv에 normal과 tumor 관계가 정리돼 있어.",
        "human exome_01을 WGS로 할지 WES로 할지 결정하지 않았어.",
        "zebrafish variant analysis를 하고 reference는 danRer11로 지정해.",
        "여러 환자의 germline variant를 한 번에 호출해줘.",
        "tumor_01과 normal_01의 human WES variant를 비교해.",
        "WGS sample_wgs9의 reference genome은 아직 선택하지 않았어.",
        "WES target interval 파일 /refs/exome.bed를 사용해.",
        "환자 샘플 세 개의 germline variant를 공동 호출해.",
        "tumor-normal pair 정보가 없는 variant 데이터셋을 분석해도 되는지 확인해.",
        "human WGS와 WES 중 어떤 분석이 적합한지 판단해줘.",
        "variant calling 후 annotation 단계까지 실행해.",
        "샘플시트에 normal, tumor, relapse 샘플이 함께 있어.",
    ],
}


def main() -> None:
    lines = [
        "# IntentSpec 파이프라인 검수 패킷",
        "",
        "목적은 사례별 JSON 정답을 바로 승인받는 것이 아니라, 각 분석 파이프라인에서 실행 전에 어떤 정보가 필수인지 도메인 전문가와 합의하는 것입니다.",
        "",
        "## 전문가에게 먼저 확인할 공통 질문",
        "",
        "1. 아래 필드 중 실행을 시작하기 전에 반드시 있어야 하는 필드는 무엇인가요?",
        "2. 필드가 없을 때 실행을 중단해야 하나요, 기본값을 사용해도 되나요?",
        "3. 값이 충돌하면 어떤 출처를 우선하고 사용자에게 재질문해야 하나요?",
        "4. 데이터셋 식별자만으로 자동 조회 가능한 정보와 사용자가 직접 확인해야 하는 정보는 무엇인가요?",
        "5. 각 파이프라인의 최소 실행 조건과 권장 조건을 구분할 수 있나요?",
        "",
        "## 추가로 합의할 공통 기준",
        "",
        "| 검토 주제 | 전문가에게 확인할 질문 | 결정 내용 |",
        "|---|---|---|",
        "| 파이프라인 분류 | RNA-seq, scRNA-seq, ATAC-seq, WGS/WES를 어떤 표현으로 구분하나요? | |",
        "| 용어 동의어 | bulk RNA-seq, transcriptomics, gene expression을 같은 유형으로 보나요? | |",
        "| 목적 불명확 | ‘분석해줘’, ‘변이를 찾아줘’처럼 목적이 모호하면 어떤 추가 질문을 하나요? | |",
        "| 충돌 처리 | organism, assay, dataset이 충돌하면 어떤 값을 우선하나요? | |",
        "| 다중 데이터셋 | 여러 데이터셋을 각각 분석하는지, 통합·비교하는지 어떻게 구분하나요? | |",
        "| 분석 범위 | QC, 정렬, 정량화, peak calling, annotation을 요청에 포함된 것으로 볼 조건은 무엇인가요? | |",
        "| 범위 밖 요청 | 승인, 상태 조회, 실행 요청처럼 분석이 아닌 요청은 어떻게 처리하나요? | |",
        "| 출력 규칙 | 빈 값, unresolved, 충돌 필드, confidence를 각각 언제 사용하나요? | |",
        "| 실행 가능성 | dataset ID만으로 reference, metadata, sample group을 조회할 수 있나요? | |",
        "| 확인 질문 | 정보가 없을 때 기본값으로 진행할지 사용자에게 재질문할지 어떻게 결정하나요? | |",
        "",
    ]
    for key, (name, fields) in PIPELINES.items():
        lines.extend(
            [
                f"## {name} (`{key}`)",
                "",
                "### 필수 입력 후보",
                "",
                "| 필드 | 의미 | 전문가 판단 |",
                "|---|---|---|",
            ]
        )
        lines.extend(
            f"| `{field}` | {meaning} | 필수 / 선택 / 기본값 / 추가 질문 필요 |"
            for field, meaning in fields
        )
        lines.extend(
            [
                "",
                "### 전문가 검토용 요청 예시",
                "",
                "아래 요청에서 필수 필드와 추가 질문을 정해주세요.",
            ]
        )
        lines.extend(f"- {request}" for request in EXTRA_REQUESTS[key])
        lines.extend(
            [
                "",
                "### 이 파이프라인에서 합의할 규칙",
                "",
                "- 필수 필드:",
                "- 필드가 없을 때:",
                "- 충돌할 때:",
                "- 자동 추론을 허용할 항목:",
                "- 반드시 사용자에게 확인할 항목:",
                "",
            ]
        )
    lines.extend(
        [
            "## 파이프라인 미정 또는 범위 밖 요청",
            "",
            "- 어떤 파이프라인으로 분류해야 하나요?",
            "- 분류할 수 없다면 어떤 추가 질문을 해야 하나요?",
            "- 현재 범위 밖 요청으로 거절해야 하나요?",
            "",
        ]
    )
    OUTPUT.write_text("\n".join(lines))
    print(f"created {OUTPUT}")


if __name__ == "__main__":
    main()
