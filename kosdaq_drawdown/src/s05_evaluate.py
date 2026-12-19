"""5단계: 예측 평가(AUC, 브라이어 점수, 로그 손실, 정확도)와 수정 DM 검정."""
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

from common import C, md_table, setup_plot, write_part
from s03_describe import shade


def metrics(y, p):
    pc = np.clip(p, C.PROB_CLIP, 1 - C.PROB_CLIP)
    auc = roc_auc_score(y, p) if len(np.unique(p)) > 1 else 0.5
    return dict(AUC=auc, 브라이어=np.mean((p - y) ** 2),
                로그손실=-np.mean(y * np.log(pc) + (1 - y) * np.log(1 - pc)),
                정확도=np.mean((p > 0.5).astype(int) == y))


def nw_lrv(d, lags):
    """Newey-West(바틀렛 가중치) 장기분산."""
    d = d - d.mean()
    T = len(d)
    v = np.dot(d, d) / T
    for k in range(1, lags + 1):
        w = 1 - k / (lags + 1)
        v += 2 * w * np.dot(d[k:], d[:-k]) / T
    return v


def modified_dm(loss_a, loss_b, h=C.HORIZON_WEEKS, lags=C.DM_NW_LAGS):
    """d = loss_a − loss_b. 음수이면 a의 손실이 더 작다.
    Harvey, Leybourne and Newbold(1997) 보정 계수를 곱하고 t(T−1) 분포로 p값을 구한다."""
    d = np.asarray(loss_a) - np.asarray(loss_b)
    T = len(d)
    dm = d.mean() / np.sqrt(nw_lrv(d, lags) / T)
    corr = np.sqrt((T + 1 - 2 * h + h * (h - 1) / T) / T)
    stat = corr * dm
    p = 2 * stats.t.sf(abs(stat), df=T - 1)
    return d.mean(), stat, p


def evaluate(preds, models):
    y = preds["y"].values
    rows = [dict(모형=m, 이름=C.MODEL_NAMES.get(m, m), **metrics(y, preds[m].values)) for m in models]
    return pd.DataFrame(rows)


def dm_table(preds, models, benches=C.DM_BENCHMARKS):
    y = preds["y"].values
    rows = []
    for b in benches:
        lb = (preds[b].values - y) ** 2
        for m in models:
            if m == b:
                continue
            lm = (preds[m].values - y) ** 2
            md, st, p = modified_dm(lm, lb)
            rows.append(dict(기준모형=b, 비교모형=m, 평균손실차이=md, 검정통계량=st, p값=p))
    return pd.DataFrame(rows)


def main():
    plt = setup_plot()
    preds = pd.read_csv(C.PREDICTIONS / "main_predictions.csv", parse_dates=["date", "refit_date"])
    perf = evaluate(preds, C.MODELS)
    # 참고: 시험 구간 실제 하락 비율을 상수로 쓴 예측(사후 정보이므로 비교 기준으로만 쓴다)
    const = metrics(preds["y"].values, np.full(len(preds), preds["y"].mean()))
    perf.to_csv(C.TABLES / "forecast_performance.csv", index=False, encoding="utf-8-sig")
    dm = dm_table(preds, C.MODELS)
    dm.to_csv(C.TABLES / "dm_test.csv", index=False, encoding="utf-8-sig")
    # 연도별 브라이어 점수: 성과가 특정 해에 몰렸는지 본다
    yr = preds.assign(연도=preds["date"].dt.year)
    by_year = yr.groupby("연도").apply(
        lambda g: pd.Series({"주수": len(g), "하락비율": g["y"].mean(),
                             **{m: np.mean((g[m] - g["y"]) ** 2) for m in C.MODELS}}),
        include_groups=False).reset_index()
    by_year[["주수"]] = by_year[["주수"]].astype(int)
    by_year["연도"] = by_year["연도"].astype(str)
    by_year.to_csv(C.TABLES / "brier_by_year.csv", index=False, encoding="utf-8-sig")

    fig, axes = plt.subplots(3, 2, figsize=(12, 8), sharex=True, sharey=True)
    for ax, m in zip(axes.ravel(), C.MODELS):
        shade(ax, preds["date"], preds["y"])
        ax.plot(preds["date"], preds[m], color="black", lw=1)
        ax.set_title(f"{m} {C.MODEL_NAMES[m]}", fontsize=10)
        ax.set_ylim(0, 1)
    fig.suptitle("시험 구간 예측 확률(선)과 실제 하락 국면(음영)")
    fig.tight_layout()
    fig.savefig(C.FIGURES / "fig3_test_probabilities.png", dpi=200)
    plt.close(fig)

    best = perf.loc[perf["브라이어"].idxmin(), "모형"]
    txt = f"""
## 5단계: 예측 평가

시험 구간 {len(preds)}주, 실제 하락 비율 {preds['y'].mean():.4f}({preds['y'].sum()}주)다. 브라이어 점수와 로그 손실은 작을수록, AUC는 클수록 좋다.

{md_table(perf)}

- 브라이어 점수가 가장 작은 모형은 {best}({C.MODEL_NAMES[best]})다.
- 참고로 시험 구간의 실제 하락 비율({preds['y'].mean():.4f})을 모든 주에 똑같이 예측하면 브라이어 점수는 {const['브라이어']:.4f}, 로그 손실은 {const['로그손실']:.4f}다. 이 값은 사후 정보를 쓴 것이라 모형이 아니며, 비교 기준으로만 쓴다.

연도별 브라이어 점수다.

{md_table(by_year)}

수정 DM 검정(h=4, Newey-West 시차 3)의 결과다. 평균손실차이는 비교모형의 브라이어 손실에서 기준모형의 손실을 뺀 값이며, 음수이면 비교모형이 더 정확하다.

{md_table(dm)}

그림: `fig3_test_probabilities.png`
"""
    write_part("s05", txt)
    print(txt)


if __name__ == "__main__":
    main()
