"""네이버 검색어 트렌드(NAVER API HUB) 수집 — 명세서 4.3절.

방식
- 모든 요청에 기준 주제어(config: search.reference_keyword)를 함께 넣는다.
  한 요청 안에서는 모든 주제어가 같은 기준으로 정규화되므로 테마 ÷ 기준 비율은 요청이 달라도 같은 값이다.
- 기간은 chunk_months 단위로 나누고 overlap_months 만큼 겹친다. 겹친 구간에서 비율이 일치하는지 점검한다.
- 테마마다 두 가지 검색어 묶음을 수집한다: full(전체 검색어), clean(kw_noise 제외). 어느 쪽을 쓸지는 보정 구간에서 정한다.
- KRX 거래일만 남긴다(data/processed/trading_days.csv). 평일 공휴일에는 '코스피' 검색이 급감해 비율이 튄다.
- 원본 응답은 data/raw/naver_search/<수집일>/<요청해시>.json 에 저장하고, 같은 요청은 캐시를 쓴다.
  단, 종료일이 수집일 7일 이내인 요청은 값이 바뀔 수 있어 당일 수집분만 캐시로 인정한다.

실행: python src/collect_search.py          # 테마 묶음(full·clean)
      python src/collect_search.py keyword  # 검색어 하나씩

출력
- data/processed/search_daily_keyword.parquet : 검색어별 같은 형식(group_id = "kw:검색어", theme_id = 소속 테마 ;구분)
- data/processed/search_daily.parquet : date, group_id, theme_id, variant, ratio_raw, ref_raw, rel(테마÷기준), chain(기준 없이 겹침으로 이은 지수), chunk_start
- data/processed/search_qa.csv         : 묶음별 결측·0값·겹침 불일치 점검
"""
import datetime as dt, hashlib, json, math, pathlib, sys, time
import pandas as pd, requests, yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/naver_search"
TODAY = dt.date.today()


def env():
    return dict(l.split("=", 1) for l in (ROOT / ".env").read_text().split() if "=" in l)


def add_months(d, m):
    y, mo = divmod(d.month - 1 + m, 12)
    return dt.date(d.year + y, mo + 1, 1) if d.day == 1 else dt.date(d.year + y, mo + 1, min(d.day, 28))


def chunks(start, end, months, overlap):
    out, s = [], start
    while s <= end:
        e = min(add_months(s, months) - dt.timedelta(days=1), end)
        out.append((s, e))
        if e >= end:
            break
        s = add_months(s, months - overlap)
    return out


def groups_from_dict():
    themes = yaml.safe_load((ROOT / "theme_dict.yaml").read_text())
    g = []
    for t in themes:
        kw = t["search_keywords"]
        g.append(dict(group_id=t["theme_id"], theme_id=t["theme_id"], variant="full", keywords=kw))
        clean = [k for k in kw if k not in set(t.get("kw_noise", []))]
        if clean != kw:
            g.append(dict(group_id=t["theme_id"] + "__clean", theme_id=t["theme_id"], variant="clean", keywords=clean))
    return g


def keyword_groups():
    """검색어 하나씩 따로 수집(테마 묶음 합계가 검색어 하나의 다른 뜻에 휘둘리는지 점검·강건 집계용)."""
    themes = yaml.safe_load((ROOT / "theme_dict.yaml").read_text())
    owner = {}
    for t in themes:
        for k in t["search_keywords"]:
            owner.setdefault(k, []).append(t["theme_id"])
    return [dict(group_id="kw:" + k, theme_id=";".join(v), variant="keyword", keywords=[k]) for k, v in owner.items()]


def cached(h, end):
    hits = sorted(RAW.glob(f"*/{h}.json"))
    if not hits:
        return None
    if (TODAY - end).days <= 7:
        hits = [p for p in hits if p.parent.name == TODAY.isoformat()]
    return json.loads(hits[-1].read_text()) if hits else None


def fetch(cfg, keys, body, end):
    h = hashlib.sha1(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    c = cached(h, end)
    if c is not None:
        return c, False
    hdr = {"X-NCP-APIGW-API-KEY-ID": keys["NAVER_CLIENT_ID"], "X-NCP-APIGW-API-KEY": keys["NAVER_CLIENT_SECRET"],
           "Content-Type": "application/json"}
    for attempt in range(6):
        r = requests.post(cfg["search"]["api_url"], headers=hdr, data=json.dumps(body), timeout=60)
        if r.status_code == 200:
            break
        if r.status_code in (429, 500, 502, 503) or (r.status_code == 400 and '"errorCode":500' in r.text):
            time.sleep(2 ** attempt + 1); continue   # 400 + errorCode 500 = 서버 일시 오류
        raise RuntimeError(f"검색어 트렌드 호출 실패 {r.status_code}: {r.text[:200]}")
    j = r.json()
    d = RAW / TODAY.isoformat(); d.mkdir(parents=True, exist_ok=True)
    (d / f"{h}.json").write_text(json.dumps({"request": body, "response": j}, ensure_ascii=False))
    time.sleep(0.15)
    return {"request": body, "response": j}, True


def main(end=None, mode="theme"):
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    keys = env()
    sc = cfg["search"]; ref = sc["reference_keyword"]
    start = dt.date.fromisoformat(cfg["period"]["start"])
    end = end or (TODAY - dt.timedelta(days=1))
    groups = groups_from_dict() if mode == "theme" else keyword_groups()
    batches = [groups[i:i + 4] for i in range(0, len(groups), 4)]
    rows, calls = [], 0
    for cs, ce in chunks(start, end, sc["chunk_months"], sc["overlap_months"]):
        for b in batches:
            body = {"startDate": cs.isoformat(), "endDate": ce.isoformat(), "timeUnit": "date",
                    "keywordGroups": [{"groupName": "__REF__", "keywords": [ref]}] +
                                     [{"groupName": g["group_id"], "keywords": g["keywords"]} for g in b]}
            res, new = fetch(cfg, keys, body, ce); calls += new
            if calls > sc["daily_call_limit"] * 0.9:
                sys.exit("호출 한도 90% 도달, 중단")
            series = {g["title"]: {x["period"]: x["ratio"] for x in g["data"]} for g in res["response"]["results"]}
            dates = pd.date_range(cs, ce, freq="D")
            refs = series.get("__REF__", {})
            for g in b:
                s = series.get(g["group_id"], {})
                for d in dates:
                    k = d.date().isoformat()
                    rows.append((d, g["group_id"], g["theme_id"], g["variant"], s.get(k, 0.0), refs.get(k, 0.0), cs))
    df = pd.DataFrame(rows, columns=["date", "group_id", "theme_id", "variant", "ratio_raw", "ref_raw", "chunk_start"])
    if sc["weekdays_only"]:
        df = df[df.date.dt.weekday < 5]
    td = ROOT / "data/processed/trading_days.csv"   # KRX 거래일(코스피 일봉 기준). 휴장일에는 기준 검색어가 급감해 비율이 튄다
    if td.exists():
        days = set(pd.to_datetime(pd.read_csv(td).date))
        last = max(days)
        df = df[df.date.isin(days) | (df.date > last)]
    df["rel"] = df.ratio_raw.where(df.ref_raw > 0) / df.ref_raw.where(df.ref_raw > 0)

    # 겹침 점검과 기준 없는 연결 지수(chain)
    qa, out = [], []
    for gid, g in df.groupby("group_id"):
        parts = [p.set_index("date") for _, p in g.groupby("chunk_start")]
        chain = parts[0].ratio_raw.copy(); rel = parts[0].rel.copy(); mism = []
        for p in parts[1:]:
            ov = chain.index.intersection(p.index)
            a, b2 = chain.loc[ov], p.ratio_raw.loc[ov]
            ok = (a > 0) & (b2 > 0)
            f = float((a[ok] / b2[ok]).median()) if ok.sum() >= 5 else float("nan")
            ra, rb = rel.loc[ov], p.rel.loc[ov]
            ok2 = (ra > 0) & (rb > 0)
            if ok2.sum():
                mism.append(float((ra[ok2].apply(math.log) - rb[ok2].apply(math.log)).abs().median()))
            new = p.index.difference(chain.index)
            chain = pd.concat([chain, p.ratio_raw.loc[new] * f])
            rel = pd.concat([rel, p.rel.loc[new]])
        base = g.drop_duplicates("date", keep="first").set_index("date")
        o = base[["group_id", "theme_id", "variant", "ratio_raw", "ref_raw", "chunk_start"]].copy()
        o["rel"] = rel.reindex(o.index); o["chain"] = chain.reindex(o.index)
        out.append(o.reset_index())
        zero = (o.ratio_raw == 0).groupby(o.index.year).mean().round(3).to_dict()
        qa.append(dict(group_id=gid, days=len(o), zero_share_by_year=json.dumps(zero),
                       overlap_logdiff_median=round(max(mism) if mism else float("nan"), 4)))
    res = pd.concat(out).sort_values(["group_id", "date"])
    (ROOT / "data/processed").mkdir(parents=True, exist_ok=True)
    tag = "" if mode == "theme" else "_keyword"
    res.to_parquet(ROOT / f"data/processed/search_daily{tag}.parquet", index=False)
    pd.DataFrame(qa).to_csv(ROOT / f"data/processed/search_qa{tag}.csv", index=False)
    print(f"신규 호출 {calls}회, 행 {len(res)}, 묶음 {res.group_id.nunique()}")


if __name__ == "__main__":
    main(mode=sys.argv[1] if len(sys.argv) > 1 else "theme")
