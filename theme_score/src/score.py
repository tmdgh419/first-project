"""점수 계산 — 명세서 5.5절.

1. 변수마다 '확장 구간 백분위'(0~100): t일 값을 시작일~t일까지 모든 테마의 값(당일 포함, 미래 제외)과 비교한 순위.
   동점은 절반으로 센다. 과거 관측이 min_obs 미만이면 결측.
2. 값이 낮을수록 좋은 변수(LOWER_IS_BETTER)는 100 − 백분위.
3. 근거 점수·지속성 점수 = 소속 변수 백분위의 평균(결측 제외). 결측 비율이 절반을 넘으면 결측.
4. 테마 점수 = 근거 × w_e + 지속성 × w_p (config score.weights).
"""
import bisect
import numpy as np, pandas as pd

EVIDENCE = ["material_score", "source_count", "contract_30d", "buyback_30d", "event_score"]
PERSISTENCE = ["reappear_20d", "breadth", "giveback", "down_mkt_rel", "vol_keep", "smart_flow"]
LOWER_IS_BETTER = {"giveback"}


def expanding_pct(panel: pd.DataFrame, col: str, min_obs: int = 250) -> pd.Series:
    """panel: date, theme_id, col. 날짜 순으로 누적 표본에 넣으며 그날 값의 백분위를 낸다."""
    hist, out = [], pd.Series(np.nan, index=panel.index)
    for d, g in panel.sort_values("date").groupby("date", sort=True):
        vals = g[col].dropna()
        for v in vals:  # 당일 값은 장 마감 때 모두 알려지므로 함께 넣는다
            bisect.insort(hist, v)
        if len(hist) < min_obs:
            continue
        n = len(hist)
        for i, v in vals.items():
            lo, hi = bisect.bisect_left(hist, v), bisect.bisect_right(hist, v)
            out[i] = 100 * (lo + 0.5 * (hi - lo)) / n
    return out


def scores(panel: pd.DataFrame, weights=None, min_obs=250, max_missing=0.5) -> pd.DataFrame:
    weights = weights or {"evidence": 0.5, "persistence": 0.5}
    p = panel.copy()
    for c in EVIDENCE + PERSISTENCE:
        if c in p:
            pct = expanding_pct(p, c, min_obs)
            p["pct_" + c] = 100 - pct if c in LOWER_IS_BETTER else pct
    def block(cols):
        cols = ["pct_" + c for c in cols]
        present = [c for c in cols if c in p]
        m = p[present].reindex(columns=cols)
        s = m.mean(axis=1, skipna=True)
        return s.where(m.isna().mean(axis=1) <= max_missing)
    p["evidence_score"] = block(EVIDENCE)
    p["persistence_score"] = block(PERSISTENCE)
    p["theme_score"] = p.evidence_score * weights["evidence"] + p.persistence_score * weights["persistence"]
    return p
