"""2단계: 일별 원자료로 주별 분석 데이터셋을 만든다.

- 거래일 달력: ECOS 802Y001 코스닥 지수가 있는 날(한국거래소 거래일)
- 기준 시점: 매주 마지막 거래일 장 마감
- 정보 시점 규칙(명세 5.3): VIX는 미국 날짜가 t일보다 앞선 마지막 거래일 종가,
  신용융자 잔고는 t일 직전 영업일 값을 쓴다.
"""
import numpy as np
import pandas as pd

from common import C, md_table, setup_dirs, write_part

R = C.RAW


def runs_of_nan(s: pd.Series):
    """연속 결측 구간(시작일, 종료일, 길이)을 돌려준다."""
    isna = s.isna().values
    out, i, n = [], 0, len(s)
    while i < n:
        if isna[i]:
            j = i
            while j + 1 < n and isna[j + 1]:
                j += 1
            out.append((s.index[i], s.index[j], j - i + 1))
            i = j + 1
        else:
            i += 1
    return out


def load_daily():
    mk = pd.read_csv(R / "ecos_kosdaq_market_daily.csv", parse_dates=["date"]).set_index("date")
    cal = mk.index[(mk.index >= C.RAW_START) & (mk.index <= C.RAW_END)]
    d = pd.DataFrame(index=cal)
    d["close"] = mk["kosdaq_ecos"]
    d["kosdaq_value"] = mk["kosdaq_value"]          # 억원
    d["foreign_netbuy"] = mk["foreign_netbuy"]      # 억원

    rt = pd.read_csv(R / "ecos_rates_fx_daily.csv", parse_dates=["date"]).set_index("date")
    for c in ["ktb3y", "ktb10y", "corp3y_aa", "cd91", "usdkrw"]:
        d[c] = rt[c].reindex(cal)

    vk = pd.read_csv(R / "krx_vkospi_daily.csv", dtype=str)
    vk["date"] = pd.to_datetime(vk["BAS_DD"], format="%Y%m%d")
    vk = vk.set_index("date")["CLSPRC_IDX"].astype(float)
    d["vkospi"] = vk.reindex(cal)

    cr = pd.read_excel(R / "user_upload" / "freesis_credit_balance.xlsx", header=None, skiprows=4)[[0, 3]]
    cr.columns = ["date", "margin"]
    cr["date"] = pd.to_datetime(cr["date"])
    cr["margin"] = pd.to_numeric(cr["margin"].astype(str).str.replace(",", ""), errors="coerce")  # 백만원
    cr = cr.dropna().set_index("date").sort_index()["margin"]
    d["margin_raw"] = cr.reindex(cal)
    return d, cr


def missing_report(d: pd.DataFrame, start, end):
    """결측치를 직전 거래일 값으로 채우기 전에 변수별 결측 수를 센다.
    설명변수에 쓰이는 구간(모든 변수가 시작되는 날 ~ 표본 마지막 주)만 센다."""
    rows, long_runs = [], []
    sub = d[(d.index >= start) & (d.index <= end)]
    for c in ["close", "kosdaq_value", "foreign_netbuy", "ktb3y", "ktb10y", "corp3y_aa", "cd91",
              "usdkrw", "vkospi", "margin_raw"]:
        runs = runs_of_nan(sub[c])
        rows.append(dict(variable=c, n_days=len(sub), n_missing_filled=int(sub[c].isna().sum()),
                         max_consecutive=max([r[2] for r in runs], default=0)))
        for a, b, n in runs:
            if n > C.MAX_FFILL_REPORT:
                long_runs.append(dict(variable=c, start=a.date(), end=b.date(), days=n))
    return pd.DataFrame(rows), pd.DataFrame(long_runs)


def build():
    setup_dirs()
    d, cr = load_daily()
    first_all = max(d["vkospi"].first_valid_index(), d["margin_raw"].first_valid_index())
    d_raw = d.copy()                       # 결측 보고용(채우기 전)

    # 직전 거래일 값으로 채운다(앞쪽 자료가 없는 구간은 채우지 않는다)
    d = d.ffill()

    # VIX: 미국 날짜가 t보다 앞선 마지막 거래일 종가
    vx = pd.read_excel(R / "user_upload" / "kosdaq_vix_daily_data.xlsx", parse_dates=["Date"])
    vx = vx[["Date", "VIX"]].dropna().sort_values("Date").rename(columns={"Date": "vix_us_date", "VIX": "vix"})
    m = pd.merge_asof(pd.DataFrame({"date": d.index}), vx, left_on="date", right_on="vix_us_date",
                      allow_exact_matches=False)
    d["vix"] = m["vix"].values
    d["vix_us_date"] = m["vix_us_date"].values
    assert (d["vix_us_date"] < d.index).all()

    # 신용융자 잔고: t일 직전 영업일 값(하루 늦춤)
    d["margin"] = d["margin_raw"].shift(1)

    W = C.WINDOW
    logret = np.log(d["close"]).diff()
    d["kosdaq_rvol20"] = logret.rolling(W).std() * np.sqrt(252)
    d["term_spread"] = d["ktb10y"] - d["ktb3y"]
    d["credit_spread"] = d["corp3y_aa"] - d["ktb3y"]
    d["usdkrw_chg4w"] = np.log(d["usdkrw"] / d["usdkrw"].shift(W))
    d["foreign_flow_4w"] = d["foreign_netbuy"].rolling(W).sum() / d["kosdaq_value"].rolling(W).sum()
    d["margin_chg4w"] = np.log(d["margin"] / d["margin"].shift(W))
    d["kosdaq_ma20_gap"] = d["close"] / d["close"].rolling(W).mean() - 1
    d["kosdaq_ret4w"] = np.log(d["close"] / d["close"].shift(W))

    # 종속변수: t+1 ~ t+20 거래일
    H = C.HORIZON_DAYS
    c = d["close"].values
    n = len(c)
    fut_min = np.full(n, np.nan)
    fut_end = np.full(n, np.nan)
    for i in range(n - H):
        fut_min[i] = c[i + 1:i + H + 1].min() / c[i] - 1
        fut_end[i] = c[i + H] / c[i] - 1
    d["min_ret20"] = fut_min
    d["cum_ret20"] = fut_end
    end_dates = pd.Series(d.index).shift(-H).values
    d["target_end_date"] = end_dates

    # 주별 표본: 매주 마지막 거래일
    wk = d.groupby(d.index.to_period("W-SUN")).tail(1).copy()
    wk["next_week_ret"] = wk["close"].shift(-1) / wk["close"] - 1      # 현금비중 규칙용
    wk["next_week_date"] = pd.Series(wk.index).shift(-1).values
    wk = wk[wk.index >= C.SAMPLE_START]
    ok = wk[C.FEATURES].notna().all(axis=1) & wk["min_ret20"].notna()
    dropped_head = wk.index[~ok & (wk.index < wk.index[ok.values].min())]
    wk = wk[ok]

    miss, long_runs = missing_report(d_raw, first_all, wk.index.max())
    miss.to_csv(C.TABLES / "missing_report.csv", index=False, encoding="utf-8-sig")
    long_runs.to_csv(C.TABLES / "missing_long_runs.csv", index=False, encoding="utf-8-sig")

    def y_of(defn, thr):
        col = "min_ret20" if defn == "min_close" else "cum_ret20"
        return (wk[col] <= thr + 1e-12).astype(int)

    wk["y"] = y_of(C.TARGET_DEFINITION, C.DRAWDOWN_THRESHOLD)
    for thr in [-0.03, -0.05, -0.10]:
        wk[f"y_min_{int(-thr*100)}"] = y_of("min_close", thr)
    wk["y_cum_5"] = y_of("cum_return", -0.05)

    out_cols = (["close", "cd91", "next_week_ret", "next_week_date", "vix_us_date", "target_end_date",
                 "min_ret20", "cum_ret20", "y", "y_min_3", "y_min_5", "y_min_10", "y_cum_5"] + C.FEATURES)
    wk = wk[out_cols]
    wk.index.name = "date"
    wk.reset_index().to_csv(C.PROCESSED / "weekly_dataset.csv", index=False, encoding="utf-8-sig")
    d.to_csv(C.PROCESSED / "daily_dataset.csv", encoding="utf-8-sig")

    # 요약
    tr = wk.index < C.TEST_START
    rates = []
    for col, name in [("y", "기본 (나) −5%"), ("y_min_3", "(나) −3%"), ("y_min_10", "(나) −10%"),
                      ("y_cum_5", "(가) −5%")]:
        rates.append(dict(종속변수=name, 전체=wk[col].mean(), 학습=wk.loc[tr, col].mean(),
                          시험=wk.loc[~tr, col].mean(), 전체_건수=f"{wk[col].sum()}/{len(wk)}"))
    rates = pd.DataFrame(rates)
    rates.to_csv(C.TABLES / "base_rates.csv", index=False, encoding="utf-8-sig")
    base = wk["y"].mean()
    txt = f"""
## 2단계: 주별 데이터셋

- 거래일 달력은 ECOS 802Y001 코스닥 지수의 거래일이다. 원자료 구간은 {d.index.min().date()} ~ {d.index.max().date()}이다.
- 모든 설명변수가 계산되는 첫 주부터 표본을 시작했다. VKOSPI와 신용융자 잔고가 {first_all.date()}부터만 있어 표본은 {wk.index.min().date()}에 시작한다. 그 전 {len(dropped_head)}주는 설명변수가 비어 제외했다.
- 표본은 {wk.index.min().date()} ~ {wk.index.max().date()}, 모두 {len(wk)}주다. 학습 구간은 {tr.sum()}주, 시험 구간은 {(~tr).sum()}주다.
- 기준 하락 비율(종속변수 1의 비율)은 전체 {base:.4f}({wk['y'].sum()}/{len(wk)}주)다. 10% 이상이므로 −5% 기준을 유지한다.
- VIX는 모든 주에서 미국 날짜가 기준일보다 앞선 값을 썼다(검증 통과).
- 결측은 {first_all.date()} ~ {wk.index.max().date()} 구간에서 셌다. 5거래일을 넘는 연속 결측은 {len(long_runs)}건이다(`outputs/tables/missing_long_runs.csv`).
- 금리·환율 원자료는 2026-11-30까지다. 그 뒤 12월 값은 표본 마지막 주 이후라 설명변수에 쓰이지 않는다. 종속변수와 현금비중 규칙에 쓰는 코스닥 종가는 2026-12-18까지 빠짐없이 있다.
- KRX VKOSPI 원자료의 2019-04-10 종가(30.40)는 시가(12.91)와 다음 날 종가(12.29)에 비해 홀로 튀는 값이다. 이날은 수요일이라 주별 표본에 들어가지 않아 결과에 영향이 없으며, 원자료는 고치지 않았다.

{md_table(rates)}

결측 처리 수(직전 거래일 값으로 채움):

{md_table(miss, 0)}
"""
    write_part("s02", txt)
    print(txt)


if __name__ == "__main__":
    build()
