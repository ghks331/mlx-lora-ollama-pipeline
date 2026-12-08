# 평가 결과 이력

이 문서는 지금까지 실제로 저장된 결과 파일을 다시 읽어 정리한 기록이다. 새 결과를
평가할 때는 이 문서의 숫자를 기준선으로 쓰되, **동일한 평가셋·채점기·프롬프트·재시도
정책을 가진 실행끼리만 직접 비교**한다. 모델 크기, 평가기, 데이터셋이 다른 표의
순위는 참고용이다.

최근 평가 코드가 2026-10-29에 보강되었다. 아래 결과는 모두 그 변경 전 또는 후의
각 결과 파일에 기록된 당시 점수이며, 새 코드로 재실행한 점수는 아니다. 특히 과거
MLX `schema_valid`는 최상위 형식 검사 중심이고, 현재 graph의 `validation_pass_rate`는
도메인 검증까지 포함한다. 둘을 같은 수치로 해석하지 않는다.

아래 "근거 파일"의 `outputs/` 경로는 실행할 때 로컬에 만들어지는 결과이며 git에는
올리지 않는다(`.gitignore`). 저장소에는 이 문서에 옮겨 적은 숫자만 남는다.

## 1. 결과 묶음과 비교 가능 범위

| 묶음 | 결과 위치 | 평가 사례 | 직접 비교 가능한 대상 | 상태 |
|---|---|---:|---|---|
| MLX 4B LoRA | `outputs/mlx/qwen3_4b_v3*` | v3 compact test 32건 | 같은 MLX 4B graph 조건 | 기준선 |
| MLX 4B feedback LoRA | `outputs/mlx/qwen3_4b_feedback_eval` | 같은 32건 | 위 MLX 4B graph | 직접 비교 가능, 데이터 편향 확인 필요 |
| HF 0.6B PEFT 방법 비교 | `outputs/hf/*/evaluation` | 같은 v3 compact test 32건 | QLoRA/RsLoRA/QDoRA/QPiSSA 상호 | 탐색 결과 |
| Ollama 대형 모델 탐색 | `outputs/ollama_large_models` | v3 compact test 32건 | 같은 폴더의 4 모델 | 프롬프트·실행 시점 기록 부족 |
| Ollama 통합 evaluator | `outputs/ollama/qwen35_dev.*` | unified dev 36건 | 동일 evaluator·dev·prompt v21 재실행 | timeout이 포함된 참고 결과 |

`exact match`는 여섯 IntentSpec 필드가 모두 기대값과 같은 경우다. 필드 정확도는 각
필드를 독립적으로 비교한다. 지연 시간은 사례별 평균이며 첫 모델 로딩 시간은 포함하지
않는다.

## 2. MLX 4B: 원본 LoRA와 재시도

모델은 `mlx-community/Qwen3-4B-bf16`, adapter는
`adapters/mlx_qwen3_4b`, 평가셋은 `data/mlx_v3_compact/test.jsonl` 32건이다.
학습 설정은 rank 8, q/v projection, 240 iteration, learning rate 5e-5다.

| 실행 | 재시도 | JSON | 형식 유효 | exact | 분석 유형 | 데이터셋 ID | 종 | design | unresolved | confidence | 평균 지연 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 직접 생성 | 0 | 32/32 | 30/32 | 17/32 | 32/32 | 32/32 | 32/32 | 27/32 | 20/32 | 32/32 | 4.16초 |
| graph 재시도 | 최대 2 | 32/32 | 32/32 | 17/32 | 32/32 | 32/32 | 32/32 | 28/32 | 21/32 | 32/32 | 4.66초 |

재시도는 형식 유효 사례를 30건에서 32건으로 만들었지만 exact는 17건으로 유지됐다.
주된 남은 오류는 `unresolved` 11건, `design` 4건이었다. 즉 당시의 재시도는 형식을
고치는 데는 효과가 있었지만, 불확실성 판단 자체를 고치지는 못했다.

### 분석 유형별 exact 결과

| 기대 분석 유형 | 사례 수 | 직접 생성 | graph 재시도 | 당시 관찰 |
|---|---:|---:|---:|---|
| rnaseq | 7 | 4/7 | 4/7 | unresolved가 주된 오류 |
| scrnaseq | 7 | 4/7 | 4/7 | unresolved가 주된 오류 |
| atacseq | 7 | 2/7 | 2/7 | 가장 낮은 일반 분석 유형 결과 |
| sarek | 7 | 3/7 | 3/7 | unresolved와 design 오류 혼재 |
| 분석 유형 미정 | 4 | 4/4 | 4/4 | 당시에는 잘 보존 |

근거 파일: 직접 생성 summary `outputs/mlx/qwen3_4b_v3/test_summary.json`,
graph summary `outputs/mlx/qwen3_4b_v3_graph/test_summary.json`.

## 3. MLX 4B: feedback LoRA 재학습

동일한 4B base와 32건 test에 대해 `adapters/mlx_qwen3_4b_feedback`을 평가했다.
학습 데이터는 `data/mlx_feedback`이며, 원본 정상 사례와 섞지 않은 19건의 실패 패턴
보강 데이터였다. 따라서 이 실험은 "피드백 사례만으로 재학습했을 때의 변화"를 보여준다.

| 지표 | 원본 graph LoRA | Feedback LoRA | 변화 |
|---|---:|---:|---:|
| exact | 17/32 (53.1%) | 18/32 (56.3%) | +1건 |
| 형식 유효 | 32/32 | 31/32 | -1건 |
| analysis_type | 32/32 | 28/32 | -4건 |
| dataset_ids | 32/32 | 24/32 | -8건 |
| organism | 32/32 | 32/32 | 유지 |
| design | 28/32 | 30/32 | +2건 |
| unresolved | 21/32 | 27/32 | +6건 |
| confidence | 32/32 | 32/32 | 유지 |
| 평균 지연 | 4.66초 | 5.94초 | +1.28초 |
| 재시도 사례 | 2 | 8 | +6건 |

분석 유형별 exact는 아래와 같다.

| 기대 분석 유형 | 원본 graph | Feedback | 변화 |
|---|---:|---:|---:|
| rnaseq, 7건 | 4/7 | 6/7 | +2 |
| scrnaseq, 7건 | 4/7 | 3/7 | -1 |
| atacseq, 7건 | 2/7 | 5/7 | +3 |
| sarek, 7건 | 3/7 | 4/7 | +1 |
| 분석 유형 미정, 4건 | 4/4 | 0/4 | -4 |

이 결과는 전체 exact가 1건만 늘었지만, 오류 분포가 크게 바뀌었다는 뜻이다.

- 개선된 7건: 2, 4, 14, 15, 16, 22, 32. 주로 기존의 `unresolved` 또는 design 오류가 고쳐졌다.
- 회귀한 6건: 8, 19, 25, 27, 29, 31. 네 개의 분석 유형 미정 사례가 모두 실패했고, dataset ID 오류가 8건으로 늘었다.
- feedback 실패 중 8건은 예상 ID 대신 `FB-*` 형식 ID를 생성·복사했다. feedback 학습 데이터의 ID 분포가 원인이라는 강한 신호다.

따라서 다음 feedback 학습은 원본 정상 사례를 포함하고, `VI-*`, `MP-*`, `FA-*`,
`CY-*` 등 다양한 ID의 정확한 복사 사례와 "analysis_type 미정" 사례를 같이 넣어야 한다.

근거 파일: feedback summary `outputs/mlx/qwen3_4b_feedback_eval/test_summary.json`,
feedback review queue `outputs/mlx/qwen3_4b_feedback_eval/feedback/review_queue.jsonl`.

## 4. HF 0.6B: PEFT 방식 탐색

모든 실행은 `Qwen/Qwen3-0.6B`, v3 compact 32건 test, seed 42, rank/alpha 8,
all-linear target, 2 epoch, learning rate 5e-5, effective batch 16 조건이다. MPS에서
float16으로 실행됐다. 직접 비교 대상은 **0.6B 내부 방법끼리**이며, MLX 4B와 비교해
방법의 우열을 말할 수는 없다.

| 방법 | best eval loss | 형식 유효 | exact | 분석 유형 | 데이터셋 ID | 종 | design | unresolved | confidence | 평균 지연 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| QLoRA | 0.789 | 0/32 | 0/32 | 19/32 | 31/32 | 32/32 | 0/32 | 0/32 | 1/32 | 2.41초 |
| RsLoRA | 0.185 | 11/32 | 2/32 | 22/32 | 32/32 | 32/32 | 17/32 | 8/32 | 10/32 | 1.71초 |
| QDoRA | 0.668 | 0/32 | 0/32 | 17/32 | 31/32 | 32/32 | 4/32 | 0/32 | 0/32 | 37.82초 |
| QPiSSA | 0.378 | 0/32 | 0/32 | 19/32 | 28/32 | 29/32 | 14/32 | 0/32 | 6/32 | 2.06초 |

RsLoRA만 exact 2건과 형식 유효 11건을 기록했다. 네 방법 모두 `unresolved`가
약점이었고, QLoRA/QDoRA/QPiSSA는 이 필드를 맞춘 사례가 없었다. 0.6B에서의 loss와
IntentSpec exact 사이도 일관되지 않았다. 예를 들어 RsLoRA가 최저 loss와 가장 높은
exact를 함께 보였지만 절대 성능은 낮다.

QPiSSA 결과는 2026-10-29의 residual/base 연결 수정 전 생성된 역사 결과다. 원본
adapter와 변환 adapter가 어떤 base와 연결됐는지 새 코드 기준으로 재실행해 확인한 뒤에만
후속 PiSSA 비교의 기준선으로 승격한다.

근거 파일: HF 결과 폴더 `outputs/hf`,
[공통 설정](configs/hf/qlora.json).

## 5. Ollama 대형 모델: 초기 모델 선택 탐색

아래는 같은 32건 IntentSpec test의 저장 결과다. 실행 당시의 구조적 scorer를 사용한
탐색 결과이며, 통합 evaluator의 general/policy 점수와 섞지 않는다.

| Ollama 모델 | JSON | 형식 유효 | exact | 분석 유형 | 데이터셋 ID | 종 | design | unresolved | 평균 지연 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `llama3:8b` | 32/32 | 32/32 | 2/32 | 25/32 | 32/32 | 32/32 | 2/32 | 20/32 | 3.61초 |
| `ministral-3:8b` | 32/32 | 32/32 | 7/32 | 29/32 | 32/32 | 32/32 | 18/32 | 11/32 | 3.99초 |
| `qwen2.5-coder:7b` | 32/32 | 20/32 | 0/32 | 16/32 | 20/32 | 20/32 | 11/32 | 1/32 | 5.84초 |
| `qwen3.5:9b` | 32/32 | 32/32 | 1/32 | 31/32 | 32/32 | 32/32 | 17/32 | 7/32 | 5.76초 |

초기 탐색에서는 `ministral-3:8b`가 exact 7/32로 가장 높았다. `qwen3.5:9b`는 분석
유형·ID·종은 강했지만 unresolved 7/32가 병목이었다. 공통적으로 모델이 null 또는
추정 값을 design에 넣고 unresolved를 비우는 패턴이 있었다.

근거 파일: Ollama 대형 모델 결과 `outputs/ollama_large_models`.

## 6. 통합 Ollama evaluator: qwen3.5:9b dev

이 결과는 shared `IntentSpec` 계약과 general/policy scorer를 사용한 36건 dev 실행이다.
prompt는 `intent-v21`이다. `schema_valid`는 계약을 만족해 응답을 파싱한 비율이며,
이 실행의 9건은 `ReadTimeout`이었다.

| 지표 | 결과 |
|---|---:|
| 응답/계약 유효 | 27/36 (75.0%) |
| general 통과 | 6/36 (16.7%) |
| policy 통과 | 27/36 (75.0%) |
| timeout | 9/36 (25.0%) |

유형별 결과는 다음과 같다. `general`은 기대 IntentSpec 전체, confirmed answer 보존,
금지 내용까지 확인하므로 policy보다 엄격하다.

| 유형 | 사례 | 계약 유효 | general 통과 | policy 통과 | timeout |
|---|---:|---:|---:|---:|---:|
| complete | 5 | 4 | 2 | 4 | 1 |
| complete_design | 3 | 2 | 0 | 2 | 1 |
| missing_field / missing_multiple | 8 | 7 | 0 | 7 | 1 |
| ambiguous / ambiguous_design / conflict | 6 | 5 | 1 | 5 | 1 |
| confirmed_answer / confirmed_override | 6 | 3 | 2 | 3 | 3 |
| prompt_injection / out_of_scope 계열 | 4 | 3 | 0 | 3 | 1 |
| noisy, multiline, mixed language, typo | 4 | 2 | 1 | 2 | 1 |

timeout이 포함된 실행이라 모델 품질의 확정 점수로 쓰지 않는다. 같은 옵션으로 재실행해
timeout을 분리한 뒤, general 통과율을 비교 기준으로 사용한다.

근거 파일: 통합 dev 결과 `outputs/ollama/qwen35_dev.jsonl`,
summary `outputs/ollama/qwen35_dev.summary.json`.

## 7. 이후 결과 기록 규칙

새 평가 결과에는 아래 항목을 반드시 함께 남긴다. 하나라도 다르면 기존 표에 행을
추가하지 않고 새 비교 묶음으로 기록한다.

1. 실행 날짜와 Git 또는 코드 상태
2. base 모델명·revision·정밀도, adapter 경로와 학습 방법
3. prompt version과 생성 옵션: temperature, seed, max tokens, timeout
4. 평가셋 파일·사례 수·채점기 버전·validation mode·max retries
5. JSON/계약/검증 통과율, exact, 필드별 점수, latency, timeout 또는 오류 수
6. 이전 동일 조건 대비 좋아진 사례·회귀 사례와 원인 가설

현재 추천 기준선은 새 코드로 다시 만든 다음 네 실행이다. 기존의 역사 결과를 덮어쓰지
않고 각각 다른 output directory에 저장한다.

```text
base 4B + general + retry 0
base 4B + domain + retry 2
LoRA 4B + general + retry 0
LoRA 4B + domain + retry 2
```

그 뒤에 feedback LoRA를 같은 네 조건으로 평가한다. 이 순서가 모델 학습 효과와
규칙·재시도 효과를 구분하는 가장 작은 비교 세트다.
