"""검토에서 고친 분류 결과를 AI 분류 결과 위에 덧씌웁니다.

AI가 낸 원래 결과(pred_claude_sonnet_v2c_<배치>.csv)는 그대로 두고,
고친 내용은 corrections_<배치>.csv에 한 줄씩(리뷰 ID, 칸, 고치기 전 값, 고친 값, 이유, 출처) 적습니다.
- 고치기 전 값이 원래 결과와 다르면 멈춥니다(분류를 다시 돌려 결과가 바뀌었는데 옛 수정이 덮어쓰는 일을 막기 위해).
- 고친 리뷰는 판단 근거(reason) 끝에 "[검토 후 수정]" 메모를 붙여 대시보드·엑셀에서 보이게 합니다.
"""
from pathlib import Path

import pandas as pd

PRED_DIR = Path(__file__).resolve().parents[1] / "data" / "predictions"
PROMPT_LABEL = {"v3": "가이드 v3, 프롬프트 v3", "v2c": "가이드 v2, 프롬프트 v2c"}   # 새 것부터 찾음
FIELD_KO = {"is_food": "식품여부", "category": "카테고리", "has_complaint": "불만여부", "main": "주 불만", "sub": "부 불만"}


def load_pred(batch: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(수정이 반영된 분류 결과, 수정 목록)을 돌려줍니다. 수정 파일이 없으면 수정 목록은 빈 표입니다."""
    # 같은 배치를 여러 프롬프트로 돌렸다면 가장 새 프롬프트(v3) 결과를 씀. 6주차 전 배치는 v2c만 있음
    prompt = next(p for p in PROMPT_LABEL if (PRED_DIR / f"pred_claude_sonnet_{p}_{batch}.csv").exists())
    pred = pd.read_csv(PRED_DIR / f"pred_claude_sonnet_{prompt}_{batch}.csv")
    failed = pred.loc[pred["is_food"].isna(), "id"].tolist()
    assert not failed, f"분류에 실패한 리뷰가 있어요: {failed[:5]} (classify.py를 다시 실행)"   # 빼고 세면 불만 수가 조용히 줄어듦
    pred.attrs["prompt_label"] = PROMPT_LABEL[prompt]
    path = PRED_DIR / f"corrections_{batch}.csv"
    corr = pd.read_csv(path, dtype=str) if path.exists() else pd.DataFrame(
        columns=["id", "field", "before", "after", "reason", "source"])
    for r in corr.itertuples():
        rows = pred.index[pred["id"] == r.id]
        assert len(rows) == 1, f"수정 파일의 {r.id}가 분류 결과에 없어요"
        now = str(pred.at[rows[0], r.field])
        assert now == r.before, f"{r.id} {r.field}: 지금 값 '{now}'이 수정 기록의 고치기 전 값 '{r.before}'과 달라요"
        pred.at[rows[0], r.field] = r.after
    for rid, g in corr.groupby("id"):
        i = pred.index[pred["id"] == rid][0]
        changes = ", ".join(f"{FIELD_KO.get(f, f)} {b}→{a}" for f, b, a in zip(g.field, g.before, g.after))
        note = " / ".join(dict.fromkeys(x for x in g.reason if x != "위와 같음" and not x.startswith("변경 없음")))
        pred.at[i, "reason"] = f"{pred.at[i, 'reason']} [검토 후 수정: {changes}. 이유: {note}]"
    pred["corrected"] = pred["id"].isin(corr["id"])
    pred.attrs["prompt_label"] = PROMPT_LABEL[prompt]
    return pred, corr
