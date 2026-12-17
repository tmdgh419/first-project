"""인포스탁 데일리 테마(사용자가 사이트에서 직접 복사해 붙인 텍스트) 파서.
자동 수집은 하지 않는다. 입력: data/manual/infostock/daily/*.txt (여러 날을 한 파일에 이어 붙여도 된다)
출력 (data/processed/, 공개 저장소에 올리지 않는다):
  infostock_daily_market.csv   : 테마시황 문단별 상승/하락 테마와 이유 (date, direction, para_no, reason, theme_name, infostock_code, list_type)
  infostock_daily_section.csv  : 주요 테마 섹션 (date, section, direction, headline, detail)
  infostock_daily_stocks.csv   : 섹션 표의 테마 등락률과 종목 시세 (date, section, theme_name, infostock_code, theme_ret, stock_name, stock_code, close, ret, volume, open, high, low)
같은 날짜가 여러 번 들어오면 마지막 것을 쓴다."""
import re, pathlib, pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "data/manual/infostock/daily"
OUT = ROOT / "data/processed"
HEAD = re.compile(r"데일리 테마\((.*?)\)\s*\n\s*(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})")
SEC = re.compile(r"^\s*-\s*(.+?)\s*-\s*$", re.M)
HANGUL_OR_WORD = re.compile(r"[가-힣A-Za-z0-9]")


def theme_names():
    a = pd.read_csv(ROOT / "data/manual/infostock/kiwoom_infostock_theme_list_20261217.csv", dtype=str)
    a.columns = ["code", "name", *a.columns[2:]]
    a["code"] = a.code.str.strip("'"); a["name"] = a.name.str.strip("'").str.strip()
    a = a.drop_duplicates("code")
    names = dict(zip(a.name, a.code))
    names["CCTV & DVR"] = names.get("CCTV＆DVR")  # 사이트와 HTS 표기 차이
    return {k: v for k, v in names.items() if v}


def find_themes(text, names):
    """긴 이름부터, 앞뒤가 글자로 이어지지 않는 경우만 테마로 인정('증권가' 같은 오인 방지)."""
    found, used = [], [False] * len(text)
    for n in sorted(names, key=len, reverse=True):
        for m in re.finditer(re.escape(n), text):
            s, e = m.span()
            if any(used[s:e]): continue
            if s > 0 and HANGUL_OR_WORD.match(text[s - 1]): continue
            if e < len(text) and HANGUL_OR_WORD.match(text[e]): continue
            for i in range(s, e): used[i] = True
            found.append((s, n))
    return [n for _, n in sorted(found)]


def stock_codes():
    px = pd.read_parquet(ROOT / "data/processed/prices_daily.parquet", columns=["date", "code", "name"])
    last = px.sort_values("date").drop_duplicates("name", keep="last")
    return dict(zip(last.name, last.code))


def num(x):
    x = str(x).replace(",", "").replace("%", "").replace("+", "").strip()
    try: return float(x)
    except ValueError: return None


def parse_day(date, body, names, codes):
    market, sections, stocks = [], [], []
    parts = SEC.split(body)  # [앞, 제목1, 본문1, 제목2, 본문2, ...]
    for title, txt in zip(parts[1::2], parts[2::2]):
        title = title.strip()
        if title == "테마시황":
            paras = [p.strip() for p in re.split(r"\n\s*▷", "\n" + txt) if p.strip()]
            for i, p in enumerate(paras, 1):
                p = p.lstrip("▷").strip()
                if "상승률 상위" in p: d, lt = "up", "rank_list"
                elif "하락률 상위" in p: d, lt = "down", "rank_list"
                elif re.search(r"상승\s*\.?\s*$", p): d, lt = "up", "headline"
                elif re.search(r"하락\s*\.?\s*$", p): d, lt = "down", "headline"
                else: d, lt = "unknown", "headline"
                reason = re.split(r"\s등에\s|\s영향 등에\s|\s부각에\s", p)[0] if lt == "headline" else ""
                for n in dict.fromkeys(find_themes(p, names)):
                    market.append(dict(date=date, direction=d, para_no=i, list_type=lt, theme_name=n,
                                       infostock_code=names[n], reason=reason, paragraph=p))
            continue
        lines = [l for l in txt.split("\n")]
        txt_lines = [l.strip() for l in lines if l.strip() and "\t" not in l]
        headline = txt_lines[0] if txt_lines else ""
        d = "up" if re.search(r"상승\s*$", headline) else "down" if re.search(r"하락\s*$", headline) else "unknown"
        detail = " ".join(l.lstrip("▷").strip() for l in txt_lines[1:] if l.startswith("▷"))
        sections.append(dict(date=date, section=title, direction=d, headline=headline, detail=detail))
        cur_theme, cur_ret = None, None
        for l in lines:
            if "\t" not in l or l.startswith("테마명"): continue
            f = [x.strip() for x in l.split("\t")]
            if len(f) == 9:
                cur_theme, cur_ret, f = f[0], num(f[1]), f[2:]
            if len(f) != 7 or cur_theme is None: continue
            stocks.append(dict(date=date, section=title, theme_name=cur_theme, infostock_code=names.get(cur_theme),
                               theme_ret=cur_ret, stock_name=f[0], stock_code=codes.get(f[0]), close=num(f[1]),
                               ret=num(f[2]), volume=num(f[3]), open=num(f[4]), high=num(f[5]), low=num(f[6])))
    return market, sections, stocks


def run():
    names, codes = theme_names(), stock_codes()
    days = {}
    for f in sorted(SRC.glob("*.txt")):
        t = f.read_text(encoding="utf-8").replace("\r\n", "\n")
        heads = list(HEAD.finditer(t))
        for h, nxt in zip(heads, heads[1:] + [None]):
            date = pd.Timestamp(int(h.group(2)), int(h.group(3)), int(h.group(4)))
            days[date] = t[h.end(): nxt.start() if nxt else len(t)]
    M, S, K = [], [], []
    for date in sorted(days):
        m, s, k = parse_day(date, days[date], names, codes); M += m; S += s; K += k
    M, S, K = pd.DataFrame(M), pd.DataFrame(S), pd.DataFrame(K)
    M.to_csv(OUT / "infostock_daily_market.csv", index=False)
    S.to_csv(OUT / "infostock_daily_section.csv", index=False)
    K.to_csv(OUT / "infostock_daily_stocks.csv", index=False)
    print("날짜", [d.date().isoformat() for d in sorted(days)])
    print("테마시황 행", len(M), M.groupby(["date", "direction"]).size().to_dict())
    print("섹션", len(S), "종목 행", len(K), "종목코드 못 찾음", sorted(set(K[K.stock_code.isna()].stock_name)))
    print("테마코드 못 찾음(표)", sorted(set(K[K.infostock_code.isna()].theme_name)))


if __name__ == "__main__":
    run()
