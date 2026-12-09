"""라벨링 시트의 열 이름 정의 (모든 스크립트가 이 이름으로 열을 찾는다)"""

LABELING_PATH_PARTS = ("data", "labeling", "labeling_200.xlsx")
SHEET_NAME = "라벨링"

# (엑셀 열 제목, 코드에서 쓰는 이름, 열 너비)
COLUMNS = [
    ("ID", "id", 7),
    ("카테고리(자동)\n1주차 필터 결과, 틀린 것 있음", "category", 14),
    ("카테고리(검토 후)", "category_checked", 13),
    ("별점", "rating", 6),
    ("리뷰 원문\n(고객이 쓴 글 그대로, 수정 금지)", "review", 45),
    ("실제 상품", "product", 22),
    ("① 식품여부", "is_food", 10),
    ("② 주 불만유형", "main", 12),
    ("③ 부 불만유형", "sub", 12),
    ("④ 판단 근거", "memo", 50),
    ("라벨 출처", "source", 14),
    ("⑤ 최종 확인\n(OK/수정)", "review_check", 11),
]
HEADER_TO_KEY = {h: k for h, k, _ in COLUMNS}
KEY_TO_COL = {k: i for i, (_, k, _) in enumerate(COLUMNS, start=1)}   # 코드 이름 → 엑셀 열 번호


def col_letter(key: str) -> str:
    from openpyxl.utils import get_column_letter
    return get_column_letter(KEY_TO_COL[key])


def read_labels(path):
    """라벨링 시트를 읽어 코드용 열 이름(id, review, is_food, main, sub, memo …)으로 돌려준다."""
    import pandas as pd
    df = pd.read_excel(path, sheet_name=SHEET_NAME)
    return df.rename(columns=HEADER_TO_KEY)
