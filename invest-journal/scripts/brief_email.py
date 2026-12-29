"""장마감 브리핑 HTML 메일 본문 생성.

입력: data/brief/out/{DATE}/*.json (build_briefing.py 출력)
출력: data/brief/out/{DATE}/email.html, email.txt
Outlook·Gmail 호환: table 레이아웃, 인라인 스타일만 사용.
사용: python scripts/brief_email.py --date 20261214 [--attached] [--page URL] [--xlsx URL]
팀 배포용은 --attached 만 쓴다(링크는 비공개라 팀원이 못 연다).
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lockup  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
UP, DN, MUTE, LINE, HEAD = "#d23c3c", "#2f6fd6", "#6b7280", "#c8ccd2", "#eef0f3"
BD = f"border:1px solid {LINE};"
LH = "line-height:20px;"
FONT = "font-family:'Malgun Gothic',Arial,sans-serif;"


def e(s):
    return html.escape(str(s if s is not None else ""))


def col(v):
    return UP if v > 0 else DN if v < 0 else MUTE


def pct(v, d=2):
    return f"{v:+.{d}f}%"


def man(v):
    return f"{v:+,.0f}만"


def load(d, name):
    p = ROOT / "data/brief/out" / d / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def th(cells, aligns):
    return "<tr>" + "".join(
        f'<th style="background:{HEAD};padding:6px 8px;{BD}'
        f'font-size:12px;color:#374151;text-align:{a};white-space:nowrap" align="{a}">{e(c)}</th>'
        for c, a in zip(cells, aligns)) + "</tr>\n"


def td(v, align="left", color=None, bold=False, nowrap=True):
    st = f"padding:6px 8px;{BD}{LH}font-size:13px;text-align:{align};vertical-align:top;"
    if color:
        st += f"color:{color};"
    if bold:
        st += "font-weight:bold;"
    if nowrap:
        st += "white-space:nowrap;"
    return f'<td align="{align}" style="{st}">{v}</td>'


def table(rows_html):
    return (f'<table cellpadding="0" cellspacing="0" width="100%" '
            f'border="1" bordercolor="{LINE}" style="border-collapse:collapse;{BD}{FONT}">{rows_html}</table>')


def h2(t):
    return (f'<h3 style="{FONT}font-size:15px;margin:22px 0 8px;padding-left:8px;'
            f'border-left:4px solid #111827;color:#111827">{e(t)}</h3>')


# 어려운 말 → 각주. 본문에 나온 말만 메일 아래에 붙인다.
GLOSSARY = [
    ("의무보유확약", "공모주를 배정받을 때 '상장 후 정한 기간(15일·1개월·3개월·6개월) 동안 팔지 않겠다'고 약속하는 것. 약속하면 주식을 더 많이 배정받는다. 기간이 끝나는 날부터 팔 수 있다."),
    ("보호예수", "최대주주·기존 투자자 등이 상장 후 일정 기간 주식을 팔지 못하게 묶어 두는 제도. 풀리는 날 시장에 팔 수 있는 물량이 늘어 주가가 흔들리기 쉽다."),
    ("공모가", "상장 전에 투자자에게 주식을 나눠 줄 때 정한 가격."),
    ("평균 매입가", "펀드가 그 종목을 산 가격의 평균(전체 펀드 가중평균)."),
    ("시가총액", "주가 × 상장 주식 수. 회사 전체의 시장 가격."),
    ("주가수익비율", "시가총액 ÷ 1년 순이익. 이익 대비 주가가 몇 배인지 보여 준다. 낮을수록 싸다."),
    ("주가순자산비율", "시가총액 ÷ 자기자본(순자산). 장부상 재산 대비 주가가 몇 배인지 보여 준다."),
    ("자기자본", "회사 재산에서 빚을 뺀 몫. 자본총계라고도 한다."),
    ("공개매수", "특정 회사 주식을 정한 가격·기간에 공개적으로 사들이겠다고 알리고 사는 방식."),
    ("기술이전", "개발한 기술을 다른 회사가 쓰도록 넘기고 계약금·단계별 수수료를 받는 계약."),
    ("임상 3상", "신약을 시판하기 전 마지막 단계의 대규모 환자 시험."),
    ("품목허가", "의약품·의료기기를 팔기 위해 식품의약품안전처에서 받는 판매 허가."),
    ("주식소각", "회사가 자기 주식을 사서 없애는 것. 주식 수가 줄어 1주당 가치가 올라간다."),
    ("주주명부 폐쇄 기준일", "배당·주주총회 등 권리를 받을 주주를 확정하는 날."),
    ("순환매", "특별한 재료 없이 투자 자금이 업종을 돌아가며 옮겨 다니는 현상."),
    ("테마", "같은 재료로 함께 움직이는 종목 묶음."),
    ("수급", "누가 사고 누가 팔았는지. 개인·외국인·기관(연기금·자산운용사 등)으로 나눠 본다."),
    ("시간외 단일가", "정규장(9:00~15:30) 끝난 뒤 16:00~18:00에 10분마다 한 번씩 체결하는 거래."),
    ("설계자산", "반도체 회로 설계의 부품처럼 다른 회사가 가져다 쓰는 설계 블록. 사용료를 받는다."),
    ("디자인하우스", "반도체 설계를 받아 위탁생산 공장에 맞게 다듬어 주는 회사."),
    ("실적 전망", "회사가 내놓거나 시장이 예상하는 다음 분기·연도 실적."),
    ("유상증자", "회사가 새 주식을 발행해 팔아 돈을 모으는 것. 주식 수가 늘어 기존 주주의 몫이 줄어든다."),
    ("전환사채", "나중에 주식으로 바꿀 수 있는 회사채. 주식으로 바뀌면 주식 수가 늘어난다."),
    ("조영제", "영상 촬영 때 몸속 조직이 잘 보이도록 넣는 약."),
    ("고대역폭메모리", "D램을 여러 층 쌓아 데이터를 빠르게 주고받게 만든 인공지능용 메모리."),
    ("양해각서", "본계약 전에 서로 뜻을 확인하는 문서. 법적 구속력은 약하다."),
    ("영업적자", "본업에서 번 돈보다 쓴 돈이 더 많은 상태."),
]


def footnotes(text):
    hit = [(k, v) for k, v in GLOSSARY if k in text]
    if not hit:
        return ""
    rows = "".join(f'<p style="margin:0 0 3px;font-size:11px;line-height:17px;color:{MUTE}">'
                   f'{i}) <b>{e(k)}</b>: {e(v)}</p>' for i, (k, v) in enumerate(hit, 1))
    return h2("용어 설명") + rows


def won(v):
    return f"{v:,.0f}원"


def kdate(iso):
    y, m, dd = iso.split("-")
    return f"{int(m)}월 {int(dd)}일"


def build(d, page, xlsx, attached=False):
    hold = load(d, "holdings")
    issues = load(d, "issues")
    meta = {m["key"]: m["value"] for m in load(d, "meta")}
    summary = [s["text"] for s in load(d, "summary")]
    market = [s["text"] for s in load(d, "market")]
    actions = load(d, "actions")
    sched = load(d, "schedule")
    # 팀 배포용 쉬운 문장(Claude 작성). 있으면 일지 문장(R·S·T) 대신 쓴다.
    pe = ROOT / "data/brief" / f"{d}_email.json"
    plain = json.loads(pe.read_text(encoding="utf-8")) if pe.exists() else {}
    summary = plain.get("summary", summary)
    market = plain.get("market", market)
    actions = plain.get("actions", actions)
    sched = plain.get("schedule", sched)
    for it in issues:
        it.update(plain.get("table", {}).get(it["종목명"], {}))

    pnl = sum(h["일손익_만원"] for h in hold)
    prev = sum(h["전일평가_만원"] for h in hold)
    ret = pnl / prev * 100 if prev else 0
    up = sum(1 for h in hold if h["등락률"] > 0)
    dn = sum(1 for h in hold if h["등락률"] < 0)
    day = meta.get("기준일", d)
    mmdd = f"{d[4:6]}/{d[6:]}"
    subject = f"[{mmdd} 장마감 브리핑] 펀드 국내주식 {man(pnl)}원({pct(ret)}) | 이슈 {len(issues)}종목"

    # KPI 타일
    def tile(label, val, color="#111827"):
        return (f'<td width="25%" style="padding:10px;border:1px solid {LINE};text-align:center;{FONT}">'
                f'<div style="font-size:11px;color:{MUTE}">{e(label)}</div>'
                f'<div style="font-size:18px;font-weight:bold;color:{color};margin-top:2px">{val}</div></td>')
    kpi = (f'<table cellpadding="0" cellspacing="0" width="100%" style="border-collapse:collapse"><tr>'
           + tile("일손익", man(pnl) + "원", col(pnl))
           + tile("수익률(전일 대비)", pct(ret), col(ret))
           + tile("상승 / 하락", f'<span style="color:{UP}">{up}</span> / <span style="color:{DN}">{dn}</span>')
           + tile("이슈 종목", f"{len(issues)}")
           + "</tr></table>")

    # 이슈 종목 표
    rows = th(["종목", "종가", "등락률", "평균 매입가 대비", "펀드 손익", "원인"],
              ["left", "right", "right", "right", "right", "left"])
    for it in issues:
        rows += "<tr>" + td(f"<b>{e(it['종목명'])}</b>") + td(f"{it['종가']:,.0f}", "right") \
            + td(pct(it["등락률"]), "right", col(it["등락률"]), True) \
            + td(pct(it["평단대비"], 1), "right", col(it["평단대비"])) \
            + td(man(it["일손익_만원"]), "right", col(it["일손익_만원"]), True) \
            + td(e(it.get("원인", "")), nowrap=False) + "</tr>\n"

    # 기여도 상·하위 5
    srt = sorted(hold, key=lambda h: h["일손익_만원"], reverse=True)
    mx = max(abs(h["일손익_만원"]) for h in hold) or 1

    def bar(h):
        w = max(2, int(abs(h["일손익_만원"]) / mx * 120))
        return (f'<div style="height:10px;width:{w}px;background:{col(h["일손익_만원"])};'
                f'display:inline-block;vertical-align:middle"></div>')
    crow = th(["많이 번 종목", "손익", "", "많이 잃은 종목", "손익", ""], ["left", "right", "left"] * 2)
    top, bot = srt[:5], srt[::-1][:5]
    for a, b in zip(top, bot):
        crow += "<tr>" + td(f"{e(a['종목명'])} <span style='color:{MUTE};font-size:11px'>{pct(a['등락률'])}</span>") \
            + td(man(a["일손익_만원"]), "right", col(a["일손익_만원"]), True) + td(bar(a)) \
            + td(f"{e(b['종목명'])} <span style='color:{MUTE};font-size:11px'>{pct(b['등락률'])}</span>") \
            + td(man(b["일손익_만원"]), "right", col(b["일손익_만원"]), True) + td(bar(b)) + "</tr>\n"

    # 종목 코멘트: 종목별 카드(헤더 + 라벨 행). Outlook 호환 위해 p·table만 사용
    def para(lines, bold_last=False):
        out = ""
        for k, ln in enumerate(lines):
            w = "font-weight:bold;" if bold_last and k == len(lines) - 1 else ""
            out += f'<p style="margin:0 0 4px 0;{LH}font-size:13px;{w}{FONT}">{ln}</p>'
        return out

    def lrow(label, inner):
        return (f'<tr><td width="92" style="{BD}background:#fafafa;padding:8px;font-size:12px;color:{MUTE};'
                f'vertical-align:top;white-space:nowrap;{FONT}">{e(label)}</td>'
                f'<td style="{BD}padding:8px 10px;vertical-align:top;{FONT}">{inner}</td></tr>')

    cards = ""
    for it in issues:
        # 메일 JSON에 cards가 있으면 거기 적힌 종목만 카드를 만든다(나머지는 이슈 표 한 줄로 충분, 본문 102KB 한도)
        if plain.get("cards") and it["종목명"] not in plain["cards"]:
            continue
        rl = [x.strip() for x in it.get("R", "").split("\n") if x.strip()]
        what, judge = rl[:-1], rl[-1:] if rl else []
        sl = []
        for x in it.get("S", "").split("\n"):
            x = x.strip()
            if not x:
                continue
            m = re.match(r"^([BMP]):\s*(.*)$", x)
            sl.append(f"<b>{m.group(1)}</b> &nbsp;{e(m.group(2))}" if m else e(x))
        t = it.get("T", "")
        chk = t[t.find("체크할 것") + 5:].lstrip(": ") if "체크할 것" in t else ""
        chks = [e(c.strip()) for c in re.split(r"(?=[①②③④⑤])", chk) if c.strip()]
        head = (f'<tr><td colspan="2" style="{BD}background:{HEAD};padding:8px 10px;{FONT}">'
                f'<span style="font-size:15px;font-weight:bold">{e(it["종목명"])}</span>'
                f'&nbsp;&nbsp;<span style="font-size:13px">{it["종가"]:,.0f}원</span>'
                f'&nbsp;&nbsp;<span style="font-size:13px;font-weight:bold;color:{col(it["등락률"])}">{pct(it["등락률"])}</span>'
                f'&nbsp;&nbsp;<span style="font-size:12px;color:{MUTE}">펀드 손익</span> '
                f'<span style="font-size:13px;font-weight:bold;color:{col(it["일손익_만원"])}">{man(it["일손익_만원"])}원</span>'
                f'&nbsp;&nbsp;<span style="font-size:12px;color:{MUTE}">평균 매입가 대비</span> '
                f'<span style="font-size:13px;color:{col(it["평단대비"])}">{pct(it["평단대비"], 1)}</span></td></tr>')
        pc = plain.get("cards", {}).get(it["종목명"])
        if pc:
            what, judge = pc.get("오늘", []), [pc["판단"]] if pc.get("판단") else []
            sl = [f"<b>{lb}</b> &nbsp;{e(pc[k])}" for k, lb in (("사업", "사업"), ("경영", "경영·공시"), ("주가", "주가 평가")) if pc.get(k)]
            chks = [e(f"{i}. {c}") for i, c in enumerate(pc.get("확인", []), 1)]
        body_rows = lrow("오늘 있었던 일", para([e(x) for x in what]))
        if judge and not plain.get("actions"):  # 메일 JSON이 있으면 판단은 대응 방안 표에만 쓴다
            body_rows += lrow("판단", para([e(x) for x in judge], bold_last=True))
        if sl:
            body_rows += lrow("근거", para(sl))
        if chks:
            body_rows += lrow("앞으로 확인할 것", para(chks))
        cards += (f'<table cellpadding="0" cellspacing="0" width="100%" border="1" bordercolor="{LINE}" '
                  f'style="border-collapse:collapse;{BD}margin:0 0 14px 0">{head}{body_rows}</table>'
                  f'<p style="margin:0;font-size:6px;line-height:6px">&nbsp;</p>')

    # 대응
    arow = th(["구분", "종목", "내용"], ["center", "center", "left"])
    for a in actions:
        arow += "<tr>" + td(f"<b>{e(a['구분'])}</b>", "center") + td(e(a["종목"]), "center") + td(e(a["내용"]), nowrap=False) + "</tr>\n"

    # 일정
    import datetime as _dt
    today = d[:4] + "-" + d[4:6] + "-" + d[6:]
    left = lambda iso: (_dt.date.fromisoformat(iso) - _dt.date.fromisoformat(today)).days
    srow = th(["날짜", "남은 기간", "종목", "내용"], ["center", "center", "center", "left"])
    for s in sched:
        srow += "<tr>" + td(e(kdate(s["날짜"])), "center") + td(f"{left(s['날짜'])}일 뒤", "center", MUTE) + td(e(s["종목"]), "center") \
            + td(e(s["일정"]), nowrap=False) + "</tr>\n"

    # 펀드 확약 해제(입력/펀드_확약_내용_정리_*.xlsx → data/lockup.json)
    price = {h["종목명"]: h.get("종가") for h in hold}
    lrows = th(["팔 수 있는 날", "남은 기간", "종목", "확약", "공모가", "오늘 종가", "공모가 대비", "해제 수량", "펀드별 수량"],
               ["center", "center", "center", "center", "right", "right", "right", "right", "left"])
    lk = lockup.upcoming(today, 60)
    for x in lk:
        cp = price.get(x["종목"]) or next((v for k, v in price.items() if x["종목"] in k), None)
        r = (cp / x["공모가"] * 100 - 100) if cp and x.get("공모가") else None
        per = "<br>".join(f"{lockup.FUND_NAME[f]} {q:,}주" for f, q in x["펀드별수량"].items())
        lrows += "<tr>" + td(e(kdate(x["해제일"])), "center") + td(f"{x['남은일수']}일 뒤", "center", MUTE) \
            + td(f"<b>{e(x['종목'])}</b>", "center") + td(e(x["기간"]), "center") \
            + td(f"{x['공모가']:,.0f}" if x.get("공모가") else "", "right") \
            + td(f"{cp:,.0f}" if cp else "", "right") \
            + td(pct(r, 1) if r is not None else "", "right", col(r) if r is not None else None, True) \
            + td(f"{x['합계']:,}주", "right") + td(per) + "</tr>\n"
    lock_html = (h2("펀드 확약 해제 일정 (앞으로 60일)") + table(lrows)) if lk else ""

    bullets = lambda xs: "".join(f'<p style="margin:2px 0;font-size:13px;line-height:21px">• {e(x)}</p>' for x in xs)
    links = "※ 투자일지 엑셀 첨부 " if attached else ""
    if page:
        links += f'<a href="{e(page)}" style="color:#2563eb">브리핑 페이지(전 종목 표·차트)</a>'
    if xlsx:
        links += (" · " if links else "") + f'<a href="{e(xlsx)}" style="color:#2563eb">투자일지 엑셀</a>'

    # 관심 종목 메모(입력/관심메모.md → email.json interest[{항목, 확인}]): 사용자가 수시로 전달한 종목·이슈의 오늘 확인 결과
    irows = th(["항목", "오늘 확인 결과"], ["center", "left"])
    for x in plain.get("interest") or []:
        irows += "<tr>" + td(f"<b>{e(x.get('항목', ''))}</b>", "center", nowrap=False) + td(e(x.get("확인", "")), nowrap=False) + "</tr>\n"
    int_html = (h2("관심 종목 메모 점검") + table(irows)) if plain.get("interest") else ""

    # 테마 점검(사용자가 준 리서치 등): email.json themes[{제목, 요약[], 표[{종목, 종가, 등락률, 1개월, 비고}]}]
    th_html = ""
    for t in plain.get("themes") or []:
        trows = th(["종목", "오늘 종가", "등락률", "1개월 수익률", "비고"], ["center", "right", "right", "right", "left"])
        for x in t.get("표") or []:
            r, m = x.get("등락률"), x.get("1개월")
            trows += ("<tr>" + td(f"<b>{e(x.get('종목', ''))}</b>", "center")
                      + td(won(x["종가"]) if x.get("종가") is not None else "−", "right")
                      + td(pct(r) if r is not None else "−", "right", col(r) if r is not None else None)
                      + td(pct(m, 1) if m is not None else "−", "right", col(m) if m is not None else None)
                      + td(e(x.get("비고", "")), nowrap=False) + "</tr>\n")
        th_html += h2(t.get("제목", "테마 점검")) + bullets(t.get("요약") or []) + (table(trows) if t.get("표") else "")

    # House View: 모닝브리핑·투자운용본부 회의 자료를 근거로 쓴 결론 및 제언 (메일 맨 끝)
    hv = plain.get("house_view") or {}
    hv_html = ""
    if hv:
        def block(title, xs, bold=False):
            if not xs:
                return ""
            w = "font-weight:bold;" if bold else ""
            items = "".join(f'<p style="margin:0 0 5px;font-size:13px;line-height:21px;{w}{FONT}">• {e(x)}</p>' for x in xs)
            return (f'<tr><td width="92" valign="top" bgcolor="#fafafa" style="{BD}padding:8px;font-size:12px;color:{MUTE};'
                    f'white-space:nowrap;{FONT}">{e(title)}</td><td valign="top" style="{BD}padding:8px 10px">{items}</td></tr>')
        src = hv.get("근거", "")
        hv_html = (h2("에이치스톤자산운용 House View")
                   + f'<table cellpadding="0" cellspacing="0" width="100%" border="1" bordercolor="{LINE}" style="border-collapse:collapse;{BD}">'
                   + block("시장 상황", hv.get("시장", [])) + block("우리의 전략", hv.get("전략", []))
                   + block("우리의 행동", hv.get("행동", hv.get("결론", [])), bold=True) + "</table>"
                   + (f'<p style="margin:4px 0 0;font-size:11px;color:{MUTE};{FONT}">근거: {e(src)}</p>' if src else ""))
    # 마무리 명언: email.json quote{말, 출처} (입력/멍거명언.md에서 매일 다른 문장을 고른다)
    q = plain.get("quote") or {}
    q_html = ""
    if q.get("말"):
        q_html = (f'<table cellpadding="0" cellspacing="0" width="100%" style="margin-top:18px;border-collapse:collapse">'
                  f'<tr><td style="border-left:3px solid #9ca3af;padding:8px 14px;background:#f9fafb;{FONT}">'
                  f'<div style="font-size:14px;line-height:23px;color:#111827">“{e(q["말"])}”</div>'
                  f'<div style="margin-top:4px;font-size:12px;color:{MUTE}">— 찰리 멍거{(" · " + e(q["출처"])) if q.get("출처") else ""}</div>'
                  f'</td></tr></table>')
    GLOSS_SRC = re.sub(r"<[^>]+>", "", cards + rows + arow + srow + lrows + " ".join(summary + market))
    body = f"""<!DOCTYPE html><html><body style="margin:0;padding:0;background:#ffffff">
<table cellpadding="0" cellspacing="0" width="100%" style="max-width:860px;{FONT}color:#111827"><tr><td style="padding:16px">
<div style="font-size:12px;color:{MUTE}">{e(day)}</div>
<div style="font-size:20px;font-weight:bold;margin:4px 0 12px">{mmdd} 장마감 브리핑</div>
{kpi}
<table cellpadding="0" cellspacing="0" width="100%" border="1" bordercolor="{LINE}" style="border-collapse:collapse;margin-top:12px"><tr><td bgcolor="#f9fafb" style="border:1px solid {LINE};padding:10px 14px;font-size:13px;line-height:21px">
<b>지수</b> {e(plain.get('index', meta.get('지수','')))} &nbsp;|&nbsp; <b>수급</b> {e(plain.get('flow', meta.get('수급','')))}
{bullets(summary)}</td></tr></table>
{h2('이슈 종목')}{table(rows)}
{h2('오늘 손익에 많이 기여한 종목 (상위·하위 5개)')}{table(crow)}
{h2('종목 코멘트')}{cards}
{h2('대응 방안')}{table(arow)}
{(h2('시장') + bullets(market)) if market else ''}
{lock_html}
{int_html}
{th_html}
{h2('다가오는 시장 일정')}{table(srow)}
{hv_html}
{q_html}
<div style="margin-top:18px;font-size:13px">{links}</div>
<div style="margin-top:12px;font-size:11px;color:{MUTE}">종가는 한국거래소 정규장 마감 가격이다(키움증권 일봉으로 검증). 펀드 손익은 보유 수량 × (오늘 종가 − 전일 종가)로 계산한다. 매매 판단은 검토 의견이며 실제 주문이 아니다.</div>
</td></tr></table></body></html>"""

    txt = [subject, ""] + [f"- {s}" for s in summary] + ["", "[이슈 종목]"]
    txt += [f"{i['종목명']} {i['종가']:,.0f} {pct(i['등락률'])} 손익 {man(i['일손익_만원'])} | {i.get('원인','')}"
            for i in issues]
    txt += ["", "[대응]"] + [f"{a['구분']} {a['종목']}: {a['내용']}" for a in actions]
    if q.get("말"):
        txt += ["", f"“{q['말']}” — 찰리 멍거"]
    txt += ["", page or "", xlsx or ""]
    return subject, body, "\n".join(txt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--page", default="")
    ap.add_argument("--xlsx", default="")
    ap.add_argument("--attached", action="store_true", help="엑셀을 첨부로 보낼 때 본문에 안내 문구를 넣는다")
    a = ap.parse_args()
    subject, body, txt = build(a.date, a.page, a.xlsx, a.attached)
    out = ROOT / "data/brief/out" / a.date
    body = re.sub(r"(</tr>|</table>|</h3>)(?!\n)", r"\1\n", body)  # 줄 단위로 읽고 넘길 수 있게(스타일은 건드리지 않는다)
    (out / "email.html").write_text(body, encoding="utf-8")
    (out / "email.txt").write_text(txt, encoding="utf-8")
    (out / "email_subject.txt").write_text(subject, encoding="utf-8")
    print(subject)


if __name__ == "__main__":
    main()
