"""02~08 단계를 처음부터 끝까지 순서대로 실행한다.

원자료 수집(s01_collect.py)은 넣지 않는다. 원자료를 다시 받으면 결과가 달라질 수 있기 때문이다.
실행: python run_all.py                       (이전 예측 결과를 지우고 02~08을 모두 다시 계산)
     python run_all.py --until s07_cash_rule  (02~07만)
     python run_all.py --from s08_robustness  (08부터. 이미 계산한 예측은 지우지 않는다)
02단계부터 시작할 때만 이전 예측과 요약을 지운다. 계산은 시드가 고정되어 있어 나눠 실행해도 결과가 같다.
"""
import argparse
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default=STEPS[0], choices=STEPS)
    ap.add_argument("--until", dest="end", default=STEPS[-1], choices=STEPS)
    a = ap.parse_args()
    steps = STEPS[STEPS.index(a.start):STEPS.index(a.end) + 1]
    setup_dirs()
    if steps[0] == STEPS[0]:
        for f in C.PREDICTIONS.glob("*"):      # 강건성 점검의 예측도 다시 계산하도록 지운다
            f.unlink()
        for f in PARTS.glob("*.md"):
            f.unlink()
    for s in steps:
        print(f"\n===== {s} =====", flush=True)
        subprocess.run([sys.executable, str(ROOT / "src" / f"{s}.py")], check=True, cwd=ROOT / "src")
    names = ["s02", "s03", "s04", "s05", "s06", "s07", "s08"]
    if not all((PARTS / f"{p}.md").exists() for p in names):
        print("\n일부 단계만 실행했다. 나머지 단계를 마치면 결과 요약을 만든다.")
        return
    head = "# 결과 요약\n\n`run_all.py`로 계산한 단계별 핵심 결과다. 모든 숫자는 코드로 계산한 값이다.\n\n"
    body = "\n\n".join((PARTS / f"{p}.md").read_text(encoding="utf-8")
                       for p in names)
    C.SUMMARY.write_text(head + body, encoding="utf-8")
    env = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True).stdout
    (C.OUT / "environment.txt").write_text(f"python {sys.version}\n\n{env}", encoding="utf-8")
    print(f"\n완료: {C.SUMMARY}")


if __name__ == "__main__":
    main()
