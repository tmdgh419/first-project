"""진행 단계 판정 — 명세서 5.6절(기준은 시작값, config 로 옮길 예정).

위에서부터 차례로 판정하고 처음 맞는 단계를 붙인다.
- 과열  : (attn_level ≥ 0.8 이고 attn_speed 가 직전 3일 연속 하락) 또는 ret_5d ≥ 20%
          '직전 3일 연속 하락' = speed[t] < speed[t-1] < speed[t-2] < speed[t-3]
- 재가속: 최근 20거래일(t-20~t-1) 안에 과열이 있었고, attn_speed < 1.0, dist_high60 ≥ −10%
- 소멸  : attn_speed < 1.0 이고 dist_high60 < −20%
- 확산  : attn_speed > 1.2, 0.3 ≤ attn_level < 0.8, ret_20d > 0, breadth > 0.5
- 잠복  : attn_level < 0.3, |ret_20d| < 10%, evidence_score ≥ 60
- 미분류: 그 밖
입력 열: date, theme_id, attn_level, attn_speed, ret_5d, ret_20d, dist_high60, breadth, evidence_score
"""
import numpy as np, pandas as pd

TH = dict(hot_level=0.8, hot_ret5=0.20, reacc_lookback=20, reacc_speed=1.0, reacc_dist=-0.10,
          fade_speed=1.0, fade_dist=-0.20, spread_speed=1.2, spread_lo=0.3, spread_hi=0.8, spread_breadth=0.5,
          latent_level=0.3, latent_ret20=0.10, latent_evidence=60)


def assign(panel: pd.DataFrame, th=TH) -> pd.Series:
    out = []
    for _, g in panel.sort_values("date").groupby("theme_id", sort=False):
        s = g.attn_speed
        falling3 = (s < s.shift(1)) & (s.shift(1) < s.shift(2)) & (s.shift(2) < s.shift(3))
        hot = ((g.attn_level >= th["hot_level"]) & falling3) | (g.ret_5d >= th["hot_ret5"])
        hot_recent = hot.shift(1).astype(float).rolling(th["reacc_lookback"], min_periods=1).max().fillna(0) > 0
        reacc = hot_recent & (s < th["reacc_speed"]) & (g.dist_high60 >= th["reacc_dist"])
        fade = (s < th["fade_speed"]) & (g.dist_high60 < th["fade_dist"])
        spread = ((s > th["spread_speed"]) & (g.attn_level >= th["spread_lo"]) & (g.attn_level < th["spread_hi"])
                  & (g.ret_20d > 0) & (g.breadth > th["spread_breadth"]))
        latent = ((g.attn_level < th["latent_level"]) & (g.ret_20d.abs() < th["latent_ret20"])
                  & (g.evidence_score >= th["latent_evidence"]))
        st = np.select([hot, reacc, fade, spread, latent], ["과열", "재가속", "소멸", "확산", "잠복"], "미분류")
        out.append(pd.Series(st, index=g.index))
    return pd.concat(out).reindex(panel.index)
