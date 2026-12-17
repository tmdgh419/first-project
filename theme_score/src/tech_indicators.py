"""종목 기술적 지표 — 보강안 v1 2절 (output/spec_addendum_v1.md).

모든 지표는 t일 장 마감까지의 수정주가·거래대금만 쓴다(rolling 은 당일 포함 과거 방향).
테마가 필요한 지표(고유 변동성, 테마 내 상대강도)는 구성 종목 확정 뒤 build_panel 에서 계산한다.
입력: data/processed/prices_daily.parquet  출력: data/processed/tech_indicators.parquet
"""
import pathlib
import numpy as np, pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
DIRECTION = {  # 좋은 방향: +1 높을수록, -1 낮을수록 (사전 등록)
    "hi52": +1, "mom120x5": +1, "ret5": -1, "max20": -1, "vol_surge": +1, "trend20": +1}


def compute(px: pd.DataFrame) -> pd.DataFrame:
    px = px.sort_values(["code", "date"]).copy()
    if "adj_close" in px:          # KRX: 등락률 누적 수정 종가
        px["close"] = px["adj_close"]
    g = px.groupby("code", group_keys=False)
    c = px.close
    r1 = g.close.pct_change()
    out = px[["date", "code"]].copy()
    out["hi52"] = c / g.close.transform(lambda s: s.rolling(250, min_periods=120).max())
    out["mom120x5"] = g.close.shift(5) / g.close.shift(125) - 1
    out["ret5"] = c / g.close.shift(5) - 1
    out["max20"] = r1.groupby(px.code).transform(lambda s: s.rolling(20, min_periods=15).max())
    out["vol_surge"] = (g.value.transform(lambda s: s.rolling(5).mean()) /
                        g.value.transform(lambda s: s.shift(5).rolling(60, min_periods=40).mean()))
    out["trend20"] = c / g.close.transform(lambda s: s.rolling(20).mean()) - 1
    out["value20"] = g.value.transform(lambda s: s.rolling(20).mean())   # 유동성 필터(명세서 7절)
    out["ret1"] = r1
    return out.replace([np.inf, -np.inf], np.nan)


def main():
    px = pd.read_parquet(ROOT / "data/processed/prices_daily.parquet")
    res = compute(px)
    res.to_parquet(ROOT / "data/processed/tech_indicators.parquet", index=False)
    print(res.describe().T[["count", "mean", "50%"]].round(3).to_string())


if __name__ == "__main__":
    main()
