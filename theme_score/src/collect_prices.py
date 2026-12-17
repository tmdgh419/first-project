"""종목 일봉 수집(키움 ka10081, 수정주가) — 명세서 4.2절.

- 대상: 키움 ka10099 현재 상장 종목(코스피·코스닥) 중 보통주(코드 끝자리 0), 스팩 제외.
  현재 상장 종목만이라 상장폐지 종목이 빠진다(생존 편향). KRX Open API 키를 받으면 일자별 전 종목 시세로 보강한다.
- 종목당 최대 4쪽(600행/쪽, 약 2017년 초까지).
- 종목별 원본을 data/raw/kiwoom_prices/<코드>.json 에 저장하고, 있으면 건너뛴다(중단 후 이어 받기).
- 마지막에 data/processed/prices_daily.parquet 로 합친다. 거래대금 단위: 원(키움 응답 백만원 × 1e6).
실행: python src/collect_prices.py [--merge-only]
"""
import json, pathlib, sys, time, datetime as dt
import pandas as pd
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from kiwoom import Kiwoom

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/kiwoom_prices"


def universe(k):
    rows = []
    for m in ("0", "10"):
        for q in k.call("/api/dostk/stkinfo", "ka10099", {"mrkt_tp": m}, tag=f"list_{m}", max_pages=20):
            rows += q.get("list", [])
    u = pd.DataFrame(rows)
    u = u[(u.code.str[-1] == "0") & ~u.name.str.contains("스팩")]
    u.to_csv(ROOT / "data/processed/universe_kiwoom.csv", index=False)
    return u


def merge():
    out = []
    for f in sorted(RAW.glob("*.json")):
        j = json.loads(f.read_text())
        d = pd.DataFrame(j["rows"])
        if d.empty:
            continue
        d["code"] = f.stem
        out.append(d)
    df = pd.concat(out).drop_duplicates(["code", "dt"])
    df["date"] = pd.to_datetime(df.dt)
    for c in ["cur_prc", "open_pric", "high_pric", "low_pric", "trde_qty", "trde_prica"]:
        df[c] = pd.to_numeric(df[c].astype(str).str.replace("+", "").str.replace("-", ""), errors="coerce")
    df["trde_prica"] *= 1e6
    df = df.rename(columns={"open_pric": "open", "high_pric": "high", "low_pric": "low", "cur_prc": "close",
                            "trde_qty": "volume", "trde_prica": "value"})
    df = df[df.date >= "2017-01-01"][["date", "code", "open", "high", "low", "close", "volume", "value"]]
    df.sort_values(["code", "date"]).to_parquet(ROOT / "data/processed/prices_daily.parquet", index=False)
    print("종목", df.code.nunique(), "행", len(df))


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    k = Kiwoom()
    u = universe(k)
    base = (dt.date.today() - dt.timedelta(days=1)).strftime("%Y%m%d")
    todo = [c for c in u.code if not (RAW / f"{c}.json").exists()]
    print("대상", len(u), "남음", len(todo), flush=True)
    t0 = time.time()
    for i, c in enumerate(todo):
        for attempt in range(3):
            try:
                pages = k.call("/api/dostk/chart", "ka10081", {"stk_cd": c, "base_dt": base, "upd_stkpc_tp": "1"}, max_pages=4)
                break
            except Exception as e:  # 네트워크 오류·토큰 만료
                time.sleep(5); k = Kiwoom()
        rows = [x for p in pages for x in p.get("stk_dt_pole_chart_qry", [])]
        (RAW / f"{c}.json").write_text(json.dumps({"base_dt": base, "rows": rows}, ensure_ascii=False))
        if i % 100 == 0:
            print(f"{i}/{len(todo)} {time.time()-t0:.0f}s", flush=True)
    merge()


if __name__ == "__main__":
    merge() if "--merge-only" in sys.argv else main()
