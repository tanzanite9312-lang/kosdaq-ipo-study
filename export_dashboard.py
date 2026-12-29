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
out = s[cols].sort_values(["list_date", "code"], ascending=[False, True])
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

# 내려받기용 통계 (docs/stats_*.csv). 수익률은 % 단위, utf-8-sig라 엑셀에서 바로 열림
def med(x):
    return round(x.median() * 100, 1)


def share(x):
    x = x.dropna()
    return round((x > 0).mean() * 100, 1) if len(x) else None


rel = {k: (1 + s[f"ret_{k}"]) / (1 + s["ret_open"]) - 1 for k in ("high", "close", "d5", "d20", "d60", "d120", "d250")}
t = s[["regime", "group", "ret_open", "ret_close"]].assign(year=s["list_date"].str[:4], **rel)
t["level"] = pd.cut(t["ret_open"], [-1, .5, 1.5, 9], labels=["+50% 이하", "+50~150%", "+150% 초과"])


def summary(g):
    r = {"종목 수": len(g), "시초가(공모가 대비)": med(g["ret_open"]), "첫날 종가(공모가 대비)": med(g["ret_close"]),
         "장중 고가(시초가 대비)": med(g["high"]), "첫날 종가(시초가 대비)": med(g["close"]),
         "종가가 시초가보다 높은 비율": share(g["close"])}
    for d in (5, 20, 60, 120, 250):
        r[f"{d}거래일 뒤(시초가 대비)"] = med(g[f"d{d}"])
        r[f"{d}거래일 뒤 시초가보다 높은 비율"] = share(g[f"d{d}"])
        r[f"{d}거래일 뒤 종목 수"] = int(g[f"d{d}"].notna().sum())
    return pd.Series(r, dtype=object)


for key, label, name in (("year", "상장 연도", "year"), (["regime", "group"], ["제도", "업종"], "regime"),
                         (["regime", "level"], ["제도", "시초가 수준"], "open_level")):
    x = t.groupby(key, observed=True).apply(summary, include_groups=False).reset_index()
    x.columns = (label if isinstance(label, list) else [label]) + list(x.columns[len(label) if isinstance(label, list) else 1:])
    x.to_csv(DOCS / f"stats_{name}.csv", index=False, encoding="utf-8-sig")

mm = pd.DataFrame(rows).merge(f[["code", "day_open"]], on="code")
mm["rel"] = mm["price"] / mm["day_open"] - 1
wide = mm.pivot(index="time", columns="code", values="rel").sort_index().ffill()
pd.DataFrame({"시각": wide.index, "종목 수": wide.notna().sum(axis=1), "중앙값(시초가 대비)": (wide.median(axis=1) * 100).round(1),
              "하위 25%": (wide.quantile(.25, axis=1) * 100).round(1), "상위 25%": (wide.quantile(.75, axis=1) * 100).round(1),
              "시초가보다 높은 비율": ((wide > 0).mean(axis=1) * 100).round(1)}).to_csv(DOCS / "stats_time.csv", index=False, encoding="utf-8-sig")

import shutil
for n in ("day1.csv", "first15.csv", "minute.csv"):
    shutil.copy(OUT / n, DOCS / n)
if (ROOT / "output" / "kosdaq_ipo_day1.xlsx").exists():
    shutil.copy(ROOT / "output" / "kosdaq_ipo_day1.xlsx", DOCS / "kosdaq_ipo_day1.xlsx")  # build_excel.py를 먼저 실행
print(len(out), len(f), len(rows))
