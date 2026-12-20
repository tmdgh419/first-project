# 코드 명세서 — 코스닥 하락 국면 예측 실증 연구

이 문서는 분석에 쓴 코드의 구성, 입력과 출력, 핵심 설정, 실행 방법을 정리한다. 작업 명세서(`CLAUDE.md`)를 코드로 어떻게 옮겼는지와, 명세와 달라진 점을 함께 적는다.

## 1. 실행 환경과 실행 방법

- Python 3.13, scikit-learn 1.10, shap 0.54, pandas, numpy, scipy, matplotlib, koreanize-matplotlib, joblib. 정확한 버전은 `outputs/environment.txt`(`pip freeze`)에 있다.
- 설치: `pip install -r requirements.txt`
- API 키: `.env`에 `ECOS_API_KEY`, `KRX_API_KEY`를 둔다. `.env`는 `.gitignore`에 있어 저장소에 올라가지 않는다. 코드는 키를 환경 변수로만 읽는다.
- 원자료 수집(한 번만): `python src/s01_collect.py <작업명>` — `run_all.py`에 넣지 않는다.
- 분석 전체 재현: `python run_all.py` — 예측 결과를 지우고 02~08단계를 차례로 실행한다. 4코어에서 약 2시간 30분 걸린다.
- 나눠 실행: `python run_all.py --until s07_cash_rule`(02~07단계, 약 30분), `python run_all.py --from s08_robustness`(08단계, 약 1시간 50분). 02단계부터 시작할 때만 이전 예측을 지운다. 시드가 고정되어 있어 나눠 실행해도 결과가 같다.
- 보고서 생성: `python report/collect.py` → `python report/make_design_figure.py` → `node report/build_report.js`(전체판) / `node report/build_report_short.js`(축약판과 별도 부록)

## 2. 폴더와 파일

| 경로 | 역할 |
|---|---|
| `config.py` | 기간, 시드, 종속변수 정의, 설명변수, 하이퍼파라미터 격자와 고정값, 현금비중 규칙, 강건성 점검 설정. 결과에 영향을 주는 값은 모두 여기에만 둔다. |
| `run_all.py` | 02~08단계를 순서대로 실행하고 `outputs/results_summary.md`, `outputs/environment.txt`를 만든다. `--from`, `--until`로 실행 구간을 고른다. |
| `src/common.py` | 경로 생성, 그림 설정(한글 글꼴), 단계별 요약 저장, 주별 데이터 읽기, 마크다운 표 만들기. |
| `src/s01_collect.py` | 원자료 수집. 이미 있는 파일은 덮어쓰지 않는다(`save_once`). |
| `src/s02_build_dataset.py` | 일별 자료 결합, 결측 처리, 설명변수·종속변수 생성, 주별 표본 만들기. |
| `src/s03_describe.py` | 기술통계, 하락 국면 음영 그림, 상관계수. |
| `src/s04_forecast.py` | 확장(또는 이동) 추정구간 표본 외 예측, hv-블록 교차검증. |
| `src/s05_evaluate.py` | AUC, 브라이어 점수, 로그 손실, 정확도, 수정 DM 검정, 예측 확률 그림. |
| `src/s06_shap.py` | 최우수 나무 모형의 SHAP 해석. |
| `src/s07_cash_rule.py` | 현금비중 규칙 성과 검증. |
| `src/s08_robustness.py` | 부록 강건성 점검 다섯 가지. |
| `report/collect.py` | `outputs/` 표에서 보고서용 숫자를 읽어 `report_data.json`으로 모은다. |
| `report/lib.js` | 보고서 빌더 공통 도구: 서식, 표·그림 함수, 조사 보정, 강건성 요약·부록 문단, 문서 생성(`makeDoc`). |
| `report/build_report.js` | `report_data.json`과 그림으로 Word 보고서 전체판을 만든다(docx 라이브러리). 보고서의 숫자는 모두 이 JSON에서 온다. |
| `report/build_report_short.js` | 같은 자료로 축약판 보고서(10쪽 이내)와 별도 부록 파일을 만든다. 글자 크기·여백은 전체판과 같다. |
| `report/make_design_figure.py` | 연구 설계 도면(`report/figures/research_design*.png`)을 그린다. 도면 속 숫자도 `report_data.json`에서 읽는다. |
| `data/raw/` | 원자료와 `SOURCES.md`(출처, 받은 날짜, ECOS 코드, 명세와 다른 점). |
| `data/processed/` | `weekly_dataset.csv`(분석용 주별 표본), `daily_dataset.csv`. |
| `outputs/` | `tables/`(CSV 표), `figures/`(PNG), `predictions/`(예측 확률), `results_summary.md`, `environment.txt`. |

## 3. 단계별 명세

### 3.1 `s01_collect.py` — 원자료 수집

| 작업명 | 자료 | 출처 | 저장 파일 |
|---|---|---|---|
| `ecos_codes` | 통계표·항목 목록 | ECOS `StatisticTableList`, `StatisticItemList` | `ecos_statistic_table_list.csv`, `ecos_statistic_item_list.csv` |
| `ecos_data` | 국고채 3년·10년, 회사채 3년 AA-, CD 91일물(817Y002), 원/달러 매매기준율(731Y001) | ECOS `StatisticSearch` | `ecos_rates_fx_daily.csv`, `ecos_codes_used.csv` |
| `ecos_stock` | 코스닥 지수(0089000), 거래대금(0091000), 외국인 순매수(0113000) — 802Y001 | ECOS `StatisticSearch` | `ecos_kosdaq_market_daily.csv`, `ecos_802Y001_item_list.csv` |
| `krx_vkospi` | VKOSPI("코스피 200 변동성지수") | KRX Open API `drvprod_dd_trd` | `krx_vkospi_daily.csv` |
| `naver_kosdaq` | 코스닥 지수(대조용) | 네이버 증권 모바일 API | `naver_kosdaq_daily.csv` |

- ECOS 코드는 기억에 의존하지 않고 목록 API로 조회해 확인했다.
- KRX 수집은 거래일마다 한 번씩 호출하며, 중간 결과를 `_partial` 파일에 쌓아 끊겨도 이어 받는다.
- 사용자 제공 파일(VIX, FreeSIS 신용융자 잔고)은 `data/raw/user_upload/`에 읽기 전용으로 둔다.

### 3.2 `s02_build_dataset.py` — 주별 데이터셋

- **거래일 달력:** ECOS 802Y001 코스닥 지수가 있는 날.
- **결측 처리:** 채우기 전 결측 수를 변수별로 세어 `missing_report.csv`에 남기고, 5거래일을 넘는 연속 결측은 `missing_long_runs.csv`에 따로 적는다. 그 뒤 직전 거래일 값으로 채운다.
- **정보 시점 규칙(명세 5.3):**
  - VIX: `merge_asof(allow_exact_matches=False)`로 미국 날짜가 t일보다 앞선 마지막 종가를 붙이고, 모든 행에서 `vix_us_date < t`를 `assert`로 확인한다.
  - 신용융자 잔고: 한 거래일 늦춘 값(`shift(1)`)을 쓴다.
- **설명변수(20거래일 창):**

| 변수 | 계산식 |
|---|---|
| `vkospi` | VKOSPI 종가 |
| `vix` | 위 규칙의 VIX 종가 |
| `kosdaq_rvol20` | 일별 로그수익률의 20일 표준편차 × √252 |
| `term_spread` | 국고채 10년 − 국고채 3년(%p) |
| `credit_spread` | 회사채 3년 AA- − 국고채 3년(%p) |
| `usdkrw_chg4w` | log(환율_t / 환율_{t−20}) |
| `foreign_flow_4w` | 20일 외국인 순매수 합계 ÷ 20일 거래대금 합계 |
| `margin_chg4w` | log(잔고_t / 잔고_{t−20}), 잔고는 하루 늦춘 값 |
| `kosdaq_ma20_gap` | 종가 ÷ 20일 이동평균 − 1 |
| `kosdaq_ret4w` | log(종가_t / 종가_{t−20}) |

- **종속변수:** `min_ret20 = min(종가[t+1..t+20]) / 종가[t] − 1`, `cum_ret20 = 종가[t+20] / 종가[t] − 1`. 기본 `y`는 (나) `min_ret20 ≤ −0.05`. 강건성용 `y_min_3`, `y_min_10`, `y_cum_5`도 만든다. `target_end_date`(t+20 거래일 날짜)를 함께 저장해 겹침 처리에 쓴다.
- **주별 표본:** 매주(월~일) 마지막 거래일. 모든 설명변수와 종속변수가 있는 주만 남긴다. 현금비중 규칙용으로 다음 주 수익률(`next_week_ret`)과 CD 금리를 함께 저장한다.

### 3.3 `s03_describe.py` — 기술통계

- 전체 표본 기술통계, 학습 구간에서 y=0과 y=1의 평균 비교, 상관계수 행렬.
- 그림 1: 코스닥 지수와 하락 국면 음영. 그림 2: 상관계수 열지도.

### 3.4 `s04_forecast.py` — 표본 외 예측

- **재추정:** 시험 구간 첫 주부터 4주마다 재추정한다(64회). 재추정 시점 T에서는 `target_end_date ≤ T`인 주만 학습에 쓴다. 종속변수가 T일까지 확정된 주만 쓴다는 뜻이다.
- **이동 추정구간(강건성):** 위 조건을 만족하는 마지막 520주만 쓴다.
- **hv-블록 교차검증:** 학습 자료를 시간 순서대로 5개 연속 블록으로 나누고, 평가 블록 앞뒤 4주를 학습에서 뺀다. 블록별 브라이어 점수의 평균이 가장 작은 조합을 고른다. 섞는 K-겹 교차검증은 쓰지 않는다.
- **표준화:** `Pipeline(StandardScaler, LogisticRegression)`으로 묶어, 교차검증의 학습 블록과 재추정 학습 자료에서만 평균과 표준편차를 계산한다.
- **모형과 설정(`config.py`):**

| 모형 | 구현 | 고정값 | 격자 |
|---|---|---|---|
| M0 | 학습 자료의 1 비율 | - | - |
| M1 | 로지스틱 회귀, `vkospi` 하나 | `alpha=0`(벌점 없음), `solver="lbfgs"`, `max_iter=5000`, `tol=1e-8` | - |
| M2 | 로지스틱 회귀, 10개 변수 | M1과 같음 | - |
| M3 | 라쏘 로지스틱 회귀 | `l1_ratio=1`, `solver="newton-cd-gram"`, `max_iter=5000`, `tol=1e-8` | `C` ∈ {0.01, 0.03, 0.1, 0.3, 1, 3}, `alpha = 1/C` |
| M4 | 랜덤포레스트 | `n_estimators=500`, `criterion="gini"`, `bootstrap=True`, `min_samples_split=2`, `max_samples=None`, `class_weight=None` | `max_depth` ∈ {2, 3, 5}, `max_features` ∈ {"sqrt", 0.5}, `min_samples_leaf` ∈ {5, 10, 20} |
| M5 | 그래디언트 부스팅 | `loss="log_loss"`, `subsample=0.8`, `min_samples_split=2`, `min_samples_leaf=1`, `max_features=None` | `learning_rate` ∈ {0.01, 0.05, 0.1}, `max_depth` ∈ {1, 2, 3}, `n_estimators` ∈ {100, 300} |

- 모든 난수 모형은 `random_state=SEED(42)`. 병렬 처리는 재추정 시점 단위(joblib)로 하며 결과에 영향이 없다.
- 격자의 모든 조합에 대해 시험 구간 예측을 저장한다(`*_grid_predictions.csv`). 마지막 재추정 시점의 모형은 SHAP용으로 `*_final_models.joblib`에 저장한다.
- 출력: `predictions/main_predictions.csv`, `tables/main_selected_params.csv`, `tables/main_selected_params_freq.csv`.

### 3.5 `s05_evaluate.py` — 예측 평가

- AUC, 브라이어 점수, 로그 손실(확률을 [1e−6, 1−1e−6]로 자름), 정확도(임계값 0.5).
- **수정 DM 검정:** 손실 차이 d = (비교모형 브라이어 손실) − (기준모형 손실). DM = d̄ / √(LRV/T). LRV는 Newey-West(바틀렛 가중치, 시차 3)다. HLN 보정 계수 √[(T + 1 − 2h + h(h−1)/T)/T]를 곱하고, h = 4, 자유도 T−1의 t분포로 양측 p값을 구한다. 기준모형은 M1과 M2다.
- 연도별 브라이어 점수(`brier_by_year.csv`): 성과가 특정 해에 몰렸는지 본다.
- 그림 3: 시험 구간 모형별 예측 확률과 실제 하락 국면.

### 3.6 `s06_shap.py` — SHAP 해석

- 시험 구간 브라이어 점수가 더 작은 나무 모형(M4 또는 M5)을 고른다.
- 마지막 재추정 모형에 `shap.TreeExplainer`를 적용해 시험 구간 SHAP 값을 계산한다. M4는 확률, M5는 로그 오즈 단위다.
- 그림 4: 요약 그림. 그림 5: 상위 3개 변수와 `vkospi`, `credit_spread`의 의존도 그림.
- 비선형성 확인: 각 변수를 시험 구간 5분위로 나눠 구간별 평균 SHAP 값을 표로 만든다.

### 3.7 `s07_cash_rule.py` — 현금비중 규칙

- 임계값 = 2 × 첫 재추정 시점 학습 자료의 기준 하락 비율. 학습 자료는 종속변수가 2022년 첫 기준일까지 확정된 주다.
- t주 예측 확률이 임계값을 넘으면 t → t+1주 현금비중을 30%로 둔다. 주별 수익률은 다음 식으로 계산한다.
  r = w·코스닥 수익률 + (1−w)·CD91/100/52 − |w_t − w_{t−1}| × 0.0025
- 시험 구간 직전 비중은 주식 100%로 본다.
- 지표: 누적수익률, 연율화 수익률((1+누적)^(52/n)−1), 연율화 변동성, 샤프지수(초과수익률 평균 ÷ 표준편차 × √52), 최대낙폭, 현금비중 변경 횟수, 평균 주식비중.
- 적용 모형: 브라이어 점수가 가장 좋은 모형(M0 제외)과 M1. 참고 기준으로 고정 비중(주식 70%) 전략도 계산한다.
- 신호가 켜진 연속 구간과 그 기간의 코스닥 수익률, 하락 국면 비율을 `cash_rule_signal_spans.csv`에 남긴다.

### 3.8 `s08_robustness.py` — 강건성 점검

1. 이동 추정구간(520주): `run("y", "rolling", "rolling520")`
2. 예측결합: M2~M5 확률의 단순평균(`ENS`)과 그 수정 DM 검정
   - 추가 점검(명세 밖): 2026년을 뺀 시험 구간(2022~2025년)의 성과와 수정 DM 검정(`robust_excl2026*.csv`)
3. 격자 전체: 조합별 시험 구간 성과와 모형별 분포, 그리고 M0보다 나은 조합 수
4. 종속변수: (나) −3%, (나) −10%, (가) −5%로 각각 다시 예측
5. 현금비중 규칙: 임계값 배수 {2.0, 1.5, 2.5} × 현금비중 {30%, 50%}, 모든 모형과 예측결합

## 4. 미래 정보 차단 점검표

| 항목 | 코드에서 지킨 방법 |
|---|---|
| 설명변수 시점 | t일까지의 값만 쓴다. VIX는 미국 전일 종가를 쓰고(assert로 확인), 신용융자 잔고는 하루 늦춘다. |
| 종속변수 겹침 | 재추정 시점 T에서 `target_end_date ≤ T`인 주만 학습한다. |
| 하이퍼파라미터 | 학습 자료 안의 hv-블록 교차검증으로만 고른다. |
| 표준화 | 파이프라인 안에서 학습 자료로만 맞춘다. |
| 현금비중 임계값 | 첫 재추정 학습 자료의 기준 하락 비율로 고정한다. |
| 격자 | 명세 7.3의 격자 그대로이며, 결과를 본 뒤 바꾸지 않았다. |

## 5. 명세와 다른 점

| 항목 | 명세 | 실제 | 이유 |
|---|---|---|---|
| 코스닥 지수·거래대금·외국인 순매수 | pykrx | ECOS 802Y001 | pykrx가 KRX 로그인을 요구해 실패했다. |
| VKOSPI | pykrx 또는 수동 CSV | KRX Open API | 같은 KRX 자료를 공식 API로 받았다. |
| 원자료 끝 | 2026-11-30 | 코스닥 2026-12-18 | 11월 주의 종속변수를 계산하려면 12월 종가가 필요하다. |
| 표본 시작 | 2009년 1월 | 2010-02-05 | VKOSPI와 신용융자 잔고가 2010-01-04부터만 있다. |
| 로지스틱 회귀 인자 | `penalty`, `C` | `alpha`(= 1/C), `l1_ratio` | scikit-learn 1.10에서 인자 이름이 바뀌었다. 같은 모형임을 계수 비교로 확인했다. |
| GB `criterion` | 명시 | 넣지 않음 | scikit-learn 1.10에서 효과가 없어졌다(friedman_mse 고정). |
| 현금비중 규칙 참고 행 | 없음 | 고정 비중 70% 전략 추가 | 성과가 신호 덕분인지 평균 주식비중이 낮아서인지 가르기 위해 넣었다. 명세의 비교 대상(항상 100%)은 그대로다. |
| 추가 점검 | 없음 | 연도별 브라이어 점수, 2026년 제외 평가, 신호 기간 표 | 성과가 한 해에 몰렸는지 확인하기 위해 넣었다. 기존 결과는 바뀌지 않는다. |
| `run_all.py` 실행 | 한 번에 실행 | 두 번에 나눠 실행(`--until s07_cash_rule`, `--from s08_robustness`) | 작업 환경의 실행 시간 한도(2시간) 때문이다. 계산은 결정적이어서 결과가 같다. |
