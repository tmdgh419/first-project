"""시장 국면 체크 — 명세서 6절.

신호(켜짐 = 1)
1. foreign : 최근 5일 시장 외국인 순매수 합 ÷ 거래대금 합 > 0      — 데이터 미확보(결측)
2. trend   : 코스피 종가 > 20일 이동평균
3. breadth : 코스피+코스닥 상승 종목 수 ÷ 하락 종목 수 > 1 (KRX 등락률, 거래정지 제외)
4. vol     : 변동성지수 < 과거 확장 구간 70백분위                  — 데이터 미확보(결측)
비중 규칙: 신호 4개 기준 3개 이상 100%, 2개 50%, 1개 이하 0%.
신호 일부가 결측이면 '켜진 비율'로 같은 경계를 쓴다: 75% 이상 100%, 50% 이상 50%, 그 미만 0%.
출력: data/processed/market_regime.parquet
"""
import pathlib
import numpy as np, pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]


def compute(kospi: pd.DataFrame, px: pd.DataFrame) -> pd.DataFrame:
    k = kospi.set_index("date").cur_prc.sort_index()
    r = pd.DataFrame(index=k.index)
    r["trend"] = (k > k.rolling(20).mean()).astype(float).where(k.rolling(20).count() == 20)
    live = px[px.volume > 0]
    up = live[live.ret > 0].groupby("date").size()
    dn = live[live.ret < 0].groupby("date").size()
    r["adv_dec"] = (up / dn).reindex(r.index)
    r["breadth"] = (r.adv_dec > 1).astype(float).where(r.adv_dec.notna())
    r["foreign"] = np.nan
    r["vol"] = np.nan
    sig = r[["foreign", "trend", "breadth", "vol"]]
    share = sig.sum(axis=1) / sig.notna().sum(axis=1)
    r["n_signals"] = sig.notna().sum(axis=1)
    r["on_share"] = share
    r["exposure"] = np.select([share >= 0.75, share >= 0.5], [1.0, 0.5], 0.0)
    r.loc[r.n_signals == 0, "exposure"] = np.nan
    return r.reset_index()


def main():
    kospi = pd.read_parquet(ROOT / "data/processed/index_kospi_daily.parquet")
    px = pd.read_parquet(ROOT / "data/processed/prices_daily.parquet", columns=["date", "code", "volume", "ret"])
    res = compute(kospi, px)
    res = res[res.date >= "2017-01-01"]
    res.to_parquet(ROOT / "data/processed/market_regime.parquet", index=False)
    print(res.exposure.value_counts(normalize=True).round(3).to_string())


if __name__ == "__main__":
    main()
