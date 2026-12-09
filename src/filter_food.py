"""1주차 2단계: 전체 리뷰 중 '신선식품' 리뷰만 골라내기

방법: 키워드 규칙 기반 필터링
  - 식품 카테고리 키워드(과일/채소/육류/수산/밀키트 등)가 들어간 리뷰를 고른다.
  - 헷갈리는 단어(예: '배' = 과일/배송/배터리)는 일부러 뺐다.
  - 이 키워드 목록은 조리 현장 경험으로 계속 보강하는 게 포인트!

실행: python src/filter_food.py
"""
from pathlib import Path
import re

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "naver_shopping.txt"
OUT = ROOT / "data" / "processed" / "food_reviews.csv"

# 카테고리별 키워드 (현장 지식으로 계속 추가하세요)
CATEGORY_KEYWORDS = {
    "과일": ["사과", "딸기", "귤", "감귤", "한라봉", "천혜향", "포도", "샤인머스캣", "복숭아",
             "수박", "참외", "멜론", "바나나", "키위", "망고", "체리", "블루베리", "자두", "토마토"],
    "채소": ["양파", "대파", "쪽파", "마늘", "감자", "고구마", "당근", "오이", "애호박", "호박",
             "양배추", "배추", "상추", "깻잎", "버섯", "브로콜리", "파프리카", "시금치", "콩나물", "무청"],
    "육류": ["소고기", "돼지고기", "닭고기", "삼겹살", "목살", "한우", "등심", "갈비",
             "닭가슴살", "차돌", "불고기", "육포", "정육"],
    "수산": ["고등어", "갈치", "연어", "새우", "오징어", "전복", "꽃게", "대게", "킹크랩", "굴",
             "홍합", "조개", "생선", "생선회", "광어", "장어", "멸치", "조미김"],
    "가공·간편식": ["밀키트", "김치", "떡볶이", "만두", "어묵", "소시지", "햄", "반찬", "곰탕",
                  "국밥", "도시락", "떡", "냉면", "볶음밥"],
    "유제품·계란": ["우유", "치즈", "요거트", "요구르트", "계란", "달걀", "버터"],
}

# 신선도/상태 관련 단어: 식품 리뷰일 가능성을 높여주는 신호
FRESHNESS_WORDS = ["신선", "싱싱", "상했", "상한", "물렀", "무른", "물러", "썩", "곰팡이",
                   "비린", "해동", "녹아", "아이스팩", "냉동", "냉장", "당도", "달아요", "맛있"]


# 식품이 아닌 상품 신호: 이런 단어가 있으면 제외 (1차 실행에서 발견한 오탐 사례로 만듦)
#   예) "얼굴"→굴, "기포도"→포도, "비지떡"→떡, "돌판 소고기"(불판), 계란 프라이팬
NON_FOOD_WORDS = ["세안", "피부", "화장", "액정", "화면", "케이스", "충전", "배터리",
                  "옷장", "서랍", "고무줄", "프라이팬", "후라이팬", "돌판", "불판", "냄비",
                  "도마", "팬티", "속옷", "사료", "강아지", "고양이", "장난감", "가방", "신발"]


def _pattern(word: str) -> str:
    # 2글자 이하 짧은 단어는 앞에 다른 한글이 붙어 있으면 매칭하지 않는다.
    #   '굴'은 '얼굴'에서, '포도'는 '기포도'에서 잡히지 않게.
    return rf"(?<![가-힣]){re.escape(word)}" if len(word) <= 2 else re.escape(word)


CATEGORY_PATTERNS = {cat: re.compile("|".join(_pattern(w) for w in words))
                     for cat, words in CATEGORY_KEYWORDS.items()}


def detect_category(text: str) -> str | None:
    if any(w in text for w in NON_FOOD_WORDS):
        return None
    for cat, pattern in CATEGORY_PATTERNS.items():
        if pattern.search(text):
            return cat
    return None


def main() -> None:
    df = pd.read_csv(RAW, sep="\t", names=["rating", "review"], quoting=3)
    df = df.dropna().drop_duplicates(subset="review")
    print(f"전체 리뷰: {len(df):,}건")

    df["category"] = df["review"].apply(detect_category)
    df["has_freshness_word"] = df["review"].apply(lambda t: any(w in t for w in FRESHNESS_WORDS))

    food = df[df["category"].notna()].copy()
    food["length"] = food["review"].str.len()
    # 별점 1~2: 부정, 4~5: 긍정 (3점은 원본 데이터에 거의 없음)
    food["label"] = food["rating"].map(lambda r: "부정" if r <= 2 else "긍정")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    food.to_csv(OUT, index=False, encoding="utf-8-sig")  # 엑셀에서도 한글 안 깨지게
    print(f"식품 리뷰: {len(food):,}건 → {OUT}")


if __name__ == "__main__":
    main()
