"""02~08 단계를 처음부터 끝까지 순서대로 실행한다.

원자료 수집(s01_collect.py)은 넣지 않는다. 원자료를 다시 받으면 결과가 달라질 수 있기 때문이다.
실행: python run_all.py           (이전 예측 결과를 지우고 모두 다시 계산)
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

import config as C  # noqa: E402
from common import PARTS, setup_dirs  # noqa: E402

STEPS = ["s02_build_dataset", "s03_describe", "s04_forecast", "s05_evaluate",
         "s06_shap", "s07_cash_rule", "s08_robustness"]


def main():
    setup_dirs()
    for f in C.PREDICTIONS.glob("*"):      # 강건성 점검의 예측도 다시 계산하도록 지운다
        f.unlink()
    for f in PARTS.glob("*.md"):
        f.unlink()
    for s in STEPS:
        print(f"\n===== {s} =====", flush=True)
        subprocess.run([sys.executable, str(ROOT / "src" / f"{s}.py")], check=True, cwd=ROOT / "src")
    head = "# 결과 요약\n\n`run_all.py`로 계산한 단계별 핵심 결과다. 모든 숫자는 코드로 계산한 값이다.\n\n"
    body = "\n\n".join((PARTS / f"{p}.md").read_text(encoding="utf-8")
                       for p in ["s02", "s03", "s04", "s05", "s06", "s07", "s08"])
    C.SUMMARY.write_text(head + body, encoding="utf-8")
    env = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True).stdout
    (C.OUT / "environment.txt").write_text(f"python {sys.version}\n\n{env}", encoding="utf-8")
    print(f"\n완료: {C.SUMMARY}")


if __name__ == "__main__":
    main()
