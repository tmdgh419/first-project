# 테마 점수(근거·진행 단계·지속성)

모닝브리핑 기반 단기 모멘텀 전략용 테마 점수. 명세서: `테마점수_작업명세서_20261215.md`, 보강안: `output/spec_addendum_v1.md`.

## 필요한 키 (`.env`, 버전 관리 제외)
| 변수 | 용도 | 발급처 |
|---|---|---|
| `KIWOOM_ENV`, `KIWOOM_APP_KEY`, `KIWOOM_APP_SECRET` | 지수 일봉, 테마 조회, (예정) 수급 | 키움 REST API (`mock` = 모의투자 서버) |
| `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | 검색어 트렌드 | NAVER API HUB (네이버 클라우드 플랫폼). 개발자센터 키 아님 |
| `KRX_AUTH_KEY` | 일자별 전 종목 시세(상장폐지 포함) | KRX Open API. 인증키 승인 + API별 활용 신청 승인 둘 다 필요 |
| `DART_API_KEY` | 공시·재무 (예정) | OpenDART |

## 실행 순서
```bash
python src/collect_search.py            # 테마 묶음 검색량
python src/collect_search.py keyword    # 검색어별 검색량
python src/search_attention.py          # 테마 관심도(검색어 배수 중앙값) → attn_level, attn_speed
python src/collect_krx.py               # KRX 일자별 전 종목 시세 → prices_daily.parquet
python src/tech_indicators.py           # 종목 기술적 지표
python src/market_regime.py             # 시장 국면
python -m pytest -q tests               # 미래 정보 금지·점수·진행 단계 시험
```
지수 일봉(`index_kospi_daily`, `index_kosdaq_daily`)과 거래일 달력(`trading_days.csv`)은 키움 ka20006 으로 받았다(수집 코드 정리 예정).
원본 응답은 `data/raw/` 에 저장되고, 같은 요청은 다시 보내지 않는다. 같은 명령을 다시 실행하면 같은 결과가 나온다.

## 수기 입력
- `theme_dict.yaml` : 테마 사전 v1.1 (16개 테마, 검색어 승인. 구성 종목 미입력)
- `data/manual/events.csv` : 확정 일정(과거 연례 행사 초안 포함, 신뢰도 표시)
- `data/manual/events_spotcheck.csv` : 사용자 날짜 점검표
- `data/manual/theme_alias.csv` : 브리핑 테마명 → 사전 테마 대응

## 현재 상태 (2026-12-17)
- 완료: 테마 사전(구성 종목 제외), 검색량 수집·관심도, 지수·거래일, KRX 시세 수집(2017~, 상장폐지 포함), 기술적 지표, 점수·진행 단계·시장 국면 모듈(시험 6개 통과)
- 대기: HTS 구성 종목 목록, OpenDART 키, 외국인 순매수·변동성 지수(시장 국면 신호 2개)
