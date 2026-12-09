"""6주차: 가이드 v2.1과 v3 비교 → reports/week6_v3_comparison.md

비교 대상 (모두 Claude Sonnet, 같은 출력 형식)
  - 새 시험셋 holdout2 60개 (v3를 만든 뒤 새로 뽑고, 모델 실행 전에 v3 기준으로 정답 확정) ← 공정한 비교
      pred_claude_sonnet_v21c_holdout2.csv (가이드 v2.1)  vs  pred_claude_sonnet_v3_holdout2.csv (가이드 v3)
  - 기존 시험셋 holdout 60개 (참고만. v3 규칙을 만들 때 이 세트의 오답을 봤고, 정답은 v2 기준으로 고정돼 있음)
      pred_claude_sonnet_v2_holdout.csv (가이드 v2)  vs  pred_claude_sonnet_v3_holdout.csv (가이드 v3)

실행: python src/classify.py --backend claude --model sonnet --prompt v21c --gold holdout2
      python src/classify.py --backend claude --model sonnet --prompt v3 --gold holdout2
      python src/classify.py --backend claude --model sonnet --prompt v3 --gold holdout
      python src/compare_week6.py
"""
from pathlib import Path

import pandas as pd

from evaluate import GOLD_FILES, evaluate
from sheet_columns import read_labels

ROOT = Path(__file__).resolve().parents[1]
PRED = ROOT / "data" / "predictions"
OUT = ROOT / "reports" / "week6_v3_comparison.md"

# 해석은 2026-12-09 실행 결과를 읽고 쓴 글입니다(자동 생성 아님). 다시 실행해 결과가 바뀌면 이 글도 고쳐야 합니다.
NOTES = """## 4. 해석 (2026-12-09 실행 결과를 읽고 Claude가 쓴 글)
### 새 시험셋 (공정한 비교)
- 주 불만 유형 **91.8% → 95.9%** (49개 중 45개 → 47개). 고친 것 3개, 새로 틀린 것 1개입니다.
  - 고침: N05·N23(규칙 10①, 주문한 크기 옵션·등급과 다름 → 기타), N12(맛 불만을 품종 불일치로 보던 것 → 맛).
  - 새로 틀림: N54. 김치 색과 맛 불만을 둘로 나눠 먼저 나온 색(기타)을 주로 골랐습니다. 둘 다 '젓갈이 많아서'라는 같은 원인의 결과라 정답은 맛 하나로 봤습니다.
- **2개 차이는 우연일 수도 있는 크기**입니다(식품 리뷰 49개). 방향은 좋아졌지만 "v3가 4%p 낫다"고 단정하지 않습니다.
- 카테고리와 식품 여부 점수는 같습니다.

### 기존 시험셋 (참고): 점수는 같지만 틀린 리뷰가 바뀜
- v3 규칙을 만든 계기였던 4개(H13·H48 크기, H40·H56 상태)와 H38은 모두 맞혔습니다.
- 대신 5개가 새로 틀렸는데, 대부분 **정답이 v2 기준으로 고정돼 있어서**입니다.
  - H39("너무 커서"): v3 규칙 10②로는 손질상태가 맞고, v2 기준 정답(기타)이 옛 기준입니다.
  - H17·H60: v3의 규칙 9(고객이 직접 이은 이유, 먼저 나온 불만)대로 읽은 결과입니다. 옛 정답과 다릅니다.
  - H34: 규칙 8(v2.1)을 글자 그대로 적용하면 식품 아님이 맞습니다. **v2.1을 넣을 때 "바뀌는 정답 없음"이라고 했지만 이 리뷰를 놓쳤습니다.** 시험셋 정답은 고정이라 고치지 않고 기록만 합니다.
  - H01("애기고구마"): **v3의 진짜 부작용**입니다. '애기'를 크기 등급처럼 읽어 규칙 10①(기타)을 적용했습니다. 정답은 ③ 양·가격.

### 다음 기준(v3.1) 후보
- **오배송 리뷰의 식품 여부**(N16·N58·H34, 3건): "A를 시켰는데 B가 왔다"처럼 옵션 이름만 있고 먹은 이야기는 없는 리뷰. 규칙 8대로면 식품 아님인데 Claude는 둘 다 식품·배송으로 봅니다. 배송 불만은 상품과 관계없이 배송팀 일이라, 식품 여부와 상관없이 배송으로 세는 규칙이 더 쓸모 있을 수 있습니다.
- 관찰 중: 규칙 10① 과잉 적용(H01), 신선도 정의의 "너무 익음"을 조리 상태로 읽음(N21 구운 계란).

### 결론
- 다음 주간 분류부터 v3를 씁니다. 공정한 시험에서 점수가 내려가지 않았고, 겨냥한 경계 사례를 맞히기 시작했기 때문입니다.
- 부작용(H01 같은 과잉 적용)은 다음 주간 검증에서 계속 확인합니다.
"""

RUNS = [("새 시험셋 (공정)", "holdout2", "claude_sonnet_v21c_holdout2", "claude_sonnet_v3_holdout2", "v2.1"),
        ("기존 시험셋 (참고)", "holdout", "claude_sonnet_v2_holdout", "claude_sonnet_v3_holdout", "v2")]


def wrong(r, col_food: str, col_main: str) -> bool:
    return r["is_food_gold"] != r[col_food] or (r["is_food_gold"] == "Y" and r["main_gold"] != r[col_main])


def cat_score(name: str, gold: str) -> str:
    p = pd.read_csv(PRED / f"pred_{name}.csv")
    if "category" not in p:
        return "-"
    g = read_labels(GOLD_FILES[gold])[["id", "is_food", "category_checked"]]
    m = g.merge(p[["id", "category"]], on="id")
    m = m[m["is_food"] == "Y"]
    k = int((m["category_checked"] == m["category"]).sum())
    return f"{k}/{len(m)} ({k / len(m) * 100:.1f}%)"


def score(name: str, gold: str, edge: set) -> dict:
    df = evaluate(name, gold, write=False)["df"]
    f = df[df["is_food_gold"] == "Y"]
    ne = f[~f["id"].isin(edge)]
    k, kn = int((f["main_gold"] == f["main_pred"]).sum()), int((ne["main_gold"] == ne["main_pred"]).sum())
    kf = int((df["is_food_gold"] == df["is_food_pred"]).sum())
    return {"식품 여부": f"{kf}/{len(df)}", "주 불만 유형": f"{k}/{len(f)} ({k / len(f) * 100:.1f}%)",
            "경계 사례 뺀 주 유형": f"{kn}/{len(ne)} ({kn / len(ne) * 100:.1f}%)" if edge else "-",
            "카테고리": cat_score(name, gold), "df": df}


def main() -> None:
    g2 = read_labels(GOLD_FILES["holdout2"])
    edge = set(g2.loc[g2["memo"].str.contains(r"\[경계\]", na=False), "id"])
    lines = ["# 6주차: 가이드 v3 효과 비교", "",
             "> 모두 Claude Sonnet. 같은 리뷰를 기준 문서만 바꿔 분류했습니다. 고객 원문은 고치지 않고 옮겼습니다.", "",
             "## 1. 점수", "",
             "| 시험셋 | 기준 | 식품 여부 | 주 불만 유형 | 경계 사례 뺀 주 유형 | 카테고리 |", "|---|---|---|---|---|---|"]
    diffs = {}
    for title, gold, old, new, old_label in RUNS:
        e = edge if gold == "holdout2" else set()
        a, b = score(old, gold, e), score(new, gold, e)
        for lab, s in ((old_label, a), ("v3", b)):
            lines.append(f"| {title} | {lab} | {s['식품 여부']} | {s['주 불만 유형']} | {s['경계 사례 뺀 주 유형']} | {s['카테고리']} |")
        m = a["df"].merge(b["df"][["id", "is_food_pred", "main_pred", "reason"]], on="id", suffixes=("", "_v3"))
        rows = []
        for r in m.to_dict("records"):
            wa, wb = wrong(r, "is_food_pred", "main_pred"), wrong(r, "is_food_pred_v3", "main_pred_v3")
            if wa or wb:
                gold_t = r["main_gold"] if r["is_food_gold"] == "Y" else "식품 아님"
                show = lambda f, t: t if f == "Y" else "식품 아님"  # noqa: E731
                rows.append({"리뷰": r["id"] + (" [경계]" if r["id"] in e else ""), "정답": gold_t,
                             old_label: show(r["is_food_pred"], r["main_pred"]) + (" ✗" if wa else " ✓"),
                             "v3": show(r["is_food_pred_v3"], r["main_pred_v3"]) + (" ✗" if wb else " ✓"),
                             "고객 원문": str(r["review"]).replace("|", "/").replace("\n", " ")})
        diffs[title] = (old_label, rows)
    lines += ["", f"- 새 시험셋 60개 중 식품 리뷰 {len(g2[g2['is_food'] == 'Y'])}개. [경계] = 정답을 붙일 때 기준 적용이 애매했던 리뷰 {len(edge)}개(판단 근거에 표시).",
              "- 기존 시험셋 점수는 **참고만** 합니다. v3 규칙을 만들 때 이 세트의 오답을 봤고, 정답은 v2 기준으로 고정돼 있어 v3 규칙과 맞지 않는 정답도 있습니다.", ""]
    for title, (old_label, rows) in diffs.items():
        lines += [f"## {'2' if '새' in title else '3'}. {title}: 둘 중 하나라도 틀린 리뷰", "",
                  f"| 리뷰 | 정답 | {old_label} | v3 | 고객 원문 |", "|---|---|---|---|---|"]
        lines += [f"| {r['리뷰']} | {r['정답']} | {r[old_label]} | {r['v3']} | {r['고객 원문']} |" for r in rows]
        lines.append("")
    lines.append(NOTES)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"저장: {OUT}")


if __name__ == "__main__":
    main()
