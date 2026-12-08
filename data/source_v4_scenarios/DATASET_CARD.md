# Source v4: scenario-first IntentSpec dataset

## 목적

`source_v4_scenarios`는 네 가지 SEQUORA 분석 유형에서 실제 연구자가 보낼 수 있는
완전한 요청을 한 줄에 하나씩 기록한 학습 후보 데이터다. 기존 v2/v3처럼 동일한 판단
패턴에 파이프라인 이름을 대입하지 않고, 연구 목적과 입력 맥락을 먼저 정한 뒤 전체
`IntentSpec`을 작성했다.

이 데이터는 기존 데이터셋을 대체하지 않는다. `source_v3_compact`는 통제된 패턴
실험의 기준선으로 보존하고, v4는 자연스러운 시나리오의 일반화 후보로 비교한다.

## 구성

| split | 사례 수 |
| --- | ---: |
| train | 72 |
| valid | 12 |
| test | 12 |
| 합계 | 96 |

각 분석 유형은 24개씩 포함한다.

- `rnaseq`: 질환·약물·발생·식물 스트레스와 bulk RNA library 조건
- `scrnaseq`: 세포군·donor batch·chemistry·expected cells와 reference 선택
- `atacseq`: 접근성 비교·replicate·control·read layout과 peak calling 입력
- `sarek`: germline·somatic·WGS·WES·targeted 및 시작 입력 형식

모든 source 요청문은 고유하며, 하나의 시나리오를 여러 학습 행으로 확장하지 않는다.
내부 `selected_dataset_ids`는 사용자 문장에 노출하지 않는다.

## 근거

각 사례는 `sources.json`에 기록된 nf-core 공식 사용 문서, 컨소시엄 표준 및 논문이
지원하는 개념 범위 안에서 작성했다. 근거는 파이프라인 입력과 분석 맥락을 뒷받침하며,
특정 논문의 환자·샘플·결과를 복사한 데이터는 아니다.

## 생성과 변환

```bash
uv run python scripts/build_scenario_dataset.py
uv run python scripts/prepare_data.py \
  --source-dir data/source_v4_scenarios \
  --output-dir data/mlx_v4_scenarios
```

검토 대상은 `data/source_v4_scenarios/*_cases.jsonl`이다. `data/mlx_v4_scenarios`는
현재 `intent-v21` 프롬프트를 포함한 생성 파일이므로 직접 수정하지 않는다.

## 검증된 조건

- request text 96/96 고유
- 네 분석 유형 각각 24개
- split 간 동일 요청 없음
- 내부 dataset ID의 사용자 문장 노출 없음
- 0.72 이상의 근접 중복 문장 쌍 없음
- IntentSpec 필수 필드와 `unresolved` 일관성 검증
- 12개 confirmed answer 사례, 24개 unresolved 사례

## 제한과 검토 상태

이 데이터는 `requires_domain_review_before_training` 상태다. 구조·중복·분포 검증은
완료했지만, 각 연구 시나리오의 생물학적 표현과 기대 `design` 값은 도메인 전문가가
확인해야 한다. 특히 `design.params` 중 어떤 값을 사용자 의도로 보존할지와 후속
deterministic validation에 맡길지 합의가 필요하다.

현재 HF 학습 설정은 여전히 `mlx_v3_compact`를 가리킨다. v4를 검토하기 전에 기존
설정을 자동으로 변경하지 않는다.
