# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 저장소 구조: 브랜치마다 다른 프로젝트

`main`이 없다. 기본 브랜치는 `claude/focused-hopper-b502c3`이고 `dart/`만 담는다. 나머지 프로젝트는 여기서 갈라져 나온 브랜치에만 있고 서로 병합되지 않았다. 찾는 폴더가 없으면 먼저 브랜치를 확인한다(2026-12-28 기준).

| 브랜치 | 폴더 | 내용 | 먼저 읽을 문서 |
|---|---|---|---|
| `claude/focused-hopper-b502c3` (기본) | `dart/` | DART 재무·지분율 수집 | 이 파일 |
| `claude/epic-bardeen-crc8r4` | `kosdaq_drawdown/` | 코스닥 하락 국면 예측 실증 연구 | `kosdaq_drawdown/CLAUDE.md`(작업 명세, 반드시 준수), `CODE_SPEC.md` |
| `claude/keen-edison-tu8g30` | `invest-journal/` | 일일 투자일지·장마감 브리핑 자동화 | `invest-journal/README_설치.md` |
| `claude/theme-score` | `theme_score/` | 테마 점수(근거·진행 단계·지속성) | `theme_score/README.md`, 최신 작업명세서 |
| `claude/sharp-franklin-6jxq5e` | `.claude/`, `ic/` | AI 투자심의위원회 스킬과 위원 에이전트 4명 | `.claude/skills/ic-committee/SKILL.md` |

`dart/dart_collect.py`는 `keen-edison` 브랜치 쪽이 더 최신이다. `corpCode.zip`을 7일간 재사용하고 내려받기 제한 시간을 900초로 늘렸다. 기본 브랜치에는 이 수정이 없다.

**이 저장소는 공개(public)다.** `invest-journal/.gitignore`는 보유 종목·평단이 드러나는 `입력/`, `일지/`, `data/`, `기록/`과 그 폴더의 `CLAUDE.md`를 일부러 제외한다. 이 파일들을 강제로 추가하지 않는다.

## dart/ — DART OpenAPI 수집

별도의 빌드·린트·테스트 설정은 없다. 입출력 경로가 상대 경로이므로 `dart_collect.py`는 `dart/` 안에서 실행한다.

```bash
pip install requests pandas
cd dart && python3 dart_collect.py <DART 인증키>   # 1회 실행
bash dart/run_resume.sh <DART 인증키>              # 중단되면 10초 뒤 재실행, 최대 30회
```

`dart_collect.py`는 함수로 나뉘지 않은 순차 스크립트다. 단계별 재개 방식이 서로 다르다.

| 단계 | 결과 | 재개 방식 |
|---|---|---|
| 0. 고유번호 매핑 | 메모리 | 매번 `corpCode.xml`을 새로 받는다 |
| 1. 기업개황 | `dart_company.csv` | 파일이 있으면 건너뛴다. 중간 저장이 없다 |
| 2. 주요계정 | `dart_fin.csv` | 파일이 있으면 건너뛴다. 진행 중에는 `dart_fin_raw.csv`에 쌓고 `dart_fin_done.txt`에 `연도:배치시작위치`를 기록한다 |
| 3. 최대주주 지분율 | `dart_major.csv` | 이미 있는 종목코드를 건너뛰고 기업 단위로 덧붙인다 |

### 주의할 동작

- **종목을 추가할 때:** `tickers.txt`만 고치면 새 종목이 반영되지 않는다. `dart_company.csv`를 지워야 다시 조회한다. 재무까지 다시 받으려면 `dart_fin.csv`, `dart_fin_raw.csv`, `dart_fin_done.txt`를 함께 지운다. 배치 기록이 종목 순서에 의존하므로 일부만 지우면 누락이나 중복이 생긴다.
- **연도를 추가할 때:** `YEARS`를 늘려도 `dart_major.csv`에 이미 있는 종목은 건너뛴다.
- **종료 코드:** 0은 완료, 2는 한도 초과·인증키 오류(재시도하지 않음), 그 외는 재실행 대상이다. 잘못된 인증키는 0단계에서 `BadZipFile`(코드 1)로 먼저 실패해 `run_resume.sh`가 헛되이 반복한다.
- **조용한 누락:** `get()`은 한도·인증 오류 외의 DART 상태 코드를 그대로 돌려준다. 해당 배치는 자료가 없어도 완료로 기록된다.
- **인증키 노출:** 요청 오류 메시지에 인증키가 담긴 URL이 찍힐 수 있다. 실행 로그를 커밋하지 않는다.
- **Git:** `.gitignore`가 `dart/*.csv`를 제외하지만 결과 CSV 3개는 이미 추적 중이다. 새 CSV를 올리려면 `git add -f`가 필요하다.

### 자료 해석

- 종목코드는 앞자리 0이 있는 문자열이다. CSV는 BOM이 있는 UTF-8이다. `pd.read_csv(..., dtype={"stock_code": str})`로 읽는다.
- `dart_company.csv`에는 `tickers.txt`에서 고유번호를 찾은 전 종목이 있고, 재무와 지분율에는 유가증권시장(`corp_cls == "Y"`)만 있다.
- 재무는 사업보고서(`11011`) 기준이고 금액 단위는 원이다. 연결(CFS)을 우선하고 없으면 별도(OFS)를 쓴다. 이 선택은 계정별로 이뤄지지만 `fs_div`에는 연도별 값 하나만 남는다.
- 2014년 행에는 매출액만 있다. 2015년 보고서의 전기 금액에서 가져온 값이다.
- `major_share`는 보통주 기준 최대주주·특수관계인 기말 지분율(%)이다. 합계 행이 없으면 개인별 지분율을 더한다. 빈 값은 확인하지 못한 자료이지 0%가 아니다.

## 다른 브랜치의 실행 명령

각 브랜치를 체크아웃한 뒤 해당 폴더에서 실행한다.

```bash
# kosdaq_drawdown/
python run_all.py                        # 02~08단계 전체. 기존 예측 결과를 지우고 다시 계산
python run_all.py --from s08_robustness  # 일부 단계만

# theme_score/ (parquet을 읽으려면 pyarrow 필요)
python -m pytest -q tests
python -m pytest -q tests/test_score_stage.py::test_expanding_pct_no_lookahead   # 테스트 하나만

# invest-journal/
python scripts/collect.py --date YYYYMMDD   # 종료 코드 2 = 휴장일
```

- `theme_score`: `test_tech_indicators_no_lookahead`는 저장소에 없는 `data/processed/prices_daily.parquet`이 필요하다. `collect_krx.py`(KRX 인증키 필요)로 먼저 만들지 않으면 실패한다.
- `kosdaq_drawdown`: `s01_collect.py`는 재현성을 위해 `run_all.py`에서 일부러 뺐다. `data/raw/`는 덮어쓰지 않는다.
- `kosdaq_drawdown`과 `theme_score`는 미래 정보 사용을 금지한다. t일 값은 t일까지의 자료로만 계산한다.
- `invest-journal`: `collect.py`가 자료를 모으고, Claude가 판단과 행을 쓰고, `add_rows.py`가 새 날짜의 엑셀로 저장한다. 윈도우 작업 스케줄러가 `run_daily.bat`으로 실행한다.
