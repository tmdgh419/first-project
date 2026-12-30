"""키움 REST API(실전)로 인포스탁 테마 구성 종목을 한 번에 받는다.

왜 실전인가: 모의 서버의 테마 체계는 HTS 인포스탁 코드와 다르다(142개, 최신 코드는 빈 응답).
실전 서버는 등록된 IP에서만 열린다. 키움에 IP를 등록한 PC(사무실)에서 실행한다.

준비: .env 에 KIWOOM_REAL_APP_KEY, KIWOOM_REAL_APP_SECRET (값은 .env 밖에 쓰지 않는다)
실행:  python src/fetch_theme_members.py            # 핵심 27개 + 보조 12개
       python src/fetch_theme_members.py --all      # 전체 테마(약 260개)
       python src/fetch_theme_members.py --env mock # 형식 점검용(모의 서버, 코드 체계 다름)
출력:  data/manual/infostock/members/<YYYYMMDD>/kiwoom_members.csv  (테마코드, 테마명, 종목코드, 종목명)
       → src/load_members.py 가 그대로 읽는다.
점검:  1) ka90001 테마 목록에서 우리 코드의 테마명이 인포스탁 목록과 같은지 대조한다.
       2) 종목 수가 HTS 표시 종목 수와 다르면 경고한다(100종목 잘림 확인 포함)."""
import argparse, datetime, pathlib, sys, time
import pandas as pd
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from kiwoom import Kiwoom, ROOT

PATH = "/api/dostk/thme"

def _infostock_list():
    a = pd.read_csv(ROOT / "data/manual/infostock/kiwoom_infostock_theme_list_20261217.csv", dtype=str)
    a = a.iloc[:, [0, 1, 4]].copy(); a.columns = ["code", "name", "n"]   # 종목코드(=테마코드), 테마명, 종목수
    for c in ("code", "name"):
        a[c] = a[c].str.strip("' ")
    return a.drop_duplicates("code").set_index("code")

def _groups(kw):
    """ka90001 전체 테마 목록(코드→이름, 종목 수)."""
    rows = []
    for p in kw.call(PATH, "ka90001", {"qry_tp": "0", "stk_cd": "", "date_tp": "1", "thema_nm": "",
                                        "flu_pl_amt_tp": "1", "stex_tp": "1"}, tag="all_members"):
        rows += p.get("thema_grp", []) or []
    g = pd.DataFrame(rows)
    if g.empty:
        return g
    return g[["thema_grp_cd", "thema_nm", "stk_num"]].drop_duplicates("thema_grp_cd").set_index("thema_grp_cd")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default="real", choices=["real", "mock"])
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()

    info = _infostock_list()
    tmap = pd.read_csv(ROOT / "data/manual/infostock_theme_map.csv", dtype=str)
    codes = list(info.index) if a.all else tmap.loc[tmap.role.isin(["core", "sub"]), "infostock_code"].tolist()

    kw = Kiwoom(env=a.env)
    grp = _groups(kw)
    print(f"[{a.env}] ka90001 테마 수: {len(grp)}")

    out, warn = [], []
    for i, c in enumerate(codes, 1):
        want = info.name.get(c, "")
        got = grp.thema_nm.get(c, "") if not grp.empty else ""
        if got and want and got.replace(" ", "") != want.replace(" ", ""):
            warn.append(f"{c}: 이름 불일치 인포스탁='{want}' 키움='{got}'")
        mem = []
        for p in kw.call(PATH, "ka90002", {"date_tp": "1", "thema_grp_cd": c, "stex_tp": "1"}, tag=f"grp{c}"):
            if str(p.get("return_code", "0")) not in ("0", ""):
                warn.append(f"{c}: 오류 {p.get('return_code')} {p.get('return_msg')}")
            mem += [m for m in (p.get("thema_comp_stk", []) or []) if (m.get("stk_cd") or "").strip()]  # 빈 행 제외
        hts_n = int(info.n.get(c, 0) or 0)
        if not mem:
            warn.append(f"{c} {want}: 구성 종목 0건")
        elif hts_n and len({m['stk_cd'] for m in mem}) != hts_n:
            warn.append(f"{c} {want}: 종목 수 {len(mem)} (인포스탁 목록 {hts_n})")
        for m in mem:
            out.append({"테마코드": c, "테마명": want or got, "종목코드": m["stk_cd"].strip()[-6:], "종목명": m["stk_nm"].strip()})
        print(f"  {i:>3}/{len(codes)} {c:>4} {want[:20]:<20} {len(mem):>4}종목")
        time.sleep(0.3)

    df = pd.DataFrame(out).drop_duplicates(["테마코드", "종목코드"])
    tag = datetime.date.today().strftime("%Y%m%d")
    d = ROOT / "data/manual/infostock/members" / (tag if a.env == "real" else f"mock_{tag}")
    d.mkdir(parents=True, exist_ok=True)
    df.to_csv(d / "kiwoom_members.csv", index=False, encoding="utf-8-sig")
    print(f"\n저장: {d/'kiwoom_members.csv'}  테마 {df['테마코드'].nunique()}개, 행 {len(df)}, 고유 종목 {df['종목코드'].nunique()}")
    if warn:
        print("\n[점검 경고]"); print("\n".join(warn))

if __name__ == "__main__":
    main()
