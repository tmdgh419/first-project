# -*- coding: utf-8 -*-
"""
네이버 뉴스 검색으로 종목별 당일 기사 목록(제목·언론사·경과시간·요약·링크)을 모은다.
기사 본문 판단은 Claude가 한다. 이 스크립트는 후보만 모은다.

사용:
  python scripts/news.py --date 20261214 "SK하이닉스" "삼성전자"
  python scripts/news.py --date 20261214 --holdings      # 입력/보유종목.json 전 종목
결과: data/news/YYYYMMDD.json  (종목명 → 기사 목록)
"""
import argparse, html, json, os, re, sys, time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
S = r'((?:[^"\\]|\\.)*)'
ITEM = re.compile(r'"content":"' + S + r'","contentHref":"([^"]+)".*?"subTexts":\[\{"text":"([^"]*)"\}[^\]]*\],"title":"'
                  + S + r'","titleHref":"[^"]*"\},"title":"' + S + r'","titleHref":"([^"]+)"', re.S)


def clean(s):
    s = json.loads(f'"{s}"') if s else ""
    return html.unescape(re.sub(r"</?mark>", "", s)).strip()


def search(query, date, pages=2):
    d = f"{date[:4]}.{date[4:6]}.{date[6:]}"
    seen, out = set(), []
    for p in range(pages):
        r = requests.get("https://search.naver.com/search.naver", headers=UA, timeout=15, params={
            "where": "news", "query": query, "sort": "1", "pd": "3", "ds": d, "de": d, "start": 1 + p * 10})
        r.raise_for_status()
        found = 0
        for c, _, ago, press, title, url in ITEM.findall(r.text):
            if url in seen:
                continue
            seen.add(url)
            found += 1
            out.append({"제목": clean(title), "언론사": clean(press), "시각": ago, "요약": clean(c)[:300], "링크": url})
        if found < 10:
            break
        time.sleep(0.3)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--holdings", action="store_true")
    ap.add_argument("--pages", type=int, default=2)
    ap.add_argument("names", nargs="*")
    a = ap.parse_args()
    names = list(a.names)
    if a.holdings:
        names += [h["종목명"] for h in json.load(open(os.path.join(ROOT, "입력", "보유종목.json"), encoding="utf-8"))]
    if not names:
        sys.exit("종목명을 주거나 --holdings 를 쓴다.")
    os.makedirs(os.path.join(ROOT, "data", "news"), exist_ok=True)
    path = os.path.join(ROOT, "data", "news", f"{a.date}.json")
    res = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    for n in names:
        try:
            res[n] = search(n, a.date, a.pages)
        except Exception as e:  # noqa: BLE001
            res[n] = [{"오류": str(e)}]
        print(f"{n}: {len(res[n])}건")
        time.sleep(0.3)
    json.dump(res, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
