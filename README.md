# MLX LoRA → Ollama Pipeline

Apple Silicon 노트북 한 대에서 LoRA/QLoRA 학습부터 병합, 양자화, Ollama 배포, 평가까지 끝까지 해 본 프로젝트입니다.
"같은 메모리라면 큰 모델을 양자화할까, 작은 모델을 그대로 쓸까"와 "LoRA는 어떤 가중치 위에서 학습해야 하나"를 실험으로 확인했습니다.

> 사례: 자연어 분석 요청을 JSON(`IntentSpec`)으로 바꾸는 작업. 생명과학 분석 에이전트 **SEQUORA**의 의도 해석 단계를 작은 로컬 모델로 대체할 수 있는지 보려고 시작했습니다.
> 프롬프트 기반 평가는 [llm-structured-extraction-eval](https://github.com/ghks331/llm-structured-extraction-eval)에 있습니다.

## 흐름

```text
학습 데이터 작성·검수 → MLX 채팅 형식 변환 → LoRA / QLoRA 학습 → 어댑터 테스트
→ 원본과 병합(fuse) → 양자화 → Ollama 등록 → 같은 평가기로 비교
```

- **데이터**: 논문과 nf-core·ENCODE 공식 문서를 바탕으로 직접 만든 실습 데이터(학습 120, 검증 32, 테스트 32)입니다. 평가셋 문장은 학습에 쓰지 않았습니다.
- **모델**: Qwen3-0.6B, Qwen3-4B (bf16과 MLX 2·3·4bit 양자화)
- **환경**: Apple M3 Pro 18GB, MLX(mlx-lm), Hugging Face PEFT(MPS)
- **평가**: temperature 0, thinking off. `exact`는 6개 필드가 모두 정답과 같은 비율입니다.

## 결과

### 1. 양자화 + QLoRA: 메모리 4.5배 절약, 정확도 유지

모든 어댑터를 같은 설정(rank 8, q/v projection, 240 iters)으로 학습했습니다. 테스트 32건.

| 모델 + 어댑터 | 가중치 | exact | 핵심 4필드 | 생성 속도 |
|---|---:|---:|---:|---:|
| Qwen3-4B bf16 + LoRA (기준) | 8.05 GB | 17/32 | 27/32 | 10.7 tok/s |
| **Qwen3-4B 3bit + QLoRA** | **1.77 GB** | **17/32** | **27/32** | **22.2 tok/s** |
| Qwen3-4B 4bit + QLoRA | 2.27 GB | 14/32 | 25/32 | 20.9 tok/s |
| Qwen3-0.6B bf16 + LoRA | 1.19 GB | 16/32 | 24/32 | 57.2 tok/s |

### 2. bf16에서 학습한 LoRA를 양자화 모델에 옮겨 붙이면 무너짐

| 같은 4B 3bit 모델 | exact | 형식 유효 |
|---|---:|---:|
| LoRA 없음 | 0/32 | – |
| bf16에서 학습한 LoRA를 그대로 붙임 | **0/32** | 3% |
| 3bit 위에서 직접 학습 (QLoRA) | **17/32** | 100% |

LoRA 보정값은 bf16 가중치를 기준으로 맞춰진 아주 작은 값인데, 3bit 양자화의 반올림 오차가 그보다 커서 학습 효과가 묻혔습니다. 4bit에 옮겨 붙였을 때는 10/32였습니다.
자세한 내용은 [양자화 비교 결과 페이지](docs/qwen3-quantization-comparison.html)에 있습니다.

### 3. 실패 사례만 모아 재학습하면 다른 곳이 망가짐

4B LoRA가 틀린 패턴 19건만으로 재학습했습니다.

| | 원본 LoRA | 실패 사례로 재학습 |
|---|---:|---:|
| exact | 17/32 | 18/32 |
| unresolved 필드 | 21/32 | **27/32** |
| dataset_ids 필드 | 32/32 | **24/32** |
| 분석 유형 미정 사례 | 4/4 | **0/4** |

전체 점수는 1건 늘었지만, 7건이 고쳐지는 동안 6건이 새로 틀렸습니다. 틀린 8건은 재학습 데이터에 있던 `FB-*` 형식 ID를 그대로 복사했습니다. 재학습 데이터의 분포가 그대로 출력에 새어 나온 것입니다.

### 4. 그 밖에

- **재시도는 형식만 고침**: 스키마 검증에 실패하면 최대 2번 다시 생성하게 했더니 형식 유효는 30→32건이 됐지만 exact는 17건 그대로였습니다.
- **0.6B에서 PEFT 방식 비교** (QLoRA, RsLoRA, QDoRA, QPiSSA): 모두 exact 0~2/32로 낮았고, eval loss와 exact가 일관되게 움직이지 않았습니다.
- **LoRA 없는 기본 모델**은 5종 모두 `unresolved` 필드를 빠뜨려 exact가 0이었습니다. 2bit 모델은 JSON을 하나도 만들지 못했습니다.

## 배운 점

- **LoRA는 실제로 배포할 가중치 위에서 학습해야 합니다.** 같은 3bit 모델이 학습 방식만 바꿔 0/32에서 17/32가 됐습니다.
- **같은 메모리 예산이면 큰 모델을 양자화해서 QLoRA로 학습하는 쪽이 작은 원본 모델과 같거나 조금 나았습니다.** 다만 속도가 중요하면 0.6B도 좋은 선택입니다. 차이는 1건이고 속도는 2.6배입니다.
- **어려운 사례에서는 모델 크기보다 학습 데이터가 상한을 정하고 있었습니다.** 테스트 25~32번에서 4B bf16은 5/8, 3bit QLoRA는 1/8, 0.6B는 0/8이었고, 3bit QLoRA와 0.6B가 맞힌 사례도 거의 같았습니다.
- **피드백 학습에는 정상 사례를 함께 넣어야 합니다.** 실패 사례만으로는 그 데이터의 ID 형식과 편향까지 함께 배웁니다.
- **loss는 이 작업의 품질 지표로 쓸 수 없었습니다.** 4bit QLoRA는 val loss가 가장 낮았지만(0.011) exact는 3bit(0.020, 17/32)보다 낮은 14/32였습니다. 구조화 출력은 필드 하나만 틀려도 실패라서, 실제 평가기로 측정해야 합니다.

## 한계

- 테스트가 32건이라 1~3건 차이는 통계적으로 구분되지 않습니다. 3bit가 4bit보다 높게 나온 것도 노이즈로 봅니다.
- 단일 작업, 단일 모델 계열(Qwen3), 단일 seed입니다.
- MLX affine 양자화만 다뤘습니다. Ollama GGUF(Q4_K_M 등)에서는 결과가 다를 수 있습니다.
- 실습용 소규모 데이터라서, 운영 수준의 정확도 근거로 쓰지 않습니다.

## 실행

```bash
uv sync --dev
uv run python -m pytest -q                              # 120 tests
bash scripts/run_quantization_comparison.sh             # 실험 1: 양자화 + 기본 모델
bash scripts/run_quantization_lora_comparison.sh        # 실험 2: bf16 LoRA 이식
bash scripts/run_quantization_qlora_comparison.sh       # 실험 3: QLoRA 학습 + 비교
```

데이터 생성부터 Ollama 등록까지 단계별 명령은 [docs/USAGE.md](docs/USAGE.md)에 있습니다.
모델 가중치, 어댑터, 실행 결과(`artifacts/`, `adapters/`, `merged_model/`, `outputs/`)는 용량 때문에 저장소에 올리지 않았습니다.

## 구성

```text
data/source*/           직접 작성·검수한 학습 데이터 (버전별)
data/mlx*/              MLX 학습 형식으로 변환한 데이터
data/eval/              평가셋 (학습에 쓰지 않음)
prompts/                시스템 프롬프트 버전
configs/                MLX LoRA/QLoRA 설정, configs/hf/ 는 PEFT 방식별 설정
scripts/                데이터 생성, 학습, 병합, 양자화, Ollama 등록, 평가
src/intent_pipeline/    공통 평가 계약과 채점기
experiments/sequora_s2_4b/  실제 S2 입력 형식 데이터로 LoRA vs QLoRA를 비교한 실험 설정
docs/                   양자화 비교 결과 페이지, 단계별 실행 가이드
```

| 문서 | 내용 |
|---|---|
| [EVALUATION_RESULTS.md](EVALUATION_RESULTS.md) | 실험별 결과 표와 비교 가능 범위 |
| [EXPERIMENT_GUIDE.md](EXPERIMENT_GUIDE.md) | 모델·데이터·학습 방식을 바꿀 때 고칠 파일과 명령 |
| [UNIFIED_ARCHITECTURE.md](UNIFIED_ARCHITECTURE.md) | 평가기 구조 |
| [STRUCTURED_RETRY_AND_FEEDBACK.md](STRUCTURED_RETRY_AND_FEEDBACK.md) | 재시도와 피드백 수집 설계 |
| [PROJECT_NOTES.md](PROJECT_NOTES.md) | 진행 기록 |
