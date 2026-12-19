"""3단계: 기술통계, 하락 국면 음영 그림, 상관관계."""
import numpy as np
import pandas as pd

from common import C, load_weekly, md_table, setup_plot, write_part

LABELS = {
    "vkospi": "VKOSPI", "vix": "VIX", "kosdaq_rvol20": "코스닥 실현변동성",
    "term_spread": "장단기 금리차", "credit_spread": "신용스프레드", "usdkrw_chg4w": "환율 4주 변화율",
    "foreign_flow_4w": "외국인 순매수 비율", "margin_chg4w": "신용융자 4주 변화율",
    "kosdaq_ma20_gap": "20일 이동평균 괴리", "kosdaq_ret4w": "코스닥 4주 수익률",
}


def shade(ax, dates, y, color="tab:red", alpha=0.18):
    """y=1인 주를 음영으로 칠한다(한 주 폭)."""
    dates = pd.to_datetime(dates)
    for d, v in zip(dates, y):
        if v == 1:
            ax.axvspan(d - pd.Timedelta(days=3.5), d + pd.Timedelta(days=3.5), color=color, alpha=alpha, lw=0)


def main():
    plt = setup_plot()
    df = load_weekly()
    cols = C.FEATURES + ["y"]
    tr = df["date"] < C.TEST_START
    desc = df[cols].describe().T[["count", "mean", "std", "min", "50%", "max"]]
    desc.insert(0, "변수", [LABELS.get(c, "종속변수 y") for c in desc.index])
    desc.index.name = "variable"
    desc.to_csv(C.TABLES / "descriptive_stats.csv", encoding="utf-8-sig")

    # 하락 국면 여부에 따른 평균 비교(학습 구간)
    grp = df[tr].groupby("y")[C.FEATURES].mean().T
    grp.columns = ["y=0 평균", "y=1 평균"]
    grp.to_csv(C.TABLES / "mean_by_target_train.csv", encoding="utf-8-sig")

    corr = df[C.FEATURES].corr()
    corr.to_csv(C.TABLES / "correlation.csv", encoding="utf-8-sig")

    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(df["date"], df["close"], color="black", lw=1)
    shade(ax, df["date"], df["y"])
    ax.axvline(pd.Timestamp(C.TEST_START), color="tab:blue", ls="--", lw=1)
    ax.set_title("코스닥 지수와 향후 20거래일 내 −5% 이상 하락 국면(음영)")
    ax.set_ylabel("코스닥 지수")
    ax.text(pd.Timestamp(C.TEST_START), ax.get_ylim()[1] * 0.97, " 시험 구간 시작", color="tab:blue", va="top")
    fig.tight_layout()
    fig.savefig(C.FIGURES / "fig1_kosdaq_drawdown_shading.png", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.5, 6.5))
    im = ax.imshow(corr.values, cmap="RdBu_r", vmin=-1, vmax=1)
    lab = [LABELS[c] for c in corr.columns]
    ax.set_xticks(range(len(lab)), lab, rotation=60, ha="right")
    ax.set_yticks(range(len(lab)), lab)
    for i in range(len(lab)):
        for j in range(len(lab)):
            ax.text(j, i, f"{corr.values[i, j]:.2f}", ha="center", va="center", fontsize=7)
    fig.colorbar(im, ax=ax, shrink=0.8)
    ax.set_title("설명변수 상관계수(전체 표본)")
    fig.tight_layout()
    fig.savefig(C.FIGURES / "fig2_correlation.png", dpi=200)
    plt.close(fig)

    # 상관이 큰 쌍
    pairs = []
    for i, a in enumerate(C.FEATURES):
        for b in C.FEATURES[i + 1:]:
            pairs.append((a, b, corr.loc[a, b]))
    pairs = sorted(pairs, key=lambda x: -abs(x[2]))[:5]
    top = "\n".join(f"- {LABELS[a]} – {LABELS[b]}: {r:.2f}" for a, b, r in pairs)

    d2 = desc.reset_index()[["변수", "mean", "std", "min", "50%", "max"]]
    g2 = grp.reset_index().rename(columns={"index": "variable"})
    txt = f"""
## 3단계: 기술통계와 상관관계

표본 {len(df)}주의 기술통계다(`outputs/tables/descriptive_stats.csv`).

{md_table(d2)}

학습 구간에서 하락 국면(y=1) 여부에 따른 설명변수 평균이다.

{md_table(g2)}

절댓값이 큰 상관계수 상위 5개다.

{top}

그림: `fig1_kosdaq_drawdown_shading.png`, `fig2_correlation.png`
"""
    write_part("s03", txt)
    print(txt)


if __name__ == "__main__":
    main()
