"""2주차: 라벨링용 엑셀 시트 만들기

- 부정 리뷰 150개(카테고리마다 25개) + 긍정 리뷰 50개를 뽑아 섞는다.
  불만 유형을 보는 게 목적이라 부정 리뷰를 많이 넣고, 긍정도 일부 넣어 '불만없음' 판단도 연습한다.
- 드롭다운, 진행률 시트를 포함한다.
- 이미 라벨링한 파일이 있으면 덮어쓰지 않는다 (작업물 보호).

실행: python src/make_labeling_sheet.py
"""
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed" / "food_reviews.csv"
OUT = ROOT / "data" / "labeling" / "labeling_200.xlsx"
SEED = 42

TYPES = ["신선도", "포장", "배송", "맛", "양·가격", "손질상태", "기타", "불만없음"]
GUIDE = [
    ("신선도", "상함, 무름, 시듦, 비린내, 곰팡이, 덜 익음", "물러져 있다 / 비리다 / 시들었다"),
    ("포장", "포장 파손, 새는 것, 보냉 불량, 눌림", "스티로폼 깨짐 / 녹아서 왔다"),
    ("배송", "늦음, 오배송, 누락, 연락 안 됨", "15일 걸림 / 하나 빠짐"),
    ("맛", "상태와 무관한 맛 자체 (당도, 간, 식감)", "달지 않다 / 너무 짜다 / 질기다"),
    ("양·가격", "양 적음, 크기 작음, 가격 대비 부실", "양이 적다 / 알이 작다"),
    ("손질상태", "손질·선별·가공 불량", "지방이 많다 / 흠집투성이"),
    ("기타", "위에 없는 불만, 근거 없는 낮은 별점", "설명과 다르다"),
    ("불만없음", "긍정 또는 불만 없음", "맛있어요 재구매할게요"),
]
RULES = [
    "신선도 vs 맛: 상태 때문이면 신선도, 원래 맛이면 맛",
    "포장 때문에 상했으면: 주=포장, 부=신선도",
    "늦게 왔으면 배송, 오는 동안 망가졌으면 포장",
    "사람의 손질·선별 잘못이면 손질상태, 시간이 지나 변했으면 신선도",
    "별점이 높아도 불만이 있으면 불만 우선",
    "식품이 아니면(N) 나머지 칸은 비움",
    "냄새 불만: 원인이 적혀 있지 않으면 신선도, '손질이 덜 됐다'·'껍데기·비계가 그대로'처럼 손질 원인이 적혀 있으면 손질상태 (규칙 7)",
]


def sample_reviews() -> pd.DataFrame:
    df = pd.read_csv(DATA)
    neg = df[df["label"] == "부정"].groupby("category").sample(n=25, random_state=SEED)
    pos = df[df["label"] == "긍정"].sample(50, random_state=SEED)
    out = pd.concat([neg, pos]).sample(frac=1, random_state=SEED).reset_index(drop=True)
    out.insert(0, "id", [f"R{i:03d}" for i in range(1, len(out) + 1)])
    return out


def build(df: pd.DataFrame) -> Workbook:
    wb = Workbook()
    thin = Side(style="thin", color="D0D0D0")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    head_fill = PatternFill("solid", fgColor="305496")
    input_fill = PatternFill("solid", fgColor="FFF2CC")
    head_font = Font(bold=True, color="FFFFFF")

    # --- 시트1: 라벨링 ---
    ws = wb.active
    ws.title = "라벨링"
    headers = ["ID", "카테고리(자동)", "별점", "리뷰", "① 식품여부", "② 주 불만유형", "③ 부 불만유형", "④ 메모"]
    widths = [7, 12, 6, 70, 11, 14, 14, 30]
    ws.append(headers)
    for i, (h, w) in enumerate(zip(headers, widths), start=1):
        c = ws.cell(row=1, column=i)
        c.fill, c.font, c.border = head_fill, head_font, border
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[c.column_letter].width = w

    for r in df.itertuples():
        ws.append([r.id, r.category, int(r.rating), r.review, None, None, None, None])
    last = len(df) + 1
    for row in ws.iter_rows(min_row=2, max_row=last):
        for c in row:
            c.border = border
            c.alignment = Alignment(vertical="top", wrap_text=(c.column == 4 or c.column == 8))
        for c in row[4:8]:
            c.fill = input_fill
        row[2].alignment = Alignment(horizontal="center", vertical="top")

    dv_yn = DataValidation(type="list", formula1='"Y,N"', allow_blank=True)
    dv_type = DataValidation(type="list", formula1='"' + ",".join(TYPES) + '"', allow_blank=True)
    ws.add_data_validation(dv_yn)
    ws.add_data_validation(dv_type)
    dv_yn.add(f"E2:E{last}")
    dv_type.add(f"F2:G{last}")
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = f"A1:H{last}"

    # --- 시트2: 가이드 요약 ---
    g = wb.create_sheet("가이드")
    g.append(["유형", "정의", "예시 표현"])
    for row in GUIDE:
        g.append(row)
    g.append([])
    g.append(["헷갈릴 때 규칙"])
    for rule in RULES:
        g.append(["•", rule])
    for c in g[1]:
        c.fill, c.font = head_fill, head_font
    g.cell(row=len(GUIDE) + 3, column=1).font = Font(bold=True)
    for col, w in zip("ABC", [12, 45, 40]):
        g.column_dimensions[col].width = w

    # --- 시트3: 진행현황 (엑셀 수식이라 입력하면 자동 갱신) ---
    p = wb.create_sheet("진행현황")
    p["A1"], p["B1"] = "항목", "값"
    p["A2"], p["B2"] = "전체 리뷰", len(df)
    p["A3"], p["B3"] = "식품여부 입력 완료", f"=COUNTA(라벨링!E2:E{last})"
    p["A4"], p["B4"] = "진행률", "=B3/B2"
    p["B4"].number_format = "0%"
    p["A5"], p["B5"] = "식품 아님(N)", f'=COUNTIF(라벨링!E2:E{last},"N")'
    p["A7"], p["B7"] = "주 불만유형", "개수"
    for i, t in enumerate(TYPES, start=8):
        p.cell(row=i, column=1, value=t)
        p.cell(row=i, column=2, value=f'=COUNTIF(라벨링!F2:F{last},"{t}")')
    for cell in (p["A1"], p["B1"], p["A7"], p["B7"]):
        cell.fill, cell.font = head_fill, head_font
    p.column_dimensions["A"].width = 20
    return wb


def main() -> None:
    if OUT.exists():
        print(f"이미 파일이 있어서 덮어쓰지 않았어요: {OUT}")
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df = sample_reviews()
    build(df).save(OUT)
    print(f"생성 완료: {OUT} ({len(df)}개)")
    print(df.groupby(["label", "category"]).size().unstack(fill_value=0))


if __name__ == "__main__":
    main()
