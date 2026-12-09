"""1주차 1단계: 공개 쇼핑몰 리뷰 데이터 다운로드

출처: GitHub bab2min/corpus (네이버 쇼핑 리뷰 약 20만 건, 별점 1~5)
형식: 한 줄에 "별점<TAB>리뷰" 형태

실행: python src/download.py
"""
from pathlib import Path
import urllib.request

URL = "https://raw.githubusercontent.com/bab2min/corpus/master/sentiment/naver_shopping.txt"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "naver_shopping.txt"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        print(f"이미 있음: {OUT}")
        return
    print(f"다운로드 중... {URL}")
    urllib.request.urlretrieve(URL, OUT)
    size_mb = OUT.stat().st_size / 1024 / 1024
    print(f"완료: {OUT} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
