"""주간 리뷰 배치 검증 — 기계적으로 확인할 수 있는 것은 코드가, 판단이 필요한 것은 검증 에이전트가 본다.

코드가 확인하는 것 (PASS/FAIL로 출력):
  1. 분류 결과가 모든 리뷰에 있는가 (빠진 행, 실패한 행)
  2. 불만 리뷰 수 = 불만 유형별 합계 = 카테고리별 합계
  3. 리포트에 '고객 원문'으로 인용한 글이 원문과 한 글자도 다르지 않은가
  4. 불만 리뷰마다 고객 조치 제안이 하나씩 있는가

에이전트가 읽을 자료를 만드는 것:
  - _workspace/02_qa_sample.md     무작위 30개: 원문 + Claude 분류 + 판단 근거 (가이드 기준으로 맞는지 판단용)
  - _workspace/02_qa_citations.md  개선 제안마다 근거로 든 리뷰 ID의 원문 (제안이 원문을 왜곡했는지 판단용)

실행 (프로젝트 폴더에서): python .claude/skills/review-qa-check/scripts/check_batch.py --batch week_batch_300
"""
import argparse
import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
TYPES = ["신선도", "포장", "배송", "맛", "양·가격", "손질상태", "기타"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True)
    ap.add_argument("--sample", type=int, default=30)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    raw = pd.read_csv(ROOT / "data" / "weekly" / f"{a.batch}.csv", usecols=["id", "rating", "review"])   # 다른 열(category 등)이 있으면 분류 결과와 이름이 겹침
    sys.path.insert(0, str(ROOT / "src"))
    from corrections import load_pred   # AI 분류 결과 + 검토 수정 (리포트와 같은 값으로 확인)
    pred, corr = load_pred(a.batch)
    print(f"검토 수정 반영: {corr['id'].nunique()}건")
    ws = ROOT / "_workspace"; ws.mkdir(exist_ok=True)
    fails = 0

    def check(ok: bool, msg: str) -> None:
        nonlocal fails
        print(("PASS " if ok else "FAIL ") + msg)
        fails += 0 if ok else 1

    # 1. 빠진 행
    m = raw.merge(pred, on="id", how="left", validate="one_to_one")
    missing = m["is_food"].isna().sum()
    check(missing == 0, f"분류 결과가 없는 리뷰 {missing}개 (전체 {len(raw)}개)")

    # 2. 합계 일치 (불만 = 식품 리뷰 중 has_complaint Y)
    comp = m[(m["is_food"] == "Y") & (m["has_complaint"] == "Y")]
    bad_type = sorted(set(comp["main"]) - set(TYPES))
    check(not bad_type, f"불만 리뷰의 주 유형이 7가지 안에 있음 (밖에 있는 값: {bad_type or '없음'})")
    check(comp["main"].value_counts().sum() == len(comp) == comp["category"].value_counts().sum(),
          f"불만 {len(comp)}건 = 유형별 합계 = 카테고리별 합계")

    # 3. 리포트의 고객 원문 인용이 원문 그대로인가 (report.py는 줄바꿈→공백, |→/ 로만 바꿈)
    rep = ROOT / "reports" / "week5_quality_report.md"
    if rep.exists():
        orig = {r.id: str(r.review).replace("\n", " ").replace("|", "/") for r in raw.itertuples()}
        quotes = re.findall(r'\*\*고객 원문\*\* \(리뷰 (\w+), 별점 \d\): "(.*)"', rep.read_text(encoding="utf-8"))
        wrong = [i for i, t in quotes if orig.get(i) != t]
        check(bool(quotes) and not wrong, f"리포트 고객 원문 인용 {len(quotes)}개가 원문과 같음 (다른 것: {wrong or '없음'})")
    else:
        check(False, "reports/week5_quality_report.md 가 없음")

    # 4. 조치 제안이 불만 리뷰와 하나씩 짝이 맞는가
    from suggest_action import ACTIONS, action_path, load_actions
    if action_path(a.batch).exists():
        act = load_actions(a.batch)
        check(sorted(act["id"]) == sorted(comp["id"]) and act["action"].isin(ACTIONS).all() and act["gave_up"].isin(["Y", "N"]).all(),
              f"조치 제안 {len(act)}건 = 불만 {len(comp)}건, 조치는 정해진 {len(ACTIONS)}가지 안에 있음")
    else:
        check(False, f"{action_path(a.batch).name} 가 없음")

    # 에이전트용 자료: 무작위 표본
    s = m.sample(min(a.sample, len(m)), random_state=a.seed).sort_values("id")
    lines = [f"# 무작위 {len(s)}개 (seed {a.seed}) — 고객 원문은 수정 없이 그대로\n"]
    for r in s.itertuples():
        lines += [f"## {r.id} (별점 {r.rating})", f"- 고객 원문: \"{r.review}\"",
                  f"- Claude 분류: 식품 {r.is_food} / 카테고리 {r.category} / 불만 {r.has_complaint} / 주 {r.main} / 부 {r.sub}",
                  f"- Claude 판단 근거: {r.reason}", ""]
    (ws / "02_qa_sample.md").write_text("\n".join(lines), encoding="utf-8")

    # 에이전트용 자료: 개선 제안 인용
    sug_path = ROOT / "reports" / f"week5_suggestions_{a.batch}.json"
    lines = ["# 개선 제안별 근거 리뷰 원문\n"]
    if sug_path.exists():
        rv = dict(zip(raw["id"], raw["review"]))
        cls = {r.id: f"{r.category} / 주 {r.main}" for r in m.itertuples()}
        for k, sg in enumerate(json.loads(sug_path.read_text(encoding="utf-8")), 1):
            ids = sorted(set(re.findall(r"[A-Z]\d{3,}", sg["evidence"] + " " + sg["action"] + " " + sg["check"])))
            lines += [f"## 제안 {k}: {sg['category']} · {sg['complaint_type']}",
                      f"- 근거(Claude 작성): {sg['evidence']}", f"- 할 일(Claude 작성): {sg['action']}",
                      f"- 효과 확인(Claude 작성): {sg['check']}", "- 인용된 리뷰 원문 [Claude 분류]:"]
            lines += [f"  - {i} [{cls.get(i, '-')}]: \"{rv.get(i, '(이 배치에 없는 ID!)')}\"" for i in ids]
            lines.append("")
    else:
        lines.append("(개선 제안 파일 없음)")
    (ws / "02_qa_citations.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"자료 저장: _workspace/02_qa_sample.md, _workspace/02_qa_citations.md")
    print(f"결과: FAIL {fails}건")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
