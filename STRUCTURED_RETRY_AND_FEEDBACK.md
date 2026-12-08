# 구조화 출력·재시도·피드백 학습 흐름

이 문서는 현재 4B MLX LoRA 실험에 추가한 오류 회복 구조를 설명한다.
기존 폴더를 옮기지 않고 `ollama_lora_practice` 안에서 평가, 재시도, 피드백
수집을 이어간다.

## 핵심 구분

LangGraph는 모델 가중치를 학습시키는 도구가 아니다. 다음 두 층을 분리한다.

```text
런타임 그래프: 생성 → JSON 파싱 → IntentSpec 검증 → 오류 수정 재시도 → 저장
오프라인 학습: 검수된 실패 사례 추가 → MLX LoRA 재학습 → 고정 테스트셋 평가
```

모델이 스스로 만든 수정 결과를 자동으로 정답 데이터로 승격하지 않는다. 그러면
모델의 오류가 다시 학습되어 자기강화될 수 있다. 자동 결과는 피드백 후보이고,
사람이 확인한 결과만 다음 학습셋에 넣는다.

## 현재 구현

- `scripts/structured_loop.py`: 검증 오류와 재시도 프롬프트를 담당한다.
- `scripts/evaluate_mlx_graph.py`: MLX 모델을 대상으로 상태 그래프를 실행한다.
- `tests/test_structured_loop.py`: 검증 및 재시도 프롬프트 테스트다.
- `outputs/.../feedback/review_queue.jsonl`: 실패 사례의 검수 대기열이다.

현재는 LangGraph 패키지에 의존하지 않는 동일한 상태 전이 구조로 구현했다. MLX
학습 환경을 먼저 안정적으로 유지하기 위한 선택이며, 각 단계가 상태를 받고
부분 상태를 반환하므로 나중에 LangGraph `StateGraph` 노드로 교체할 수 있다.

## 실행

```bash
uv run python scripts/evaluate_mlx_graph.py \
  --model mlx-community/Qwen3-4B-bf16 \
  --adapter-path adapters/mlx_qwen3_4b \
  --test-data data/mlx_v3_compact/test.jsonl \
  --output-dir outputs/mlx/qwen3_4b_v3_graph \
  --max-tokens 256 \
  --max-retries 2
```

실패 사례는 다음에 저장된다.

```text
outputs/mlx/qwen3_4b_v3_graph/
├── test_predictions.jsonl
├── test_summary.json
└── feedback/
    ├── review_queue.jsonl
    └── README.md
```

`max-retries 2`는 최초 생성 1회 뒤 최대 2회 수정 생성한다. 재시도 횟수를
늘리는 것은 정확도를 보장하지 않으므로, 비용과 latency를 함께 기록한다.

## 검수 후 재학습

`review_queue.jsonl`의 각 레코드에서 사람이 다음을 채운다.

```json
{
  "review_status": "approved",
  "corrected_output": {
    "analysis_type": "rnaseq",
    "dataset_ids": ["ds-1"],
    "organism": "human",
    "design": {},
    "unresolved": [],
    "confidence": {}
  },
  "review_note": "unresolved를 제거하고 명시된 분석 유형만 유지"
}
```

그 다음 단계에서 `approved` 레코드를 원본 source case 형식으로 변환해 별도
`data/source_feedback/`에 추가한다. 기존 test 데이터는 학습에 넣지 않고 계속
고정한다. `prepare_data.py`로 MLX JSONL을 다시 만든 뒤 LoRA를 재학습한다.

```text
review_queue.jsonl
  → approved만 변환
  → data/source_feedback/train_cases.jsonl
  → data/mlx_feedback/
  → adapters/mlx_qwen3_4b_feedback/
  → 동일한 holdout test 평가
```

## 지금 구조의 한계

직접 MLX 생성은 Ollama의 JSON Schema `format`처럼 토큰 단위 출력을 강제하지
않는다. 따라서 현재 그래프는 `parse → schema/policy validate → repair` 방식이다.
policy validator는 `unresolved`가 최상위에 있는지, 이미 값이 있는 필드가
unresolved로 남아 있지 않은지, `read_layout`·`library_chemistry` 같은 비정규
필드명을 쓰지 않았는지도 검사한다. Ollama
경로에서는 이미 JSON Schema 구조화 출력을 사용할 수 있지만, 그것도
`unresolved`의 의미나 `design`의 올바른 필드 위치 같은 의미 오류까지 자동으로
해결하지는 않는다.

다음 개선 순서는 다음과 같다.

1. 현재 재시도 결과를 고정 테스트셋에서 측정한다.
2. 반복되는 별칭·필드 위치 오류는 결정적 validator 또는 정규화 규칙으로 분리한다.
3. 의미 판단 오류만 사람이 검수해 feedback 학습셋으로 추가한다.
4. 재학습 전후를 동일한 holdout으로 비교한다.
5. 그래프가 안정화된 뒤 필요하면 실제 LangGraph `StateGraph`로 교체한다.
