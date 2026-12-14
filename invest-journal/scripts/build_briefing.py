# -*- coding: utf-8 -*-
"""
장마감 브리핑 페이지용 데이터 파일을 만든다.

입력
  data/daily/YYYYMMDD.json  collect.py 결과(종가·명세부 종가·수량·평단)
  data/rows/YYYYMMDD.json   일지 행(R·S·T)
  data/brief/YYYYMMDD.json  Claude가 쓴 서술: headline, lines[], market[], actions[], schedule[], judge{종목: {원인, 판단}}, memo{종목: 메모}
출력 data/brief/out/YYYYMMDD/*.json (페이지의 데이터셋 하나당 파일 하나)
사용: python scripts/build_briefing.py --date YYYYMMDD
"""
import argparse, datetime as dt, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(p):
    return json.load(open(os.path.join(ROOT, p), encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    a = ap.parse_args()
    d = a.date
    daily = load(f"data/daily/{d}.json")
    rows = load(f"data/rows/{d}.json") if os.path.exists(os.path.join(ROOT, f"data/rows/{d}.json")) else []
    brief = load(f"data/brief/{d}.json")
    issue_names = {r["D"] for r in rows}

    hold = []
    for s in daily["종목"]:
        q = s.get("수량") or 0
        close, base = s.get("종가"), s.get("명세부종가")
        pnl = q * (close - base) / 1e4 if (close and base) else 0
        prev = q * base / 1e4 if base else 0
        hold.append({
            "종목명": s["종목명"], "코드": s["코드"], "수량": q,
            "명세부종가": base, "종가": close if close is not None else "",
            "명세부대비": s.get("명세부대비") if s.get("명세부대비") is not None else "",
            "등락률": round(s["명세부대비"] * 100, 2) if s.get("명세부대비") is not None else "",
            "평단": s.get("평단") or "",
            "평단대비": round(s["평단대비"] * 100, 1) if s.get("평단대비") is not None else "",
            "일손익_만원": round(pnl, 1), "전일평가_만원": round(prev, 1),
            "이슈": "Y" if s["종목명"] in issue_names else "N",
            "메모": brief.get("memo", {}).get(s["종목명"], s.get("이슈후보", "")),
        })
    tot = sum(h["전일평가_만원"] for h in hold) or 1
    for h in hold:
        h["비중"] = round(h["전일평가_만원"] / tot * 100, 2)

    by = {h["종목명"]: h for h in hold}
    issues = []
    for r in rows:
        h = by.get(r["D"], {})
        j = brief.get("judge", {}).get(r["D"], {})
        issues.append({
            "종목명": r["D"], "코드": str(r["E"]), "행동구분": r["F"],
            "종가": h.get("종가", r.get("I")), "등락률": h.get("등락률", ""), "평단대비": h.get("평단대비", ""),
            "일손익_만원": h.get("일손익_만원", ""), "원인": j.get("원인", ""), "판단": j.get("판단", ""),
            "R": r.get("R", ""), "S": r.get("S", ""), "T": r.get("T", ""),
        })

    dd = dt.datetime.strptime(d, "%Y%m%d")
    meta = [{"key": "기준일", "value": f"{dd:%Y-%m-%d} ({'월화수목금토일'[dd.weekday()]})"},
            {"key": "지수", "value": brief.get("index", "")},
            {"key": "수급", "value": brief.get("flow", "")},
            {"key": "통합명세부", "value": daily["meta"].get("통합명세부", "")}]
    summary = [{"text": brief["headline"]}] + [{"text": t} for t in brief.get("lines", [])]
    out = {
        "holdings": hold, "issues": issues, "meta": meta, "summary": summary,
        "market": [{"text": t} for t in brief.get("market", [])],
        "actions": brief.get("actions", []), "schedule": brief.get("schedule", []),
    }
    od = os.path.join(ROOT, "data", "brief", "out", d)
    os.makedirs(od, exist_ok=True)
    for k, v in out.items():
        json.dump(v, open(os.path.join(od, f"{k}.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"저장: {od} / 보유 {len(hold)} · 이슈 {len(issues)} · 일손익 {sum(h['일손익_만원'] for h in hold):,.0f}만원")


if __name__ == "__main__":
    main()
