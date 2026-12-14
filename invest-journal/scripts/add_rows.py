# -*- coding: utf-8 -*-
"""
Claude가 작성한 당일 행(JSON)을 최신 일지 엑셀에 덧붙여 새 날짜 파일로 저장한다.
서식(27행 복사)·수식(B,G,M,N,O,Q)·셀 메모·검증·조건부서식을 규칙대로 처리한다.

사용: python scripts/add_rows.py data/rows/YYYYMMDD.json
JSON 형식: [{"C":"2026-12-11","D":"종목명","E":"코드","F":"이벤트기록","H":평단,"I":종가,"J":시총억,
            "K":..,"L":..,"P":..,"R":"한줄 코멘트","S":"상세 사유","T":"트리거","memo_I":"근거", ...}]
"""
import copy, datetime as dt, glob, json, os, re, sys
import openpyxl
from openpyxl.comments import Comment
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLS = "BCDEFGHIJKLMNOPQRST"
TEMPLATE_ROW = 27
ACTIONS = '"신규매수,추가매수,부분매도,전량매도,매수보류,매도보류,관찰지속,이벤트기록"'


def latest_journal():
    files = glob.glob(os.path.join(ROOT, "일지", "관심종목_일일투자일지_*.xlsx"))
    files = [f for f in files if not os.path.basename(f).startswith("~$")]
    return max(files, key=lambda f: re.findall(r"(\d{6})", os.path.basename(f))[-1])


def main(rows_path):
    rows = json.load(open(rows_path, encoding="utf-8"))
    src = latest_journal()
    day = max(r["C"] for r in rows)
    out = os.path.join(ROOT, "일지", f"관심종목_일일투자일지_{day[2:4]}{day[5:7]}{day[8:10]}.xlsx")

    wb = openpyxl.load_workbook(src)
    ws = wb["일일 투자일지"]

    # 같은 날짜 행이 이미 있으면 지우고 다시 쓴다(재실행 대비)
    last = 5
    for r in range(6, ws.max_row + 1):
        c = ws.cell(r, 3).value
        if c is None:
            continue
        if str(c)[:10] == day and os.path.abspath(src) == os.path.abspath(out):
            for col in COLS:
                ws[f"{col}{r}"].value = None
                ws[f"{col}{r}"].comment = None
            continue
        last = r
    start = last + 1

    cf_rules = [rule for cf in ws.conditional_formatting for rule in cf.rules]
    ws.conditional_formatting = type(ws.conditional_formatting)()

    for i, rec in enumerate(rows):
        row = start + i
        for c in COLS:
            ws[f"{c}{row}"]._style = copy.copy(ws[f"{c}{TEMPLATE_ROW}"]._style)
            ws[f"{c}{row}"].value = None
            ws[f"{c}{row}"].comment = None
        ws.row_dimensions[row].height = ws.row_dimensions[TEMPLATE_ROW].height
        ws[f"B{row}"] = f'=IF(C{row}="","",ROW()-6)'
        ws[f"C{row}"] = dt.datetime.strptime(rec["C"], "%Y-%m-%d")
        for c in "DEFHIJKLPRST":
            v = rec.get(c)
            ws[f"{c}{row}"] = None if v == "" else v
        ws[f"G{row}"] = f'=IF(OR(H{row}="",I{row}=""),"",(I{row}/H{row})-1)'
        ws[f"M{row}"] = f'=IF(OR(K{row}="",L{row}="",L{row}=0),"",ROUND(K{row}/L{row}*100,1))'
        ws[f"N{row}"] = f'=IF(OR(J{row}="",K{row}="",K{row}=0),"",ROUND(J{row}/K{row},1))'
        ws[f"O{row}"] = f'=IF(OR(J{row}="",L{row}="",L{row}=0),"",ROUND(J{row}/L{row},2))'
        ws[f"Q{row}"] = f'=IF(OR(P{row}="",I{row}="",I{row}=0),"",ROUND(P{row}/I{row}*100,2))'
        ws[f"G{row}"].number_format = "0.00%"
        ws[f"H{row}"].number_format = "#,##0"
        for k, v in rec.items():
            if k.startswith("memo_") and v:
                cm = Comment(str(v), "Claude")
                cm.width, cm.height = 320, 140
                ws[f"{k[5:]}{row}"].comment = cm

    end = start + len(rows) - 1
    ws.data_validations.dataValidation = []
    dv = DataValidation(type="list", formula1=ACTIONS, allow_blank=True, showErrorMessage=True,
                        error="리스트에서 선택해 주세요.")
    dv.add(f"F6:F{end}")
    ws.add_data_validation(dv)
    for rule in cf_rules:
        ws.conditional_formatting.add(f"F6:F{end}", rule)
    ws.print_area = f"B5:T{end}"
    wb.save(out)
    print(f"{os.path.basename(src)} → {os.path.basename(out)}: {len(rows)}행 추가({start}~{end}행)")


if __name__ == "__main__":
    main(sys.argv[1])
