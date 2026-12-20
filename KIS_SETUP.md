# 한국투자증권 API로 과거 1분 데이터 받기 (내 PC에서 실행)

한국투자증권 API 서버는 9443 포트를 써서 Claude 클라우드 세션에서는 연결되지 않습니다.
아래 순서대로 **내 PC에서** 한 번 돌리면 결과가 GitHub에 올라가고, 공유 페이지에도 반영됩니다.

## 1. 준비 (처음 한 번)
1. 한국투자증권 계좌 + KIS Developers에서 Open API 신청 → **앱키 / 앱시크릿** 발급 (실전투자용)
2. Python 3.10 이상 설치 (Windows: python.org에서 설치, "Add to PATH" 체크)
3. Git 설치 후 저장소 받기
   ```bash
   git clone https://github.com/tanzanite9312-lang/kosdaq-ipo-study.git
   cd kosdaq-ipo-study
   pip install pandas requests openpyxl
   ```

## 2. 키 넣기 (터미널을 닫으면 사라짐, 파일에 저장하지 말 것)
Windows PowerShell:
```powershell
$env:KIS_APP_KEY="앱키"
$env:KIS_APP_SECRET="앱시크릿"
```
Mac / Linux:
```bash
export KIS_APP_KEY="앱키"
export KIS_APP_SECRET="앱시크릿"
```

## 3. 실행
```bash
python collect_kis_minute.py probe 0012G0 20261218   # 1) 연결 확인: 다비오 상장일 1분 데이터가 나오면 성공
python collect_kis_minute.py depth 036200            # 2) 과거 며칠 전까지 1분 데이터가 나오는지 확인
python collect_kis_minute.py ipo                     # 3) 받을 수 있는 만큼 상장 첫날 1분 데이터 전부 수집
python build_excel.py
python export_dashboard.py
```
3)은 최근 상장부터 과거로 가며 받다가, 10종목 연속으로 데이터가 없으면 보관 기간을 넘은 것으로 보고 멈춥니다.

## 4. 결과 올리기
```bash
git add data docs output
git commit -m "KIS 1분 데이터 추가"
git push
```
키는 어떤 파일에도 저장되지 않습니다. 토큰만 홈 폴더의 `.kis_token.json`에 24시간 보관됩니다(저장소 밖).

## 막히면
- `probe` 결과 화면을 그대로 Claude에게 보여주세요. 응답 형식이 예상과 다르면 스크립트를 맞춰 고치겠습니다.
