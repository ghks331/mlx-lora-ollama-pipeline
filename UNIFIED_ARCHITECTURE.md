# 통합 Intent 추출 실험 구조

`ollama_intent_eval`은 별도의 운영 애플리케이션이 아니라 프롬프트 기반 Ollama
평가 하네스였다. 따라서 이 프로젝트를 기준으로 필요한 계약·평가 기능만 통합했다.
외부 프로젝트의 결과 파일, 캐시, 실행 산출물은 가져오지 않는다.

## 역할 분리

```text
공통 파이프라인
  계약(IntentSpec) → 프롬프트 → provider → 검증 → 채점

provider
  Ollama: JSON Schema format을 지원하는 API 호출
  MLX: 로컬 모델/LoRA adapter 생성

실험 계층
  LoRA 학습, repair loop, feedback 수집, adapter 비교

데이터 계층
  data/eval: 평가 전용
  data/source*: 학습 원본
  data/source_feedback: 검수된 보강 학습 원본
```

## 가져온 것

- `src/intent_pipeline/contracts.py`: Pydantic IntentSpec 계약
- `src/intent_pipeline/cases.py`: JSONL 평가 케이스 검증/로딩
- `src/intent_pipeline/scoring.py`: 범용 점수와 SEQUORA policy 점수 분리
- `src/intent_pipeline/ollama_provider.py`: Ollama JSON Schema 호출
- `src/intent_pipeline/prompt_registry.py`: 이 저장소의 `prompts/intent-v21.txt`를
  공통 활성 프롬프트로 사용
- `data/eval/`: 기존 평가 프로젝트의 케이스와 검수 노트만 복사

## 가져오지 않은 것

- 이전 Ollama 실행 결과와 summary
- 외부 프로젝트의 `__pycache__`, 가상환경, 잠금되지 않은 산출물
- 기존 Ollama adapter의 도메인별 자동 후처리 정규식
- LangGraph/운영 애플리케이션 코드

자동 후처리를 가져오지 않은 이유는 모델의 raw 출력과 규칙 보정 결과를 분리해
측정하기 위해서다. 규칙이 모델 성능을 숨기지 않도록 먼저 범용 점수를 기록한다.

## 실행

평가 의존성 설치:

```bash
uv sync --extra eval
```

Ollama 모델 평가:

```bash
bash scripts/evaluate_ollama.sh qwen3.5:9b
```

직접 실행:

```bash
uv run --extra eval python scripts/evaluate_ollama_unified.py \
  --cases data/eval/cases_generalization.jsonl \
  --model qwen3.5:9b \
  --output outputs/ollama/qwen35_generalization.jsonl
```

결과에는 다음 두 점수가 함께 기록된다.

- `general`: 특정 pipeline alias에 의존하지 않는 IntentSpec 추출 점수
- `policy`: SEQUORA canonical analysis/organism 정책 점수

MLX 평가도 같은 개념으로 확장할 수 있지만, 현재 `evaluate_mlx_graph.py`는 직접
생성 API와 adapter 로딩을 사용하므로 공통 점수 모듈을 연결하는 후속 작업이 남아
있다. 우선 공통 계약과 Ollama 평가부터 단일 저장소에 정리했다.
