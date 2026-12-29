"""공개 전 자동 점검. 문제가 있으면 내용을 출력하고 종료 코드 1.

사용: python check.py
비공개 단어는 .private_words (한 줄에 하나, .gitignore 처리)에 적으면 공개될 파일 전체에서 찾음.
"""
import io, re, subprocess, sys, zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
DATA, DOCS = ROOT / "data", ROOT / "docs"


def prices():
    s = pd.read_csv(DATA / "day1_summary.csv", dtype={"code": str}).dropna(subset=["ret_open"])
    bad = []
    if s.duplicated(["code", "list_date"]).any():
        bad.append("day1_summary에 중복 종목")
    x = s[(s.d1_high < s[["d1_open", "d1_close"]].max(axis=1)) | (s.d1_low > s[["d1_open", "d1_close"]].min(axis=1))]
    bad += [f"시가·종가가 고가·저가 밖: {n}" for n in x.name]
    new = s.list_date >= "2023-06-26"  # 공모가 60~400% / 이전 63~260%. 호가 단위 반올림 여유 1%p
    lo, hi = new.map({True: .59, False: .62}), new.map({True: 4.01, False: 2.61})
    bad += [f"가격 제한 범위 밖: {n}" for n in s[(s.d1_low / s.offer < lo) | (s.d1_high / s.offer > hi)].name]
    return bad


def minutes():
    f = pd.read_csv(DATA / "minute_first15.csv", dtype={"code": str, "date": str})
    s = pd.read_csv(DATA / "day1_summary.csv", dtype={"code": str})
    bad = [f"1분 요약 중복: {n}" for n in f[f.duplicated(["code", "date"])].name]
    m = f.merge(s[["code", "d1_open", "d1_close"]], on="code")
    m = m[m.source == "KIS"]
    bad += [f"1분 데이터와 첫날 시가·종가 불일치: {n}" for n in m[(m.day_open != m.d1_open) | (m.day_close != m.d1_close)].name]
    for r in f.itertuples():
        p = DATA / "minute" / f"{r.code}_{r.date}.csv"
        if not p.exists():
            bad.append(f"1분 파일 없음: {r.name}")
            continue
        t = pd.read_csv(p, dtype={"time": str}).time.str[-4:]
        if t.duplicated().any() or t.min() > "0905" or "1530" not in set(t):
            bad.append(f"1분 데이터가 하루를 채우지 못함: {r.name}")
    return bad


def page():
    html = (DOCS / "index.html").read_text(encoding="utf-8")
    files = set(re.findall(r'href="([^":]+)" download', html)) | {"day1.csv", "minute.csv", "first15.csv"}
    return [f"페이지가 쓰는 파일 없음: {f}" for f in sorted(files) if not (DOCS / f).exists()]


def private():
    w = ROOT / ".private_words"
    words = [x.strip() for x in w.read_text(encoding="utf-8").splitlines() if x.strip()] if w.exists() else []
    if not words:
        return []
    pat = re.compile("|".join(map(re.escape, words)), re.I)
    ls = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT, capture_output=True, check=True)
    bad = []
    for name in filter(None, ls.stdout.decode("utf-8").split("\0")):
        p = ROOT / name
        if not p.exists():
            continue
        b = p.read_bytes()
        if p.suffix == ".xlsx":
            z = zipfile.ZipFile(io.BytesIO(b))
            b = b"".join(z.read(n) for n in z.namelist())
        if pat.search(name) or pat.search(b.decode("utf-8", "ignore")):
            bad.append(f"비공개 단어가 들어 있음: {name}")
    return bad


def main():
    bad = []
    for label, fn in (("첫날 가격", prices), ("1분 데이터", minutes), ("페이지 파일", page), ("비공개 단어", private)):
        if fn is private and not (ROOT / ".private_words").exists():
            print(f"건너뜀      {label} (.private_words 없음)")
            continue
        r = fn()
        print(f"{'문제 ' + str(len(r)) + '건' if r else '정상':8} {label}")
        bad += r
    for b in bad:
        print(" -", b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
