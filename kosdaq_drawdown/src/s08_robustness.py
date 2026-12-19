"""8단계: 부록용 강건성 점검(명세 8.4).

1. 이동 추정구간(최근 520주)
2. 예측결합: M2~M5 예측 확률의 단순평균
3. 하이퍼파라미터 격자 전체의 시험 구간 성과 분포
4. 하락 기준 −3%, −10%와 종속변수 정의 (가)
5. 현금비중 규칙의 임계값(1.5배, 2.5배)과 현금비중(50%)
"""
import pandas as pd

from common import C, md_table, write_part
from s04_forecast import run
from s05_evaluate import dm_table, evaluate, metrics
from s07_cash_rule import load_inputs, strategy_table

ENS = "ENS"
C.MODEL_NAMES[ENS] = "예측결합(M2~M5 평균)"


def add_ens(p):
    p[ENS] = p[["M2", "M3", "M4", "M5"]].mean(axis=1)
    return p


def load_or_run(target, window, tag):
    f = C.PREDICTIONS / f"{tag}_predictions.csv"
    if not f.exists():
        run(target, window, tag)
    return add_ens(pd.read_csv(f, parse_dates=["date", "refit_date"]))


def main():
    models = C.MODELS + [ENS]
    parts = []

    # 1·2. 기본 설정의 예측결합, 이동 추정구간
    main_p = add_ens(pd.read_csv(C.PREDICTIONS / "main_predictions.csv", parse_dates=["date", "refit_date"]))
    main_p.to_csv(C.PREDICTIONS / "main_predictions_with_ensemble.csv", index=False, encoding="utf-8-sig")
    t_main = evaluate(main_p, models).assign(설정="확장 추정구간(기본)")
    roll = load_or_run("y", "rolling", "rolling520")
    t_roll = evaluate(roll, models).assign(설정="이동 추정구간(520주)")
    t12 = pd.concat([t_main, t_roll])
    t12.to_csv(C.TABLES / "robust_rolling_ensemble.csv", index=False, encoding="utf-8-sig")
    dm_ens = dm_table(main_p, [ENS])
    dm_ens.to_csv(C.TABLES / "robust_dm_ensemble.csv", index=False, encoding="utf-8-sig")
    parts.append(f"""
### 8.1 이동 추정구간과 예측결합

{md_table(t12[['설정', '모형', 'AUC', '브라이어', '로그손실', '정확도']])}

예측결합의 수정 DM 검정(기본 설정)이다.

{md_table(dm_ens)}
""")

    # 추가 점검: 2026년을 뺀 시험 구간(2022~2025년). 성과가 한 해에 몰렸는지 본다(명세 밖 추가 항목).
    sub = main_p[main_p["date"] < "2026-01-01"].reset_index(drop=True)
    t_sub = evaluate(sub, models)
    t_sub.to_csv(C.TABLES / "robust_excl2026.csv", index=False, encoding="utf-8-sig")
    d_sub = dm_table(sub, models)
    d_sub.to_csv(C.TABLES / "robust_excl2026_dm.csv", index=False, encoding="utf-8-sig")
    parts.append(f"""
### 8.1-추가 2026년을 뺀 시험 구간(2022~2025년, {len(sub)}주)

명세에 없는 추가 점검이다. 연도별 브라이어 점수에서 2026년의 차이가 커서, 그해를 빼고 다시 평가했다. 이 구간의 실제 하락 비율은 {sub['y'].mean():.4f}다.

{md_table(t_sub[['모형', 'AUC', '브라이어', '로그손실', '정확도']])}

{md_table(d_sub)}
""")

    # 3. 격자 전체 분포
    g = pd.read_csv(C.PREDICTIONS / "main_grid_predictions.csv")
    rows = []
    for (m, combo, params), s in g.groupby(["model", "combo", "params"]):
        rows.append(dict(모형=m, 조합=combo, 하이퍼파라미터=params, **metrics(s["y"].values, s["prob"].values)))
    gt = pd.DataFrame(rows)
    gt.to_csv(C.TABLES / "robust_grid_all.csv", index=False, encoding="utf-8-sig")
    m0 = evaluate(main_p, ["M0"]).iloc[0]
    dist = gt.groupby("모형").agg(조합수=("브라이어", "size"), 브라이어_최소=("브라이어", "min"),
                                브라이어_중앙값=("브라이어", "median"), 브라이어_최대=("브라이어", "max"),
                                AUC_최소=("AUC", "min"), AUC_중앙값=("AUC", "median"), AUC_최대=("AUC", "max"),
                                M0보다_좋은_조합수=("브라이어", lambda x: int((x < m0["브라이어"]).sum()))).reset_index()
    dist.to_csv(C.TABLES / "robust_grid_distribution.csv", index=False, encoding="utf-8-sig")
    parts.append(f"""
### 8.2 하이퍼파라미터 격자 전체의 시험 구간 성과 분포

각 조합을 재추정 시점마다 고정해 쓴 경우의 시험 구간 성과다. M0의 브라이어 점수는 {m0['브라이어']:.4f}다.

{md_table(dist)}
""")

    # 4. 종속변수 변형
    rows, dms = [], []
    for col, tag, name in [("y_min_3", "target_min3", "(나) −3%"), ("y_min_10", "target_min10", "(나) −10%"),
                           ("y_cum_5", "target_cum5", "(가) −5%")]:
        p = load_or_run(col, "expanding", tag)
        rows.append(evaluate(p, models).assign(종속변수=name, 시험_하락비율=p["y"].mean()))
        dms.append(dm_table(p, models).assign(종속변수=name))
    t4 = pd.concat(rows)
    t4.to_csv(C.TABLES / "robust_targets.csv", index=False, encoding="utf-8-sig")
    d4 = pd.concat(dms)
    d4.to_csv(C.TABLES / "robust_targets_dm.csv", index=False, encoding="utf-8-sig")
    parts.append(f"""
### 8.3 종속변수 정의 변경

{md_table(t4[['종속변수', '시험_하락비율', '모형', 'AUC', '브라이어', '로그손실']])}

수정 DM 검정 중 p값이 0.10 미만인 경우다.

{md_table(d4[d4['p값'] < 0.10][['종속변수', '기준모형', '비교모형', '평균손실차이', '검정통계량', 'p값']]) if (d4['p값'] < 0.10).any() else '없음'}
""")

    # 5. 현금비중 규칙 변형(기본 예측, 모든 모형과 예측결합)
    d, ret, cash = load_inputs("main_predictions_with_ensemble.csv")
    base = d["M0"].iloc[0]
    rows = []
    for mult in [C.THRESHOLD_MULTIPLE] + C.ROBUST_THRESHOLD_MULTIPLES:
        for cw in [C.CASH_WEIGHT] + C.ROBUST_CASH_WEIGHTS:
            tab, _ = strategy_table(d, ret, cash, ["M1", "M2", "M3", "M4", "M5", ENS], mult * base, cw)
            rows.append(tab.assign(임계값_배수=mult, 임계값=mult * base, 현금비중=cw))
    t5 = pd.concat(rows)
    t5 = t5.drop_duplicates(subset=["전략", "임계값_배수", "현금비중"])
    t5.to_csv(C.TABLES / "robust_cash_rule.csv", index=False, encoding="utf-8-sig")
    parts.append(f"""
### 8.4 현금비중 규칙 변형

임계값 배수와 현금비중을 바꾼 결과다. 같은 현금비중의 고정 비중 전략을 함께 적었다.

{md_table(t5[['임계값_배수', '현금비중', '전략', '누적수익률', '샤프지수', '최대낙폭', '현금비중_변경횟수', '평균_주식비중']])}
""")

    write_part("s08", "## 8단계: 강건성 점검(부록)\n" + "\n".join(parts))
    print("\n".join(parts))


if __name__ == "__main__":
    main()
