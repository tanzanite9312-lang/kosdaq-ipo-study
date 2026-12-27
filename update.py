"""전체 갱신: 상장 목록 → 1분 데이터 → 첫날 가격 → 일봉 → 엑셀·페이지 → 점검. 올리기(git push)는 하지 않음.

사용: python update.py
KIS 키(KIS_APP_KEY, KIS_APP_SECRET)가 없거나 접속이 안 되면 KIS 단계만 건너뜀.
"""
import os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).parent
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}


def run(title, *args, optional=False):
    t = time.time()
    r = subprocess.run([sys.executable, *args], cwd=ROOT, env=ENV, capture_output=True, text=True, encoding="utf-8")
    ok = r.returncode == 0
    print(f"{'완료' if ok else '건너뜀' if optional else '실패'} {title} ({time.time() - t:.0f}초)", flush=True)
    if not ok:
        print("   ", "\n    ".join((r.stderr or r.stdout).strip().splitlines()[-3:]))
        if not optional:
            sys.exit(1)
    return r.stdout


run("상장 목록·상세", "collect_ipo.py", "update")
run("1분 데이터 (네이버)", "collect_minute.py")
if os.environ.get("KIS_APP_KEY") and os.environ.get("KIS_APP_SECRET"):
    run("1분 데이터 (KIS)", "collect_kis_minute.py", "ipo", optional=True)
    run("첫날 가격 (KIS)", "collect_kis_minute.py", "day1", optional=True)
else:
    print("건너뜀 KIS (키 없음)")
run("일봉", "collect_prices.py")
run("엑셀", "build_excel.py")
run("페이지 자료", "export_dashboard.py")
r = subprocess.run([sys.executable, "check.py"], cwd=ROOT, env=ENV)
sys.exit(r.returncode)
