"""DART 공시 목록 수집 (주요사항보고 B, 거래소공시 I) 2017-01 ~ 현재.
원본: data/raw/dart/list/<유형>_<YYYYMM>_p<쪽>.json (월 단위, 받은 달은 건너뜀; 이번 달은 매번 새로)
결과: data/processed/dart_list.parquet
     data/processed/dart_events.parquet  (공급계약·자사주·유상증자·CB/BW 등 분류, 정정공시 표시)
공시일(rcept_dt)이 시장에 알려진 날이다. 장 마감 후 공시가 많으므로 점수 반영은 다음 거래일부터 한다(build_panel에서 처리)."""
import os, re, json, time, pathlib, datetime, requests, pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/dart/list"
URL = "https://opendart.fss.or.kr/api/list.json"

def key():
    for line in open(ROOT / ".env", encoding="utf-8"):
        if line.startswith("DART_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("DART_API_KEY 없음")

def months(start="2017-01"):
    m = pd.Period(start, "M"); end = pd.Period(datetime.date.today(), "M")
    while m <= end:
        yield m; m += 1

def fetch_month(k, ty, m):
    cur = m == pd.Period(datetime.date.today(), "M")
    page, total = 1, 1
    while page <= total:
        f = RAW / f"{ty}_{m.strftime('%Y%m')}_p{page}.json"
        if f.exists() and not cur:
            d = json.loads(f.read_text(encoding="utf-8"))
        else:
            for t in range(4):
                try:
                    r = requests.get(URL, params=dict(crtfc_key=k, bgn_de=m.start_time.strftime("%Y%m%d"),
                                     end_de=m.end_time.strftime("%Y%m%d"), pblntf_ty=ty, page_no=page, page_count=100), timeout=30)
                    d = r.json(); break
                except Exception:
                    time.sleep(3 * (t + 1))
            if d["status"] == "013":   # 조회 데이터 없음
                return
            if d["status"] != "000":
                raise SystemExit(f"DART 오류 {d['status']} {d['message']}")
            f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            time.sleep(0.15)
        total = d.get("total_page", 1); page += 1

CATS = [  # (분류, 보고서명 정규식)
    ("contract", r"단일판매|공급계약"),
    ("buyback", r"자기주식취득결정|자기주식취득신탁계약체결결정"),
    ("buyback_cancel", r"자기주식소각결정|주식소각결정"),
    ("rights_offering", r"유상증자결정"),
    ("bonus_issue", r"무상증자결정"),
    ("cb_bw", r"전환사채권발행결정|신주인수권부사채권발행결정|교환사채권발행결정"),
    ("tech_transfer", r"기술이전|기술도입"),
    ("clinical", r"임상시험|품목허가"),
    ("merger_split", r"합병결정|분할결정|분할합병결정"),
    ("treasury_disposal", r"자기주식처분결정"),
]

def merge():
    rows = []
    for f in sorted(RAW.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        ty = f.name.split("_")[0]
        for x in d.get("list", []):
            x["pblntf_ty"] = ty; rows.append(x)
    df = pd.DataFrame(rows).drop_duplicates("rcept_no")
    df["rcept_dt"] = pd.to_datetime(df["rcept_dt"])
    df["is_correction"] = df["report_nm"].str.contains(r"\[기재정정\]|\[정정|\[첨부정정\]|\[발행조건확정\]")
    df["is_withdrawal"] = df["report_nm"].str.contains(r"철회|취소")
    df = df.sort_values("rcept_no")
    df.to_parquet(ROOT / "data/processed/dart_list.parquet", index=False)
    ev = []
    for cat, pat in CATS:
        s = df[df["report_nm"].str.contains(pat) & df["stock_code"].str.strip().ne("")].copy()
        s["category"] = cat; ev.append(s)
    ev = pd.concat(ev, ignore_index=True)[["rcept_dt", "rcept_no", "stock_code", "corp_code", "corp_name", "corp_cls",
                        "category", "report_nm", "is_correction", "is_withdrawal", "pblntf_ty"]]
    ev.to_parquet(ROOT / "data/processed/dart_events.parquet", index=False)
    print("list", len(df), "events", len(ev))
    print(ev[~ev.is_correction].groupby([ev.rcept_dt.dt.year, "category"]).size().unstack(fill_value=0).to_string())

if __name__ == "__main__":
    import sys
    RAW.mkdir(parents=True, exist_ok=True)
    if "--merge-only" not in sys.argv:
        k = key()
        for m in months():
            for ty in ("B", "I"):
                fetch_month(k, ty, m)
            print(m, flush=True)
    merge()
