"""최근 상장 종목의 상장 첫날 1분 단위 체결가 저장 (네이버, 약 1주일치만 제공).

사용: python3 collect_minute.py            # 목록 갱신 후 최근 10일 내 상장 종목 전부 (이미 저장된 건 건너뜀)
      python3 collect_minute.py 0012G0 20261218
출력: data/minute/{code}_{yyyymmdd}.csv  (time, price, cum_volume)
      data/minute_first15.csv            상장일 09:00~09:15 요약
"""
import ast, sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

DATA = Path(__file__).parent / "data"
MIN = DATA / "minute"
MIN.mkdir(exist_ok=True)


def fetch_minute(code, ymd):
    r = requests.get("https://api.finance.naver.com/siseJson.naver",
                     params=dict(symbol=code, requestType=1, startTime=ymd + "0900",
                                 endTime=ymd + "1600", timeframe="minute"),
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    rows = ast.literal_eval(r.text.strip().replace("null", "None"))[1:]
    df = pd.DataFrame([(x[0], x[4], x[5]) for x in rows], columns=["time", "price", "cum_volume"])
    return df.sort_values("time").reset_index(drop=True)


def first15(df, offer):
    """09:00~09:15 구간 요약.
    주의: 네이버 분봉은 각 1분의 '마지막 체결가'만 제공(분 내 고가·저가 없음).
    따라서 high_15m은 1분 단위 종가 중 최고값이며 실제 장중 고가보다 낮을 수 있음.
    시초가와 실제 장중 고가는 일봉(day_open/day_high_true)으로 보완."""
    df = df[df["time"].str[-4:] <= "1530"].reset_index(drop=True)  # 정규장만 (15:30 = 종가 단일가)
    t = df["time"].str[-4:]
    w = df[(t >= "0900") & (t <= "0915")]
    if w.empty:
        return {}
    p = w["price"]
    return dict(price_0900=p.iloc[0], high_15m=p.max(), low_15m=p.min(), price_0915=p.iloc[-1],
                high_15m_time=w.loc[p.idxmax(), "time"][-4:],
                vol_15m=w["cum_volume"].iloc[-1],
                ret_high_15m=p.max() / offer - 1 if offer else None,
                ret_0915=p.iloc[-1] / offer - 1 if offer else None,
                day_high_1m=df["price"].max(), day_high_1m_time=df.loc[df["price"].idxmax(), "time"][-4:],
                day_close=df["price"].iloc[-1], day_volume=df["cum_volume"].iloc[-1])


def main(targets):
    lst = pd.read_csv(DATA / "ipo_list_raw.csv", dtype=str)
    offer = {r.code: float(r.offer_price.replace(",", "")) for r in lst.itertuples()
             if r.offer_price.replace(",", "").isdigit()}
    names = dict(zip(lst.code, lst.name))
    summ_f = DATA / "minute_first15.csv"
    summ = pd.read_csv(summ_f, dtype=str).to_dict("records") if summ_f.exists() else []
    done = {(s["code"], s["date"]) for s in summ}
    for code, ymd in targets:
        if (code, ymd) in done and (MIN / f"{code}_{ymd}.csv").exists():
            continue  # 이미 저장됨 (네이버 보관기간이 지나면 덮어쓰면 안 됨)
        df = fetch_minute(code, ymd)
        if df.empty:
            print("no minute data", code, ymd, file=sys.stderr)
            continue
        df.to_csv(MIN / f"{code}_{ymd}.csv", index=False)
        dr = requests.get("https://api.finance.naver.com/siseJson.naver",
                          params=dict(symbol=code, requestType=1, startTime=ymd, endTime=ymd,
                                      timeframe="day"), headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        d = ast.literal_eval(dr.text.strip().replace("null", "None"))[1:]
        day = dict(day_open=d[0][1], day_high_true=d[0][2], day_low_true=d[0][3]) if d else {}
        if (code, ymd) not in done:
            summ.append(dict(code=code, name=names.get(code, ""), date=ymd, offer=offer.get(code), **day,
                             **first15(df, offer.get(code))))
        print("saved", code, names.get(code), ymd, len(df), "rows", file=sys.stderr)
    pd.DataFrame(summ).to_csv(summ_f, index=False, encoding="utf-8-sig")


def refresh_list(pages=2):
    """38 신규상장 목록 앞쪽 페이지만 다시 받아 ipo_list_raw.csv에 새 종목·갱신값 반영."""
    import collect_ipo as c
    f = DATA / "ipo_list_raw.csv"
    old = pd.read_csv(f, dtype=str)
    new = []
    for page in range(1, pages + 1):
        new += c.parse_list(c.fetch(f"{c.BASE}?o=nw&page={page}").decode("cp949", errors="replace"))
    new = pd.DataFrame(new, dtype=str)
    merged = pd.concat([new, old[~old["no"].isin(new["no"])]]).sort_values("list_date", ascending=False, kind="stable")
    merged.to_csv(f, index=False, encoding="utf-8-sig")
    print("list refreshed:", len(merged) - len(old), "new", file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        targets = [(sys.argv[1], sys.argv[2])]
    else:
        refresh_list()
        lst = pd.read_csv(DATA / "ipo_list_raw.csv", dtype=str)
        lo = (date.today() - timedelta(days=10)).strftime("%Y/%m/%d")
        hi = date.today().strftime("%Y/%m/%d")
        sel = lst[(lst.list_date >= lo) & (lst.list_date <= hi)]
        if datetime.now().strftime("%H%M") < "1540":  # 오늘 상장 종목은 장이 끝난 뒤에만
            sel = sel[sel.list_date < hi]
        targets = [(r.code, r.list_date.replace("/", "")) for r in sel.itertuples()]
    main(targets)
