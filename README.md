# 신선식품 리뷰 LLM 분석 & 주간 품질 리포트 자동화

> 쇼핑몰 신선식품 리뷰를 LLM(Claude)으로 **불만 유형별로 자동 분류**하고, 고객에게 할 **조치(안전 확인·재배송·환불·부서 개선)를 제안**해, 담당 부서별 **주간 품질 리포트와 대시보드**를 자동으로 만드는 프로젝트입니다.
> 조리 현장 경험을 바탕으로 분류 기준(신선도·포장·배송·맛·양·가격·손질상태·기타)을 직접 설계했습니다.

**▶ [대시보드 바로 보기](https://1o-o13.github.io/fresh-food-review-llm/dashboard/)** · [**자세한 포트폴리오**](PORTFOLIO.md) · [주간 품질 리포트 샘플](reports/week5_quality_report.md) · [분류 기준 문서](docs/labeling_guide.md) · [회고](retrospective.md)

## 포트폴리오 요약
| 항목 | 내용 |
|---|---|
| 배경 | 조리학과 졸업, 식재료를 직접 다뤄 본 경험으로 **유통(리테일) 분야의 AI 활용**에 도전 |
| 풀고 싶은 문제 | 신선식품 리뷰 속 품질·물류 불만을 사람이 다 읽지 않고도 **담당 부서별로 바로 조치**할 수 있게 하기 |
| 한 일 | 불만 유형과 판단 규칙 설계 → 정답셋 260개 + 새 시험셋 60개 구축 → LLM 3종 비교 → 주간 리포트·대시보드 자동화 → 검증 절차 자동화 → 고객 조치 제안 추가 |
| 핵심 결과 | Claude 주 불만 유형 정확도 90.4% (기준 개선 후 새 시험셋 95.9%), 리뷰 300개 약 6분 처리. 고객 조치 제안은 시험 리뷰 45개 중 41개 맞음 |
| 기술 | Python(pandas, matplotlib, openpyxl), Claude Code(LLM 분류·코드 작성), Ollama + EXAONE 3.5(로컬 LLM), TF-IDF + 로지스틱 회귀(비교용), HTML·SVG 대시보드, GitHub Pages |
| AI 활용 방식 | 코드·라벨 초안·보고서는 AI가 만들고, 기준 결정과 결과 확인은 본인이 맡음. AI 결과는 시험셋 채점·원문 대조·합계 확인을 거쳐 사용 ([역할 분담](retrospective.md)) |

**3분 안에 보는 순서**: ① 위 대시보드 → ② [주간 품질 리포트](reports/week5_quality_report.md) → ③ 아래 "한눈에 보는 결과" → ④ [기준 v3 비교](reports/week6_v3_comparison.md)(기준을 고친 효과를 공정하게 잰 방법)

## 한눈에 보는 결과

| 무엇을 | 결과 |
|---|---|
| 분류 정확도 (시험용 리뷰 60개, 주 불만 유형) | **Claude 90.4%** · 무료 로컬 LLM(EXAONE) 65.4% · 전통 머신러닝 28.8% |
| 기준 v3 효과 (새 시험셋 60개, 주 불만 유형) | Claude 91.8% (기준 v2.1) → **95.9% (기준 v3)**. 49개 중 2개 차이라 우연일 수 있음 |
| 상품 카테고리 분류 정확도 (같은 60개) | **Claude 93.3%** · 1주차 단어 필터 63.3% |
| 주간 리포트 | 리뷰 파일 하나를 넣으면 불만 TOP3·담당 부서·대표 리뷰(고객 원문)·고객 조치 제안·개선 제안이 자동 생성 (분류 → 조치 제안 → 리포트 순서로 실행) |
| 고객 조치 제안 | 불만 리뷰마다 안전 확인·재배송·환불·부서 개선 중 하나를 제안하고, 교환을 포기한 고객을 따로 모음. 시험 리뷰 45개 중 41개 맞음 (아래 5-1의 주의점 참고) |
| 처리 속도 | 리뷰 300개 약 6분 (4개씩 동시 처리, 건당 약 3초) |
| 대시보드 | [온라인으로 보기](https://1o-o13.github.io/fresh-food-review-llm/dashboard/) · 파일: [`dashboard/index.html`](dashboard/index.html) (내려받으면 설치 없이 브라우저로 열림) |

- **시험용 리뷰 60개**: 분류 기준과 프롬프트를 고치는 동안 한 번도 보지 않은 새 리뷰입니다. 그래서 "기준을 정답에 맞춰 고친 효과"가 섞이지 않은 공정한 점수입니다.
- **주의**: 정답은 Claude가 초안을 쓰고 규칙대로 검토한 것이며, 사람의 최종 확인(엑셀 L열 "⑤ 최종 확인")은 아직 하지 않았습니다. 그래서 Claude 점수는 실제보다 조금 높게 나올 수 있습니다.

## 1. 문제 정의
- 신선식품 리뷰에는 "물렀어요", "녹아서 왔어요", "양이 적어요"처럼 **품질·물류 문제**가 섞여 들어옵니다.
- 리뷰가 하루 수천 개씩 쌓여서 MD(상품기획자)나 품질팀이 일일이 읽기 어렵습니다.
- 그래서 불만 유형을 **실제로 조치하는 부서 기준**으로 나눴습니다.

| 불만 유형 | 예시 | 담당 부서 |
|---|---|---|
| 신선도 | 물러짐, 상한 냄새, 시든 잎 | 품질팀·산지 |
| 포장 | 아이스팩 녹음, 박스 파손, 국물 샘 | 물류센터 |
| 배송 | 늦은 배송, 오배송 | 배송·CS |
| 맛 | 싱거움, 질김, 원래 맛이 기대와 다름 | MD(상품 선택) |
| 양·가격 | 양이 적음, 가격 대비 부실 | MD(가격 정책) |
| 손질상태 | 내장·뼈 덜 제거, 크기 선별 불량 | 가공·선별 |
| 기타 | 이유 없는 불만("별로예요"), 설명과 다른 상품, 응대 | 상황별(CS·MD) |

자세한 판단 기준(헷갈리는 경우의 규칙 11개 포함): [`docs/labeling_guide.md`](docs/labeling_guide.md) (v3. 4주차 점수는 v2, 5주차 주간 리뷰는 v2 기준이며 원본은 `docs/labeling_guide_v2.md`, `labeling_guide_v2_1.md`에 보관)

## 2. 데이터
| 데이터 | 출처 | 비고 |
|---|---|---|
| 네이버 쇼핑 리뷰 약 20만 건 (별점 1~5) | GitHub [`bab2min/corpus`](https://github.com/bab2min/corpus) `sentiment/naver_shopping.txt` | 저장소 README에 Public Domain으로 표기 |
| 식품 리뷰 5,375건 | 위 데이터에서 단어 필터로 추출 (1주차) | Claude로 다시 확인해 보니 실제 식품은 약 81% |
| 정답셋 200개 + 시험용 60개 + 새 시험셋 60개 | 위 식품 리뷰에서 뽑아 라벨링 (새 시험셋은 6주차, 기준 v3를 만든 뒤 뽑음) | `data/labeling/*.xlsx` |
| 주간 리뷰 300개 | 위 식품 리뷰에서 무작위로 뽑음 (seed 2027) | 원본에 날짜·상품명이 없어 '한 주치'로 가정 |

- 원본 파일은 직접 올리지 않고 `python src/download.py`로 받게 했습니다.
- 사이트를 직접 크롤링하지 않았습니다(약관 위반 가능성). 공개 데이터셋만 사용했습니다.
- 한계: 원본이 부정·긍정 리뷰를 비슷한 비율로 모은 데이터라서 **불만 비율은 실제 쇼핑몰보다 높게** 나옵니다.

## 3. 진행 과정 (6단계)
- 기간: **2026.12.04 ~ 12.14**. 6주 분량으로 계획한 과정을 AI 코딩 도구(Claude Code)로 약 열흘에 진행했습니다. 이 저장소의 "1주차~6주차"는 달력의 주가 아니라 **계획의 단계 번호**입니다.
- 완성 수준: 공개 데이터로 끝까지 동작하는 **시제품**입니다. 실제 쇼핑몰에서 운영해 본 것은 아니며, 남은 일은 [9. 한계](#9-한계와-다음-단계)에 적었습니다.

| 단계 | 한 일 | 결과물 |
|---|---|---|
| 1주 | 데이터 다운로드, 단어 필터로 식품 리뷰 추출, 기본 통계 | [`week1_summary.md`](reports/week1_summary.md), [`week1_filter_notes.md`](reports/week1_filter_notes.md) |
| 2주 | 분류 기준(라벨 가이드) 설계, 리뷰 200개 정답셋 | [`labeling_guide.md`](docs/labeling_guide.md), [`week2_review_report.md`](reports/week2_review_report.md) |
| 3주 | Claude·EXAONE으로 분류(정해진 JSON 형식으로 출력), 정확도 측정 | [`week3_report.md`](reports/week3_report.md) |
| 4주 | 기준 보강, 프롬프트 개선, 시험용 60개 추가, 전통 머신러닝과 비교 | [`week4_report.md`](reports/week4_report.md), [`week4_comparison.md`](reports/week4_comparison.md) |
| 5주 | 주간 품질 리포트 자동 생성 | [`week5_quality_report.md`](reports/week5_quality_report.md), [`week5_notes.md`](reports/week5_notes.md) |
| 6주 | 1주차 통계 다시 계산, 대시보드, README·회고, 기준 v3와 새 시험셋 비교 | [`week6_week1_recount.md`](reports/week6_week1_recount.md), [`dashboard/index.html`](dashboard/index.html), [`week6_v3_comparison.md`](reports/week6_v3_comparison.md), [`retrospective.md`](retrospective.md) |

## 4. 방법
### 4-1. LLM 분류
- **Claude Sonnet**: Claude Code의 명령줄 실행(`claude -p`)으로 호출합니다. 개인 API 키 없이 구독 계정으로 실행했습니다.
- **EXAONE 3.5 (7.8B)**: Ollama로 내 PC에서 실행합니다(비용 0원). 라이선스가 비상업용이라 연구·포트폴리오에만 사용했습니다.
- 두 모델 모두 **정해진 JSON 형식**(판단 근거 → 식품여부 → 불만여부 → 주 유형 → 부 유형 → 카테고리)으로만 답하게 했습니다.
- 판단 근거를 **먼저** 쓰게 해서, 결론을 정하고 근거를 끼워 맞추지 않도록 했습니다.
- 모델이 출력 규칙을 어기면(예: 식품이 아닌데 불만 유형을 적음) 코드가 바로잡고, 바로잡은 횟수를 기록합니다.
- 정답 유출 방지: 가이드의 예시를 모두 정답셋에 없는 일반 문장으로 바꿨습니다. 프롬프트에 정답셋 리뷰 ID가 들어가면 코드가 멈추고, 정답셋·시험셋 리뷰 문장과 8글자 이상 겹치는 부분이 없는지도 따로 검사했습니다(겹침 0건).

### 4-2. 비교 대상
- **전통 머신러닝**: TF-IDF(글자 2~3개 조각의 빈도) + 로지스틱 회귀. 정답셋 200개로 학습했습니다.

### 4-3. 결과 (시험용 60개, [`week4_comparison.md`](reports/week4_comparison.md))
| 방식 | 식품 여부 | 주 불만 유형 | 건당 시간 | 비용 |
|---|---|---|---|---|
| Claude Sonnet · 프롬프트 v1 → **v2** | 100% → 100% | 88.5% → **90.4%** | 3.0초 | 구독 포함 |
| EXAONE 3.5 · 프롬프트 v1 → **v2** | 91.7% → 93.3% | 57.7% → **65.4%** | 4.4초 | 0원 (내 PC) |
| TF-IDF + 로지스틱 회귀 | 71.7% | 28.8% | 1초 미만 | 0원 |

- 라벨이 200개뿐일 때는 LLM이 전통 머신러닝보다 훨씬 정확합니다.
- EXAONE은 프롬프트 개선으로 "맛있어요"를 맛 불만으로 오해하던 문제가 해결됐습니다(불만없음 재현율 24% → 95%). 다만 원인(포장)과 결과(상함)를 구분하는 것은 아직 약합니다.
- Claude의 남은 오답은 대부분 기준의 경계 사례였습니다(크기 불만을 손질상태로 볼지 양으로 볼지 등). → 6주차 기준 v3에서 정리

### 4-4. 기준 v3 (6주차, [`week6_v3_comparison.md`](reports/week6_v3_comparison.md))
- 추가한 규칙: 크기 불만 판단 순서(규칙 10), "상태가 안 좋다"만 있는 불만(규칙 11), 주 유형 고르는 규칙 9를 고객이 직접 한 말 기준으로 엄격하게.
- **새 시험셋을 따로 만든 이유**: v3 규칙을 만들 때 기존 시험셋의 오답을 봤기 때문에, 기존 시험셋으로 채점하면 점수가 부풀 수 있습니다. 그래서 아직 쓰지 않은 리뷰 60개를 새로 뽑고, 모델을 돌리기 전에 정답을 확정했습니다.
- 결과: 새 시험셋 주 불만 유형 91.8% → 95.9%(49개 중 45 → 47개). 기존 시험셋은 90.4%로 같지만, 겨냥한 경계 사례 4개는 모두 맞히고 옛 기준으로 고정된 정답과 다른 리뷰가 새로 틀렸습니다. 부작용 1건('애기고구마'를 크기 등급으로 읽음)도 확인했습니다.

### 4-5. 처리 시간과 비용
- Claude: 리뷰 300개에 약 6분. 같은 속도라면 **1만 건은 약 3시간 20분**입니다.
- 비교(가정): 사람이 리뷰 1건을 읽고 분류하는 데 30초가 걸린다고 가정하면 1만 건은 약 83시간입니다.
- 리뷰 1건에 쓰는 양: 입력 약 4,500토큰(그중 약 3,800토큰은 매번 같은 가이드라 캐시로 재사용) + 출력 약 380토큰.
- 구독 실행의 정확한 사용량 계산 방식은 공식 설명이 확정되지 않아 금액으로 환산하지 않았습니다.

## 5. 주간 품질 리포트 (5주차)
`python src/report.py --batch week_batch_300` 한 줄로 아래 내용을 만듭니다.
1. 이번 주 요약: 리뷰 300개 → 식품 리뷰 243개 → 불만 159개(65%)
2. 불만 유형 TOP3와 담당 부서: 맛 50건(MD) · 신선도 34건(품질팀) · 기타 25건
3. 카테고리별 불만 표 (리뷰 15개 미만은 "표본 적음")
4. 대표 리뷰: **고객 원문을 고치지 않고 그대로** 인용, 리뷰 ID 표시
5. 개선 제안: Claude가 근거 리뷰 ID와 함께 작성 → **"담당 부서 검토 필요"** 표시
   - 검토 결과: 인용 30개 중 27개 정확, 1개 뜻 변경, 2개는 원문에 없는 상품명을 추정 ([`week5_notes.md`](reports/week5_notes.md)). Claude가 쓴 제안 문장은 그대로 두고, 이 문제들을 **검토 메모**로 따로 붙였습니다.
6. 검토 수정: 검증에서 찾은 분류 오류 1건(W066)과 가이드 v2.1과 다른 3건을 [`corrections_week_batch_300.csv`](data/predictions/corrections_week_batch_300.csv)에 한 줄씩(고치기 전 값·고친 값·이유) 적어 반영했습니다. AI가 낸 원래 결과 파일은 고치지 않습니다.

### 5-1. 고객 조치 제안 (6주차 이후 추가)
`python src/suggest_action.py --batch week_batch_300`이 불만 리뷰 159건마다 조치를 하나씩 제안합니다. 기준: [`docs/action_guide.md`](docs/action_guide.md)

| 조치 | 이번 주 | 뜻 |
|---|---|---|
| 안전 확인 | 3건 | 먹고 아팠거나 벌레·이물질이 나옴. 품질팀이 가장 먼저 확인 |
| 재배송 | 59건 | 받은 물건에 문제가 있음 |
| 환불 | 13건 | 물건에 문제가 있고 다시 보내도 해결되지 않음 |
| 부서 개선 | 84건 | 맛·양·가격 등의 아쉬움. 개별 보상 대신 부서가 개선 |

- **교환·반품을 포기한 고객 5건**은 먼저 연락할 목록으로 따로 모읍니다.
- 채점: 무작위 45개에서 조치 41개(91%), 교환 포기 여부 45개 모두 맞음. 단, 45개 중 교환을 포기한 리뷰는 2개뿐이라, 포기 리뷰가 많은 15개를 골라 따로 시험했고 이것도 모두 맞았습니다.
- **주의**: 정답을 Claude가 정했고 시험 리뷰를 읽으며 기준 문구 2곳을 다듬어서 점수가 높게 나왔을 수 있습니다. "안전 확인" 규칙을 추가하기 전에는 45개 중 43개였습니다. 이 조치는 시험 리뷰에 해당 사례가 없어 정확도를 재지 못했습니다(이번 주 3건은 원문을 직접 읽어 확인).
- 제안일 뿐 실제 보상 결정이 아닙니다. 주문 내역과 사진은 담당자가 확인해야 합니다. 고객 만족이 실제로 좋아지는지는 이 데이터로 확인할 수 없습니다.

## 6. 대시보드 (6주차)
- [`dashboard/index.html`](dashboard/index.html)을 더블클릭하면 브라우저에서 열립니다. 인터넷 연결이나 추가 설치가 필요 없습니다.
- 들어 있는 것: 모델별 정확도, 이번 주 숫자 요약, 불만 유형별 건수, 카테고리별 불만 비율, 고객 조치 제안, 개선 제안, 리뷰 목록(고객 원문 + Claude 판단 근거)
- 카테고리·불만 유형·조치 제안·검색어로 거를 수 있고, 막대를 누르면 해당 리뷰만 보입니다.
- 처음 계획은 Streamlit이었지만, 설치와 서버 배포 없이 누구나 열 수 있도록 HTML 파일 하나로 바꿨습니다. GitHub Pages로 공개: https://1o-o13.github.io/fresh-food-review-llm/dashboard/
- 다시 만들기: `python src/build_dashboard.py`

## 7. 폴더 구조
```
project2_이커머스_신선식품리뷰분석/
├── README.md, retrospective.md, requirements.txt
├── dashboard/index.html        # 대시보드 (자동 생성)
├── docs/                       # 라벨 가이드 v3 (labeling_guide.md), v1·v2·v2.1 보관본, 조치 제안 기준 (action_guide.md)
├── data/
│   ├── raw/                    # 원본 (download.py로 받음, 저장소에 올리지 않음)
│   ├── processed/              # 식품 리뷰 5,375건
│   ├── labeling/               # 정답셋 200개, 시험용 60개, 새 시험셋 60개 (엑셀), 조치 제안 시험 60개 (csv)
│   ├── weekly/                 # 주간 리뷰 300개
│   └── predictions/            # 모델별 분류 결과 + 검토 수정 기록(corrections_*.csv)
├── reports/                    # 주차별 보고서, 그래프, 엑셀
├── tests/                      # 자동 시험 (python -m unittest discover tests)
└── src/
    ├── download.py, filter_food.py, eda.py          # 1주차
    ├── make_labeling_sheet.py, draft_labels_*.py, fill_draft_labels.py   # 2주차
    ├── classify.py, evaluate.py                     # 3주차
    ├── make_holdout.py, baseline_ml.py, compare_week4.py   # 4주차
    ├── report.py                                    # 5주차
    ├── recount_week1.py, build_dashboard.py, corrections.py, make_holdout2.py, compare_week6.py   # 6주차
    └── make_action_test.py, suggest_action.py       # 고객 조치 제안
```

## 8. 실행 방법
```
pip install -r requirements.txt
python src/download.py            # 원본 데이터 받기
python src/filter_food.py         # 식품 리뷰 추출
python src/eda.py                 # 1주차 통계

python -m unittest discover tests   # 자동 시험 (AI 호출 없음)

# 분류 (Claude Code 로그인 또는 Ollama 필요)
python src/classify.py --backend claude --model sonnet --prompt v2 --gold holdout
python src/classify.py --backend ollama --model exaone3.5:7.8b --prompt v2 --gold holdout
python src/baseline_ml.py
python src/compare_week4.py       # 비교표
python src/classify.py --backend claude --model sonnet --prompt v21c --gold holdout2   # 6주차 기준 비교
python src/classify.py --backend claude --model sonnet --prompt v3 --gold holdout2
python src/compare_week6.py

# 주간 리포트와 대시보드
python src/classify.py --backend claude --model sonnet --prompt v3 --input data/weekly/<배치>.csv   # 5주차 배치는 v2c로 분류함
python src/suggest_action.py --batch week_batch_300   # 고객 조치 제안 (채점은 --test)
python src/report.py --batch week_batch_300
python src/recount_week1.py
python src/build_dashboard.py
```

## 9. 한계와 다음 단계
- **정답을 Claude가 만들었습니다.** 사람의 최종 확인(엑셀 L열)을 마치면 점수를 다시 계산해야 합니다.
- 정답셋 200개 점수를 지금 다시 계산하면 보고서와 최대 0.7%p 다릅니다. 기준 v3를 정할 때 정답 3건을 고쳤기 때문입니다. 시험용 60개 점수는 똑같이 나옵니다.
- 시험용 세트가 60개(식품 52개)라 1~2개 차이는 우연일 수 있습니다.
- 개선 제안은 식품 리뷰가 15개 이상인 카테고리의 원문만 근거로 씁니다. 새 리뷰 20개로 시험했을 때 끝까지 돌아갔지만, 리뷰가 적어 제안은 "원인 확인 필요"로만 나왔습니다.
- 원본에 날짜·상품명이 없어 "상품별 추이"는 보여주지 못했습니다. 실제 데이터라면 상품 ID별 주간 변화를 추가할 수 있습니다.
- 기준 v3의 효과는 새 시험셋 49개 기준 2개 차이라 아직 확정할 수 없습니다. 주간 분류를 계속하며 확인합니다.
- 다음 단계(v3.1 후보): "A를 시켰는데 B가 왔다"처럼 상품을 알 수 없는 오배송 리뷰의 식품 여부(3건), 원인·결과 해석.

## 10. 면접 예상 질문
- **LLM이 틀리게 분류하면?** → 기준 문서에 따라 만든 정답셋과, 기준을 고칠 때 보지 않은 시험셋으로 정확도를 따로 잽니다. 판단 근거를 함께 출력해서 사람이 확인할 수 있게 했습니다.
- **비용은?** → 무료 로컬 모델(EXAONE)은 "불만이 있는 리뷰 골라내기"(재현율 95%)처럼 쉬운 1차 분류에 쓰고, 어려운 유형 분류만 Claude에 맡기는 방식을 제안합니다.
- **왜 이렇게 나눴나?** → 실제로 조치하는 부서(품질팀, 물류센터, MD) 기준입니다. 리포트가 "누가 무엇을 할지"로 바로 이어지게 했습니다.
- **기준을 고친 효과는 어떻게 쟀나?** → 기준을 고칠 때 들여다본 시험셋으로 채점하면 점수가 부풀기 때문에, 아직 쓰지 않은 리뷰 60개를 새로 뽑아 모델을 돌리기 전에 정답을 확정하고 비교했습니다(91.8% → 95.9%). 2개 차이라 우연일 수 있다는 점과 부작용 1건도 함께 공개했습니다.
- **LLM이 쓴 개선 제안을 믿어도 되나?** → 인용 30개를 원문과 대조해 3개 문제를 찾았습니다. 그래서 제안에는 근거 리뷰 ID를 꼭 달고 "담당 부서 검토 필요"로 표시했습니다.

## 11. DB·API와 검토 화면 (확장 1·2단계)
리뷰·AI 분류·조치 제안을 PostgreSQL에 넣고 FastAPI로 조회·집계·수정합니다. 설계 원칙은 파일로 쓸 때와 같습니다: **AI 원래 결과는 고치지 않고, 사람이 고친 값은 따로 쌓아 읽을 때 덧씌웁니다.**

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
docker compose up -d --wait
.venv\Scripts\python src\load_db.py --batch week_batch_300
cd web; npm install; npm run build; cd ..
.venv\Scripts\uvicorn api:app --app-dir src
```

- 화면: http://127.0.0.1:8000 (API 문서는 `/docs`)
- 코드를 새로 받은 뒤에는 `load_db.py`를 다시 실행하세요. 새 테이블만 더해지고 기존 내용은 그대로입니다.
- 화면을 고칠 때는 서버를 켜 둔 채 `web`에서 `npm run dev`를 쓰면 바로 반영됩니다.

**화면 (React · TypeScript · Tailwind, [`web/src`](web/src))**
- **현황:** 검토할 리뷰 수, 불만 유형·조치·카테고리별 건수. 막대를 누르면 그 리뷰만 걸러진 검토 화면이 열립니다.
- **리뷰 검토:** AI가 낸 값과 확정할 값을 나란히 보고, 맞으면 승인하고 틀리면 이유를 적어 고칩니다. 한 칸을 바꾸면 나머지 칸의 선택지도 분류 기준에 맞게 바뀝니다.
- 필터와 선택한 리뷰가 주소에 남아, 새로고침하거나 주소를 공유해도 같은 화면이 열립니다.

| API | 기능 |
|---|---|
| `GET /reviews?batch=` | 검토 상태·카테고리·주 불만·조치로 걸러 보기 |
| `GET /reviews/{id}` | 지금 값, AI 원래 값, 수정 기록 |
| `GET /stats?batch=` | 유형·카테고리·조치별 건수 (주간 리포트와 같은 기준) |
| `POST /reviews/{id}/corrections` | 수정 기록 추가. 그사이 값이 바뀌었으면 409로 거절 |
| `POST`·`DELETE /reviews/{id}/approval` | AI 결과가 맞다고 승인, 승인 취소 |
| `GET /options` | 리뷰 묶음과 칸별 선택지 |

- 테이블 구조: [`src/schema.sql`](src/schema.sql)
- 시험: `.venv\Scripts\python -m unittest discover tests` (DB가 꺼져 있으면 API 시험은 건너뜀), 화면은 `web`에서 `npm test`
- 한계: 로그인 기능이 없어 내 PC에서만 씁니다. 검토한 사람 이름도 직접 적는 값이라 본인 확인이 되지 않습니다. 외부에 공개하려면 인증이 먼저 필요합니다.
- 한계: 새 화면에서 고친 값은 DB에만 쌓입니다. 기존 주간 리포트와 HTML 대시보드는 CSV를 읽으므로, 고친 뒤에는 새 화면과 숫자가 달라집니다.
