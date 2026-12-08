# LoRA 실험 실행 가이드

이 문서는 이 저장소에서 모델, 데이터셋, 학습 방식 또는 평가 조건을 바꾸고 싶을 때 어떤 파일을 수정하고 어떤 명령을 실행해야 하는지 정리한 실행 매뉴얼이다.

현재 기준 실험의 핵심은 다음과 같다.

```text
표준 LoRA
Qwen/Qwen3-4B
data/mlx_v3_compact
양자화 없음
메모리 절약 설정: batch size 1, gradient accumulation 16, max length 1024
```

Apple Silicon에서 PyTorch의 MPS가 감지되지 않으면 HF 경로는 CPU로 fallback하지 않고 실패한다.
그때는 다음 MLX 네이티브 경로를 사용한다.

```bash
bash scripts/train_mlx_lora_4b.sh
bash scripts/test_mlx_lora_4b.sh
```

MLX test 결과는 다음 위치에 저장된다.

```text
outputs/mlx/qwen3_4b_v3/test_predictions.jsonl
outputs/mlx/qwen3_4b_v3/test_summary.json
```

기존 QLoRA 계열 비교 실험은 별도로 보존한다.

```text
QLoRA / rsLoRA / QDoRA / QPiSSA
Qwen/Qwen3-0.6B
data/mlx_v3_compact
4-bit 양자화
```

## 1. 먼저 구분할 것

이 저장소에는 서로 다른 두 종류의 실행이 있다.

### 표준 LoRA

원본 모델을 양자화하지 않고 LoRA adapter만 학습한다.

```text
Hugging Face base model
  + LoRA adapter
  → adapter 학습
```

설정 파일:

```text
configs/hf/lora.json
```

학습 명령:

```bash
uv run python scripts/train_hf.py \
  --config configs/hf/lora.json
```

평가 명령:

```bash
uv run python scripts/evaluate_hf.py \
  --config configs/hf/lora.json
```

### 4-bit adapter 비교

다음 설정은 4-bit 양자화 기반의 기존 비교 실험이다.

```text
configs/hf/qlora.json
configs/hf/rslora.json
configs/hf/qdora.json
configs/hf/qpissa.json
```

예를 들어 QLoRA 실행:

```bash
uv run python scripts/train_hf.py \
  --config configs/hf/qlora.json

uv run python scripts/evaluate_hf.py \
  --config configs/hf/qlora.json
```

표준 LoRA와 QLoRA는 base model과 메모리 사용 방식이 다르므로, 결과를 비교할 때 학습 방식과 모델 크기를 함께 기록해야 한다.

## 2. 데이터셋을 바꾸고 싶을 때

### 데이터셋 종류

| source directory | 용도 | 특징 |
|---|---|---|
| `data/source` | 기본 검증 | 약 20건, 스키마·기능 확인용 |
| `data/source_v2` | source-backed 비교 | 시나리오와 direct QA, 약 300건 |
| `data/source_v3_compact` | 통제된 비교 | 반복 패턴을 줄인 비교 기준선 |
| `data/source_v4_scenarios` | 자연스러운 실사용 후보 | 4개 분석 유형, 총 96건 |

원본 source는 사람이 검토하는 입력이고, `data/mlx*`는 생성 파일이다. `data/mlx*`를 직접 편집하지 말고 항상 source를 바꾼 뒤 변환한다.

### v3를 사용하는 현재 설정

현재 `configs/hf/lora.json`은 다음을 가리킨다.

```json
"data_dir": "data/mlx_v3_compact"
```

v3를 다시 생성하려면:

```bash
uv run python scripts/prepare_data.py \
  --source-dir data/source_v3_compact \
  --output-dir data/mlx_v3_compact
```

### v4로 바꾸고 싶을 때

먼저 v4를 생성한다.

```bash
uv run python scripts/prepare_data.py \
  --source-dir data/source_v4_scenarios \
  --output-dir data/mlx_v4_scenarios
```

그 다음 사용할 학습 config에서 `data_dir`만 바꾼다.

```json
"data_dir": "data/mlx_v4_scenarios"
```

가능하면 기존 config를 덮어쓰기보다 별도 config를 만든다.

```text
configs/hf/lora_qwen3_4b_v3.json
configs/hf/lora_qwen3_4b_v4.json
```

이렇게 하면 v3와 v4 결과를 나중에 혼동하지 않을 수 있다.

### v2를 사용하는 경우

```bash
uv run python scripts/prepare_data.py \
  --source-dir data/source_v2 \
  --output-dir data/mlx_v2
```

v2는 시나리오가 여러 상태로 확장되므로, 학습 사례 수가 많아진다. 데이터 규모가 커졌다고 성능이 반드시 좋아지는 것은 아니므로 validation과 holdout 결과를 함께 확인해야 한다.

## 3. 모델을 바꾸고 싶을 때

모델은 학습 config의 `model_id`를 수정한다.

현재 표준 LoRA 설정:

```json
"model_id": "Qwen/Qwen3-4B"
```

예시:

```json
"model_id": "Qwen/Qwen3.5-4B"
```

또는:

```json
"model_id": "Qwen/Qwen3.5-9B"
```

모델을 바꿀 때는 반드시 별도 output directory를 사용한다.

```json
"output_dir": "outputs/hf/lora_qwen3_5_4b"
```

추천 설정 예시:

```text
configs/hf/lora.json
  model_id: Qwen/Qwen3-4B
  output_dir: outputs/hf/lora_qwen3_4b

configs/hf/lora_qwen3_5_4b.json
  model_id: Qwen/Qwen3.5-4B
  output_dir: outputs/hf/lora_qwen3_5_4b
```

### 모델 변경 시 같이 확인할 것

- tokenizer가 `apply_chat_template`을 지원하는가
- 현재 Transformers 버전이 모델 architecture를 지원하는가
- `AutoModelForCausalLM`으로 로드되는가
- `target_modules: "all-linear"`가 adapter에 적용되는가
- 모델의 context length가 `max_length`보다 충분한가
- Apple Silicon 통합 메모리에서 양자화 없는 학습이 가능한가
- 모델의 license가 사용 목적에 맞는가

0.6B보다 큰 모델은 표준 LoRA에서도 base weight가 양자화되지 않으므로 메모리 사용량이 크게 증가한다. 4B는 첫 확대 실험으로 적합하지만, 9B는 학습 전 메모리 여유를 확인해야 한다.

## 4. 표준 LoRA 실험을 실행하는 전체 순서

### 4.1 의존성 설치

```bash
# 저장소 루트에서 실행
uv sync --dev --group hf
```

### 4.2 데이터 생성

현재 v3 기준:

```bash
uv run python scripts/prepare_data.py \
  --source-dir data/source_v3_compact \
  --output-dir data/mlx_v3_compact
```

v4 기준:

```bash
uv run python scripts/prepare_data.py \
  --source-dir data/source_v4_scenarios \
  --output-dir data/mlx_v4_scenarios
```

### 4.3 학습

```bash
uv run python scripts/train_hf.py \
  --config configs/hf/lora.json
```

결과 위치:

```text
outputs/hf/lora/
├── adapter/
├── checkpoints/
└── run_manifest.json
```

`run_manifest.json`에서 model, data, seed, rank, learning rate, backend, best metric을 확인한다.

### 4.4 test split 평가

```bash
uv run python scripts/evaluate_hf.py \
  --config configs/hf/lora.json
```

결과 위치:

```text
outputs/hf/lora/evaluation/
├── test_predictions.jsonl
└── test_summary.json
```

확인할 지표:

- `schema_valid_rate`
- `exact_match_rate`
- `field_accuracy.analysis_type`
- `field_accuracy.dataset_ids`
- `field_accuracy.organism`
- `field_accuracy.design`
- `field_accuracy.unresolved`

## 5. 학습 설정에서 자주 바꾸는 항목

### 모델 변경

수정:

```json
"model_id": "Qwen/Qwen3-4B"
```

### 데이터 변경

수정:

```json
"data_dir": "data/mlx_v4_scenarios"
```

### 결과 저장 위치 변경

수정:

```json
"output_dir": "outputs/hf/lora_qwen3_4b_v4"
```

### adapter 크기 변경

수정:

```json
"rank": 16,
"alpha": 16
```

rank를 높이면 표현 용량과 adapter 크기가 증가하지만, 작은 데이터셋에서는 과적합 위험도 커진다. 처음에는 rank 8을 유지한다.

### 학습 횟수 변경

수정:

```json
"epochs": 2.0
```

데이터가 작을 때 epoch를 늘리기 전에 validation loss와 holdout 성능을 확인한다. train loss만 낮아지고 validation이 나빠지면 과적합 가능성이 높다.

### learning rate 변경

수정:

```json
"learning_rate": 0.00005
```

LoRA에서는 보통 작은 learning rate부터 시작한다. 모델을 바꾸면서 learning rate, rank, epoch를 동시에 변경하지 않는다.

### 입력 길이 변경

수정:

```json
"max_length": 2048
```

긴 요청이나 multiline 사례가 잘리는 경우에만 늘린다. 길이를 늘리면 메모리 사용량이 증가한다.

## 6. 변경 조합별 권장 실행법

### 모델만 바꾸는 경우

1. config 복사
2. `model_id`와 `output_dir` 수정
3. 같은 `data_dir` 유지
4. 학습
5. 평가

```bash
cp configs/hf/lora.json configs/hf/lora_qwen3_5_4b.json
```

복사한 파일에서:

```json
"model_id": "Qwen/Qwen3.5-4B",
"output_dir": "outputs/hf/lora_qwen3_5_4b"
```

### 데이터만 바꾸는 경우

1. source 데이터 생성
2. config의 `data_dir` 수정
3. `model_id`와 학습 조건 유지
4. 별도 output directory 사용

```json
"data_dir": "data/mlx_v4_scenarios",
"output_dir": "outputs/hf/lora_qwen3_4b_v4"
```

### 모델과 데이터를 함께 바꾸는 경우

둘 다 바꾸되 결과 경로에 모델과 데이터 버전을 표시한다.

```json
"model_id": "Qwen/Qwen3.5-4B",
"data_dir": "data/mlx_v4_scenarios",
"output_dir": "outputs/hf/lora_qwen3_5_4b_v4"
```

### 학습 방식만 바꾸는 경우

같은 data와 model을 유지하고 config만 바꾼다.

```text
lora.json   → 표준 LoRA, 양자화 없음
qlora.json  → 4-bit QLoRA
rslora.json → 4-bit rsLoRA
qdora.json  → 4-bit QDoRA
```

이 경우 학습 결과를 비교하려면 seed, data, prompt, rank, alpha, epoch, learning rate를 동일하게 유지한다.

## 7. 통합 평가 실행 방법

`ollama_lora_practice`는 adapter 학습과 Ollama/MLX 평가를 함께 담당한다. 공통 계약,
평가셋, 범용·policy 채점은 `src/intent_pipeline/`와 `data/eval/`에 통합되어 있다.

학습 후에는 adapter를 바로 평가 데이터에 섞지 않는다. 먼저 base model과 adapter를 적절한 방식으로 병합·등록한 뒤 Ollama 모델 이름을 만든다.

통합 평가에서 비교하는 대상은 다음과 같다.

```text
base Qwen3.5-9B
base Ministral
base Qwen3-4B
LoRA 적용 Qwen3-4B
```

평가 명령 예시:

```bash
# 저장소 루트에서 실행

uv run --extra eval python scripts/evaluate_ollama_unified.py \
  --cases data/eval/cases_dev.jsonl \
  --model <등록한-ollama-모델명> \
  --output outputs/ollama/<모델명>_dev.jsonl
```

개발 중에는 `cases_dev.jsonl`을 사용하고, `cases_holdout.jsonl`과 `cases_challenge.jsonl`은 회귀 확인용으로만 사용한다. `cases_generalization.jsonl`은 모델과 프롬프트를 고정한 뒤 일반화 확인에 사용한다.

## 8. 실행 전 체크리스트

### 데이터 체크

- source JSONL을 직접 검토했는가
- `train`, `valid`, `test`에 중복 요청이 없는가
- 같은 시나리오가 여러 split에 나뉘지 않았는가
- test 또는 holdout 사례를 train에 넣지 않았는가
- `selected_dataset_ids`가 사용자 문장에 불필요하게 노출되지 않았는가
- `expected`와 `unresolved`가 일관적인가

### 모델 체크

- model ID가 실제 Hugging Face repository와 일치하는가
- tokenizer와 chat template이 동작하는가
- 현재 Transformers 버전이 모델을 지원하는가
- 모델 크기에 비해 메모리가 충분한가
- 이전 run과 output directory가 겹치지 않는가

### 실험 기록 체크

- model ID와 revision을 기록했는가
- dataset directory와 manifest를 기록했는가
- prompt version을 기록했는가
- seed를 기록했는가
- rank, alpha, dropout을 기록했는가
- validation loss와 test summary를 보존했는가

## 9. 자주 하는 실수

### generated data를 직접 수정하는 경우

잘못된 방법:

```text
data/mlx_v4_scenarios/train.jsonl 직접 수정
```

올바른 방법:

```text
data/source_v4_scenarios/*_cases.jsonl 수정
→ prepare_data.py 실행
→ generated data 재생성
```

### adapter output을 재사용하는 경우

서로 다른 model이나 dataset으로 학습하면서 같은 `outputs/hf/lora`를 사용하면 결과를 구분할 수 없다. 모델·데이터 조합마다 output directory를 분리한다.

### 0.6B adapter를 4B 모델에 붙이는 경우

LoRA adapter는 학습한 base model과 정확히 호환되어야 한다. `Qwen3-0.6B` adapter를 `Qwen3-4B`에 연결할 수 없다.

### 모델·데이터·학습률을 한 번에 바꾸는 경우

여러 변수를 동시에 바꾸면 성능 변화의 원인을 알 수 없다. 한 실험에서는 한 축만 바꾸는 것을 우선한다.

## 10. 현재 권장 기본 명령

현재 표준 LoRA 4B 기준:

```bash
# 저장소 루트에서 실행

uv sync --dev --group hf

uv run python scripts/prepare_data.py \
  --source-dir data/source_v3_compact \
  --output-dir data/mlx_v3_compact

uv run python scripts/train_hf.py \
  --config configs/hf/lora.json

uv run python scripts/evaluate_hf.py \
  --config configs/hf/lora.json
```

v4 자연어 시나리오로 전환할 때는 먼저 별도 config를 만들고 `data_dir`와 `output_dir`만 바꾼다. 기존 v3 결과를 덮어쓰지 않는 것이 중요하다.

