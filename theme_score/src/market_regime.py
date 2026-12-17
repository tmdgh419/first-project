"""시장 국면 체크 — 명세서 6절.

신호(켜짐 = 1)
1. foreign : 최근 5일 코스피+코스닥 외국인 순매수 합 ÷ 거래대금 합 > 0 (키움 ka10051, 억원→원)
2. trend   : 코스피 종가 > 20일 이동평균
3. breadth : 코스피+코스닥 상승 종목 수 ÷ 하락 종목 수 > 1 (KRX 등락률, 거래정지 제외)
4. vol     : VKOSPI < 전일까지 확장 구간 70백분위(최소 250일)  (KRX 파생상품지수)
비중 규칙: 신호 4개 기준 3개 이상 100%, 2개 50%, 1개 이하 0%.
신호 일부가 결측이면 '켜진 비율'로 같은 경계를 쓴다: 75% 이상 100%, 50% 이상 50%, 그 미만 0%.
출력: data/processed/market_regime.parquet
"""
import pathlib
import numpy as np, pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]


def compute(kospi: pd.DataFrame, px: pd.DataFrame, flow=None, vk=None) -> pd.DataFrame:
    k = kospi.set_index("date").cur_prc.sort_index()
    r = pd.DataFrame(index=k.index)
    r["trend"] = (k > k.rolling(20).mean()).astype(float).where(k.rolling(20).count() == 20)
    live = px[px.volume > 0]
    up = live[live.ret > 0].groupby("date").size()
    dn = live[live.ret < 0].groupby("date").size()
    r["adv_dec"] = (up / dn).reindex(r.index)
    r["breadth"] = (r.adv_dec > 1).astype(float).where(r.adv_dec.notna())
    if flow is not None and len(flow):
        f = flow.groupby("date").frgn.sum() * 1e8
        n = flow.groupby("date").market.nunique()
        f = f[n == 2].reindex(r.index)                     # 두 시장 모두 있는 날만
        val = px.groupby("date").value.sum().reindex(r.index)
        r["frgn_ratio5"] = f.rolling(5).sum() / val.rolling(5).sum()
        r["foreign"] = (r.frgn_ratio5 > 0).astype(float).where(r.frgn_ratio5.notna())
    else:
        r["foreign"] = np.nan
    if vk is not None and len(vk):
        v = vk.set_index("date").vkospi.reindex(r.index)
        thr = v.expanding(min_periods=250).quantile(0.7).shift(1)   # 전일까지 자료만
        r["vkospi"], r["vk_p70"] = v, thr
        r["vol"] = (v < thr).astype(float).where(v.notna() & thr.notna())
    else:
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
    px = pd.read_parquet(ROOT / "data/processed/prices_daily.parquet", columns=["date", "code", "volume", "ret", "value"])
    P = ROOT / "data/processed"
    flow = pd.read_parquet(P / "market_flow_daily.parquet") if (P / "market_flow_daily.parquet").exists() else None
    if flow is not None: flow["date"] = pd.to_datetime(flow["date"])
    vk = pd.read_parquet(P / "vkospi_daily.parquet") if (P / "vkospi_daily.parquet").exists() else None
    res = compute(kospi, px, flow, vk)
    res = res[res.date >= "2017-01-01"]
    res.to_parquet(ROOT / "data/processed/market_regime.parquet", index=False)
    print(res.exposure.value_counts(normalize=True).round(3).to_string())
    print(res.groupby(res.date.dt.year)[["foreign", "trend", "breadth", "vol", "exposure"]].mean().round(2).to_string())


if __name__ == "__main__":
    main()
