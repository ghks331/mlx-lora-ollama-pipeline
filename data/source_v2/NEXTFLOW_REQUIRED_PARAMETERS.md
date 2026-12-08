# nf-core 파이프라인별 필수 입력 정리

이 문서는 SEQUORA가 대상으로 삼는 `rnaseq`, `scrnaseq`, `atacseq`, `sarek`의
공식 nf-core GitHub `nextflow_schema.json`, 입력 스키마, 사용 문서를 기준으로 작성했다.
확인 기준일은 2026-10-26이며 GitHub `master`는 변경될 수 있으므로 실제 적용 시에는
운영할 파이프라인 release를 고정한 뒤 다시 확인해야 한다.

## 먼저 구분할 것

| 구분 | 의미 | SEQUORA에서의 처리 |
|---|---|---|
| Schema 필수 | `nextflow_schema.json`의 `required`에 명시된 값 | 실행 전 반드시 존재해야 함 |
| 조건부 필수 | 입력 방식, aligner, 분석 단계 또는 선택 도구에 따라 필요 | 선택된 실행 경로를 확인한 뒤 검증 |
| 실행 목적상 필요 | 파이프라인은 시작할 수 있어도 원하는 결과를 내려면 필요 | RunSpec 생성·검증 단계에서 확인 |
| 권장 | 품질이나 재현성을 위해 권장되지만 생략 가능 | 경고 또는 확인 대상으로 처리 |

논문에서 중요하다고 언급된 값과 Nextflow가 실제로 요구하는 파라미터는 같지 않다.
이 문서는 **Nextflow 실행 계약**을 정리한 것이며, LLM이 과학적 타당성 검증까지
수행해야 한다는 의미는 아니다.

## 여기서 말하는 "데이터"는 무엇인가

SEQUORA에서 하나의 데이터셋은 단일 FASTQ 파일이나 사용자가 외워야 하는 ID가 아니다.
분석 가능한 하나의 묶음이며, 보통 아래 네 종류의 정보로 구성된다.

| 구성 요소 | 실제 내용 | 주로 누가 제공·관리하는가 |
|---|---|---|
| 원시 또는 중간 산출물 | FASTQ, BAM/CRAM, VCF 등 실제 분석 대상 파일 | 사용자가 업로드하거나 이미 등록된 storage에서 선택 |
| samplesheet | 어떤 파일이 어떤 sample·replicate·환자에 속하는지 적은 CSV | 업로드 시 사용자 제공 또는 시스템이 입력 화면에서 생성 |
| 실험 메타데이터 | organism, assay, paired/single-end, protocol, strandedness, condition 등 | 사용자 입력, 파일 메타데이터, registry를 합쳐 관리 |
| 참조·도구 데이터 | genome FASTA, GTF/GFF, aligner index, known-sites, cache 등 | 가능한 한 시스템이 검증된 버전을 registry/storage에서 관리 |

따라서 사용자에게 `dataset_id`를 직접 입력하게 하는 것이 기본 흐름은 아니다.
사용자는 등록된 데이터 묶음을 화면에서 선택하거나 파일을 업로드하고, 시스템이 내부
식별자와 실제 storage 위치를 연결한다. LLM은 파일 존재 여부나 samplesheet 내용을
추측하지 않는다.

## 파이프라인별로 실제 사용하는 데이터

| 파이프라인 | 주 분석 대상 | 필수로 묶여야 하는 설명 정보 | 대표 참조·보조 데이터 | 주요 결과 |
|---|---|---|---|---|
| RNA-seq | bulk RNA Illumina FASTQ의 R1, paired-end이면 R2 | sample, strandedness, read layout; 비교 분석이면 condition/replicate | genome FASTA와 GTF/GFF 또는 검증된 reference bundle/index | gene·transcript count, 정렬 BAM, QC |
| scRNA-seq | barcode 기반 single-cell FASTQ의 R1과 R2 | sample, 실험 protocol/chemistry; 필요 시 expected cells, feature type | genome/transcriptome reference와 선택 aligner용 index | cell-by-gene count matrix, barcode·cell QC |
| ATAC-seq | chromatin accessibility FASTQ의 R1, paired-end이면 R2 | sample, biological replicate; control 사용 시 control 연결 | genome FASTA, annotation, aligner index, peak calling용 genome-size 정보 | peaks, signal tracks, 정렬 BAM, QC |
| Sarek | 시작 단계에 따라 FASTQ, BAM/CRAM 또는 VCF | patient, sample, germline/somatic 관계; somatic이면 tumor/normal status | genome reference, interval/target 파일, known-sites, caller·annotation 자료 | germline/somatic variants, CNV/SV, annotated VCF |

### 1. RNA-seq 데이터 묶음

가장 일반적인 입력은 bulk RNA sequencing FASTQ다. single-end라면 R1 하나,
paired-end라면 같은 library의 R1과 R2가 한 쌍이다. 여러 lane에서 같은 sample을
재시퀀싱했다면 여러 FASTQ 행이 같은 sample에 속할 수 있다.

데이터셋에는 적어도 다음 관계가 표현되어야 한다.

- 어느 FASTQ가 어느 biological sample에 속하는지
- R1/R2가 올바른 쌍인지와 single-end/paired-end 여부
- strandedness가 `forward`, `reverse`, `unstranded`, `auto` 중 무엇인지
- organism과 적용할 reference/annotation
- 차등 발현까지 수행한다면 condition과 biological replicate 관계

condition은 nf-core/rnaseq의 기본 정렬·정량 실행 자체의 필수 열은 아니지만,
"control과 treatment를 비교"하는 후속 분석에는 필요하다. 따라서 raw-file 검증과
과학적 분석 설계 검증을 분리해야 한다.

### 2. scRNA-seq 데이터 묶음

현재 대상인 nf-core/scrnaseq는 **barcode 기반 single-cell RNA-seq**를 처리한다.
일반적인 10x 계열에서는 R1에 cell barcode/UMI, R2에 transcript sequence가 있으므로
두 FASTQ가 모두 필요하다. bulk RNA-seq의 paired-end R1/R2와 파일 모양은 비슷해도
두 read의 생물학적 역할은 다르다.

데이터셋에는 다음 정보가 같이 있어야 한다.

- sample별 R1/R2 FASTQ 쌍
- 10x 3' v2/v3/v4, Drop-seq 등 protocol/chemistry
- 사용할 quantification aligner와 protocol의 호환성
- organism과 transcriptome/reference 또는 aligner용 prebuilt index
- 선택적으로 expected cell 수, feature type, multiplexing barcode 정보

Smart-seq2처럼 full-length plate 기반 데이터나 이미 만들어진 count matrix만 있는
데이터는 같은 이름의 single-cell 데이터여도 이 입력 계약에 바로 넣으면 안 된다.
지원 파이프라인이나 별도 시작 단계를 먼저 결정해야 한다.

### 3. ATAC-seq 데이터 묶음

입력 파일은 보통 ATAC-seq FASTQ이며 single-end와 paired-end를 모두 표현할 수 있다.
그러나 peak를 안정적으로 합치고 비교하려면 각 파일이 어느 biological replicate인지
구분해야 한다. 같은 replicate를 여러 lane에서 읽은 technical run과 서로 다른
biological replicate도 구분해야 한다.

데이터셋에는 다음 관계가 필요하다.

- sample과 FASTQ R1/R2의 연결
- biological replicate 번호
- control을 사용하는 경우 treatment와 control sample/replicate 연결
- organism, genome reference, peak calling에 필요한 genome-size 정보

`control`은 모든 ATAC-seq 실행에 필수는 아니다. 사용자가 control 기반 peak calling을
요청했거나 데이터셋에 control 관계가 명시된 경우에만 일관성을 검증한다.

### 4. Sarek 데이터 묶음

Sarek은 다른 세 파이프라인과 달리 어느 단계부터 시작하느냐에 따라 주 입력 형식이
달라진다.

| 시작 목적 | 실제 입력 파일 | 함께 필요한 관계·파일 |
|---|---|---|
| 처음부터 mapping | paired FASTQ 또는 Spring-compressed FASTQ | patient, sample, lane, tumor/normal status |
| 정렬 이후부터 | BAM + BAI 또는 CRAM + CRAI | 시작 step에 따라 recalibration table 등이 추가될 수 있음 |
| 기존 변이 annotation | 정렬·압축된 VCF/VCF.GZ | patient, sample, 사용한 variant caller 정보 |
| WES/targeted 분석 | 위 입력 중 해당 형식 | target BED/interval list와 WES/targeted 설정 |

germline 단일 sample, tumor-only, tumor-normal pair는 같은 파일 형식이어도 의미가
다르다. tumor-normal 분석에서는 같은 patient 아래 서로 다른 sample과 각각의 status가
정확해야 한다. `status`가 없으면 기본 normal로 해석될 수 있으므로 somatic 요청에서는
특히 검증해야 한다.

## 사용자 입력과 시스템 보유 데이터를 나누는 기준

| 항목 | 사용자에게 받는 방식 | 시스템 역할 |
|---|---|---|
| 분석 대상 파일 | 기존 데이터 선택 또는 업로드 | 파일 저장, checksum, 형식 확인, 내부 ID 부여 |
| sample 관계 | samplesheet 업로드 또는 화면 입력 | CSV 생성·정규화, 파일과 행의 일치 검증 |
| assay/organism/protocol | 사용자가 알고 있는 범위에서 입력 | 파일·registry 정보와 충돌하는지 확인 |
| reference 선택 | 사용자가 특정 버전을 요구하면 입력 | organism에 맞는 검증된 bundle과 버전 선택 |
| 내부 경로·outdir·index 경로 | 사용자에게 요구하지 않음 | storage와 RunSpec builder가 결정 |
| 부족한 필수 정보 | 자연어 또는 폼으로 추가 답변 | pipeline별 deterministic validation 후 필요한 것만 질문 |

예를 들어 사용자가 "업로드한 human 10x 데이터로 single-cell RNA-seq을 해줘"라고
요청하면 LLM은 분석 유형과 organism을 해석한다. 업로드된 파일이 실제 R1/R2 쌍인지,
protocol이 무엇인지, 호환되는 reference가 등록되어 있는지는 registry와 validator가
확인한다. 확인되지 않은 항목만 사용자에게 다시 묻는다.

## 공통 요약

| 파이프라인 | Schema 필수 CLI 값 | 핵심 조건부 입력 |
|---|---|---|
| `nf-core/rnaseq` | `input`, `outdir` | `genome` 또는 `fasta` + annotation, samplesheet의 strandedness |
| `nf-core/scrnaseq` | `input`, `outdir` | aligner에 맞는 `protocol`, reference 또는 사전 생성 index |
| `nf-core/atacseq` | `input`, `outdir` | `genome` 또는 `fasta` + annotation, peak calling용 genome size 정보 |
| `nf-core/sarek` | `step`, `outdir` | 새 실행의 `input`, reference, 실행 목적에 맞는 `tools`; WES/targeted 설정 |

`outdir`은 실행 시스템이 정할 수 있으므로 사용자 의도에서 LLM이 추출해야 하는
필드로 볼 필요는 없다. 반대로 `organism`은 Nextflow의 직접 필수 파라미터는 아니지만
올바른 reference bundle을 선택하기 위한 SEQUORA 도메인 입력으로 유지할 수 있다.

모든 실제 실행에는 컨테이너·Conda·기관 설정 등에 맞는 Nextflow `-profile` 선택이
필요하다. `-r <VERSION>`은 Schema 파라미터는 아니지만 재현성을 위해 release를
고정하는 용도로 강하게 권장된다.

## 1. nf-core/rnaseq

공식 스키마: [nextflow_schema.json](https://github.com/nf-core/rnaseq/blob/master/nextflow_schema.json)  
입력 스키마: [assets/schema_input.json](https://github.com/nf-core/rnaseq/blob/master/assets/schema_input.json)  
사용 문서: [docs/usage.md](https://github.com/nf-core/rnaseq/blob/master/docs/usage.md)

### 실행 파라미터

| 파라미터 | 분류 | 조건과 의미 |
|---|---|---|
| `--input` | Schema 필수 | samplesheet CSV 경로 |
| `--outdir` | Schema 필수 | 결과 디렉터리 |
| `--genome` | reference 선택지 | 등록된 reference bundle을 사용할 때 지정 |
| `--fasta` | 조건부 필수 | `--genome`을 사용하지 않을 때 필요 |
| `--gtf` | 조건부 필수 | `--genome`을 사용하지 않을 때 기본 annotation으로 필요 |
| `--gff` | 대체 입력 | `--gtf`가 없을 때 사용할 수 있는 GFF/GFF3 annotation |

공식 usage는 최소 reference 요구사항을 FASTA와 GTF로 설명한다. GFF를 사용하는
경우 파이프라인 내부에서 필요한 형식으로 변환되는 경로를 확인해야 한다.

### samplesheet 필수 열

| 열 | 필수 여부 | 설명 |
|---|---|---|
| `sample` | 필수 | 공백 없는 sample ID |
| `fastq_1` | 필수 | read 1 FASTQ |
| `strandedness` | 필수 | `auto`, `forward`, `reverse`, `unstranded` 중 하나 |
| `fastq_2` | 조건부 | paired-end이면 필요하고 single-end이면 비울 수 있음 |

### SEQUORA에서 확인할 값

- `design.samplesheet_ref` 또는 dataset registry에서 해석 가능한 입력 위치
- reference bundle 또는 `fasta`와 annotation의 조합
- samplesheet 안의 `strandedness`
- paired-end라면 `fastq_2` 존재 여부
- differential expression의 condition/contrast는 Nextflow 시작 자체의 공통 필수값이
  아니라 후속 분석 설계값으로 별도 취급

## 2. nf-core/scrnaseq

공식 스키마: [nextflow_schema.json](https://github.com/nf-core/scrnaseq/blob/master/nextflow_schema.json)  
입력 스키마: [assets/schema_input.json](https://github.com/nf-core/scrnaseq/blob/master/assets/schema_input.json)  
사용 문서: [docs/usage.md](https://github.com/nf-core/scrnaseq/blob/master/docs/usage.md)

### 실행 파라미터

| 파라미터 | 분류 | 조건과 의미 |
|---|---|---|
| `--input` | Schema 필수 | samplesheet CSV 경로 |
| `--outdir` | Schema 필수 | 결과 디렉터리 |
| `--aligner` | 기본값 있음 | 기본값은 `simpleaf`; 선택한 도구가 reference 요구사항을 결정 |
| `--protocol` | 조건부 필수 | Cell Ranger의 auto-detect를 제외한 aligner에서는 수동 지정 필요 |
| `--genome` | reference 선택지 | 등록된 iGenomes/reference bundle 사용 |
| `--fasta` | 조건부 필수 | `--genome` 또는 호환되는 사전 생성 index가 없을 때 필요 |
| `--gtf` | 조건부 필수 | genome에서 transcript 정보를 만들 때 사용하는 annotation |
| `--transcript_fasta` + `--txp2gene` | 조건부 조합 | Simpleaf에 transcript FASTA를 직접 주는 경우 둘을 함께 제공 |
| aligner별 index | 대체 입력 | `simpleaf_index`, `star_index`, `kallisto_index` 등 선택한 aligner에 맞게 제공 가능 |

기본 aligner가 `simpleaf`인데 `protocol`의 기본 표기는 `auto`다. 공식 help text는
Cell Ranger 이외의 aligner에서 protocol을 직접 지정하라고 명시하므로, 기본 실행에서도
chemistry/protocol을 확인하는 편이 안전하다.

### samplesheet 필수 열

| 열 | 필수 여부 | 설명 |
|---|---|---|
| `sample` | 필수 | sample ID |
| `fastq_1` | 필수 | 일반적으로 barcode/UMI가 들어 있는 read 1 |
| `fastq_2` | 필수 | 일반적으로 transcript read |
| `expected_cells` | 선택 | 예상 세포 수; 필수 열은 아님 |
| `fastq_barcode` | 조건부 | 별도 barcode FASTQ를 사용하는 입력 방식에서 필요 |
| `sample_type`, `feature_type` | 조건부 | multiome 또는 feature 유형을 구분하는 경로에서 사용 |

### SEQUORA에서 확인할 값

- `protocol`/chemistry와 aligner 조합
- samplesheet에 `fastq_1`, `fastq_2`가 모두 있는지
- reference bundle, 생성용 FASTA/GTF 또는 호환되는 prebuilt index 중 어느 경로인지
- `expected_cells`는 유용하지만 공통 필수값으로 강제하지 않음
- batch, donor, condition은 과학적 설계와 후속 통합 분석에 중요하지만 기본
  Nextflow Schema의 공통 필수 파라미터와는 구분

## 3. nf-core/atacseq

공식 스키마: [nextflow_schema.json](https://github.com/nf-core/atacseq/blob/master/nextflow_schema.json)  
사용 문서: [docs/usage.md](https://github.com/nf-core/atacseq/blob/master/docs/usage.md)

### 실행 파라미터

| 파라미터 | 분류 | 조건과 의미 |
|---|---|---|
| `--input` | Schema 필수 | samplesheet CSV 경로 |
| `--outdir` | Schema 필수 | 결과 디렉터리 |
| `--genome` | reference 선택지 | 등록된 reference bundle 사용 |
| `--fasta` | 조건부 필수 | `--genome`을 사용하지 않을 때 필요 |
| `--gtf` | 조건부 필수 | `--genome`을 사용하지 않을 때 기본 annotation으로 필요 |
| `--gff` | 대체 입력 | GTF가 없을 때 사용할 annotation |
| `--read_length` | 조건부 | `macs_gsize` 계산 또는 사전 계산값 선택에 사용 |
| `--macs_gsize` | peak calling 조건 | 알려진 bundle 값이나 계산 가능한 정보가 없으면 직접 제공 |
| `--with_control` | 조건부 | control을 peak calling에 사용할 때 활성화 |

`macs_gsize`를 얻을 수 없는 reference에서 관련 값이 없으면 MACS2 peak calling과
differential analysis가 건너뛰어질 수 있다. 따라서 파이프라인 실행 자체가 아니라
**peak 결과를 원하는 실행**의 조건부 필수값으로 봐야 한다.

### samplesheet 필수 열

| 열 | 필수 여부 | 설명 |
|---|---|---|
| `sample` | 필수 | 실험 그룹/sample 이름 |
| `fastq_1` | 필수 | read 1 FASTQ |
| `fastq_2` | 열 필수, 값은 조건부 | paired-end면 값 필요; single-end는 빈 값 가능 |
| `replicate` | 필수 | 생물학적 replicate 번호; replicate가 없어도 `1` 사용 |
| `control` | `--with_control`일 때 필요 | 연결할 control sample 이름 |
| `control_replicate` | `--with_control`일 때 필요 | 연결할 control replicate 번호 |

### SEQUORA에서 확인할 값

- reference 선택 경로와 peak calling에 필요한 genome size 정보
- read layout에 따른 `fastq_2` 존재 여부
- 각 sample의 `replicate`; 재시퀀싱 lane과 생물학적 replicate를 혼동하지 않음
- control 사용 시 `with_control`, `control`, `control_replicate`의 일관성

## 4. nf-core/sarek

공식 스키마: [nextflow_schema.json](https://github.com/nf-core/sarek/blob/master/nextflow_schema.json)  
입력 스키마: [assets/schema_input.json](https://github.com/nf-core/sarek/blob/master/assets/schema_input.json)  
사용 문서: [docs/usage.md](https://github.com/nf-core/sarek/blob/master/docs/usage.md)

### 실행 파라미터

| 파라미터 | 분류 | 조건과 의미 |
|---|---|---|
| `--step` | Schema 필수, 기본값 있음 | 시작 단계; 기본값은 `mapping` |
| `--outdir` | Schema 필수 | 결과 디렉터리 |
| `--input` | 새 분석에서 실질 필수 | 생략 시 `outdir`에서 restart 입력을 찾음; index만 만들 때는 `false` 가능 |
| `--genome` | 기본 reference 선택 | 현재 master 기본값은 `GATK.GRCh38` |
| `--fasta` | 조건부 필수 | `--genome`을 사용하지 않을 때 최소 reference 입력 |
| `--tools` | 실행 목적상 필요 | variant caller 또는 annotation tool 선택 |
| `--wes` | WES/패널 조건 | exome 또는 panel 입력일 때 해당 설정 활성화 권장 |
| `--intervals` | WES/targeted 조건 | target BED/interval list; 문서에서 WES/targeted에 제공하도록 권장 |
| `--no_intervals` | 대체 동작 | interval 사용·자동 생성을 끌 때 지정; 일부 도구와 호환되지 않음 |

Sarek은 reference index, FASTA index, dictionary 등을 FASTA에서 만들 수 있으므로
모두를 사용자 필수 입력으로 볼 필요는 없다. 반면 특정 caller나 annotation 도구는
dbSNP, VEP cache, plugin 자료 등 별도 reference를 요구할 수 있으므로 `--tools`가
정해진 후 추가 검증해야 한다.

### samplesheet 핵심 열과 입력 방식

| 열 | 필수 여부 | 설명 |
|---|---|---|
| `patient` | 항상 필수 | 환자/개체 ID |
| `sample` | 항상 필수 | 생물학적 sample ID |
| `lane` | mapping 입력에서 조건부 | sequencing lane ID |
| `fastq_1` 또는 `spring_1` | FASTQ/Spring 시작 시 조건부 | read 1 입력 |
| `fastq_2` 또는 `spring_2` | paired-end일 때 조건부 | read 2 입력; read 1 없이 단독 사용 불가 |
| `bam`/`bai` 또는 `cram`/`crai` | 중간 단계 시작 시 조건부 | 선택한 `step`에 맞는 정렬 입력과 index |
| `status` | 값은 선택, 의미상 중요 | `0` normal, `1` tumor; 생략 시 `0` |
| `sex` | 선택 | 기본 `NA`; 일부 CNV 분석에서 사용 |

Tumor-normal pair는 같은 `patient`, 서로 다른 `sample`, 각각 `status=1`과
`status=0`으로 표현한다. `status`가 Schema상 선택이라고 해서 somatic 설계에서도
생략해도 된다는 의미는 아니다. 생략하면 normal 기본값이 적용되므로 tumor 분석에서는
실행 전 명시적으로 확인해야 한다.

### SEQUORA에서 확인할 값

- WGS, WES, targeted 중 assay와 `wes`/`intervals`의 일관성
- 시작 `step`과 실제 입력 형식(FASTQ, BAM, CRAM, VCF)의 일치
- germline, tumor-only, tumor-normal 중 분석 mode
- somatic이면 patient/sample/status 관계
- 원하는 결과에 맞는 `tools` 선택과 도구별 추가 reference
- 기본 `GATK.GRCh38`을 모든 organism에 적용하지 않도록 reference를 명시적으로 검증

## IntentSpec과 deterministic validation의 경계

| 값 | LLM 추출 | 후속 코드 검증 |
|---|---|---|
| 분석 유형 | 사용자 표현에서 추출 | 지원 pipeline인지 확인 |
| dataset ID | 문자 그대로 추출 | registry에서 실제 입력/samplesheet로 해석 |
| organism | 명시된 값만 추출 | reference와 호환되는지 확인 |
| reference | 명시된 경우 추출 | bundle 또는 파일 존재·호환성 확인 |
| protocol/chemistry | 명시된 경우 추출 | scRNA-seq aligner와 호환되는지 확인 |
| strandedness | 명시된 경우 추출 | RNA-seq samplesheet 값과 형식 확인 |
| replicate/control/status | 명시된 경우 추출 | samplesheet 관계와 번호 규칙 확인 |
| `outdir`, index 생성, 기본 tool | LLM이 만들 필요 없음 | RunSpec builder 또는 실행 설정에서 결정 |

따라서 IntentSpec에서 값이 없다고 해서 모든 Nextflow 선택 파라미터를
`unresolved`로 추가하면 안 된다. 먼저 dataset registry와 samplesheet에서 확인하고,
선택된 pipeline과 실행 경로에 실제로 필요한 값만 deterministic validator가 부족한
항목으로 반환하는 구조가 적절하다.

## 적용 전에 남은 확인

1. SEQUORA가 실제로 고정할 nf-core release를 결정한다.
2. 각 release의 `nextflow_schema.json`과 `assets/schema_input.json`을 다시 저장하거나
   CI에서 검사해 master 변경의 영향을 막는다.
3. SEQUORA의 dataset registry가 samplesheet, reference, protocol 정보를 어디까지
   보유하는지 확인한다.
4. `IntentSpec.design`과 `RunSpec`에서 위 값을 어떤 키로 표현할지 합의한다.
5. Sarek은 지원할 caller/annotation 도구 범위를 먼저 줄인 뒤 도구별 조건부 입력을
   별도 validation 규칙으로 추가한다.

