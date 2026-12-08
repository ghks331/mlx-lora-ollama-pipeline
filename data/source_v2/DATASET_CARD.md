# Source-backed IntentSpec dataset v2

## 목적과 범위

이 데이터는 SEQUORA의 네 분석 유형(`rnaseq`, `scrnaseq`, `atacseq`, `sarek`)에
대한 사용자 요청을 IntentSpec으로 변환하는 소형 모델 학습·검토용 후보 데이터다.
원본은 시나리오 60개와 단일 질문 120개이며, 변환하면 학습 예시 300건이 된다.
기존 `data/source` 20건은 덮어쓰지 않는다.

| 구성 | 건수 | 설명 |
|---|---:|---|
| 시나리오형 | 60개 JSON | 각 JSON 안에 최초 요청, 일부 확인, 최종 확인의 3개 turn 포함 |
| 단일 질문·정답형 | 120 | 한 번의 요청과 하나의 IntentSpec 정답 |
| 변환 후 학습 예시 | 300 | 시나리오 60개를 180개 상태로 펼치고 단일형 120개를 결합 |
| 변환 후 split | 240/30/30 | train/valid/test, 시나리오 단위로 분리 |

변환된 학습 예시는 분석 유형별로 각 75건이다. 시나리오 전체에 하나의 split을
지정하므로 대화 단계가 train과 test로 나뉘는 것을 막았다.

## “논문 기반”의 의미

요청 문장은 논문 원문이나 외부 평가셋을 복사한 것이 아니다. 논문과 공식 문서에서
실제로 중요하다고 확인할 수 있는 입력·설계 축을 먼저 뽑은 다음, 그 축을 포함하거나
명시적으로 모르는 사용자 상황을 새로 작성했다.

- RNA-seq: read layout, strandedness, reference, samplesheet, 조건 비교
- scRNA-seq: capture chemistry, expected cells, reference, samplesheet, batch design
- ATAC-seq: read layout, reference, biological replicate, control, peak 분석
- Sarek: WGS/WES, reference, intervals, 환자·샘플 상태, tumor-normal 관계

각 사례의 `source_ids`는 이 설계 근거를 가리키며 상세 서지는 `sources.json`에 있다.
`evidence_note`는 해당 자료가 어떤 종류의 사례를 뒷받침하는지 요약한다. 출처는
특정 사용자의 dataset ID나 생물 종을 증명하는 용도가 아니며, 정답은 오직
`request_text`와 `confirmed_answers`에 명시된 사실로만 작성했다.

## 파일

| 파일 | 역할 |
|---|---|
| `scenarios.jsonl` | 한 줄에 전체 대화 하나, 총 60개 시나리오 |
| `direct_qa.jsonl` | 한 줄에 질문·정답 하나, 총 120건 |
| `sources.json` | 논문·공식 문서 출처 레지스트리 |
| `NEXTFLOW_REQUIRED_PARAMETERS.md` | 네 nf-core 파이프라인의 필수·조건부 입력 정리 |
| `manifest.json` | 수량, 버전, 생성 스크립트 해시 |

각 원본 객체의 `split` 값을 사용해 변환 단계에서 학습용 240건, 검증용 30건,
테스트용 30건을 만든다. 원본에는 같은 시나리오를 세 줄로 중복 저장하지 않는다.

## 레코드 읽는 법

- `scenario_id`: 대화 시나리오 ID
- `turns`: 순서대로 이어지는 사용자 발화와 누적 상태
- `user_message`: 해당 turn에서 새로 들어온 사용자 발화
- `selected_dataset_ids`: UI 선택 또는 업로드 등록 결과로 API가 제공한 내부 ID
- `cumulative_confirmed_answers`: 해당 시점까지 확정된 값
- `final_expected`: 마지막 turn이 끝난 뒤의 최종 IntentSpec
- `analysis_family`: 자료를 설계할 때 기준으로 삼은 분석 범위
- `source_ids`: 검증 가능한 설계 근거
- `evidence_note`: 출처와 사례의 연결 설명
- 단일 질문형의 `request_text`: 모델이 해석할 사용자 요청
- 단일 질문형의 `confirmed_answers`: 후속 확인으로 확정된 값
- `expected`: 해당 상태의 학습 정답 IntentSpec

모델 입력으로 변환할 때는 각 시나리오 turn을 독립적인 상태 예시로 펼치고 출처
메타데이터를 제외한다. 모델은 논문 제목이나 `analysis_family`를 단서로 답하지 않고,
최초 요청, API가 제공한 `selected_dataset_ids`, 해당 시점의 누적 확인 답변만 읽는다.
사용자 발화에는 내부 dataset ID나 저장 경로를 넣지 않는다. 사용자는 화면에서
데이터를 선택하거나 파일을 업로드하고, 백엔드가 생성한 ID를 구조화된 필드로 붙인다.

## 생성 및 MLX 변환

```bash
.venv/bin/python scripts/build_sourced_dataset.py
.venv/bin/python scripts/prepare_data.py \
  --source-dir data/source_v2 \
  --output-dir data/mlx_v2
```

## 학습 전에 반드시 할 검토

이 데이터는 논문 근거가 붙은 합성 학습 후보이지, 논문 저자가 검증한 정답셋은
아니다. 특히 다음 항목은 도메인 개발자와 합의한 후 학습에 사용한다.

1. `design.params` 아래의 파이프라인별 키 이름이 실제 IntentSpec/RunSpec 계약과
   일치하는지 확인한다.
2. 명시적으로 모르는 설계값을 `unresolved`에 넣는 현재 정책이 Agent의 재질문
   정책과 일치하는지 확인한다.
3. 논문상 권장 조건과 SEQUORA의 “최소 실행 필수 조건”을 혼동하지 않았는지
   확인한다. LLM이 scientific validation을 대신하도록 학습시키면 안 된다.
4. 문장 자연스러움, 확인 답변 우선순위, 다중 데이터셋 순서가 의도한 정답과
   맞는지 표본 검수 후 전체 검수를 진행한다.

