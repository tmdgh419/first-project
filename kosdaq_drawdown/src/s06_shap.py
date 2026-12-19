"""6단계: SHAP 해석.

시험 구간 브라이어 점수가 가장 좋은 나무 모형(M4 또는 M5)을 고르고,
마지막 재추정 시점의 모형으로 시험 구간 관측치의 SHAP 값을 계산한다(TreeExplainer).
SHAP 값은 변수가 예측을 얼마나 움직였는지 보여 줄 뿐 인과효과가 아니다.
"""
import joblib
import numpy as np
import pandas as pd
import shap

from common import C, load_weekly, md_table, setup_plot, write_part
from s03_describe import LABELS


def shap_matrix(model, X):
    sv = shap.TreeExplainer(model).shap_values(X)
    if isinstance(sv, list):                 # 분류 모형: 클래스별 목록이면 1(하락) 클래스를 쓴다
        sv = sv[1]
    sv = np.asarray(sv)
    if sv.ndim == 3:
        sv = sv[:, :, 1]
    return sv


def main():
    plt = setup_plot()
    perf = pd.read_csv(C.TABLES / "forecast_performance.csv")
    trees = perf[perf["모형"].isin(["M4", "M5"])]
    best = trees.loc[trees["브라이어"].idxmin(), "모형"]
    final = joblib.load(C.PREDICTIONS / "main_final_models.joblib")
    model = final["models"][best]
    df = load_weekly()
    te = df[df["date"] >= C.TEST_START].reset_index(drop=True)
    X = te[C.FEATURES]
    sv = shap_matrix(model, X)
    unit = "확률" if best == "M4" else "로그 오즈"

    imp = pd.DataFrame({"variable": C.FEATURES, "변수": [LABELS[c] for c in C.FEATURES],
                        "평균_절댓값_SHAP": np.abs(sv).mean(0)}).sort_values("평균_절댓값_SHAP", ascending=False)
    imp.to_csv(C.TABLES / "shap_importance.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(sv, columns=C.FEATURES).assign(date=te["date"]).to_csv(
        C.TABLES / "shap_values_test.csv", index=False, encoding="utf-8-sig")

    Xl = X.rename(columns=LABELS)
    shap.summary_plot(sv, Xl, show=False, max_display=10)
    fig = plt.gcf()
    fig.axes[0].set_xlabel(f"SHAP 값(하락 확률 예측에 대한 영향, {unit})")
    if len(fig.axes) > 1:
        fig.axes[1].set_ylabel("변수 값(파랑: 낮음, 빨강: 높음)")
    fig.suptitle(f"SHAP 요약 그림: {best} {C.MODEL_NAMES[best]}(단위: {unit})", fontsize=11)
    fig.tight_layout()
    fig.savefig(C.FIGURES / "fig4_shap_summary.png", dpi=200)
    plt.close(fig)

    top3 = imp["variable"].tolist()[:3]
    dep_vars = top3 + [v for v in ["vkospi", "credit_spread"] if v not in top3]
    fig, axes = plt.subplots(1, len(dep_vars), figsize=(3.6 * len(dep_vars), 3.4))
    bins_rows = []
    for ax, v in zip(np.atleast_1d(axes), dep_vars):
        j = C.FEATURES.index(v)
        ax.scatter(X[v], sv[:, j], s=10, color="tab:blue", alpha=0.7)
        ax.axhline(0, color="gray", lw=0.8)
        ax.set_xlabel(LABELS[v])
        ax.set_ylabel(f"SHAP 값({unit})")
        # 비선형성 확인: 시험 구간 값을 5분위로 나눠 구간별 평균 SHAP 값을 본다
        q = pd.qcut(X[v], 5, duplicates="drop")
        g = pd.DataFrame({"bin": q, "shap": sv[:, j], "x": X[v]}).groupby("bin", observed=True)
        for b, r in g:
            bins_rows.append(dict(variable=v, 변수=LABELS[v], 구간=str(b), 구간_평균값=r["x"].mean(),
                                  평균_SHAP=r["shap"].mean(), 관측치=len(r)))
    fig.suptitle(f"SHAP 의존도 그림: {best}", fontsize=11)
    fig.tight_layout()
    fig.savefig(C.FIGURES / "fig5_shap_dependence.png", dpi=200)
    plt.close(fig)
    bins = pd.DataFrame(bins_rows)
    bins.to_csv(C.TABLES / "shap_bins.csv", index=False, encoding="utf-8-sig")

    txt = f"""
## 6단계: SHAP 해석

- 시험 구간 브라이어 점수가 더 작은 나무 모형은 {best}({C.MODEL_NAMES[best]})다. 마지막 재추정 시점({final['refit_date'].date()})의 모형으로 시험 구간 {len(te)}주의 SHAP 값을 계산했다. 단위는 {unit}다.
- SHAP 값은 변수가 예측 확률을 얼마나 움직였는지 보여 준다. 인과효과를 뜻하지 않는다.

변수별 평균 절댓값 SHAP 값이다.

{md_table(imp[['변수', '평균_절댓값_SHAP']])}

의존도 그림 변수({', '.join(LABELS[v] for v in dep_vars)})의 5분위 구간별 평균 SHAP 값이다. 구간 사이에서 값이 갑자기 바뀌면 비선형 효과로 본다.

{md_table(bins[['변수', '구간', '구간_평균값', '평균_SHAP', '관측치']])}

그림: `fig4_shap_summary.png`, `fig5_shap_dependence.png`
"""
    write_part("s06", txt)
    print(txt)


if __name__ == "__main__":
    main()
