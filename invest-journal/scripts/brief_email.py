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
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UP, DN, MUTE, LINE, HEAD = "#d23c3c", "#2f6fd6", "#6b7280", "#c8ccd2", "#eef0f3"
BD = f"border:1px solid {LINE};"
LH = "line-height:20px;mso-line-height-rule:exactly;"
FONT = "font-family:'Malgun Gothic','Apple SD Gothic Neo',Arial,sans-serif;"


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
        f'font-size:12px;color:#374151;text-align:{a};white-space:nowrap">{e(c)}</th>'
        for c, a in zip(cells, aligns)) + "</tr>"


def td(v, align="left", color=None, bold=False, nowrap=True):
    st = f"padding:6px 8px;{BD}{LH}font-size:13px;text-align:{align};vertical-align:top;"
    if color:
        st += f"color:{color};"
    if bold:
        st += "font-weight:bold;"
    if nowrap:
        st += "white-space:nowrap;"
    return f'<td style="{st}">{v}</td>'


def table(rows_html):
    return (f'<table cellpadding="0" cellspacing="0" width="100%" '
            f'border="1" bordercolor="{LINE}" style="border-collapse:collapse;{BD}{FONT}">{rows_html}</table>')


def h2(t):
    return (f'<h3 style="{FONT}font-size:15px;margin:22px 0 8px;padding-left:8px;'
            f'border-left:4px solid #111827;color:#111827">{e(t)}</h3>')


def build(d, page, xlsx, attached=False):
    hold = load(d, "holdings")
    issues = load(d, "issues")
    meta = {m["key"]: m["value"] for m in load(d, "meta")}
    summary = [s["text"] for s in load(d, "summary")]
    market = [s["text"] for s in load(d, "market")]
    actions = load(d, "actions")
    sched = load(d, "schedule")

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
           + tile("수익률(명세부 대비)", pct(ret), col(ret))
           + tile("상승 / 하락", f'<span style="color:{UP}">{up}</span> / <span style="color:{DN}">{dn}</span>')
           + tile("이슈 종목", f"{len(issues)}")
           + "</tr></table>")

    # 이슈 종목 표
    rows = th(["종목", "종가", "등락률", "평단대비", "펀드손익", "원인", "판단"],
              ["left", "right", "right", "right", "right", "left", "left"])
    for it in issues:
        rows += "<tr>" + td(f"<b>{e(it['종목명'])}</b>") + td(f"{it['종가']:,.0f}", "right") \
            + td(pct(it["등락률"]), "right", col(it["등락률"]), True) \
            + td(pct(it["평단대비"], 1), "right", col(it["평단대비"])) \
            + td(man(it["일손익_만원"]), "right", col(it["일손익_만원"]), True) \
            + td(e(it.get("원인", "")), nowrap=False) + td(e(it.get("판단", "")), nowrap=False) + "</tr>"

    # 기여도 상·하위 5
    srt = sorted(hold, key=lambda h: h["일손익_만원"], reverse=True)
    mx = max(abs(h["일손익_만원"]) for h in hold) or 1

    def bar(h):
        w = max(2, int(abs(h["일손익_만원"]) / mx * 120))
        return (f'<div style="height:10px;width:{w}px;background:{col(h["일손익_만원"])};'
                f'display:inline-block;vertical-align:middle"></div>')
    crow = th(["상위 기여", "손익", "", "하위 기여", "손익", ""], ["left", "right", "left"] * 2)
    top, bot = srt[:5], srt[::-1][:5]
    for a, b in zip(top, bot):
        crow += "<tr>" + td(f"{e(a['종목명'])} <span style='color:{MUTE};font-size:11px'>{pct(a['등락률'])}</span>") \
            + td(man(a["일손익_만원"]), "right", col(a["일손익_만원"]), True) + td(bar(a)) \
            + td(f"{e(b['종목명'])} <span style='color:{MUTE};font-size:11px'>{pct(b['등락률'])}</span>") \
            + td(man(b["일손익_만원"]), "right", col(b["일손익_만원"]), True) + td(bar(b)) + "</tr>"

    # 종목 코멘트: 종목별 카드(헤더 + 라벨 행). Outlook 호환 위해 p·table만 사용
    def para(lines, bold_last=False):
        out = ""
        for k, ln in enumerate(lines):
            w = "font-weight:bold;" if bold_last and k == len(lines) - 1 else ""
            out += f'<p style="margin:0 0 4px 0;{LH}font-size:13px;{w}{FONT}">{ln}</p>'
        return out

    def lrow(label, inner):
        return (f'<tr><td width="70" style="{BD}background:#fafafa;padding:8px;font-size:12px;color:{MUTE};'
                f'vertical-align:top;white-space:nowrap;{FONT}">{e(label)}</td>'
                f'<td style="{BD}padding:8px 10px;vertical-align:top;{FONT}">{inner}</td></tr>')

    cards = ""
    for it in issues:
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
                f'&nbsp;&nbsp;<span style="font-size:12px;color:{MUTE}">펀드손익</span> '
                f'<span style="font-size:13px;font-weight:bold;color:{col(it["일손익_만원"])}">{man(it["일손익_만원"])}원</span>'
                f'&nbsp;&nbsp;<span style="font-size:12px;color:{MUTE}">평단대비</span> '
                f'<span style="font-size:13px;color:{col(it["평단대비"])}">{pct(it["평단대비"], 1)}</span></td></tr>')
        body_rows = lrow("무슨 일", para([e(x) for x in what]))
        if judge:
            body_rows += lrow("판단", para([e(x) for x in judge], bold_last=True))
        if sl:
            body_rows += lrow("B · M · P", para(sl))
        if chks:
            body_rows += lrow("체크", para(chks))
        cards += (f'<table cellpadding="0" cellspacing="0" width="100%" border="1" bordercolor="{LINE}" '
                  f'style="border-collapse:collapse;{BD}margin:0 0 14px 0">{head}{body_rows}</table>'
                  f'<p style="margin:0;font-size:6px;line-height:6px">&nbsp;</p>')

    # 대응
    arow = th(["구분", "종목", "내용"], ["left", "left", "left"])
    for a in actions:
        arow += "<tr>" + td(f"<b>{e(a['구분'])}</b>") + td(e(a["종목"])) + td(e(a["내용"]), nowrap=False) + "</tr>"

    # 일정
    srow = th(["날짜", "D", "종목", "일정"], ["left", "left", "left", "left"])
    for s in sched:
        srow += "<tr>" + td(e(s["날짜"][5:])) + td(e(s["D"]), color=MUTE) + td(e(s["종목"])) \
            + td(e(s["일정"]), nowrap=False) + "</tr>"

    bullets = lambda xs: "".join(f'<p style="margin:2px 0;font-size:13px;line-height:21px">• {e(x)}</p>' for x in xs)
    links = "투자일지 엑셀은 첨부파일로 보낸다. " if attached else ""
    if page:
        links += f'<a href="{e(page)}" style="color:#2563eb">브리핑 페이지(전 종목 표·차트)</a>'
    if xlsx:
        links += (" · " if links else "") + f'<a href="{e(xlsx)}" style="color:#2563eb">투자일지 엑셀</a>'

    body = f"""<!DOCTYPE html><html><body style="margin:0;padding:0;background:#ffffff">
<table cellpadding="0" cellspacing="0" width="100%" style="max-width:860px;{FONT}color:#111827"><tr><td style="padding:16px">
<div style="font-size:12px;color:{MUTE}">{e(day)} · 기준 {e(meta.get('통합명세부',''))} 종가</div>
<div style="font-size:20px;font-weight:bold;margin:4px 0 12px">{mmdd} 장마감 브리핑</div>
{kpi}
<table cellpadding="0" cellspacing="0" width="100%" border="1" bordercolor="{LINE}" style="border-collapse:collapse;margin-top:12px"><tr><td bgcolor="#f9fafb" style="border:1px solid {LINE};padding:10px 14px;font-size:13px;line-height:21px">
<b>지수</b> {e(meta.get('지수',''))} &nbsp;|&nbsp; <b>수급</b> {e(meta.get('수급',''))}
{bullets(summary)}</td></tr></table>
{h2('이슈 종목')}{table(rows)}
{h2('손익 기여 상·하위 5')}{table(crow)}
{h2('종목 코멘트')}{cards}
{h2('대응 방안')}{table(arow)}
{h2('시장')}{bullets(market)}
{h2('다가오는 일정')}{table(srow)}
<div style="margin-top:18px;font-size:13px">{links}</div>
<div style="margin-top:12px;font-size:11px;color:{MUTE}">종가: KRX 종가(키움 일봉 검증). 손익: 수량×(종가−통합명세부 종가). 매매 판단은 검토 의견이며 실제 주문이 아니다.</div>
</td></tr></table></body></html>"""

    txt = [subject, ""] + [f"- {s}" for s in summary] + ["", "[이슈 종목]"]
    txt += [f"{i['종목명']} {i['종가']:,.0f} {pct(i['등락률'])} 손익 {man(i['일손익_만원'])} | {i.get('원인','')} → {i.get('판단','')}"
            for i in issues]
    txt += ["", "[대응]"] + [f"{a['구분']} {a['종목']}: {a['내용']}" for a in actions]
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
    (out / "email.html").write_text(body, encoding="utf-8")
    (out / "email.txt").write_text(txt, encoding="utf-8")
    (out / "email_subject.txt").write_text(subject, encoding="utf-8")
    print(subject)


if __name__ == "__main__":
    main()
