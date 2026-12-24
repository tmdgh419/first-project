# -*- coding: utf-8 -*-
"""
매일 장 마감 후 실행: 최신 통합명세부의 국내주식 전 종목에 대해
  - KRX 종가·등락률·상장주식수·시가총액
  - DART 당일 공시 목록, 최근 분기 자본총계·누적 순이익, 직전 연도 주당배당금
  - 최신 일지에 남아 있는 종목별 K(예상순이익)·L·P 기존 값
을 모아 data/daily/YYYYMMDD.json, .csv 로 저장한다.

종료 코드: 0 정상, 2 휴장일(시세 없음), 1 오류
사용: python scripts/collect.py [--date YYYYMMDD]
"""
import argparse, csv, datetime as dt, glob, io, json, os, re, sys, time, zipfile
import xml.etree.ElementTree as ET

import openpyxl
import requests
from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, ".env"))
DART_KEY = os.getenv("DART_API_KEY", "").strip()
KRX_KEY = os.getenv("KRX_API_KEY", "").strip()
DATA = os.path.join(ROOT, "data")
os.makedirs(os.path.join(DATA, "daily"), exist_ok=True)

LARGE_CAP_EOK = 10000     # 시총 1조 이상 = 대형주
LARGE_MOVE, SMALL_MOVE = 5.0, 8.0  # 급등락 기준(%)


def num(x):
    if x is None:
        return None
    s = str(x).replace(",", "").strip()
    if s in ("", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def latest_file(pattern):
    """파일명 끝의 6자리(YYMMDD) 또는 8자리 날짜가 가장 늦은 파일."""
    files = glob.glob(os.path.join(ROOT, pattern))
    def key(f):
        m = re.findall(r"(\d{6,8})", os.path.basename(f))
        d = m[-1] if m else "0"
        return d[-6:]
    return max(files, key=key) if files else None


# ---------------------------------------------------------------- 통합명세부
def load_holdings():
    path = latest_file("입력/통합명세부*.xlsx")
    if not path:
        alt = os.path.join(ROOT, "입력", "보유종목.json")
        if not os.path.exists(alt):
            print("입력 폴더에 통합명세부_*.xlsx 도 보유종목.json 도 없습니다.")
            sys.exit(1)
        hold = json.load(open(alt, encoding="utf-8"))
        for h in hold:
            h.update({"수량": None, "평단": None})
        print(f"통합명세부 없음 → 보유종목.json {len(hold)}종목(평단은 일지 기존 H)")
        return "보유종목.json(통합명세부 없음)", hold
    ws = openpyxl.load_workbook(path, data_only=True, read_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    hold = {}
    for i in range(3, len(rows) - 1, 2):
        a, b = rows[i], rows[i + 1]
        if not a or len(a) < 7 or a[2] != "국내주식":
            continue
        name = re.sub(r"\(주\)|㈜|주식회사", "", str(a[3])).strip()
        if name.startswith("소계"):
            continue
        isin = str(b[3]).strip() if b and b[3] else ""
        code = isin[3:9] if isin.startswith("KR") else ""
        h = hold.setdefault(code or name, {"종목명": name, "코드": code, "수량": 0, "취득액": 0})
        h["수량"] += a[4] or 0
        h["취득액"] += a[6] or 0
        # 명세부 기준일 종가·시가총액(전 거래일 KRX). 오늘 등락 계산의 기준.
        if len(a) > 23 and a[23] and not h.get("명세부종가"):
            h["명세부종가"] = a[23]
            h["명세부일자"] = str(a[0])[:10] if a[0] else None
            mc = a[-1] if isinstance(a[-1], (int, float)) else None
            if mc:
                h["명세부시총_억"] = round(mc / 1e8)
                h["명세부주식수"] = round(mc / a[23])
    for h in hold.values():
        h["평단"] = round(h["취득액"] / h["수량"]) if h["수량"] else None
    # 전량 매도 통보(입력/매도완료.json [{종목명, 코드, 매도일 YYYYMMDD}]): 명세부 날짜가 매도일 이하면 뺀다.
    sold_p = os.path.join(ROOT, "입력", "매도완료.json")
    if os.path.exists(sold_p):
        m = re.search(r"(\d{6})", os.path.basename(path))
        fdate = "20" + m.group(1) if m else "00000000"
        for s in json.load(open(sold_p, encoding="utf-8")):
            if fdate <= str(s["매도일"]):
                for k in [k for k, h in hold.items() if h["코드"] == s.get("코드") or h["종목명"] == s.get("종목명")]:
                    print(f"전량 매도 제외: {hold[k]['종목명']}({s['매도일']})")
                    del hold[k]
    print(f"통합명세부: {os.path.basename(path)} / 국내주식 {len(hold)}종목")
    return os.path.basename(path), list(hold.values())


# ---------------------------------------------------------------- KRX 시세
def krx_official(date):
    out = {}
    for svc in ("stk_bydd_trd", "ksq_bydd_trd"):
        r = requests.get(f"https://data-dbg.krx.co.kr/svc/apis/sto/{svc}",
                         params={"basDd": date}, headers={"AUTH_KEY": KRX_KEY}, timeout=30)
        r.raise_for_status()
        for x in r.json().get("OutBlock_1", []):
            out[x["ISU_CD"]] = {
                "종가": num(x.get("TDD_CLSPRC")), "전일대비": num(x.get("CMPPREVDD_PRC")),
                "등락률": num(x.get("FLUC_RT")), "시가": num(x.get("TDD_OPNPRC")),
                "고가": num(x.get("TDD_HGPRC")), "저가": num(x.get("TDD_LWPRC")),
                "거래대금": num(x.get("ACC_TRDVAL")), "상장주식수": num(x.get("LIST_SHRS")),
                "시장": x.get("MKT_NM"), "출처": "KRX OpenAPI"}
    return out


def krx_pykrx(date):
    from pykrx import stock  # 비공식: KRX 웹 구조가 바뀌면 실패할 수 있음
    cap = stock.get_market_cap(date, market="ALL")
    ohlcv = stock.get_market_ohlcv(date, market="ALL")
    out = {}
    for code in cap.index:
        c, o = cap.loc[code], ohlcv.loc[code] if code in ohlcv.index else None
        out[code] = {"종가": num(c["종가"]), "상장주식수": num(c["상장주식수"]),
                     "거래대금": num(c["거래대금"]), "출처": "pykrx"}
        if o is not None:
            out[code].update({"시가": num(o["시가"]), "고가": num(o["고가"]), "저가": num(o["저가"]),
                              "등락률": num(o["등락률"])})
    return out


def naver_snapshot(date):
    """scripts/naver_snapshot.py 가 15:31~15:39 에 저장한 KRX 종가 스냅샷."""
    path = os.path.join(DATA, "snapshot", f"{date}.json")
    if not os.path.exists(path):
        return {}
    out = {}
    for x in json.load(open(path, encoding="utf-8"))["종목"]:
        if x.get("체결일") != date:
            continue
        shares = None
        if x.get("시가총액_억_naver") and x.get("종가"):
            shares = round(x["시가총액_억_naver"] * 1e8 / x["종가"])
        out[x["코드"]] = {"종가": x["종가"], "전일대비": x["전일대비"], "등락률": x["등락률"],
                          "시가": x["시가"], "고가": x["고가"], "저가": x["저가"],
                          "상장주식수": shares, "시가총액_naver_억": x.get("시가총액_억_naver"),
                          "NXT상장": x.get("NXT상장"), "종가검증": x.get("검증"), "체결시각": x.get("체결시각"),
                          "출처": "네이버 스냅샷"}
    return out


def load_prices(date):
    for name, fn, ok in (("KRX OpenAPI", krx_official, bool(KRX_KEY)), ("네이버 스냅샷", naver_snapshot, True),
                         ("pykrx", krx_pykrx, True)):
        if not ok:
            continue
        try:
            px = fn(date)
            if px:
                print(f"시세: {name} {len(px)}종목")
                return px
        except Exception as e:
            print(f"시세 {name} 실패: {e}")
    return {}


# ---------------------------------------------------------------- DART
def dart(path, timeout=30, **params):
    params["crtfc_key"] = DART_KEY
    for i in range(4):  # DART 서버가 간헐적으로 연결을 끊는다(Connection reset)
        try:
            r = requests.get(f"https://opendart.fss.or.kr/api/{path}", params=params, timeout=timeout)
            r.raise_for_status()
            return r
        except requests.exceptions.RequestException:
            if i == 3:
                raise
            time.sleep(2 * (i + 1))


def corp_codes():
    cache = os.path.join(DATA, "corpcode.json")
    if os.path.exists(cache) and time.time() - os.path.getmtime(cache) < 7 * 86400:
        return json.load(open(cache, encoding="utf-8"))
    local = os.path.join(os.path.dirname(ROOT), "dart", "corpCode.zip")  # dart_collect.py 가 받아 둔 파일
    if os.path.exists(local) and time.time() - os.path.getmtime(local) < 7 * 86400:
        z = zipfile.ZipFile(local)
    else:  # 수 MB, 서버 전송이 느릴 때가 있어 넉넉히 기다린다
        z = zipfile.ZipFile(io.BytesIO(dart("corpCode.xml", timeout=900).content))
    root = ET.fromstring(z.read(z.namelist()[0]))
    m = {}
    for el in root.iter("list"):
        sc = (el.findtext("stock_code") or "").strip()
        if sc:
            m[sc] = el.findtext("corp_code")
    json.dump(m, open(cache, "w", encoding="utf-8"))
    return m


def disclosures(date, codes):
    """당일 접수 공시 전체에서 보유 종목만 추린다(장 마감 후 공시 포함)."""
    out, page = {}, 1
    while True:
        j = dart("list.json", bgn_de=date, end_de=date, page_no=page, page_count=100).json()
        if j.get("status") != "000":
            break
        for x in j.get("list", []):
            if x.get("stock_code") in codes:
                out.setdefault(x["stock_code"], []).append({
                    "공시명": x["report_nm"].strip(), "제출인": x.get("flr_nm"),
                    "비고": x.get("rm"),
                    "링크": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={x['rcept_no']}"})
        if page >= int(j.get("total_page", 1)):
            break
        page += 1
    return out


REPORT_NM = {"11013": "1Q", "11012": "2Q(반기)", "11014": "3Q", "11011": "4Q(사업)"}


def financials(corp, today, cache):
    """최근 분기 자본총계·누적 순이익(연결 우선, 없으면 별도)."""
    y = today.year
    for year, rc in ((y, "11014"), (y, "11012"), (y, "11013"), (y - 1, "11011"), (y - 1, "11014")):
        k = f"{corp}_{year}_{rc}"
        if k in cache:
            if cache[k]:
                return cache[k]
            continue
        j = dart("fnlttSinglAcnt.json", corp_code=corp, bsns_year=year, reprt_code=rc).json()
        res = None
        if j.get("status") == "000":
            items = j.get("list", [])
            for fs in ("CFS", "OFS"):
                eq = next((i for i in items if i.get("fs_div") == fs and i["account_nm"] == "자본총계"), None)
                ni = next((i for i in items if i.get("fs_div") == fs and i["account_nm"].startswith("당기순이익")), None)
                if eq:
                    res = {"자본총계_억": round(num(eq["thstrm_amount"]) / 1e8) if num(eq["thstrm_amount"]) is not None else None,
                           "누적순이익_억": round(num(ni.get("thstrm_add_amount") or ni["thstrm_amount"]) / 1e8) if ni and num(ni.get("thstrm_add_amount") or ni["thstrm_amount"]) is not None else None,
                           "재무기준": f"{year} {REPORT_NM[rc]} {'연결' if fs == 'CFS' else '별도'}"}
                    break
        cache[k] = res
        time.sleep(0.2)
        if res:
            return res
    return {}


def dividend(corp, today, cache):
    k = f"div_{corp}_{today.year - 1}"
    if k not in cache:
        j = dart("alotMatter.json", corp_code=corp, bsns_year=today.year - 1, reprt_code="11011").json()
        v = None
        if j.get("status") == "000":
            for i in j.get("list", []):
                if "주당 현금배당금" in i.get("se", "") and i.get("stock_knd", "보통주") in ("보통주", None, ""):
                    v = num(i.get("thstrm"))
                    break
        cache[k] = v
        time.sleep(0.2)
    return cache[k]


# ---------------------------------------------------------------- 기존 일지 값
def journal_last_values():
    path = latest_file("일지/관심종목_일일투자일지_*.xlsx")
    if not path:
        return None, {}
    ws = openpyxl.load_workbook(path, read_only=True)["일일 투자일지"]
    last = {}
    for r in ws.iter_rows(min_row=6, values_only=True):
        if r[2] is None or r[3] is None:
            continue
        last[str(r[3]).strip()] = {"기존H": r[7], "기존K": r[10], "기존L": r[11], "기존P": r[15],
                                   "최근기록일": str(r[2])[:10]}
    return os.path.basename(path), last


def consensus():
    path = latest_file("입력/컨센서스*.xlsx")
    if not path:
        return {}
    ws = openpyxl.load_workbook(path, data_only=True, read_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    hdr = [str(h).strip() if h else "" for h in rows[0]]
    ci = next(i for i, h in enumerate(hdr) if "코드" in h)
    ki = next(i for i, h in enumerate(hdr) if "순이익" in h)
    out = {}
    for r in rows[1:]:
        if r[ci] is None:
            continue
        code = str(r[ci]).strip().replace("A", "", 1) if str(r[ci]).startswith("A") else str(r[ci]).strip()
        out[code.zfill(6)] = num(r[ki])
    print(f"컨센서스: {os.path.basename(path)} {len(out)}종목")
    return out


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().strftime("%Y%m%d"))
    a = ap.parse_args()
    date = a.date
    today = dt.datetime.strptime(date, "%Y%m%d").date()

    src, holds = load_holdings()
    px = load_prices(date)
    if not px:
        # 휴장 판정은 naver_snapshot.py(전 종목 체결일 ≠ 오늘)가 한다. 여기서 빈 시세는 수집 실패다.
        print("시세 수집 실패: KRX 키 없음/실패, 스냅샷 없음, pykrx 실패. 휴장으로 처리하지 않는다.")
        sys.exit(1)

    jfile, last = journal_last_values()
    cons = consensus()
    codes = {h["코드"] for h in holds if h["코드"]}
    disc, fin_cache, corp = {}, {}, {}
    cache_path = os.path.join(DATA, "fin_cache.json")
    if DART_KEY:
        try:
            corp = corp_codes()
            disc = disclosures(date, codes)
            if os.path.exists(cache_path):
                fin_cache = json.load(open(cache_path, encoding="utf-8"))
        except Exception as e:
            print(f"DART 실패: {e}")
    else:
        print("DART_API_KEY 없음 → 공시·재무 생략")

    out, stale = [], []
    for h in holds:
        p = px.get(h["코드"], {})
        row = {**h, **p}
        if h.get("명세부주식수"):  # KRX 시총÷종가로 역산한 명세부 주식수를 우선한다
            row["상장주식수"] = h["명세부주식수"]
        row.pop("취득액", None)
        if p.get("종가") and row.get("상장주식수"):
            row["시가총액_억"] = round(p["종가"] * row["상장주식수"] / 1e8)
        # 통합명세부가 전 거래일 것이 아니면(파일 미갱신) 스냅샷 전일종가를 기준으로 쓴다.
        if p.get("종가") is not None and p.get("전일대비") is not None:
            prev = p["종가"] - p["전일대비"]
            if h.get("명세부종가") and abs(h["명세부종가"] - prev) > 0.5:
                row["명세부원종가"] = h["명세부종가"]
                row["명세부종가"] = h["명세부종가"] = prev
                row["기준종가출처"] = "스냅샷 전일종가(통합명세부 미갱신)"
                stale.append(h["종목명"])
        if p.get("종가") and h.get("명세부종가"):
            row["명세부대비"] = round(p["종가"] / h["명세부종가"] - 1, 4)
        if p.get("종가") and h["평단"]:
            row["평단대비"] = round(p["종가"] / h["평단"] - 1, 4)
        cc = corp.get(h["코드"])
        if DART_KEY and cc:
            try:
                row.update(financials(cc, today, fin_cache))
                row["주당배당금"] = dividend(cc, today, fin_cache)
            except Exception as e:
                row["재무오류"] = str(e)
        row["당일공시"] = disc.get(h["코드"], [])
        row.update(last.get(h["종목명"], {}))
        if row.get("평단") is None and isinstance(row.get("기존H"), (int, float)):
            row["평단"] = row["기존H"]
            row["평단출처"] = "일지 기존 H"
            if p.get("종가"):
                row["평단대비"] = round(p["종가"] / row["평단"] - 1, 4)
        if h["코드"] in cons:
            row["컨센서스K"] = cons[h["코드"]]
        # 이슈 후보 표시(최종 판단은 Claude가 기사·리포트 확인 후)
        reasons = []
        mv = p.get("등락률")
        big = (row.get("시가총액_억") or 0) >= LARGE_CAP_EOK
        if mv is not None and abs(mv) >= (LARGE_MOVE if big else SMALL_MOVE):
            reasons.append(f"급등락 {mv:+.2f}% ({'대형' if big else '중소형'})")
        if row["당일공시"]:
            reasons.append(f"공시 {len(row['당일공시'])}건")
        if not p:
            reasons.append("시세 없음(거래정지·코드 확인)")
        row["이슈후보"] = " / ".join(reasons)
        out.append(row)

    if DART_KEY:
        json.dump(fin_cache, open(cache_path, "w", encoding="utf-8"), ensure_ascii=False)

    meta = {"날짜": date, "통합명세부": src, "기준일지": jfile, "종목수": len(out)}
    if stale:
        meta["기준종가"] = f"통합명세부 종가가 전일종가와 다름 → {len(stale)}종목 스냅샷 전일종가 사용(명세부 미갱신 또는 권리락)"
        print(meta["기준종가"])
    base = os.path.join(DATA, "daily", date)
    json.dump({"meta": meta, "종목": out}, open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    cols = ["종목명", "코드", "평단", "평단출처", "종가검증", "명세부종가", "명세부대비", "종가", "전일대비", "등락률", "평단대비", "시가총액_억", "상장주식수",
            "자본총계_억", "누적순이익_억", "재무기준", "주당배당금", "컨센서스K", "기존K", "기존L", "기존P", "이슈후보"]
    with open(base + ".csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(out)
    n = sum(1 for r in out if r["이슈후보"])
    print(f"저장: data/daily/{date}.json / 이슈 후보 {n}종목")


if __name__ == "__main__":
    main()
