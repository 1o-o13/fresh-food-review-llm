"""불만 리뷰마다 조치(안전 확인 / 재배송 / 환불 / 부서 개선)를 제안하고, 교환·반품을 포기한 고객을 찾는다.

기준: docs/action_guide.md. AI 제안일 뿐이며 실제 보상은 담당자가 주문 내역을 확인하고 정한다.

실행: python src/suggest_action.py --test                    # 시험셋 60개로 채점
      python src/suggest_action.py --batch week_batch_300    # 주간 불만 리뷰에 적용 (classify.py 다음)
"""
import argparse
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from classify import make_claude_runner
from corrections import load_pred

ROOT = Path(__file__).resolve().parents[1]
PRED_DIR = ROOT / "data" / "predictions"
TEST = ROOT / "data" / "labeling" / "action_test_60.csv"
ACTIONS = ["안전 확인", "재배송", "환불", "부서 개선"]
SCHEMA = {"type": "object",
          "properties": {"reason": {"type": "string"},
                         "action": {"type": "string", "enum": ACTIONS},
                         "gave_up": {"type": "string", "enum": ["Y", "N"]}},
          "required": ["reason", "action", "gave_up"], "additionalProperties": False}
INSTRUCTION = """당신은 식품 이커머스 회사의 고객 보상 담당자입니다.
아래 기준에 따라 불만 리뷰 하나에 맞는 조치를 제안하세요. 리뷰에 적히지 않은 사실을 추측하지 마세요.

- reason: 리뷰의 어떤 말에 어떤 규칙을 적용했는지 한국어 1~2문장
- action: 안전 확인 / 재배송 / 환불 / 부서 개선 중 하나
- gave_up: 교환 포기 판단 규칙에 맞으면 Y, 아니면 N

=== 조치 기준 ===
"""


def action_path(batch: str) -> Path:
    return PRED_DIR / f"action_{batch}.csv"


def load_actions(batch: str) -> pd.DataFrame:
    """조치 제안에 사람 검토 수정(corrections_action_<배치>.csv)을 덧씌운다. AI 원래 결과 파일은 고치지 않는다."""
    df = pd.read_csv(action_path(batch))
    df["review_note"] = ""
    path = PRED_DIR / f"corrections_action_{batch}.csv"
    for r in (pd.read_csv(path).itertuples() if path.exists() else []):
        rows = df.index[df["id"] == r.id]
        assert len(rows) == 1 and df.at[rows[0], r.field] == r.before, f"{r.id} {r.field}: 수정 기록의 고치기 전 값과 달라요"
        df.at[rows[0], r.field] = r.after
        df.at[rows[0], "review_note"] += f"[검토 후 수정: {r.before}→{r.after}. 이유: {r.reason}]"
    return df


def build_prompt() -> str:
    text = (ROOT / "docs" / "action_guide.md").read_text(encoding="utf-8")
    return INSTRUCTION + text[text.index("## 조치 판단 규칙"):text.index("## 바뀐 기록")].strip()


def run_all(df: pd.DataFrame, path: Path) -> pd.DataFrame:
    """결과를 10개마다 <이름>.part.csv에 저장한다. 사용량 한도 등으로 멈추면 같은 명령으로 이어서 한다."""
    part = path.with_suffix(".part.csv")
    rows = pd.read_csv(part).to_dict("records") if part.exists() else []
    df = df[~df["id"].isin([x["id"] for x in rows])]
    run = make_claude_runner("sonnet", build_prompt(), SCHEMA)

    def task(r):
        for attempt in range(3):   # 일시 오류는 2번까지 다시 시도
            try:
                out = run(r.review, int(r.rating))
                return {"id": r.id, **{k: out[k] for k in ("reason", "action", "gave_up")}}
            except Exception as e:  # noqa: BLE001
                err = e
                time.sleep(3 * (attempt + 1))
        raise RuntimeError(f"{r.id} 실패: {err}")

    items = list(df.itertuples())
    for i in range(0, len(items), 10):
        with ThreadPoolExecutor(max_workers=4) as pool:
            rows += pool.map(task, items[i:i + 10])
        pd.DataFrame(rows).to_csv(part, index=False, encoding="utf-8-sig")
    out = pd.DataFrame(rows).sort_values("id")
    out.to_csv(path, index=False, encoding="utf-8-sig")
    part.unlink()
    return out


def random_score() -> tuple[int, int]:
    """무작위 45개에서 조치를 맞힌 수 (리포트·대시보드 표시용)"""
    m = pd.read_csv(TEST).merge(pd.read_csv(action_path("test_60")), on="id", suffixes=("", "_ai"), validate="one_to_one")
    m = m[m["group"] == "무작위"]
    return int((m["action"] == m["action_ai"]).sum()), len(m)


def score() -> None:
    m = pd.read_csv(TEST).merge(pd.read_csv(action_path("test_60")), on="id", suffixes=("", "_ai"), validate="one_to_one")
    m["ok"] = m["action"] == m["action_ai"]
    m["ok_g"] = m["gave_up"] == m["gave_up_ai"]
    for g, d in m.groupby("group"):
        print(f"{g}: 조치 {d.ok.sum()}/{len(d)}, 교환 포기 {d.ok_g.sum()}/{len(d)}")
    d = m[(m["group"] == "무작위") & (m["border"] == "N")]
    print(f"무작위 중 경계 제외: 조치 {d.ok.sum()}/{len(d)}")
    print(pd.crosstab(m["action"], m["action_ai"]))
    for r in m[~m.ok | ~m.ok_g].itertuples():
        print(f"{r.id}{' [경계]' if r.border == 'Y' else ''} 정답 {r.action}/{r.gave_up} AI {r.action_ai}/{r.gave_up_ai}\n  원문: {r.review}\n  AI 근거: {r.reason}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--test", action="store_true")
    g.add_argument("--batch")
    a = ap.parse_args()
    if a.test:
        run_all(pd.read_csv(TEST)[["id", "rating", "review"]], action_path("test_60"))
        score()
    else:
        raw = pd.read_csv(ROOT / "data" / "weekly" / f"{a.batch}.csv")
        pred, _ = load_pred(a.batch)
        ids = pred.loc[(pred["is_food"] == "Y") & (pred["has_complaint"] == "Y"), "id"]
        out = run_all(raw[raw["id"].isin(ids)], action_path(a.batch))
        print(out["action"].value_counts(), out["gave_up"].value_counts(), sep="\n")
