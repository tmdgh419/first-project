"""HTS 인포스탁 테마 구성 종목 스냅샷 적재(최초 1회, 이후 월 1회).
입력: data/manual/infostock/members/<YYYYMMDD>/ 아래 엑셀(xlsx/xls) 또는 csv
  - 파일 하나에 여러 테마: '테마코드' 또는 '테마명' 열 + '종목코드'(또는 코드) + '종목명'
  - 테마별 파일: 파일 이름에 테마 코드나 테마명을 넣는다(예: 587_피지컬AI.xlsx)
출력: data/processed/theme_members_history.parquet
  (snapshot_date, infostock_code, theme_id, role, stock_code, stock_name)
  data/processed/theme_members_changes.csv  (스냅샷 사이 편입·편출)
과거 구간: 첫 스냅샷 이전은 첫 스냅샷 구성을 쓴다(사후 편입 편향. 검증 보고서 한계에 적는다)."""
import re, pathlib, pandas as pd
ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "data/manual/infostock/members"

def _read(f):
    if f.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(f, dtype=str)
    for enc in ("utf-8-sig", "cp949"):
        try: return pd.read_csv(f, dtype=str, encoding=enc)
        except UnicodeDecodeError: pass
    raise ValueError(f)

def _theme_lookup():
    a = pd.read_csv(ROOT / "data/manual/infostock/kiwoom_infostock_theme_list_20261217.csv", dtype=str)
    a.columns = ["code", "name", *a.columns[2:]]
    a["code"] = a.code.str.strip("'"); a["name"] = a.name.str.strip("'")
    return dict(zip(a.name, a.code)), set(a.code)

def load():
    by_name, codes = _theme_lookup()
    m = pd.read_csv(ROOT / "data/manual/infostock_theme_map.csv", dtype=str)
    rows = []
    for d in sorted(p for p in SRC.iterdir() if p.is_dir() and re.fullmatch(r"\d{8}", p.name)):
        for f in sorted(d.glob("*")):
            if f.suffix.lower() not in (".xlsx", ".xls", ".csv"): continue
            df = _read(f); df.columns = [str(c).strip() for c in df.columns]
            ccol = next(c for c in df.columns if c in ("종목코드", "코드", "stk_cd"))
            ncol = next((c for c in df.columns if c in ("종목명", "stk_nm")), None)
            if "테마코드" in df.columns: th = df["테마코드"].str.strip("' ")
            elif "테마명" in df.columns: th = df["테마명"].str.strip("' ").map(by_name)
            else:
                stem = f.stem; code = re.match(r"(\d+)", stem)
                th = pd.Series(code.group(1) if code and code.group(1) in codes else by_name.get(stem), index=df.index)
            out = pd.DataFrame({"snapshot_date": pd.Timestamp(d.name), "infostock_code": th,
                                "stock_code": df[ccol].astype(str).str.extract(r"(\d{6})")[0],
                                "stock_name": df[ncol] if ncol else None, "file": f.name})
            rows.append(out)
    h = pd.concat(rows).dropna(subset=["stock_code"])
    bad = h[h.infostock_code.isna()].file.unique()
    if len(bad): print("테마를 알 수 없는 파일:", list(bad))
    h = h.dropna(subset=["infostock_code"]).drop_duplicates(["snapshot_date", "infostock_code", "stock_code"])
    h = h.merge(m[["infostock_code", "theme_id", "role"]], on="infostock_code", how="left")
    h.drop(columns="file").to_parquet(ROOT / "data/processed/theme_members_history.parquet", index=False)
    # 편입·편출
    ch, dates = [], sorted(h.snapshot_date.unique())
    for p, c in zip(dates, dates[1:]):
        P = set(map(tuple, h[h.snapshot_date == p][["infostock_code", "stock_code"]].values))
        C = set(map(tuple, h[h.snapshot_date == c][["infostock_code", "stock_code"]].values))
        ch += [(c, t, s, "편입") for t, s in C - P] + [(c, t, s, "편출") for t, s in P - C]
    pd.DataFrame(ch, columns=["snapshot_date", "infostock_code", "stock_code", "change"]).to_csv(
        ROOT / "data/processed/theme_members_changes.csv", index=False)
    print(h.groupby(["snapshot_date", "theme_id"]).stock_code.nunique().unstack(0).to_string())

if __name__ == "__main__":
    load()
