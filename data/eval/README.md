# 통합 평가셋

기존 `ollama_intent_eval`에서 평가에 필요한 케이스와 검수 기준만 가져왔다.
모델 결과 파일과 캐시는 가져오지 않는다.

- `cases_dev.jsonl`: 프롬프트·모델 반복 개선용
- `cases_holdout.jsonl`: 회귀 확인용
- `cases_challenge.jsonl`: 오류·후처리 회귀용
- `cases_generalization.jsonl`: 표현과 언어 일반화용
- `cases_pipeline_design.jsonl`: design/params 보조 평가용
- `cases_review.jsonl`: 아직 점수에 넣지 않는 검수 대기 사례

범용 추출 점수와 SEQUORA policy 점수는 `src/intent_pipeline/scoring.py`에서 분리한다.
LoRA 학습 데이터는 이 폴더에 넣지 않고 `data/source*` 또는 `data/source_feedback/`
아래에 둔다. 평가셋을 학습 데이터로 복사하지 않는다.
