# -*- coding: utf-8 -*-
"""
장 마감 직후(15:31~15:39 KST) 네이버 증권 모바일 API로 보유 종목 KRX 종가를 스냅샷한다.

왜 이 시간인가:
  네이버 '종가'는 15:40부터 NXT 애프터마켓(~20:00), 16:00부터 KRX 시간외 단일가(~18:00)
  체결가로 덮어써진다. 15:30~15:40 사이에만 KRX 정규장 종가와 같다.
  (검증: 비NXT·NXT 종목 모두 네이버 일별 종가가 KRX 공식 종가와 달랐다)

검증: 장 마감(CLOSE) 상태에서 체결시각(localTradedAt)이 오늘 15:31 이전이면 'KRX종가', 아니면 '재확인'.
종료 코드: 0 정상, 2 휴장(전 종목 체결일 ≠ 오늘), 1 수집 실패
사용: python scripts/naver_snapshot.py [--date YYYYMMDD] [--codes 입력/보유종목.json]
"""
import argparse, datetime as dt, json, os, sys, time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0"}
API = "https://m.stock.naver.com/api/stock/{code}/{kind}"


def num(s):
    if s is None:
        return None
    s = str(s).replace(",", "").replace("%", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def eok(s):
    """'843조 9,181억' → 8439181 (억원)"""
    if not s:
        return None
    s = str(s).replace(",", "").replace(" ", "")
    jo, _, rest = s.partition("조") if "조" in s else ("0", "", s)
    rest = rest.replace("억", "") or "0"
    try:
        return int(float(jo) * 10000 + float(rest))
    except ValueError:
        return None


def fetch(code, kind, tries=3):
    for i in range(tries):
        try:
            r = requests.get(API.format(code=code, kind=kind), headers=UA, timeout=10)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(1 + i)
    raise RuntimeError(f"{code} {kind}: {err}")


def snap(code, today):
    b = fetch(code, "basic")
    it = fetch(code, "integration")
    info = {x.get("code"): x.get("value") for x in it.get("totalInfos", [])}
    t = b.get("localTradedAt", "")
    traded_day, traded_time = t[:10].replace("-", ""), t[11:19]
    ok = traded_day == today and traded_time <= "15:31:00" and b.get("marketStatus") == "CLOSE"
    return {
        "코드": code, "naver명": b.get("stockName"),
        "종가": num(b.get("closePrice")), "전일대비": num(b.get("compareToPreviousClosePrice")),
        "등락률": num(b.get("fluctuationsRatio")), "전일종가": num(info.get("lastClosePrice")),
        "시가": num(info.get("openPrice")), "고가": num(info.get("highPrice")), "저가": num(info.get("lowPrice")),
        "거래대금": info.get("accumulatedTradingValue"), "시가총액_억_naver": eok(info.get("marketValue")),
        "외국인비율": info.get("foreignRate"), "NXT상장": bool(b.get("overMarketPriceInfo")),
        "체결시각": t, "시장상태": b.get("marketStatus"), "거래상태": (b.get("tradeStopType") or {}).get("text"),
        "검증": "KRX종가" if ok else "재확인", "체결일": traded_day, "출처": "네이버 모바일 API 스냅샷",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y%m%d"))
    ap.add_argument("--codes", default=os.path.join(ROOT, "입력", "보유종목.json"))
    a = ap.parse_args()
    hold = json.load(open(a.codes, encoding="utf-8"))
    out, fail = [], []
    for h in hold:
        try:
            row = snap(h["코드"], a.date)
            row["종목명"] = h["종목명"]
            out.append(row)
        except Exception as e:  # noqa: BLE001
            fail.append(f"{h['종목명']}({h['코드']}): {e}")
        time.sleep(0.1)
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")
    if not out:
        print("수집 실패: 응답 없음", *fail, sep="\n")
        sys.exit(1)
    if all(r["체결일"] != a.date for r in out):
        print(f"{a.date} 휴장: 전 종목 마지막 체결일이 오늘이 아님")
        sys.exit(2)
    os.makedirs(os.path.join(ROOT, "data", "snapshot"), exist_ok=True)
    path = os.path.join(ROOT, "data", "snapshot", f"{a.date}.json")
    json.dump({"meta": {"날짜": a.date, "수집시각": now, "종목수": len(out), "실패": fail}, "종목": out},
              open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    rc = [r["종목명"] for r in out if r["검증"] != "KRX종가"]
    print(f"저장: {path} / {len(out)}종목, 재확인 {len(rc)} {rc} / 실패 {len(fail)}")
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
