"""시장 전체 투자자별 순매수 (키움 ka10051 업종별투자자순매수, 종합지수 행).
단위: 억원(금액 기준, amt_qty_tp=0). 출력 data/processed/market_flow_daily.parquet
열: date, market, frgn, inst, indiv, etc_corp  (+ 부호 = 순매수)"""
import sys, time, pathlib, pandas as pd
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from kiwoom import Kiwoom, ROOT

MKT = {"KOSPI": ("0", "001"), "KOSDAQ": ("1", "101")}
OUT = ROOT / "data/processed/market_flow_daily.parquet"

def num(x):
    return float(str(x).replace("+", "")) if x not in (None, "") else float("nan")

def run():
    days = pd.read_csv(ROOT / "data/processed/trading_days.csv", parse_dates=["date"])["date"]
    done = pd.read_parquet(OUT) if OUT.exists() else pd.DataFrame(columns=["date", "market"])
    have = set(zip(pd.to_datetime(done["date"]), done["market"]))
    k, rows = Kiwoom(), []
    for d in days:
        for m, (tp, code) in MKT.items():
            if (d, m) in have:
                continue
            r = k.call("/api/dostk/sect", "ka10051",
                       {"mrkt_tp": tp, "amt_qty_tp": "0", "base_dt": d.strftime("%Y%m%d"), "stex_tp": "1"},
                       tag=f"flow_{m}_{d:%Y%m%d}", max_pages=1)
            row = next((x for x in r[0].get("inds_netprps", []) if x["inds_cd"] == code), None)
            if row:
                rows.append(dict(date=d, market=m, frgn=num(row["frgnr_netprps"]), inst=num(row["orgn_netprps"]),
                                 indiv=num(row["ind_netprps"]), etc_corp=num(row["etc_corp_netprps"]),
                                 idx=num(row["cur_prc"]) / 100))
            time.sleep(0.25)
        if len(rows) >= 200:
            done = pd.concat([done, pd.DataFrame(rows)]); done.to_parquet(OUT, index=False); rows = []
            print(d.date(), len(done), flush=True)
    if rows:
        done = pd.concat([done, pd.DataFrame(rows)])
    done.sort_values(["date", "market"]).to_parquet(OUT, index=False)
    print("done", len(done))

if __name__ == "__main__":
    run()
