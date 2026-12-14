# -*- coding: utf-8 -*-
"""
DART OpenAPI 재무·지분 자료 수집 (FnDataguide 대체)
실행 환경: 본인 PC (pip install requests pandas)
준비물:
  1) OpenDART 인증키 (opendart.fss.or.kr 회원가입 후 발급)
  2) tickers.txt : 종목코드 6자리를 한 줄에 하나씩 (한국ESG기준원 등급 보유 기업, 시장 구분은 프로그램이 처리)
실행: python dart_collect.py 인증키
결과:
  dart_fin.csv     : 종목코드, 연도, 자산총계, 부채총계, 자본총계, 매출액, 당기순이익, 재무제표구분(CFS/OFS)
  dart_major.csv   : 종목코드, 연도, 최대주주 및 특수관계인 기말 지분율(%)
  dart_company.csv : 종목코드, 회사명, 시장구분, 업종코드(KSIC), 결산월
호출 수: 약 800개사 기준 1만 건 내외(일일 한도 약 2만 건), 소요 시간 약 1시간
"""
import io, os, sys, time, zipfile
import xml.etree.ElementTree as ET
import requests
import pandas as pd

KEY = sys.argv[1]
BASE = "https://opendart.fss.or.kr/api"
YEARS = range(2015, 2026)          # 다중회사 주요계정은 2015년부터 제공
REPORT = "11011"                    # 사업보고서
SLEEP = 0.15
TIMEOUT = 180                       # 다중회사 조회는 100개사 기준 응답에 70초 이상 걸림
BATCH = 20                          # 다중회사 조회 1회당 회사 수

def get(url, params):
    for _ in range(3):
        try:
            r = requests.get(url, params=params, timeout=TIMEOUT)
            j = r.json()
            if j.get("status") == "020":           # 요청 제한 초과
                print("요청 한도 초과: 내일 이어서 실행하세요"); sys.exit(2)
            if j.get("status") in ("010", "011", "012", "901"):   # 인증키 오류
                print("인증키 오류:", j.get("message")); sys.exit(2)
            return j
        except Exception as e:
            print("재시도:", e); time.sleep(2)
    raise RuntimeError("3회 재시도 실패: " + url)

def num(x):
    try:
        return float(str(x).replace(",", "").strip())
    except Exception:
        return None

# ---------------------------------------------------------------- 0. 고유번호 매핑
# corpCode.xml 은 수 MB 이고 서버 전송이 느릴 때가 있다(클라우드에서 120초에 1.8MB).
# 받아 둔 corpCode.zip 이 7일 이내면 재사용하고, 없으면 넉넉한 시간으로 받아 저장한다.
CORP_ZIP = "corpCode.zip"
if not (os.path.exists(CORP_ZIP) and time.time() - os.path.getmtime(CORP_ZIP) < 7 * 86400):
    z = requests.get(f"{BASE}/corpCode.xml", params={"crtfc_key": KEY}, timeout=900)
    z.raise_for_status()
    open(CORP_ZIP, "wb").write(z.content)
root = ET.fromstring(zipfile.ZipFile(CORP_ZIP).read("CORPCODE.xml"))
code_map = {e.findtext("stock_code").strip(): e.findtext("corp_code")
            for e in root.iter("list") if e.findtext("stock_code").strip()}
tickers = [t.strip().zfill(6) for t in open("tickers.txt", encoding="utf-8") if t.strip()]
corp = {t: code_map[t] for t in tickers if t in code_map}
print(f"종목 {len(tickers)}개 중 고유번호 확인 {len(corp)}개")
inv = {v: k for k, v in corp.items()}

# ---------------------------------------------------------------- 1. 기업개황
if os.path.exists("dart_company.csv"):
    rows = pd.read_csv("dart_company.csv", dtype=str).to_dict("records")
    print("기업개황: 기존 파일 사용")
else:
    rows = []
    for t, c in corp.items():
        j = get(f"{BASE}/company.json", {"crtfc_key": KEY, "corp_code": c})
        rows.append({"stock_code": t, "corp_name": j.get("corp_name"), "corp_cls": j.get("corp_cls"),
                     "induty_code": j.get("induty_code"), "acc_mt": j.get("acc_mt")})
        time.sleep(SLEEP)
    pd.DataFrame(rows).to_csv("dart_company.csv", index=False, encoding="utf-8-sig")
# 유가증권시장(corp_cls = Y) 기업만 남겨 이후 조회 횟수를 줄임
kospi = {r["stock_code"] for r in rows if r["corp_cls"] == "Y"}
corp = {t: c for t, c in corp.items() if t in kospi}
inv = {v: k for k, v in corp.items()}
print(f"기업개황 완료: 유가증권시장 {len(corp)}개사만 이후 단계 진행")

# ---------------------------------------------------------------- 2. 다중회사 주요계정
if os.path.exists("dart_fin.csv"):
    print("재무: 기존 파일 사용")
else:
    ACC = {"자산총계": "assets", "부채총계": "debt", "자본총계": "equity", "매출액": "sales", "당기순이익": "net_income"}
    RAW, DONE = "dart_fin_raw.csv", "dart_fin_done.txt"     # 배치 단위 중간 저장·완료 기록
    done = set(open(DONE).read().split()) if os.path.exists(DONE) else set()
    codes = list(corp.values())
    for y in YEARS:
        for i in range(0, len(codes), BATCH):
            tag = f"{y}:{i}"
            if tag in done:
                continue
            j = get(f"{BASE}/fnlttMultiAcnt.json", {"crtfc_key": KEY, "corp_code": ",".join(codes[i:i + BATCH]),
                                                     "bsns_year": str(y), "reprt_code": REPORT})
            fin = []
            for r in j.get("list", []):
                name = r.get("account_nm", "").replace(" ", "")
                key = next((v for k, v in ACC.items() if name.startswith(k)), None)
                if key is None:
                    continue
                t = r.get("stock_code") or inv.get(r.get("corp_code"))
                fin.append({"stock_code": t, "year": y, "fs_div": r.get("fs_div"), "item": key,
                            "value": num(r.get("thstrm_amount"))})
                if y == 2015 and key == "sales":           # 2015년 보고서의 전기 금액 = 2014년 매출액
                    fin.append({"stock_code": t, "year": 2014, "fs_div": r.get("fs_div"), "item": key,
                                "value": num(r.get("frmtrm_amount"))})
            if fin:
                pd.DataFrame(fin).to_csv(RAW, mode="a", header=not os.path.exists(RAW), index=False, encoding="utf-8-sig")
            with open(DONE, "a") as fh:
                fh.write(tag + "\n")
            time.sleep(SLEEP)
        print(f"{y}년 재무 완료", flush=True)
    fin = pd.read_csv(RAW, dtype={"stock_code": str}).drop_duplicates().to_dict("records")
    f = pd.DataFrame(fin).dropna(subset=["stock_code"])
    f["cfs"] = (f["fs_div"] == "CFS").astype(int)            # 연결 우선, 없으면 별도
    f = f.sort_values("cfs", ascending=False).drop_duplicates(["stock_code", "year", "item"])
    wide = f.pivot_table(index=["stock_code", "year"], columns="item", values="value", aggfunc="first").reset_index()
    wide = wide.merge(f.groupby(["stock_code", "year"])["fs_div"].first().reset_index(), on=["stock_code", "year"])
    wide.to_csv("dart_fin.csv", index=False, encoding="utf-8-sig")

# ---------------------------------------------------------------- 3. 최대주주 및 특수관계인 지분율
OUT = "dart_major.csv"
done = set(pd.read_csv(OUT, dtype=str)["stock_code"]) if os.path.exists(OUT) else set()
print(f"지분율: 기존 {len(done)}개사 건너뜀, 남은 {len(set(corp) - done)}개사")
for t, c in corp.items():
    if t in done:
        continue
    maj = []
    for y in YEARS:
        j = get(f"{BASE}/hyslrSttus.json", {"crtfc_key": KEY, "corp_code": c, "bsns_year": str(y), "reprt_code": REPORT})
        raw = j.get("list", [])
        lst = [r for r in raw if str(r.get("stock_knd", "")).strip() == "보통주"] or \
            [r for r in raw if "보통" in str(r.get("stock_knd", ""))] or raw     # '보통주 외' 행 배제
        total = [num(r.get("trmend_posesn_stock_qota_rt")) for r in lst if str(r.get("nm", "")).strip() in ("계", "합계")]
        total = [v for v in total if v is not None]                              # 값이 '-'인 합계 행 배제
        share = total[0] if total else \
            sum(filter(None, (num(r.get("trmend_posesn_stock_qota_rt")) for r in lst))) or None
        maj.append({"stock_code": t, "year": y, "major_share": share})
        time.sleep(SLEEP)
    # 한 기업의 전 연도를 받은 뒤 한 번에 기록 → 중단돼도 기업 단위로 온전함
    pd.DataFrame(maj).to_csv(OUT, mode="a", header=not os.path.exists(OUT), index=False, encoding="utf-8-sig")
    print("지분율:", t, flush=True)
print("전체 완료")
