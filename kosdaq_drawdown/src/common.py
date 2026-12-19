"""여러 단계가 함께 쓰는 도구 모음이다."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402

PARTS = C.OUT / "summary_parts"


def setup_dirs():
    for p in [C.PROCESSED, C.TABLES, C.FIGURES, C.PREDICTIONS, PARTS]:
        p.mkdir(parents=True, exist_ok=True)


def setup_plot():
    import matplotlib
    matplotlib.use("Agg")
    import koreanize_matplotlib  # noqa: F401  (한글 글꼴 NanumGothic 설정)
    import matplotlib.pyplot as plt
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.dpi"] = 110
    return plt


def write_part(name: str, text: str):
    """단계별 결과 요약을 따로 저장한다. run_all.py가 마지막에 하나로 합친다."""
    setup_dirs()
    (PARTS / f"{name}.md").write_text(text.strip() + "\n", encoding="utf-8")


def load_weekly() -> pd.DataFrame:
    df = pd.read_csv(C.PROCESSED / "weekly_dataset.csv", parse_dates=["date", "target_end_date"])
    return df


def fmt(x, d=4):
    return "-" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{d}f}"


def md_table(df: pd.DataFrame, digits=4) -> str:
    """pandas 표를 마크다운 표 문자열로 바꾼다(tabulate 없이)."""
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        cells = []
        for v in r.values:
            if isinstance(v, (float, np.floating)):
                cells.append("-" if np.isnan(v) else f"{v:.{digits}f}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)
