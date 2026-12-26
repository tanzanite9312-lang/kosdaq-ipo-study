"""대시보드(Claude 아티팩트)용 CSV 내보내기: output/dashboard/"""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).parent
DATA, OUT = ROOT / "data", ROOT / "output" / "dashboard"
DOCS = ROOT / "docs"
OUT.mkdir(parents=True, exist_ok=True)
SEMI = "반도체|특수 목적용 기계|전자부품"

s = pd.read_csv(DATA / "day1_summary.csv", dtype={"code": str}).dropna(subset=["ret_open"])
s["regime"] = s["list_date"].ge("2023-06-26").map({True: "현행", False: "이전"})
s["group"] = s["sector"].str.contains(SEMI, na=False).map({True: "반도체·장비", False: "기타"})
cols = ["code", "name", "list_date", "regime", "group", "sector", "underwriter", "offer",
        "inst_competition", "lockup_commit", "d1_open", "d1_close", "ret_open", "ret_high", "ret_close",
        "close_vs_open", "ret_d5", "ret_d20", "ret_d60", "ret_d120", "ret_d250"]
out = s[cols].sort_values("list_date", ascending=False)
out[[c for c in cols if c.startswith("ret_") or c == "close_vs_open"]] = out[[c for c in cols if c.startswith("ret_") or c == "close_vs_open"]].round(4)
out.to_csv(OUT / "day1.csv", index=False)

f = pd.read_csv(DATA / "minute_first15.csv", dtype={"code": str, "date": str})
f["date"] = pd.to_datetime(f["date"]).dt.strftime("%Y-%m-%d")
f["spac"] = f["name"].str.contains("스팩")
f = f[~f["spac"]]
hm = lambda v: f"{int(v):04d}"[:2] + ":" + f"{int(v):04d}"[2:]
f["high_15m_time"] = f["high_15m_time"].map(hm)
# 실제 고가 시각(KIS). 네이버만 있는 종목은 1분 체결가 기준 시각으로 대신함
f["day_high_true_time"] = f["day_high_true_time"].fillna(f["day_high_1m_time"]).map(hm)
f["day_high_1m_time"] = f["day_high_1m_time"].map(hm)
f[["code", "name", "date", "offer", "day_open", "price_0915", "high_15m", "high_15m_time", "low_15m",
   "day_high_1m", "day_high_1m_time", "day_high_true", "day_high_true_time", "day_close"]].to_csv(OUT / "first15.csv", index=False)

rows = []
for r in f.itertuples():
    m = pd.read_csv(DATA / "minute" / f"{r.code}_{r.date.replace('-', '')}.csv", dtype={"time": str})
    m = m[m["time"].str[-4:] <= "1530"]
    for t in m.itertuples():
        hm = t.time[-4:]
        rows.append(dict(code=r.code, name=r.name, time=f"{hm[:2]}:{hm[2:]}", price=t.price,
                         ret=round(t.price / r.offer - 1, 4)))
pd.DataFrame(rows).to_csv(OUT / "minute.csv", index=False)
import shutil
for n in ("day1.csv", "first15.csv", "minute.csv"):
    shutil.copy(OUT / n, DOCS / n)
print(len(out), len(f), len(rows))
