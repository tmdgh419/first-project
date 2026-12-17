"""키움 REST API 최소 클라이언트. 키는 .env 에서만 읽고 출력하지 않는다. 응답 원본은 data/raw/kiwoom/날짜/ 에 저장."""
import json, os, time, datetime, pathlib, requests

ROOT = pathlib.Path(__file__).resolve().parents[1]

def _env():
    d = {}
    for line in (ROOT / ".env").read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1); d[k.strip()] = v.strip()
    return d

class Kiwoom:
    def __init__(self):
        e = _env()
        self.host = "https://mockapi.kiwoom.com" if e.get("KIWOOM_ENV", "mock") == "mock" else "https://api.kiwoom.com"
        r = requests.post(self.host + "/oauth2/token", json={"grant_type": "client_credentials",
              "appkey": e["KIWOOM_APP_KEY"], "secretkey": e["KIWOOM_APP_SECRET"]}, timeout=20)
        j = r.json()
        if "token" not in j:
            raise RuntimeError(f"토큰 발급 실패: {j.get('return_code')} {j.get('return_msg')}")
        self.token = j["token"]
        self.rawdir = ROOT / "data/raw/kiwoom" / datetime.date.today().isoformat()
        self.rawdir.mkdir(parents=True, exist_ok=True)

    def call(self, path, api_id, body, tag=None, max_pages=50):
        """연속조회(cont-yn/next-key)를 따라가며 모든 페이지를 리스트로 반환."""
        pages, cont, nxt = [], "N", ""
        for i in range(max_pages):
            h = {"Content-Type": "application/json;charset=UTF-8", "authorization": "Bearer " + self.token,
                 "api-id": api_id, "cont-yn": cont, "next-key": nxt}
            r = requests.post(self.host + path, headers=h, json=body, timeout=30)
            j = r.json(); pages.append(j)
            if tag:
                (self.rawdir / f"{api_id}_{tag}_p{i}.json").write_text(json.dumps(j, ensure_ascii=False))
            if r.headers.get("cont-yn") == "Y" and r.headers.get("next-key"):
                cont, nxt = "Y", r.headers["next-key"]; time.sleep(0.25)
            else:
                break
        return pages
