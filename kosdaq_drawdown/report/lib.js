// 보고서 빌더 공통 도구: 서식, 표·그림 함수, 조사 보정, 강건성 요약·부록 문단, 문서 생성.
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
      keepNext: o.keep !== undefined ? o.keep : rows.length <= 20,   // 짧은 표는 쪽 경계에서 잘리지 않고 캡션과 함께 움직이게 한다
      alignment: head || o.center ? AlignmentType.CENTER : AlignmentType.LEFT,
      children: [new TextRun({ text: String(t), font: FONT, size: fs_, bold: !!head })],
    })],
  });
  return new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [
      new TableRow({ tableHeader: true, children: headers.map((h, j) => cell(h, widths[j], true)) }),
      ...rows.map((r, i) => new TableRow({ cantSplit: true, children: r.map((t, j) => cell(t, widths[j], false, i)) })),
    ],
  });
}
function figure(name, widthDxa = TEXT_W) {
  const [w, h] = D.fig[name];
  const wpx = Math.round(widthDxa / 15);       // 1px = 15 DXA (96dpi)
  const hpx = Math.round(wpx * h / w);
  return new Paragraph({
    alignment: AlignmentType.CENTER, spacing: { before: 120, after: 40 }, keepNext: true,
    children: [new ImageRun({
      type: "png", data: fs.readFileSync(fs.existsSync(path.join(FIG, name + ".png")) ? path.join(FIG, name + ".png") : path.join(__dirname, "figures", name + ".png")),
      transformation: { width: wpx, height: hpx },
      altText: { title: name, description: name, name },
    })],
  });
}
const S = D.sample, PF = D.perf_s, DM = D.dm_s, Y = D.by_year_s;
const cash = D.cash_s;
const bh = cash[0], rule = cash[1], stat = cash[cash.length - 1];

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
function makeDoc(body, outPath, title = "코스닥 하락 국면 예측과 현금비중 규칙") {
const doc = new Document({
  creator: "정승호", title,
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

return Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(outPath, buf); console.log("저장:", outPath); });
}

module.exports = {
  fs, path, Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun, AlignmentType,
  HeadingLevel, WidthType, BorderStyle, ShadingType, LevelFormat, PageNumber, Footer, PageBreak,
  ROOT, D, FONT, TEXT_W, runs, fixJosa, P, B, N, H1, H2, H3, CAP, NOTE, table, figure,
  S, PF, DM, Y, cash, bh, rule, stat, robustSummary, appendix, makeDoc,
};
