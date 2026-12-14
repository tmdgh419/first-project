# -*- coding: utf-8 -*-
"""브리핑 대시보드에 쓸 문서(JSON)를 만든다. 사용: python scripts/brief_docs.py urls.json  → briefing/db/*.json"""
import datetime as dt, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
urls = json.load(open(sys.argv[1], encoding="utf-8"))   # {"holdings": "/_blob/..", ...}
now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")
D = {
 "holdings": ("보유 종목 종가·기여도", "통합명세부 56종목의 오늘 KRX 종가, 명세부 종가 대비 등락, 평단 대비, 수량×가격변동 일손익"),
 "issues": ("일지 기록 종목", "오늘 일지에 행을 추가한 종목과 한줄 코멘트·B·M·P·트리거"),
 "meta": ("기준일·지수·수급", "브리핑 기준일, 지수와 투자자별 수급 요약(기사 기준)"),
 "summary": ("헤드라인과 요약", "Claude가 기사·공시·시세를 읽고 쓴 오늘의 요약 문장"),
 "market": ("시장 요약", "지수·수급·해외 재료 요약(기사 기준)"),
 "actions": ("대응 방안", "종목별 보유·검토·확인 항목"),
 "schedule": ("다가오는 일정", "보호예수 해제·실적·공개매수 마감 등"),
}
out = os.path.join(ROOT, "briefing", "db"); os.makedirs(out, exist_ok=True)
for k, (t, desc) in D.items():
    json.dump({"title": t, "description": desc, "source": {"kind": "file", "url": urls[k], "name": f"{k}.json", "format": "json"},
               "updated": {"at": now, "by": "Claude (일일 장마감 점검)"}}, open(f"{out}/datasets_{k}.json", "w", encoding="utf-8"), ensure_ascii=False)
json.dump({"title": "보유종목 장마감 브리핑", "lang": "ko"}, open(f"{out}/dash_meta.json", "w", encoding="utf-8"), ensure_ascii=False)
json.dump({"text": open(os.path.join(ROOT, "briefing", "index.html"), encoding="utf-8").read()}, open(f"{out}/files_index.json", "w", encoding="utf-8"), ensure_ascii=False)
print("ok", out)
