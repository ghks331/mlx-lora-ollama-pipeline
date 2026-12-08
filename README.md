# Local QLoRA practice for SEQUORA IntentSpec

이 프로젝트는 Apple Silicon에서 로컬 모델과 LoRA adapter로 다음 전체 흐름을
연습하기 위한 독립 프로젝트다.

```text
별도 학습 데이터 검토
→ MLX 채팅 데이터 생성
→ QLoRA 학습
→ LoRA 어댑터 테스트
→ 원본과 어댑터 병합
→ INT4 양자화 및 Ollama 등록
→ 통합 IntentSpec 평가기로 비교
```

`Qwen3-0.6B`의 점수는 운영 모델 선택에 사용하지 않는다. 여기서 확인할 것은
학습부터 Ollama 배포까지 기술적인 흐름이 끝까지 동작하는지다.

## 통합 구조

- SEQUORA 저장소를 수정하지 않는다.
- 별도 평가 프로젝트 `ollama_intent_eval`에서 필요한 평가 계약·케이스·채점
  기능만 이 저장소에 통합했다. 상세한 경계는 `UNIFIED_ARCHITECTURE.md`를 본다.
- `data/eval/cases_*.jsonl`을 학습에 사용하지 않는다.
- 이 프로젝트의 `data/source`는 실습 전용으로 새로 만든 데이터다.
- 기존 프롬프트 `intent-v20`은 보존하고, UI/API가 전달하는
  `selected_dataset_ids`를 지원하는 `intent-v21`을 활성화했다.

## 파일 흐름

| 경로 | 역할 | 직접 수정 여부 |
|---|---|---|
| `data/source/*_cases.jsonl` | 사람이 검토할 요청과 정답 | 수정 가능 |
| `prompts/intent-v21.txt` | 학습에 사용할 활성 시스템 프롬프트 | 실제 Agent 적용 시 별도 동기화 필요 |
| `scripts/prepare_data.py` | 소스 검증 및 MLX 형식 생성 | 보통 수정하지 않음 |
| `data/mlx/*.jsonl` | MLX-LM이 실제로 읽는 생성 데이터 | 직접 수정 금지 |
| `configs/qlora.yaml` | 작은 모델 QLoRA 설정 | 실험 시 수정 가능 |
| `adapters/` | 학습된 LoRA 보정값 | 자동 생성 |
| `merged_model/` | 원본과 LoRA를 합친 모델 | 자동 생성 |
| `Modelfile` | 병합 모델을 Ollama에 등록하는 설정 | 필요할 때 수정 |

통합 Ollama 평가는 `scripts/evaluate_ollama.sh` 또는
`scripts/evaluate_ollama_unified.py`를 사용한다. 결과는 `outputs/ollama/`에 저장된다.
지금까지 저장된 MLX, HF, Ollama 결과의 비교 범위와 유형별 분석은
`EVALUATION_RESULTS.md`에 기록한다.
생명과학 전문가에게 전달할 실제 공개 데이터셋 기반 요청 사례는
`DOMAIN_REVIEW_CASES.md`에 정리한다. 이 사례집은 학습·평가 데이터가 아니다.

## 1. 먼저 사용자가 검토할 것

다음 세 파일의 `request_text`와 `expected`가 논리적으로 맞는지 확인한다.

```text
data/source/train_cases.jsonl
data/source/valid_cases.jsonl
data/source/test_cases.jsonl
```

특히 다음을 확인한다.

- 명시하지 않은 값을 정답에 넣지 않았는가
- 선택되지 않은 대안을 임의로 선택하지 않았는가
- 빈 `analysis_type`, `dataset_ids`, `organism`이 `unresolved`와 일치하는가
- 모호한 design은 `design.<key>`로 표시했는가
- 실제 평가셋의 문장이나 정답을 복사하지 않았는가

현재 데이터는 12/4/4건뿐이다. 전체 절차를 실행하기 위한 최소 샘플이지,
일반화 성능을 확보하기 위한 학습셋이 아니다.

## 논문·공식 문서 기반 300건 후보 데이터

기존 20건은 그대로 보존하고 `data/source_v2`에 별도 후보 데이터셋을 두었다.
대표 논문과 nf-core/ENCODE 공식 문서에서 파이프라인별 입력·설계 축을 정한 뒤,
이를 바탕으로 세 개 turn을 포함한 시나리오 60개와 단일 질문·정답형 120건을
구성했다. 변환 단계에서 시나리오를 180개 상태로 펼쳐 총 300개의 학습 예시가 된다.

```bash
.venv/bin/python scripts/build_sourced_dataset.py
.venv/bin/python scripts/prepare_data.py \
  --source-dir data/source_v2 \
  --output-dir data/mlx_v2
```

출처와 검토 기준은 `data/source_v2/DATASET_CARD.md`, 전체 서지는
`data/source_v2/sources.json`에서 확인한다. `scenarios.jsonl`은 한 줄에 전체
시나리오 하나, `direct_qa.jsonl`은 한 줄에 질문·정답 하나를 저장한다.

`configs/qlora.yaml`은 아직 기존 `data/mlx`를 가리킨다. 300건의 정답과 실제
IntentSpec/RunSpec 필드 계약을 검수하기 전에는 새 데이터로 학습 설정을 바꾸지 않는다.

### 반복도를 낮춘 학습 후보

`source_v2`의 300건은 비교 기준으로 보존한다. 표면 표현만 달라지는 단일 질문과
역할이 겹치는 시나리오를 학습에 과도하게 반복하지 않도록
`data/source_v3_compact` 후보를 별도로 생성한다.

```bash
.venv/bin/python scripts/build_compact_dataset.py
.venv/bin/python scripts/prepare_data.py \
  --source-dir data/source_v3_compact \
  --output-dir data/mlx_v3_compact
```

compact 버전은 시나리오 48개를 3단계 상태 144건으로 펼치고, 파이프라인별로
서로 다른 판단 유형의 단일 질문을 10건씩만 유지한다. 최종 구성은 184건이며
학습 120건, 검증 32건, 테스트 32건이다. 네 파이프라인은 각각 46건으로 같다.
수를 맞추기 위한 유사 문장보다 누락·모호성·충돌·정정·설계 필드처럼 서로 다른
판단 유형을 우선한다. 이 버전 역시 도메인 검수 전에는 실제 학습 설정의 기본값으로
사용하지 않는다.

### 시나리오 중심 일반화 후보

`data/source_v4_scenarios`는 패턴과 파이프라인의 전체 조합을 생성하지 않고, 논문과
nf-core 문서가 뒷받침하는 서로 다른 연구 목적을 먼저 작성한 데이터셋이다. 한 줄이
하나의 완전한 요청과 IntentSpec이며, 여러 확인 단계로 확장하지 않는다.

```bash
uv run python scripts/build_scenario_dataset.py
uv run python scripts/prepare_data.py \
  --source-dir data/source_v4_scenarios \
  --output-dir data/mlx_v4_scenarios
```

전체 96건은 학습 72건, 검증 12건, 테스트 12건으로 나뉘며 네 분석 유형을 각각
24건 포함한다. 모든 요청문은 고유하고, 내부 dataset ID는 사용자 문장에 나타나지
않는다. 구성 원칙과 검토 범위는
`data/source_v4_scenarios/DATASET_CARD.md`에서 확인한다. 기존 v3는 통제된 패턴
기준선으로 보존하며, v4도 도메인 검토 전에는 학습 설정의 기본값으로 바꾸지 않는다.

## 2. 환경 설치

인터넷 연결이 필요하다. 프로젝트 루트에서 실행한다.

```bash
# 저장소 루트에서 실행
uv sync --dev
```

MLX-LM과 `Qwen3-0.6B-4bit`는 이후 명령에서 다운로드된다.

## 3. 데이터 생성과 정적 검증

```bash
uv run python scripts/prepare_data.py
uv run pytest
uv run ruff check .
```

성공하면 다음 파일이 생긴다.

```text
data/mlx/train.jsonl
data/mlx/valid.jsonl
data/mlx/test.jsonl
data/mlx/manifest.json
```

## 4. 학습 전 기준선 기록

Ollama 앱을 실행한 상태에서 다음을 실행한다.

```bash
bash scripts/evaluate_baseline.sh
```

이 기준선은 학습 효과를 대략 확인하기 위한 것이다. Ollama 기본 모델과 MLX
체크포인트의 양자화 방식이 다를 수 있으므로 엄밀한 모델 비교로 해석하지 않는다.

## 5. QLoRA 학습

```bash
bash scripts/train.sh
```

사용하는 모델이 이미 4비트이므로 MLX-LM은 작은 LoRA 가중치만 학습한다.
완료되면 다음 파일이 생성된다.

```text
adapters/adapters.safetensors
adapters/adapter_config.json
```

학습 로그에서는 training loss뿐 아니라 validation loss도 확인한다. training loss만
내려가고 validation loss가 올라가면 작은 데이터셋을 암기하고 있다는 뜻이다.

## 6. 어댑터 테스트

```bash
bash scripts/test_adapter.sh
```

이 단계는 MLX 환경에서 원본 모델과 어댑터 조합이 정상적으로 로드되는지 확인한다.

## 7. 원본과 LoRA 병합

```bash
bash scripts/fuse.sh
```

`--dequantize`를 사용해 병합 결과를 독립적인 비양자화 모델로 저장한다. 이 파일은
최종 모델이 아니라 Ollama용 배포 양자화를 하기 전 중간 결과다.

## 8. INT4 양자화 및 Ollama 등록

먼저 Ollama 앱을 실행한다. 그다음 다음 명령을 실행한다.

```bash
bash scripts/register_ollama.sh
```

정상적으로 끝나면 모델 이름은 다음과 같다.

```text
sequora-intent-practice:latest
```

현재 Ollama가 MLX Safetensors 검증 단계에서만 거부한다면 원인을 먼저 확인한다.
`--force`는 검증이 잘못된 것이 확인된 경우에만 수동으로 사용한다.

## 9. 기존 평가 하네스로 실행

```bash
bash scripts/evaluate_ollama.sh sequora-intent-practice:latest
```

결과는 기존 평가 프로젝트의 자동 파일명 규칙으로 저장된다. 작은 모델이므로 점수가
낮거나 JSON Schema 실패가 많아도 이상하지 않다. 여기서는 다음을 확인한다.

- 등록된 모델이 Ollama API에서 응답하는가
- `intent-v21`과 JSON Schema를 받을 수 있는가
- 학습 전보다 JSON 형식과 필드 행동이 달라졌는가
- 전체 과정이 재현 가능한가

## 나중에 Qwen3.5-9B로 옮길 때

데이터와 평가 원칙은 유지하고 학습 환경만 외부 NVIDIA GPU용
Transformers/PEFT/TRL로 교체한다. 9B에서 학습한 LoRA는 반드시 9B의 정확히 같은
원본 revision에 병합해야 한다. 이 0.6B 어댑터를 9B 모델에 붙일 수는 없다.

## Hugging Face에서 표준 LoRA와 4비트 학습 방식 비교

기존 Apple Silicon용 MLX 흐름과 별도로 Hugging Face
Transformers/PEFT/TRL 비교 코드를 추가했다. 표준 `lora`는 `Qwen/Qwen3-4B`를 양자화하지 않은 원본 정밀도
모델에 adapter만 붙이는 기준선이고, 나머지 방식은 4비트 학습 경로를 사용한다. 실행 장치는 CUDA, Apple Silicon
MPS, CPU 순서로 자동 선택하며, 네 설정은 모델·데이터·seed·rank·학습률·batch·
epoch가 같다. CPU는 기능 확인용으로만 권장하며 전체 학습은 매우 느릴 수 있다.

```bash
uv sync --dev --group hf

uv run python scripts/prepare_data.py \
  --source-dir data/source_v4_scenarios \
  --output-dir data/mlx_v4_scenarios

uv run python scripts/train_hf.py --config configs/hf/lora.json
uv run python scripts/train_hf.py --config configs/hf/qlora.json
uv run python scripts/train_hf.py --config configs/hf/rslora.json
uv run python scripts/train_hf.py --config configs/hf/qdora.json
```

학습된 표준 LoRA 어댑터의 test split은 다음 명령으로 생성·채점한다. 결과는
`outputs/hf/<method>/evaluation/`에 JSONL 예측과 요약 JSON으로 저장된다.

```bash
uv run --group hf python scripts/evaluate_hf.py \
  --config configs/hf/lora.json

uv run --group hf python scripts/evaluate_hf.py \
  --config configs/hf/qlora.json
```

Apple Silicon에서 PyTorch가 MPS를 감지하지 못하면 표준 HF LoRA는 CPU로 자동 전환하지 않고
즉시 중단한다. 이 경우 Apple Silicon 네이티브 MLX 표준 LoRA 경로를 사용한다.

```bash
bash scripts/train_mlx_lora_4b.sh
bash scripts/test_mlx_lora_4b.sh
```

MLX 경로는 `mlx-community/Qwen3-4B-bf16` 원본 정밀도 모델을 사용한다. `-4bit` 모델이
아니므로 이번 표준 LoRA 실험에서는 양자화를 적용하지 않는다.

MLX test 결과는 다음 위치에 저장된다.

```text
outputs/mlx/qwen3_4b_v3/test_predictions.jsonl
outputs/mlx/qwen3_4b_v3/test_summary.json
```

QPiSSA는 양자화 전에 원본 정밀도 가중치를 분해해야 하므로 두 단계로 실행한다.
CUDA가 있으면 CUDA를 사용하고, 없으면 호환성을 위해 CPU float32에서 SVD를
수행한다. 이후 4비트 학습은 MPS가 있으면 MPS에서 실행된다.

```bash
uv run python scripts/prepare_qpissa.py --config configs/hf/qpissa.json
uv run python scripts/train_hf.py --config configs/hf/qpissa.json
```

- LoRA: 양자화하지 않은 원본 정밀도 모델에 기본 LoRA adapter만 적용하는 기준선
- QLoRA: 기본 LoRA 초기화와 NF4 4비트 기반 모델
- rsLoRA: 같은 조건에서 `use_rslora=True`
- QDoRA: 같은 조건에서 `use_dora=True`
- QPiSSA: `pissa_niter_16`으로 원본 모델을 분해한 뒤 residual 모델을 NF4로 학습

결과는 `outputs/hf/<method>/` 아래에 저장한다. QPiSSA는 원래 어댑터와 함께
일반 기반 모델에 다시 적용할 수 있는 `adapter_standard_lora`도 저장한다. 현재
설정은 과적합 위험을 낮추기 위해 rank 8, 2 epoch, learning rate 5e-5로 시작한다.
개발셋 loss가 악화되면 epoch나 학습률을 늘리지 말고 먼저 중단한다.

