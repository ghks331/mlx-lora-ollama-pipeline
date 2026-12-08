# 검수된 실패 패턴 보강 데이터

이 폴더는 `data/mlx_v3_compact/test.jsonl`의 실패를 그대로 복사하지 않고,
실패 원인을 일반화해 새 문장과 새 dataset ID로 다시 만든 학습 보강 사례다.

이번 보강 범위:

- `unresolved`는 최상위에만 두고, 확인된 `confirmed_answers`가 있으면 제거
- `design.strandedness`, `design.paired_end`와 `design.params.*`의 경로 구분
- `chemistry`, `assay`, `read_layout`의 canonical 필드명 사용
- biological replicates와 variant mode가 명시되지 않은 경우의 unresolved 처리
- 명시된 설계 값은 unresolved로 남기지 않음

원본 테스트 문장과 테스트 dataset ID는 포함하지 않는다. 이 데이터는 추가
검수용이며, `data/source_v3_compact`의 고정 테스트셋은 계속 보존한다.
