"""테마 관심도(검색량) 계산 — 명세서 5.3절 attn_level·attn_speed 의 원재료.

방식(사용자 승인 2026-12-16)
1. 검색어별 rel(검색어 ÷ 기준 주제어)을 쓴다. (collect_search.py keyword)
2. 검색어 k의 t일 배수 m = rel_t ÷ (t-1일까지 과거 250거래일 rel 중앙값). 당일은 기준값에 넣지 않는다.
3. 과거 250거래일 중 0이 아닌 날이 80% 미만인 검색어는 그날 쓰지 않는다(신조어 배수 폭주 방지).
4. 테마 관심도 = 쓸 수 있는 검색어 배수의 중앙값. 검색어가 3개 미만이면 결측.
5. attn_level = 관심도 ÷ 최근 60거래일(당일 포함) 최댓값, attn_speed = 5일 평균 ÷ 20일 평균.
모든 계산은 t일까지의 값만 쓴다(tests/test_no_lookahead.py).

출력: data/processed/search_attention.parquet (date, theme_id, attn_index, n_keywords, attn_level, attn_speed)
"""
import pathlib
import pandas as pd, yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_inputs():
    kw = pd.read_parquet(ROOT / "data/processed/search_daily_keyword.parquet")
    wide = kw.pivot_table(index="date", columns="group_id", values="rel").sort_index()
    themes = yaml.safe_load((ROOT / "theme_dict.yaml").read_text())
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())["search"]["attention"]
    return wide, themes, cfg


def compute(wide, themes, cfg):
    past = wide.shift(1)
    base = past.rolling(cfg["base_window"], min_periods=cfg["base_min_periods"]).median()
    nz = (past > 0).astype(float).where(past.notna()).rolling(cfg["base_window"], min_periods=cfg["base_min_periods"]).mean()
    mult = (wide / base).where((base > 0) & (nz >= cfg["min_nonzero_share"]))
    out = []
    for t in themes:
        cols = [c for c in ("kw:" + k for k in t["search_keywords"]) if c in mult]
        m = mult[cols]
        n = m.notna().sum(axis=1)
        idx = m.median(axis=1, skipna=True).where(n >= cfg["min_keywords"])
        lvl = idx / idx.rolling(cfg["level_window"], min_periods=cfg["level_window"] // 2).max()
        spd = idx.rolling(cfg["speed_short"]).mean() / idx.rolling(cfg["speed_long"]).mean()
        out.append(pd.DataFrame({"date": wide.index, "theme_id": t["theme_id"], "attn_index": idx.values,
                                 "n_keywords": n.values, "attn_level": lvl.values, "attn_speed": spd.values}))
    return pd.concat(out, ignore_index=True)


def main():
    wide, themes, cfg = load_inputs()
    res = compute(wide, themes, cfg)
    res.to_parquet(ROOT / "data/processed/search_attention.parquet", index=False)
    print(res.groupby("theme_id").attn_index.apply(lambda s: f"{s.notna().mean():.0%}").to_string())


if __name__ == "__main__":
    main()
