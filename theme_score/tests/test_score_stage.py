"""점수·진행 단계 단위 시험(가상 자료)."""
import pathlib, sys
import numpy as np, pandas as pd
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import score, stage


def _panel(n_days=400, themes=("a", "b", "c"), seed=1):
    rng = np.random.default_rng(seed)
    d = pd.bdate_range("2020-01-01", periods=n_days)
    p = pd.DataFrame([(x, t) for x in d for t in themes], columns=["date", "theme_id"])
    for c in score.EVIDENCE + score.PERSISTENCE:
        p[c] = rng.normal(size=len(p))
    return p


def test_expanding_pct_no_lookahead():
    p = _panel()
    full = score.expanding_pct(p, "breadth", min_obs=100)
    cut_day = p.date.unique()[250]
    cut = score.expanding_pct(p[p.date <= cut_day], "breadth", min_obs=100)
    np.testing.assert_allclose(full[cut.index].values, cut.values)


def test_expanding_pct_range_and_direction():
    p = _panel()
    s = score.scores(p, min_obs=100)
    assert s.theme_score.dropna().between(0, 100).all()
    # giveback 은 뒤집힌다: 원값과 백분위가 음의 관계
    last = s[s.date == s.date.max()]
    assert np.corrcoef(last.giveback, last.pct_giveback)[0, 1] < 0


def test_missing_rule():
    p = _panel()
    for c in score.EVIDENCE[:3]:
        p[c] = np.nan
    s = score.scores(p, min_obs=100)
    assert s.evidence_score.isna().all()          # 5개 중 3개 결측 → 절반 초과
    assert s.persistence_score.notna().any()


def test_stage_order():
    d = pd.bdate_range("2021-01-01", periods=30)
    g = pd.DataFrame({"date": d, "theme_id": "x", "attn_level": 0.5, "attn_speed": 1.3, "ret_5d": 0.01,
                      "ret_20d": 0.05, "dist_high60": -0.05, "breadth": 0.6, "evidence_score": 50})
    g.loc[10, "ret_5d"] = 0.25                      # 과열
    g.loc[12, ["attn_speed"]] = 0.9                 # 과열 뒤 속도 둔화·고점 근처 → 재가속
    g.loc[25, ["attn_speed", "dist_high60"]] = [0.9, -0.3]  # 20일 지남 → 소멸
    st = stage.assign(g)
    assert st[10] == "과열" and st[12] == "재가속" and st[25] == "소멸" and st[0] == "확산"
