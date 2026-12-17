"""가격 데이터 점검: 연도별 종목 수, 상장폐지(마지막 거래일이 최종일보다 이른 종목), 거래정지일, 결측."""
import pathlib, pandas as pd
ROOT = pathlib.Path(__file__).resolve().parents[1]
px = pd.read_parquet(ROOT / "data/processed/prices_daily.parquet")
last = px.date.max()
g = px.groupby("code").agg(first=("date", "min"), last=("date", "max"), name=("name", "last"), market=("market", "last"))
dead = g[g["last"] < last - pd.Timedelta(days=10)]
y = px.assign(year=px.date.dt.year)
tab = pd.DataFrame({
    "종목수": y.groupby("year").code.nunique(),
    "거래일": y.groupby("year").date.nunique(),
    "거래정지일_비율": y.groupby("year").apply(lambda d: (d.volume == 0).mean()).round(4),
    "그해_상장폐지": dead.groupby(dead["last"].dt.year).size(),
}).fillna(0)
tab.to_csv(ROOT / "output/qa_prices_by_year.csv")
print(tab.to_string())
print("전체 종목", g.shape[0], "| 기간 중 상장폐지", len(dead), "| 결측 종가 비율", round(px.close.isna().mean(), 5))
