"""4주차: 전통 머신러닝 비교 모델 (TF-IDF + 로지스틱 회귀)

LLM과 비교하기 위한 '기존 방식' 기준선.
- 글자 조각(2~3글자 연속, 문자 n-gram)을 세어 TF-IDF 숫자로 바꾸고, 로지스틱 회귀로 9개 중 하나를 고른다.
  9개 = '식품아님' + 불만유형 8개. (부 유형은 예측하지 않음)
- 한국어는 띄어쓰기·맞춤법이 제각각이라 단어 대신 글자 조각을 쓴다.
- 추가 패키지 없이 numpy로 직접 구현 (scikit-learn 미설치 환경).

평가 두 가지
  1) 정답셋 200개 5겹 교차검증: 160개로 학습 → 나머지 40개 예측, 5번 반복해 200개 모두 예측
  2) 정답셋 200개로 학습 → 시험용 60개 예측

실행: python src/baseline_ml.py
결과: data/predictions/pred_ml_tfidf-lr_cv_200.csv, pred_ml_tfidf-lr_holdout.csv
      (평가는 evaluate.py --pred ml_tfidf-lr_cv_200 --gold 200 등)
"""
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from sheet_columns import read_labels

ROOT = Path(__file__).resolve().parents[1]
GOLD_200 = ROOT / "data" / "labeling" / "labeling_200.xlsx"
HOLDOUT = ROOT / "data" / "labeling" / "holdout_60.xlsx"
OUT_DIR = ROOT / "data" / "predictions"
SEED = 42
NOT_FOOD = "식품아님"


def target(df: pd.DataFrame) -> np.ndarray:
    return np.where(df["is_food"] == "N", NOT_FOOD, df["main"]).astype(str)


def ngrams(text: str, ns=(2, 3)) -> list:
    t = " " + " ".join(str(text).split()) + " "
    return [t[i:i + n] for n in ns for i in range(len(t) - n + 1)]


class TfidfLogReg:
    def __init__(self, l2: float = 1e-3, lr: float = 0.5, epochs: int = 800):
        self.l2, self.lr, self.epochs = l2, lr, epochs

    def _vec(self, texts) -> np.ndarray:
        X = np.zeros((len(texts), len(self.vocab)))
        for i, t in enumerate(texts):
            for g, c in Counter(ngrams(t)).items():
                j = self.vocab.get(g)
                if j is not None:
                    X[i, j] = 1 + np.log(c)          # 많이 나와도 너무 커지지 않게 (sublinear tf)
        X *= self.idf
        norm = np.linalg.norm(X, axis=1, keepdims=True)
        return X / np.where(norm == 0, 1, norm)

    def fit(self, texts, y):
        df_count = Counter(g for t in texts for g in set(ngrams(t)))
        self.vocab = {g: i for i, g in enumerate(sorted(df_count))}
        n = len(texts)
        self.idf = np.array([np.log((1 + n) / (1 + df_count[g])) + 1 for g in sorted(df_count)])
        X = self._vec(texts)
        self.classes = np.array(sorted(set(y)))
        Y = (np.array(y)[:, None] == self.classes[None, :]).astype(float)
        W = np.zeros((X.shape[1], len(self.classes)))
        b = np.zeros(len(self.classes))
        for _ in range(self.epochs):                 # 전체 데이터 경사하강법 (소프트맥스 회귀)
            Z = X @ W + b
            Z -= Z.max(axis=1, keepdims=True)
            P = np.exp(Z)
            P /= P.sum(axis=1, keepdims=True)
            G = (P - Y) / n
            W -= self.lr * (X.T @ G + self.l2 * W)
            b -= self.lr * G.sum(axis=0)
        self.W, self.b = W, b
        return self

    def predict(self, texts) -> np.ndarray:
        return self.classes[np.argmax(self._vec(texts) @ self.W + self.b, axis=1)]


def to_pred(ids, labels) -> pd.DataFrame:
    labels = np.asarray(labels)
    return pd.DataFrame({"id": ids, "is_food": np.where(labels == NOT_FOOD, "N", "Y"),
                         "main": np.where(labels == NOT_FOOD, "없음", labels), "sub": "없음",
                         "reason": "(TF-IDF+로지스틱 회귀: 근거 문장 없음)"})


def main() -> None:
    gold = read_labels(GOLD_200)
    texts, y = gold["review"].astype(str).tolist(), target(gold)

    # 1) 5겹 교차검증
    rng = np.random.default_rng(SEED)
    order = rng.permutation(len(gold))
    folds = np.array_split(order, 5)
    cv_pred = np.empty(len(gold), dtype=object)
    for k, test_idx in enumerate(folds):
        train_idx = np.setdiff1d(order, test_idx)
        m = TfidfLogReg().fit([texts[i] for i in train_idx], y[train_idx])
        cv_pred[test_idx] = m.predict([texts[i] for i in test_idx])
    cv = to_pred(gold["id"], cv_pred)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cv.to_csv(OUT_DIR / "pred_ml_tfidf-lr_cv_200.csv", index=False, encoding="utf-8-sig")
    print(f"교차검증 9분류 정확도(식품아님 포함): {(cv_pred == y).mean():.1%}")

    # 2) 200개 전체로 학습 → 시험용 60개
    hold = read_labels(HOLDOUT)
    m = TfidfLogReg().fit(texts, y)
    hp = m.predict(hold["review"].astype(str).tolist())
    to_pred(hold["id"], hp).to_csv(OUT_DIR / "pred_ml_tfidf-lr_holdout.csv", index=False, encoding="utf-8-sig")
    print(f"시험용 60개 9분류 정확도: {(hp == target(hold)).mean():.1%}")
    print("예측 분포(시험용):", dict(Counter(hp)))
    print("다수 클래스만 찍었을 때(시험용):", f"{(target(hold) == Counter(y).most_common(1)[0][0]).mean():.1%}",
          f"('{Counter(y).most_common(1)[0][0]}')")


if __name__ == "__main__":
    main()
