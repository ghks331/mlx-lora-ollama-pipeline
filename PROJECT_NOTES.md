# SEQUORA IntentSpec 로컬 LLM·LoRA 실험 정리

이 문서는 이 저장소에서 지금까지 진행한 작업과 앞으로의 실험 방향을 정리한 기록이다. 나중에 이 프로젝트를 포트폴리오, 기술 블로그, 연구 노트 또는 면접 설명 자료로 활용할 수 있도록 문제 정의, 설계 판단, 데이터셋 버전, 한계와 다음 단계를 함께 기록한다.

## 1. 프로젝트 목적

이 프로젝트의 목적은 사용자의 생물정보학 분석 요청을 SEQUORA의 구조화된 `IntentSpec` JSON으로 변환하는 로컬 LLM 파이프라인을 실험하는 것이다.

입력은 자연어 요청과 구조화된 보조 정보다.

```text
request_text
selected_dataset_ids
confirmed_answers
```

출력은 다음과 같은 형태의 단일 JSON 객체다.

```json
{
  "analysis_type": "rnaseq",
  "dataset_ids": ["DATASET-001"],
  "organism": "human",
  "design": {
    "condition": "tumor",
    "control": "normal",
    "params": {
      "reference": "GRCh38"
    }
  },
  "unresolved": [],
  "confidence": {}
}
```

현재 지원하려는 분석 유형은 다음 네 가지다.

- `rnaseq`: bulk 또는 일반 RNA sequencing
- `scrnaseq`: single-cell RNA sequencing 또는 transcriptomics
- `atacseq`: ATAC-seq 또는 chromatin accessibility 분석
- `sarek`: WES, WGS, variant analysis/calling

이 모델은 분석을 실행하거나 scientific validation을 대신하는 모델이 아니다. 사용자의 의도를 구조화하고, 실행 전 deterministic component가 사용할 수 있는 후보를 만드는 역할을 목표로 한다.

## 2. 처음의 접근 방식

초기에는 작은 Apple Silicon 로컬 모델에 QLoRA를 적용해 자연어를 곧바로 완성된 `IntentSpec` JSON으로 변환하려 했다.

초기 흐름은 다음과 같았다.

```text
사용자 요청
  ↓
Qwen3 0.6B 4-bit + LoRA
  ↓
IntentSpec JSON
  ↓
MLX adapter 테스트
  ↓
adapter fuse 및 Ollama 등록
```

현재 기본 MLX 설정은 다음 모델과 조건을 사용한다.

- 모델: `mlx-community/Qwen3-0.6B-4bit`
- 학습 방식: LoRA
- rank: 8
- scale: 16.0
- dropout: 0.05
- target modules: `self_attn.q_proj`, `self_attn.v_proj`
- 최대 길이: 1536
- 학습 목적: 전체 workflow가 작동하는지 확인하는 실습용 실험

이 설정은 production-quality 정확도를 주장하기 위한 것이 아니라, 데이터 준비부터 adapter 학습, 테스트, 병합, Ollama 등록까지 전체 흐름을 검증하기 위한 작은 baseline이다.

## 3. 현재까지 구현된 것

### 3.1 데이터 검증 및 MLX 변환

`scripts/prepare_data.py`가 사람이 검토할 수 있는 source JSONL을 읽고 다음을 수행한다.

- JSONL 문법 검증
- 각 사례의 필수 키 검증
- `expected` 스키마 검증
- split 간 `case_id` 중복 검사
- split 간 `request_text` 중복 검사
- `selected_dataset_ids`와 정답 dataset ID 일치 검사
- prompt 버전과 SHA-256 기록
- MLX chat format으로 변환

생성되는 chat record는 다음 역할 순서를 따른다.

```text
system → user → assistant
```

모델 입력에는 source 추적용 메타데이터를 넣지 않고, 다음 정보만 전달한다.

- prompt version
- request text
- selected dataset IDs
- confirmed answers

`source_ids`, `analysis_family`, `evidence_note` 같은 메타데이터는 데이터의 근거와 검토를 위해 보존하지만 모델에는 노출하지 않는다.

### 3.2 테스트 및 정적 검증

현재 테스트는 다음 영역을 다룬다.

- 원본 사례의 스키마와 split 독립성
- MLX chat record 생성
- prompt manifest 생성
- source-backed dataset 생성 규칙
- scenario dataset의 균형과 중복 방지
- HF 평가 함수와 training config

주요 실행 명령은 다음과 같다.

```bash
uv sync --dev
uv run pytest
uv run ruff check .
uv run python scripts/prepare_data.py
```

### 3.3 학습 및 배포 workflow

현재 저장소에는 다음 workflow가 준비되어 있다.

```bash
bash scripts/train.sh
bash scripts/test_adapter.sh
bash scripts/fuse.sh
bash scripts/register_ollama.sh
```

Hugging Face 계열 비교 실험도 별도로 구성되어 있다.

```bash
uv run python scripts/train_hf.py --config configs/hf/qlora.json
uv run python scripts/train_hf.py --config configs/hf/rslora.json
uv run python scripts/train_hf.py --config configs/hf/qdora.json
uv run python scripts/train_hf.py --config configs/hf/qpissa.json
```

여기서 QLoRA, rsLoRA, QDoRA, QPiSSA는 동일한 training condition을 최대한 유지하고 adapter 방식의 차이를 비교하기 위한 실험 축이다.

## 4. 데이터셋 버전별 정리

### 4.1 `data/source`

초기 기본 데이터셋이다. 분석 유형, dataset ID, organism, 모호성, correction, reference 등을 다루는 소규모 사례가 들어 있다.

- 약 20건 규모
- 스키마와 pipeline의 기본 동작 검증용
- 실제 학습용으로는 너무 작음

대표 패턴:

- 일반 RNA-seq 요청
- RNA-seq와 ATAC-seq 사이의 미결정 상태
- 명시적인 correction
- organism 충돌
- reference 입력
- paired-end 미정
- workflow/out-of-scope 요청

### 4.2 `data/source_v2`

source-backed 후보 데이터셋이다. 단일 질문과 다단계 확인 시나리오를 결합하는 구조다.

- 시나리오 60개
- direct QA 120개
- 변환 후 총 300개
- 변환 split: train 240, valid 30, test 30
- 네 분석 유형별 75개

주요 목적은 다음과 같다.

- progressive clarification
- confirmed answer 우선순위
- 명시적 unknown
- 다중 dataset
- 실험 설계 입력
- missing core field
- unchosen alternative
- ambiguous analysis

단, 이 데이터는 논문과 공식 문서를 근거로 새로 작성한 합성 데이터다. 논문 저자가 검증한 정답 데이터가 아니며, 도메인 전문가 검토가 필요하다.

### 4.3 `data/source_v3_compact`

v2의 비교 실험을 위해 중복과 반복 패턴을 줄인 버전이다.

- 시나리오 및 direct case를 줄여 통제된 비교에 적합
- 패턴과 분석 유형의 조합을 균형 있게 유지
- HF 설정의 현재 `data_dir`가 이 버전을 가리킴

이 버전은 자연스러운 실사용 일반화보다는, adapter 방법 간 조건 통제를 위한 기준선에 가깝다.

### 4.4 `data/source_v4_scenarios`

현재 가장 현실적인 후보 데이터셋이다. 기존처럼 동일한 문장 템플릿에 pipeline 이름만 바꾸는 방식이 아니라, 분석 목적과 입력 맥락을 먼저 정하고 각 사례를 개별적으로 작성했다.

구성:

- train 72개
- valid 12개
- test 12개
- 총 96개
- `rnaseq`, `scrnaseq`, `atacseq`, `sarek` 각각 24개

포함된 사례 축:

- 비교 분석
- library protocol
- developmental series
- plant stress
- confirmed organism
- confirmed reference
- confirmed expected cells
- confirmed intervals
- workflow boundary
- prompt injection
- multiline request
- natural language goal

좋은 점:

- 요청문이 모두 고유함
- dataset ID가 사용자 문장에 노출되지 않음
- 분석 유형별 균형이 맞음
- source metadata와 사용자 입력이 분리됨
- workflow 요청과 실제 분석 요청을 구분하는 사례가 있음

제한:

- 대부분 single-turn 사례임
- 총 96건으로는 작은 모델 학습에 충분한 다양성이 부족함
- 합성 사례이므로 실제 사용자의 표현 분포를 보장하지 않음
- `design.params`의 계약이 실제 SEQUORA 실행 계약과 일치하는지 도메인 검토가 필요함
- manifest 상태가 `requires_domain_review_before_training`임

## 5. 접근 방식에 대한 재평가

처음에는 “LLM이 자연어를 완성된 IntentSpec으로 변환하도록 LoRA 학습”하는 방향이었다. 그러나 이 문제를 분석한 결과, 모든 책임을 모델에 맡기는 방식은 적절하지 않다는 결론에 도달했다.

이 작업에는 두 종류의 문제가 섞여 있다.

### 모델이 잘해야 하는 문제

- 자연어 분석 표현 정규화
- 한국어·영어 혼합 표현 이해
- correction 해석
- 분석 유형 선택
- condition/control 의미 추출
- 모호한 표현에서 어떤 필드를 비워둘지 판단

### 코드가 맡아야 하는 문제

- `selected_dataset_ids` 복사
- `confirmed_answers` 우선 적용
- 허용된 enum 검증
- JSON schema 검증
- 빈 필드와 `unresolved` 일관성 검사
- 실제 dataset 존재 여부 확인
- reference와 organism의 호환성 검증
- pipeline 필수 파라미터 검증
- RunSpec 생성과 실행 제어
- 승인, 재시작, 상태 확인 같은 workflow 동작

따라서 LLM은 최종 판정자나 실행자가 아니라 자연어 의미를 구조화된 후보로 변환하는 semantic parser로 두는 것이 적절하다.

## 6. 새로 정한 목표 아키텍처

앞으로는 다음과 같은 hybrid architecture를 목표로 한다.

```text
사용자 요청
  ↓
규칙 기반으로 확실한 구조화 정보 추출
  ↓
애매한 자연어만 LLM/LoRA에 전달
  ↓
제한된 중간 표현 또는 IntentSpec 후보 생성
  ↓
JSON schema 및 정책 검증
  ↓
필요하면 재질문
  ↓
실행 가능한 RunSpec 생성
```

권한은 다음처럼 분리한다.

| 구성 요소 | 역할 |
|---|---|
| 규칙 기반 코드 | 최종 권위, 검증, 보정, 실행 제어 |
| 기본 LLM | 자연어 의미 해석과 후보 생성 |
| LoRA | 반복적으로 실패하는 자연어 해석 패턴 보완 |
| pipeline validator | 실제 실행 가능성 및 필수 입력 검사 |

중요한 원칙은 LLM 출력이 곧바로 실행되지 않는다는 것이다.

## 7. LoRA를 적용할 때의 새 방향

0.6B 모델에게 전체 IntentSpec을 한 번에 생성시키는 대신 작업을 쪼갠다.

### 7.1 분석 유형 분류

```json
{
  "analysis_type": "rnaseq",
  "ambiguous": false
}
```

### 7.2 슬롯 추출

```json
{
  "organism": "mouse",
  "condition": "drug-treated",
  "control": "untreated",
  "unresolved": []
}
```

### 7.3 코드의 최종 조립

모델은 제한된 중간 표현을 만들고, 최종 `IntentSpec`은 deterministic component가 조립한다.

잠재적으로 분리할 수 있는 adapter는 다음과 같다.

- `intent_type_lora`: 분석 유형 분류
- `slot_extractor_lora`: organism, condition, control, reference 등 추출
- `ambiguity_lora`: 충돌, 미정, correction 판단

처음부터 여러 adapter를 만들 필요는 없다. 실제 baseline 실패가 가장 많은 한 영역부터 적용한다.

## 8. 더 큰 로컬 모델 비교 계획

현재 0.6B 모델은 전체 workflow를 가볍게 검증하는 데 적합하지만, 복합적인 자연어 의미 해석에는 한계가 있을 수 있다. 따라서 모델 크기도 실험 변수로 둔다.

최소 비교 축은 다음과 같다.

```text
0.6B base
0.6B + LoRA
3B급 양자화 모델
3B급 + LoRA
7B급 양자화 모델
7B급 + LoRA
```

모델 비교 시에는 다음 조건을 가능한 한 동일하게 유지한다.

- 동일한 prompt version
- 동일한 source split
- 동일한 holdout test
- 동일한 JSON schema
- 동일한 deterministic post-processing
- 동일한 평가 지표

더 큰 모델을 사용하면 LoRA가 필요 없어질 수도 있다. 반대로 큰 모델도 특정 표현에서 반복적으로 실패한다면 그 실패만 모아 LoRA를 적용한다.

## 9. 평가 지표

전체 exact match만 보면 개선 원인을 알 수 없으므로 필드별로 평가한다.

- JSON schema 통과율
- 전체 `IntentSpec` exact match
- `analysis_type` 정확도
- `dataset_ids` 정확도
- `organism` 정확도
- `design` 정확도
- `unresolved` 정확도
- correction 처리 정확도
- confirmed answer 우선 적용 정확도
- workflow/out-of-scope 분류 정확도
- prompt injection 무시율

특히 다음 두 지표를 분리해야 한다.

1. 모델이 의미를 잘못 이해한 경우
2. 의미는 맞지만 JSON 형식이 깨진 경우

두 번째 문제는 LoRA보다 constrained decoding, parser, 후처리로 해결하는 편이 적합하다.

## 10. 앞으로의 실험 순서

### 단계 1: baseline

현재 prompt를 사용해 base model만으로 평가한다.

- 0.6B 모델
- JSON schema 또는 grammar 제약
- deterministic validator
- 기존 test와 별도 holdout 사용

### 단계 2: 실패 분류

실패 사례를 다음 분류로 기록한다.

- 분석 유형 실패
- organism 실패
- design 추출 실패
- correction 실패
- unresolved 실패
- confirmed answer 우선순위 실패
- JSON 형식 실패
- workflow boundary 실패

### 단계 3: 모델 크기 비교

같은 prompt와 평가 코드로 3B 또는 7B급 양자화 모델을 비교한다.

### 단계 4: 좁은 LoRA

가장 많이 반복되는 semantic failure만 학습 사례로 만든다. 전체 JSON을 무작정 늘리지 않고, 실패 유형별로 데이터셋을 구성한다.

### 단계 5: hybrid pipeline 구현

규칙 기반 추출, LLM fallback, schema validator, 재질문 흐름을 코드로 분리한다.

### 단계 6: 실제 문장 수집

합성 데이터만 늘리지 말고, 실제 사용자가 표현할 법한 요청을 검토 가능한 형태로 추가한다. 외부 평가셋을 복사하지 않고, 실제 실패 양상을 보존한 새 사례를 작성해야 한다.

## 11. 현재 결론

LoRA를 하지 않는 것이 목표가 아니라, LoRA의 책임 범위를 좁히는 것이 목표다.

현재의 가장 합리적인 방향은 다음과 같다.

> 확정적이고 검증 가능한 부분은 규칙 기반 코드로 처리하고, 작은 로컬 LLM은 자연어 의미 해석과 정규화에 사용한다. 기본 모델이 반복적으로 실패하는 의미 해석 패턴만 LoRA로 보완한다.

따라서 현재 `data/source_v4_scenarios`를 바로 최종 학습 데이터로 확정하지 않는다. 먼저 baseline과 더 큰 로컬 모델을 비교하고, 실제 실패 사례를 기준으로 필요한 LoRA 데이터만 추가한다.

## 12. 주의사항

- 이 프로젝트의 작은 데이터셋은 production 정확도 근거가 아니다.
- 합성 사례의 정답은 domain expert review 전까지 잠정적이다.
- 외부 평가셋이나 SEQUORA 저장소의 데이터를 복사하지 않는다.
- 모델이 pipeline validation이나 실행 승인을 대신하도록 학습시키지 않는다.
- LoRA adapter는 학습에 사용한 base model revision과 정확히 맞아야 한다.
- generated artifacts와 evaluation 결과는 source 데이터와 구분한다.
- 데이터셋을 바꿀 때 prompt version, manifest, split, 평가 결과를 함께 기록한다.

## 13. 현재 상태 요약

현재는 구현 방향을 재정의한 상태다.

- 기존 데이터 검증·변환 workflow는 준비됨
- 여러 source dataset 버전이 준비됨
- MLX LoRA와 HF adapter 비교 workflow가 준비됨
- 기존 MLX 기본 모델은 Qwen3 0.6B 4-bit였으나, 표준 LoRA 실험 모델은 Qwen3-4B로 변경함
- v4 dataset은 실사용 시나리오 후보지만 domain review 필요
- 표준 LoRA와 4비트 계열을 구분하는 HF training 경로를 추가함
- `configs/hf/lora.json`은 양자화 없는 표준 LoRA 기준선임
- 4B 표준 LoRA의 메모리 부담을 줄이기 위해 batch size 1, gradient accumulation 16, max length 1024를 적용함
- PyTorch MPS가 감지되지 않을 때 CPU로 조용히 fallback하지 않고 중단하도록 변경함
- Apple Silicon용 `mlx-community/Qwen3-4B-bf16` 표준 LoRA 경로를 추가함
- 다음 작업은 표준 LoRA baseline과 더 큰 모델의 비교
- 이후 실패 사례에 기반해 hybrid parser와 좁은 LoRA를 구현할 예정

## 14. 두 저장소의 역할 분리

현재 Desktop에는 관련 저장소가 두 개 있다.

### `ollama_lora_practice`

학습과 adapter 생성의 주 저장소로 사용한다.

- source 데이터셋 생성 및 검증
- MLX 학습
- 표준 LoRA 및 QLoRA 비교
- adapter 저장과 평가
- base model과 adapter의 호환성 기록

### `ollama_intent_eval`

모델·프롬프트·Ollama 결과를 비교하는 평가 저장소로 유지한다.

- dev, holdout, challenge, generalization 평가셋
- Ollama 모델 호출
- JSON schema 검증
- 결정론적 후처리 전후 비교
- field별 점수와 latency 기록

`ollama_intent_eval`의 holdout, challenge, generalization 케이스는 학습 데이터로 복사하지 않는다. 학습 결과의 일반화 성능을 확인하는 평가 자료이기 때문이다. 학습용 source는 `ollama_lora_practice` 안에서 별도로 관리하고, 학습된 모델을 Ollama에 등록한 뒤 평가 저장소에서 모델명만 지정해 비교한다.

이번 단계에서는 두 저장소의 코드를 섞지 않았다. 먼저 표준 LoRA adapter를 생성하고, 그 결과를 Ollama 모델로 연결한 뒤 평가 저장소의 동일한 테스트 절차로 baseline과 비교한다.

### 14.1 권장 실행 순서

```bash
# 저장소 루트에서 실행
uv sync --dev --group hf
uv run python scripts/prepare_data.py \
  --source-dir data/source_v3_compact \
  --output-dir data/mlx_v3_compact
uv run python scripts/train_hf.py --config configs/hf/lora.json
uv run python scripts/evaluate_hf.py --config configs/hf/lora.json
```

그 다음 adapter 병합 또는 Ollama 등록을 별도로 진행하고, 평가 저장소에서 다음을 비교한다.

```text
base model
base model + prompt
LoRA model + prompt
더 큰 로컬 모델 + prompt
```

표준 LoRA의 첫 비교는 기존 QLoRA 비교와 같은 `mlx_v3_compact` 데이터셋을 사용한다. 이렇게 해야 양자화 효과와 adapter 학습 효과를 분리할 수 있다. 이후 v4 시나리오 데이터셋을 시험할 때는 별도 config와 별도 run 이름을 사용하고, QLoRA를 비교할 때는 같은 model revision, dataset, prompt, seed, rank, 학습률과 평가셋을 유지해야 한다.

## 15. 품질 개선 실험 트랙

전체 작업은 “LLM의 품질을 높이는 방법”이라는 하나의 목표 아래 두 개의 실험
트랙으로 정리한다.

```text
트랙 1:
프롬프트·검증·LoRA가 의미 추출 품질을 개선하는가?

트랙 2:
개선된 모델을 양자화해도 품질이 얼마나 유지되는가?
```

두 트랙의 결과가 섞이지 않도록 모델 revision, prompt, 평가셋, 채점기, retry 정책을
항상 함께 기록한다.

### 15.1 트랙 1 — 프롬프트·검증·LoRA

#### 목표와 문제 정의

자연어 분석 요청과 `confirmed_answers`, 선택된 데이터셋 정보를 입력받아 다음
`IntentSpec` JSON을 출력한다.

```text
analysis_type
dataset_ids
organism
design
unresolved
confidence
```

LLM은 자연어의 사실, 모호성, 충돌, 확인 답변을 해석한다. pipeline 선택, 파일
검증, 실행 승인, RunSpec 생성은 후속 deterministic component의 책임으로 분리한다.

품질은 다음 축으로 평가한다.

- JSON/schema valid rate
- 전체 exact match rate
- field별 정확도
- `unresolved` 판단 정확도
- `general` 추출 점수와 SEQUORA `policy` 점수
- retry를 포함한 latency

#### 프롬프트 엔지니어링

초기 `intent-v20`을 보존하고, UI/API의 `selected_dataset_ids`를 지원하는
`intent-v21`을 활성화했다. 프롬프트에는 다음 규칙을 점진적으로 반영했다.

- 모든 필드를 독립적으로 판단
- confirmed answer는 해당 필드만 덮어쓰기
- dataset ID는 입력값을 그대로 복사
- 선택되지 않은 대안은 임의로 고르지 않기
- 명시되지 않은 값을 추측하지 않기
- 분석 유형과 workflow action 구분
- 모호·충돌 값은 `unresolved`로 표시
- 사용자 입력의 prompt injection 무시

초기 `ollama_intent_eval`에서는 여러 Ollama 모델과 dev, holdout, challenge,
generalization, pipeline design 케이스를 반복 평가했다. 이후 필요한 계약·케이스·
채점 기능을 `src/intent_pipeline/`와 `data/eval/`로 통합했다.

#### JSON Schema와 검증

Ollama 경로에서는 `IntentSpec.model_json_schema()`를 API `format`으로 전달한다.
MLX 직접 생성은 토큰 단위 JSON Schema 강제가 아니므로 다음 재시도 그래프를 추가했다.

```text
generate
  → JSON parse
  → schema/policy validate
  → 오류가 있으면 repair prompt
  → 재생성
  → 최종 결과와 실패 사례 저장
```

검증은 다음 두 층으로 나눈다.

- 범용 계약 검증: JSON 객체, 필수 키, 타입, 추가 키
- IntentSpec policy 검증: unresolved 위치, resolved/unresolved 모순,
  canonical design 경로

모델이 스스로 고친 결과는 자동으로 정답 데이터로 승격하지 않는다. 자동 결과는
review queue에 저장하고, 사람이 확인한 결과만 feedback 학습 데이터로 사용한다.

#### 0.6B QLoRA 실습

처음에는 `Qwen3-0.6B-4bit`로 MLX LoRA/QLoRA 전체 흐름을 확인했다.

```text
data/source
→ MLX chat JSONL
→ LoRA adapter
→ adapter test
→ adapter fuse
→ Ollama 등록
```

목적은 production 정확도 주장이 아니라 데이터 준비부터 Ollama 배포까지의 기술
흐름을 검증하는 것이었다.

#### 4B 표준 LoRA

더 큰 모델에서는 다음 경로를 시도했다.

- HF `Qwen/Qwen3-4B`: macOS MPS를 사용하지 못해 CPU 로딩 문제가 발생
- MLX `mlx-community/Qwen3-4B-bf16`: Apple Silicon 표준 LoRA 학습 성공
- 데이터: `data/mlx_v3_compact`
- adapter: `adapters/mlx_qwen3_4b`

이 단계에서는 base model을 양자화하지 않고 LoRA만 적용해 LoRA 효과와 양자화
효과를 분리할 수 있는 기준선을 만들었다.

#### 실패 사례 보강 학습

첫 4B 평가에서 발견한 오류를 일반화해 `data/source_feedback/`에 19건을 추가했다.

- `unresolved`의 위치
- confirmed answer 이후 unresolved 제거
- `design.paired_end`와 `design.params.*` 경로 구분
- `chemistry`, `assay` 등 canonical 필드명
- biological replicates와 variant mode 미정 판단

별도 adapter `adapters/mlx_qwen3_4b_feedback`를 학습했다.

#### 트랙 1 결과

원본 4B LoRA와 feedback LoRA를 동일한 32건 holdout으로 비교했다.

| 지표 | 원본 LoRA | Feedback LoRA | 변화 |
|---|---:|---:|---:|
| exact match | 53.1% | 56.3% | +3.1%p |
| schema valid | 100% | 96.9% | -3.1%p |
| analysis_type | 100% | 87.5% | -12.5%p |
| dataset_ids | 100% | 75.0% | -25.0%p |
| organism | 100% | 100% | 유지 |
| design | 87.5% | 93.8% | +6.3%p |
| unresolved | 65.6% | 84.4% | +18.8%p |

보강 사례가 목표로 한 `unresolved`와 `design`은 좋아졌지만, dataset ID 복사와
모호한 analysis type에서 회귀가 발생했다. 실패 유형만 좁게 추가하면 데이터 분포가
치우치고 기존 능력을 잃을 수 있으므로, 다음 feedback 학습에는 기존 정상 사례와
다양한 ID 복사·분석 유형 미정 사례를 함께 넣어야 한다.

#### 다음 트랙 1 실험

1. 기존 정상 사례와 feedback 사례를 혼합한다.
2. `VI-*`, `MP-*`, `FA-*`, `CY-*` 등 다양한 dataset ID를 그대로 복사하는 사례를 추가한다.
3. 분석 유형이 실제로 미정인 사례를 추가해 빈 `analysis_type` 회귀를 막는다.
4. 낮은 학습률·적은 iteration·feedback 비율을 비교한다.
5. base, 원본 LoRA, feedback LoRA를 같은 dev/holdout/challenge에 평가한다.
6. MLX도 Ollama와 같은 general/policy 채점기를 사용하도록 연결한다.

### 15.2 트랙 2 — 양자화 품질 연구

#### 목적

양자화는 모델의 의미 능력을 학습하는 방법이 아니라, 기존 가중치를 더 적은 비트로
표현해 실행 비용을 줄이는 방법이다.

```text
LoRA   = 모델 행동을 학습해 개선
양자화 = 모델을 작고 빠르게 변환
```

먼저 BF16 또는 FP16 병합 모델을 품질 기준점으로 만들고, 같은 모델을 여러 정밀도로
변환한다. 그래야 LoRA 효과와 양자화 효과를 섞지 않을 수 있다.

#### 기준 모델과 변환 후보

현재 기준 모델은 다음과 같다.

```text
base: Qwen3-4B-bf16
adapter: adapters/mlx_qwen3_4b 또는 adapters/mlx_qwen3_4b_feedback
```

비교 후보는 다음이다.

```text
BF16 → FP16 또는 고정밀 GGUF → Q8 → Q6 → Q5 → Q4_K_M
```

Ollama에서 이미 받은 `qwen3:0.6b`, `llama3:8b`, `ministral-3:8b`,
`qwen3.5:9b` 등은 모델 크기와 양자화의 관계를 이해하기 위한 참고 모델이다.
정확한 통제 비교에는 같은 base model, revision, prompt, 평가셋이 필요하다.

#### 기본 실험

먼저 다음 고정밀 모델을 평가한다.

```text
Qwen3-4B-bf16 base
Qwen3-4B-bf16 + LoRA
Qwen3-4B-bf16 + feedback LoRA
```

그 다음 동일한 병합 모델에서 Q8, Q5, Q4를 생성하고 각각 별도 Ollama 이름으로
등록한다.

```text
sequora-intent-bf16
sequora-intent-q8
sequora-intent-q5
sequora-intent-q4
```

모든 모델은 동일한 `data/eval` dev, generalization, challenge와 고정 holdout을
사용한다. prompt, temperature, max tokens, retry 횟수, 채점 기준도 고정한다.

#### 기록할 지표

품질:

- JSON/schema valid rate
- exact match rate
- `analysis_type`, `dataset_ids`, `organism`, `design`, `unresolved` 정확도
- general score와 SEQUORA policy score

시스템 비용:

- 모델 파일 크기
- Ollama 로딩 시간
- 첫 토큰까지 시간
- 전체 응답 시간과 tokens/sec
- 최대 메모리 사용량
- retry 포함/미포함 latency

#### 연구 질문

1. 어떤 판단이 양자화에 취약한가?
   - `unresolved` 생략
   - dataset ID 변형
   - `design.params` 위치 오류
   - confirmed answer override 실패
2. 품질과 모델 크기의 Pareto 최적 지점은 Q4, Q5, Q8 중 어디인가?
3. 일반 calibration 데이터와 IntentSpec 실패 사례 calibration 중 어느 쪽이 품질을
   더 잘 보존하는가?
4. attention만 Q8로 유지하거나 마지막 레이어만 Q8로 유지하는 혼합 정밀도가
   전체 Q4보다 나은가?
5. `BF16 → LoRA → 병합 → Q4`와 `BF16 → Q4 → QLoRA`의 차이는 무엇인가?

#### 양자화 전후 오류 분석

다음 사례를 별도 수집한다.

```text
BF16 pass → Q4 fail
```

오류를 schema, dataset ID, analysis type, organism, unresolved, design 경로,
confirmed answer override로 분류한다. 양자화 모델의 출력은 우선 오류 분석용
evidence로만 사용하고, 학습 보강은 트랙 1의 검수 절차를 따른다.

#### 현재 상태와 최소 실험

현재 트랙 2는 설계 단계다.

- Ollama에 여러 양자화 모델이 다운로드되어 있음
- 로컬 manifest에서 모델 파일 크기를 확인할 수 있음
- 4B BF16 LoRA adapter는 학습 완료
- 4B adapter 병합 및 Q4/Q5/Q8 비교는 아직 남아 있음
- 기존 0.6B fuse/register 스크립트는 4B 경로와 분리해야 함

처음에는 아래 네 조건만 비교한다.

```text
1. Qwen3-4B-bf16 + LoRA
2. 동일 병합 모델 Q8
3. 동일 병합 모델 Q5
4. 동일 병합 모델 Q4_K_M
```

| 모델 | 크기 | schema | exact | unresolved | latency | 메모리 |
|---|---:|---:|---:|---:|---:|---:|
| BF16 | - | - | - | - | - | - |
| Q8 | - | - | - | - | - | - |
| Q5 | - | - | - | - | - | - |
| Q4_K_M | - | - | - | - | - | - |

이 표를 기준으로 가장 작지만 품질 손실이 허용되는 실제 배포 후보를 선택한다.

## 16. 2026-10-29 실행 코드 호환성·안정성 개선

이번 작업은 학습 기법이나 데이터 내용을 바꾸기 전에 평가와 실행 기반을 점검한 것이다.
MLX/HF/Ollama 평가기, HF 학습·QPiSSA 준비, 데이터 생성·검증, 셸 진입점과 테스트를
검토했다. 새로운 학습이나 실모델 벤치마크를 수행한 것은 아니므로, 아래 변경만으로
정답률이나 추론 속도가 얼마나 개선됐다고 주장하지 않는다.

### 16.1 MLX 기본 모델 비교와 재시도

- 두 MLX 평가기의 `--adapter-path`를 선택 인자로 변경했다. 생략하면 기본 모델을
  평가하므로 같은 모델·프롬프트·데이터에서 LoRA 효과를 비교할 수 있다.
- 평가 데이터가 비었거나 chat/reference 형식이 잘못되면 모델을 로딩하기 전에 실패한다.
- 예측은 건별 저장한다. 중단된 실행은 summary의 `status: running`, 완료한 실행은
  `status: completed`로 구분한다. 중단 결과 자동 재개 기능은 아직 없다.
- 재시도 대화에 이전 assistant 응답을 넣어 역할이 올바르게 교대하도록 수정했다.
- 동일한 잘못된 응답이 연속되면 재시도를 중지하고 `stop_reason`에 기록한다.
  현재 temperature 0의 생성에서는 동일 입력을 다시 보내는 낭비를 줄인다.
- graph summary에 `first_attempt_exact_match_rate`, `validation_pass_rate`를 추가했다.
  `schema_valid_rate`는 출력 모양 검사이고, `validation_pass_rate`는 선택한 검증
  모드까지 통과했는지를 뜻한다. 의미적 정답률인 exact match와는 별개다.
- `--validation-mode general`은 도메인 필드 허용 목록을 적용하지 않는다.
  기본값 `domain`은 기존 제한을 유지한다. 타입 검사, 중복 unresolved, 이미 값이
  있는 design 경로의 unresolved 충돌 검사는 두 모드에서 유지한다.
- 프롬프트에 명시된 `samplesheet_ref`, `resource_profile`을 허용 목록에 추가했다.
  잘못된 unresolved 원소 타입, null params, 비정상 confidence로 인한 예외도 방지했다.

프로젝트 루트에서 기본 모델 기준선을 만드는 예:

```bash
uv run python scripts/evaluate_mlx_graph.py \
  --model mlx-community/Qwen3-4B-bf16 \
  --test-data data/mlx_v3_compact/test.jsonl \
  --output-dir outputs/mlx/base_4b_general_no_retry \
  --validation-mode general --max-retries 0
```

같은 명령에 `--adapter-path adapters/mlx_qwen3_4b`를 추가하고 output-dir를
별도 경로로 지정하면 LoRA 조건이 된다. `--max-retries 2`로 재시도 조건을 비교한다.
모드, 프롬프트, 평가셋, 토큰 제한은 비교 조건 사이에서 고정한다.
이미 실패 분석과 데이터 개선에 사용한 평가셋은 개발용으로 취급하고, 최종 성능은
학습·프롬프트 수정에 사용하지 않은 별도 test로 확인한다.

### 16.2 Ollama 실행과 평가

- 매 요청마다 만들던 HTTP client를 평가 전체에서 재사용한다.
- 기본 생성 옵션을 temperature 0, seed 0으로 명시하고 결과에 기록한다.
  `--temperature`, `--seed`, `--num-predict`로 변경할 수 있다.
- 건별 결과를 즉시 flush하여 중단 전까지 완료한 예측을 남긴다.
- 프롬프트 버전은 공통 registry를 참조한다.
- 셸 스크립트는 실행한 현재 디렉터리와 무관하게 프로젝트 경로를 기준으로 동작한다.
- 순서를 무시하는 dataset_ids/unresolved 비교에서 중복 원소를 정답으로 처리하던
  문제를 수정했다. 따라서 과거 점수와 비교할 때 scorer 변경을 기록해야 한다.

### 16.3 HF와 QPiSSA

- HF와 MLX의 JSON 파싱·형식 점수 계산을 공유해 두 구현의 차이를 줄였다.
- HF 평가에 inference mode를 적용하고 예측을 건별 flush한다.
- 원본 QPiSSA 어댑터는 분해된 residual 모델, standard LoRA로 변환된 어댑터는
  원래 base 모델에 연결하도록 수정했다. 서로 바꿔 연결하면 올바른 모델이 아니다.
- tokenizer는 저장된 adapter tokenizer가 있으면 우선 사용한다.
- 학습 어댑터 초기화와 PiSSA의 무작위 SVD 전에 seed를 적용한다.
- 설정의 양수 정수, 유한 숫자, 경로와 target_modules를 사전 검사한다.
- CPU의 PiSSA 분해는 float32를 사용한다. 실제 지원 장치와 메모리는 별도로
  확인해야 하며, MLX와 HF의 bitsandbytes 양자화 경로를 동일하게 취급하지 않는다.
- HF 양자화 경로는 설치된 bitsandbytes가 MPS 지원을 선언하지 않으면 모델 로딩 전에
  안내 오류를 낸다. 지원 선언만으로 실제 NF4 학습 성공까지 보장하지는 않는다.

### 16.4 데이터 준비와 확인 범위

- 모든 split을 검증한 뒤 생성 파일을 기록한다. 뒤쪽 split의 오류 때문에
  앞쪽 split만 갱신되는 문제를 방지했다.
- `selected_dataset_ids`가 없는 입력과 명시적으로 `[]`인 입력을 구분한다.
- canonical source에서 빈 split을 거부하고, 테스트 출력은 임시 디렉터리에 생성한다.
- 검수 패킷의 구식 필드 경로와 README의 v4 준비 명령 경로를 수정했다.
- 모델 다운로드·학습 없이 단위/통합 테스트, HTTP mock, 셸 실행 경로,
  데이터 생성 재현성을 확인한다. 원본 학습·평가 데이터 내용은 변경하지 않았다.

검증 명령(기존 HF 환경도 유지하는 명시적 dependency 선택):

```bash
uv run --extra eval --group hf --dev pytest -q
uv run --extra eval --group hf --dev ruff check .
```

이번 실행에서는 위 명령을 `--offline`으로 수행해 **108개 테스트 통과**, Ruff 통과를
확인했다. MLX graph와 HF 평가의 CLI 도움말·모듈 실행도 확인했다.

남은 검증은 실제 장치에서 기본 모델/LoRA와 재시도 유무를 비교하는 것이다.
이번 변경은 새로운 PiSSA 학습 옵션이나 MLX QPiSSA 구현을 추가한 작업은 아니다.

