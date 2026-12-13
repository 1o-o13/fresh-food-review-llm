"""1주차 3단계: 기본 통계(EDA) + 차트 + 요약 리포트

만드는 것:
  reports/01_category_counts.png   카테고리별 리뷰 수
  reports/02_negative_ratio.png    카테고리별 부정 리뷰 비율
  reports/03_length_hist.png       리뷰 길이 분포
  reports/week1_summary.md         숫자 요약 + 부정 리뷰 샘플 + 자주 나오는 단어

실행: python src/eda.py
"""
from collections import Counter
from pathlib import Path
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed" / "food_reviews.csv"
REPORT_DIR = ROOT / "reports"

plt.rcParams["font.family"] = "Malgun Gothic"   # 윈도우 한글 폰트
plt.rcParams["axes.unicode_minus"] = False

# 너무 흔해서 의미 없는 단어
STOPWORDS = {"너무", "정말", "진짜", "그냥", "좀", "잘", "더", "안", "다", "것", "같아요",
             "있어요", "합니다", "했는데", "하고", "있는", "이", "그", "저", "또", "많이", "제품", "상품"}


def top_words(texts: pd.Series, n: int = 20) -> list[tuple[str, int]]:
    counter: Counter[str] = Counter()
    for t in texts:
        for w in re.findall(r"[가-힣]{2,}", t):
            if w not in STOPWORDS:
                counter[w] += 1
    return counter.most_common(n)


def main() -> None:
    df = pd.read_csv(DATA)
    REPORT_DIR.mkdir(exist_ok=True)

    # 1) 카테고리별 리뷰 수
    counts = df["category"].value_counts()
    ax = counts.plot.bar(color="#4C78A8", figsize=(8, 4.5), rot=0)
    ax.set_title("카테고리별 식품 리뷰 수")
    ax.set_ylabel("리뷰 수")
    plt.tight_layout(); plt.savefig(REPORT_DIR / "01_category_counts.png", dpi=120); plt.close()

    # 2) 카테고리별 부정 비율
    neg_ratio = (df.assign(neg=df["label"].eq("부정"))
                   .groupby("category")["neg"].mean().sort_values(ascending=False) * 100)
    ax = neg_ratio.plot.bar(color="#E45756", figsize=(8, 4.5), rot=0)
    ax.set_title("카테고리별 부정 리뷰 비율 (%)")
    ax.set_ylabel("%")
    plt.tight_layout(); plt.savefig(REPORT_DIR / "02_negative_ratio.png", dpi=120); plt.close()

    # 3) 리뷰 길이 분포
    ax = df["length"].clip(upper=200).plot.hist(bins=40, color="#72B7B2", figsize=(8, 4.5))
    ax.set_title("리뷰 길이 분포 (200자 이상은 200으로 묶음)")
    ax.set_xlabel("글자 수")
    plt.tight_layout(); plt.savefig(REPORT_DIR / "03_length_hist.png", dpi=120); plt.close()

    # 4) 요약 리포트
    neg = df[df["label"] == "부정"]
    lines = [
        "# 1주차 EDA 요약",
        "",
        "> **6주차 보충**: 이 숫자는 단어 필터 기준입니다. Claude로 다시 분류해 보니 실제 식품 리뷰는 약 81%(약 4,400건)였고, 필터 카테고리는 54%만 맞았습니다. 고친 숫자는 [week6_week1_recount.md](week6_week1_recount.md)를 보세요. 아래 내용은 기록으로 남겨 두었습니다.",
        "",
        f"- 식품 리뷰 수: **{len(df):,}건**",
        f"- 부정 리뷰(별점 1~2): **{len(neg):,}건 ({len(neg)/len(df)*100:.1f}%)**",
        f"- 신선도 관련 단어가 들어간 리뷰: **{df['has_freshness_word'].mean()*100:.1f}%**",
        f"- 리뷰 길이 중앙값: **{df['length'].median():.0f}자**",
        "",
        "## 카테고리별 리뷰 수 / 부정 비율",
        "| 카테고리 | 리뷰 수 | 부정 비율 |",
        "|---|---|---|",
    ]
    for cat in counts.index:
        lines.append(f"| {cat} | {counts[cat]:,} | {neg_ratio[cat]:.1f}% |")

    lines += ["", "## 부정 리뷰에서 자주 나오는 단어 TOP 20",
              ", ".join(f"{w}({c})" for w, c in top_words(neg["review"])), ""]

    lines += ["## 카테고리별 부정 리뷰 샘플 (각 3개)"]
    for cat in counts.index:
        lines.append(f"\n### {cat}")
        sample = neg[neg["category"] == cat].sample(min(3, (neg["category"] == cat).sum()), random_state=42)
        for r in sample["review"]:
            lines.append(f"- {r}")

    lines += ["", "## 다음 주(2주차)에 할 일",
              "- 위 샘플을 읽고 불만 유형(신선도/포장/배송/맛/양·가격/손질 상태) 기준이 맞는지 점검",
              "- 리뷰 200개를 직접 라벨링해서 정답셋 만들기"]

    (REPORT_DIR / "week1_summary.md").write_text("\n".join(lines), encoding="utf-8")
    print("리포트 생성 완료 →", REPORT_DIR)


if __name__ == "__main__":
    main()
