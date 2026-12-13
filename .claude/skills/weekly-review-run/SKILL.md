---
name: weekly-review-run
description: 신선식품 리뷰 주간 품질 리포트를 처음부터 끝까지 만드는 오케스트레이터. 새 리뷰 묶음(CSV)을 받아 Claude로 분류하고, 주간 리포트와 대시보드를 만든 뒤, review-qa 에이전트로 검증하고, 기준 경계 사례가 쌓이면 guide-auditor로 가이드 개정안까지 만든다. "이번 주 리뷰 분석해줘", "새 리뷰 파일로 리포트 만들어줘", "주간 리포트 돌려줘", "대시보드 갱신" 요청과 "리포트 다시 실행", "검증만 다시", "제안만 새로", "이전 결과 보완" 같은 후속 요청에 사용한다. 리포트 없이 기준 문서만 다듬는 요청은 guide-audit, 이미 나온 결과의 확인만은 review-qa-check를 쓴다.
---

# 주간 리뷰 리포트 오케스트레이터

사용자는 결과가 맞는지만 확인하기를 원한다. 그래서 만들고 끝내지 않고, 검증까지 마친 뒤 판정과 함께 넘긴다.

## 실행 모드: 혼합
- 1~3단계(분류·조치 제안·리포트·대시보드): **메인이 직접 실행**. 이미 있는 파이썬 스크립트를 순서대로 돌리는 일이라 에이전트가 필요 없다.
- 4단계(검증): **서브에이전트 위임**. `review-qa`에 한 번 맡기고 판정 보고서만 받는다.
- 5단계(기준 개정안, 조건부): **서브에이전트 위임**. `guide-auditor`에 한 번 맡긴다.

## 에이전트 구성
| 역할 | subagent_type | 스킬 | 산출물 |
|---|---|---|---|
| 검증 | `review-qa` | review-qa-check | `_workspace/03_review-qa_verdict.md` |
| 기준 개정안 | `guide-auditor` | guide-audit | `_workspace/04_guide-auditor_proposal.md` |

## 0단계: 기존 작업 확인
1. 배치 이름을 정한다. 사용자가 파일을 주면 `data/weekly/<배치 이름>.csv`로 둔다(필수 열: `id`, `rating`, `review`. 원본 파일은 고치지 않고 복사만 한다).
2. `_workspace/`를 확인한다.
   - 없음 → 처음부터 실행.
   - 있고 `_workspace/run_meta.json`의 배치와 같으며 일부만 다시 해 달라는 요청 → 해당 단계만 실행 ("검증만 다시" → 4단계, "제안만 새로" → 2단계를 `--refresh`로 + 3·4단계).
   - 있고 다른 배치 → `_workspace/`를 `_workspace_<이전 배치 이름>/`으로 옮기고 새로 실행.
3. `_workspace/run_meta.json`에 `{"batch": "...", "started": "<날짜>"}`를 쓴다.

## 1단계: 분류 (메인 직접, 백그라운드)
```
python src/classify.py --backend claude --model sonnet --prompt v3 --input data/weekly/<배치>.csv
```
- 300개 기준 약 6분. 2분 넘게 걸리므로 백그라운드로 실행하고 끝나면 이어간다.
- 끝난 뒤 출력의 "실패 N건"을 확인한다. 실패가 있으면 같은 명령을 한 번 다시 실행한다(이 스크립트는 처음부터 다시 돌고 결과 파일을 덮어쓴다).

## 1-1단계: 고객 조치 제안 (메인 직접, 백그라운드)
```
python src/suggest_action.py --batch <배치>
```
- 불만 리뷰만 처리한다(159건에 약 4분). 이 결과가 없으면 2단계가 멈춘다. 중간에 멈추면 10개마다 저장된 `action_<배치>.part.csv`에서 같은 명령으로 이어진다.
- 끝나면 '안전 확인'·'환불'과 교환 포기(gave_up Y)는 전부 원문과 대조한다. 고객에게 바로 영향을 주는 판단이기 때문이다. '부서 개선' 중에 아팠다·벌레·이물질 리뷰가 섞이지 않았는지도 본다.
- 틀린 것은 `data/predictions/corrections_action_<배치>.csv`에 한 줄씩(id, field, before, after, reason) 적는다. AI 원래 결과는 고치지 않는다.
- 1단계 분류를 고쳐 불만 리뷰가 달라지면 이 단계도 다시 한다.

## 2단계: 주간 리포트 (메인 직접)
```
python src/report.py --batch <배치>
```
- 개선 제안은 Claude가 쓴다. 같은 배치는 저장된 제안(`reports/week5_suggestions_<배치>.json`)을 다시 쓰므로 새로 받으려면 `--refresh`.
- 주의: 리포트 파일 이름(`reports/week5_quality_report.md` 등)이 배치와 관계없이 같다. 6단계에서 배치별 폴더로 복사해 보관한다.

## 3단계: 대시보드 (메인 직접)
```
python src/build_dashboard.py --batch <배치>
```

## 4단계: 검증 (서브에이전트)
`Agent(subagent_type: "review-qa")`에 다음을 넘긴다: 배치 이름, "review-qa-check 스킬 절차대로 검증하고 `_workspace/03_review-qa_verdict.md`를 쓸 것".
- 판정이 **조건부 통과**이고 고칠 것이 분류 오류(틀림)나 제안 문장 문제라면, 메인이 직접 반영한 뒤 2·3단계를 다시 실행한다.
  - 분류 오류: `data/predictions/corrections_<배치>.csv`에 한 줄씩(id, field, before, after, reason, source) 적는다. AI 원래 결과 파일(`pred_*.csv`)은 고치지 않는다. 이유: 무엇을 왜 고쳤는지 기록이 남고, 다시 분류했을 때 옛 수정이 맞지 않으면 `src/corrections.py`가 멈춰 알려 준다.
  - 제안 문장 문제: 제안 JSON은 고치지 않고 `reports/week5_suggestion_review_<배치>.json`에 제안 번호별 검토 메모를 쓴다(Claude가 쓴 글과 검토 글을 구분하기 위해). 제안을 `--refresh`로 새로 만들면 메모도 새로 써야 한다(개수가 다르면 리포트가 멈춤).
  - 기준(가이드)에 따라 갈리는 '경계 사례'는 고치지 않고 5단계로 넘긴다.
- 판정이 **보류**면 6단계로 가지 말고, 보류 이유를 사용자에게 알리고 멈춘다. 고칠 수 있는 원인(예: 분류 실패 행)은 해당 단계를 다시 실행한 뒤 4단계를 한 번 더 한다.

## 5단계: 기준 개정안 (조건부, 서브에이전트)
판정 보고서의 "기준 경계 사례"가 3개 이상이거나 사용자가 기준 개선을 요청했을 때만 `Agent(subagent_type: "guide-auditor")`에 경계 사례 ID와 보고서 경로를 넘긴다. 개정안은 제안일 뿐이며 가이드·정답은 사용자 승인 없이 바꾸지 않는다.

## 6단계: 보관과 보고 (메인 직접)
1. `reports/weekly/<배치>/`를 만들고 `reports/week5_quality_report.md`, `week5_complaint_types.png`, `week5_classified_reviews.xlsx`, `week5_suggestions_<배치>.json`, `week5_suggestion_review_<배치>.json`(있으면), `data/predictions/corrections_<배치>.csv`(있으면), `data/predictions/action_<배치>.csv`, `corrections_action_<배치>.csv`(있으면), `dashboard/index.html`, `_workspace/03_*.md`를 복사한다.
2. 사용자에게 쉬운 말로 보고한다: 판정, 이번 주 핵심 숫자(식품 리뷰, 불만 비율, TOP3), 검증에서 찾은 문제와 처리, 기준 개정안이 있으면 승인할 항목. 고객 원문을 인용할 때는 "고객 원문"이라고 표시하고 고치지 않는다.

## 데이터 전달
| 단계 | 넘기는 것 | 방법 |
|---|---|---|
| 1→2→3 | `data/predictions/pred_claude_sonnet_v3_<배치>.csv` (6주차 전 배치는 v2c. `src/corrections.py`가 새 것부터 찾음) | 파일 |
| 3→4 | 리포트·제안 JSON + 스크립트가 만든 `_workspace/02_*.md` | 파일 |
| 4→5 | `_workspace/03_review-qa_verdict.md`의 경계 사례 ID | 프롬프트 + 파일 |
| 4·5→메인 | 판정 요약 | 에이전트 반환 메시지 |

## 오류 처리
- **Claude 로그인 만료·사용량 한도**: 다시 시도하지 않는다(다시 해도 같고 한도만 쓴다). 1단계 중간 저장 파일(20개마다 저장)을 열어 몇 개까지 됐는지 확인하고, 사용자에게 로그인(`claude` 실행 후 로그인)이나 한도 해제 시각을 알린 뒤 멈춘다. 로그인은 사용자가 직접 한다.
- **스크립트 오류**: 한 번 다시 실행한다. 또 실패하면 오류 메시지와 함께 멈추고 보고한다.
- **서브에이전트 실패**: 한 번 다시 맡긴다. 또 실패하면 `review-qa-check` 스크립트 결과(PASS/FAIL)만으로 보고하고 "사람 검토 판정 없음"을 분명히 적는다. 에이전트가 했어야 할 판단을 추측으로 채우지 않는다.

## 테스트 시나리오
- **정상 흐름**: "week_batch_300으로 주간 리포트 다시 만들어줘" → 0단계에서 같은 배치 확인 → 1~3단계 실행 → 4단계 판정 "조건부 통과"(5주차와 같은 인용 문제) → 경계 사례 3개 미만이면 5단계 생략 → `reports/weekly/week_batch_300/`에 보관 → 보고.
- **오류 흐름**: 1단계 중 Claude 로그인 만료 → 실패 행이 대량 발생 → 다시 시도하지 않고 중간 저장 파일로 진행 정도 확인 → 사용자에게 로그인 요청 후 멈춤.
- **부분 재실행**: "검증만 다시 해줘" → 0단계에서 같은 배치 확인 → 4단계만 실행.
