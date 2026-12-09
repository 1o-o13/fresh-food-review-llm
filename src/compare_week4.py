"""4주차: 모든 방식의 점수를 한 표로 비교

비교 대상 (예측 파일 이름 → 설명)
  - 정답셋 200개: v1 프롬프트(3주차), v2 프롬프트(4주차), 전통 ML(5겹 교차검증)
  - 시험용 60개: v1, v2, 전통 ML(200개로 학습)
실행: python src/compare_week4.py → reports/week4_comparison.md
      (각 방식별 상세 평가·불일치 엑셀도 reports/week4_*로 함께 저장)
"""
from pathlib import Path

import pandas as pd

from evaluate import PRED_DIR, evaluate, pct

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "week4_comparison.md"

RUNS = [  # (예측 파일 이름, 정답, 표에 쓸 이름, 비용·속도 설명)
    ("claude_sonnet", "200", "Claude Sonnet · 프롬프트 v1", "구독 포함"),
    ("claude_sonnet_v2_200", "200", "Claude Sonnet · 프롬프트 v2", "구독 포함"),
    ("ollama_exaone3.5-7.8b", "200", "EXAONE 3.5 · 프롬프트 v1", "0원 (내 PC)"),
    ("ollama_exaone3.5-7.8b_v2_200", "200", "EXAONE 3.5 · 프롬프트 v2", "0원 (내 PC)"),
    ("ml_tfidf-lr_cv_200", "200", "TF-IDF + 로지스틱 회귀 (5겹 교차검증)", "0원, 1초 미만"),
    ("claude_sonnet_v1_holdout", "holdout", "Claude Sonnet · 프롬프트 v1", "구독 포함"),
    ("claude_sonnet_v2_holdout", "holdout", "Claude Sonnet · 프롬프트 v2", "구독 포함"),
    ("ollama_exaone3.5-7.8b_v1_holdout", "holdout", "EXAONE 3.5 · 프롬프트 v1", "0원 (내 PC)"),
    ("ollama_exaone3.5-7.8b_v2_holdout", "holdout", "EXAONE 3.5 · 프롬프트 v2", "0원 (내 PC)"),
    ("ml_tfidf-lr_holdout", "holdout", "TF-IDF + 로지스틱 회귀 (200개로 학습)", "0원, 1초 미만"),
]


def main() -> None:
    rows = []
    for pred, gold, label, cost in RUNS:
        path = PRED_DIR / f"pred_{pred}.csv"
        if not path.exists():
            print(f"건너뜀 (파일 없음): {path.name}")
            continue
        r = evaluate(pred, gold, prefix="week4")
        p = pd.read_csv(path)
        sec = f"{p['seconds'].mean():.1f}초" if "seconds" in p else "-"
        fixed = int((p["auto_fixed"].fillna("") != "").sum()) if "auto_fixed" in p else "-"
        rows.append({"정답": "정답셋 200개" if gold == "200" else "시험용 60개", "방식": label,
                     "식품여부": pct(r["food_acc"]), "주 유형(엄격)": pct(r["exact"]),
                     "주 유형(느슨)": pct(r["loose"]), "건당 시간": sec, "코드로 바로잡음": fixed, "비용": cost})
    table = pd.DataFrame(rows)
    cols = list(table.columns)
    lines = ["# 4주차 비교표", "",
             "> 정답은 Claude가 작성(사람 최종 확인 전). Claude 점수는 실제보다 높게 나올 수 있음.",
             "> '시험용 60개'는 가이드·프롬프트를 고칠 때 보지 않은 새 리뷰라 개선 효과를 공정하게 보여줌.", "",
             "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in table.itertuples(index=False)]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
