"""보고서에 들어갈 숫자를 outputs/ 표에서 읽어 report_data.json으로 모은다.

보고서(build_report.js)는 이 파일의 값만 쓴다. 손으로 옮겨 적은 숫자는 없다.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

T = C.TABLES


def rd(name):
    return pd.read_csv(T / name, encoding="utf-8-sig")


def f(x, d=4):
    return f"{x:.{d}f}"


def pct(x, d=2):
    return f"{x * 100:.{d}f}%"


def rows(df, spec):
    """spec: [(열 이름, 형식 함수)] → 문자열 2차원 목록"""
    return [[fn(r[c]) for c, fn in spec] for r in df.to_dict(orient="records")]


S = str
F4 = lambda x: f(x, 4)  # noqa: E731
F3 = lambda x: f(x, 3)  # noqa: E731
P2 = lambda x: pct(x, 2)  # noqa: E731
I0 = lambda x: f"{int(x)}"  # noqa: E731

out = {}
wk = pd.read_csv(C.PROCESSED / "weekly_dataset.csv", parse_dates=["date"])
tr = wk["date"] < C.TEST_START
preds = pd.read_csv(C.PREDICTIONS / "main_predictions.csv", parse_dates=["date"])
out["sample"] = dict(
    n=len(wk), start=str(wk["date"].min().date()), end=str(wk["date"].max().date()),
    n_train=int(tr.sum()), n_test=int((~tr).sum()),
    base=pct(wk["y"].mean()), base_train=pct(wk.loc[tr, "y"].mean()), base_test=pct(wk.loc[~tr, "y"].mean()),
    n_pos=int(wk["y"].sum()), first_refit_base=f(preds["M0"].iloc[0]),
    threshold=f(C.THRESHOLD_MULTIPLE * preds["M0"].iloc[0]),
    test_pos=int(preds["y"].sum()), test_rate=f(preds["y"].mean()),
)
sel = rd("main_selected_params.csv")
out["sample"].update(n_refit=len(sel), first_refit=str(sel["refit_date"].iloc[0]),
                     last_refit=str(sel["refit_date"].iloc[-1]), first_train_n=int(sel["n_train"].iloc[0]),
                     first_train_end=str(sel["last_train"].iloc[0]))

br = rd("base_rates.csv")
out["base_rates"] = rows(br, [("종속변수", S), ("전체", P2), ("학습", P2), ("시험", P2), ("전체_건수", S)])

ds = rd("descriptive_stats.csv")
out["desc"] = rows(ds, [("변수", S), ("mean", F3), ("std", F3), ("min", F3), ("50%", F3), ("max", F3)])
mb = rd("mean_by_target_train.csv")
labels = dict(zip(ds["variable"], ds["변수"]))
mb["변수"] = mb.iloc[:, 0].map(labels)
mb["차이"] = mb["y=1 평균"] - mb["y=0 평균"]
out["mean_by_target"] = rows(mb, [("변수", S), ("y=0 평균", F4), ("y=1 평균", F4), ("차이", F4)])

pf = rd("forecast_performance.csv")
out["perf"] = rows(pf, [("모형", S), ("이름", S), ("AUC", F4), ("브라이어", F4), ("로그손실", F4), ("정확도", F4)])
P = pf.set_index("모형")
const = np.mean((preds["y"].mean() - preds["y"]) ** 2)
out["perf_s"] = {m: {k: f(P.loc[m, k]) for k in ["AUC", "브라이어", "로그손실", "정확도"]} for m in P.index}
out["perf_s"]["best"] = P["브라이어"].idxmin()
out["perf_s"]["const_brier"] = f(const)
out["perf_s"]["best_auc"] = P["AUC"].idxmax()
out["perf_s"]["beat_const"] = [m for m in P.index if P.loc[m, "브라이어"] < const]

dm = rd("dm_test.csv")
out["dm"] = rows(dm, [("기준모형", S), ("비교모형", S), ("평균손실차이", F4), ("검정통계량", F3), ("p값", F3)])
D = dm.set_index(["기준모형", "비교모형"])
out["dm_s"] = {f"{a}_{b}": dict(d=f(r["평균손실차이"]), t=f(r["검정통계량"], 3), p=f(r["p값"], 3))
               for (a, b), r in D.iterrows()}

by = rd("brier_by_year.csv")
out["by_year"] = rows(by, [("연도", S), ("주수", I0), ("하락비율", F3)] + [(m, F4) for m in C.MODELS])
B = by.set_index(by["연도"].astype(str))
out["by_year_s"] = {y: {k: f(B.loc[y, k]) for k in ["하락비율"] + C.MODELS} for y in B.index}

fq = rd("main_selected_params_freq.csv")
out["param_freq"] = rows(fq, [("모형", S), ("하이퍼파라미터", S), ("선택_횟수", I0)])

si = rd("shap_importance.csv")
out["shap_imp"] = rows(si, [("변수", S), ("평균_절댓값_SHAP", F4)])
out["shap_top"] = si["변수"].tolist()[:3]
out["shap_vals"] = {r["variable"]: f(r["평균_절댓값_SHAP"]) for _, r in si.iterrows()}
sb = rd("shap_bins.csv")
out["shap_bins"] = rows(sb, [("변수", S), ("구간_평균값", F3), ("평균_SHAP", F4), ("관측치", I0)])
out["shap_bins_raw"] = {v: g[["구간_평균값", "평균_SHAP"]].round(4).values.tolist() for v, g in sb.groupby("variable")}
trees = pf[pf["모형"].isin(["M4", "M5"])]
out["shap_model"] = trees.loc[trees["브라이어"].idxmin(), "모형"]

cr = rd("cash_rule_performance.csv")
out["cash"] = rows(cr, [("전략", S), ("누적수익률", P2), ("연율화수익률", P2), ("연율화변동성", P2),
                        ("샤프지수", F3), ("최대낙폭", P2), ("현금비중_변경횟수", I0), ("평균_주식비중", P2)])
out["cash_s"] = [{k: (pct(r[k]) if k in ["누적수익률", "연율화수익률", "연율화변동성", "최대낙폭", "평균_주식비중"]
                      else f(r[k], 3) if k == "샤프지수" else str(r[k])) for k in cr.columns} for _, r in cr.iterrows()]
sp = rd("cash_rule_signal_spans.csv")
out["spans"] = rows(sp, [("모형", S), ("시작", S), ("끝", S), ("주수", I0), ("최대확률", F3),
                         ("기간_코스닥수익률", P2), ("기간_하락국면비율", P2)])

# 강건성
def maybe(name):
    return (T / name).exists()


if maybe("robust_rolling_ensemble.csv"):
    rr = rd("robust_rolling_ensemble.csv")
    out["rob_roll"] = rows(rr, [("설정", S), ("모형", S), ("AUC", F4), ("브라이어", F4), ("로그손실", F4)])
    R = rr.set_index(["설정", "모형"])
    out["rob_roll_s"] = {f"{a}|{b}": dict(AUC=f(r["AUC"]), 브라이어=f(r["브라이어"])) for (a, b), r in R.iterrows()}
    de = rd("robust_dm_ensemble.csv")
    out["rob_dm_ens"] = rows(de, [("기준모형", S), ("비교모형", S), ("평균손실차이", F4), ("검정통계량", F3), ("p값", F3)])
    ex = rd("robust_excl2026.csv")
    out["rob_ex"] = rows(ex, [("모형", S), ("AUC", F4), ("브라이어", F4), ("로그손실", F4)])
    out["rob_ex_s"] = {r["모형"]: dict(AUC=f(r["AUC"]), 브라이어=f(r["브라이어"])) for _, r in ex.iterrows()}
    out["rob_ex_s"]["best"] = ex.loc[ex["브라이어"].idxmin(), "모형"]
    exd = rd("robust_excl2026_dm.csv")
    out["rob_ex_dm"] = rows(exd, [("기준모형", S), ("비교모형", S), ("평균손실차이", F4), ("검정통계량", F3), ("p값", F3)])
    out["rob_ex_dm_minp"] = f(exd["p값"].min(), 3)
    sub = preds[preds["date"] < "2026-01-01"]
    out["rob_ex_n"] = len(sub)
    out["rob_ex_rate"] = f(sub["y"].mean())
    gd = rd("robust_grid_distribution.csv")
    out["rob_grid"] = rows(gd, [("모형", S), ("조합수", I0), ("브라이어_최소", F4), ("브라이어_중앙값", F4),
                                ("브라이어_최대", F4), ("AUC_최소", F4), ("AUC_중앙값", F4), ("AUC_최대", F4),
                                ("M0보다_좋은_조합수", I0)])
    G = gd.set_index("모형")
    out["rob_grid_s"] = {m: {k: (f(G.loc[m, k]) if "브라이어" in k or "AUC" in k else str(int(G.loc[m, k])))
                             for k in G.columns} for m in G.index}
    ga = rd("robust_grid_all.csv")
    out["rob_grid_below_m1"] = int((ga["브라이어"] < P.loc["M1", "브라이어"]).sum())
    out["rob_grid_total"] = len(ga)
    rt = rd("robust_targets.csv")
    out["rob_tgt"] = rows(rt, [("종속변수", S), ("시험_하락비율", F3), ("모형", S), ("AUC", F4), ("브라이어", F4), ("로그손실", F4)])
    out["rob_tgt_best"] = {t: g.loc[g["브라이어"].idxmin(), "모형"] for t, g in rt.groupby("종속변수")}
    out["rob_tgt_s"] = {f"{t}|{m}": dict(AUC=f(r["AUC"]), 브라이어=f(r["브라이어"]))
                        for (t, m), r in rt.set_index(["종속변수", "모형"]).iterrows()}
    rtd = rd("robust_targets_dm.csv")
    sig = rtd[rtd["p값"] < 0.10]
    out["rob_tgt_dm_sig"] = rows(sig, [("종속변수", S), ("기준모형", S), ("비교모형", S), ("평균손실차이", F4),
                                       ("검정통계량", F3), ("p값", F3)])
    rc = rd("robust_cash_rule.csv")
    out["rob_cash"] = rows(rc, [("임계값_배수", lambda x: f"{x:.1f}"), ("현금비중", lambda x: f"{x:.0%}"), ("전략", S),
                                ("누적수익률", P2), ("샤프지수", F3), ("최대낙폭", P2), ("현금비중_변경횟수", I0),
                                ("평균_주식비중", P2)])
    out["rob_cash_raw"] = rc.round(6).to_dict(orient="records")

# 보조 숫자: 학습 구간(2022년 이전) 주별 VKOSPI 최댓값과, 시험 구간에서 그 값을 넘은 주 수
vk_tr_max = wk.loc[tr, "vkospi"].max()
te = wk.loc[~tr]
out["vk"] = dict(train_max=f(vk_tr_max, 2), train_max_date=str(wk.loc[wk.loc[tr, "vkospi"].idxmax(), "date"].date()),
                 test_above=int((te["vkospi"] > vk_tr_max).sum()), test_max=f(te["vkospi"].max(), 2),
                 test_max_date=str(te.loc[te["vkospi"].idxmax(), "date"].date()),
                 above_rate=f(te.loc[te["vkospi"] > vk_tr_max, "y"].mean()) if (te["vkospi"] > vk_tr_max).any() else "-")
# 본문 서술용 보조 숫자
y26 = wk[wk["date"].dt.year == 2026]
out["k26"] = dict(max=f(y26["close"].max(), 0), max_date=str(y26.loc[y26["close"].idxmax(), "date"].date()),
                  min=f(y26["close"].min(), 0), min_date=str(y26.loc[y26["close"].idxmin(), "date"].date()),
                  drop=pct(1 - y26["close"].min() / y26["close"].max(), 1))
yr = wk.groupby(wk["date"].dt.year)["y"].mean()
out["top_years"] = [str(y) for y in sorted(yr.nlargest(5).index)]
out["top_years_rate"] = {str(y): pct(v, 1) for y, v in yr.items()}
cor = pd.read_csv(T / "correlation.csv", index_col=0, encoding="utf-8-sig")
pairs = sorted([(a, b, cor.loc[a, b]) for i, a in enumerate(cor.index) for b in cor.index[i + 1:]],
               key=lambda x: -abs(x[2]))[:2]
out["corr_top"] = [dict(a=labels[a], b=labels[b], r=f(r, 2)) for a, b, r in pairs]
mbi = mb.set_index(mb.columns[0])
out["mb_diff"] = {k: f(mbi.loc[k, "차이"], 3) for k in mbi.index}
out["vk_q80"] = f(te["vkospi"].quantile(0.8), 1)
out["eq_diff"] = f((1 - cr.iloc[1]["평균_주식비중"]) * 100, 1)
out["span1_ret"] = pct(sp.iloc[0]["기간_코스닥수익률"]) if len(sp) else "-"
out["span_weeks"] = int(sp["주수"].sum()) if len(sp) else 0
out["rate_pp"] = dict(test=pct(preds["y"].mean(), 0), train=pct(preds["M0"].iloc[0], 0))
# 신용스프레드: 시험 구간 최댓값 시점, 마지막 재추정 학습 자료의 5분위별 하락 비율
cs_max = te.loc[te["credit_spread"].idxmax()]
out["cs"] = dict(max=f(cs_max["credit_spread"], 2), max_date=str(cs_max["date"].date()))
last_T = pd.Timestamp(sel["refit_date"].iloc[-1])
ftr = wk[pd.to_datetime(wk["target_end_date"]) <= last_T]
q = pd.qcut(ftr["credit_spread"], 5)
g = ftr.groupby(q, observed=True).agg(평균=("credit_spread", "mean"), 하락비율=("y", "mean"), 주=("y", "size"))
out["cs_train_q"] = [[f(r["평균"], 2), pct(r["하락비율"], 1), int(r["주"])] for _, r in g.iterrows()]

# 그림 크기(가로·세로 픽셀)
from PIL import Image  # noqa: E402
out["fig"] = {p.stem: list(Image.open(p).size) for p in sorted(C.FIGURES.glob("*.png"))}
for p in sorted((Path(__file__).parent / "figures").glob("*.png")):   # 연구 설계도
    out["fig"][p.stem] = list(Image.open(p).size)

(Path(__file__).parent / "report_data.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print("report_data.json 저장")
