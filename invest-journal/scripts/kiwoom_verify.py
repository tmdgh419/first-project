# -*- coding: utf-8 -*-
"""
네이버 스냅샷 종가를 키움 REST ka10081(KRX 일봉, 조회 전용)과 대조한다.
키: 환경변수 K_APP, K_SEC. 주문 API는 호출하지 않는다.
클라우드 출구 IP가 돌아가며 바뀌어 일부 호출이 'IP 미등록(8050)'으로 실패한다. 성공할 때까지 재시도한다.
반드시 당일 16:00 전에 돌린다. 16:00 이후 ka10081 당일 봉 종가는 시간외 단일가(16:00~18:00) 체결로 바뀐다.
  (2026-12-15 확인: 12/14 봉 5종목이 시간외 가격으로 바뀜. 12/14 공식 종가는 12/15 ka10001 기준가와 스냅샷이 일치)
과거 날짜 공식 종가는 다음 거래일 ka10001 base_pric(기준가)로 확인한다.
출력: data/snapshot/kiwoom_YYYYMMDD.json, 스냅샷 meta.검증과 종목별 검증을 갱신한다.
종료 코드: 0 전 종목 일치, 3 불일치·실패 있음(내용 출력), 1 토큰 실패
사용: python scripts/kiwoom_verify.py --date YYYYMMDD
"""
import argparse, json, os, sys, time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = "https://api.kiwoom.com"
TRIES = 60


def token(a, s):
    for _ in range(TRIES):
        try:
            j = requests.post(f"{B}/oauth2/token", json={"grant_type": "client_credentials", "appkey": a, "secretkey": s}, timeout=20).json()
            if j.get("token"):
                return j["token"]
        except requests.RequestException:
            pass
        time.sleep(0.5)
    return None


def daily(tok, code, date):
    h = {"Content-Type": "application/json;charset=UTF-8", "authorization": f"Bearer {tok}", "api-id": "ka10081"}
    for i in range(TRIES):
        try:
            d = requests.post(f"{B}/api/dostk/chart", headers=h, json={"stk_cd": code, "base_dt": date, "upd_stkpc_tp": "1"}, timeout=20).json()
            if d.get("return_code") == 0:
                r = (d.get("stk_dt_pole_chart_qry") or [{}])[0]
                return {"dt": r.get("dt"), "종가": r.get("cur_prc"), "시가": r.get("open_pric"), "try": i + 1}
        except requests.RequestException:
            pass
        time.sleep(0.5)
    return {"fail": True}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    d = ap.parse_args().date
    a, s = os.getenv("K_APP", ""), os.getenv("K_SEC", "")
    if not (a and s):
        sys.exit("K_APP/K_SEC 환경변수가 없습니다.")
    sp = os.path.join(ROOT, "data", "snapshot", f"{d}.json")
    snap = json.load(open(sp, encoding="utf-8"))
    tok = token(a, s)
    if not tok:
        print("키움 토큰 발급 실패"); sys.exit(1)
    out, bad = {}, []
    for st in snap["종목"]:
        cd = st["코드"]
        k = daily(tok, cd, d)
        out[cd] = k
        if k.get("fail") or k.get("dt") != d:
            bad.append(f"{st['종목명']}({cd}) 키움 조회 실패/일자 불일치 {k}")
            continue
        kp = abs(float(k["종가"]))
        if kp != float(st["종가"]):
            bad.append(f"{st['종목명']}({cd}) 네이버 {st['종가']:,.0f} ≠ 키움 {kp:,.0f}")
            st["검증"] = f"불일치(키움 {kp:,.0f})"
        else:
            st["검증"] = "KRX종가(키움 일봉 일치)"
    requests.post(f"{B}/oauth2/revoke", json={"appkey": a, "secretkey": s, "token": tok}, timeout=20)
    n = len(snap["종목"])
    snap["meta"]["검증"] = f"키움 REST ka10081 KRX 일봉 종가와 {n - len(bad)}/{n}종목 일치"
    json.dump(out, open(os.path.join(ROOT, "data", "snapshot", f"kiwoom_{d}.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(snap, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(snap["meta"]["검증"])
    for b in bad:
        print(" -", b)
    sys.exit(3 if bad else 0)


if __name__ == "__main__":
    main()
