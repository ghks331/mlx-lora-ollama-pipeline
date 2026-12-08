# IntentSpec 데이터 검수 가이드

이 문서는 `train_cases.jsonl`, `valid_cases.jsonl`, `test_cases.jsonl`의 각 사례를 검수할 때 사용합니다. JSON의 `request_text`, `confirmed_answers`, `expected`를 함께 보면서 아래 질문에 답해주세요.

## 사례별 검수 질문

1. `request_text`만 읽었을 때 사용자의 분석 목적이 `expected.analysis_type`과 일치합니까?
2. 요청에 명시된 데이터셋만 `expected.dataset_ids`에 들어갔습니까? 언급되지 않은 데이터셋을 추론해 추가하지 않았습니까?
3. 생물 종이 명시되어 있습니까? 명시된 경우 `expected.organism`이 정확합니까? 없으면 빈 문자열이고 `unresolved`에 `organism`이 들어갔습니까?
4. 실험 설계 정보가 요청에 실제로 근거하고 있습니까? 추정한 설계값을 정답에 넣지 않았습니까?
5. 설계의 일부만 확인된 경우 해당 경로를 `design.<key>`로 정확히 표시했습니까?
6. 요청에 답이 없는 필드는 `unresolved`에 들어갔습니까? 반대로 값이 있는 필드를 `unresolved`에 넣지는 않았습니까?
7. `unresolved`에 모호한 상위 항목인 `design`을 사용하지 않고 구체적인 경로를 사용했습니까?
8. `expected`의 JSON 구조와 필드명이 현재 `intent-v20` 프롬프트의 규칙과 일치합니까?

## 검수 판정

각 사례에 대해 다음 중 하나를 기록합니다.

- `PASS`: 정답과 unresolved 판단이 모두 타당함
- `REVISE`: 일부 필드나 unresolved 경로를 수정해야 함
- `REJECT`: 요청 자체가 모호하거나 학습 사례로 부적절함

`REVISE` 또는 `REJECT`인 경우 다음을 함께 적어주세요.

- 문제가 있는 `case_id`
- 문제가 있는 필드
- 왜 현재 정답이 틀렸거나 불충분한지
- 제안하는 정답 또는 추가 확인 질문

## 특히 주의할 점

- 사용자가 말하지 않은 값을 상식으로 채우지 않습니다.
- 선택지 중 하나를 사용자가 고르지 않았다면 임의로 선택하지 않습니다.
- 빈 값과 `unresolved`의 관계가 일관되어야 합니다.
- 외부 평가셋의 문장이나 정답을 복사하지 않습니다.
- 검수자는 데이터 내용뿐 아니라, 실제 사용자가 이 정보를 제공했는지도 확인합니다.
