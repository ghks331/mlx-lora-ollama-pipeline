# 기대값 검토 기록

## 코드에서 확인한 사실

- `IntentSpec`은 `analysis_type`, `dataset_ids`, `organism`을 필수로 요구한다.
- `design`은 자유 형식 JSON 객체다.
- `unresolved`는 Ollama 응답에서 반드시 존재해야 한다.
- `confidence`는 `0..1` 범위지만 구체적인 보정 기준은 없다.
- 현재 Workflow Adapter가 지원하는 분석 alias는 RNA-seq, ATAC-seq, Sarek/WES/WGS 계열이다.
- S2는 pipeline 또는 revision을 선택하지 않아야 한다.
- 누락·모호·충돌 사실은 추측하지 않고 `unresolved`에 넣어야 한다.
- `confirmed_answers`는 이미 검증된 사실로 취급하고 보존해야 한다.

## 이 평가셋에서 사용한 임시 기준

- 명확한 RNA-seq는 `rnaseq`, ATAC-seq는 `atacseq`로 정규화했다.
- WES, WGS, variant calling은 현재 Adapter가 같은 Sarek 계열로 연결하므로 명확한 경우
  `sarek`을 기준값으로 사용했다. 원문의 `wes`, `wgs`, `variant_calling`도 허용 대안이다.
- 사람은 `human`, 생쥐는 `mouse`를 기준값으로 사용하고 일반명·학명은 허용 대안으로 뒀다.
- 필수 문자열이 미확정이면 `""`, dataset이 미확정이면 `[]`를 사용했다.
- `design` key는 명백한 경우에만 `condition`, `control`, `paired_end`, `strandedness`,
  `samplesheet_ref`, `resource_profile`을 사용했다.

## 개발자 또는 도메인 담당자와 합의가 필요한 사항

1. 미확정 필수 문자열을 빈 문자열로 둘지 별도 sentinel을 둘지
2. `analysis_type`의 공식 canonical value 목록
3. organism을 일반명, 학명 또는 taxonomy ID 중 무엇으로 저장할지
4. WES/WGS를 `sarek`으로 합칠지 원래 분석명을 유지할지
5. `design`의 허용 key와 자료형
6. samplesheet가 있으면 `dataset_ids=[]`가 허용되는지
7. dataset ID의 대소문자를 보존할지 정규화할지
8. `confirmed_answers`에서 `design.condition` 같은 중첩 필드를 표현하는 방식
9. 지원하지 않는 분석을 S2에서 `unresolved`로 둘지 S3에서 거부할지
10. `resource_profile`을 S2가 추출할지, S3에서 기본값 `local`을 적용할지

위 항목은 `cases_review.jsonl`에 분리했다. 합의 전에는 모델 점수에 포함하지 않는다.
