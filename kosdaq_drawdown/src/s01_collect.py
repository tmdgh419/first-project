"""1단계: 원자료를 수집해 data/raw/ 에 저장한다.

이 스크립트는 run_all.py 에 넣지 않는다. 원자료를 다시 받으면 결과가 달라질 수 있기 때문이다.
이미 저장된 원자료 파일은 덮어쓰지 않는다(같은 이름의 파일이 있으면 해당 수집을 건너뛴다).

사용법:
    python src/s01_collect.py naver_kosdaq      # 코스닥 지수 일별 시세(네이버 증권)
    python src/s01_collect.py naver_investor    # 코스닥 투자자별 순매수(네이버 증권, 억원)
    python src/s01_collect.py ecos_codes        # ECOS 통계표·항목 코드 조회
    python src/s01_collect.py ecos_data         # ECOS 금리·환율 일별 자료
    python src/s01_collect.py krx               # pykrx(VKOSPI, 코스닥 거래대금). KRX_ID/KRX_PW 필요
"""
import json
import os
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402

HEADERS = {"User-Agent": "Mozilla/5.0 (research data client)"}
TODAY = date.today().isoformat()


def load_env():
    """.env 파일의 키=값을 환경변수로 읽는다. 키 값은 화면에 출력하지 않는다."""
    env = C.ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def save_once(df: pd.DataFrame, path: Path):
    """원자료를 한 번만 저장한다. 이미 있으면 저장하지 않는다."""
    if path.exists():
        print(f"[건너뜀] 이미 있는 원자료: {path.name}")
        return False
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"[저장] {path.name} ({len(df)}행)")
    return True


# ---------------------------------------------------------------------------
# 네이버 증권: 코스닥 지수 일별 시세
# ---------------------------------------------------------------------------
def naver_kosdaq():
    out = C.RAW / "naver_kosdaq_daily.csv"
    if out.exists():
        print(f"[건너뜀] {out.name}")
        return
    rows, page = [], 1
    while True:
        url = f"https://m.stock.naver.com/api/index/KOSDAQ/price?pageSize=60&page={page}"
        data = requests.get(url, headers=HEADERS, timeout=30).json()
        if not data:
            break
        rows.extend(data)
        if data[-1]["localTradedAt"] < C.RAW_START:
            break
        page += 1
        time.sleep(0.2)
    df = pd.DataFrame(rows)[["localTradedAt", "openPrice", "highPrice", "lowPrice", "closePrice"]]
    df.columns = ["date", "open", "high", "low", "close"]
    for c in ["open", "high", "low", "close"]:
        df[c] = df[c].str.replace(",", "").astype(float)
    df = df[(df["date"] >= C.RAW_START) & (df["date"] <= C.RAW_END)]
    df = df.drop_duplicates("date").sort_values("date")
    save_once(df, out)


# ---------------------------------------------------------------------------
# 네이버 증권: 코스닥 투자자별 순매수(억원), 거래일마다 1회 호출
# ---------------------------------------------------------------------------
def naver_investor():
    out = C.RAW / "naver_kosdaq_investor_netbuy.csv"
    part = C.RAW / "_partial_naver_investor.csv"   # 중단 후 이어받기용 임시 파일
    if out.exists():
        print(f"[건너뜀] {out.name}")
        return
    days = pd.read_csv(C.RAW / "naver_kosdaq_daily.csv")["date"].tolist()
    done = set(pd.read_csv(part)["date"]) if part.exists() else set()
    with open(part, "a", encoding="utf-8") as f:
        if not done:
            f.write("date,individual,foreign,institution\n")
        for i, d in enumerate(days):
            if d in done:
                continue
            biz = d.replace("-", "")
            url = f"https://m.stock.naver.com/api/index/KOSDAQ/trend?bizdate={biz}"
            for attempt in range(5):
                try:
                    j = requests.get(url, headers=HEADERS, timeout=20).json()
                    break
                except Exception:
                    time.sleep(2 * (attempt + 1))
            else:
                raise RuntimeError(f"수집 실패: {d}")
            if j.get("bizdate") != biz:
                # 응답 날짜가 요청 날짜와 다르면 결측으로 남긴다
                f.write(f"{d},,,\n")
            else:
                val = lambda k: j[k].replace(",", "").replace("+", "")
                f.write(f"{d},{val('personalValue')},{val('foreignValue')},{val('institutionalValue')}\n")
            if i % 200 == 0:
                f.flush()
                print(d)
            time.sleep(0.12)
    df = pd.read_csv(part).drop_duplicates("date").sort_values("date")
    if save_once(df, out):
        part.unlink()


# ---------------------------------------------------------------------------
# 한국은행 ECOS
# ---------------------------------------------------------------------------
ECOS = "https://ecos.bok.or.kr/api"


def ecos_get(service, *args, start=1, end=1000):
    key = os.environ["ECOS_API_KEY"]
    url = f"{ECOS}/{service}/{key}/json/kr/{start}/{end}/" + "/".join(str(a) for a in args)
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    j = r.json()
    if service not in j:
        raise RuntimeError(f"ECOS 응답 오류: {json.dumps(j, ensure_ascii=False)[:300]}")
    return j[service]["row"], int(j[service]["list_total_count"])


def ecos_codes():
    """통계표 목록과 항목 목록을 조회해 원자료로 저장한다(코드를 기억에 의존하지 않기 위함)."""
    tables, total = ecos_get("StatisticTableList", start=1, end=1000)
    allrows = list(tables)
    s = 1001
    while s <= total:
        more, _ = ecos_get("StatisticTableList", start=s, end=s + 999)
        allrows += more
        s += 1000
    tl = pd.DataFrame(allrows)
    save_once(tl, C.RAW / "ecos_statistic_table_list.csv")
    hits = tl[tl["STAT_NAME"].str.contains("시장금리|대원화 환율|대원화환율", na=False) & (tl["CYCLE"] == "D")]
    print(hits[["STAT_CODE", "STAT_NAME", "CYCLE"]].to_string())
    items = []
    for code in hits["STAT_CODE"]:
        rows, _ = ecos_get("StatisticItemList", code, start=1, end=1000)
        items += rows
    il = pd.DataFrame(items)
    save_once(il, C.RAW / "ecos_statistic_item_list.csv")
    print(il[["STAT_CODE", "STAT_NAME", "ITEM_CODE", "ITEM_NAME", "CYCLE", "START_TIME", "END_TIME"]].to_string())


# 항목 이름으로 코드를 찾는다. 찾은 코드는 SOURCES.md 에 기록한다.
ECOS_TARGETS = {
    "ktb3y": ("시장금리", "국고채(3년)"),
    "ktb10y": ("시장금리", "국고채(10년)"),
    "corp3y_aa": ("시장금리", "회사채(3년, AA-)"),
    "cd91": ("시장금리", "CD(91일)"),
    "usdkrw": ("대원화", "원/미국달러(매매기준율)"),
}


def ecos_data():
    out = C.RAW / "ecos_rates_fx_daily.csv"
    if out.exists():
        print(f"[건너뜀] {out.name}")
        return
    il = pd.read_csv(C.RAW / "ecos_statistic_item_list.csv", dtype=str)
    il = il[il["CYCLE"] == "D"]
    frames, chosen = [], []
    s, e = C.RAW_START.replace("-", ""), C.RAW_END.replace("-", "")
    for name, (stat_kw, item_name) in ECOS_TARGETS.items():
        m = il[il["STAT_NAME"].str.contains(stat_kw) & (il["ITEM_NAME"].str.strip() == item_name)]
        if len(m) == 0:
            raise RuntimeError(f"ECOS 항목을 찾지 못했다: {item_name}")
        row = m.iloc[0]
        chosen.append(dict(var=name, STAT_CODE=row["STAT_CODE"], STAT_NAME=row["STAT_NAME"],
                           ITEM_CODE=row["ITEM_CODE"], ITEM_NAME=row["ITEM_NAME"]))
        got, startn = [], 1
        while True:
            rows, total = ecos_get("StatisticSearch", row["STAT_CODE"], "D", s, e, row["ITEM_CODE"],
                                   start=startn, end=startn + 9999)
            got += rows
            startn += 10000
            if startn > total:
                break
        d = pd.DataFrame(got)[["TIME", "DATA_VALUE"]]
        d.columns = ["date", name]
        d["date"] = pd.to_datetime(d["date"], format="%Y%m%d").dt.strftime("%Y-%m-%d")
        d[name] = pd.to_numeric(d[name], errors="coerce")
        frames.append(d.set_index("date"))
        time.sleep(0.5)
    df = pd.concat(frames, axis=1).sort_index().reset_index()
    save_once(df, out)
    save_once(pd.DataFrame(chosen), C.RAW / "ecos_codes_used.csv")


def ecos_stock():
    """ECOS 802Y001 주식시장(일): 코스닥 지수, 코스닥 거래대금(억원), 코스닥 외국인 순매수(억원)."""
    out = C.RAW / "ecos_kosdaq_market_daily.csv"
    if out.exists():
        print(f"[건너뜀] {out.name}")
        return
    il, _ = ecos_get("StatisticItemList", "802Y001", start=1, end=200)
    save_once(pd.DataFrame(il), C.RAW / "ecos_802Y001_item_list.csv")
    names = {r["ITEM_CODE"]: r["ITEM_NAME"] for r in il}
    targets = {"kosdaq_ecos": "0089000", "kosdaq_value": "0091000", "foreign_netbuy": "0113000"}
    for v, code in targets.items():
        print(v, code, names[code])
    s, e = C.RAW_START.replace("-", ""), "20261218"   # 종속변수 계산을 위해 12월 18일까지 받는다
    frames = []
    for v, code in targets.items():
        got, startn = [], 1
        while True:
            rows, total = ecos_get("StatisticSearch", "802Y001", "D", s, e, code, start=startn, end=startn + 9999)
            got += rows
            startn += 10000
            if startn > total:
                break
        d = pd.DataFrame(got)[["TIME", "DATA_VALUE"]]
        d.columns = ["date", v]
        d["date"] = pd.to_datetime(d["date"], format="%Y%m%d").dt.strftime("%Y-%m-%d")
        d[v] = pd.to_numeric(d[v], errors="coerce")
        frames.append(d.set_index("date"))
        time.sleep(0.5)
    save_once(pd.concat(frames, axis=1).sort_index().reset_index(), out)


# ---------------------------------------------------------------------------
# KRX Open API: 파생상품지수 시세정보(drvprod_dd_trd)에서 VKOSPI(코스피 200 변동성지수)
# API 명세상 2010-01-04 자료부터 제공된다.
# ---------------------------------------------------------------------------
def krx_vkospi():
    """KRX Open API 파생상품지수 일별시세(drvprod_dd_trd)에서 VKOSPI를 거래일마다 받는다.
    중간 결과는 _partial 파일에 쌓아 두어, 끊겨도 이어서 받는다. 요청 4개를 동시에 보낸다."""
    import threading
    from concurrent.futures import ThreadPoolExecutor
    out = C.RAW / "krx_vkospi_daily.csv"
    part = C.RAW / "_partial_krx_vkospi.csv"
    if out.exists():
        print(f"[건너뜀] {out.name}")
        return
    key = os.environ["KRX_API_KEY"]
    days = pd.read_csv(C.RAW / "ecos_kosdaq_market_daily.csv")["date"]
    days = [d.replace("-", "") for d in days[days >= "2010-01-04"].tolist()]
    cols = ["BAS_DD", "IDX_CLSS", "IDX_NM", "CLSPRC_IDX", "OPNPRC_IDX", "HGPRC_IDX", "LWPRC_IDX"]
    done = set(pd.read_csv(part, dtype=str)["BAS_DD"]) if part.exists() else set()
    todo = [d for d in days if d not in done]
    print(f"남은 거래일 {len(todo)}개", flush=True)
    lock = threading.Lock()
    f = open(part, "a", encoding="utf-8")
    if not done:
        f.write(",".join(cols) + "\n")

    def fetch(biz):
        url = f"https://data-dbg.krx.co.kr/svc/apis/idx/drvprod_dd_trd?basDd={biz}"
        for attempt in range(6):
            try:
                rows = requests.get(url, headers={**HEADERS, "AUTH_KEY": key}, timeout=30).json()["OutBlock_1"]
                break
            except Exception:
                time.sleep(3 * (attempt + 1))
        else:
            raise RuntimeError(f"수집 실패: {biz}")
        hit = [r for r in rows if r["IDX_NM"] == "코스피 200 변동성지수"]
        line = (",".join(str(hit[0].get(c, "")).replace(",", "") for c in cols) if hit
                else f"{biz},,,,,,")              # 해당 일자에 값이 없으면 결측으로 남긴다
        with lock:
            f.write(line + "\n")
            f.flush()
        return biz

    with ThreadPoolExecutor(max_workers=4) as ex:
        for i, biz in enumerate(ex.map(fetch, todo)):
            if i % 250 == 0:
                print(biz, flush=True)
    f.close()
    df = pd.read_csv(part, dtype=str).drop_duplicates("BAS_DD").sort_values("BAS_DD")
    assert set(df["BAS_DD"]) >= set(days), "받지 못한 거래일이 있다"
    if save_once(df, out):
        part.unlink()


# ---------------------------------------------------------------------------
# KRX(pykrx): 로그인 정보가 있을 때만 시도
# ---------------------------------------------------------------------------
def krx():
    if not os.environ.get("KRX_ID"):
        print("KRX_ID/KRX_PW가 .env에 없어 pykrx 수집을 하지 않는다. 사용자 수동 다운로드가 필요하다.")
        return
    from pykrx import stock
    s, e = C.RAW_START.replace("-", ""), C.RAW_END.replace("-", "")
    tv = stock.get_market_trading_value_by_date(s, e, "KOSDAQ", on="매수")
    save_once(tv.reset_index(), C.RAW / "krx_kosdaq_trading_value_buy.csv")


if __name__ == "__main__":
    load_env()
    C.RAW.mkdir(parents=True, exist_ok=True)
    jobs = dict(naver_kosdaq=naver_kosdaq, naver_investor=naver_investor,
                ecos_codes=ecos_codes, ecos_data=ecos_data, ecos_stock=ecos_stock, krx_vkospi=krx_vkospi, krx=krx)
    for name in sys.argv[1:] or ["naver_kosdaq", "naver_investor"]:
        print(f"== {name} ({TODAY})")
        jobs[name]()
