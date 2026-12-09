"""LLM으로 리뷰 자동 분류 (API 키 없이 실행하는 두 가지 방식)

방식 1) claude  : Claude 구독 계정으로 실행. 파이썬이 `claude -p` 명령을 대신 실행한다.
                  준비: 터미널에서 `claude auth login` 1회 (브라우저 로그인)
방식 2) ollama  : 내 PC에서 무료 모델을 직접 실행 (인터넷·API 비용 없음)
                  준비: Ollama 설치 → `ollama pull exaone3.5:7.8b` (LG AI연구원 한국어 모델, 4.8GB)

프롬프트 버전
  v1 (3주차) : 가이드 v1 + 결과 4칸(식품여부, 주, 부, 근거)
  v2 (4주차) : 가이드 v2(규칙 보강) + 단계별 판단
               ① 판단 근거를 먼저 쓰게 함 → ② 식품인가 → ③ 불만이 있는가 → ④ 유형 선택
               + 출력 규칙 위반을 코드로 바로잡음(식품 아님이면 유형 비움, 불만 없음이면 '불만없음')

공통 규칙
- 모델에는 고객이 쓴 '리뷰 원문'과 별점만 준다.
- 가이드에서 분류 기준(정의·규칙)만 잘라 준다. '판단 기록' 표 등 정답셋 리뷰의 정답이 담긴 부분은 뺀다.

실행 예:
  python src/classify.py --backend claude --model sonnet --prompt v2 --gold 200
  python src/classify.py --backend ollama --model exaone3.5:7.8b --prompt v2 --gold holdout
  python src/classify.py --backend claude --model sonnet --prompt v2 --limit 5    # 5개만 시험
"""
import argparse
import json
import shutil
import subprocess
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from sheet_columns import read_labels

ROOT = Path(__file__).resolve().parents[1]
GOLD_FILES = {"200": ROOT / "data" / "labeling" / "labeling_200.xlsx",
              "holdout": ROOT / "data" / "labeling" / "holdout_60.xlsx",
              "holdout2": ROOT / "data" / "labeling" / "holdout2_60.xlsx"}   # 6주차: 가이드 v3를 만든 뒤 새로 뽑은 시험셋
GUIDES = {"v1": ROOT / "docs" / "labeling_guide_v1.md", "v2": ROOT / "docs" / "labeling_guide_v2.md"}   # 4주차 결과 재현용으로 고정
OUT_DIR = ROOT / "data" / "predictions"
OLLAMA_URL = "http://localhost:11434/api/chat"

TYPES = ["신선도", "포장", "배송", "맛", "양·가격", "손질상태", "기타", "불만없음"]
_ENUM = {"type": "string", "enum": TYPES + ["없음"]}

SCHEMAS = {
    "v1": {"type": "object",
           "properties": {"is_food": {"type": "string", "enum": ["Y", "N"]}, "main": _ENUM, "sub": _ENUM,
                          "reason": {"type": "string"}},
           "required": ["is_food", "main", "sub", "reason"], "additionalProperties": False},
    # v2: 근거를 먼저 쓰고(생각한 뒤 답하게), '불만이 있는가'를 따로 묻는다. 속성 순서 = 모델이 쓰는 순서
    "v2": {"type": "object",
           "properties": {"reason": {"type": "string"},
                          "is_food": {"type": "string", "enum": ["Y", "N"]},
                          "has_complaint": {"type": "string", "enum": ["Y", "N"]},
                          "main": _ENUM, "sub": _ENUM},
           "required": ["reason", "is_food", "has_complaint", "main", "sub"], "additionalProperties": False},
}
# v2c (5주차 리포트용) = v2 + 상품 카테고리. 1주차 단어 필터의 카테고리는 38.5%가 틀려서 LLM이 다시 판단한다.
CATEGORIES = ["과일", "채소", "육류", "수산", "유제품·계란", "가공·간편식", "식품(상품 불명)", "비식품", "판단불가"]
SCHEMAS["v2c"] = {
    "type": "object",
    "properties": {"reason": {"type": "string"},
                   "is_food": {"type": "string", "enum": ["Y", "N"]},
                   "category": {"type": "string", "enum": CATEGORIES},
                   "has_complaint": {"type": "string", "enum": ["Y", "N"]},
                   "main": _ENUM, "sub": _ENUM},
    "required": ["reason", "is_food", "category", "has_complaint", "main", "sub"], "additionalProperties": False}

INSTRUCTIONS = {
    "v1": """당신은 식품 이커머스 회사의 품질팀 분석가입니다.
아래 라벨링 가이드에 따라 고객 리뷰 하나를 분류하세요.

출력 규칙 (JSON으로만 답하세요):
- is_food: 먹는 식품 자체에 대한 리뷰면 Y, 아니면 N
- is_food가 N이면 main과 sub는 "없음"
- main: 가장 핵심적인 불만 유형 하나 (불만이 없으면 "불만없음")
- sub: 두 번째 불만 유형이 있으면 그 유형, 없으면 "없음"
- reason: 판단 근거를 한국어 한 문장으로

=== 라벨링 가이드 ===
""",
    "v2": """당신은 식품 이커머스 회사의 품질팀 분석가입니다.
아래 라벨링 가이드에 따라 고객 리뷰 하나를 분류하세요. 다음 순서대로 판단하세요.

1단계 reason: 리뷰에서 고객이 말한 불만을 모두 짧게 적고, 어떤 가이드 정의·규칙을 적용하는지 한국어 1~2문장으로 씁니다.
2단계 is_food: 먹는 식품 자체에 대한 리뷰면 Y. 식품이 아니거나(주방용품·화장품·생활용품 등) 어떤 상품인지 알 수 없으면 N (규칙 8).
3단계 has_complaint: 불만이 하나라도 있으면 Y. 칭찬·만족만 있으면 N.
   ※ "맛있어요", "신선해요"처럼 맛·신선도를 **칭찬**하는 리뷰는 불만이 아닙니다(N).
   ※ 별점이 높아도 "양이 적다", "비싸다"처럼 아쉬운 점이 있으면 Y (규칙 5).
   ※ 별점이 낮은데 이유가 없거나 내용이 긍정이면 Y로 하고 main은 "기타" (규칙 6).
4단계 main / sub:
   - is_food가 N이면 main과 sub는 모두 "없음"
   - has_complaint가 N이면 main은 "불만없음", sub는 "없음"
   - has_complaint가 Y이면 main은 규칙 9 순서로 고른 핵심 불만 유형, sub는 성격이 다른 두 번째 불만이 있을 때만 그 유형(없으면 "없음")

=== 라벨링 가이드 ===
""",
}
INSTRUCTIONS["v2c"] = INSTRUCTIONS["v2"].replace(
    "3단계 has_complaint:",
    """2-1단계 category: 리뷰 속 상품의 카테고리
   - 원재료 그대로(또는 씻기·자르기 같은 단순 손질)면 과일 / 채소 / 육류 / 수산 / 유제품·계란
   - 조리·가공된 제품(김치, 장아찌, 밀키트, 반찬, 과자, 음료, 즙, 영양제, 양념육 등)은 가공·간편식
   - 식품인 것은 분명하지만 어떤 상품인지 모르면 식품(상품 불명)
   - is_food가 N이면: 식품이 아닌 상품이면 비식품, 어떤 상품인지 알 수 없으면 판단불가
3단계 has_complaint:""")
GUIDES["v2c"] = ROOT / "docs" / "labeling_guide_v2.md"   # 5주차 주간 리뷰를 분류할 때의 가이드(v2) 그대로 → 결과 재현용으로 고정
# v21c (6주차 비교용) = v2c 지시문 + 가이드 v2.1. v3의 효과를 재는 기준선
SCHEMAS["v21c"], INSTRUCTIONS["v21c"] = SCHEMAS["v2c"], INSTRUCTIONS["v2c"]
GUIDES["v21c"] = ROOT / "docs" / "labeling_guide_v2_1.md"

# v3 (6주차) = v2c 출력 + 가이드 v3(규칙 10·11 추가, 규칙 9 ①② 엄격하게). 2단계 문구를 규칙 8(v2.1)에 맞춤
SCHEMAS["v3"] = SCHEMAS["v2c"]
INSTRUCTIONS["v3"] = INSTRUCTIONS["v2c"].replace(
    "식품이 아니거나(주방용품·화장품·생활용품 등) 어떤 상품인지 알 수 없으면 N (규칙 8).",
    "식품이 아니거나(주방용품·화장품·생활용품 등) 식품인지조차 알 수 없으면 N (규칙 8: 먹었다는 말이나 맛·상태가 나오면 상품을 몰라도 Y).")
assert INSTRUCTIONS["v3"] != INSTRUCTIONS["v2c"]
GUIDES["v3"] = ROOT / "docs" / "labeling_guide.md"   # 최신 가이드(v3~). 6주차 이후 분류에 사용


def build_prompt(version: str) -> str:
    """가이드에서 분류 기준만 잘라 쓴다.
    - 포함: ① 식품여부 기준, ②③ 불만유형 정의표, 헷갈리는 경우 판단 규칙
    - 제외: 엑셀 작업 방법, 메모 작성 규칙, 카테고리 설명, 판단 기록
      (제외한 부분에는 정답셋 리뷰(R001 등)의 예시·정답이 들어 있어 넣으면 정답을 알려주는 셈)
    """
    text = GUIDES[version].read_text(encoding="utf-8")
    def cut(start: str, end: str) -> str:
        return text[text.index(start):text.index(end)].strip()
    prompt = INSTRUCTIONS[version] + cut("### ① 식품여부", "### ④ 판단 근거") + "\n\n" + \
        cut("## 헷갈리는 경우 판단 규칙", "## 판단 기록")
    assert "R0" not in prompt and "R1" not in prompt, "프롬프트에 정답셋 리뷰 ID가 섞였어요"
    return prompt


def user_message(review: str, rating: int) -> str:
    return f"별점: {rating}\n리뷰: {review}"


def fix_output(out: dict, version: str) -> dict:
    """v2: 모델이 출력 규칙을 어긴 경우 코드로 바로잡고, 고친 횟수를 기록한다."""
    if version not in ("v2", "v2c", "v21c", "v3"):
        return out
    fixed = []
    if version in ("v2c", "v21c", "v3"):
        food_cat = out.get("category") not in ("비식품", "판단불가")
        if out.get("is_food") == "N" and food_cat:
            out["category"] = "판단불가"
            fixed.append("식품아님인데 식품카테고리→판단불가")
        elif out.get("is_food") == "Y" and not food_cat:
            out["category"] = "식품(상품 불명)"
            fixed.append("식품인데 비식품카테고리→식품(상품 불명)")
    if out.get("is_food") == "N" and (out.get("main") != "없음" or out.get("sub") != "없음"):
        out["main"], out["sub"] = "없음", "없음"
        fixed.append("식품아님→유형비움")
    elif out.get("is_food") == "Y" and out.get("has_complaint") == "N" and out.get("main") != "불만없음":
        out["main"], out["sub"] = "불만없음", "없음"
        fixed.append("불만없음으로")
    elif out.get("is_food") == "Y" and out.get("has_complaint") == "Y" and out.get("main") in ("불만없음", "없음"):
        out["main"] = "기타"
        fixed.append("불만있음인데 유형없음→기타")
    if out.get("sub") != "없음" and (out.get("sub") == out.get("main") or out.get("sub") == "불만없음"):
        out["sub"] = "없음"
        fixed.append("부유형 중복 제거")
    out["auto_fixed"] = ",".join(fixed)
    return out


# --- 방식 1: Claude 구독 (claude -p) ---------------------------------------
def make_claude_runner(model: str, system_prompt: str, schema: dict):
    exe = shutil.which("claude")
    if exe is None:
        raise SystemExit("claude 명령을 찾지 못했어요. Claude Code가 설치돼 있는지 확인해주세요.")
    work = Path(tempfile.mkdtemp(prefix="classify_"))   # 프로젝트 설정·메모가 섞이지 않도록 빈 폴더에서 실행
    prompt_file = work / "system_prompt.txt"
    prompt_file.write_text(system_prompt, encoding="utf-8")
    base = [exe, "-p", "--output-format", "json", "--json-schema", json.dumps(schema, ensure_ascii=False),
            "--model", model, "--system-prompt-file", str(prompt_file),
            # 파일·명령 도구는 모두 끄고, JSON 결과 제출용 도구(StructuredOutput)만 허용
            "--tools", "", "--allowedTools", "StructuredOutput", "--disable-slash-commands", "--strict-mcp-config",
            "--no-session-persistence"]

    def run(review: str, rating: int) -> dict:
        r = subprocess.run(base, input=user_message(review, rating), capture_output=True, text=True,
                           encoding="utf-8", cwd=work, timeout=300)
        try:
            d = json.loads(r.stdout)
        except json.JSONDecodeError:
            raise RuntimeError(f"응답 해석 실패: {(r.stderr or r.stdout)[:200]}")
        if d.get("is_error") or not d.get("structured_output"):
            raise RuntimeError(f"오류: {str(d.get('result') or d.get('terminal_reason'))[:200]}")
        out = dict(d["structured_output"])
        u = d.get("usage") or {}
        out["input_tokens"] = u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
        out["cache_read_tokens"] = u.get("cache_read_input_tokens", 0)
        out["output_tokens"] = u.get("output_tokens", 0)
        out["seconds"] = round(d.get("duration_ms", 0) / 1000, 1)
        return out
    return run


# --- 방식 2: 내 PC의 Ollama ------------------------------------------------
def make_ollama_runner(model: str, system_prompt: str, schema: dict):
    def run(review: str, rating: int) -> dict:
        body = {"model": model, "stream": False, "format": schema,
                "options": {"temperature": 0, "num_ctx": 8192},
                "messages": [{"role": "system", "content": system_prompt},
                             {"role": "user", "content": user_message(review, rating)}]}
        req = urllib.request.Request(OLLAMA_URL, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=600) as resp:
            d = json.loads(resp.read().decode("utf-8"))
        out = json.loads(d["message"]["content"])
        out["input_tokens"] = d.get("prompt_eval_count", 0)
        out["cache_read_tokens"] = 0
        out["output_tokens"] = d.get("eval_count", 0)
        out["seconds"] = round(time.time() - t0, 1)
        return out
    return run


def pred_name(backend: str, model: str, prompt: str, gold: str) -> str:
    """예측 파일 이름. 3주차 결과(pred_claude_sonnet.csv 등)는 v1·200개 기준."""
    return f"{backend}_{model.replace(':', '-').replace('/', '-')}_{prompt}_{gold}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", choices=["claude", "ollama"], required=True)
    parser.add_argument("--model", required=True, help="claude: sonnet/haiku/opus, ollama: exaone3.5:7.8b 등")
    parser.add_argument("--prompt", choices=["v1", "v2", "v2c", "v21c", "v3"], default="v2")
    parser.add_argument("--gold", choices=list(GOLD_FILES), default="200", help="200=정답셋, holdout=시험용 60개")
    parser.add_argument("--input", default=None,
                        help="정답 없는 리뷰 CSV(id, rating, review 열)를 분류할 때. 주면 --gold 대신 사용 (예: 5주차 주간 리뷰)")
    parser.add_argument("--limit", type=int, default=None, help="앞에서 N개만 시험 실행")
    parser.add_argument("--workers", type=int, default=None, help="동시 실행 수 (claude 기본 4, ollama 1)")
    args = parser.parse_args()

    if args.input:
        df = pd.read_csv(args.input)[["id", "rating", "review"]]
        args.gold = Path(args.input).stem   # 결과 파일 이름에 입력 파일 이름을 씀
    else:
        df = read_labels(GOLD_FILES[args.gold])[["id", "rating", "review"]]   # 리뷰 원문과 별점만 사용
    if args.limit:
        df = df.head(args.limit)
    prompt, schema = build_prompt(args.prompt), SCHEMAS[args.prompt]
    maker = make_claude_runner if args.backend == "claude" else make_ollama_runner
    run = maker(args.model, prompt, schema)
    workers = args.workers or (4 if args.backend == "claude" else 1)

    def task(r):
        err = ""
        for attempt in range(3):   # 일시 오류는 2번까지 다시 시도
            try:
                return {"id": r.id, **fix_output(run(r.review, int(r.rating)), args.prompt)}
            except Exception as e:  # noqa: BLE001 - 어떤 오류든 기록하고 다음 리뷰로 진행
                err = str(e)
                time.sleep(3 * (attempt + 1))
        print(f"[{r.id}] 실패: {err}")
        return {"id": r.id, "is_food": None, "main": None, "sub": None, "reason": f"실패: {err[:100]}"}

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    name = pred_name(args.backend, args.model, args.prompt, args.gold) + (f"_test{args.limit}" if args.limit else "")
    out_path = OUT_DIR / f"pred_{name}.csv"
    t0 = time.time()
    rows = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i, row in enumerate(pool.map(task, df.itertuples()), start=1):
            rows.append(row)
            if i % 20 == 0:
                print(f"{i}/{len(df)} 완료 ({time.time() - t0:.0f}초)", flush=True)
                pd.DataFrame(rows).to_csv(out_path, index=False, encoding="utf-8-sig")   # 중간 저장

    pred = pd.DataFrame(rows)
    pred.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"저장: {out_path}  (실패 {pred['is_food'].isna().sum()}건, 총 {time.time() - t0:.0f}초)")
    if "auto_fixed" in pred:
        print(f"코드로 바로잡은 출력: {(pred['auto_fixed'].fillna('') != '').sum()}건")
    if "input_tokens" in pred:
        print(f"토큰 합계 - 입력 {pred['input_tokens'].sum():,.0f} / 캐시 읽기 {pred['cache_read_tokens'].sum():,.0f}"
              f" / 출력 {pred['output_tokens'].sum():,.0f}")


if __name__ == "__main__":
    main()
