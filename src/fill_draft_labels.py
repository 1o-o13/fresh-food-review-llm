"""라벨링 시트를 다시 만들고 Claude 검토 완료본(v4) 라벨을 채운다

- 리뷰 원문(고객이 쓴 글)은 절대 고치지 않는다. 분류 모델도 실제 고객 글을 그대로 읽어야 하기 때문.
- 사람이 이미 최종 확인(⑤ 칸)을 입력한 행이 하나라도 있으면, 작업물 보호를 위해 중단한다.
- 열 위치는 sheet_columns.COLUMNS 한 곳에서만 정한다.

실행: python src/fill_draft_labels.py
"""
from pathlib import Path

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

from draft_labels_v4 import CATEGORY, LABELS
from sheet_columns import COLUMNS, KEY_TO_COL, LABELING_PATH_PARTS, SHEET_NAME, col_letter

ROOT = Path(__file__).resolve().parents[1]
SHEET = ROOT.joinpath(*LABELING_PATH_PARTS)
SOURCE = "Claude 검토 완료 v4"
TYPES = ["신선도", "포장", "배송", "맛", "양·가격", "손질상태", "기타", "불만없음"]
EXTRA_RULES = [
    "냄새 불만: 원인이 적혀 있지 않으면 신선도, '손질이 덜 됐다'·'껍데기·비계가 그대로'처럼 손질 원인이 적혀 있으면 손질상태 (규칙 7)",
    "[규칙 6 보충, v2] 불만의 이유(무엇이 나쁜지)가 없으면 기타 ('별로예요', '기대 이하'). '맛없다'처럼 이유가 한 단어라도 있으면 그 유형. 배탈은 신선도",
    "어떤 상품인지 알 수 없는 리뷰(배송·응대 불만만 있음 등)는 식품 아님(N) (규칙 8)",
    "불만이 여러 개면 주 유형은 ⓪ 다른 불만의 원인인 불만 ① 강조한 불만('무엇보다') ② 못 먹거나 재구매 안 하는 직접 이유 ③ 먼저 나온 불만 순 (규칙 9)",
]
CATS = ["과일", "채소", "육류", "수산", "유제품·계란", "가공·간편식", "식품(상품 불명)", "비식품", "판단불가"]


def load_existing() -> pd.DataFrame:
    """기존 시트에서 ID·자동 카테고리·별점·원문만 가져온다 (열 제목으로 찾음)."""
    raw = pd.read_excel(SHEET, sheet_name=SHEET_NAME)
    check_col = next((c for c in raw.columns if "확인" in str(c) or str(c).startswith("⑤")), None)
    if check_col is not None and raw[check_col].notna().any():
        raise SystemExit(f"최종 확인이 입력된 행이 {raw[check_col].notna().sum()}개 있어 덮어쓰지 않았어요.")

    def find(prefix):
        return next(c for c in raw.columns if str(c).startswith(prefix))
    return pd.DataFrame({"id": raw[find("ID")], "category": raw[find("카테고리")],
                         "rating": raw[find("별점")], "review": raw[find("리뷰")]})


def main() -> None:
    base = load_existing()
    old_wb = load_workbook(SHEET)
    other_sheets = [old_wb[n] for n in old_wb.sheetnames if n != SHEET_NAME]

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_NAME
    thin = Side(style="thin", color="D0D0D0")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    fills = {
        "review": PatternFill("solid", fgColor="F2F2F2"),            # 원문: 회색 (수정 금지)
        "category_checked": PatternFill("solid", fgColor="FFF2CC"),  # 검토 결과: 노란색
        "is_food": PatternFill("solid", fgColor="FFF2CC"),
        "main": PatternFill("solid", fgColor="FFF2CC"),
        "sub": PatternFill("solid", fgColor="FFF2CC"),
        "memo": PatternFill("solid", fgColor="FFF2CC"),
        "review_check": PatternFill("solid", fgColor="E2EFDA"),      # 최종 확인: 초록색 (사람 입력)
    }
    wrap_keys = {"review", "product", "memo", "category"}

    for i, (title, _, width) in enumerate(COLUMNS, start=1):
        c = ws.cell(row=1, column=i, value=title)
        c.fill, c.font, c.border = PatternFill("solid", fgColor="305496"), Font(bold=True, color="FFFFFF"), border
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[c.column_letter].width = width
    ws.row_dimensions[1].height = 45

    for r_i, r in enumerate(base.itertuples(index=False), start=2):
        is_food, main_t, sub_t, product, _meaning, reason = LABELS[r.id]
        values = {"id": r.id, "category": r.category, "category_checked": CATEGORY[r.id],
                  "rating": int(r.rating), "review": r.review, "product": product,
                  "is_food": is_food, "main": main_t, "sub": sub_t, "memo": reason,
                  "source": SOURCE, "review_check": None}
        for key, val in values.items():
            c = ws.cell(row=r_i, column=KEY_TO_COL[key])
            c.value = val
            c.border = border
            c.alignment = Alignment(vertical="top", wrap_text=key in wrap_keys)
            if key in fills:
                c.fill = fills[key]

    last = len(base) + 1
    for formula, keys in [('"Y,N"', ["is_food"]), ('"' + ",".join(TYPES) + '"', ["main", "sub"]),
                          ('"' + ",".join(CATS) + '"', ["category_checked"]), ('"OK,수정"', ["review_check"])]:
        dv = DataValidation(type="list", formula1=formula, allow_blank=True)
        ws.add_data_validation(dv)
        for k in keys:
            dv.add(f"{col_letter(k)}2:{col_letter(k)}{last}")
    ws.freeze_panes = f"{col_letter('product')}2"
    ws.auto_filter.ref = f"A1:{col_letter('review_check')}{last}"

    for old in other_sheets:   # 가이드·진행현황 시트 복사
        new = wb.create_sheet(old.title)
        for row in old.iter_rows():
            for c in row:
                new.cell(row=c.row, column=c.column, value=c.value)
        for col, dim in old.column_dimensions.items():
            new.column_dimensions[col].width = dim.width
    if "가이드" in wb.sheetnames:   # 가이드 문서에 추가된 규칙을 엑셀 가이드 시트에도 반영 (중복 추가 방지)
        g = wb["가이드"]
        existing = {str(c.value) for c in g["B"] if c.value}
        for rule in EXTRA_RULES:
            if rule not in existing:
                g.append(["•", rule])
    if "진행현황" in wb.sheetnames:
        p = wb["진행현황"]
        chk, food, main_c = col_letter("review_check"), col_letter("is_food"), col_letter("main")
        p["A3"], p["B3"] = "최종 확인 완료 (⑤ 입력)", f"=COUNTA(라벨링!{chk}2:{chk}{last})"
        p["B4"] = "=B3/B2"
        p["B4"].number_format = "0%"
        p["A5"], p["B5"] = "식품 아님(N)", f'=COUNTIF(라벨링!{food}2:{food}{last},"N")'
        for i, t in enumerate(TYPES, start=8):
            p.cell(row=i, column=1, value=t)
            p.cell(row=i, column=2, value=f'=COUNTIF(라벨링!{main_c}2:{main_c}{last},"{t}")')

    wb.save(SHEET)
    print(f"시트 생성 완료 ({len(base)}개, {SOURCE}) → {SHEET}")


if __name__ == "__main__":
    main()
