"""KRX Open API 일자별 전 종목 시세 — 명세서 4.2절(가격). 상장폐지 종목 포함(그날 상장돼 있던 모든 종목).

- 코스피(sto/stk_bydd_trd)·코스닥(sto/ksq_bydd_trd), 날짜당 시장별 1회 호출.
- 원본: data/raw/krx/<시장>/<YYYYMMDD>.json (있으면 건너뜀).
- 가격은 수정주가가 아니다. 일간 수익률은 KRX 등락률(FLUC_RT, 권리락·액면분할 기준가 반영)을 쓰고,
  수정 종가 지수(adj_close)는 등락률을 누적해 만든다.
출력: data/processed/prices_daily.parquet
  date, code, name, market, sect, open, high, low, close, volume, value(원), mktcap(원), shares, ret(등락률/100), adj_close
실행: python src/collect_krx.py [--merge-only] [KOSPI|KOSDAQ]  (시장 지정 시 해당 시장만 받고 병합은 생략)
"""
import json, pathlib, sys, time
import pandas as pd, requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/krx"
SVC = {"KOSPI": "sto/stk_bydd_trd", "KOSDAQ": "sto/ksq_bydd_trd"}


def key():
    return dict(l.split("=", 1) for l in (ROOT / ".env").read_text().split() if "=" in l)["KRX_AUTH_KEY"]


def dates(start="2017-01-01"):
    idx = pd.read_parquet(ROOT / "data/processed/index_kospi_daily.parquet")
    return [d.strftime("%Y%m%d") for d in idx.date if d >= pd.Timestamp(start)]


def fetch_all(markets=None):
    k = key(); n = 0
    for mkt, svc in SVC.items():
        if markets and mkt not in markets:
            continue
        (RAW / mkt).mkdir(parents=True, exist_ok=True)
        for d in dates():
            f = RAW / mkt / f"{d}.json"
            if f.exists():
                continue
            for attempt in range(4):
                try:
                    r = requests.get(f"https://data-dbg.krx.co.kr/svc/apis/{svc}", params={"basDd": d},
                                     headers={"AUTH_KEY": k}, timeout=60)
                    if r.status_code == 200:
                        break
                except requests.RequestException:
                    pass
                time.sleep(2 ** attempt)
            else:
                raise RuntimeError(f"KRX 호출 실패 {mkt} {d}: {r.status_code} {r.text[:100]}")
            f.write_text(r.text); n += 1
            if n % 200 == 0:
                print(mkt, d, n, flush=True)
    print("신규 호출", n)


def merge():
    num = lambda s: pd.to_numeric(s.astype(str).str.replace(",", ""), errors="coerce")
    out = []
    for mkt in SVC:
        for f in sorted((RAW / mkt).glob("*.json")):
            rows = json.loads(f.read_text()).get("OutBlock_1", [])
            if rows:
                out.append(pd.DataFrame(rows))
    df = pd.concat(out, ignore_index=True)
    df = pd.DataFrame({
        "date": pd.to_datetime(df.BAS_DD), "code": df.ISU_CD, "name": df.ISU_NM, "market": df.MKT_NM,
        "sect": df.SECT_TP_NM, "open": num(df.TDD_OPNPRC), "high": num(df.TDD_HGPRC), "low": num(df.TDD_LWPRC),
        "close": num(df.TDD_CLSPRC), "volume": num(df.ACC_TRDVOL), "value": num(df.ACC_TRDVAL),
        "mktcap": num(df.MKTCAP), "shares": num(df.LIST_SHRS), "ret": num(df.FLUC_RT) / 100})
    df = df.sort_values(["code", "date"]).drop_duplicates(["code", "date"])
    df.loc[df.volume == 0, ["open", "high", "low"]] = float("nan")   # 거래정지일
    df["adj_close"] = (1 + df.ret.fillna(0)).groupby(df.code).cumprod()
    # 수정 고가·저가·시가: 같은 날 종가 대비 비율을 수정 종가에 곱한다
    for c in ["open", "high", "low"]:
        df["adj_" + c] = df.adj_close * df[c] / df.close
    df.to_parquet(ROOT / "data/processed/prices_daily.parquet", index=False)
    print("종목", df.code.nunique(), "행", len(df), "기간", df.date.min().date(), df.date.max().date())


if __name__ == "__main__":
    mk = [a for a in sys.argv[1:] if a in SVC]
    if "--merge-only" not in sys.argv:
        fetch_all(mk or None)
    if not mk:
        merge()
