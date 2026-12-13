"""AI를 부르지 않는 자동 시험. 실행: python -m unittest discover tests"""
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import classify  # noqa: E402
import corrections  # noqa: E402
import report  # noqa: E402
from compare_week6 import evaluate  # noqa: E402
from sheet_columns import read_labels  # noqa: E402

squeeze = lambda s: re.sub(r"\s", "", str(s))  # noqa: E731


class Leak(unittest.TestCase):
    def setUp(self):
        self.sets = {k: {squeeze(r) for r in read_labels(p)["review"]} for k, p in classify.GOLD_FILES.items()}

    def test_no_review_in_two_sets(self):
        a, b, c = self.sets.values()
        self.assertFalse(a & b or a & c or b & c)

    def test_prompt_has_no_gold_text(self):
        for version in ("v2", "v21c", "v3"):
            prompt = squeeze(classify.build_prompt(version))
            for review in set().union(*self.sets.values()):
                for i in range(len(review) - 7):
                    self.assertNotIn(review[i:i + 8], prompt)


class FixOutput(unittest.TestCase):
    def fix(self, **kw):
        return classify.fix_output({"is_food": "Y", "category": "채소", "has_complaint": "Y", "main": "맛", "sub": "없음", **kw}, "v3")

    def test_rules(self):
        self.assertEqual(self.fix(is_food="N")["main"], "없음")
        self.assertEqual(self.fix(is_food="N")["category"], "판단불가")
        self.assertEqual(self.fix(has_complaint="N")["main"], "불만없음")
        self.assertEqual(self.fix(main="불만없음")["main"], "기타")
        self.assertEqual(self.fix(sub="맛")["sub"], "없음")
        self.assertEqual(self.fix()["auto_fixed"], "")


class NewBatch(unittest.TestCase):
    """새 리뷰 파일을 넣었을 때"""

    def run_load(self, is_food="Y", corr=None):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            pd.DataFrame([{"id": "T001", "rating": 1, "review": "물러요", "category": "과일", "reason": "x"}]).to_csv(d / "b.csv", index=False)
            pd.DataFrame([{"id": "T001", "is_food": is_food, "category": "채소", "has_complaint": "Y", "main": "신선도",
                           "sub": "없음", "reason": "r"}]).to_csv(d / "pred_claude_sonnet_v3_b.csv", index=False)
            if corr:
                pd.DataFrame([corr]).to_csv(d / "corrections_b.csv", index=False)
            with mock.patch.object(report, "WEEKLY", d), mock.patch.object(corrections, "PRED_DIR", d):
                return report.load("b")

    def test_extra_columns_do_not_break(self):
        self.assertEqual(self.run_load()["category"].tolist(), ["채소"])

    def test_failed_classification_stops(self):
        with self.assertRaises(AssertionError):
            self.run_load(is_food=None)

    def test_correction_applied_or_stops(self):
        c = {"id": "T001", "field": "main", "before": "신선도", "after": "포장", "reason": "이유", "source": "검토"}
        self.assertEqual(self.run_load(corr=c)["main"].tolist(), ["포장"])
        with self.assertRaises(AssertionError):
            self.run_load(corr={**c, "before": "맛"})


class PublishedScores(unittest.TestCase):
    """문서에 적은 점수가 저장된 결과에서 그대로 나오는가"""

    def test_scores(self):
        for name, gold, expected in [("claude_sonnet_v2_holdout", "holdout", 90.4),
                                     ("ollama_exaone3.5-7.8b_v2_holdout", "holdout", 65.4),
                                     ("ml_tfidf-lr_holdout", "holdout", 28.8),
                                     ("claude_sonnet_v21c_holdout2", "holdout2", 91.8),
                                     ("claude_sonnet_v3_holdout2", "holdout2", 95.9)]:
            self.assertEqual(round(evaluate(name, gold, write=False)["exact"] * 100, 1), expected, name)


if __name__ == "__main__":
    unittest.main()
