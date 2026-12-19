"""7단계: 현금비중 규칙 검증.

- t주 예측 확률이 임계값을 넘으면 t주 장 마감에 비중을 바꿔 다음 주(t → t+1) 현금비중을 30%로 둔다.
- 임계값 = 학습 구간 기준 하락 비율 × 2. 학습 구간 기준 하락 비율은 첫 재추정 시점의 학습 자료
  (종속변수가 2022년 첫 기준일까지 확정된 주)로 계산한다. 시험 구간 결과를 보고 바꾸지 않는다.
- 주식 수익률은 코스닥 가격지수 수익률, 현금 수익률은 t일 CD 91일물 금리 ÷ 100 ÷ 52다.
- 거래비용은 비중이 바뀐 만큼에 편도 0.25%를 뺀다. 시험 구간 시작 직전 비중은 주식 100%로 본다.
"""
import numpy as np
import pandas as pd

from common import C, load_weekly, md_table, setup_plot, write_part


def backtest(probs, ret, cash_ret, threshold, cash_weight=C.CASH_WEIGHT, cost=C.TRANSACTION_COST):
    if probs is None:                                   # 항상 주식 100%
        w = np.ones(len(ret))
    elif np.isscalar(probs):                            # 고정 비중(참고용)
        w = np.full(len(ret), float(probs))
    else:
        w = np.where(np.asarray(probs) > threshold, 1 - cash_weight, 1.0)
    prev = np.r_[1.0, w[:-1]]
    turn = np.abs(w - prev)
    r = w * ret + (1 - w) * cash_ret - turn * cost
    return r, w, int((turn > 0).sum())


def perf(r, cash_ret, n_changes, w):
    n = len(r)
    wealth = np.cumprod(1 + r)
    cum = wealth[-1] - 1
    ex = r - cash_ret
    dd = wealth / np.maximum.accumulate(np.r_[1.0, wealth])[1:] - 1
    return dict(누적수익률=cum, 연율화수익률=(1 + cum) ** (C.WEEKS_PER_YEAR / n) - 1,
                연율화변동성=r.std(ddof=1) * np.sqrt(C.WEEKS_PER_YEAR),
                샤프지수=ex.mean() / ex.std(ddof=1) * np.sqrt(C.WEEKS_PER_YEAR),
                최대낙폭=dd.min(), 현금비중_변경횟수=n_changes, 평균_주식비중=w.mean())


def load_inputs(pred_file="main_predictions.csv"):
    preds = pd.read_csv(C.PREDICTIONS / pred_file, parse_dates=["date", "refit_date"])
    wk = load_weekly()[["date", "next_week_ret", "next_week_date", "cd91"]]
    d = preds.merge(wk, on="date", how="left")
    assert d["next_week_ret"].notna().all()
    return d, d["next_week_ret"].values, (d["cd91"] / 100 / C.WEEKS_PER_YEAR).values


def strategy_table(d, ret, cash, models, threshold, cash_weight=C.CASH_WEIGHT, static=True):
    rows, paths = [], {}
    r, w, n = backtest(None, ret, cash, threshold)
    rows.append(dict(전략="항상 주식 100%", **perf(r, cash, n, w)))
    paths["항상 주식 100%"] = r
    for m in models:
        r, w, n = backtest(d[m].values, ret, cash, threshold, cash_weight)
        name = f"{m} {C.MODEL_NAMES.get(m, m)} 규칙"
        rows.append(dict(전략=name, **perf(r, cash, n, w)))
        paths[name] = r
    if static:
        r, w, n = backtest(1 - cash_weight, ret, cash, threshold)
        name = f"참고: 항상 주식 {int(round((1 - cash_weight) * 100))}%"
        rows.append(dict(전략=name, **perf(r, cash, n, w)))
        paths[name] = r
    return pd.DataFrame(rows), paths


def main():
    plt = setup_plot()
    d, ret, cash = load_inputs()
    base = d["M0"].iloc[0]
    thr = C.THRESHOLD_MULTIPLE * base
    pf = pd.read_csv(C.TABLES / "forecast_performance.csv")
    cand = pf[pf["모형"] != "M0"]
    best = cand.loc[cand["브라이어"].idxmin(), "모형"]
    models = [best] if best == "M1" else [best, "M1"]
    tab, paths = strategy_table(d, ret, cash, models, thr)
    tab.to_csv(C.TABLES / "cash_rule_performance.csv", index=False, encoding="utf-8-sig")
    sig = {m: int((d[m] > thr).sum()) for m in models}
    # 신호가 켜진 기간(연속 구간)과 그 기간의 성과
    spans = []
    for m in models:
        on = (d[m] > thr).values
        i = 0
        while i < len(on):
            if on[i]:
                j = i
                while j + 1 < len(on) and on[j + 1]:
                    j += 1
                seg = slice(i, j + 1)
                spans.append(dict(모형=m, 시작=d["date"].iloc[i].date(), 끝=d["date"].iloc[j].date(), 주수=j - i + 1,
                                  최대확률=d[m].iloc[seg].max(), 기간_코스닥수익률=np.prod(1 + ret[seg]) - 1,
                                  기간_하락국면비율=d["y"].iloc[seg].mean()))
                i = j + 1
            else:
                i += 1
    spans = pd.DataFrame(spans)
    spans.to_csv(C.TABLES / "cash_rule_signal_spans.csv", index=False, encoding="utf-8-sig")

    fig, ax = plt.subplots(figsize=(10, 4))
    for k, r in paths.items():
        ax.plot(pd.to_datetime(d["next_week_date"]), np.cumprod(1 + r), label=k, lw=1.2)
    ax.axhline(1, color="gray", lw=0.6)
    ax.set_title(f"시험 구간 누적 자산(임계값 {thr:.3f}, 현금비중 {int(C.CASH_WEIGHT * 100)}%)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(C.FIGURES / "fig6_cash_rule_wealth.png", dpi=200)
    plt.close(fig)

    txt = f"""
## 7단계: 현금비중 규칙

- 학습 구간 기준 하락 비율은 {base:.4f}이고, 임계값은 그 2배인 {thr:.4f}다.
- 시험 구간 브라이어 점수가 가장 좋은 모형(M0 제외)은 {best}다. M0은 항상 기준 하락 비율을 예측하므로 임계값을 넘지 않는다. 이 모형 선택에는 시험 구간 성과가 쓰였다는 점(명세 8.3의 정의)을 함께 밝힌다.
- 신호가 켜진 주의 수: {', '.join(f'{m} {n}주' for m, n in sig.items())} (시험 구간 {len(d)}주 중).
- 거래비용은 편도 {C.TRANSACTION_COST:.2%}, 현금 수익률은 CD 91일물 금리다. 마지막 행의 고정 비중 전략은 명세의 비교 대상이 아니며, 성과가 신호 덕분인지 평균 주식비중이 낮아진 덕분인지 가르기 위한 참고 기준이다.

{md_table(tab)}

신호가 켜진 기간이다. 기간 코스닥수익률은 신호가 켜진 주들의 다음 주 수익률을 이어 붙인 값이다.

{md_table(spans) if len(spans) else '없음'}

그림: `fig6_cash_rule_wealth.png`
"""
    write_part("s07", txt)
    print(txt)


if __name__ == "__main__":
    main()
