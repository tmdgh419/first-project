# 일일 투자일지 자동화 — 윈도우 설치 안내

평일 장 마감 후 자동으로 다음을 한다.
1. 최신 통합명세부를 읽고 KRX·DART에서 종가·상장주식수·자본총계·배당·당일 공시를 받는다(`scripts/collect.py`).
2. Claude Code가 이슈 종목을 골라 기사·리포트를 확인하고 일지 행을 쓴다(`CLAUDE.md` 규칙).
3. 일지 엑셀에 새 날짜 파일로 저장한다(`scripts/add_rows.py`).

## 1. 폴더 두기
- 이 폴더를 영문 경로에 둔다. 예: `C:\invest-journal` (한글 경로는 작업 스케줄러에서 깨질 수 있다).
- `입력\`에 최신 통합명세부(`통합명세부_YYMMDD.xlsx`)를 넣는다. 파일명 끝 날짜가 가장 늦은 파일을 자동으로 쓴다.
- `일지\`에 들어 있는 `관심종목_일일투자일지_261211.xlsx`가 시작 원본이다(12/11까지 146행).

## 2. 프로그램 설치 (한 번만)
1. Python 3.11 이상: python.org에서 설치. 설치 화면에서 "Add python.exe to PATH" 체크.
2. Git for Windows: git-scm.com (Claude Code가 윈도우에서 사용).
3. Node.js LTS: nodejs.org (npm 설치 방식을 쓸 때).
4. Claude Code: PowerShell에서 공식 안내(docs.claude.com의 Claude Code 설치 문서)에 나온 명령으로 설치. 예: `npm install -g @anthropic-ai/claude-code`
5. 폴더에서 PowerShell을 열고:
   ```
   pip install -r requirements.txt
   claude
   ```
   `claude`를 처음 실행하면 브라우저로 Claude 계정 로그인을 한다. 로그인 후 `/exit`.

## 3. API 키 (무료)
- DART: opendart.fss.or.kr → 인증키 신청 → 40자리 키.
- KRX: openapi.krx.co.kr → 회원가입 → 인증키 신청 → '유가증권 일별매매정보', '코스닥 일별매매정보' 서비스 이용 신청(승인 후 사용 가능).
- `.env.example`을 복사해 `.env`로 이름을 바꾸고 두 키를 넣는다. `.env`는 Claude가 읽지 못하게 막아 두었다(`.claude\settings.json`).
- KRX 키가 없으면 비공식 라이브러리 pykrx로 시세를 시도한다. 거래소 사이트가 바뀌면 실패할 수 있다.

## 4. 시험 실행
```
python scripts\collect.py --date 20261211
```
`data\daily\20261211.json`과 `.csv`가 생기면 성공. CSV는 엑셀로 열어 종가·시총·자본총계를 눈으로 확인한다.
그다음 `run_daily.bat`을 더블클릭해 전체를 한 번 돌리고 `logs\`와 `일지\`를 확인한다.

## 5. 예약 (평일 16:10)
관리자 아닌 일반 PowerShell에서(경로는 실제 위치로):
```
schtasks /create /tn "InvestJournal" /tr "C:\invest-journal\run_daily.bat" /sc weekly /d MON,TUE,WED,THU,FRI /st 16:10
```
- 그 시각에 PC가 켜져 있고 로그인돼 있어야 한다. 작업 스케줄러 → InvestJournal → 속성 → 조건 탭에서 "작업을 실행하기 위해 컴퓨터의 절전 모드 종료"를 켜 두면 절전 중에도 깨운다.
- 휴장일은 시세가 없어 자동으로 건너뛴다(`logs\holidays.log`).

## 6. 매일 확인할 것
- `일지\관심종목_일일투자일지_YYMMDD.xlsx`: 새 행.
- `기록\실행기록.md`: 이슈 없음 종목·미확인 항목·다가오는 일정.
- `logs\YYYYMMDD_claude.log`: 마지막 요약.

## 7. 선택: 컨센서스
`입력\컨센서스_YYMMDD.xlsx`에 `종목코드`, `예상순이익(억원)` 두 열로 넣어 두면 K열에 쓴다. 없으면 기존 기록 값을 유지하고 없으면 공란이다.

## 문제가 생기면
- `python`이 안 되면 `py`로 바꿔 실행하고, `run_daily.bat`의 `python`도 `py`로 바꾼다.
- 회사 방화벽이 opendart.fss.or.kr, data-dbg.krx.co.kr를 막으면 IT 부서에 허용을 요청한다.
- Claude가 중간에 승인을 기다리며 멈추면 `.claude\settings.json`의 allow 목록에 그 도구를 추가한다.
