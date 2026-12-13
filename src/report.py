"""5주차: 주간 품질 리포트 자동 생성

입력  data/weekly/<배치>.csv                         (id, rating, review …)  ← 이번 주 리뷰
      data/predictions/pred_claude_sonnet_v3_<배치>.csv  ← classify.py --prompt v3 결과 (6주차 전 배치는 v2c)
출력  reports/week5_quality_report.md   리포트 본문
      reports/week5_complaint_types.png  불만 유형 막대그래프
      reports/week5_classified_reviews.xlsx  리뷰별 분류 결과 (담당 부서가 원문을 직접 확인할 때)

리포트 구성
  1. 요약 숫자 (리뷰 수, 불만 비율, 비식품 제외 수)
  2. 전체 불만 유형 TOP3 + 담당 부서
  3. 카테고리별 불만 TOP3
  4. 카테고리별 대표 리뷰 (고객 원문 그대로, 수정하지 않음)
  5. 고객 조치 제안 (suggest_action.py 결과: 안전 확인·재배송·환불·부서 개선, 교환 포기 고객)
  6. 개선 제안 (Claude 작성 → '검토 필요' 표시. 숫자·사실은 위 집계와 원문에서만 가져오게 함)

실행: python src/classify.py --backend claude --model sonnet --prompt v3 --input data/weekly/week_batch_300.csv
      python src/suggest_action.py --batch week_batch_300
      python src/report.py --batch week_batch_300
      python src/report.py --batch week_batch_300 --no-llm     # 개선 제안 없이 (Claude 호출 안 함)
"""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import matplotlib
import pandas as pd

from corrections import load_pred
from suggest_action import ACTIONS, load_actions, random_score

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WEEKLY = ROOT / "data" / "weekly"
PRED_DIR = ROOT / "data" / "predictions"
REPORTS = ROOT / "reports"

COMPLAINTS = ["신선도", "포장", "배송", "맛", "양·가격", "손질상태", "기타"]
DEPT = {"신선도": "품질팀·산지", "포장": "물류센터", "배송": "배송·CS", "맛": "MD(상품 선택)",
        "양·가격": "MD(가격 정책)", "손질상태": "가공·선별", "기타": "상황별(CS·MD)"}
FOOD_CATS = ["과일", "채소", "육류", "수산", "유제품·계란", "가공·간편식", "식품(상품 불명)"]
MIN_DETAIL = 15        # 카테고리 상세 분석을 할 최소 식품 리뷰 수 (이보다 적으면 '표본 적음')

# 그래프 색 (dataviz 기본 팔레트: 단일 계열은 파랑 한 색, 글자는 회색 계열)
BAR, INK, INK2, GRID = "#2370cd", "#191919", "#666666", "#e7e7e7"


def load(batch: str) -> pd.DataFrame:
    raw = pd.read_csv(WEEKLY / f"{batch}.csv", usecols=["id", "rating", "review"])   # 다른 열(category 등)이 있으면 분류 결과와 이름이 겹침
    pred, corr = load_pred(batch)   # AI 분류 결과 + 검토 수정(corrections_<배치>.csv)
    df = raw.merge(pred[["id", "is_food", "category", "has_complaint", "main", "sub", "reason"]], on="id")
    assert len(df) == len(raw), "분류 결과가 빠진 리뷰가 있어요"
    df.attrs["n_corrected"] = corr["id"].nunique()
    df.attrs["prompt_label"] = pred.attrs["prompt_label"]
    return df


def load_review_notes(batch: str, n: int) -> list:
    """개선 제안별 검토 메모. Claude가 쓴 제안 문장은 고치지 않고, 검토에서 찾은 점만 따로 붙입니다."""
    p = REPORTS / f"week5_suggestion_review_{batch}.json"
    if not p.exists():
        return [[] for _ in range(n)]
    notes = json.loads(p.read_text(encoding="utf-8"))
    assert len(notes) == n, f"검토 메모 {len(notes)}개와 개선 제안 {n}개의 수가 달라요 (제안을 새로 만들었다면 메모도 다시 써야 해요)"
    return [x["notes"] for x in notes]


def pct(a: float, b: float) -> str:
    # 반올림은 0.5에서 올림(대시보드 JavaScript Math.round와 같은 방식). 파이썬 기본 반올림은 62.5 → 62가 될 수 있음
    return f"{int(a / b * 100 + 0.5)}%" if b else "-"


def md_table(rows: list, cols: list) -> str:
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(str(r[c]) for c in cols) + " |" for r in rows]
    return "\n".join(out)


def pick_quotes(sub: pd.DataFrame, n: int = 1) -> list:
    """대표 리뷰 고르기 (원문은 고치지 않는다). 우선순위:
    ① 불만 이유가 적힌 리뷰 (분류 근거가 '근거 없음'·규칙 6인 리뷰는 뒤로 — 담당 부서가 읽어도 할 일을 알 수 없음)
    ② 다른 불만이 섞이지 않은 리뷰 ③ 20~150자 ④ 별점 낮은 순"""
    s = sub.copy()
    s["len"] = s["review"].str.len()
    s["fit"] = ((s["len"] >= 20) & (s["len"] <= 150)).astype(int)
    s["pure"] = (s["sub"].fillna("없음") == "없음").astype(int)
    s["informative"] = (~s["reason"].astype(str).str.contains("근거 없음|규칙 6")).astype(int)
    s = s.sort_values(["informative", "pure", "fit", "rating", "len"], ascending=[False, False, False, True, True])
    return s.head(n).to_dict("records")


def quote(r: dict) -> str:
    text = str(r["review"]).replace("\n", " ").replace("|", "/")
    return f"> **고객 원문** (리뷰 {r['id']}, 별점 {int(r['rating'])}): \"{text}\""


def chart(counts: pd.Series, total_complaints: int, path: Path) -> None:
    plt.rcParams["font.family"] = "Malgun Gothic"
    s = counts.sort_values()
    fig, ax = plt.subplots(figsize=(7, 3.6), dpi=150)
    bars = ax.barh(s.index, s.values, color=BAR, height=0.6)
    for b, v in zip(bars, s.values):
        ax.text(b.get_width() + 0.4, b.get_y() + b.get_height() / 2, f"{v}건 ({v / total_complaints * 100:.0f}%)",
                va="center", fontsize=9, color=INK)
    ax.set_title(f"불만 리뷰 {total_complaints}건의 주 불만 유형", loc="left", fontsize=11, color=INK)
    ax.tick_params(colors=INK2, labelsize=9, length=0)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "bottom"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color("#c2c2c2")
    ax.set_xlim(0, s.max() * 1.3)
    ax.set_xticklabels([])
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


ACTION_MEANING = {"안전 확인": "먹고 아팠거나 벌레·이물질이 나옴 → 품질팀이 가장 먼저 확인", "재배송": "받은 물건에 문제가 있음 → 새 상품 보내기",
                  "환불": "물건에 문제가 있고 다시 보내도 해결되지 않음", "부서 개선": "맛·양·가격 등의 아쉬움 → 개별 보상 없이 부서가 개선"}


def action_section(act: pd.DataFrame) -> list:
    """고객 조치 제안: 안전 확인 리뷰와 교환을 포기한 고객은 원문을 모두 싣는다."""
    ok, n = random_score()
    safety, gave = act[act["action"] == "안전 확인"], act[act["gave_up"] == "Y"]
    return ["## 5. 고객 조치 제안 (Claude 작성 · 담당자 확인 필요)",
            f"불만 리뷰 {len(act)}건마다 고객에게 할 조치를 하나씩 제안했습니다. 기준은 `docs/action_guide.md`이고, 시험 리뷰 {n}개 중 {ok}개를 맞혔습니다. "
            "실제 보상은 주문 내역과 사진을 확인한 뒤 정해야 합니다.", "",
            md_table([{"조치": a, "건수": f"{(act['action'] == a).sum()}건", "뜻": ACTION_MEANING[a]} for a in ACTIONS], ["조치", "건수", "뜻"]),
            "", f"### 가장 먼저 확인할 리뷰 {len(safety)}건", "리뷰만으로 식품이 원인이라고 단정할 수 없습니다. 확인이 필요하다는 뜻입니다.", "",
            "\n\n".join(quote(r) for r in safety.to_dict("records")) or "(없음)",
            "", f"### 교환·반품을 포기한 고객 {len(gave)}건", "교환이나 반품을 하지 않았거나 못 했다고 쓴 고객입니다. 접수 기록에 남지 않았을 수 있어 먼저 연락할 목록으로 모았습니다.", "",
            "\n\n".join(f"{quote(r)}\n>\n> 조치 제안: {r['action']}" for r in gave.to_dict("records")) or "(없음)"]


SUGGEST_SCHEMA = {
    "type": "object",
    "properties": {"suggestions": {"type": "array", "items": {
        "type": "object",
        "properties": {"category": {"type": "string"}, "complaint_type": {"type": "string"},
                       "department": {"type": "string"},
                       "evidence": {"type": "string"}, "action": {"type": "string"}, "check": {"type": "string"}},
        "required": ["category", "complaint_type", "department", "evidence", "action", "check"],
        "additionalProperties": False}}},
    "required": ["suggestions"], "additionalProperties": False}

SUGGEST_SYSTEM = """당신은 식품 이커머스 회사의 품질 개선 담당자입니다.
아래 '이번 주 리뷰 집계'와 '고객 원문'만 근거로, 카테고리별 주요 불만에 대한 개선 제안을 작성하세요.

규칙
- 근거(evidence)에는 집계 숫자(건수)와 고객 원문 리뷰 ID를 그대로 인용합니다. 집계·원문에 없는 숫자나 사실을 만들지 마세요.
- 행동(action)은 담당 부서가 바로 실행할 수 있게 구체적으로 씁니다. 누가, 무엇을, 얼마나(횟수·범위)를 적습니다.
  예: ❌ "포장을 개선한다" → ✅ "물류센터: 냉동 상품 출고 시 아이스팩을 1개에서 2개로 늘리고, 1주일간 녹아서 도착 불만 건수를 비교"
- 원인이 리뷰로 확인되지 않으면 '원인 확인 필요'라고 쓰고, 확인 방법(예: 해당 입고분 샘플 검사)을 행동으로 제안합니다.
- 확인(check)에는 다음 주 리포트에서 무엇을 보면 효과를 알 수 있는지 씁니다.
- 업계·조리 용어는 풀어서 씁니다. 한국어로 씁니다.
- 제안은 최대 6개. 건수가 많은 불만부터.
"""


def suggest(summary_text: str) -> list:
    """Claude 구독(claude -p)으로 개선 제안을 받는다. 실패하면 빈 목록."""
    exe = shutil.which("claude")
    if exe is None:
        print("claude 명령이 없어 개선 제안을 건너뜁니다.")
        return []
    work = Path(tempfile.mkdtemp(prefix="report_"))
    (work / "sys.txt").write_text(SUGGEST_SYSTEM, encoding="utf-8")
    cmd = [exe, "-p", "--output-format", "json", "--json-schema", json.dumps(SUGGEST_SCHEMA, ensure_ascii=False),
           "--model", "sonnet", "--system-prompt-file", str(work / "sys.txt"),
           "--tools", "", "--allowedTools", "StructuredOutput", "--disable-slash-commands", "--strict-mcp-config",
           "--no-session-persistence"]
    r = subprocess.run(cmd, input=summary_text, capture_output=True, text=True, encoding="utf-8", cwd=work, timeout=600)
    try:
        d = json.loads(r.stdout)
        return d["structured_output"]["suggestions"]
    except (json.JSONDecodeError, KeyError, TypeError):
        print("개선 제안 생성 실패:", (r.stderr or r.stdout)[:300])
        return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", default="week_batch_300")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--refresh", action="store_true", help="저장된 개선 제안을 무시하고 새로 만듦")
    args = ap.parse_args()

    df = load(args.batch)
    n_all = len(df)
    food = df[df["is_food"] == "Y"]
    comp = food[food["main"].isin(COMPLAINTS)]
    n_food, n_comp = len(food), len(comp)
    act = comp.merge(load_actions(args.batch).rename(columns={"reason": "act_reason"}), on="id", validate="one_to_one")
    assert len(act) == n_comp, "조치 제안이 빠진 불만 리뷰가 있어요 (suggest_action.py를 먼저 실행)"
    type_counts = comp["main"].value_counts().reindex(COMPLAINTS, fill_value=0)
    type_counts = type_counts[type_counts > 0].sort_values(ascending=False)

    REPORTS.mkdir(exist_ok=True)
    chart(type_counts, n_comp, REPORTS / "week5_complaint_types.png")

    # --- 카테고리별 집계 ---
    cat_rows, details, llm_lines = [], [], []
    for cat in FOOD_CATS:
        f = food[food["category"] == cat]
        if f.empty:
            continue
        c = f[f["main"].isin(COMPLAINTS)]
        top = c["main"].value_counts().head(3)
        top_txt = ", ".join(f"{t} {v}건" for t, v in top.items()) or "-"
        small = len(f) < MIN_DETAIL
        cat_rows.append({"카테고리": cat, "식품 리뷰": len(f), "불만 리뷰": len(c), "불만 비율": pct(len(c), len(f)),
                         "불만 TOP3 (주 불만 기준)": top_txt, "비고": "표본 적음(참고만)" if small else ""})
        if small or c.empty:
            continue
        block = [f"### {cat} — 식품 리뷰 {len(f)}건 중 불만 {len(c)}건 ({pct(len(c), len(f))})"]
        llm_lines.append(f"[{cat}] 식품 리뷰 {len(f)}건, 불만 {len(c)}건. 불만 TOP3: {top_txt}")
        for t, v in top.items():
            block.append(f"\n**{t} {v}건** · 담당: {DEPT[t]}")
            for q in pick_quotes(c[c["main"] == t], n=1):
                block.append(quote(q))
            for q in c[c["main"] == t].head(5).to_dict("records"):   # 개선 제안용 원문 (최대 5개)
                llm_lines.append(f"  - {t} / 리뷰 {q['id']} (별점 {int(q['rating'])}): {q['review']}")
        details.append("\n".join(block))

    # --- 개선 제안 ---
    suggestions = []
    cache = REPORTS / f"week5_suggestions_{args.batch}.json"   # 같은 배치는 제안을 다시 만들지 않음 (--refresh로 새로)
    if cache.exists() and not args.refresh and not args.no_llm:
        suggestions = json.loads(cache.read_text(encoding="utf-8"))
        print(f"저장된 개선 제안 사용: {cache.name}")
    elif not args.no_llm:
        summary = (f"이번 주 리뷰 {n_all}건, 식품 리뷰 {n_food}건, 불만 리뷰 {n_comp}건.\n"
                   f"전체 불만 유형: " + ", ".join(f"{t} {v}건" for t, v in type_counts.items()) + "\n\n"
                   "카테고리별 집계와 고객 원문:\n" + "\n".join(llm_lines))
        suggestions = suggest(summary)
        if suggestions:
            cache.write_text(json.dumps(suggestions, ensure_ascii=False, indent=1), encoding="utf-8")

    # --- 리뷰별 결과 엑셀 ---
    out = df[["id", "category", "rating", "review", "is_food", "has_complaint", "main", "sub", "reason"]].merge(
        act[["id", "action", "gave_up", "act_reason", "review_note"]], on="id", how="left").rename(columns={
        "action": "조치 제안(LLM)", "gave_up": "교환 포기", "act_reason": "조치 근거(LLM 작성)", "review_note": "조치 검토 수정",
        "id": "리뷰 ID", "category": "카테고리(LLM)", "rating": "별점", "review": "리뷰 원문(고객 글, 수정 금지)",
        "is_food": "식품여부", "has_complaint": "불만여부", "main": "주 불만유형", "sub": "부 불만유형",
        "reason": "분류 근거(LLM 작성)"})
    out.to_excel(REPORTS / "week5_classified_reviews.xlsx", index=False)

    # --- 리포트 본문 ---
    top3 = list(type_counts.head(3).items())
    lines = [
        "# 주간 신선식품 리뷰 품질 리포트 (샘플)",
        "",
        f"> 자동 생성 리포트입니다. 리뷰 분류: Claude Sonnet ({df.attrs['prompt_label']})" + (f" + 검토에서 고친 리뷰 {df.attrs['n_corrected']}건(`data/predictions/corrections_{args.batch}.csv`)" if df.attrs.get('n_corrected') else "") + ". 개선 제안: Claude 작성 → **담당 부서 검토 필요**.",
        f"> 원본 데이터에 날짜·상품명이 없어, 공개 리뷰 {n_all}건을 '한 주치 리뷰'로 가정한 샘플입니다.",
        "",
        "## 1. 이번 주 요약",
        md_table([
            {"항목": "전체 리뷰", "값": f"{n_all}건"},
            {"항목": "식품이 아니거나 상품을 알 수 없어 제외", "값": f"{n_all - n_food}건 ({pct(n_all - n_food, n_all)})"},
            {"항목": "식품 리뷰", "값": f"{n_food}건"},
            {"항목": "그중 불만이 있는 리뷰", "값": f"{n_comp}건 ({pct(n_comp, n_food)})"},
        ], ["항목", "값"]),
        "",
        "## 2. 불만 유형 TOP3 (전체)",
        md_table([{"순위": i + 1, "불만 유형": t, "건수": f"{v}건", "불만 리뷰 중 비율": pct(v, n_comp), "담당 부서": DEPT[t]}
                  for i, (t, v) in enumerate(top3)], ["순위", "불만 유형", "건수", "불만 리뷰 중 비율", "담당 부서"]),
        "",
        "![불만 유형](week5_complaint_types.png)",
        "",
        "## 3. 카테고리별 불만",
        md_table(cat_rows, ["카테고리", "식품 리뷰", "불만 리뷰", "불만 비율", "불만 TOP3 (주 불만 기준)", "비고"]),
        "",
        f"※ 식품 리뷰가 {MIN_DETAIL}건 미만인 카테고리는 숫자가 작아 비율이 크게 흔들리므로 참고만 합니다.",
        "",
        "## 4. 카테고리별 대표 리뷰",
        "고객이 쓴 글을 **고치지 않고 그대로** 옮겼습니다. 대표 리뷰는 그 불만만 있는 리뷰 중 별점이 낮고 길이가 적당한(20~150자) 것을 자동으로 골랐습니다.",
        "",
        "\n\n".join(details),
        "",
        *action_section(act),
        "",
        "## 6. 개선 제안 (Claude 작성 · 담당 부서 검토 필요)",
    ]
    if suggestions:
        lines.append("근거의 숫자와 리뷰 ID는 위 집계·원문에서만 가져오도록 지시했습니다. 실행 전 담당 부서가 원문을 확인해주세요.\n")
        lines.append(md_table([{"#": i + 1, "카테고리": s["category"], "불만": s["complaint_type"], "담당": s["department"],
                                "근거": s["evidence"], "제안 행동": s["action"], "효과 확인 방법": s["check"]}
                               for i, s in enumerate(suggestions)],
                              ["#", "카테고리", "불만", "담당", "근거", "제안 행동", "효과 확인 방법"]))
        notes = load_review_notes(args.batch, len(suggestions))
        if any(notes):
            lines.append("\n**검토 메모** (위 표는 Claude가 쓴 그대로 두고, 검토에서 찾은 점을 따로 적었습니다)\n")
            lines += [f"- 제안 {i + 1}: {t}" for i, ns in enumerate(notes) for t in ns]
    else:
        lines.append("(이번 실행에서는 개선 제안을 만들지 않았습니다.)")
    lines += ["", "## 7. 이 리포트의 한계",
              "- 분류 정확도: 새 리뷰 60개 시험에서 주 불만유형 약 90%, 카테고리 약 93% (4·5주차 보고서). 10건 중 1건 정도는 틀릴 수 있습니다.",
              "- 불만 유형은 리뷰당 '주 불만' 하나로 셉니다. 두 번째 불만(부 유형)은 리뷰별 엑셀에서 확인할 수 있습니다.",
              "- 원본 리뷰는 별점 1·2(부정)와 4·5(긍정)가 약 1:1이 되도록 수집된 공개 데이터라, 불만 비율은 실제 쇼핑몰보다 높게 나옵니다.",
              f"- 리뷰별 분류 결과: `week5_classified_reviews.xlsx` ({n_all}건)"]
    (REPORTS / "week5_quality_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"리포트 생성: {REPORTS / 'week5_quality_report.md'} (제안 {len(suggestions)}개)")


if __name__ == "__main__":
    main()
