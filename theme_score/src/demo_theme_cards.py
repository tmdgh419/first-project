"""예시: 2026-12-16 기준 테마 카드 4장 (자율주행차, 반도체 기판, 로봇, 보안주).
정식 파이프라인이 아니다. 구성 종목이 아직 없어서 '인포스탁 데일리 표에 나온 종목'을 임시 구성 종목으로 쓴다.
→ 이미 오른 종목만 골라 넣은 셈이라 과거 수익률이 부풀려진다(선택 편향). 흐름을 보여 주는 용도다.
출력: output/demo_theme_cards_20261216.md, data/processed/demo_*.parquet
"""
import sys, json, time, pathlib, datetime as dt
import numpy as np, pandas as pd, yaml
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import collect_search as CS, search_attention as SA
from score import expanding_pct
from stage import assign
from kiwoom import Kiwoom

ASOF = pd.Timestamp("2026-12-16")
P = ROOT / "data/processed"

THEMES = {
    "autonomous": dict(name="자율주행차", tables=["자율주행차"], search=None,
                       keywords=["자율주행", "자율주행차", "자율주행 관련주", "자율주행주", "로보택시", "레벨4 자율주행",
                                 "라이다", "무인택시", "자율주행 규제", "자율주행 기술"]),
    "semi_substrate": dict(name="반도체 기판", tables=["반도체 기판(FC-BGA/PCB/MLB 등)"], search="semi_substrate"),
    "robot": dict(name="로봇·휴머노이드", tables=["로봇(산업용/협동로봇 등)", "피지컬 AI/휴머노이드 로봇"], search="robot"),
    "security": dict(name="정보보안", tables=["보안주(정보)"], search="security"),
}
# 인포스탁 이유 문장 → 근거 유형 (명세서 5.2 material_type). 예시용 수기 분류
EVIDENCE = {
    "autonomous": ("정책 확정(해외)", "EU 자동차기술위원회, 테슬라 감독형 자율주행(FSD) 승인안 가결(27개국 중 15개국 찬성). EU 이행법령 공포 전"),
    "semi_substrate": ("대기업 실제 투자", "삼성전기 6.8조·LG이노텍 3조 FC-BGA 증설 확정, 엔비디아 공동 투자·장기공급계약 논의"),
    "robot": ("대기업 투자 + 정책", "현대차그룹 미국 공장 로봇 확대(아틀라스 2028 투입), 국민성장펀드 40조 중 피지컬AI·로봇 우선 검토"),
    "security": ("단순 기대 → 부담", "AI 해킹·양자내성암호 기대로 한 달 평균 +95.6% 뒤 '밸류에이션 부담'으로 하락(12/15·12/16)"),
}
EV_SCORE = {"대기업 실제 투자": 90, "대기업 투자 + 정책": 85, "정책 확정(해외)": 70, "단순 기대 → 부담": 25}  # 예시 배점(검증 전)


def members():
    k = pd.read_csv(P / "infostock_daily_stocks.csv", dtype={"stock_code": str})
    out = {}
    for tid, t in THEMES.items():
        s = k[k.theme_name.isin(t["tables"])].drop_duplicates("stock_code")
        out[tid] = s[["stock_code", "stock_name"]].values.tolist()
    return out


def auto_search(t):
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text()); keys = CS.env(); sc = cfg["search"]
    rows = []
    kws = t["keywords"]
    for cs, ce in CS.chunks(dt.date(2018, 1, 1), ASOF.date(), sc["chunk_months"], sc["overlap_months"]):
        for i in range(0, len(kws), 4):
            b = kws[i:i + 4]
            body = {"startDate": cs.isoformat(), "endDate": ce.isoformat(), "timeUnit": "date",
                    "keywordGroups": [{"groupName": "__REF__", "keywords": [sc["reference_keyword"]]}] +
                                     [{"groupName": "kw:" + k, "keywords": [k]} for k in b]}
            res, _ = CS.fetch(cfg, keys, body, ce)
            ser = {g["title"]: {x["period"]: x["ratio"] for x in g["data"]} for g in res["response"]["results"]}
            ref = ser.get("__REF__", {})
            for k in b:
                for d, v in ser.get("kw:" + k, {}).items():
                    if ref.get(d, 0) > 0:
                        rows.append((pd.Timestamp(d), "kw:" + k, v / ref[d]))
    df = pd.DataFrame(rows, columns=["date", "kw", "rel"]).drop_duplicates(["date", "kw"])
    days = set(pd.to_datetime(pd.read_csv(P / "trading_days.csv").date))
    wide = df[df.date.isin(days)].pivot(index="date", columns="kw", values="rel").sort_index()
    acfg = cfg["search"]["attention"]
    a = SA.compute(wide, [dict(theme_id="autonomous", search_keywords=kws)], acfg)
    return a


def theme_panel(mem):
    px = pd.read_parquet(P / "prices_daily.parquet",
                         columns=["date", "code", "name", "open", "high", "low", "close", "volume", "value", "ret"])
    kq = pd.read_parquet(P / "index_kosdaq_daily.parquet").set_index("date").cur_prc.pct_change()
    att = pd.read_parquet(P / "search_attention.parquet")
    att = pd.concat([att, auto_search(THEMES["autonomous"])])
    out = []
    for tid, m in mem.items():
        codes = [c for c, _ in m]
        g = px[px.code.isin(codes) & (px.date >= "2017-06-01")].copy()
        g = g[g.volume > 0]
        g["prev"] = g.close / (1 + g.ret)
        g["gb"] = ((g.high - g.close) / (g.high - g.prev)).where(g.high > g.prev)
        d = g.groupby("date").agg(ret=("ret", "mean"), n=("code", "nunique"), breadth=("ret", lambda s: (s > 0).mean()),
                                  giveback=("gb", "mean"), value=("value", "sum"))
        d = d[d.n >= 3]
        d["idx"] = (1 + d.ret).cumprod()
        d["kq"] = kq.reindex(d.index)
        d["ret_5d"] = d.idx.pct_change(5); d["ret_20d"] = d.idx.pct_change(20)
        d["dist_high60"] = d.idx / d.idx.rolling(60).max() - 1
        ex = (d.ret - d.kq).where(d.kq < 0)
        d["down_mkt_rel"] = ex.rolling(20, min_periods=3).mean()
        d["surge"] = (d.ret >= 0.02).astype(float)          # 가격 기준 '상승 테마' 대리(테마 수 4개뿐이라 순위 조건 생략)
        d["reappear_20d"] = d.surge.rolling(20).sum()
        last_surge = d.index.to_series().where(d.surge == 1).ffill()
        sv = d.value.where(d.surge == 1).ffill()
        d["vol_keep"] = d.value.rolling(5).mean() / sv
        d["vol_keep"] = d.vol_keep.where((d.index.to_series() - last_surge).dt.days.between(1, 40))
        a = att[att.theme_id == tid].set_index("date")[["attn_level", "attn_speed", "attn_index"]]
        d = d.join(a, how="left")
        d["theme_id"] = tid
        out.append(d.reset_index())
    return pd.concat(out, ignore_index=True), px


def smart_flow(codes):
    k = Kiwoom("mock"); res = {}
    for c in codes:
        try:
            r = k.call("/api/dostk/chart", "ka10060", {"dt": ASOF.strftime("%Y%m%d"), "stk_cd": c, "amt_qty_tp": "2",
                                                       "trde_tp": "0", "unit_tp": "1"}, tag=f"demo_flow_{c}", max_pages=1)
            rows = r[0].get("stk_invsr_orgn_chart", [])[:20]
            f = lambda x: float(str(x).replace("+", "") or 0)
            net = sum(f(x["frgnr_invsr"]) + f(x["orgn"]) for x in rows)
            vol = sum(abs(f(x["acc_trde_qty"])) for x in rows)
            res[c] = net / vol if vol else np.nan
        except Exception as e:
            res[c] = np.nan
        time.sleep(0.3)
    return res


def main():
    mem = members()
    pan, px = theme_panel(mem)
    for c in ["breadth", "giveback", "down_mkt_rel", "reappear_20d", "vol_keep"]:
        pct = expanding_pct(pan, c, 250)
        pan["pct_" + c] = 100 - pct if c == "giveback" else pct
    pcols = [c for c in pan if c.startswith("pct_")]
    pan["persistence_score"] = pan[pcols].mean(axis=1).where(pan[pcols].isna().mean(axis=1) <= 0.5)
    pan["evidence_score"] = pan.theme_id.map({k: EV_SCORE[v[0]] for k, v in EVIDENCE.items()})
    pan["stage"] = assign(pan)
    pan.to_parquet(P / "demo_theme_panel.parquet", index=False)
    today = pan[pan.date == ASOF].set_index("theme_id")

    # 종목
    ti = pd.read_parquet(P / "tech_indicators.parquet")
    ti_t = ti[ti.date == ASOF].set_index("code")
    liq_cut = ti_t.value20.quantile(0.3)
    ev = pd.read_parquet(P / "dart_events_recent.parquet")
    dilute = set(ev[ev.category.isin(["rights_offering", "cb_bw"])].stock_code)
    contract = ev[ev.category == "contract"].groupby("stock_code").size()
    buyback = ev[ev.category.isin(["buyback", "buyback_cancel"])].groupby("stock_code").size()
    allcodes = sorted({c for m in mem.values() for c, _ in m})
    sf = smart_flow(allcodes)
    names = dict(px[px.date == ASOF][["code", "name"]].values)
    stock_rows = []
    for tid, m in mem.items():
        for c, n in m:
            r = ti_t.loc[c] if c in ti_t.index else None
            if r is None: continue
            excl = []
            if r.value20 < liq_cut: excl.append("유동성 하위30%")
            if r.ret5 >= 0.30: excl.append("5일 +30% 이상")
            if r.ret1 >= 0.295: excl.append("당일 상한가")
            if c in dilute: excl.append("최근 30일 유증·CB")
            if c[-1] != "0" or "스팩" in n: excl.append("우선주·스팩")
            stock_rows.append(dict(theme_id=tid, code=c, name=names.get(c, n), hi52=r.hi52, mom120x5=r.mom120x5, ret5=r.ret5,
                                   max20=r.max20, vol_surge=r.vol_surge, trend20=r.trend20, value20_억=r.value20 / 1e8,
                                   smart_flow=sf.get(c), contract_30d=int(contract.get(c, 0)), buyback_30d=int(buyback.get(c, 0)),
                                   exclude=", ".join(excl)))
    st = pd.DataFrame(stock_rows)
    dirn = dict(hi52=1, mom120x5=1, ret5=-1, max20=-1, vol_surge=1, trend20=1, smart_flow=1)
    for tid, g in st.groupby("theme_id"):
        ok = g[g.exclude == ""]
        for c, s in dirn.items():
            st.loc[ok.index, "r_" + c] = (ok[c] * s).rank(pct=True) * 100
    st["stock_score"] = st[[c for c in st if c.startswith("r_")]].mean(axis=1)
    st.to_parquet(P / "demo_stock_scores.parquet", index=False)

    # 이 테마 수익률의 과거 경험(같은 단계 다음 10일)
    hist = pan[pan.date < ASOF - pd.Timedelta(days=20)].copy()
    hist["fwd10"] = hist.groupby("theme_id").idx.shift(-10) / hist.idx - 1
    stage_tbl = hist.groupby("stage").fwd10.agg(["count", "mean", "median"])
    write_md(today, st, stage_tbl, mem)


def fmt(x, p=1, pct=False):
    if x is None or (isinstance(x, float) and np.isnan(x)): return "–"
    return f"{x*100:+.{p}f}%" if pct else f"{x:.{p}f}"


def write_md(today, st, stage_tbl, mem):
    L = ["# 예시: 테마 카드 (2026-12-16 장 마감 기준)", "",
         "> 정식 결과가 아니다. 구성 종목이 아직 없어 인포스탁 데일리 표에 나온 종목(테마당 10~17개)을 임시 구성으로 썼다.",
         "> 근거 점수 배점은 검증 전 예시 값이다. 흐름을 보여 주는 용도다.", ""]
    L += ["## 1. 한눈에 보기", "",
          "| 테마 | 근거 | 근거 점수 | 지속성 점수 | 테마 점수 | 진행 단계 | 판단 |", "|---|---|---|---|---|---|---|"]
    order = ["autonomous", "semi_substrate", "robot", "security"]
    for tid in order:
        r = today.loc[tid]; ev = EVIDENCE[tid][0]
        ts = 0.5 * r.evidence_score + 0.5 * r.persistence_score if not np.isnan(r.persistence_score) else np.nan
        judge = ("매수 금지(과열)" if r.stage == "과열" else "제외(소멸)" if r.stage == "소멸"
                 else "매수 후보" if r.stage in ("잠복", "확산", "재가속") and ts >= 60 else "관찰")
        L.append(f"| {THEMES[tid]['name']} | {ev} | {r.evidence_score:.0f} | {fmt(r.persistence_score,0)} | {fmt(ts,0)} | {r.stage} | {judge} |")
    L += ["", "## 2. 테마별 세부", ""]
    for tid in order:
        r = today.loc[tid]
        L += [f"### {THEMES[tid]['name']}", "", f"- 재료: {EVIDENCE[tid][1]}",
              f"- 임시 구성 종목 {len(mem[tid])}개", "",
              "| 구분 | 지표 | 값 | 백분위 | 읽는 법 |", "|---|---|---|---|---|",
              f"| 진행 | 검색 관심도 수준 attn_level | {fmt(r.attn_level,2)} | | 최근 60일 최고 대비. 0.8 이상이면 정점권 |",
              f"| 진행 | 검색 관심도 속도 attn_speed | {fmt(r.attn_speed,2)} | | 5일÷20일. 1.2 초과면 관심 확산 중 |",
              f"| 진행 | 5일 / 20일 수익률 | {fmt(r.ret_5d,1,True)} / {fmt(r.ret_20d,1,True)} | | 5일 +20% 이상이면 과열 |",
              f"| 진행 | 60일 고점 대비 | {fmt(r.dist_high60,1,True)} | | −20% 아래면 소멸 후보 |",
              f"| 지속성 | 상승 종목 비율 breadth | {fmt(r.breadth,2)} | {fmt(r.pct_breadth,0)} | 높을수록 테마 전체가 같이 감 |",
              f"| 지속성 | 윗꼬리 giveback | {fmt(r.giveback,2)} | {fmt(r.pct_giveback,0)} | 낮을수록 고가 유지(백분위는 뒤집음) |",
              f"| 지속성 | 하락장 방어 down_mkt_rel | {fmt(r.down_mkt_rel,2,True)} | {fmt(r.pct_down_mkt_rel,0)} | 코스닥 하락일 초과수익 |",
              f"| 지속성 | 20일 급등 횟수 | {fmt(r.reappear_20d,0)} | {fmt(r.pct_reappear_20d,0)} | 반복해서 뜨는가 |",
              f"| 지속성 | 거래대금 유지 vol_keep | {fmt(r.vol_keep,2)} | {fmt(r.pct_vol_keep,0)} | 급등일 이후 거래대금 유지율 |", ""]
        g = st[st.theme_id == tid].sort_values("stock_score", ascending=False)
        L += ["| 순위 | 종목 | 종목 점수 | 52주고가 근접 | 120일 모멘텀 | 5일 수익률 | 20일 최대 일간 | 거래대금 급증 | 외인+기관(20일, 거래량 대비) | 수주 공시 30일 | 제외 사유 |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for i, (_, s) in enumerate(g.iterrows(), 1):
            L.append(f"| {i if not s.exclude else '–'} | {s['name']} | {fmt(s.stock_score,0)} | {fmt(s.hi52,2)} | {fmt(s.mom120x5,0,True)} | "
                     f"{fmt(s.ret5,1,True)} | {fmt(s.max20,1,True)} | {fmt(s.vol_surge,2)} | {fmt(s.smart_flow,1,True)} | {s.contract_30d} | {s.exclude or ''} |")
        L.append("")
    L += ["## 3. 같은 단계였던 과거 날의 다음 10일 (임시 구성 4개 테마, 2018~)", "",
          "| 단계 | 표본(테마-일) | 평균 | 중앙값 |", "|---|---|---|---|"]
    for s, r in stage_tbl.iterrows():
        L.append(f"| {s} | {int(r['count'])} | {fmt(r['mean'],1,True)} | {fmt(r['median'],1,True)} |")
    L += ["", "임시 구성이 '최근 오른 종목'이라 과거 수익률이 부풀려져 있다. 정식 검증은 주간 구성 종목으로 다시 한다."]
    (ROOT / "output/demo_theme_cards_20261216.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
