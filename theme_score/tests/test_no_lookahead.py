"""미래 정보 금지 점검(명세서 12절): t일 값은 t일까지 자른 데이터로 계산한 값과 같아야 한다."""
import pathlib, sys
import numpy as np, pandas as pd
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import search_attention as sa


def test_search_attention_no_lookahead():
    wide, themes, cfg = sa.load_inputs()
    full = sa.compute(wide, themes, cfg).set_index(["date", "theme_id"])
    rng = np.random.default_rng(0)
    for d in rng.choice(wide.index[300:], size=8, replace=False):
        cut = sa.compute(wide.loc[:d], themes, cfg).set_index(["date", "theme_id"]).loc[d]
        ref = full.loc[d]
        pd.testing.assert_frame_equal(cut.sort_index(), ref.sort_index(), check_exact=False, rtol=1e-12)


def test_tech_indicators_no_lookahead():
    import tech_indicators as ti
    root = pathlib.Path(__file__).resolve().parents[1]
    px = pd.read_parquet(root / "data/processed/prices_daily.parquet")
    codes = px.code.drop_duplicates().iloc[:30]
    px = px[px.code.isin(codes)]
    full = ti.compute(px).set_index(["date", "code"])
    dates = sorted(px.date.unique())
    for d in [dates[400], dates[1200], dates[-30]]:
        cut = ti.compute(px[px.date <= d]).set_index(["date", "code"]).xs(d, level="date")
        ref = full.xs(d, level="date").loc[cut.index]
        pd.testing.assert_frame_equal(cut, ref, check_exact=False, rtol=1e-10)
