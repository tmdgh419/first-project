// 10쪽 이내(실제 7쪽) 축약판 보고서와 별도 부록 파일을 만든다.
// 글자 크기·여백·줄 간격은 전체판과 같다. 서술을 줄이고, 부록과 보조 표는 별도 파일로 옮긴다.
// 숫자는 report_data.json(collect.py가 outputs/ 표에서 읽은 값)에서만 가져온다.
const L = require("./lib");
const { path, Paragraph, TextRun, AlignmentType, ROOT, D, FONT, TEXT_W, P, B, H1, H2, CAP, NOTE,
  table, figure, S, PF, DM, Y, cash, bh, rule, stat, appendix, makeDoc } = L;

const R = D.rob_roll_s, G = D.rob_grid_s, E = D.rob_ex_s, TB = D.rob_tgt_best, TS = D.rob_tgt_s;
const cr = (mult, cw, key) => D.rob_cash_raw.find((r) => Math.abs(r["임계값_배수"] - mult) < 1e-9
  && Math.abs(r["현금비중"] - cw) < 1e-9 && r["전략"].startsWith(key));
const sh = (mult, cw, key) => Number(cr(mult, cw, key)["샤프지수"]).toFixed(3);
const cu = (mult, cw, key) => (Number(cr(mult, cw, key)["누적수익률"]) * 100).toFixed(2) + "%";
const rollBest = Object.entries(R).filter(([k]) => k.startsWith("이동"))
  .sort((a, b) => Number(a[1]["브라이어"]) - Number(b[1]["브라이어"]))[0];
const gridMin = Math.min(...["M3", "M4", "M5"].map((m) => Number(G[m]["브라이어_최소"]))).toFixed(4);
const bv = D.shap_bins_raw.vkospi, bc = D.shap_bins_raw.credit_spread, bt = D.shap_bins_raw.term_spread;
const ws = TEXT_W;

// ---------------------------------------------------------------- 본문(축약판)
const body = [];
body.push(
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 80 },
    children: [new TextRun({ text: "코스닥 하락 국면 예측과 현금비중 규칙", font: FONT, size: 34, bold: true })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 80 },
    children: [new TextRun({ text: "금리·신용·변동성·수급 지표의 표본 외 예측력 검증", font: FONT, size: 24 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 },
    children: [new TextRun({ text: "ECOT671 AI와 경제전망 실증연구 보고서 · 서강대학교 2026년 2학기(백예인 교수) · 정승호 · 2026년 12월", font: FONT, size: 18, color: "444444" })] }),
);

body.push(H2("요약"));
body.push(P(`금리·신용·변동성·수급 지표 10개로 코스닥이 향후 20거래일 안에 5% 이상 하락할 확률을 예측하고, 그 확률로 현금비중을 조절하는 규칙을 검증했다. 표본은 ${S.start} ~ ${S.end}의 ${S.n}주이며, 2022년 이후 ${S.n_test}주를 4주마다 재추정하는 확장 추정구간으로 표본 외 예측했다. 브라이어 점수가 가장 낮은 모형은 VKOSPI 하나만 쓴 로지스틱 회귀(M1, ${PF.M1["브라이어"]})다. 랜덤포레스트(${PF.M4["브라이어"]})와 그래디언트 부스팅(${PF.M5["브라이어"]})은 단순 모형을 넘지 못했고, 격자 ${D.rob_grid_total}개 조합 중 M1보다 나은 조합은 ${D.rob_grid_below_m1}개다. 유의한 차이는 M1 대 과거 평균(p = ${DM.M1_M0.p}) 하나이며, 우위의 대부분은 2026년에서 나왔다. M1 확률로 현금비중을 30%로 낮추는 규칙은 샤프지수를 ${bh["샤프지수"]}에서 ${rule["샤프지수"]}로, 최대낙폭을 ${bh["최대낙폭"]}에서 ${rule["최대낙폭"]}로 개선했으나, 신호는 ${D.span_weeks}주뿐이고 임계값에 민감했다.`));

body.push(H1("1. 서론"));
body.push(P("회사 펀드는 거의 항상 주식 100% 수준으로 운용되어 왔다. 2022년 이후 코스닥은 금리 급등과 2026년의 급등락을 거치며 큰 낙폭을 여러 번 겪었다. 이 연구는 세 질문에 답한다. 금리·신용·변동성·수급 지표로 4주 안 5% 이상 하락 확률을 예측할 수 있는가(Q1). 랜덤포레스트와 그래디언트 부스팅이 로지스틱 회귀와 단순 규칙보다 표본 외 예측력이 좋은가(Q2). 예측 확률로 현금비중을 조절하면 항상 주식 100%보다 위험 대비 성과가 나은가(Q3)."));
body.push(P("목표는 인과효과 추정이 아니라 의사결정에 쓸 확률의 정확도다(Kleinberg et al. 2015). 금융위기 예측에 머신러닝을 쓴 Bluwstein et al.(2023)과 변수의 기여를 비교하고, Kalfa, Timmermann and van der Zwan(2024)의 지적에 따라 하이퍼파라미터 격자 전체의 성과 분포도 보고한다."));

body.push(H1("2. 연구 설계와 방법"));
body.push(figure("research_design", ws));
body.push(CAP("그림 1. 연구 설계"));
body.push(H2("2.1 자료와 종속변수"));
body.push(P(`기준 시점은 매주 마지막 거래일 장 마감이다. 설명변수는 기준 시점에 알 수 있는 값만 쓴다. VIX는 미국 날짜가 기준일보다 앞선 마지막 종가를, 신용융자 잔고는 공표 시차를 고려해 하루 늦춘 값을 쓴다. VKOSPI(KRX Open API)와 신용융자 잔고(FreeSIS)가 2010년 1월부터만 있어 표본은 ${S.start}에 시작한다. 학습 구간은 ${S.n_train}주, 시험 구간은 ${S.n_test}주다.`));
body.push(table(["변수", "정의", "출처"], [
  ["vkospi / vix", "VKOSPI 종가 / 미국 전일 VIX 종가", "KRX Open API / 보유 파일"],
  ["kosdaq_rvol20", "코스닥 일별 로그수익률 20일 표준편차 × √252", "ECOS 802Y001"],
  ["term_spread", "국고채 10년 − 3년(%p)", "ECOS 817Y002"],
  ["credit_spread", "회사채 3년 AA- − 국고채 3년(%p)", "ECOS 817Y002"],
  ["usdkrw_chg4w", "원/달러 매매기준율 20일 로그 변화율", "ECOS 731Y001"],
  ["foreign_flow_4w", "20일 외국인 순매수 합계 ÷ 20일 거래대금 합계", "ECOS 802Y001"],
  ["margin_chg4w", "신용융자 잔고(하루 늦춤) 20일 로그 변화율", "FreeSIS"],
  ["kosdaq_ma20_gap / ret4w", "종가 ÷ 20일 이동평균 − 1 / 20일 로그 수익률", "ECOS 802Y001"],
], [2300, 4912, 2200], { size: 16 }));
body.push(CAP("표 1. 설명변수"));
body.push(P(`종속변수는 이후 20거래일 최저 종가가 기준일 종가보다 5% 이상 낮으면 1이다. 기준 하락 비율은 전체 ${S.base}, 학습 ${S.base_train}, 시험 ${S.base_test}로, 시험 구간의 하락 국면이 과거보다 잦았다. 하락 비율이 높은 해는 ${D.top_years.map((y) => `${y}년(${D.top_years_rate[y]})`).join(", ")}이다. 학습 구간에서 하락 국면 직전의 설명변수 평균은 평상시와 거의 같아(VKOSPI 차이 ${D.mb_diff.vkospi}포인트) 예측이 쉽지 않음을 미리 보여 준다.`));
body.push(H2("2.2 모형, 추정, 평가"));
body.push(P(`비교 모형은 과거 평균 하락 빈도(M0), VKOSPI 하나만 쓴 로지스틱 회귀(M1), 변수 10개 로지스틱 회귀(M2), 라쏘 로지스틱 회귀(M3, C 6개), 랜덤포레스트(M4, 나무 500개, 18개 조합), 그래디언트 부스팅(M5, 18개 조합)이다. 시험 구간에서 4주마다 모두 ${S.n_refit}번 재추정했다. 재추정 시점 T에는 종속변수가 T까지 확정된 주만 학습에 쓰고, 표준화 기준값도 학습 자료로만 계산했다. 하이퍼파라미터는 학습 자료 안의 hv-블록 교차검증(Racine 2000)으로 골랐다. 연속 5블록을 쓰고 평가 블록 앞뒤 4주를 빼며, 브라이어 점수 평균이 가장 작은 조합을 택한다.`));
body.push(P(`주 지표는 브라이어 점수(예측 확률과 실제 0·1 차이의 제곱 평균)이고, AUC와 로그 손실을 함께 본다. 모형 간 차이는 Harvey, Leybourne and Newbold(1997)의 수정 DM 검정(h = 4, Newey-West 시차 3)으로 판단한다. 변수의 기여는 최우수 나무 모형에 SHAP(Lundberg and Lee 2017)을 적용해 본다. 현금비중 규칙은 확률이 학습 구간 기준 하락 비율(${S.first_refit_base})의 2배인 ${S.threshold}를 넘으면 다음 주 현금비중을 30%로 두며, 편도 0.25%의 거래비용과 CD 91일물 현금 수익률을 반영한다.`));

body.push(H1("3. 실증 분석 결과"));
body.push(H2("3.1 표본 외 예측 성과"));
body.push(table(["모형", "이름", "AUC", "브라이어", "로그 손실", "정확도"], D.perf,
  [800, 3012, 1400, 1400, 1400, 1400], { center: true, size: 16, highlight: (i) => D.perf[i][0] === PF.best }));
body.push(CAP(`표 2. 시험 구간 예측 성과(${S.n_test}주, 실제 하락 비율 ${S.test_rate})`));
const dmRow = (m) => [m,
  m === "M1" ? "-" : DM[`M1_${m}`].d, m === "M1" ? "-" : DM[`M1_${m}`].p,
  m === "M2" ? "-" : DM[`M2_${m}`].d, m === "M2" ? "-" : DM[`M2_${m}`].p];
body.push(table(["비교 모형", "M1 대비 손실 차이", "p값", "M2 대비 손실 차이", "p값"],
  ["M0", "M1", "M2", "M3", "M4", "M5"].map(dmRow), [1612, 2200, 1500, 2600, 1500], { center: true, size: 16 }));
body.push(CAP("표 3. 수정 DM 검정(손실 차이 = 비교 모형 − 기준 모형, 양수이면 기준 모형이 정확)"));
body.push(P(`M1의 브라이어 점수(${PF.M1["브라이어"]})가 가장 낮다. 시험 구간 실제 하락 비율을 상수로 예측한 사후 기준(${PF.const_brier})보다 나은 모형은 ${PF.beat_const.join("와 ")}뿐이다. AUC는 M2(${PF.M2.AUC})가 가장 높지만, 확률 수준이 들쭉날쭉해 브라이어 점수에서 손해를 봤다. 5% 수준에서 유의한 차이는 M1이 M0보다 나은 경우(p = ${DM.M1_M0.p}) 하나다. 머신러닝 모형이 단순 모형보다 낫다는 증거는 없다.`));
body.push(table(["연도", "주", "하락 비율", "M0", "M1", "M2", "M3", "M4", "M5"], D.by_year,
  [900, 600, 1100, 1135, 1135, 1135, 1135, 1135, 1137], { center: true, size: 16 }));
body.push(CAP("표 4. 연도별 브라이어 점수"));
body.push(P(`M1의 우위는 2026년(M1 ${Y["2026"].M1}, M0 ${Y["2026"].M0})에서 나온다. 2022~2025년에는 M1이 M0와 비슷하거나 나쁘다(2024년만 조금 낫다). 2026년 VKOSPI는 학습 구간 최댓값(${D.vk.train_max})을 넘은 주가 ${D.vk.test_above}주였고 최고 ${D.vk.test_max}까지 올랐다. 로지스틱 회귀는 범위 밖 값에서 확률을 계속 높이지만, 나무 모형은 학습 범위 안의 예측에 묶인다.`));
body.push(figure("fig3_test_probabilities", Math.round(ws * 0.82)));
body.push(CAP("그림 2. 시험 구간 모형별 예측 확률(선)과 실제 하락 국면(음영)"));

body.push(H2("3.2 변수의 기여: SHAP 해석"));
body.push(figure("fig4_shap_summary", Math.round(ws * 0.62)));
body.push(CAP(`그림 3. SHAP 요약 그림(${D.shap_model === "M5" ? "그래디언트 부스팅" : "랜덤포레스트"}, 마지막 재추정 모형)`));
body.push(figure("fig5_shap_dependence", ws));
body.push(CAP("그림 4. 상위 변수의 SHAP 의존도 그림"));
body.push(P(`하락 확률을 가장 많이 움직인 변수는 VKOSPI(평균 절댓값 ${D.shap_vals.vkospi}), 신용스프레드(${D.shap_vals.credit_spread}), 장단기 금리차(${D.shap_vals.term_spread}) 순이다. VIX(${D.shap_vals.vix})는 VKOSPI와 정보가 겹쳐 기여가 거의 없다. VKOSPI는 하위 4개 분위에서 SHAP 값이 ${bv[0][1].toFixed(3)} ~ ${bv[3][1].toFixed(3)}로 거의 0이고, 상위 분위(${D.vk_q80} 이상)에서 ${bv[4][1].toFixed(3)}로 뛰는 문턱 효과를 보인다. 신용스프레드는 뒤집힌 U자다. 학습 자료에서도 5분위별 하락 비율이 ${D.cs_train_q.map((r) => r[1]).join(", ")}로, 스프레드가 가장 높은 구간(2010년, 2020년 위기 직후 회복기 등)에서 다시 낮아진다. 장단기 금리차는 좁을수록 하락 확률을 높인다(최하위 분위 ${bt[0][1].toFixed(3)}). 수익률 곡선 평탄화와 신용 변수의 중요성은 Bluwstein et al.(2023)과 방향이 같다. 단기 주가 하락에서는 변동성이 가장 크게 기여한다는 점이 다르다. SHAP 값은 영향력을 보여 줄 뿐 인과효과가 아니다.`));

body.push(H2("3.3 현금비중 규칙"));
body.push(table(["전략", "누적", "연율 수익률", "연율 변동성", "샤프", "최대낙폭", "변경", "평균 주식비중"], D.cash,
  [2612, 950, 1000, 1000, 850, 1000, 800, 1200], { center: true, size: 16 }));
body.push(CAP("표 5. 현금비중 규칙의 시험 구간 성과(고정 70%는 참고 기준)"));
body.push(figure("fig6_cash_rule_wealth", Math.round(ws * 0.85)));
body.push(CAP("그림 5. 시험 구간 누적 자산"));
body.push(P(`최우수 모형과 M1이 같으므로 M1에 규칙을 적용했다. M1 규칙은 항상 주식 100%보다 누적수익률(${rule["누적수익률"]} 대 ${bh["누적수익률"]}), 샤프지수(${rule["샤프지수"]} 대 ${bh["샤프지수"]}), 최대낙폭(${rule["최대낙폭"]} 대 ${bh["최대낙폭"]}) 모두 낫다. 고정 70% 전략은 샤프지수(${stat["샤프지수"]})가 100% 전략과 거의 같다. 평균 주식비중을 ${D.eq_diff}%포인트만 낮춘 M1 규칙의 개선은 신호 시점 덕분이다. 다만 신호는 ${D.spans.map((r) => `${r[1]} ~ ${r[2]}(${r[3]}주)`).join(", ")}에만 켜졌고, 첫 기간의 다음 주 수익률 누적은 ${D.span1_ret}였다. 성과는 사실상 한 번의 국면에서 나왔고, 2022년 하락장은 피하지 못했다.`));

body.push(H2("3.4 강건성 점검"));
body.push(table(["점검", "브라이어 최저 모형", "M1", "비고"], [
  ["기본(확장 추정구간)", `M1 ${PF.M1["브라이어"]}`, PF.M1["브라이어"], "-"],
  ["이동 추정구간(520주)", `${rollBest[0].split("|")[1]} ${rollBest[1]["브라이어"]}`, R["이동 추정구간(520주)|M1"]["브라이어"], "머신러닝 열위 유지"],
  ["예측결합(M2~M5 평균)", `ENS ${R["확장 추정구간(기본)|ENS"]["브라이어"]}`, PF.M1["브라이어"], "개별 머신러닝보다 조금 나음"],
  [`격자 전체(${D.rob_grid_total}개 조합)`, `최소 ${gridMin}`, PF.M1["브라이어"], `M1보다 나은 조합 ${D.rob_grid_below_m1}개`],
  [`2026년 제외(${D.rob_ex_n}주, 추가)`, `${E.best} ${E[E.best]["브라이어"]}`, E.M1["브라이어"], `M0 ${E.M0["브라이어"]}, p ≥ ${D.rob_ex_dm_minp}`],
  ["(나) −3%", `${TB["(나) −3%"]} ${TS[`(나) −3%|${TB["(나) −3%"]}`]["브라이어"]}`, TS["(나) −3%|M1"]["브라이어"], "나무 모형 우위"],
  ["(나) −10%", `${TB["(나) −10%"]} ${TS[`(나) −10%|${TB["(나) −10%"]}`]["브라이어"]}`, TS["(나) −10%|M1"]["브라이어"], `${D.rob_tgt_dm_sig[0][1]} 대 ${D.rob_tgt_dm_sig[0][2]} p = ${D.rob_tgt_dm_sig[0][5]}`],
  ["(가) −5%(누적수익률)", `${TB["(가) −5%"]} ${TS[`(가) −5%|${TB["(가) −5%"]}`]["브라이어"]}`, TS["(가) −5%|M1"]["브라이어"], "-"],
], [2700, 2300, 1300, 3112], { size: 16 }));
body.push(CAP("표 6. 강건성 점검 요약(시험 구간 브라이어 점수)"));
body.push(P(`머신러닝 모형의 우위는 설정마다 달라 일관되지 않다. 나무 모형이 M1보다 나은 경우는 작은 하락(−3%) 기준 하나이고, 2026년을 빼면 M2가 앞선다. 큰 하락(−10%)에서는 VKOSPI 단순 규칙이 가장 좋다. 현금비중 규칙에서 M2 규칙의 샤프지수(${sh(2, 0.3, "M2")})는 M1(${sh(2, 0.3, "M1")})과 비슷했지만, 랜덤포레스트(${sh(2, 0.3, "M4")}), 그래디언트 부스팅(${sh(2, 0.3, "M5")}), 예측결합(${sh(2, 0.3, "ENS")}) 규칙의 개선은 작거나 없었다. 임계값을 2.5배로 올리면 M1 규칙의 누적수익률은 ${cu(2.5, 0.3, "M1")}(샤프 ${sh(2.5, 0.3, "M1")})로 개선 폭이 줄었다. 전체 표는 별도 부록에 있다.`));

body.push(H1("4. 논의와 결론"));
body.push(P(`**Q1·Q2(예측력과 모형).** 예측력은 있지만 약하다. 전체 기간 최우수는 M1이고 M0보다 유의하게 낫지만, 다른 모형과의 차이는 유의하지 않다. 2026년을 빼면 M2가 가장 좋다. 머신러닝이 단순 모형을 넘지 못한 이유는 세 가지로 본다. 학습 자료가 ${S.first_train_n}주이고 종속변수가 4주씩 겹쳐 실질 관측치가 적다. 시험 구간 하락 비율(${D.rate_pp.test})이 학습 구간(${D.rate_pp.train})보다 높다. 변동성이 학습 범위를 벗어나자 외삽이 가능한 로지스틱 회귀가 유리했다.`));
body.push(P("**변수와 경제적 해석.** 종속변수가 20거래일 안의 최저 종가로 정의되므로, 평균 수익률이 0이어도 변동성이 크면 −5%에 닿을 확률이 높아진다. 옵션시장이 매기는 미래 변동성인 VKOSPI가 가장 유용했고, 변동성 군집 때문에 다음 4주의 위험을 알려 준다. 신용스프레드와 평탄한 수익률 곡선은 자금 조달 여건 악화를 뜻한다. 결과는 하락의 방향을 맞히는 예측보다 위험이 커진 국면을 알아보는 예측에 가깝다."));
body.push(P("**실무적 의미(Q3).** VKOSPI 기반 단순 규칙은 투명하고 설명하기 쉬우며, 이번 시험 구간에서 위험 대비 성과도 나았다. 신호가 드물고 성과가 한 번의 국면에 기대며 임계값에 민감하므로, 상시적 하락 회피 수단이 아니라 극단적 변동성 국면의 손실을 줄이는 장치로 써야 한다. 현금비중 30%라는 제한적 조정으로 시작하고, 임계값은 이번 결과를 보고 고치지 말고 실제 운용 기록으로 점검한다. 나무 모형과 예측결합 기반 규칙은 권하지 않는다."));
body.push(P("**한계.** 시험 구간은 약 5년이고 강한 하락 국면은 몇 번뿐이다. 자료 제약으로 2008년 금융위기를 표본에 넣지 못했다. 현금비중 규칙에 적용할 모형을 시험 구간 성과로 골랐으므로 그 선택에 사후 정보가 들어 있다. 거래비용은 지수 기준 단순 가정이다. 2027년 이후 규칙을 미리 정한 그대로 적용해 기록하고, 코스피와 업종 지수로 넓혀 확인하는 일이 다음 과제다."));

body.push(H1("참고문헌"));
[
  "Bluwstein, K., Buckmann, M., Joseph, A., Kapadia, S., & Şimşek, Ö. (2023). Credit growth, the yield curve and financial crisis prediction: Evidence from a machine learning approach. Journal of International Economics, 145, 103773.",
  "Chinn, M. D., Meunier, B., & Stumpner, S. (2023). Nowcasting world trade with machine learning: A three-step approach. NBER Working Paper No. 31419.",
  "Diebold, F. X., & Mariano, R. S. (1995). Comparing predictive accuracy. Journal of Business & Economic Statistics, 13(3), 253–263.",
  "Harvey, D., Leybourne, S., & Newbold, P. (1997). Testing the equality of prediction mean squared errors. International Journal of Forecasting, 13(2), 281–291.",
  "Kalfa, S. Y., Timmermann, A., & van der Zwan, T. (2024). Overhyped? Can ML models reliably predict stock returns? Working paper. (2026년 SSRN 개정판 제목: Overhyped? The fragility of return prediction.)",
  "Kleinberg, J., Ludwig, J., Mullainathan, S., & Obermeyer, Z. (2015). Prediction policy problems. American Economic Review, 105(5), 491–495.",
  "Lundberg, S. M., & Lee, S.-I. (2017). A unified approach to interpreting model predictions. Advances in Neural Information Processing Systems, 30, 4765–4774.",
  "Racine, J. (2000). Consistent cross-validatory model-selection for dependent data: hv-block cross-validation. Journal of Econometrics, 99(1), 39–61.",
].forEach((t) => body.push(new Paragraph({
  children: [new TextRun({ text: t, font: FONT, size: 18 })], spacing: { after: 60, line: 260 },
  indent: { left: 567, hanging: 567 },
})));

// ---------------------------------------------------------------- 부록(별도 파일)
const app = [];
app.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 },
  children: [new TextRun({ text: "코스닥 하락 국면 예측과 현금비중 규칙 — 부록", font: FONT, size: 30, bold: true })] }));
app.push(P("축약판 본문에서 옮긴 보조 그림과 표, 강건성 점검의 전체 결과다. 모든 숫자는 run_all.py로 계산한 outputs/ 표에서 가져왔다."));
app.push(H2("B1. 기술통계와 하락 국면"));
app.push(figure("fig1_kosdaq_drawdown_shading", ws));
app.push(CAP("그림 B1. 코스닥 지수와 향후 20거래일 내 5% 이상 하락 국면(음영)"));
app.push(table(["종속변수", "전체", "학습", "시험", "건수"], D.base_rates, [2600, 1600, 1600, 1600, 2012], { center: true, size: 16 }));
app.push(CAP("표 B1. 종속변수 정의별 기준 하락 비율"));
app.push(table(["변수", "y=0 평균", "y=1 평균", "차이"], D.mean_by_target, [3400, 2000, 2000, 2012], { center: true, size: 16 }));
app.push(CAP("표 B2. 학습 구간 하락 국면 여부별 설명변수 평균"));
app.push(P(`상관계수는 ${D.corr_top[0].a}와 ${D.corr_top[0].b}(${D.corr_top[0].r}), ${D.corr_top[1].a}와 ${D.corr_top[1].b}(${D.corr_top[1].r}) 사이에서 가장 높다. 2026년 코스닥(주별 종가)은 ${D.k26.max_date} ${D.k26.max}에서 ${D.k26.min_date} ${D.k26.min}까지 ${D.k26.drop} 내렸다.`));
app.push(H2("B2. 수정 DM 검정 전체"));
app.push(table(["기준", "비교", "평균 손실 차이", "검정통계량", "p값"], D.dm, [1500, 1500, 2300, 2100, 2012], { center: true, size: 16 }));
app.push(CAP("표 B3. 수정 DM 검정(h = 4, Newey-West 시차 3)"));
app.push(H2("B3. 현금비중 규칙 신호 기간"));
app.push(table(["모형", "시작", "끝", "주", "최대 확률", "기간 코스닥 수익률", "기간 하락 국면 비율"], D.spans,
  [800, 1350, 1350, 700, 1300, 1950, 1962], { center: true, size: 16 }));
app.push(CAP("표 B4. M1 규칙의 신호 기간"));
app.push(H2("B4. SHAP 5분위별 평균"));
app.push(table(["변수", "구간 평균값", "평균 SHAP", "관측치"], D.shap_bins, [3000, 2200, 2200, 2012], { center: true, size: 16 }));
app.push(CAP("표 B5. 의존도 그림 변수의 시험 구간 5분위별 평균 SHAP 값(로그 오즈)"));
app.push(H1("강건성 점검과 기타 자료"));
app.push(...appendix());

makeDoc(body, path.join(ROOT, "report", "코스닥_하락국면예측_보고서_축약판.docx"));
makeDoc(app, path.join(ROOT, "report", "코스닥_하락국면예측_보고서_부록.docx"), "코스닥 하락 국면 예측과 현금비중 규칙 — 부록");
