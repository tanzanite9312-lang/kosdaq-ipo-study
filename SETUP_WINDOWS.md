# 집 데스크탑(Windows)에서 처음부터 설정하기

모든 명령은 **PowerShell**에 입력합니다 (시작 메뉴 → "PowerShell" 검색 → 실행). 관리자 권한은 필요 없습니다.

## 1. Git 설치 (저장소 받기·올리기)
```powershell
winget install --id Git.Git -e
```
설치 중 창이 뜨면 기본값 그대로 진행.

## 2. Python 설치
```powershell
winget install --id Python.Python.3.12 -e
```
winget이 안 되면 python.org에서 설치하되 첫 화면의 **"Add python.exe to PATH"를 꼭 체크**.

## 3. Claude Code 설치
```powershell
irm https://claude.ai/install.ps1 | iex
```
(CMD 창이라면: `curl -fsSL https://claude.ai/install.cmd -o install.cmd && install.cmd && del install.cmd`)

## 4. 설치 확인 — PowerShell 창을 닫고 새로 연 뒤
```powershell
git --version
python --version
claude --version
```
세 줄 모두 버전이 나오면 성공. `python`을 치면 Microsoft Store가 열리면: 설정 → 앱 → 고급 앱 설정 → 앱 실행 별칭에서 python 두 개를 끄고 새 창에서 다시.
`claude`가 "인식되지 않습니다"라고 나오면 창을 한 번 더 새로 열어 보고, 그래도 안 되면 `claude doctor` 대신 설치 명령을 다시 실행.

## 5. Git 사용자 정보 (커밋에 들어갈 이름, 처음 한 번)
```powershell
git config --global user.name "이름"
git config --global user.email "GitHub에 등록한 이메일"
```

## 6. 저장소 받기
```powershell
cd $HOME\Documents
git clone https://github.com/tanzanite9312-lang/kosdaq-ipo-study.git
cd kosdaq-ipo-study
python -m pip install -r requirements.txt
```
처음 `git push`할 때 GitHub 로그인 창이 뜨면 로그인하면 됩니다.

## 7. 한국투자증권 키 등록 (이 PC 사용자 계정에만 저장, 저장소엔 안 들어감)
```powershell
setx KIS_APP_KEY "발급받은 앱키"
setx KIS_APP_SECRET "발급받은 앱시크릿"
```
등록 후 **PowerShell 창을 새로 열어야** 적용됩니다.

## 8. Claude Code 시작
```powershell
cd $HOME\Documents\kosdaq-ipo-study
claude
```
처음 실행하면 브라우저가 열리며 Claude 계정 로그인 (유료 플랜 필요, 무료 플랜은 Claude Code 불가).
로그인 후 이렇게 입력:

> KIS_SETUP.md대로 probe부터 진행해줘

Claude Code가 저장소의 `CLAUDE.md`를 읽어서 지금까지의 맥락을 이어받습니다.
