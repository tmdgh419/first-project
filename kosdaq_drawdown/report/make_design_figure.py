"""연구 설계도를 그린다. 숫자는 report_data.json(분석 결과 표에서 읽은 값)에서만 가져온다.

- report/figures/research_design_full.png : 결과 요약 줄까지 포함한 상세판
- report/figures/research_design.png      : 보고서에 넣는 압축판(결과 줄 제외)
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import koreanize_matplotlib  # noqa: E402,F401
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

HERE = Path(__file__).resolve().parent
D = json.loads((HERE / "report_data.json").read_text(encoding="utf-8"))
S, PF, cash = D["sample"], D["perf_s"], D["cash_s"]
OUT = HERE / "figures"
OUT.mkdir(exist_ok=True)

C_Q, C_IN, C_M, C_Y, C_EV, C_ANS, C_TL = "#DCE6F0", "#EAF3E6", "#FFF1D6", "#F9E0E0", "#E8E3F3", "#F2F2F2", "#FFFFFF"
EDGE = "#4A4A4A"


def _t(x):
    return x.replace("\u2212", "-")


def box(ax, x, y, w, h, title, lines=(), fc="#FFFFFF", ts=12, ls=10, align="left"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=0.8",
                                fc=fc, ec=EDGE, lw=1.1))
    ax.text(x + w / 2, y + h - 1.0, _t(title), ha="center", va="top", fontsize=ts, fontweight="bold")
    tx = x + 1.0 if align == "left" else x + w / 2
    for i, t in enumerate(lines):
        ax.text(tx, y + h - 3.4 - i * 2.15, _t(t), ha=align, va="top", fontsize=ls)


def arrow(ax, x1, y1, x2, y2, text=None):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=14, lw=1.3, color=EDGE))
    if text:
        ax.text((x1 + x2) / 2 + 0.6, (y1 + y2) / 2, text, fontsize=9, va="center", color="#333333")


def draw(full=True):
    H = 97 if full else 80
    fig, ax = plt.subplots(figsize=(16, 16 * H / 100 * 0.72))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, H)
    ax.axis("off")
    top = H

    # 1. 실무 문제
    box(ax, 2, top - 8, 96, 6.5, "실무 문제",
        ["펀드는 거의 항상 주식 100%로 운용되어 왔다. 하락 국면의 손실을 줄일 현금비중 조절 규칙에 정량 근거가 필요하다."],
        fc=C_ANS, ls=11, align="center")
    # 2. 연구질문
    qy = top - 19
    qs = [("Q1. 예측할 수 있는가", ["금리·신용·변동성·수급 지표로", "4주 안 5% 이상 하락 확률을", "예측할 수 있는가"]),
          ("Q2. 머신러닝이 나은가", ["랜덤포레스트·그래디언트 부스팅이", "로지스틱 회귀·단순 규칙보다", "표본 외 예측력이 좋은가"]),
          ("Q3. 돈이 되는가", ["예측 확률로 현금비중을 조절하면", "항상 주식 100%보다", "위험 대비 성과가 나은가"])]
    for i, (t, ls) in enumerate(qs):
        box(ax, 2 + i * 32.3, qy, 31, 9, t, ls, fc=C_Q, align="center")
        arrow(ax, 17.5 + i * 32.3, top - 8.3, 17.5 + i * 32.3, qy + 9.3)

    # 3. 입력 → 모형 → 출력
    my = qy - 25
    box(ax, 2, my, 36, 22, "입력: t주 마지막 거래일 장 마감에 알 수 있는 정보", [
        "변동성  VKOSPI, VIX(미국 전일 종가), 코스닥 실현변동성",
        "금리    장단기 금리차(국고채 10년 − 3년)",
        "신용    신용스프레드(회사채 3년 AA- 금리 − 국고채 3년 금리)",
        "환율    원/달러 4주 변화율",
        "수급    외국인 순매수 ÷ 거래대금, 신용융자 4주 변화율",
        "추세    20일 이동평균 괴리, 4주 수익률",
        "",
        f"주별 {S['n']}주({S['start']} ~ {S['end']})",
    ], fc=C_IN, ts=11.5, ls=10)
    box(ax, 41, my, 27, 22, "모형(M0 ~ M5)", [
        "M0  과거 평균 하락 빈도(기준선)",
        "M1  로지스틱 회귀, VKOSPI 하나",
        "M2  로지스틱 회귀, 변수 10개",
        "M3  라쏘 로지스틱 회귀",
        "M4  랜덤포레스트",
        "M5  그래디언트 부스팅",
        "",
        "클래스 가중치 없음, 시드 42",
    ], fc=C_M, ts=11.5, ls=10)
    box(ax, 71, my, 27, 22, "출력: 하락 확률", [
        "P( 향후 20거래일 최저 종가",
        "      ÷ 오늘 종가 − 1 ≤ −5% )",
        "",
        f"기준 하락 비율  전체 {S['base']}",
        f"학습 {S['base_train']} · 시험 {S['base_test']}",
        "",
        "강건성: −3%, −10%,",
        "20거래일 뒤 누적수익률 기준",
    ], fc=C_Y, ts=11.5, ls=10)
    arrow(ax, 38.3, my + 11, 40.7, my + 11)
    arrow(ax, 68.3, my + 11, 70.7, my + 11)
    arrow(ax, 50, qy - 0.3, 54.5, my + 22.3)

    # 4. 표본 분할과 재추정
    ty = my - 15
    ax.add_patch(FancyBboxPatch((2, ty), 96, 12, boxstyle="round,pad=0.25,rounding_size=0.8", fc=C_TL, ec=EDGE, lw=1.1))
    ax.text(50, ty + 11.2, "표본 분할과 표본 외 예측(미래 정보 차단)", ha="center", va="top", fontsize=11.5, fontweight="bold")
    x0, x1, x2 = 5, 66, 95
    ax.add_patch(plt.Rectangle((x0, ty + 4.2), x1 - x0, 2.6, fc="#9DB9D9", ec="none"))
    ax.add_patch(plt.Rectangle((x1, ty + 4.2), x2 - x1, 2.6, fc="#E9A3A3", ec="none"))
    ax.text((x0 + x1) / 2, ty + 5.5, f"학습 구간  {S['start']} ~ 2021년  ({S['n_train']}주)", ha="center", va="center", fontsize=10)
    ax.text((x1 + x2) / 2, ty + 5.5, f"시험 구간  2022년 ~ {S['end']}  ({S['n_test']}주)", ha="center", va="center", fontsize=10)
    for k in range(9):
        xx = x1 + k * (x2 - x1) / 8.4
        ax.plot([xx, xx], [ty + 3.3, ty + 4.2], color="#7A1F1F", lw=1.2)
    ax.text(x1, ty + 2.6, f"4주마다 재추정({S['n_refit']}회) · 확장 추정구간", fontsize=9.5, va="top", color="#7A1F1F")
    ax.text(x0, ty + 2.6, "재추정 시점 T: 종속변수가 T까지 확정된 주만 학습 · 표준화도 학습 자료로만",
            fontsize=9.5, va="top")
    ax.text(x0, ty + 9.0, "하이퍼파라미터: 학습 자료 안 hv-블록 교차검증(연속 5블록, 평가 블록 앞뒤 4주 제외, 브라이어 점수 평균 최소)",
            fontsize=9.5, va="top")

    # 5. 평가
    ey = ty - 15
    evs = [("① 예측 평가 → Q1, Q2", ["브라이어 점수(주 지표), AUC, 로그 손실", "수정 DM 검정(h = 4, Newey-West 시차 3)", "기준 모형 M1, M2"]),
           ("② 변수 해석", ["최우수 나무 모형에 SHAP(TreeExplainer)", "요약 그림·의존도 그림·5분위 비교", "비선형성, Bluwstein et al.(2023) 비교"]),
           ("③ 현금비중 규칙 → Q3", [f"확률 > 임계값 {S['threshold']}(학습 하락 비율 × 2)", "이면 다음 주 현금 30%, 아니면 주식 100%", "편도 0.25% 비용, 현금은 CD 91일물"])]
    for i, (t, ls) in enumerate(evs):
        box(ax, 2 + i * 32.3, ey, 31, 11, t, ls, fc=C_EV, ls=10, align="center")
    arrow(ax, 50, ty - 0.3, 50, ey + 11.3)
    arrow(ax, 30, ty - 0.3, 17.5, ey + 11.3)
    arrow(ax, 70, ty - 0.3, 82.1, ey + 11.3)
    ax.text(50, ey - 1.2, "강건성: 이동 추정구간(520주) · 예측결합(M2~M5 평균) · 격자 전체 성과 분포 · 하락 기준 변경 · 임계값·현금비중 변경 · 2026년 제외",
            ha="center", va="top", fontsize=9.5, color="#333333")

    if full:
        ay = ey - 19
        r = cash[1]
        lines = [
            f"Q1 예측력은 있으나 약하다. 최우수 M1의 브라이어 점수 {PF['M1']['브라이어']}, 사후 상수 예측 {PF['const_brier']}. "
            f"유의한 차이는 M1 대 M0 하나(p = {D['dm_s']['M1_M0']['p']}). 우위의 대부분은 2026년.",
            f"Q2 머신러닝이 낫지 않다. M4 {PF['M4']['브라이어']}, M5 {PF['M5']['브라이어']}로 M1·M2({PF['M2']['브라이어']})에 못 미침. "
            f"격자 {D.get('rob_grid_total', '-')}개 조합 중 M1보다 나은 조합 {D.get('rob_grid_below_m1', '-')}개.",
            f"Q3 위험 대비 성과는 개선. 샤프지수 {cash[0]['샤프지수']} → {r['샤프지수']}, 최대낙폭 {cash[0]['최대낙폭']} → {r['최대낙폭']}. "
            f"신호는 {D['span_weeks']}주(2026년 두 시기)뿐이고 임계값에 민감.",
            f"변수: VKOSPI > 신용스프레드 > 장단기 금리차. VKOSPI는 {D['vk_q80']} 부근을 넘으면 효과가 급변.",
        ]
        ax.add_patch(FancyBboxPatch((2, ay), 96, 14.5, boxstyle="round,pad=0.25,rounding_size=0.8", fc=C_ANS, ec=EDGE, lw=1.1))
        ax.text(50, ay + 13.7, "결과 요약", ha="center", va="top", fontsize=12, fontweight="bold")
        for i, t in enumerate(lines):
            ax.text(3.5, ay + 10.8 - i * 2.7, _t(t), fontsize=10.2, va="top")
        arrow(ax, 50, ey - 3.4, 50, ay + 14.8)

    fig.tight_layout()
    name = "research_design_full.png" if full else "research_design.png"
    fig.savefig(OUT / name, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print("저장:", OUT / name)


draw(full=True)
draw(full=False)
