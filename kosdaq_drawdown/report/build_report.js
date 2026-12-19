// 코스닥 하락 국면 예측 실증연구 보고서(Word)를 만든다.
// 숫자는 report_data.json(collect.py가 outputs/ 표에서 읽은 값)에서만 가져온다.
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun, AlignmentType,
  HeadingLevel, WidthType, BorderStyle, ShadingType, LevelFormat, PageNumber, Footer, Header,
  TableOfContents, PageBreak,
} = require("docx");

const ROOT = path.resolve(__dirname, "..");
const D = JSON.parse(fs.readFileSync(path.join(__dirname, "report_data.json"), "utf-8"));
const FIG = path.join(ROOT, "outputs", "figures");
const FONT = "맑은 고딕";
const PAGE_W = 11906, PAGE_H = 16838, MARGIN = 1247;          // A4, 여백 약 2.2cm
const TEXT_W = PAGE_W - 2 * MARGIN;                           // 9412 DXA

// ---------------------------------------------------------------- 도구
// 숫자·영문·괄호 뒤 조사를 앞말의 받침에 맞춘다(예: 0.5867를 → 0.5867을, M1(0.2437)다 → M1(0.2437)이다).
const DIGIT_FINAL = { "0": "ㅇ", "1": "ㄹ", "2": "", "3": "ㅁ", "4": "", "5": "", "6": "ㄱ", "7": "ㄹ", "8": "ㄹ", "9": "" };
function finalOf(str) {
  // 문자열 끝 낱말의 받침: "" (없음), "ㄹ", 또는 기타 받침
  let t = str;
  if (t.endsWith(")")) {            // 괄호는 건너뛰고 괄호 앞 낱말에 맞춘다
    let depth = 0, i = t.length - 1;
    for (; i >= 0; i--) { if (t[i] === ")") depth++; else if (t[i] === "(") { depth--; if (depth === 0) break; } }
    t = t.slice(0, Math.max(i, 0));
  }
  const c = t[t.length - 1];
  if (c === undefined) return null;
  if (c in DIGIT_FINAL) return DIGIT_FINAL[c];
  if (c === "%" || c === "p") return "";                 // 퍼센트, 포인트
  if (/[A-Za-z]/.test(c)) return /[LMNRlmnr]/.test(c) ? "ㄴ" : "";   // 엘·엠·엔·알 외에는 받침 없음으로 본다
  const code = c.charCodeAt(0) - 0xac00;
  if (code >= 0 && code < 11172) { const jong = code % 28; return jong === 0 ? "" : (jong === 8 ? "ㄹ" : "ㄴ"); }
  return null;
}
function fixJosa(text) {
  return text.replace(/([0-9%A-Za-z)])(이다|다|을|를|은|는|이|가|과|와|으로|로)(?=[\s.,:;)\]]|$)/g, (m, prev, josa, off, whole) => {
    const f = finalOf(whole.slice(0, off + 1));
    if (f === null) return m;
    const has = f !== "";
    const pick = {
      "이다": has ? "이다" : "다", "다": has ? "이다" : "다", "을": has ? "을" : "를", "를": has ? "을" : "를",
      "은": has ? "은" : "는", "는": has ? "은" : "는", "이": has ? "이" : "가", "가": has ? "이" : "가",
      "과": has ? "과" : "와", "와": has ? "과" : "와",
      "으로": has && f !== "ㄹ" ? "으로" : "로", "로": has && f !== "ㄹ" ? "으로" : "로",
    }[josa];
    return prev + pick;
  });
}
function runs(text, opts = {}) {
  // **굵게** 표기를 TextRun으로 나눈다
  const parts = fixJosa(String(text)).split(/(\*\*[^*]+\*\*)/g).filter((s) => s.length);
  return parts.map((s) => s.startsWith("**")
    ? new TextRun({ text: s.slice(2, -2), bold: true, font: FONT, ...opts })
    : new TextRun({ text: s, font: FONT, ...opts }));
}
const P = (text, o = {}) => new Paragraph({
  children: runs(text, o.run || {}), spacing: { after: 120, line: 300 }, alignment: o.align || AlignmentType.JUSTIFIED,
  ...(o.indent === false ? {} : { indent: { firstLine: 0 } }),
});
const B = (text, level = 0) => new Paragraph({
  children: runs(text), numbering: { reference: "bullets", level }, spacing: { after: 60, line: 290 },
});
const N = (text, ref = "nums") => new Paragraph({
  children: runs(text), numbering: { reference: ref, level: 0 }, spacing: { after: 60, line: 290 },
});
const H1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun({ text: t, font: FONT })] });
const H2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun({ text: t, font: FONT })] });
const H3 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun({ text: t, font: FONT })] });
const CAP = (t) => new Paragraph({
  children: runs(t, { size: 19, bold: false }), alignment: AlignmentType.CENTER, spacing: { before: 60, after: 160 },
});
const NOTE = (t) => new Paragraph({
  children: runs(t, { size: 17, color: "555555" }), spacing: { before: 40, after: 180, line: 260 },
});

const border = { style: BorderStyle.SINGLE, size: 4, color: "999999" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(headers, rows, widths, o = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const fs_ = o.size || 17;
  const cell = (t, w, head, i) => new TableCell({
    borders, width: { size: w, type: WidthType.DXA },
    shading: head ? { fill: "DCE6F0", type: ShadingType.CLEAR, color: "auto" }
      : (o.highlight && o.highlight(i) ? { fill: "FFF4CC", type: ShadingType.CLEAR, color: "auto" } : undefined),
    margins: { top: 50, bottom: 50, left: 80, right: 80 },
    children: [new Paragraph({
      alignment: head || o.center ? AlignmentType.CENTER : AlignmentType.LEFT,
      children: [new TextRun({ text: String(t), font: FONT, size: fs_, bold: !!head })],
    })],
  });
  return new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [
      new TableRow({ tableHeader: true, children: headers.map((h, j) => cell(h, widths[j], true)) }),
      ...rows.map((r, i) => new TableRow({ children: r.map((t, j) => cell(t, widths[j], false, i)) })),
    ],
  });
}
function figure(name, widthDxa = TEXT_W) {
  const [w, h] = D.fig[name];
  const wpx = Math.round(widthDxa / 15);       // 1px = 15 DXA (96dpi)
  const hpx = Math.round(wpx * h / w);
  return new Paragraph({
    alignment: AlignmentType.CENTER, spacing: { before: 120, after: 40 },
    children: [new ImageRun({
      type: "png", data: fs.readFileSync(path.join(FIG, name + ".png")),
      transformation: { width: wpx, height: hpx },
      altText: { title: name, description: name, name },
    })],
  });
}
const S = D.sample, PF = D.perf_s, DM = D.dm_s, Y = D.by_year_s;
const cash = D.cash_s;
const bh = cash[0], rule = cash[1], stat = cash[cash.length - 1];

// ---------------------------------------------------------------- 본문
const body = [];

// 표지
body.push(
  new Paragraph({ spacing: { before: 2400 }, children: [] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 },
    children: [new TextRun({ text: "코스닥 하락 국면 예측과 현금비중 규칙", font: FONT, size: 40, bold: true })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 960 },
    children: [new TextRun({ text: "금리·신용·변동성·수급 지표의 표본 외 예측력 검증", font: FONT, size: 28 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 },
    children: [new TextRun({ text: "ECOT671 AI와 경제전망 실증연구 보고서", font: FONT, size: 24 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 },
    children: [new TextRun({ text: "서강대학교 2026년 2학기 · 백예인 교수", font: FONT, size: 22 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 },
    children: [new TextRun({ text: "정승호", font: FONT, size: 22 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER,
    children: [new TextRun({ text: "2026년 12월", font: FONT, size: 22 })] }),
  new Paragraph({ children: [new PageBreak()] }),
);

// 요약
body.push(H1("요약"));
body.push(P(`이 보고서는 금리·신용·변동성·수급 지표 10개로 코스닥이 향후 20거래일 안에 5% 이상 하락할 확률을 예측하고, 그 확률로 현금비중을 조절하는 규칙을 검증한다. 표본은 ${S.start} ~ ${S.end}의 ${S.n}주다. 2022년 1월부터 ${S.n_test}주를 시험 구간으로 두고, 4주마다 모형을 다시 추정하는 확장 추정구간 방식으로 표본 외 예측을 만들었다.`));
body.push(P(`시험 구간에서 브라이어 점수가 가장 낮은 모형은 VKOSPI 하나만 쓴 로지스틱 회귀(M1, ${PF.M1["브라이어"]})다. 랜덤포레스트(${PF.M4["브라이어"]})와 그래디언트 부스팅(${PF.M5["브라이어"]})은 M1과 설명변수 전체를 쓴 로지스틱 회귀(M2, ${PF.M2["브라이어"]})를 넘지 못했다. 수정 DM 검정에서 유의한 차이는 M1이 과거 평균(M0)보다 나은 경우(p = ${DM.M1_M0.p}) 하나다. M1의 우위는 대부분 2026년에서 나왔다. 2026년을 빼면 M2가 가장 낫고, 어느 차이도 유의하지 않다.`));
body.push(P(`SHAP 해석에서는 VKOSPI와 신용스프레드가 하락 확률을 가장 크게 움직였다. VKOSPI 효과는 시험 구간 상위 5분위(${D.vk_q80} 이상)에서 급격히 커진다. M1 확률로 현금비중을 30%로 낮추는 규칙은 시험 구간 누적수익률을 ${bh["누적수익률"]}에서 ${rule["누적수익률"]}로, 최대낙폭을 ${bh["최대낙폭"]}에서 ${rule["최대낙폭"]}로 줄였다. 신호는 2026년 두 시기에만 켜졌다. 이동 추정구간과 하이퍼파라미터 격자 전체를 봐도 머신러닝 모형은 M1을 넘지 못했다. 규칙의 성과는 임계값에 민감했다. 결과는 VKOSPI 급등을 위험 관리 신호로 쓰는 근거가 되지만, 하락을 일상적으로 맞히는 예측력의 근거로 보기는 어렵다.`));

// 1. 서론
body.push(H1("1. 서론"));
body.push(P("회사 펀드는 거의 항상 주식 100% 수준으로 운용되어 왔다. 이 방식은 상승장에서 시장 수익률을 온전히 따라가지만, 하락장의 손실도 그대로 떠안는다. 2022년 이후 코스닥은 금리 급등, 성장주 재평가, 2026년의 급등락을 거치며 큰 낙폭을 여러 번 겪었다. 현금비중을 조절하는 규칙이 위험 대비 성과를 개선하는지 정량 근거가 필요하다."));
body.push(P("연구질문은 세 가지다. 첫째, 금리·신용·변동성·수급 지표로 향후 4주 안에 코스닥이 5% 이상 하락할 확률을 예측할 수 있는가. 둘째, 랜덤포레스트와 그래디언트 부스팅은 로지스틱 회귀와 단순 규칙보다 표본 외 예측력을 개선하는가. 셋째, 예측 확률로 현금비중을 조절하는 규칙은 항상 주식 100%를 유지하는 경우보다 위험 대비 성과가 나은가."));
body.push(P("방법은 수업에서 다룬 도구를 그대로 쓴다. 로지스틱 회귀(L1), hv-블록 교차검증과 라쏘(L3), 확장 추정구간 표본 외 예측과 예측 평가(L4), 랜덤포레스트(L5), 그래디언트 부스팅과 예측결합(L6), SHAP 해석(L8)이다. Kleinberg et al.(2015)이 말한 예측 정책 문제처럼, 이 연구의 목표는 인과효과 추정이 아니라 의사결정에 쓸 확률의 정확도다. 금융위기 예측에 머신러닝을 적용한 Bluwstein et al.(2023)과 비교해 변수의 기여를 해석하고, Kalfa, Timmermann and van der Zwan(2024)의 지적에 따라 하이퍼파라미터 격자 전체의 성과 분포도 보고한다."));

// 2. 데이터와 방법론
body.push(H1("2. 데이터와 방법론"));
body.push(H2("2.1 자료와 표본"));
body.push(P(`빈도는 주별이고, 기준 시점은 매주 마지막 거래일 장 마감이다. 표본은 ${S.start} ~ ${S.end}의 ${S.n}주다. 학습 구간은 ${S.n_train}주(2021년까지), 시험 구간은 ${S.n_test}주(2022년 1월 이후)다. VKOSPI(KRX Open API)와 신용융자 잔고(금융투자협회 FreeSIS)가 2010년 1월 4일부터만 있어, 20거래일 변화율을 계산할 수 있는 첫 주인 2010년 2월 5일부터 표본을 시작했다.`));
body.push(table(["변수", "정의", "출처"], [
  ["vkospi", "VKOSPI(코스피 200 변동성지수) 종가", "KRX Open API"],
  ["vix", "미국 날짜가 기준일보다 앞선 마지막 VIX 종가", "사용자 보유 파일"],
  ["kosdaq_rvol20", "코스닥 일별 로그수익률의 20거래일 표준편차 × √252", "ECOS 802Y001"],
  ["term_spread", "국고채 10년 − 국고채 3년(%p)", "ECOS 817Y002"],
  ["credit_spread", "회사채 3년 AA- − 국고채 3년(%p)", "ECOS 817Y002"],
  ["usdkrw_chg4w", "원/달러 매매기준율의 20거래일 로그 변화율", "ECOS 731Y001"],
  ["foreign_flow_4w", "20거래일 외국인 순매수 합계 ÷ 20거래일 거래대금 합계", "ECOS 802Y001"],
  ["margin_chg4w", "신용융자 잔고(하루 늦춤)의 20영업일 로그 변화율", "FreeSIS"],
  ["kosdaq_ma20_gap", "코스닥 종가 ÷ 20거래일 이동평균 − 1", "ECOS 802Y001"],
  ["kosdaq_ret4w", "코스닥 20거래일 로그 수익률", "ECOS 802Y001"],
], [1900, 5512, 2000]));
body.push(CAP("표 1. 설명변수 정의와 출처"));
body.push(P("모든 설명변수는 기준 시점에 알 수 있는 값만 쓴다. VIX는 미국 시장이 한국보다 늦게 끝나므로, 미국 날짜가 기준일보다 앞선 마지막 거래일 종가(보통 미국 목요일 종가)를 붙였다. 신용융자 잔고는 공표 시차를 고려해 하루 늦춘 값을 썼다. 결측치는 직전 거래일 값으로 채우며, 표본 구간에서 5거래일을 넘는 연속 결측은 없다."));

body.push(H2("2.2 종속변수"));
body.push(P(`종속변수는 기준일 종가 대비 이후 20거래일(t+1 ~ t+20)의 최저 종가 수익률이 −5% 이하이면 1, 아니면 0이다. 전체 표본에서 1의 비율(기준 하락 비율)은 ${S.base}(${S.n_pos}/${S.n}주)다. 시험 구간의 비율(${S.base_test})이 학습 구간(${S.base_train})보다 크게 높다. 시험 구간의 하락 국면이 과거보다 잦았다는 뜻이며, 과거 평균에 기대는 예측은 불리해진다.`));
body.push(table(["종속변수", "전체", "학습", "시험", "건수"], D.base_rates, [2600, 1600, 1600, 1600, 2012], { center: true }));
body.push(CAP("표 2. 종속변수 정의별 기준 하락 비율"));
body.push(NOTE("주: (나)는 이후 20거래일 최저 종가 기준, (가)는 20거래일 뒤 종가의 누적수익률 기준이다. 기본 분석은 (나) −5%다."));

body.push(H2("2.3 모형과 추정"));
body.push(table(["번호", "모형", "설정"], [
  ["M0", "과거 평균 하락 빈도", "학습 자료의 1 비율을 예측 확률로 씀"],
  ["M1", "단순 규칙 로지스틱 회귀", "설명변수 vkospi 하나, 벌점 없음"],
  ["M2", "로지스틱 회귀", "설명변수 10개, 벌점 없음, 학습 자료 기준 표준화"],
  ["M3", "라쏘 로지스틱 회귀", "L1 벌점, 표준화, C ∈ {0.01, 0.03, 0.1, 0.3, 1, 3}"],
  ["M4", "랜덤포레스트", "나무 500개, max_depth ∈ {2, 3, 5}, max_features ∈ {sqrt, 0.5}, min_samples_leaf ∈ {5, 10, 20}"],
  ["M5", "그래디언트 부스팅", "learning_rate ∈ {0.01, 0.05, 0.1}, max_depth ∈ {1, 2, 3}, n_estimators ∈ {100, 300}, subsample 0.8"],
], [900, 2400, 6112]));
body.push(CAP("표 3. 비교 모형"));
body.push(P(`시험 구간 첫 주부터 4주마다 모형을 다시 추정했다(모두 ${S.n_refit}회, ${S.first_refit} ~ ${S.last_refit}). 종속변수가 20거래일 앞을 보므로, 재추정 시점 T에서는 종속변수가 T일까지 모두 확정된 주만 학습에 썼다. 첫 재추정의 학습 자료는 ${S.first_train_end}까지 ${S.first_train_n}주다. 하이퍼파라미터는 재추정 시점마다 학습 자료 안에서 hv-블록 교차검증(Racine 2000)으로 골랐다. 학습 자료를 시간 순서대로 연속된 5개 블록으로 나누고, 평가 블록 앞뒤 4주를 학습에서 빼며, 블록별 브라이어 점수의 평균이 가장 작은 조합을 택한다. 표준화의 기준값도 학습 자료로만 계산했다. 클래스 불균형 보정은 하지 않았다. 예측 확률을 그대로 평가하기 위해서다. 난수 시드는 42로 고정했다.`));

body.push(H2("2.4 평가와 해석 방법"));
body.push(P("주 지표는 브라이어 점수(예측 확률과 실제 0·1의 차이 제곱 평균)다. AUC(순위 판별력)와 로그 손실을 함께 보고, 정확도(임계값 0.5)는 보조 지표로 둔다. 두 모형의 주별 브라이어 손실 차이로 Diebold and Mariano(1995)의 검정을 하되, 표본이 작고 예측 시계가 겹치는 점을 고려해 Harvey, Leybourne and Newbold(1997)의 수정 통계량을 쓴다. 예측 시계는 4주, 장기분산은 Newey-West 방식(시차 3)으로 계산했다. 기준 모형은 M1과 M2다."));
body.push(P("변수의 기여는 시험 구간 브라이어 점수가 더 좋은 나무 모형에 SHAP(Lundberg and Lee 2017)의 TreeExplainer를 적용해 본다. 마지막 재추정 시점의 모형으로 시험 구간 관측치의 SHAP 값을 계산했다. SHAP 값은 변수가 예측을 얼마나 움직였는지 보여 줄 뿐 인과효과가 아니다."));
body.push(P(`현금비중 규칙은 예측 확률이 임계값을 넘는 주에 다음 주 현금비중을 30%로 두고, 그 외에는 주식 100%를 유지한다. 임계값은 학습 구간 기준 하락 비율(${S.first_refit_base})의 2배인 ${S.threshold}로 고정했다. 주식은 코스닥 가격지수 수익률, 현금은 CD 91일물 금리를 주별로 환산해 쓰고, 비중이 바뀐 만큼 편도 0.25%의 거래비용을 뺐다.`));

// 3. 실증 분석 결과
body.push(H1("3. 실증 분석 결과"));
body.push(H2("3.1 기술통계"));
body.push(figure("fig1_kosdaq_drawdown_shading"));
body.push(CAP("그림 1. 코스닥 지수와 향후 20거래일 내 5% 이상 하락 국면(음영)"));
body.push(P(`하락 국면 비율이 높은 해는 ${D.top_years.map((y) => `${y}년(${D.top_years_rate[y]})`).join(", ")}이다. 2026년에는 코스닥(주별 종가)이 ${D.k26.max_date} ${D.k26.max}에서 ${D.k26.min_date} ${D.k26.min}까지 ${D.k26.drop} 내리며 하락 국면이 길게 이어졌다.`));
body.push(table(["변수", "y=0 평균", "y=1 평균", "차이"], D.mean_by_target, [3400, 2000, 2000, 2012], { center: true }));
body.push(CAP("표 4. 학습 구간 하락 국면 여부별 설명변수 평균"));
body.push(P(`학습 구간에서 하락 국면 직전의 설명변수 평균은 평상시와 크게 다르지 않다. VKOSPI는 평균 ${D.mb_diff.vkospi}포인트 높고, 장단기 금리차는 ${D.mb_diff.term_spread}%p, 신용스프레드는 ${D.mb_diff.credit_spread}%p 차이다. 평균의 차이가 작다는 점은 예측이 쉽지 않음을 미리 보여 준다. 상관계수는 ${D.corr_top[0].a}와 ${D.corr_top[0].b}(${D.corr_top[0].r}), ${D.corr_top[1].a}와 ${D.corr_top[1].b}(${D.corr_top[1].r}) 사이에서 높다.`));

body.push(H2("3.2 표본 외 예측 성과"));
body.push(table(["모형", "이름", "AUC", "브라이어", "로그 손실", "정확도"], D.perf,
  [800, 3012, 1400, 1400, 1400, 1400], { center: true, highlight: (i) => D.perf[i][0] === PF.best }));
body.push(CAP(`표 5. 시험 구간 예측 성과(${S.n_test}주, 실제 하락 비율 ${S.test_rate})`));
body.push(NOTE(`주: 브라이어 점수와 로그 손실은 작을수록, AUC는 클수록 좋다. 노란 행이 브라이어 점수 최저 모형이다. 시험 구간 실제 하락 비율을 모든 주에 똑같이 예측하면 브라이어 점수는 ${PF.const_brier}다(사후 정보이므로 비교 기준으로만 씀).`));
body.push(P(`브라이어 점수는 M1(${PF.M1["브라이어"]})이 가장 낮고, M2(${PF.M2["브라이어"]}), M3(${PF.M3["브라이어"]}), M5(${PF.M5["브라이어"]}), M4(${PF.M4["브라이어"]}), M0(${PF.M0["브라이어"]}) 순이다. 시험 구간 실제 하락 비율을 상수로 예측한 경우(${PF.const_brier})보다 나은 모형은 ${PF.beat_const.join("와 ")}뿐이다. 사후 정보를 쓴 상수 예측조차 넘기 어렵다는 점은 예측 가능성이 크지 않음을 보여 준다. AUC는 M2(${PF.M2.AUC})가 가장 높아, 하락 주와 평상시 주의 순위를 가르는 힘은 M2가 앞선다. M2는 확률 수준이 들쭉날쭉해 브라이어 점수에서 손해를 봤다. M0의 AUC가 0.5보다 낮은 이유는 학습 자료가 늘수록 과거 평균이 천천히 움직이는 시간 추세 때문이며 의미는 없다.`));
body.push(table(["기준", "비교", "평균 손실 차이", "검정통계량", "p값"], D.dm, [1500, 1500, 2300, 2100, 2012], { center: true }));
body.push(CAP("표 6. 수정 DM 검정(h = 4, Newey-West 시차 3)"));
body.push(NOTE("주: 평균 손실 차이는 비교 모형의 브라이어 손실에서 기준 모형의 손실을 뺀 값이다. 양수이면 기준 모형이 더 정확하다."));
body.push(P(`수정 DM 검정에서 5% 수준으로 유의한 차이는 M1이 M0보다 나은 경우(차이 ${DM.M1_M0.d}, p = ${DM.M1_M0.p}) 하나다. M1 대비 M4(p = ${DM.M1_M4.p}), M5(p = ${DM.M1_M5.p})의 열세와 M2 대비 나머지 모형의 차이는 모두 유의하지 않다. 머신러닝 모형이 단순 모형보다 낫다는 증거는 없다.`));
body.push(figure("fig3_test_probabilities"));
body.push(CAP("그림 2. 시험 구간 모형별 예측 확률(선)과 실제 하락 국면(음영)"));
body.push(table(["연도", "주", "하락 비율", "M0", "M1", "M2", "M3", "M4", "M5"], D.by_year,
  [900, 600, 1100, 1135, 1135, 1135, 1135, 1135, 1137], { center: true }));
body.push(CAP("표 7. 연도별 브라이어 점수"));
body.push(P(`연도별로 보면 M1의 우위는 2026년에서 나온다. 2026년 M1의 브라이어 점수는 ${Y["2026"].M1}로 M0(${Y["2026"].M0})보다 크게 낮다. 2022~2025년에는 M1이 M0와 비슷하거나 조금 나쁘다. 2022년에는 M2(${Y["2022"].M2})가 가장 좋았다. 2026년 VKOSPI는 학습 구간 최댓값(${D.vk.train_max}, ${D.vk.train_max_date})을 넘는 주가 ${D.vk.test_above}주였고, 최고 ${D.vk.test_max}(${D.vk.test_max_date})까지 올랐다. 로지스틱 회귀는 이런 범위 밖 값에서 확률을 계속 높이지만, 나무 모형은 학습 자료에서 본 범위 안의 값으로 예측이 묶인다. 2026년 같은 극단적 변동성 국면에서 M1이 유리했던 이유다.`));

body.push(H2("3.3 어떤 변수가 예측에 기여했는가: SHAP 해석"));
body.push(P(`시험 구간 브라이어 점수가 더 좋은 나무 모형은 ${D.shap_model === "M5" ? "그래디언트 부스팅(M5)" : "랜덤포레스트(M4)"}이다. 마지막 재추정 시점(${S.last_refit}) 모형으로 시험 구간 ${S.n_test}주의 SHAP 값을 계산했다.`));
body.push(figure("fig4_shap_summary", 7600));
body.push(CAP("그림 3. SHAP 요약 그림(그래디언트 부스팅, 단위: 로그 오즈)"));
body.push(P(`하락 확률을 가장 많이 움직인 변수는 VKOSPI(평균 절댓값 ${D.shap_vals.vkospi})와 신용스프레드(${D.shap_vals.credit_spread})다. 장단기 금리차(${D.shap_vals.term_spread})가 그다음이고, 나머지 변수의 기여는 작다. VIX의 기여(${D.shap_vals.vix})는 거의 없다. VKOSPI와 VIX가 담는 정보가 겹치고, 코스닥에는 국내 옵션시장의 VKOSPI가 더 직접적인 신호이기 때문으로 해석한다.`));
body.push(figure("fig5_shap_dependence"));
body.push(CAP("그림 4. 상위 변수의 SHAP 의존도 그림"));
const bv = D.shap_bins_raw.vkospi, bc = D.shap_bins_raw.credit_spread, bt = D.shap_bins_raw.term_spread;
body.push(P(`비선형성은 뚜렷하다. VKOSPI는 하위 4개 분위(평균 ${bv[0][0].toFixed(1)} ~ ${bv[3][0].toFixed(1)})에서 SHAP 값이 ${bv[0][1].toFixed(3)} ~ ${bv[3][1].toFixed(3)}로 거의 0이다. 상위 분위(평균 ${bv[4][0].toFixed(1)})에서는 ${bv[4][1].toFixed(3)}로 뛴다. 변동성은 일정 수준(시험 구간 상위 5분위 경계 ${D.vk_q80})을 넘어야 하락 확률을 끌어올린다. 신용스프레드는 뒤집힌 U자 모양이다. 가장 낮은 분위(평균 ${bc[0][0].toFixed(2)}%p)에서 ${bc[0][1].toFixed(3)}, 중간 분위(${bc[1][0].toFixed(2)} ~ ${bc[3][0].toFixed(2)}%p)에서 ${bc[1][1].toFixed(3)} ~ ${bc[3][1].toFixed(3)}, 가장 높은 분위(평균 ${bc[4][0].toFixed(2)}%p)에서 ${bc[4][1].toFixed(3)}다. 이 모양은 자료에서도 확인된다. 마지막 재추정 시점의 학습 자료를 신용스프레드 5분위로 나누면 하락 비율은 ${D.cs_train_q.map((r) => r[1]).join(", ")}로, 4분위가 가장 높고 5분위에서 다시 낮아진다. 스프레드가 가장 높았던 주는 2010년, 2020년, 2022~2023년에 몰려 있고, 2010년과 2020년은 위기 직후 정책 지원 속에 주가가 회복하던 시기다. 시험 구간 최고치(${D.cs.max}%p, ${D.cs.max_date}) 무렵에는 실제로 하락 국면이 이어졌으므로, 최상위 구간의 음의 효과는 소수의 회복 국면을 반영한 결과로 보고 해석에 주의한다. 장단기 금리차는 좁을수록(평균 ${bt[0][0].toFixed(2)}%p 분위에서 ${bt[0][1].toFixed(3)}) 하락 확률을 높인다.`));
body.push(P("Bluwstein et al.(2023)은 신용 증가율과 수익률 곡선의 기울기를 금융위기의 핵심 예측 변수로 꼽고, 그 효과가 비선형이라고 보고했다. 이 연구에서도 수익률 곡선이 평탄할수록 하락 확률이 높고, 신용 관련 변수(신용스프레드, 신용융자 변화율)가 상위에 있다. 방향은 비슷하다. 다만 이 연구의 대상은 국가 단위 금융위기가 아니라 주식시장의 단기 하락이므로, 변동성 변수가 가장 크게 기여한다는 차이가 있다."));

body.push(H2("3.4 현금비중 규칙"));
body.push(P(`시험 구간 브라이어 점수가 가장 좋은 모형이 M1이므로 명세의 두 적용 대상(최우수 모형, M1)이 같다. 임계값 ${S.threshold}를 넘은 주는 ${S.n_test}주 중 ${D.spans.reduce((a, r) => a + Number(r[3]), 0)}주다.`));
body.push(table(["전략", "누적", "연율 수익률", "연율 변동성", "샤프", "최대낙폭", "변경", "평균 주식비중"], D.cash,
  [2612, 950, 1000, 1000, 850, 1000, 800, 1200], { center: true, size: 16 }));
body.push(CAP("표 8. 현금비중 규칙의 시험 구간 성과"));
body.push(NOTE("주: 마지막 행의 고정 비중(주식 70%) 전략은 명세의 비교 대상이 아니다. 성과가 신호 덕분인지, 평균 주식비중이 낮아진 덕분인지 가르기 위한 참고 기준이다. 샤프지수는 CD 91일물 대비 초과수익률 기준이다."));
body.push(figure("fig6_cash_rule_wealth"));
body.push(CAP("그림 5. 시험 구간 누적 자산"));
body.push(P(`M1 규칙은 항상 주식 100%보다 누적수익률(${rule["누적수익률"]} 대 ${bh["누적수익률"]}), 샤프지수(${rule["샤프지수"]} 대 ${bh["샤프지수"]}), 최대낙폭(${rule["최대낙폭"]} 대 ${bh["최대낙폭"]}) 모두 낫다. 현금비중 변경은 ${rule["현금비중_변경횟수"]}번, 평균 주식비중은 ${rule["평균_주식비중"]}다. 고정 70% 전략은 누적수익률(${stat["누적수익률"]})과 최대낙폭(${stat["최대낙폭"]})이 더 좋지만 샤프지수(${stat["샤프지수"]})는 100% 전략과 같다. 고정 비중은 수익과 위험을 함께 줄일 뿐이다. M1 규칙은 평균 주식비중을 ${D.eq_diff}%포인트만 낮추고도 샤프지수를 개선해, 신호의 시점이 맞았음을 보여 준다.`));
body.push(table(["모형", "시작", "끝", "주", "최대 확률", "기간 코스닥 수익률", "기간 하락 국면 비율"], D.spans,
  [800, 1350, 1350, 700, 1300, 1950, 1962], { center: true }));
body.push(CAP("표 9. M1 규칙의 신호 기간"));
body.push(P(`신호는 ${D.spans.map((r) => `${r[1]} ~ ${r[2]}(${r[3]}주)`).join(", ")}에만 켜졌다. 첫 기간 동안 신호가 켜진 주들의 다음 주 코스닥 수익률을 이어 붙이면 ${D.span1_ret}다. 규칙의 성과는 사실상 이 한 번의 국면에서 나왔다. 2022~2025년에는 확률이 임계값에 닿지 않아 규칙이 주식 100%와 같았다. 2022년 하락장을 피하지 못했다는 점도 함께 봐야 한다.`));

body.push(H2("3.5 강건성 점검 요약"));
body.push(...robustSummary());

// 4. 논의
body.push(H1("4. 논의: 다섯 질문에 대한 답"));
body.push(H3("① 어떤 모형의 성과가 가장 좋은가"));
body.push(P(`시험 구간 전체로는 VKOSPI 하나만 쓴 로지스틱 회귀(M1)가 가장 좋다(브라이어 ${PF.M1["브라이어"]}). M0보다 유의하게 낫지만(p = ${DM.M1_M0.p}), 다른 모형과의 차이는 유의하지 않다. 2026년을 빼면 M2가 가장 좋고 M1은 M0보다 나쁘다. "가장 좋은 모형"은 평가 기간과 하락 기준에 따라 바뀐다. 이동 추정구간과 −10% 기준에서는 M1이, −3% 기준에서는 그래디언트 부스팅이, 누적수익률 기준(가)에서는 M2가 가장 좋았다.`));
body.push(H3("② 예상과 다른 결과가 있었는가"));
body.push(P(`세 가지다. 첫째, 랜덤포레스트와 그래디언트 부스팅이 단순 로지스틱 회귀를 넘지 못했다. 첫 재추정의 학습 자료가 ${S.first_train_n}주이고 종속변수가 4주씩 겹쳐 실질 관측치는 더 적다. 이런 조건에서는 유연한 모형의 장점보다 분산이 커지는 비용이 크다. 둘째, 판별력(AUC)이 가장 높은 M2가 브라이어 점수로는 M1에 졌다. 순위를 잘 가르는 것과 확률 수준을 잘 맞추는 것은 다르다. 셋째, 성과가 2026년 한 해에 몰렸다. 시험 구간 하락 비율(${D.rate_pp.test})이 학습 구간(${D.rate_pp.train})보다 높아 과거 평균에 기댄 예측은 불리했고, 변동성이 학습 범위를 벗어나자 외삽이 가능한 로지스틱 회귀가 유리했다.`));
body.push(H3("③ 어떤 변수 또는 정보가 예측에 유용했는가"));
body.push(P("VKOSPI가 가장 유용했다. 나무 모형의 SHAP에서도 1위이고, VKOSPI 하나로 만든 M1이 전체 기간 최고 성과를 냈다. 신용스프레드와 장단기 금리차가 뒤를 잇는다. VIX, 외국인 순매수, 추세 변수의 기여는 작았다."));
body.push(H3("④ 결과를 경제적으로 어떻게 해석할 수 있는가"));
body.push(P("종속변수는 20거래일 안의 최저 종가로 정의되므로, 평균 수익률이 0이어도 변동성이 크면 −5%에 닿을 확률이 높아진다. 옵션시장이 매기는 미래 변동성인 VKOSPI가 가장 유용한 이유다. 변동성은 한번 높아지면 한동안 높게 유지되는 성질(변동성 군집)이 있어 다음 4주의 위험을 알려 준다. 신용스프레드와 평탄한 수익률 곡선은 자금 조달 여건이 나빠지는 국면을 뜻한다. 다만 신용스프레드가 이미 많이 벌어진 시기에는 주가도 이미 내려 있어, 효과가 단조롭지 않다. 이 연구의 결과는 '하락의 방향을 맞히는 예측'보다 '위험이 커진 국면을 알아보는 예측'에 가깝다."));
body.push(H3("⑤ 실무적으로 어떤 의미가 있는가"));
body.push(P(`첫째, 복잡한 머신러닝 모형보다 VKOSPI 기반의 단순 규칙이 현금비중 관리에 더 쓸모 있다. 규칙은 투명하고, 운용위원회에 설명하기 쉬우며, 이 연구에서 위험 대비 성과도 나았다. 둘째, 규칙은 자주 작동하지 않는다. 시험 구간 ${S.n_test}주 가운데 ${D.span_weeks}주만 신호가 켜졌고, 2022년 하락장은 피하지 못했다. 상시적인 하락 회피 수단이 아니라 극단적 변동성 국면의 손실을 줄이는 장치로 봐야 한다. 셋째, 성과 근거가 사실상 한 번의 국면에 기대므로, 규칙의 기대효과를 크게 잡으면 안 된다. 넷째, 규칙의 성과는 임계값에 민감하다. 임계값을 학습 구간 기준 하락 비율의 2.5배로 올리면 개선 폭이 크게 줄었다. 임계값은 이번 결과를 보고 고치지 말고, 현금비중 30%라는 제한적 조정으로 시작해 실제 운용 기록을 쌓으며 점검하는 편이 바람직하다. 나무 모형이나 예측결합에 기반한 규칙은 이 연구에서 개선이 작거나 없었으므로 권하지 않는다.`));

// 5. 결론
body.push(H1("5. 결론"));
body.push(P(`이 보고서는 2010~2026년 주별 자료로 코스닥의 향후 20거래일 5% 이상 하락 확률을 예측했다. 시험 구간에서 VKOSPI 하나만 쓴 로지스틱 회귀가 가장 정확했고, 랜덤포레스트와 그래디언트 부스팅은 단순 모형을 넘지 못했다. 모형 간 차이는 대부분 통계적으로 유의하지 않았고, 성과는 2026년의 극단적 변동성 국면에 몰렸다. SHAP 해석에서는 VKOSPI, 신용스프레드, 장단기 금리차가 주요 변수였고, VKOSPI는 ${D.vk_q80} 부근을 넘을 때 효과가 급변했다. M1 확률로 현금비중을 조절한 규칙은 시험 구간 샤프지수를 ${bh["샤프지수"]}에서 ${rule["샤프지수"]}로, 최대낙폭을 ${bh["최대낙폭"]}에서 ${rule["최대낙폭"]}로 개선했다.`));
body.push(P("한계도 분명하다. 시험 구간은 약 5년이고 강한 하락 국면은 몇 번뿐이라, 규칙의 성과를 일반화하기 어렵다. VKOSPI와 신용융자 잔고가 2010년부터만 있어 2008년 금융위기를 표본에 넣지 못했다. 현금비중 규칙에 적용할 모형은 명세에 따라 시험 구간 성과로 골랐으므로, 그 선택 자체에 사후 정보가 들어 있다. 거래비용은 지수 기준 단순 가정이며, 실제 펀드의 체결 비용과 다를 수 있다."));
body.push(P("향후 과제는 두 가지다. 표본 밖 기간(2027년 이후)에 규칙을 미리 정한 그대로 적용해 성과를 기록하고, 코스피와 업종 지수로 대상을 넓혀 같은 결과가 나오는지 확인하는 일이다."));

// 참고문헌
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
  children: [new TextRun({ text: t, font: FONT, size: 20 })], spacing: { after: 100, line: 280 },
  indent: { left: 567, hanging: 567 },
})));

// 부록
body.push(new Paragraph({ children: [new PageBreak()] }));
body.push(H1("부록"));
body.push(...appendix());

// ---------------------------------------------------------------- 강건성·부록 문단
function robustSummary() {
  if (!D.rob_roll) return [P("강건성 점검 결과는 부록에 있다.")];
  const R = D.rob_roll_s, G = D.rob_grid_s, E = D.rob_ex_s, TB = D.rob_tgt_best, TS = D.rob_tgt_s;
  const roll = Object.entries(R).filter(([k]) => k.startsWith("이동")).sort((a, b) => Number(a[1]["브라이어"]) - Number(b[1]["브라이어"]));
  const rk = (m) => R[`이동 추정구간(520주)|${m}`]["브라이어"];
  const cr = (mult, cw, key) => D.rob_cash_raw.find((r) => Math.abs(r["임계값_배수"] - mult) < 1e-9 && Math.abs(r["현금비중"] - cw) < 1e-9 && r["전략"].startsWith(key));
  const sh = (mult, cw, key) => Number(cr(mult, cw, key)["샤프지수"]).toFixed(3);
  const cu = (mult, cw, key) => (Number(cr(mult, cw, key)["누적수익률"]) * 100).toFixed(2) + "%";
  return [
    B(`**이동 추정구간(520주):** 브라이어 점수 최저 모형은 ${roll[0][0].split("|")[1]}(${roll[0][1]["브라이어"]})다. M2 ${rk("M2")}, M4 ${rk("M4")}, M5 ${rk("M5")}로 머신러닝 모형의 열위가 그대로다.`),
    B(`**예측결합(M2~M5 평균):** 브라이어 점수 ${R["확장 추정구간(기본)|ENS"]["브라이어"]}로 개별 머신러닝 모형보다 조금 낫지만 M1(${PF.M1["브라이어"]})에는 못 미친다.`),
    B(`**하이퍼파라미터 격자 전체:** 라쏘·랜덤포레스트·그래디언트 부스팅의 조합 ${D.rob_grid_total}개 가운데 시험 구간 브라이어 점수가 M1보다 낮은 조합은 ${D.rob_grid_below_m1}개다. 조합별 브라이어 점수는 랜덤포레스트 ${G.M4["브라이어_최소"]} ~ ${G.M4["브라이어_최대"]}, 그래디언트 부스팅 ${G.M5["브라이어_최소"]} ~ ${G.M5["브라이어_최대"]}다. 사후에 가장 좋은 조합을 골라도 결론이 바뀌지 않는다.`),
    B(`**2026년 제외(추가 점검):** 2022~2025년 ${D.rob_ex_n}주에서는 ${E.best}가 가장 좋고(${E[E.best]["브라이어"]}), M1(${E.M1["브라이어"]})은 M0(${E.M0["브라이어"]})보다 나쁘다. 모든 수정 DM 검정의 p값은 ${D.rob_ex_dm_minp} 이상이다.`),
    B(`**종속변수 변경:** 브라이어 점수 최저 모형은 (나) −3%에서 ${TB["(나) −3%"]}(${TS[`(나) −3%|${TB["(나) −3%"]}`]["브라이어"]}), (나) −10%에서 ${TB["(나) −10%"]}(${TS[`(나) −10%|${TB["(나) −10%"]}`]["브라이어"]}), (가) −5%에서 ${TB["(가) −5%"]}(${TS[`(가) −5%|${TB["(가) −5%"]}`]["브라이어"]})다. 작은 하락(−3%)에서는 나무 모형이, 큰 하락(−10%)에서는 VKOSPI 단순 규칙이 앞선다. 10% 수준에서 유의한 차이는 −10% 기준의 M1 대 M0 하나다.`),
    B(`**현금비중 규칙 변경:** 기본 설정(임계값 2배, 현금 30%)에서 M2 규칙의 샤프지수(${sh(2, 0.3, "M2")})는 M1 규칙(${sh(2, 0.3, "M1")})과 비슷하다. 랜덤포레스트(${sh(2, 0.3, "M4")}), 그래디언트 부스팅(${sh(2, 0.3, "M5")}), 예측결합(${sh(2, 0.3, "ENS")}) 규칙의 개선은 작거나 없다(100% 전략 ${sh(2, 0.3, "항상 주식 100%")}). 임계값을 2.5배로 올리면 M1 규칙의 누적수익률은 ${cu(2.5, 0.3, "M1")}, 샤프지수는 ${sh(2.5, 0.3, "M1")}로 개선 폭이 줄고, 1.5배로 내리면 ${cu(1.5, 0.3, "M1")}, ${sh(1.5, 0.3, "M1")}다. 현금비중을 50%로 높이면 M1 규칙의 샤프지수는 ${sh(2, 0.5, "M1")}다. 규칙의 성과는 임계값 선택에 민감하다(부록 표 A6).`),
  ];
}

function appendix() {
  const out = [];
  if (D.rob_roll) {
    out.push(H2("A1. 이동 추정구간과 예측결합"));
    out.push(table(["설정", "모형", "AUC", "브라이어", "로그 손실"], D.rob_roll, [3000, 1100, 1700, 1800, 1812], { center: true, size: 16 }));
    out.push(CAP("표 A1. 확장·이동 추정구간과 예측결합(ENS = M2~M5 평균)의 시험 구간 성과"));
    out.push(table(["기준", "비교", "평균 손실 차이", "검정통계량", "p값"], D.rob_dm_ens, [1500, 1500, 2300, 2100, 2012], { center: true }));
    out.push(CAP("표 A2. 예측결합의 수정 DM 검정"));
    out.push(H2("A2. 2026년을 뺀 시험 구간(추가 점검)"));
    out.push(P(`명세에 없는 추가 점검이다. 연도별 브라이어 점수에서 2026년의 차이가 커서, 그해를 빼고 다시 평가했다. 이 구간(${D.rob_ex_n}주)의 실제 하락 비율은 ${D.rob_ex_rate}다.`));
    out.push(table(["모형", "AUC", "브라이어", "로그 손실"], D.rob_ex, [1700, 2500, 2600, 2612], { center: true }));
    out.push(CAP("표 A3. 2022~2025년 예측 성과"));
    out.push(table(["기준", "비교", "평균 손실 차이", "검정통계량", "p값"], D.rob_ex_dm, [1500, 1500, 2300, 2100, 2012], { center: true, size: 16 }));
    out.push(CAP("표 A3-1. 2022~2025년 수정 DM 검정"));
    out.push(H2("A3. 하이퍼파라미터 격자 전체의 시험 구간 성과 분포"));
    out.push(P("각 조합을 모든 재추정 시점에 고정해 쓴 경우의 성과다. 최고 성과 하나만 보고하지 않기 위해 분포를 함께 적는다."));
    out.push(table(["모형", "조합", "브라이어 최소", "중앙값", "최대", "AUC 최소", "중앙값", "최대", "M0보다 나은 조합"], D.rob_grid,
      [700, 700, 1150, 1050, 1050, 1150, 1050, 1050, 1512], { center: true, size: 16 }));
    out.push(CAP("표 A4. 격자 조합별 시험 구간 성과 분포"));
    out.push(H2("A4. 종속변수 정의 변경"));
    out.push(table(["종속변수", "시험 하락 비율", "모형", "AUC", "브라이어", "로그 손실"], D.rob_tgt,
      [1700, 1500, 900, 1700, 1800, 1812], { center: true, size: 16 }));
    out.push(CAP("표 A5. 종속변수 정의별 시험 구간 성과"));
    if (D.rob_tgt_dm_sig.length) {
      out.push(table(["종속변수", "기준", "비교", "평균 손실 차이", "검정통계량", "p값"], D.rob_tgt_dm_sig,
        [1700, 1100, 1100, 2000, 1800, 1712], { center: true, size: 16 }));
      out.push(CAP("표 A5-1. 종속변수 변경 시 p값 0.10 미만인 수정 DM 검정"));
    }
    out.push(H2("A5. 현금비중 규칙 변경"));
    out.push(table(["임계값 배수", "현금비중", "전략", "누적", "샤프", "최대낙폭", "변경", "평균 주식비중"], D.rob_cash,
      [900, 800, 2912, 1000, 850, 1050, 700, 1200], { center: true, size: 15 }));
    out.push(CAP("표 A6. 임계값 배수와 현금비중을 바꾼 결과(ENS = M2~M5 평균)"));
  }
  out.push(H2("A6. 재추정 시점별 선택 하이퍼파라미터"));
  out.push(table(["모형", "하이퍼파라미터", "선택 횟수"], D.param_freq, [1000, 6912, 1500], { size: 16 }));
  out.push(CAP(`표 A7. hv-블록 교차검증으로 선택된 하이퍼파라미터 빈도(재추정 ${S.n_refit}회)`));
  out.push(H2("A7. 기술통계"));
  out.push(table(["변수", "평균", "표준편차", "최소", "중앙값", "최대"], D.desc, [2600, 1350, 1350, 1350, 1350, 1412], { center: true, size: 16 }));
  out.push(CAP(`표 A8. 설명변수와 종속변수의 기술통계(${S.n}주)`));
  out.push(H2("A8. 명세와 다른 점"));
  out.push(table(["항목", "명세", "실제", "이유"], [
    ["코스닥 지수·거래대금·외국인 순매수", "pykrx", "한국은행 ECOS 802Y001", "pykrx가 KRX 로그인을 요구해 실패함"],
    ["VKOSPI", "pykrx 또는 수동 CSV", "KRX Open API", "같은 KRX 자료를 공식 API로 받음"],
    ["원자료 끝", "2026-11-30", "코스닥 2026-12-18", "11월 주의 종속변수 계산에 12월 종가가 필요함"],
    ["표본 시작", "2009년 1월", "2010-02-05", "VKOSPI·신용융자 잔고가 2010-01-04부터만 있음"],
    ["로지스틱 회귀 인자", "penalty, C", "alpha(=1/C), l1_ratio", "scikit-learn 1.10의 인자 변경. 같은 모형임을 확인함"],
    ["현금비중 규칙 참고 행", "없음", "고정 비중 70% 추가", "신호 효과와 평균 비중 효과를 가르기 위함"],
    ["2026년 제외 점검", "없음", "부록 A2 추가", "성과가 한 해에 몰렸는지 확인하기 위함"],
    ["run_all.py 실행", "한 번에 실행", "02~07단계와 08단계로 나눠 실행", "작업 환경의 실행 시간 한도(2시간) 때문. 시드 고정으로 결과는 같음"],
  ], [2300, 1700, 2300, 3112], { size: 16 }));
  out.push(CAP("표 A9. 작업 명세와 다른 점"));
  out.push(H2("A9. 재현 방법"));
  out.push(P("코드와 자료는 저장소의 kosdaq_drawdown 폴더에 있다. 원자료는 data/raw에 한 번만 받아 두었고, python run_all.py를 실행하면 02~08단계 전체를 다시 계산해 이 보고서의 모든 표와 그림을 만든다. 라이브러리 버전은 outputs/environment.txt에 있다. 코드의 구성과 설정은 별도의 코드 명세서에 정리했다."));
  return out;
}

// ---------------------------------------------------------------- 문서
const doc = new Document({
  creator: "정승호", title: "코스닥 하락 국면 예측과 현금비중 규칙",
  styles: {
    default: { document: { run: { font: FONT, size: 21 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 30, bold: true, color: "1F3864" },
        paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 25, bold: true, color: "1F3864" },
        paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 22, bold: true },
        paragraph: { spacing: { before: 180, after: 80 }, keepNext: true, outlineLevel: 2 } },
    ],
  },
  numbering: {
    config: [
      { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 567, hanging: 284 } } } }] },
      { reference: "nums", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 567, hanging: 284 } } } }] },
    ],
  },
  sections: [{
    properties: { page: { size: { width: PAGE_W, height: PAGE_H }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 18 })] })] }) },
    children: body,
  }],
});

const outPath = path.join(ROOT, "report", "코스닥_하락국면예측_보고서.docx");
Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(outPath, buf); console.log("저장:", outPath); });
