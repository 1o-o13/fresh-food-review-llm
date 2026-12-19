"""DB와 API 자동 시험. DB가 꺼져 있으면 건너뛴다. 실행: docker compose up -d --wait 후 python -m unittest discover tests

개발용 DB는 건드리지 않고, 시험용 DB(reviews_test)를 매번 새로 만들어 쓴다.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

import psycopg
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import api  # noqa: E402
import load_db  # noqa: E402
from corrections import load_pred  # noqa: E402
from suggest_action import load_actions  # noqa: E402

BATCH = "week_batch_300"
TEST_URL = psycopg.conninfo.make_conninfo(load_db.DATABASE_URL, dbname="reviews_test")


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            admin = psycopg.connect(load_db.DATABASE_URL, autocommit=True, connect_timeout=3)
        except psycopg.OperationalError as e:
            raise unittest.SkipTest(f"DB에 연결하지 못함: {e}")
        with admin:
            admin.execute("DROP DATABASE IF EXISTS reviews_test WITH (FORCE)")
            admin.execute("CREATE DATABASE reviews_test")
        patch = mock.patch.object(api, "DATABASE_URL", TEST_URL)
        patch.start()
        cls.addClassCleanup(patch.stop)
        cls.client = TestClient(api.app, raise_server_exceptions=False)

    def setUp(self):
        with psycopg.connect(TEST_URL) as db:
            db.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
            load_db.create_tables(db)
            self.assertTrue(load_db.load_batch(db, BATCH))

    def get(self, path, status=200, **params):
        r = self.client.get(path, params={"batch": BATCH, **params})
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def fix(self, code, status, *changes, reason="시험", source="시험"):
        r = self.client.post(f"/reviews/{self.id_of(code)}/corrections", json={
            "changes": [dict(zip(("field", "before", "after"), c)) for c in changes], "reason": reason, "source": source})
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def id_of(self, code):
        with psycopg.connect(TEST_URL) as db:
            return db.execute("SELECT id FROM reviews WHERE code = %s", (code,)).fetchone()[0]

    def test_stats_match_report(self):
        s = self.get("/stats")
        self.assertEqual((s["total"], s["food"], s["complaints"]), (300, 243, 159))   # 5주차 리포트에 적힌 숫자
        pred, _ = load_pred(BATCH)
        food = pred[pred["is_food"] == "Y"]
        comp = food[food["has_complaint"] == "Y"]
        act = load_actions(BATCH)
        self.assertEqual({r["main"]: r["count"] for r in s["by_type"]}, comp["main"].value_counts().to_dict())
        self.assertEqual({r["category"]: r["food"] for r in s["by_category"]}, food["category"].value_counts().to_dict())
        self.assertEqual({r["category"]: r["complaints"] for r in s["by_category"]}, comp["category"].value_counts().to_dict())
        self.assertEqual({r["action"]: r["count"] for r in s["by_action"]}, act["action"].value_counts().to_dict())
        self.assertEqual(s["gave_up"], (act["gave_up"] == "Y").sum())

    def test_load_twice_and_changed_file(self):
        with psycopg.connect(TEST_URL) as db:
            self.assertFalse(load_db.load_batch(db, BATCH))
            self.assertEqual(db.execute("SELECT count(*) FROM reviews").fetchone()[0], 300)
            reviews, *rest = load_db.read_files(BATCH)
            changed = [(reviews[0][0], reviews[0][1], "바뀐 글"), *reviews[1:]]
            with mock.patch.object(load_db, "read_files", return_value=(changed, *rest)), self.assertRaises(ValueError):
                load_db.load_batch(db, BATCH)

    def test_failed_load_leaves_nothing(self):
        reviews, *rest = load_db.read_files(BATCH)
        bad = [*reviews[:-1], (reviews[-1][0], 9, "별점이 잘못됨")]
        with psycopg.connect(TEST_URL) as db:
            with mock.patch.object(load_db, "read_files", return_value=(bad, *rest)), self.assertRaises(psycopg.errors.CheckViolation):
                load_db.load_batch(db, "bad")
            self.assertEqual(db.execute("SELECT count(*) FROM batches").fetchone()[0], 1)

    def test_filter_and_paging(self):
        r = self.get("/reviews", category="수산", main="신선도", limit=5)
        self.assertEqual((r["total"], len(r["items"])), (9, 5))
        self.assertTrue(all(i["category"] == "수산" and i["main"] == "신선도" for i in r["items"]))
        rest = self.get("/reviews", category="수산", main="신선도", limit=5, offset=5)["items"]
        self.assertEqual(len({i["id"] for i in r["items"] + rest}), 9)

    def test_bad_input(self):
        self.get("/reviews", 422, category="과자")
        self.get("/reviews", 422, limit=0)
        self.get("/reviews", 422, offset=10**30)
        self.get("/reviews", 404, batch="없는 묶음")
        self.get("/stats", 404, batch="")
        self.get("/stats", 422, batch="\x00")
        self.get("/reviews/0", 404)
        self.get("/reviews/99999999999999999999", 404)
        self.get("/reviews/abc", 422)

    def test_correction_keeps_ai_value(self):
        before = self.get("/stats")
        self.assertEqual(self.fix("W008", 201, ("main", "맛", "포장"))["main"], "포장")
        d = self.get(f"/reviews/{self.id_of('W008')}")
        self.assertEqual((d["current"]["main"], d["ai"]["classification"]["main"]), ("포장", "맛"))
        self.assertEqual([(c["before"], c["after"]) for c in d["corrections"]], [("맛", "포장")])
        count = lambda s, t: next(r["count"] for r in s["by_type"] if r["main"] == t)  # noqa: E731
        self.assertEqual(count(self.get("/stats"), "포장"), count(before, "포장") + 1)
        self.fix("W008", 409, ("main", "맛", "배송"))   # 옛 값을 보고 고치려 함
        self.assertEqual(self.fix("W008", 201, ("main", "포장", "맛"))["main"], "맛")   # 되돌리기: 마지막 수정이 남음
        self.assertEqual({**self.get("/stats"), "by_status": before["by_status"]}, before)   # 값은 돌아와도 사람이 본 기록은 남음

    def test_bad_correction_saves_nothing(self):
        self.fix("W008", 422, ("main", "맛", "없는유형"))
        self.fix("W008", 422, ("main", "맛", "맛"))
        self.fix("W008", 422, ("main", "맛", "포장"), ("main", "맛", "배송"))
        self.fix("W008", 422, ("is_food", "Y", "N"))   # 카테고리·유형도 함께 바꿔야 함
        self.fix("W008", 422)
        self.fix("W008", 422, ("main", "맛", "포장"), reason="  ")
        self.fix("W008", 422, ("main", "맛", "포장"), reason="a\x00b")
        self.fix("W001", 409, ("action", "환불", "재배송"))   # 조치 제안이 없는 리뷰
        self.fix("W002", 422, ("action", None, "환불"))   # 불만이 없는 리뷰
        self.fix("W002", 422, ("sub", "없음", "맛"))
        self.assertEqual(self.get(f"/reviews/{self.id_of('W008')}")["corrections"], [])

    def test_becomes_complaint(self):
        self.assertIsNone(self.fix("W002", 201, ("has_complaint", "N", "Y"), ("main", "불만없음", "맛"))["action"])
        self.assertIn({"action": "조치 미정", "count": 1}, self.get("/stats")["by_action"])
        self.assertEqual(self.fix("W002", 201, ("action", None, "환불"), ("gave_up", None, "N"))["action"], "환불")

    def test_correction_only_in_file_stops(self):
        *rest, fixes = load_db.read_files(BATCH)
        more = [*fixes, ("W008", "main", "맛", "포장", "이유", None)]
        with psycopg.connect(TEST_URL) as db, mock.patch.object(load_db, "read_files", return_value=(*rest, more)):
            with self.assertRaises(ValueError):
                load_db.load_batch(db, BATCH)

    def test_one_response_sees_one_moment(self):
        """집계 쿼리 사이에 다른 사람의 수정이 저장돼도 합계가 서로 맞아야 한다"""
        real, done = api.check_batch, []

        def check_then_other_fix(db, batch):
            real(db, batch)
            if not done:
                done.append(True)
                self.fix("W008", 201, ("main", "맛", "포장"))

        with mock.patch.object(api, "check_batch", check_then_other_fix):
            during = {r["main"]: r["count"] for r in self.get("/stats")["by_type"]}
        after = {r["main"]: r["count"] for r in self.get("/stats")["by_type"]}
        self.assertEqual((during["맛"], after["맛"]), (50, 49))

    def test_becomes_not_food(self):
        row = self.get(f"/reviews/{self.id_of('W008')}")["current"]
        changes = [("is_food", "Y", "N"), ("category", row["category"], "비식품"), ("main", "맛", "없음")]
        if row["sub"] != "없음":
            changes.append(("sub", row["sub"], "없음"))
        self.assertIsNone(self.fix("W008", 201, *changes)["action"])
        s = self.get("/stats")
        self.assertEqual((s["food"], s["complaints"], sum(r["count"] for r in s["by_action"])), (242, 158, 158))

    def test_approve_and_cancel(self):
        url = f"/reviews/{self.id_of('W008')}/approval"
        count = lambda: {r["status"]: r["count"] for r in self.get("/stats")["by_status"]}  # noqa: E731
        start = count()
        self.assertEqual(self.client.post(url, json={"source": " "}).status_code, 422)
        self.assertEqual(self.client.delete(url).status_code, 409)
        self.assertEqual(self.client.post(url, json={"source": "시험"}).json()["status"], "승인")
        self.assertEqual(self.client.post(url, json={"source": "시험"}).status_code, 409)
        found = self.client.get("/reviews", params={"batch": BATCH, "status": "승인"}).json()
        self.assertEqual([x["code"] for x in found["items"]], ["W008"])
        self.assertEqual(count(), {**start, "미검토": start["미검토"] - 1, "승인": 1})
        self.assertEqual(self.client.delete(url).json()["status"], "미검토")
        self.assertEqual(count(), start)

    def test_corrected_review_counts_as_reviewed(self):
        url = f"/reviews/{self.id_of('W008')}/approval"
        self.client.post(url, json={"source": "시험"})
        self.assertEqual(self.fix("W008", 201, ("main", "맛", "포장"))["status"], "수정")
        self.assertEqual(self.client.post(url, json={"source": "시험"}).status_code, 409)
        self.assertEqual(self.client.delete(url).status_code, 409)
        self.assertEqual(self.client.post("/reviews/0/approval", json={"source": "시험"}).status_code, 404)

    def test_options(self):
        o = self.get("/options")
        self.assertEqual((o["batches"], o["status"], o["main"]), ([BATCH], ["미검토", "승인", "수정"], api.MAINS))


if __name__ == "__main__":
    unittest.main()
