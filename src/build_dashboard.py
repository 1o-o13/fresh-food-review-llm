"""6주차: 대시보드 만들기 (설치 없이 브라우저로 여는 HTML 파일 하나)

왜 Streamlit이 아니라 HTML 파일인가:
  - Streamlit은 추가 설치가 필요하고, 남에게 보여주려면 서버(배포)가 필요하다.
  - HTML 파일 하나는 더블클릭으로 열리고, GitHub Pages 등에 그대로 올릴 수 있다.
  - 데이터는 이 스크립트가 파일 안에 넣어 두므로 인터넷 연결 없이도 동작한다.

넣는 데이터:
  - 5주차 주간 리뷰 300개와 Claude 분류 결과 (data/weekly, data/predictions)
  - 5주차 개선 제안 (reports/week5_suggestions_*.json, Claude 작성 → 검토 필요 표시)
  - 4주차 시험용 60개 정확도 (src/evaluate.py로 다시 계산 → 숫자가 보고서와 항상 같음)

만드는 것: dashboard/index.html
실행: python src/build_dashboard.py
"""
from pathlib import Path
import argparse
import json
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate import evaluate  # noqa: E402
from report import DEPT  # noqa: E402
from corrections import load_pred  # noqa: E402
from report import load_review_notes  # noqa: E402
from suggest_action import ACTIONS, load_actions, random_score  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BATCH = "week_batch_300"
OUT = ROOT / "dashboard" / "index.html"

# 시험용 60개 (가이드·프롬프트를 고칠 때 보지 않은 리뷰) 기준 비교
ACC_RUNS = [
    ("claude_sonnet_v2_holdout", "Claude Sonnet", "구독 포함 · 건당 3.0초"),
    ("ollama_exaone3.5-7.8b_v2_holdout", "EXAONE 3.5 (내 PC)", "0원 · 건당 4.4초"),
    ("ml_tfidf-lr_holdout", "TF-IDF + 로지스틱 회귀", "0원 · 1초 미만"),
]
TYPES = ["신선도", "포장", "배송", "맛", "양·가격", "손질상태", "기타"]
CATS = ["채소", "수산", "가공·간편식", "과일", "육류", "유제품·계란", "식품(상품 불명)"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", default=DEFAULT_BATCH, help="data/weekly/<batch>.csv 이름")
    BATCH = ap.parse_args().batch
    raw = pd.read_csv(ROOT / "data" / "weekly" / f"{BATCH}.csv", usecols=["id", "rating", "review"])   # 다른 열(category 등)이 있으면 분류 결과와 이름이 겹침
    pred, corr = load_pred(BATCH)   # AI 분류 결과 + 검토 수정(corrections_<배치>.csv)
    df = raw.merge(pred[["id", "is_food", "category", "has_complaint", "main", "sub", "reason"]],
                   on="id", validate="one_to_one")
    assert len(df) == len(raw), "분류 결과가 빠진 리뷰가 있어요"
    # 식품이 아닌 리뷰도 has_complaint가 Y일 수 있음(예: 프라이팬 불만) → 불만 집계는 식품 리뷰만
    assert set(df.loc[(df["is_food"] == "Y") & (df["has_complaint"] == "Y"), "main"]) <= set(TYPES)

    acts = {r.id: r for r in load_actions(BATCH).itertuples()}
    reviews = [{"id": r.id, "rating": int(r.rating), "review": r.review, "food": r.is_food,
                "cat": r.category, "comp": r.has_complaint, "main": r.main, "sub": r.sub,
                "reason": r.reason,
                **({"act": acts[r.id].action, "gave": acts[r.id].gave_up,
                    "actReason": f"{acts[r.id].reason} {acts[r.id].review_note}".strip()} if r.id in acts else {})}
               for r in df.itertuples()]
    assert all("act" in r for r in reviews if r["food"] == "Y" and r["comp"] == "Y"), "조치 제안이 빠진 불만 리뷰가 있어요"

    acc = []
    for name, label, note in ACC_RUNS:
        r = evaluate(name, "holdout", write=False)
        acc.append({"label": label, "value": round(r["exact"] * 100, 1), "note": note})

    sug = json.loads((ROOT / "reports" / f"week5_suggestions_{BATCH}.json").read_text(encoding="utf-8"))

    for s, ns in zip(sug, load_review_notes(BATCH, len(sug))):
        s["notes"] = ns
    data = {"reviews": reviews, "acc": acc, "suggestions": sug, "dept": DEPT, "types": TYPES, "cats": CATS, "actions": ACTIONS}
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")   # </script>가 데이터 안에 있어도 안전
    html = TEMPLATE.replace("__PROMPT__", pred.attrs["prompt_label"]).replace("__NCORR__", str(corr["id"].nunique())).replace("__N__", str(len(reviews))).replace("__DATA__", payload)
    ok, n = random_score()
    html = html.replace("__ACTOK__", str(ok)).replace("__ACTN__", str(n))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"저장: {OUT}  (리뷰 {len(reviews)}개, 개선 제안 {len(sug)}개)")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>신선식품 리뷰 품질 대시보드 (샘플)</title>
<style>
:root {
  color-scheme: light;
  --page: #f9f9f9; --surface: #ffffff; --ink: #191919; --ink2: #666666;
  --grid: #e7e7e7; --axis: #c2c2c2; --border: rgba(11,11,11,0.10);
  --bar: #2370cd; --bar-hover: #1b64be; --quote-bg: #f3f6fb; --quote-line: #84b9f3;
  --warn-bg: #fff6e0; --warn-ink: #6b4a00;
}
@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --page: #0b0b0b; --surface: #191919; --ink: #efefef; --ink2: #9c9c9c;
    --grid: #303030; --axis: #474747; --border: rgba(255,255,255,0.10);
    --bar: #338ced; --bar-hover: #519ced; --quote-bg: #1d2633; --quote-line: #1757ac;
    --warn-bg: #2e2612; --warn-ink: #f2d38a;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--ink);
  font-family: system-ui, -apple-system, "Segoe UI", "Malgun Gothic", sans-serif; line-height: 1.55; }
main { max-width: 1120px; margin: 0 auto; padding: 28px 20px 60px; }
h1 { font-size: 24px; margin: 0 0 6px; }
h2 { font-size: 17px; margin: 0 0 4px; }
.sub { color: var(--ink2); font-size: 14px; margin: 0 0 14px; }
.note { background: var(--warn-bg); color: var(--warn-ink); border-radius: 8px; padding: 10px 14px; font-size: 13.5px; margin: 14px 0 22px; }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 18px 20px; margin-bottom: 18px; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
@media (max-width: 820px) { .grid2 { grid-template-columns: 1fr; } }
.filters { display: flex; flex-wrap: wrap; gap: 12px; align-items: end; margin: 8px 0 16px; }
.filters label { font-size: 13px; color: var(--ink2); display: flex; flex-direction: column; gap: 4px; }
select, input[type=search] { font: inherit; font-size: 14px; padding: 6px 10px; border-radius: 8px;
  border: 1px solid var(--axis); background: var(--surface); color: var(--ink); min-width: 170px; }
button.reset { font: inherit; font-size: 13px; padding: 7px 12px; border-radius: 8px; border: 1px solid var(--axis);
  background: transparent; color: var(--ink); cursor: pointer; }
.tiles { display: grid; grid-template-columns: 1.3fr 1fr 1fr 1fr; gap: 12px; margin-bottom: 18px; }
@media (max-width: 820px) { .tiles { grid-template-columns: 1fr 1fr; } }
.tile { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; }
.tile .lab { font-size: 13px; color: var(--ink2); }
.tile .val { font-size: 28px; font-weight: 600; margin-top: 2px; }
.tile.hero .val { font-size: 48px; line-height: 1.1; }
.tile .det { font-size: 12.5px; color: var(--ink2); }
svg text { font-family: inherit; }
.bar { fill: var(--bar); cursor: pointer; }
.bar:hover, .bar:focus, .bar.sel { fill: var(--bar-hover); outline: none; }
.tip { position: fixed; pointer-events: none; background: var(--surface); color: var(--ink); border: 1px solid var(--border);
  box-shadow: 0 4px 14px rgba(0,0,0,.12); border-radius: 8px; padding: 8px 10px; font-size: 13px; display: none; z-index: 10; max-width: 260px; }
.tip b { font-size: 15px; }
details { margin-top: 8px; font-size: 13px; }
details summary { cursor: pointer; color: var(--ink2); }
table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
th, td { text-align: left; padding: 8px 8px; border-bottom: 1px solid var(--grid); vertical-align: top; }
th { color: var(--ink2); font-weight: 600; font-size: 12.5px; }
td.num { font-variant-numeric: tabular-nums; white-space: nowrap; }
.orig { background: var(--quote-bg); border-left: 3px solid var(--quote-line); padding: 6px 10px; border-radius: 0 6px 6px 0; }
.orig-tag { display: inline-block; font-size: 11px; color: var(--ink2); margin-bottom: 2px; }
.claude { color: var(--ink2); font-size: 12.5px; }
.pill { display: inline-block; font-size: 12px; padding: 1px 8px; border-radius: 999px; border: 1px solid var(--axis); white-space: nowrap; }
.sug { border-top: 1px solid var(--grid); padding: 12px 0; }
.sug:first-of-type { border-top: 0; }
.sug h3 { font-size: 15px; margin: 0 0 4px; }
.sug p { margin: 4px 0; font-size: 13.5px; }
.sug .k { color: var(--ink2); font-size: 12.5px; }
.sug .note { border-left: 3px solid var(--ink2); padding-left: 8px; color: var(--ink2); }
.empty { color: var(--ink2); font-size: 13.5px; padding: 10px 0; }
.tablewrap { max-height: 620px; overflow: auto; }
#revTable th:nth-child(-n+4), #revTable td:nth-child(-n+4) { white-space: nowrap; }
footer { color: var(--ink2); font-size: 12.5px; margin-top: 24px; }
</style>
</head>
<body>
<main>
  <h1>신선식품 리뷰 품질 대시보드 <span style="font-weight:400;color:var(--ink2);font-size:16px">(샘플)</span></h1>
  <p class="sub">고객 리뷰를 Claude가 불만 유형별로 자동 분류하고, 담당 부서가 바로 볼 수 있게 모은 화면입니다.</p>
  <div class="note">
    원본 공개 데이터에는 날짜·상품명이 없어서, 리뷰 __N__개를 '한 주치 리뷰'로 가정한 <b>샘플</b>입니다.
    공개 데이터가 부정·긍정 리뷰를 비슷하게 모은 것이라 불만 비율은 실제 쇼핑몰보다 높게 나옵니다.
  </div>

  <section class="card">
    <h2>분류는 얼마나 정확한가</h2>
    <p class="sub">시험용 리뷰 60개(분류 기준을 고칠 때 한 번도 보지 않은 리뷰)에서 '주 불만 유형'을 정답과 똑같이 맞힌 비율. 이 영역은 아래 필터와 관계없이 고정입니다.</p>
    <div id="accChart"></div>
    <details><summary>표로 보기</summary><table id="accTable"></table></details>
    <p class="sub" style="margin-top:10px">정답은 Claude가 초안을 쓰고 규칙대로 검토한 것이라, Claude 점수는 실제보다 조금 높게 나올 수 있습니다.</p>
  </section>

  <h2 style="margin-top:26px">이번 주 리뷰 (__N__개)</h2>
  <div class="filters" role="group" aria-label="필터">
    <label>카테고리<select id="fCat"></select></label>
    <label>불만 유형 (주 불만 기준)<select id="fType"></select></label>
    <label>조치 제안<select id="fAct"></select></label>
    <label>리뷰 검색<input id="fText" type="search" placeholder="예: 물러, 아이스팩"></label>
    <button class="reset" id="fReset">필터 초기화</button>
  </div>
  <p class="sub" style="margin-top:-8px">카테고리·검색은 아래 전체에 적용됩니다. 불만 유형은 숫자 칸·그래프가 유형별 비교를 보여줘야 해서 <b>리뷰 목록과 개선 제안에만</b>, 조치 제안은 <b>리뷰 목록에만</b> 적용됩니다.</p>

  <div class="tiles" id="tiles"></div>

  <div class="grid2">
    <section class="card">
      <h2>불만 유형별 건수</h2>
      <p class="sub" id="typeSub">불만 리뷰의 '주 불만' 기준. 막대를 누르면 아래 리뷰 목록이 그 유형으로 걸러집니다.</p>
      <div id="typeChart"></div>
      <details><summary>표로 보기</summary><table id="typeTable"></table></details>
    </section>
    <section class="card">
      <h2>카테고리별 불만 비율</h2>
      <p class="sub">식품 리뷰 중 불만이 있는 리뷰의 비율. 리뷰 15개 미만은 '표본 적음'(참고만).</p>
      <div id="catChart"></div>
      <details><summary>표로 보기</summary><table id="catTable"></table></details>
    </section>
  </div>

  <section class="card">
    <h2>고객 조치 제안 <span class="pill">Claude 작성 · 담당자 확인 필요</span></h2>
    <p class="sub">불만 리뷰마다 고객에게 할 조치를 하나씩 제안합니다. 막대를 누르면 아래 리뷰 목록에서 해당 리뷰만 보입니다. 시험 리뷰 __ACTN__개 중 __ACTOK__개를 맞혔습니다.</p>
    <div id="actChart"></div>
    <details><summary>표로 보기</summary><table id="actTable"></table></details>
  </section>

  <section class="card">
    <h2>개선 제안 <span class="pill">Claude 작성 · 담당 부서 검토 필요</span></h2>
    <p class="sub">5주차 리포트에서 Claude가 리뷰를 근거로 쓴 제안입니다. 근거 리뷰 ID는 아래 목록에서 검색해 원문을 확인할 수 있습니다.</p>
    <div id="sugList"></div>
  </section>

  <section class="card">
    <h2>리뷰 목록 <span class="sub" id="listCount" style="font-size:13px"></span></h2>
    <p class="sub">파란 칸은 <b>고객이 쓴 글 그대로</b>(수정 없음)입니다. 그 아래 회색 글은 Claude가 쓴 판단 근거입니다.</p>
    <div class="tablewrap"><table id="revTable"></table></div>
  </section>

  <footer>
    데이터: 네이버 쇼핑 리뷰 공개 데이터(GitHub bab2min/corpus) 중 식품 리뷰 · 분류: Claude Sonnet (__PROMPT__) + 검토 수정 __NCORR__건 ·
    만든 방법: <code>python src/build_dashboard.py</code>
  </footer>
</main>
<div class="tip" id="tip" role="status"></div>
<script id="data" type="application/json">__DATA__</script>
<script>
(() => {
  const D = JSON.parse(document.getElementById('data').textContent);
  const $ = id => document.getElementById(id);
  const NS = 'http://www.w3.org/2000/svg';
  const tip = $('tip');
  const state = { cat: '전체', type: '전체', act: '전체', text: '' };
  const GAVE = '교환·반품 포기 고객';

  function el(tag, attrs = {}, text) {
    const e = tag.startsWith('svg:') ? document.createElementNS(NS, tag.slice(4)) : document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (text !== undefined) e.textContent = text;
    return e;
  }
  const pct = (a, b) => b ? Math.round(a / b * 100) + '%' : '-';

  function showTip(evt, lines) {
    tip.replaceChildren();
    lines.forEach((l, i) => { const d = el(i === 0 ? 'b' : 'div', {}, l); tip.appendChild(d); if (i === 0) tip.appendChild(el('br')); });
    tip.style.display = 'block';
    const r = evt.target.getBoundingClientRect ? evt.target.getBoundingClientRect() : null;
    const x = evt.clientX ?? (r ? r.right : 0), y = evt.clientY ?? (r ? r.top : 0);
    tip.style.left = Math.min(x + 14, window.innerWidth - 270) + 'px';
    tip.style.top = (y + 14) + 'px';
  }
  const hideTip = () => { tip.style.display = 'none'; };

  // 가로 막대 (계열 하나 → 한 색, 끝에 값 표시, 마우스·키보드 모두 설명 표시)
  function hbars(container, rows, opts) {
    container.replaceChildren();
    // 화면 너비에 맞춰 실제 픽셀 크기로 그림 (글자가 커지거나 작아지지 않게)
    const W = Math.max(300, Math.min(container.clientWidth || 480, 720)), labW = opts.labW || 120, valW = opts.valW || 70, rowH = 34, barH = 18, top = 6;
    const H = top + rows.length * rowH + 22;
    const svg = el('svg:svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, style: 'display:block', role: 'img', 'aria-label': opts.aria });
    const plotW = W - labW - valW;
    const max = opts.max || Math.max(1, ...rows.map(r => r.value));
    const ticks = opts.ticks || [0, Math.ceil(max / 2), Math.ceil(max)];
    ticks.forEach(t => {
      const x = labW + plotW * t / max;
      svg.appendChild(el('svg:line', { x1: x, x2: x, y1: top, y2: H - 20, stroke: 'var(--grid)', 'stroke-width': 1 }));
      svg.appendChild(el('svg:text', { x, y: H - 6, 'text-anchor': 'middle', 'font-size': 11, fill: 'var(--ink2)' }, t + (opts.unit || '')));
    });
    svg.appendChild(el('svg:line', { x1: labW, x2: labW, y1: top, y2: H - 20, stroke: 'var(--axis)', 'stroke-width': 1 }));
    rows.forEach((r, i) => {
      const y = top + i * rowH + (rowH - barH) / 2;
      const w = Math.max(r.value > 0 ? 3 : 0, plotW * r.value / max);
      svg.appendChild(el('svg:text', { x: labW - 8, y: y + barH / 2 + 4, 'text-anchor': 'end', 'font-size': 12.5, fill: 'var(--ink)' }, r.label));
      // 끝만 둥근 막대 (기준선 쪽은 직각)
      const rr = Math.min(4, w / 2);
      const d = w > 0 ? `M${labW},${y} H${labW + w - rr} Q${labW + w},${y} ${labW + w},${y + rr} V${y + barH - rr} Q${labW + w},${y + barH} ${labW + w - rr},${y + barH} H${labW} Z` : '';
      const bar = el('svg:path', { d, class: 'bar' + (opts.selected === r.key ? ' sel' : ''), tabindex: 0, 'aria-label': r.tip.join(', ') });
      // 막대보다 넓은 투명 영역도 같이 반응 (누르기 쉽게)
      const hit = el('svg:rect', { x: 0, y: top + i * rowH, width: W, height: rowH, fill: 'transparent', style: 'cursor:pointer' });
      for (const t of [bar, hit]) {
        t.addEventListener('pointermove', e => showTip(e, r.tip));
        t.addEventListener('pointerleave', hideTip);
        if (opts.onClick) t.addEventListener('click', () => opts.onClick(r.key));
      }
      bar.addEventListener('focus', e => { const b = bar.getBoundingClientRect(); showTip({ clientX: b.right, clientY: b.top, target: bar }, r.tip); });
      bar.addEventListener('blur', hideTip);
      if (opts.onClick) bar.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); opts.onClick(r.key); } });
      svg.appendChild(hit); svg.appendChild(bar);
      svg.appendChild(el('svg:text', { x: labW + w + 6, y: y + barH / 2 + 4, 'font-size': 12.5, fill: 'var(--ink)' }, r.valueText));
    });
    container.appendChild(svg);
  }

  function table(tbl, head, rows) {
    tbl.replaceChildren();
    const tr = el('tr'); head.forEach(h => tr.appendChild(el('th', {}, h)));
    const thead = el('thead'); thead.appendChild(tr); tbl.appendChild(thead);
    const tb = el('tbody');
    rows.forEach(r => { const t = el('tr'); r.forEach((c, i) => t.appendChild(el('td', i > 0 && typeof c === 'number' ? { class: 'num' } : {}, String(c)))); tb.appendChild(t); });
    tbl.appendChild(tb);
  }

  // ---------- 정확도 (고정) ----------
  hbars($('accChart'), D.acc.map(a => ({ key: a.label, label: a.label, value: a.value, valueText: a.value + '%', tip: [a.value + '%', a.label, a.note] })),
        { labW: 160, max: 100, ticks: [0, 50, 100], unit: '%', aria: '시험용 60개 주 불만 유형 정확도' });
  table($('accTable'), ['방식', '정확도', '비용·속도'], D.acc.map(a => [a.label, a.value + '%', a.note]));

  // ---------- 필터 ----------
  const fCat = $('fCat'), fType = $('fType'), fAct = $('fAct'), fText = $('fText');
  ['전체', ...D.cats, '식품 아님·판단불가'].forEach(c => fCat.appendChild(el('option', { value: c }, c)));
  ['전체', '불만 있는 리뷰만', '불만 없음', ...D.types].forEach(t => fType.appendChild(el('option', { value: t }, t)));
  ['전체', ...D.actions, GAVE].forEach(a => fAct.appendChild(el('option', { value: a }, a)));
  fAct.onchange = () => { state.act = fAct.value; render(); };
  fCat.onchange = () => { state.cat = fCat.value; render(); };
  fType.onchange = () => { state.type = fType.value; render(); };
  fText.oninput = () => { state.text = fText.value.trim(); render(); };
  $('fReset').onclick = () => { state.cat = state.type = state.act = '전체'; state.text = ''; fCat.value = fType.value = fAct.value = '전체'; fText.value = ''; render(); };

  const inCat = r => state.cat === '전체' ? true
    : state.cat === '식품 아님·판단불가' ? r.food === 'N' : (r.food === 'Y' && r.cat === state.cat);
  const inType = r => state.type === '전체' ? true
    : state.type === '불만 있는 리뷰만' ? (r.food === 'Y' && r.comp === 'Y')
    : state.type === '불만 없음' ? (r.food === 'Y' && r.comp === 'N')
    : (r.food === 'Y' && r.comp === 'Y' && r.main === state.type)   // 그래프와 같은 '주 불만' 기준;
  const isAct = (r, a) => r.food === 'Y' && r.comp === 'Y' && (a === GAVE ? r.gave === 'Y' : r.act === a);
  const inAct = r => state.act === '전체' || isAct(r, state.act);
  const inText = r => !state.text || r.review.includes(state.text) || r.id.toLowerCase() === state.text.toLowerCase();

  function render() {
    const base = D.reviews.filter(r => inCat(r) && inText(r));      // 그래프·숫자 칸은 카테고리·검색만 반영
    const food = base.filter(r => r.food === 'Y');
    const comp = food.filter(r => r.comp === 'Y');

    // 숫자 칸
    const counts = Object.fromEntries(D.types.map(t => [t, comp.filter(r => r.main === t).length]));
    const topType = D.types.slice().sort((a, b) => counts[b] - counts[a])[0];
    const tiles = $('tiles'); tiles.replaceChildren();
    const tile = (cls, lab, val, det) => { const d = el('div', { class: 'tile ' + cls }); d.append(el('div', { class: 'lab' }, lab), el('div', { class: 'val' }, val), el('div', { class: 'det' }, det)); tiles.appendChild(d); };
    tile('hero', '불만이 있는 리뷰', comp.length.toLocaleString() + '건', `식품 리뷰 ${food.length}건 중 ${pct(comp.length, food.length)}`);
    tile('', '식품 리뷰', food.length + '건', `선택된 리뷰 ${base.length}건 중 (나머지는 식품 아님·판단불가)`);
    tile('', '가장 많은 불만', comp.length ? topType : '-', comp.length ? `${counts[topType]}건 · 담당: ${D.dept[topType]}` : '불만 리뷰 없음');
    tile('', '별점 1~2점 리뷰', food.filter(r => r.rating <= 2).length + '건', `식품 리뷰 중 ${pct(food.filter(r => r.rating <= 2).length, food.length)}`);

    // 불만 유형 막대
    const typeRows = D.types.map(t => ({ key: t, label: t, value: counts[t], valueText: counts[t] + '건',
      tip: [counts[t] + '건', `${t} · 불만 리뷰 중 ${pct(counts[t], comp.length)}`, '담당: ' + D.dept[t]] }))
      .sort((a, b) => b.value - a.value);
    hbars($('typeChart'), typeRows, { labW: 80, aria: '불만 유형별 건수', selected: state.type,
      onClick: k => { state.type = state.type === k ? '전체' : k; fType.value = state.type; render(); document.getElementById('revTable').scrollIntoView({ behavior: 'smooth', block: 'start' }); } });
    table($('typeTable'), ['불만 유형', '건수', '불만 리뷰 중 비율', '담당 부서'], typeRows.map(r => [r.label, r.value, pct(r.value, comp.length), D.dept[r.key]]));

    // 카테고리별 불만 비율 (검색어만 반영, 카테고리 필터와 무관하게 모든 카테고리 표시)
    const allFood = D.reviews.filter(r => r.food === 'Y' && inText(r));
    const catRows = D.cats.map(c => {
      const f = allFood.filter(r => r.cat === c), k = f.filter(r => r.comp === 'Y').length;
      const v = f.length ? Math.round(k / f.length * 100) : 0;
      const small = f.length < 15;
      return { key: c, label: c, value: v, valueText: f.length ? `${v}%${small ? ' (표본 적음)' : ''}` : '-', n: f.length, k,
        tip: [f.length ? v + '%' : '-', `${c} · 식품 리뷰 ${f.length}건 중 불만 ${k}건`, small ? '리뷰 15개 미만: 참고만' : ''] .filter(Boolean) };
    });
    hbars($('catChart'), catRows, { labW: 110, valW: 120, max: 100, ticks: [0, 50, 100], unit: '%', aria: '카테고리별 불만 비율', selected: state.cat,
      onClick: k => { state.cat = state.cat === k ? '전체' : k; fCat.value = state.cat; render(); } });
    table($('catTable'), ['카테고리', '식품 리뷰', '불만 리뷰', '불만 비율'], catRows.map(r => [r.label, r.n, r.k, r.n ? r.value + '%' + (r.n < 15 ? ' (표본 적음)' : '') : '-']));

    // 고객 조치 제안 (교환 포기는 네 가지 조치와 겹치므로 마지막 줄에 따로)
    const actRows = [...D.actions, GAVE].map(a => { const n = comp.filter(r => isAct(r, a)).length;
      return { key: a, label: a, value: n, valueText: n + '건', tip: [n + '건', a, a === GAVE ? '위 조치와 겹쳐 셈' : `불만 리뷰 중 ${pct(n, comp.length)}`] }; });
    hbars($('actChart'), actRows, { labW: 150, aria: '고객 조치 제안별 건수', selected: state.act,
      onClick: k => { state.act = state.act === k ? '전체' : k; fAct.value = state.act; render(); document.getElementById('revTable').scrollIntoView({ behavior: 'smooth', block: 'start' }); } });
    table($('actTable'), ['조치 제안', '건수'], actRows.map(r => [r.label, r.value]));

    // 개선 제안 (카테고리·불만 유형 필터 반영)
    const sl = $('sugList'); sl.replaceChildren();
    const sugs = D.suggestions.filter(s => (state.cat === '전체' || s.category === state.cat) && (!D.types.includes(state.type) || s.complaint_type.split('(')[0] === state.type));
    if (!sugs.length) sl.appendChild(el('div', { class: 'empty' }, '이 조건에 해당하는 개선 제안이 없습니다.'));
    sugs.forEach(s => {
      const d = el('div', { class: 'sug' });
      d.appendChild(el('h3', {}, `${s.category} · ${s.complaint_type} → ${s.department}`));
      [['근거', s.evidence], ['할 일', s.action], ['다음 주 확인할 것', s.check]].forEach(([k, v]) => { const p = el('p'); p.append(el('span', { class: 'k' }, k + ': '), document.createTextNode(v)); d.appendChild(p); });
      (s.notes || []).forEach(t => { const p = el('p', { class: 'note' }); p.append(el('span', { class: 'k' }, '검토 메모: '), document.createTextNode(t)); d.appendChild(p); });
      sl.appendChild(d);
    });

    // 리뷰 목록 (모든 필터 반영)
    const list = base.filter(r => inType(r) && inAct(r));
    $('listCount').textContent = `· ${list.length}건`;
    const tbl = $('revTable'); tbl.replaceChildren();
    const hr = el('tr'); ['ID', '별점', '카테고리', '불만 (주/부)', '고객 원문 · Claude 판단 근거'].forEach(h => hr.appendChild(el('th', {}, h)));
    const th = el('thead'); th.appendChild(hr); tbl.appendChild(th);
    const tb = el('tbody');
    list.forEach(r => {
      const t = el('tr');
      t.appendChild(el('td', { class: 'num' }, r.id));
      t.appendChild(el('td', { class: 'num' }, '★' + r.rating));
      t.appendChild(el('td', {}, r.food === 'Y' ? r.cat : (r.cat === '비식품' ? '식품 아님' : '판단불가')));
      t.appendChild(el('td', {}, r.food !== 'Y' ? '-' : r.comp === 'N' ? '불만 없음' : (r.main + (r.sub && r.sub !== '없음' ? ' / ' + r.sub : ''))));
      const c = el('td');
      const q = el('div', { class: 'orig' }); q.append(el('span', { class: 'orig-tag' }, '고객 원문'), el('div', {}, r.review));
      c.append(q, el('div', { class: 'claude' }, 'Claude 판단 근거: ' + r.reason));
      if (r.food === 'Y' && r.act) c.append(el('div', { class: 'claude' }, `Claude 조치 제안: ${r.act}${r.gave === 'Y' ? ' · 교환·반품 포기' : ''} — ${r.actReason}`));
      t.appendChild(c); tb.appendChild(t);
    });
    if (!list.length) { const t = el('tr'); t.appendChild(el('td', { colspan: 5, class: 'empty' }, '조건에 맞는 리뷰가 없습니다.')); tb.appendChild(t); }
    tbl.appendChild(tb);
  }
  const drawAcc = () => hbars($('accChart'), D.acc.map(a => ({ key: a.label, label: a.label, value: a.value, valueText: a.value + '%', tip: [a.value + '%', a.label, a.note] })),
        { labW: 160, max: 100, ticks: [0, 50, 100], unit: '%', aria: '시험용 60개 주 불만 유형 정확도' });
  render();
  let rt; window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(() => { drawAcc(); render(); }, 150); });
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
