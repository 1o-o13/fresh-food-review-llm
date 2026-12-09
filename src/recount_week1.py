"""6주차: 1주차 통계를 Claude 분류 기준으로 다시 계산

왜 다시 계산하나:
  1주차는 단어 필터로 "식품 리뷰 5,375건"과 카테고리를 정했다.
  5주차에 Claude(v2c 프롬프트)로 다시 분류해 보니 필터가 틀린 경우가 많았다.

방법 (전체 5,375건을 다시 돌리지 않은 이유 포함):
  - 5주차에 쓴 리뷰 300개(data/weekly/week_batch_300.csv)는 1주차 식품 리뷰 5,375건에서
    무작위로 뽑은 것이다(정답셋 200개·시험셋 60개와 겹치지 않음).
  - 무작위 표본 300개면 비율을 ±6%p 정도 오차로 추정할 수 있다(95% 신뢰구간, 아래 표에 표시).
  - 전체 5,375건을 Claude로 다시 돌리면 약 1시간 50분 + 구독 사용량이 크게 든다.
    그래서 표본으로 추정하고, 추정이라는 것을 표에 분명히 적는다.

만드는 것:
  reports/week6_week1_recount.md
  reports/week6_filter_accuracy.png

실행: python src/recount_week1.py
"""
from pathlib import Path
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corrections import load_pred  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
POOL = ROOT / "data" / "processed" / "food_reviews.csv"
BATCH = ROOT / "data" / "weekly" / "week_batch_300.csv"
GOLD = ROOT / "data" / "labeling" / "labeling_200.xlsx"
HOLD = ROOT / "data" / "labeling" / "holdout_60_raw.csv"
OUT_MD = ROOT / "reports" / "week6_week1_recount.md"
OUT_PNG = ROOT / "reports" / "week6_filter_accuracy.png"

FOOD_CATS = ["수산", "채소", "가공·간편식", "과일", "유제품·계란", "육류"]

plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """비율의 95% 신뢰구간(윌슨 방법). 표본이 작을 때도 0~100% 밖으로 나가지 않는다."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def main() -> None:
    pool = pd.read_csv(POOL)
    batch = pd.read_csv(BATCH)
    pred, _ = load_pred("week_batch_300")   # AI 분류 결과 + 사람 검토 수정
    gold = pd.read_excel(GOLD)
    gold_text = gold[[c for c in gold.columns if c.startswith("리뷰 원문")][0]]
    hold = pd.read_csv(HOLD)

    # --- 표본이 제대로 뽑혔는지 확인 ---
    assert batch["review"].isin(pool["review"]).all(), "표본에 1주차 식품 리뷰가 아닌 것이 있음"
    assert not batch["review"].isin(gold_text).any(), "정답셋과 겹침"
    assert not batch["review"].isin(hold["review"]).any(), "시험셋과 겹침"

    m = batch.merge(pred, on="id", validate="one_to_one")
    assert len(m) == 300 and m["category"].notna().all()
    n = len(m)
    N = len(pool)

    lines: list[str] = []
    w = lines.append
    w("# 6주차: 1주차 통계 다시 계산 (Claude 분류 기준)\n")
    w("> 1주차에는 **단어 필터**로 식품 리뷰를 골랐습니다. 5주차에 Claude가 같은 리뷰를 다시 분류해 보니 필터가 틀린 경우가 많아서, 1주차 숫자를 고쳐 적습니다.\n")
    w("## 계산 방법")
    w(f"- 1주차 식품 리뷰 {N:,}건 중 **무작위로 뽑은 300개**(5주차 리뷰 묶음, seed 2027)를 Claude(v2c 프롬프트)로 분류한 결과를 썼습니다.")
    w("- 300개는 정답셋 200개·시험셋 60개와 겹치지 않는 것을 코드로 확인했습니다.")
    w("- 표본이라서 숫자는 **추정치**입니다. 괄호 안은 95% 신뢰구간(같은 방식으로 100번 뽑으면 약 95번은 이 범위 안에 실제 값이 들어간다는 뜻)입니다.")
    w(f"- 전체 {N:,}건을 Claude로 다시 돌리지 않은 이유: 약 1시간 50분이 걸리고 구독 사용량을 많이 씁니다. 300개 표본으로도 비율 오차가 ±6%p 이내라서 결론이 바뀌지 않습니다.")
    w("- Claude 분류 자체의 정확도: 시험셋 60개 기준 카테고리 93.3% (4·5주차 결과). 즉 아래 숫자에도 Claude 오류가 약간 섞여 있습니다.\n")

    # --- 1) 실제 식품 리뷰 비율 ---
    food = m["is_food"].eq("Y")
    k = int(food.sum())
    lo, hi = wilson(k, n)
    nonfood = int(m["category"].eq("비식품").sum())
    unknown = int(m["category"].eq("판단불가").sum())
    w("## 1. 1주차 '식품 리뷰'중 실제 식품 리뷰는 몇 %인가")
    w("| 구분 | 300개 중 | 비율 | 5,375건으로 환산(추정) |")
    w("|---|---|---|---|")
    w(f"| 실제 식품 리뷰 | {k}개 | {pct(k/n)} ({pct(lo)}~{pct(hi)}) | 약 {round(N*k/n, -1):,.0f}건 ({round(N*lo, -1):,.0f}~{round(N*hi, -1):,.0f}건) |")
    w(f"| 식품이 아님 (주방용품·화장품 등) | {nonfood}개 | {pct(nonfood/n)} | 약 {round(N*nonfood/n, -1):,.0f}건 |")
    w(f"| 식품인지조차 알 수 없음 (예: ‘생선 구울 때 좋아요’ → 생선인지 구이팬인지 불명) | {unknown}개 | {pct(unknown/n)} | 약 {round(N*unknown/n, -1):,.0f}건 |")
    w("")
    w(f"→ 1주차에 '식품 리뷰 {N:,}건'이라고 적었지만, 실제 식품 리뷰는 **약 {round(N*k/n, -2):,.0f}건(약 {k/n*100:.0f}%)**으로 추정됩니다.")
    w("   1주차 작업 기록의 \"무작위 30개 중 약 26개(87%)가 식품\"과 거의 같은 수준입니다.\n")

    # --- 2) 필터 카테고리 정확도 ---
    w("## 2. 단어 필터가 정한 카테고리는 얼마나 맞았나")
    agree = (m["category_filter"] == m["category"])
    w(f"- 300개 중 필터 카테고리와 Claude 카테고리가 같은 것: **{int(agree.sum())}개 ({pct(agree.mean())})**")
    w("- 표의 각 칸: 필터가 그 카테고리로 분류한 리뷰가 Claude 기준으로는 어디에 해당하는지 (개수)\n")
    ct = pd.crosstab(m["category_filter"], m["category"])
    cols = FOOD_CATS + ["식품(상품 불명)", "비식품", "판단불가"]
    cols = [c for c in cols if c in ct.columns]
    w("| 필터 카테고리 ↓ / Claude 카테고리 → | " + " | ".join(cols) + " | 합계 | 맞은 비율 |")
    w("|---|" + "---|" * (len(cols) + 2))
    acc_rows = []
    for cat in FOOD_CATS:
        row = ct.loc[cat] if cat in ct.index else pd.Series(dtype=int)
        tot = int(row.sum())
        hit = int(row.get(cat, 0))
        acc_rows.append((cat, hit, tot))
        cells = [f"**{int(row.get(c, 0))}**" if c == cat else str(int(row.get(c, 0))) for c in cols]
        w(f"| {cat} | " + " | ".join(cells) + f" | {tot} | {pct(hit/tot) if tot else '-'} |")
    w("")
    w("눈에 띄는 점:")
    for cat, hit, tot in sorted(acc_rows, key=lambda r: r[1] / r[2]):
        row = ct.loc[cat]
        wrong = row.drop(cat).sort_values(ascending=False)
        top = ", ".join(f"{c} {int(v)}개" for c, v in list(wrong[wrong > 0].items())[:3])
        w(f"- **{cat}**: {tot}개 중 {hit}개만 맞음({pct(hit/tot)}). 틀린 것은 주로 {top}")
    w("")

    # 차트: 필터 카테고리별 맞은 비율
    acc_sorted = sorted(acc_rows, key=lambda r: r[1] / r[2])
    labels = [f"{c} (n={t})" for c, _, t in acc_sorted]
    vals = [h / t * 100 for _, h, t in acc_sorted]
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    ax.barh(labels, vals, color="#2370cd", height=0.6)
    for i, v in enumerate(vals):
        ax.text(v + 1.2, i, f"{v:.0f}%", va="center", fontsize=10, color="#191919")
    ax.set_xlim(0, 105)
    ax.set_xlabel("Claude 분류와 같은 비율 (%)", color="#666666")
    ax.set_title("1주차 단어 필터 카테고리, 얼마나 맞았나 (무작위 300개)", loc="left", color="#191919", fontsize=12)
    for s in ["top", "right", "left"]:
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#e7e7e7")
    ax.tick_params(colors="#666666", length=0)
    ax.xaxis.grid(True, color="#e7e7e7"); ax.set_axisbelow(True)
    plt.tight_layout(); plt.savefig(OUT_PNG, dpi=130); plt.close()
    w(f"![필터 카테고리 정확도]({OUT_PNG.name})\n")

    # --- 3) 고친 카테고리 기준 리뷰 수와 부정 비율 ---
    w("## 3. 고친 카테고리 기준: 리뷰 수와 부정 리뷰 비율")
    w("- 부정 리뷰 = 별점 1~2점 (1주차와 같은 기준). 실제 식품 리뷰만 셌습니다.")
    w("- 5,375건 환산은 '300개 중 비율 × 5,375'입니다. 리뷰가 15개 미만인 카테고리는(5주차 리포트와 같은 기준) 부정 비율이 크게 흔들리므로 '표본 적음'으로 표시했습니다.\n")
    w("| 카테고리 | 300개 중 | 5,375건 환산(추정) | 1주차 필터 숫자 | 부정 비율 (95% 신뢰구간) | 1주차 필터 부정 비율 |")
    w("|---|---|---|---|---|---|")
    old_cnt = pool["category"].value_counts()
    old_neg = pool.assign(neg=pool["label"].eq("부정")).groupby("category")["neg"].mean()
    fm = m[food]
    order = FOOD_CATS + ["식품(상품 불명)"]
    stats = []
    for cat in order:
        sub = fm[fm["category"] == cat]
        c = len(sub)
        kn = int(sub["label"].eq("부정").sum())
        l2, h2 = wilson(kn, c)
        note = " ⚠ 표본 적음" if c < 15 else ""
        old_c = f"{old_cnt[cat]:,}" if cat in old_cnt else "-"
        old_n = pct(old_neg[cat]) if cat in old_neg else "-"
        w(f"| {cat} | {c} | 약 {round(N*c/n, -1):,.0f} | {old_c} | {pct(kn/c) if c else '-'} ({pct(l2)}~{pct(h2)}){note} | {old_n} |")
        stats.append((cat, c, kn))
    kf = int(fm["label"].eq("부정").sum())
    l3, h3 = wilson(kf, len(fm))
    w(f"| **식품 전체** | {len(fm)} | 약 {round(N*len(fm)/n, -1):,.0f} | {N:,} | {pct(kf/len(fm))} ({pct(l3)}~{pct(h3)}) | {pct((pool['label']=='부정').mean())} |")
    w("")

    # 해석
    big = [(c, cnt, kn) for c, cnt, kn in stats if cnt >= 15 and c in FOOD_CATS]
    big_sorted = sorted(big, key=lambda r: r[2] / r[1], reverse=True)
    w("해석:")
    w(f"- 가장 큰 변화는 **가공·간편식**입니다. 필터는 {old_cnt.get('가공·간편식', 0):,}건이라고 했지만, 단어 필터가 재료 이름(오이·새우·닭 등)만 보고 채소·수산·육류로 넣었던 김치·게장·연어장·닭가슴살 소시지·만두 같은 가공품이 옮겨 와서 "
      f"300개 중 {int((fm['category']=='가공·간편식').sum())}개로 가장 큰 카테고리가 됐습니다.")
    w(f"- **과일·유제품·계란**은 필터 숫자보다 훨씬 적습니다. 예를 들어 '유제품·계란'으로 걸린 24개 중 7개는 프라이팬·젖병·빨대컵·헤어 트리트먼트 같은 비식품이었고(‘계란후라이’, ‘우유’ 같은 단어 때문), 7개는 치즈케이크·돈까스 같은 가공품이었습니다.")
    w("- 리뷰가 15개 이상인 카테고리의 부정 비율 순서: " + " > ".join(f"{c} {pct(k2/c2)}" for c, c2, k2 in big_sorted) + ".")
    w("  다만 신뢰구간이 서로 겹치므로 **카테고리 사이 부정 비율 차이를 단정하기는 어렵습니다.**")
    w("- 이 데이터는 부정·긍정을 비슷한 비율로 모은 공개 데이터라서, 부정 비율 자체는 실제 쇼핑몰보다 높게 나옵니다(5주차 리포트와 같은 한계).\n")

    w("## 4. 1주차 요약과 비교해서 바뀐 결론")
    w("| 1주차에 적은 것 | 다시 계산한 것 |")
    w("|---|---|")
    w(f"| 식품 리뷰 {N:,}건 | 실제 식품은 약 {round(N*k/n, -2):,.0f}건(약 {k/n*100:.0f}%) 추정. 나머지는 비식품(약 14%)·식품인지 불명(약 5%) |")
    w(f"| 가장 많은 카테고리: 수산 {old_cnt.iloc[0]:,}건 | 가장 많은 카테고리: 가공·간편식 (300개 중 {int((fm['category']=='가공·간편식').sum())}개) |")
    w(f"| 부정 비율이 높은 곳: 채소·수산·과일 (63~65%) | 채소·수산은 여전히 높음. 과일·유제품·계란은 표본이 적어 판단 보류 |")
    w(f"| 단어 필터 카테고리를 그대로 사용 | 필터 카테고리는 {pct(agree.mean())}만 맞음 → 이후 분석은 Claude 카테고리 사용 |")
    w("")
    w("> 1주차 원래 요약(`week1_summary.md`)은 기록으로 남겨 두고 수정하지 않았습니다. 맨 위에 이 문서를 보라는 안내만 추가했습니다.")

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"저장: {OUT_MD}\n저장: {OUT_PNG}")


if __name__ == "__main__":
    main()
