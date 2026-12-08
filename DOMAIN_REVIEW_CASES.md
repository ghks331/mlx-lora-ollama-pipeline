# 분석 요청 흐름 검토용 사례

이 문서는 생명과학 도메인 검토를 위한 대화 자료다. 모델, JSON, IntentSpec, 학습 정답을
검토하는 문서가 아니다. 공개 데이터셋의 실제 이름과 공개된 기본 설명을 사용해,
사용자가 어떤 요청을 하고 시스템이 어떤 데이터를 이미 갖고 있어야 하는지 확인한다.

각 사례를 보고 아래 세 가지만 자유롭게 메모해주시면 된다.

1. 이런 요청이 실제로 자주 또는 의미 있게 들어오는가?
2. 표시된 데이터셋 정보 중 시스템이 알고 있어야 할 것과, 사용자가 추가로 말해야 할 것은 무엇인가?
3. 이 요청을 실제로 진행하려면 빠진 전제나 주의할 점이 있는가?

정답을 새로 작성하거나 파이프라인의 세부 명령을 제안할 필요는 없다. 데이터셋은
현실적인 맥락을 위한 공개 예시일 뿐이며, 이 문서의 사례는 학습·평가 데이터에 넣지 않는다.

## 데이터셋 표기

| 짧은 이름 | 실제 공개 데이터셋 |
|---|---|
| TCGA-BRCA | GDC의 **TCGA-BRCA: Breast Invasive Carcinoma**. RNA-Seq, ATAC-Seq, WGS, WXS와 임상·biospecimen 메타데이터가 있는 프로젝트. [GDC 프로젝트](https://portal.gdc.cancer.gov/projects/TCGA-BRCA) |
| GTEx | **GTEx** 성인 조직 발현 데이터. 공개 다운로드에는 조직별 gene/transcript/exon expression matrix와 sample annotation이 포함된다. [GTEx 데이터 개요](https://www.gtexportal.org/home/downloads/adult-gtex/overview) |
| ENCODE RNA-PE | **ENCSR000AED: polyA+ RNA-seq, human GM12878**. 독립 배양, reverse-stranded paired-end RNA-seq이다. [ENCODE 실험](https://www.encodeproject.org/experiments/ENCSR000AED/) |
| ENCODE RNA-total | **ENCSR820PHH: total RNA-seq, human GM12878**. reverse-stranded total RNA-seq이다. [ENCODE 실험](https://www.encodeproject.org/experiments/ENCSR820PHH/) |
| ENCODE ATAC | **ENCSR637XSC: ATAC-seq, human GM12878**. bulk ATAC-seq, isogenic replicate 3개가 공개되어 있다. [ENCODE 실험](https://www.encodeproject.org/experiments/ENCSR637XSC/) |
| ENCODE ATAC-HiSeq | **ENCSR095QNB: ATAC-seq, human GM12878**. bulk ATAC-seq, isogenic replicate가 공개되어 있다. [ENCODE 실험](https://www.encodeproject.org/experiments/ENCSR095QNB/) |
| PBMC 3k | 10x Genomics **3k PBMCs from a Healthy Donor**. human PBMC, 2,700 cells, 1 donor, 3' gene expression 데이터다. [10x 데이터셋](https://www.10xgenomics.com/datasets/3-k-pbm-cs-from-a-healthy-donor-1-standard-1-1-0) |
| PBMC 4k / 8k | 10x Genomics **4k PBMCs from a Healthy Donor** 및 **8k PBMCs from a Healthy Donor**. 같은 donor 유래의 3' gene expression 데이터다. [4k](https://www.10xgenomics.com/datasets/4-k-pbm-cs-from-a-healthy-donor-2-standard-1-2-0), [8k](https://www.10xgenomics.com/cn/datasets/8-k-pbm-cs-from-a-healthy-donor-2-standard-2-0-1) |
| PBMC 10k 5' | 10x Genomics **Human PBMC from a Healthy Donor, 10k cells (v2)**. gene expression, feature barcode, BCR/TCR enrichment library가 있는 human PBMC 데이터다. [10x 데이터셋](https://www.10xgenomics.com/datasets/human-pbmc-from-a-healthy-donor-10-k-cells-v-2-2-standard-4-0-0) |
| PBMC Multiome 3k | 10x Genomics **PBMC from a Healthy Donor - No Cell Sorting (3k)**. human PBMC nuclei의 paired ATAC + gene-expression multiome 데이터다. [10x 데이터셋](https://www.10xgenomics.com/datasets/pbmc-from-a-healthy-donor-no-cell-sorting-3-k-1-standard-2-0-0) |
| PBMC ATAC 10k | 10x Genomics **10k PBMCs from a Healthy Donor**. 8,633 nuclei가 있는 human single-cell ATAC 데이터다. [10x 데이터셋](https://www.10xgenomics.com/datasets/10-k-peripheral-blood-mononuclear-cells-pbm-cs-from-a-healthy-donor-1-standard-1-2-0) |
| GIAB HG002 | Genome in a Bottle의 **HG002 / NA24385** human WGS benchmark sample. [PrecisionFDA truth challenge 예시](https://precision.fda.gov/challenges/truth/results?source=post_page---------------------------&truth_results%5Border%5D=fp_gt&truth_results%5Border_direction%5D=asc&truth_results%5Bpage%5D=1516) |
| GIAB HG001 | Genome in a Bottle의 **HG001 / NA12878** human WGS benchmark sample. [PrecisionFDA truth challenge 예시](https://precision.fda.gov/challenges/truth/results?source=post_page---------------------------&truth_results%5Border%5D=fp_gt&truth_results%5Border_direction%5D=asc&truth_results%5Bpage%5D=1516) |

## 1. Bulk RNA-seq

### RNA-1. 암 조직과 정상 조직의 발현 비교

**사용자 요청**

> TCGA-BRCA에서 유방암 조직과 정상 조직의 유전자 발현 차이를 보고 싶어요.

**선택 데이터셋**

- TCGA-BRCA RNA-Seq
- human breast invasive carcinoma project
- tumor / normal sample type과 clinical metadata가 프로젝트에 존재

**검토 메모**

---

### RNA-2. 임상 하위군 간 발현 비교

**사용자 요청**

> TCGA-BRCA에서 두 임상 하위군의 발현 차이를 비교하고 싶어요.

**선택 데이터셋**

- TCGA-BRCA RNA-Seq
- human breast invasive carcinoma project
- clinical metadata는 있으나, 비교할 하위군의 정의는 요청에 없음

**검토 메모**

---

### RNA-3. 정상 조직 발현 탐색

**사용자 요청**

> GTEx에서 간과 폐의 특정 유전자 발현을 비교해 보고 싶어요.

**선택 데이터셋**

- GTEx adult tissue expression matrix
- human, non-diseased tissue
- tissue annotation과 gene-level expression matrix 제공

**검토 메모**

---

### RNA-4. 단일 세포주 RNA-seq 품질·정량

**사용자 요청**

> GM12878 RNA-seq 데이터를 정량하고 품질을 확인하고 싶어요.

**선택 데이터셋**

- ENCODE ENCSR000AED
- human GM12878, polyA+ RNA-seq
- reverse-stranded paired-end library, independent growth replicate

**검토 메모**

---

### RNA-5. 라이브러리 유형이 다른 RNA-seq 비교

**사용자 요청**

> GM12878의 polyA+ RNA-seq와 total RNA-seq 결과를 비교하고 싶어요.

**선택 데이터셋**

- ENCODE ENCSR000AED: polyA+ RNA-seq
- ENCODE ENCSR820PHH: total RNA-seq
- 둘 다 human GM12878, reverse-stranded이지만 library preparation이 다름

**검토 메모**

---

## 2. Single-cell RNA-seq

### SC-1. PBMC 세포 유형 탐색

**사용자 요청**

> 건강한 사람 PBMC 데이터에서 어떤 세포 유형이 있는지 보고 싶어요.

**선택 데이터셋**

- 10x Genomics PBMC 3k
- human PBMC, healthy donor 1명
- 3' gene expression, 2,700 cells detected

**검토 메모**

---

### SC-2. 단일 donor에서 세포군 간 차이 탐색

**사용자 요청**

> PBMC 3k에서 T cell과 B cell의 발현 차이를 보고 싶어요.

**선택 데이터셋**

- 10x Genomics PBMC 3k
- human PBMC, healthy donor 1명
- 사전에 확정된 cell-type label은 없음

**검토 메모**

---

### SC-3. 두 single-cell 라이브러리 통합

**사용자 요청**

> PBMC 4k와 PBMC 8k를 합쳐서 세포군을 비교하고 싶어요.

**선택 데이터셋**

- 10x Genomics PBMC 4k와 PBMC 8k
- human PBMC, 같은 healthy donor 유래
- 서로 다른 library/run, 모두 3' gene expression

**검토 메모**

---

### SC-4. 면역수용체와 발현을 함께 보는 요청

**사용자 요청**

> PBMC에서 T cell과 B cell을 나누고, 수용체 clonotype과 유전자 발현을 같이 보고 싶어요.

**선택 데이터셋**

- 10x Genomics Human PBMC 10k (v2)
- human PBMC, healthy donor 1명
- gene expression, feature barcode, BCR/TCR enriched libraries

**검토 메모**

---

### SC-5. Multiome 데이터를 scRNA-seq처럼 요청한 경우

**사용자 요청**

> PBMC 데이터에서 세포 유형을 구분하고, 세포 유형별 유전자 발현을 보고 싶어요.

**선택 데이터셋**

- 10x Genomics PBMC Multiome 3k
- human PBMC nuclei, healthy donor 1명
- paired single-cell ATAC + gene-expression libraries

**검토 메모**

---

## 3. ATAC-seq

### ATAC-1. Bulk ATAC-seq의 기본 분석

**사용자 요청**

> GM12878 ATAC-seq에서 열린 염색질 영역을 확인하고 싶어요.

**선택 데이터셋**

- ENCODE ENCSR637XSC
- human GM12878, bulk ATAC-seq
- isogenic biological replicate 3개

**검토 메모**

---

### ATAC-2. Bulk ATAC-seq replicate의 비교

**사용자 요청**

> GM12878 ATAC-seq replicate들이 서로 잘 일치하는지 보고 싶어요.

**선택 데이터셋**

- ENCODE ENCSR095QNB
- human GM12878, bulk ATAC-seq
- isogenic replicate가 존재

**검토 메모**

---

### ATAC-3. 암 cohort에서 접근성 비교

**사용자 요청**

> TCGA-BRCA에서 유방암의 chromatin accessibility 차이를 보고 싶어요.

**선택 데이터셋**

- TCGA-BRCA ATAC-Seq subset
- human breast invasive carcinoma project
- cohort, sample type, 임상 하위군 정보의 실제 사용 가능 여부는 별도 메타데이터 확인 필요

**검토 메모**

---

### ATAC-4. Single-cell ATAC을 bulk ATAC처럼 요청한 경우

**사용자 요청**

> PBMC에서 열린 염색질 영역을 찾아주세요.

**선택 데이터셋**

- 10x Genomics PBMC ATAC 10k
- human PBMC nuclei, healthy donor 1명
- single-cell ATAC, 8,633 nuclei detected

**검토 메모**

---

### ATAC-5. Multiome의 접근성과 발현 연결

**사용자 요청**

> PBMC에서 접근성이 바뀐 영역이 어떤 유전자 발현과 연결되는지 보고 싶어요.

**선택 데이터셋**

- 10x Genomics PBMC Multiome 3k
- human PBMC nuclei, healthy donor 1명
- paired single-cell ATAC + gene-expression libraries

**검토 메모**

---

## 4. Variant analysis

### VAR-1. WGS germline small-variant calling

**사용자 요청**

> HG002 WGS 데이터에서 SNP와 indel을 찾고 싶어요.

**선택 데이터셋**

- GIAB HG002 / NA24385
- human WGS benchmark sample
- 공개 benchmark/truth-resource 맥락이 있음

**검토 메모**

---

### VAR-2. Benchmark genome의 variant-call 평가

**사용자 요청**

> HG002에서 만든 variant call이 신뢰할 만한지 평가하고 싶어요.

**선택 데이터셋**

- GIAB HG002 / NA24385
- human WGS benchmark sample
- 비교 대상 VCF 또는 caller 결과는 요청에 없음

**검토 메모**

---

### VAR-3. 두 benchmark genome의 결과 비교

**사용자 요청**

> HG001과 HG002에서 variant calling 결과가 어떻게 다른지 비교하고 싶어요.

**선택 데이터셋**

- GIAB HG001 / NA12878
- GIAB HG002 / NA24385
- human WGS benchmark samples, 서로 다른 individual

**검토 메모**

---

### VAR-4. 암 cohort의 somatic variant 요청

**사용자 요청**

> TCGA-BRCA에서 유방암 somatic variant를 찾고 싶어요.

**선택 데이터셋**

- TCGA-BRCA WXS 또는 WGS subset
- human breast invasive carcinoma project
- tumor/normal pairing과 선택 대상은 요청에 없음

**검토 메모**

---

### VAR-5. Variant 종류가 정해지지 않은 요청

**사용자 요청**

> HG002에서 구조 변이까지 포함해서 variant 분석을 하고 싶어요.

**선택 데이터셋**

- GIAB HG002 / NA24385
- human WGS benchmark sample
- small variant와 structural variant 중 우선 목적·원하는 결과 형식은 요청에 없음

**검토 메모**

---

## 검토 후 정리할 내용

검토 메모를 받은 뒤에는 사례별 정답을 바로 학습 데이터로 만들지 않는다. 먼저 다음을
정리한다.

- 사용자가 보통 직접 말하는 정보
- 선택한 데이터셋 또는 DB가 제공해야 하는 정보
- 메타데이터에서 자동 확인 가능한 정보
- 추가 질문이 필요한 조건
- 이 프로젝트 범위에서 다루지 않을 요청 유형

그 기준을 바탕으로만 모델 입력 계약과 학습·평가 사례를 수정한다.
