# -*- coding: utf-8 -*-
"""
펀드 확약(의무보유확약) 자료 → data/lockup.json

입력: 입력/펀드_확약_내용_정리_*.xlsx 의 '확약 종목 정보' 시트(파일명 날짜가 가장 늦은 파일)
  열: 종목코드 | 종목코드 | 종목명 | 상장일 | 매도가능일 | 확약여부 | 공모가 | 공모주1호 | 공모주3호 | 코벤 | 하이일드
  한 종목에 펀드별로 기간이 다르면 매도가능일·확약여부 칸이 여러 줄이다.
    예) "2026-11-04 (코벤,하이일드)\n2027-01-20 (공모주)" / "15일: 코벤,하이일드\n3개월: 공모주"
  '공모주'는 공모주1호·공모주3호 두 펀드를 뜻한다.
출력: 펀드 묶음 하나당 한 건. {종목, 상장일, 기간, 해제일, 공모가, 펀드별수량{}, 합계}
사용: python scripts/lockup.py
"""
import datetime as dt, glob, json, os, re

import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUNDS = ["공모주1호", "공모주3호", "코벤", "하이일드"]
FUND_NAME = {"공모주1호": "공모주 1호", "공모주3호": "공모주 3호", "코벤": "코스닥벤처", "하이일드": "하이일드"}
ALIAS = {"공모주": ["공모주1호", "공모주3호"], "코벤": ["코벤"], "하이일드": ["하이일드"]}


def latest():
    fs = glob.glob(os.path.join(ROOT, "입력", "펀드_확약_내용_정리_*.xlsx"))
    return max(fs, key=lambda f: re.findall(r"(\d{6})", os.path.basename(f))[-1]) if fs else None


def ymd(v):
    if isinstance(v, dt.datetime):
        return v.date().isoformat()
    s = str(v or "").strip()
    m = re.match(r"^(\d{2})(\d{2})(\d{2})$", s)
    if m:
        return f"20{m[1]}-{m[2]}-{m[3]}"
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    return m.group(0) if m else None


def funds_of(text):
    out = []
    for t in re.split(r"[,\s·]+", text):
        out += ALIAS.get(t.strip(), [])
    return out


def parse(path):
    ws = openpyxl.load_workbook(path, data_only=True)["확약 종목 정보"]
    items = []
    for r in ws.iter_rows(min_row=3, values_only=True):
        name = str(r[2] or "").strip()
        if not name or name == "종목명":
            continue
        clean = re.sub(r"\(.*?\)", "", name).strip()
        qty = {f: int(r[7 + i]) if isinstance(r[7 + i], (int, float)) else 0 for i, f in enumerate(FUNDS)}
        listed, sell, kind = ymd(r[3]), r[4], str(r[5] or "").strip()
        if isinstance(sell, str) and "\n" in sell or (isinstance(sell, str) and "(" in sell):
            # 펀드 묶음별로 기간이 다르다
            periods = {}
            for ln in str(kind).split("\n"):
                if ":" in ln:
                    p, fs = ln.split(":", 1)
                    for f in funds_of(fs):
                        periods[f] = p.strip()
            for ln in sell.split("\n"):
                m = re.match(r"\s*(\d{4}-\d{2}-\d{2})\s*\((.*?)\)", ln)
                if not m:
                    continue
                fs = [f for f in funds_of(m[2]) if qty.get(f)]
                if not fs:
                    continue
                items.append({"종목": clean, "원표기": name, "상장일": listed, "기간": periods.get(fs[0], ""),
                              "해제일": m[1], "공모가": r[6], "펀드별수량": {f: qty[f] for f in fs},
                              "합계": sum(qty[f] for f in fs)})
        else:
            fs = [f for f in FUNDS if qty[f]]
            items.append({"종목": clean, "원표기": name, "상장일": listed, "기간": kind, "해제일": ymd(sell),
                          "공모가": r[6], "펀드별수량": {f: qty[f] for f in fs}, "합계": sum(qty.values())})
    return [x for x in items if x["해제일"]]


def upcoming(today, days=60, path=os.path.join(ROOT, "data", "lockup.json")):
    """today(YYYY-MM-DD) 이후 days 일 안에 풀리는 확약."""
    if not os.path.exists(path):
        return []
    t = dt.date.fromisoformat(today)
    out = []
    for x in json.load(open(path, encoding="utf-8"))["확약"]:
        d = dt.date.fromisoformat(x["해제일"])
        if t < d <= t + dt.timedelta(days=days):
            out.append({**x, "남은일수": (d - t).days})
    return sorted(out, key=lambda x: x["해제일"])


if __name__ == "__main__":
    p = latest()
    if not p:
        raise SystemExit("입력/펀드_확약_내용_정리_*.xlsx 가 없습니다.")
    items = parse(p)
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    json.dump({"원본": os.path.basename(p), "확약": items},
              open(os.path.join(ROOT, "data", "lockup.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{os.path.basename(p)}: 확약 {len(items)}건")
