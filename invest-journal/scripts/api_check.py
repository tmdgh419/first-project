# -*- coding: utf-8 -*-
"""
브리핑 파이프라인이 쓰는 외부 API가 살아 있는지 점검한다. 조회 전용 호출만 한다(주문 API 없음).
키는 환경변수로만 받는다: K_APP, K_SEC(키움), DART_API_KEY, KRX_API_KEY(선택).
사용: python scripts/api_check.py [--code 000660]
종료 코드: 0 필수 항목 모두 정상, 1 하나라도 실패
"""
import argparse, datetime as dt, os, sys, time

import requests

UA = {"User-Agent": "Mozilla/5.0"}
KST = dt.timezone(dt.timedelta(hours=9))
results = []


def check(name, required, fn):
    t = time.time()
    try:
        ok, note = fn()
    except Exception as e:  # noqa: BLE001
        ok, note = False, f"{type(e).__name__}: {str(e)[:120]}"
    results.append((name, required, ok, note, time.time() - t))


def kiwoom(code):
    a, s = os.getenv("K_APP", ""), os.getenv("K_SEC", "")
    if not (a and s):
        return False, "K_APP/K_SEC 없음"
    B = "https://api.kiwoom.com"
    tok, last = None, ""
    for _ in range(40):
        j = requests.post(f"{B}/oauth2/token", json={"grant_type": "client_credentials", "appkey": a, "secretkey": s}, timeout=20).json()
        if j.get("token"):
            tok = j["token"]; break
        last = j.get("return_msg", "")[:80]; time.sleep(1)
    if not tok:
        return False, f"토큰 실패: {last}"
    h = {"Content-Type": "application/json;charset=UTF-8", "authorization": f"Bearer {tok}"}
    notes, ok = [], True
    for api, path, body, pick in [
        ("ka10001", "stkinfo", {"stk_cd": code}, lambda d: f"{d.get('stk_nm')} 현재 {d.get('cur_prc')}"),
        ("ka10081", "chart", {"stk_cd": code, "base_dt": dt.datetime.now(KST).strftime("%Y%m%d"), "upd_stkpc_tp": "1"},
         lambda d: "일봉 {}".format((d.get("stk_dt_pole_chart_qry") or [{}])[0].get("dt"))),
    ]:
        d = {}
        for _ in range(40):
            d = requests.post(f"{B}/api/dostk/{path}", headers={**h, "api-id": api}, json=body, timeout=20).json()
            if d.get("return_code") == 0:
                break
            time.sleep(1)
        if d.get("return_code") == 0:
            notes.append(f"{api} OK({pick(d)})")
        else:
            ok = False; notes.append(f"{api} 실패({d.get('return_msg', '')[:60]})")
    requests.post(f"{B}/oauth2/revoke", json={"appkey": a, "secretkey": s, "token": tok}, timeout=20)
    return ok, "; ".join(notes)


def naver(code):
    j = requests.get(f"https://m.stock.naver.com/api/stock/{code}/basic", headers=UA, timeout=15).json()
    return bool(j.get("closePrice")), f"{j.get('stockName')} {j.get('closePrice')} ({j.get('fluctuationsRatio')}%) {j.get('marketStatus')}"


def naver_index():
    j = requests.get("https://m.stock.naver.com/api/index/KOSPI/basic", headers=UA, timeout=15).json()
    return bool(j.get("closePrice")), f"KOSPI {j.get('closePrice')} ({j.get('fluctuationsRatio')}%)"


def dart():
    k = os.getenv("DART_API_KEY", "")
    if not k:
        return False, "DART_API_KEY 없음"
    end = dt.datetime.now(KST).date()
    j = {}
    for i in range(6):
        try:
            j = requests.get("https://opendart.fss.or.kr/api/list.json", timeout=20, params={
                "crtfc_key": k, "bgn_de": (end - dt.timedelta(days=3)).strftime("%Y%m%d"),
                "end_de": end.strftime("%Y%m%d"), "page_count": 10}).json()
            break
        except requests.RequestException:
            time.sleep(2 + i * 2)
    return j.get("status") in ("000", "013"), f"status {j.get('status')} {j.get('message')} 총 {j.get('total_count')}건"


def krx():
    k = os.getenv("KRX_API_KEY", "")
    if not k:
        return False, "KRX_API_KEY 없음(미발급, 키움·네이버로 대체 중)"
    d = (dt.datetime.now(KST).date() - dt.timedelta(days=1)).strftime("%Y%m%d")
    r = requests.get("https://data-dbg.krx.co.kr/svc/apis/sto/stk_bydd_trd", headers={"AUTH_KEY": k}, params={"basDd": d}, timeout=20)
    return r.status_code == 200, f"HTTP {r.status_code}"


def naver_news():
    r = requests.get("https://search.naver.com/search.naver", headers=UA, timeout=15, params={"where": "news", "query": "삼성전자"})
    return r.status_code == 200 and len(r.text) > 50000, f"HTTP {r.status_code}, {len(r.text)//1024}KB"


def site(url):
    r = requests.get(url, headers=UA, timeout=15)
    return r.status_code < 400, f"HTTP {r.status_code}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", default="000660")
    a = ap.parse_args()
    check("키움 REST(ka10001·ka10081)", True, lambda: kiwoom(a.code))
    check("네이버 m.stock 시세", True, lambda: naver(a.code))
    check("네이버 m.stock 지수", True, naver_index)
    check("DART OpenAPI", True, dart)
    check("네이버 뉴스 검색", True, naver_news)
    check("다음 뉴스 검색", False, lambda: site("https://search.daum.net/search?w=news&q=%EC%82%BC%EC%84%B1%EC%A0%84%EC%9E%90"))
    check("KRX OpenAPI", False, krx)
    for nm, u in [("한국경제", "https://www.hankyung.com/"), ("연합뉴스", "https://www.yna.co.kr/")]:
        check(nm, False, lambda u=u: site(u))
    print(f"API 점검 {dt.datetime.now(KST):%Y-%m-%d %H:%M} KST")
    for nm, req, ok, note, sec in results:
        print(f"{'OK  ' if ok else ('FAIL' if req else 'WARN')} {nm:<26} {sec:4.1f}s  {note}")
    sys.exit(0 if all(ok for _, req, ok, *_ in results if req) else 1)
