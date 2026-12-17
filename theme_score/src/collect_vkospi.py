"""KRX 파생상품지수 시세(idx/drvprod_dd_trd)에서 코스피200 변동성지수(VKOSPI) 수집.
원본: data/raw/krx/DRV/<YYYYMMDD>.json, 결과: data/processed/vkospi_daily.parquet (date, vkospi)
날짜: KRX 주식 원본이 있는 거래일."""
import json, time, pathlib, requests, pandas as pd
ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/krx/DRV"; RAW.mkdir(parents=True, exist_ok=True)
URL = "https://data-dbg.krx.co.kr/svc/apis/idx/drvprod_dd_trd"

def key():
    for l in open(ROOT / ".env", encoding="utf-8"):
        if l.startswith("KRX_AUTH_KEY="): return l.split("=", 1)[1].strip()

def run():
    k = key(); days = sorted(p.stem for p in (ROOT / "data/raw/krx/KOSPI").glob("*.json"))
    rows = []
    for d in days:
        f = RAW / f"{d}.json"
        if not f.exists():
            for t in range(4):
                try:
                    r = requests.get(URL, params={"basDd": d}, headers={"AUTH_KEY": k}, timeout=30)
                    r.raise_for_status(); f.write_text(r.text, encoding="utf-8"); break
                except Exception:
                    time.sleep(3 * (t + 1))
        js = json.loads(f.read_text(encoding="utf-8"))
        v = [x for x in js.get("OutBlock_1", []) if x["IDX_NM"] == "코스피 200 변동성지수"]
        if v and v[0]["CLSPRC_IDX"] not in ("", "-"):
            rows.append((pd.Timestamp(d), float(v[0]["CLSPRC_IDX"].replace(",", ""))))
    df = pd.DataFrame(rows, columns=["date", "vkospi"])
    df.to_parquet(ROOT / "data/processed/vkospi_daily.parquet", index=False)
    print(len(days), len(df), df.vkospi.describe().round(2).to_dict())

if __name__ == "__main__":
    run()
