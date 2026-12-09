"""3주차 2단계: 정답셋 vs LLM 예측 비교

만드는 것:
  reports/week3_eval_<예측이름>.md      정확도 요약 + 유형별 성능 + 혼동표
  reports/week3_disagree_<예측이름>.xlsx 정답과 LLM이 다르게 판단한 리뷰 목록 (4주차 프롬프트 개선 재료)

실행: python src/evaluate.py --pred claude_sonnet            # data/predictions/pred_claude_sonnet.csv 평가
      python src/evaluate.py --pred ollama_exaone3.5-7.8b

주의: 정답셋(v3)은 Claude가 만들고 사람이 확인하는 방식이라, Claude 모델 점수는 실제보다 높게 나올 수 있다.
      다른 회사 모델(EXAONE 등) 점수와 함께 봐야 공정하다.
"""
import argparse
from pathlib import Path

import pandas as pd

from sheet_columns import read_labels

ROOT = Path(__file__).resolve().parents[1]
GOLD_FILES = {"200": ROOT / "data" / "labeling" / "labeling_200.xlsx",
              "holdout": ROOT / "data" / "labeling" / "holdout_60.xlsx",
              "holdout2": ROOT / "data" / "labeling" / "holdout2_60.xlsx"}
PRED_DIR = ROOT / "data" / "predictions"
REPORT_DIR = ROOT / "reports"
TYPES = ["신선도", "포장", "배송", "맛", "양·가격", "손질상태", "기타", "불만없음"]


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def md_table(df: pd.DataFrame, index: bool = False) -> str:
    """마크다운 표 (추가 패키지 없이)."""
    if index:
        df = df.reset_index()
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(lines)


def evaluate(pred_name: str, gold_name: str = "200", prefix: str = "week3", write: bool = True) -> dict:
    gold = read_labels(GOLD_FILES[gold_name])[["id", "category_checked", "rating", "review", "is_food", "main", "sub", "memo"]]
    missing = gold["is_food"].isna().sum()
    if missing:
        raise SystemExit(f"정답셋에 식품여부가 비어 있는 행이 {missing}개 있어요.")

    pred = pd.read_csv(PRED_DIR / f"pred_{pred_name}.csv")
    n_failed = int(pred["is_food"].isna().sum())   # 실패한 예측은 오답으로 계산
    df = gold.merge(pred[["id", "is_food", "main", "sub", "reason"]], on="id", suffixes=("_gold", "_pred"))
    df["sub_gold"] = df["sub_gold"].fillna("없음")

    # 1) 식품여부 정확도 (전체)
    food_acc = (df["is_food_gold"] == df["is_food_pred"]).mean()

    # 2) 주 불만유형 정확도 (정답이 식품=Y인 리뷰만)
    f = df[df["is_food_gold"] == "Y"].copy()
    f["exact"] = f["main_gold"] == f["main_pred"]
    # 느슨한 기준: LLM의 주 유형이 정답의 주/부 유형 중 하나와 맞으면 정답
    f["loose"] = f.apply(lambda r: r["main_pred"] in {r["main_gold"], r["sub_gold"]}, axis=1)

    # 3) 유형별 정밀도/재현율
    rows = []
    for t in TYPES:
        tp = ((f["main_gold"] == t) & (f["main_pred"] == t)).sum()
        n_gold = (f["main_gold"] == t).sum()
        n_pred = (f["main_pred"] == t).sum()
        rows.append({"유형": t, "정답 개수": n_gold, "예측 개수": n_pred,
                     "정밀도": pct(tp / n_pred) if n_pred else "-",
                     "재현율": pct(tp / n_gold) if n_gold else "-"})
    per_type = pd.DataFrame(rows)
    confusion = pd.crosstab(f["main_gold"], f["main_pred"].fillna("실패"), rownames=["정답"], colnames=["예측"])

    result = {"food_acc": food_acc, "exact": f["exact"].mean(), "loose": f["loose"].mean(), "n": len(df),
              "n_food": len(f), "failed": n_failed, "per_type": per_type, "confusion": confusion, "df": df}
    if not write:
        return result
    REPORT_DIR.mkdir(exist_ok=True)
    lines = [
        f"# 평가 결과 ({pred_name}, 정답: {GOLD_FILES[gold_name].name})",
        "",
        "> 정답셋은 Claude가 만들고 사람이 확인하는 방식이라 Claude 모델 점수는 실제보다 높게 나올 수 있음.",
        "",
        f"- 식품여부 정확도: **{pct(food_acc)}** ({len(df)}개)",
        f"- 주 불만유형 정확도(엄격): **{pct(f['exact'].mean())}** (정답이 식품인 리뷰 {len(f)}개)",
        f"- 주 불만유형 정확도(느슨, 정답의 주/부 중 하나와 일치): **{pct(f['loose'].mean())}**",
        f"- 예측 실패: {n_failed}건 (오답으로 계산)",
        "",
        "## 유형별 성능",
        md_table(per_type),
        "",
        "## 혼동표 (행=정답, 열=LLM 예측)",
        md_table(confusion, index=True),
        "",
        "## 읽는 법",
        "- 정밀도: LLM이 'X'라고 한 것 중 실제로 X인 비율 → 낮으면 LLM이 X를 남발함",
        "- 재현율: 실제 X 중 LLM이 X로 찾아낸 비율 → 낮으면 LLM이 X를 놓침",
        "- 혼동표에서 대각선 밖의 큰 숫자 = 기준이 헷갈리는 유형 쌍 → 가이드 보강 대상",
    ]
    (REPORT_DIR / f"{prefix}_eval_{pred_name}.md").write_text("\n".join(lines), encoding="utf-8")

    disagree = df[(df["is_food_gold"] != df["is_food_pred"]) |
                  ((df["is_food_gold"] == "Y") & (df["main_gold"] != df["main_pred"]))]
    out = disagree[["id", "category_checked", "rating", "review", "is_food_gold", "is_food_pred",
                    "main_gold", "main_pred", "sub_gold", "sub_pred", "memo", "reason"]].rename(columns={
        "category_checked": "카테고리", "rating": "별점", "review": "리뷰 원문(고객 글)",
        "is_food_gold": "식품여부_정답", "is_food_pred": "식품여부_LLM", "main_gold": "주유형_정답",
        "main_pred": "주유형_LLM", "sub_gold": "부유형_정답", "sub_pred": "부유형_LLM",
        "memo": "정답 판단 근거", "reason": "LLM 판단 근거"})
    out.to_excel(REPORT_DIR / f"{prefix}_disagree_{pred_name}.xlsx", index=False)

    print("\n".join(lines[4:8]))
    print(f"불일치 {len(disagree)}건 → reports/{prefix}_disagree_{pred_name}.xlsx")
    result["disagree"] = len(disagree)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pred", required=True, help="예측 파일 이름에서 pred_ 뒤 부분 (예: claude_sonnet)")
    parser.add_argument("--gold", choices=list(GOLD_FILES), default="200", help="200=정답셋, holdout=시험용 60개")
    parser.add_argument("--prefix", default="week3", help="보고서 파일 앞머리 (week3, week4)")
    a = parser.parse_args()
    evaluate(a.pred, a.gold, a.prefix)


if __name__ == "__main__":
    main()
