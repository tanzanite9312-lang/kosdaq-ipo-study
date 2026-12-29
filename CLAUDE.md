# 코스닥 신규상장 첫날 주가 연구

## 목적
코스닥 신규상장 종목의 상장 후 주가 흐름을 공부하려고 데이터를 모은다. **저장소와 페이지는 공개**: 특정 보유 종목이나 개인 투자 정보는 어떤 파일·커밋 메시지에도 넣지 않는다. 개인 메모는 `CLAUDE.local.md`(.gitignore)에만.
1단계 관심사: 상장 첫날, 특히 **장 시작 후 15분**과 **최고가가 나오는 시각**.

## 지금까지 정한 것
- 범위: 2018-01-01 이후 코스닥 신규상장, **스팩 제외**. 업종 비교군 "반도체·장비" = 업종명에 `반도체|특수 목적용 기계|전자부품`.
- 제도 구분: **2023-06-26** 거래분부터 상장 첫날 가격 범위가 공모가의 60~400% (이전: 시초가 90~200% 후 ±30%, 공모가 기준 63~260%). `regime` = 현행/이전.
- 공유는 **GitHub Pages** (`docs/`, https://tanzanite9312-lang.github.io/kosdaq-ipo-study/). 저장소는 공개.
- 페이지 디자인 원칙: 포인트 색 하나(빨강), 숫자 상자 나열 금지, 굵은 글씨 최소, 섹션 제목은 결론을 말하는 문장.

## 데이터 출처와 함정
| 데이터 | 출처 | 함정 |
|---|---|---|
| 상장 목록·공모가·시초가·첫날 종가·업종·경쟁률 | 38커뮤니케이션 (`collect_ipo.py`) | 오래된 TLS: 파이썬 ssl `DEFAULT@SECLEVEL=0`로 접속 (Windows 기본 curl은 안 됨). 전체 수집은 페이지당 ~5초, 평소에는 `collect_ipo.py update` |
| 일봉 | 네이버 `api.finance.naver.com/siseJson.naver` (`collect_prices.py`) | **수정주가** → 공모가를 같은 비율로 수정(adj_factor). 2025.3 넥스트레이드 이후 종가에 정규장 외 거래 섞임 → 첫날 시가·고가·저가·종가는 KIS 원주가 우선(`data/kis_day1.csv`, `d1_source`), 없으면 시가·종가는 38 값 사용(38은 오류 있음) |
| 1분 데이터 (최근) | 네이버 같은 API `timeframe=minute` (`collect_minute.py`) | **최근 약 1주일만** 보관. 각 1분 마지막 체결가만 있음. 15:30 이후 행은 시간외 → 제외 |
| 1분 데이터 (과거) | 한국투자증권 Open API (`collect_kis_minute.py`, `KIS_SETUP.md`) | 포트 9443이라 클라우드 세션 불가 → **이 PC에서 실행**. **보관 약 1년**(2026-12-26 확인: 2025-12-16부터 있음), 하루씩 사라짐. 분봉은 **수정주가** → `adj_ratio`로 원주가 복원. 코드 95로 시작하는 외국기업 2건(바로팜, 인제니아)은 데이터 없음 |
| KIND, KRX 정보데이터시스템 | - | KIND는 해외 IP 차단, KRX는 로그인 필요 → 사용 안 함 |

## 실행 순서
평소에는 `python update.py` 하나로 전체 갱신과 점검(약 40초, push는 안 함). 올리기 전에는 `python check.py`가 "정상"이어야 함.
비공개 단어는 `.private_words`(.gitignore)에 적으면 check.py가 공개될 파일에서 찾음. 개별 단계는 아래와 같음.
```bash
pip install -r requirements.txt
python collect_ipo.py          # 목록+상세 (처음만, 느림. 캐시 data/cache_38/)
python collect_prices.py       # 일봉 + data/day1_summary.csv (KIS 값을 쓰므로 KIS 수집 뒤에 다시 실행)
python collect_minute.py       # 최근 10일 상장 종목 1분 데이터 (네이버)
python collect_kis_minute.py probe|depth|ipo|day1   # KIS (KIS_APP_KEY, KIS_APP_SECRET 환경 변수)
python build_excel.py          # output/kosdaq_ipo_day1.xlsx
python export_dashboard.py     # output/dashboard/*.csv → docs/*.csv (공유 페이지 데이터)
```
`docs/index.html`은 같은 폴더의 CSV를 fetch로 읽음 (로컬 확인: `cd docs && python -m http.server`).

## 자동화
- Claude 클라우드 예약 작업 "코스닥 신규상장 15분 데이터 수집": 평일 17:47 KST, `update.py`(KIS 제외) → 점검을 통과하면 main에 push. KIS 단계는 클라우드에서 안 되므로 가끔 이 PC에서 `python update.py`.
  로컬에서 작업하기 전에는 항상 `git pull`.

## 비밀 정보
- KIS 앱키·시크릿은 환경 변수로만. 저장소·채팅에 넣지 않음. `.env`는 .gitignore 처리됨.
- KIS 토큰 캐시는 홈 폴더 `~/.kis_token.json` (저장소 밖).

## 다음 할 일
1. 새 상장 종목이 쌓이면 이 PC에서 `python update.py` 실행 후 push (KIS 보관 1년 안에)
2. 페이지는 매도 시점 중심(첫날 시각별 → 최고가 시각 분포 → 보유 기간별 → 종목별)으로 정리됨. 1분 데이터의 반도체·장비 종목이 충분히 쌓이면(지금 3개) 시각별 분석을 업종으로 나누기
3. 분석 초점은 상장 첫날. 보호예수(의무보유) 해제일 분석은 하지 않음 (2026-12-26 결정)
