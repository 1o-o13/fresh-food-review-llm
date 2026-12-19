"""분류·조치 제안·수정 기록 CSV를 PostgreSQL에 넣는다.

실행: docker compose up -d --wait
      python src/load_db.py --batch week_batch_300

한 묶음은 전부 들어가거나 하나도 안 들어간다. 이미 있는 묶음이면 넣지 않고, 내용이 파일과 다르면 멈춘다.
"""
import argparse
import os
from pathlib import Path

import pandas as pd
import psycopg

from corrections import PRED_DIR, PROMPT_LABEL, load_pred
from suggest_action import action_path, load_actions

ROOT = Path(__file__).resolve().parents[1]
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://reviews:reviews-local@127.0.0.1:5433/reviews")
CLASS_COLS = ["is_food", "category", "has_complaint", "main", "sub", "reason"]
ACTION_COLS = ["action", "gave_up", "reason"]


def read_files(batch: str) -> tuple[list, list, list, list]:
    """(리뷰, AI 분류 원본, AI 조치 원본, 수정 기록). 모든 줄은 리뷰 코드로 시작한다."""
    pred, corr = load_pred(batch)   # 분류 실패나 맞지 않는 수정 기록이 있으면 여기서 멈춘다
    load_actions(batch)
    prompt = next(p for p in PROMPT_LABEL if (PRED_DIR / f"pred_claude_sonnet_{p}_{batch}.csv").exists())
    raw = pd.read_csv(PRED_DIR / f"pred_claude_sonnet_{prompt}_{batch}.csv")   # 수정을 덧씌우지 않은 원본
    reviews = pd.read_csv(ROOT / "data" / "weekly" / f"{batch}.csv")
    actions = pd.read_csv(action_path(batch))
    assert set(reviews["id"]) == set(raw["id"]), "리뷰 파일과 분류 결과의 리뷰 ID가 달라요"
    need = set(pred.loc[(pred["is_food"] == "Y") & (pred["has_complaint"] == "Y"), "id"])
    assert need == set(actions["id"]), "불만 리뷰와 조치 제안의 리뷰 ID가 달라요 (suggest_action.py를 다시 실행)"

    path = PRED_DIR / f"corrections_action_{batch}.csv"
    fixes = [corr] + ([pd.read_csv(path, dtype=str)] if path.exists() else [])
    fix_rows = [(r["id"], r["field"], r["before"], r["after"], r["reason"], r["source"] if pd.notna(r.get("source")) else None)
                for df in fixes for r in df.to_dict("records")]
    raw["prompt_version"] = prompt
    rows = lambda df, cols: list(df[["id", *cols]].sort_values("id").itertuples(index=False, name=None))  # noqa: E731
    return (rows(reviews, ["rating", "review"]), rows(raw, ["prompt_version", *CLASS_COLS]),
            rows(actions, ACTION_COLS), fix_rows)


def load_batch(conn: psycopg.Connection, batch: str) -> bool:
    """새로 넣었으면 True, 같은 내용이 이미 있으면 False."""
    reviews, classes, actions, fixes = read_files(batch)
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("INSERT INTO batches (name) VALUES (%s) ON CONFLICT DO NOTHING RETURNING id", (batch,))
        new = cur.fetchone()
        if new is None:
            saved = [cur.execute(f"SELECT r.code, {cols} FROM reviews r JOIN batches b ON b.id = r.batch_id {join} "
                                 "WHERE b.name = %s", (batch,)).fetchall()
                     for cols, join in [("r.rating, r.body", ""),
                                        ("t.prompt_version, " + ", ".join(f"t.{c}" for c in CLASS_COLS),
                                         "JOIN classifications t ON t.review_id = r.id"),
                                        (", ".join(f"t.{c}" for c in ACTION_COLS), "JOIN actions t ON t.review_id = r.id")]]
            if [set(s) for s in saved] != [set(reviews), set(classes), set(actions)]:
                raise ValueError(f"{batch}: DB에 있는 내용이 파일과 달라요. 덮어쓰지 않고 멈춥니다")
            in_db = cur.execute("SELECT r.code, k.field, k.before, k.after, k.reason, k.source FROM corrections k "
                                "JOIN reviews r ON r.id = k.review_id JOIN batches b ON b.id = r.batch_id WHERE b.name = %s",
                                (batch,)).fetchall()
            if not set(fixes) <= set(in_db):   # API로 추가한 수정은 DB에만 있으므로 DB 쪽이 더 많은 것은 정상
                raise ValueError(f"{batch}: 파일에만 있는 수정 기록이 있어요. 이미 넣은 묶음은 API로 고쳐 주세요")
            return False
        cur.executemany("INSERT INTO reviews (batch_id, code, rating, body) VALUES (%s, %s, %s, %s)",
                        [(new[0], *r) for r in reviews])
        ids = dict(cur.execute("SELECT code, id FROM reviews WHERE batch_id = %s", new).fetchall())
        for table, cols, rows in [("classifications", ["prompt_version", *CLASS_COLS], classes),
                                  ("actions", ACTION_COLS, actions),
                                  ("corrections", ["field", "before", "after", "reason", "source"], fixes)]:
            cur.executemany(f"INSERT INTO {table} (review_id, {', '.join(cols)}) VALUES (%s{', %s' * len(cols)})",
                            [(ids[code], *rest) for code, *rest in rows])
    return True


def create_tables(conn: psycopg.Connection) -> None:
    conn.execute((ROOT / "src" / "schema.sql").read_text(encoding="utf-8"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True)
    args = ap.parse_args()
    with psycopg.connect(DATABASE_URL) as db:
        create_tables(db)
        print("새로 넣었어요" if load_batch(db, args.batch) else "이미 같은 내용이 있어 넣지 않았어요")
