"""4단계: 6개 모형(M0~M5)의 표본 외 예측.

- 시험 구간(2022년 이후)에서 4주마다 모형을 다시 추정한다(확장 추정구간).
- 재추정 시점 T에서는 종속변수가 T일까지 모두 확정된 주(target_end_date <= T)만 학습에 쓴다.
- 하이퍼파라미터는 학습 자료 안에서 hv-블록 교차검증(5블록, 앞뒤 4주 제외, 브라이어 점수 평균)으로 고른다.
- 표준화 기준값은 학습 자료(교차검증에서는 학습 블록)로만 계산한다.
- 격자의 모든 조합에 대한 시험 구간 예측도 저장한다(강건성 점검 8.4-3용).
"""
import itertools
import time

import joblib
import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from common import C, load_weekly, md_table, setup_dirs, write_part

TUNED = {"M3": C.LASSO_GRID, "M4": C.RF_GRID, "M5": C.GB_GRID}


def grid_list(grid):
    keys = list(grid)
    return [dict(zip(keys, v)) for v in itertools.product(*[grid[k] for k in keys])]


def make_model(name, params=None):
    params = params or {}
    if name == "M1" or name == "M2":
        return make_pipeline(StandardScaler(), LogisticRegression(**C.LOGIT_FIXED))
    if name == "M3":
        return make_pipeline(StandardScaler(),
                             LogisticRegression(**C.LASSO_FIXED, alpha=1.0 / params["C"], random_state=C.SEED))
    if name == "M4":
        return RandomForestClassifier(**C.RF_FIXED, **params, random_state=C.SEED)
    if name == "M5":
        return GradientBoostingClassifier(**C.GB_FIXED, **params, random_state=C.SEED)
    raise ValueError(name)


def cols_of(name):
    return ["vkospi"] if name == "M1" else C.FEATURES


def fit_predict(name, params, Xtr, ytr, Xte):
    m = make_model(name, params)
    m.fit(Xtr, ytr)
    return m.predict_proba(Xte)[:, 1], m


def hv_folds(n):
    """연속된 5개 블록. 평가 블록 앞뒤 CV_GAP_WEEKS주를 학습에서 뺀다."""
    edges = np.linspace(0, n, C.CV_BLOCKS + 1).astype(int)
    idx = np.arange(n)
    for b in range(C.CV_BLOCKS):
        lo, hi = edges[b], edges[b + 1]
        val = idx[lo:hi]
        train = idx[(idx < lo - C.CV_GAP_WEEKS) | (idx >= hi + C.CV_GAP_WEEKS)]
        yield train, val


def cv_brier(name, params, X, y):
    scores = []
    for tr, va in hv_folds(len(y)):
        p, _ = fit_predict(name, params, X[tr], y[tr], X[va])
        scores.append(np.mean((p - y[va]) ** 2))
    return float(np.mean(scores))


def one_refit(df, target, k, test_idx, window):
    """재추정 시점 하나: 학습, 하이퍼파라미터 선택, 다음 4주 예측."""
    T = df.loc[test_idx[k], "date"]
    pred_rows = test_idx[k:k + C.REFIT_EVERY_WEEKS]
    tr_mask = df["target_end_date"] <= T
    tr = df.index[tr_mask]
    if window == "rolling":
        tr = tr[-C.ROLLING_WINDOW_WEEKS:]
    y = df.loc[tr, target].values.astype(int)
    out = pd.DataFrame({"date": df.loc[pred_rows, "date"].values, "refit_date": T,
                        "y": df.loc[pred_rows, target].values})
    out["M0"] = y.mean()
    log = dict(refit_date=T.date(), n_train=len(tr), first_train=df.loc[tr[0], "date"].date(),
               last_train=df.loc[tr[-1], "date"].date(), train_base_rate=y.mean())
    grid_rows = []
    models = {}
    for name in ["M1", "M2"]:
        X = df.loc[tr, cols_of(name)].values
        Xte = df.loc[pred_rows, cols_of(name)].values
        out[name], models[name] = fit_predict(name, None, X, y, Xte)
    for name, grid in TUNED.items():
        X = df.loc[tr, C.FEATURES].values
        Xte = df.loc[pred_rows, C.FEATURES].values
        best, best_s = None, np.inf
        for gi, params in enumerate(grid_list(grid)):
            s = cv_brier(name, params, X, y)
            p, m = fit_predict(name, params, X, y, Xte)
            for d, pp, yy in zip(out["date"], p, out["y"]):
                grid_rows.append(dict(model=name, combo=gi, params=str(params), date=d, refit_date=T,
                                      y=yy, prob=pp, cv_brier=s))
            if s < best_s:
                best, best_s, best_p, best_m = params, s, p, m
        out[name] = best_p
        models[name] = best_m
        log[f"{name}_params"] = str(best)
        log[f"{name}_cv_brier"] = best_s
    final = None
    if k + C.REFIT_EVERY_WEEKS >= len(test_idx):          # 마지막 재추정 시점
        final = dict(models=models, X_train=df.loc[tr, C.FEATURES].reset_index(drop=True),
                     refit_date=T)
    return out, log, pd.DataFrame(grid_rows), final


def run(target="y", window="expanding", tag="main"):
    setup_dirs()
    df = load_weekly()
    test_idx = df.index[df["date"] >= C.TEST_START].values
    ks = list(range(0, len(test_idx), C.REFIT_EVERY_WEEKS))
    t0 = time.time()
    res = Parallel(n_jobs=C.N_JOBS, verbose=0)(
        delayed(one_refit)(df, target, k, test_idx, window) for k in ks)
    preds = pd.concat([r[0] for r in res], ignore_index=True)
    logs = pd.DataFrame([r[1] for r in res])
    grid = pd.concat([r[2] for r in res], ignore_index=True)
    final = [r[3] for r in res if r[3] is not None][0]
    assert len(preds) == len(test_idx)
    preds.to_csv(C.PREDICTIONS / f"{tag}_predictions.csv", index=False, encoding="utf-8-sig")
    grid.to_csv(C.PREDICTIONS / f"{tag}_grid_predictions.csv", index=False, encoding="utf-8-sig")
    logs.to_csv(C.TABLES / f"{tag}_selected_params.csv", index=False, encoding="utf-8-sig")
    joblib.dump(final, C.PREDICTIONS / f"{tag}_final_models.joblib")
    print(f"[{tag}] {len(ks)}회 재추정, {time.time() - t0:.0f}초")
    return preds, logs


def main():
    preds, logs = run("y", "expanding", "main")
    freq = []
    for m in TUNED:
        vc = logs[f"{m}_params"].value_counts()
        for p, n in vc.items():
            freq.append(dict(모형=m, 하이퍼파라미터=p, 선택_횟수=n))
    freq = pd.DataFrame(freq)
    freq.to_csv(C.TABLES / "main_selected_params_freq.csv", index=False, encoding="utf-8-sig")
    first, last = logs.iloc[0], logs.iloc[-1]
    txt = f"""
## 4단계: 표본 외 예측(확장 추정구간)

- 시험 구간 {len(preds)}주에 대해 {len(logs)}번 재추정했다. 첫 재추정 시점은 {first['refit_date']}, 마지막은 {last['refit_date']}이다.
- 재추정 시점마다 종속변수가 그 날까지 확정된 주만 학습에 썼다. 첫 재추정의 학습 자료는 {first['first_train']} ~ {first['last_train']}의 {first['n_train']}주다.
- 첫 재추정 시점의 학습 자료 기준 하락 비율은 {first['train_base_rate']:.4f}다. 이 값이 현금비중 규칙 임계값의 기준이 된다.
- 예측 확률은 `outputs/predictions/main_predictions.csv`, 재추정 시점별 선택 하이퍼파라미터는 `outputs/tables/main_selected_params.csv`에 있다.

재추정 시점별로 선택된 하이퍼파라미터의 빈도다.

{md_table(freq, 0)}
"""
    write_part("s04", txt)
    print(txt)


if __name__ == "__main__":
    main()
