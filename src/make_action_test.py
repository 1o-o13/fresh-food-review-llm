"""조치 제안 시험셋: 리뷰 60개의 정답을 모델을 돌리기 전에 적어 둔 파일

- A01~A45: 정답셋·시험셋의 불만 리뷰 211건에서 무작위 45개 (seed 2029)
- A46~A60: 교환·반품 포기 리뷰 후보에서 무작위 15개. 드문 경우라 일부러 더 넣었으므로 점수를 따로 계산한다.
- 주의: 조치 기준(docs/action_guide.md)의 문구 두 곳을 이 60개를 읽으면서 다듬었다. 정답 초안은 Claude가 썼다.
- 정답은 모델 결과를 본 뒤 고치지 않는다. 파일이 이미 있으면 덮어쓰지 않는다.

실행: python src/make_action_test.py
"""
from pathlib import Path

import pandas as pd

DIR = Path(__file__).resolve().parents[1] / "data" / "labeling"
OUT = DIR / "action_test_60.csv"

REFUND = "A15 A22 A42 A44 A47 A53 A56 A57 A60".split()
RESEND = ("A02 A03 A04 A06 A07 A08 A09 A11 A13 A14 A21 A23 A27 A31 A32 A35 A36 A37 A40 A41 "
          "A46 A49 A50 A51 A52 A54 A55 A58 A59").split()
GAVE_UP = ["A14", "A22"] + [f"A{i}" for i in range(46, 61)]
BORDER = "A02 A03 A08 A13 A14 A17 A21 A26 A27 A33 A36 A40 A41 A42 A49 A58".split()   # 기준으로도 갈릴 수 있는 리뷰

if __name__ == "__main__":
    assert not OUT.exists(), f"{OUT.name}이 이미 있어요. 정답을 덮어쓰지 않습니다."
    assert not set(REFUND) & set(RESEND)
    df = pd.read_csv(DIR / "action_test_60_raw.csv")
    df["action"] = df["id"].map(lambda i: "환불" if i in REFUND else "재배송" if i in RESEND else "부서 개선")
    df["gave_up"] = df["id"].isin(GAVE_UP).map({True: "Y", False: "N"})
    df["border"] = df["id"].isin(BORDER).map({True: "Y", False: "N"})
    df.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(df.groupby(["group", "action"]).size(), df["gave_up"].value_counts(), sep="\n")
