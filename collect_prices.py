"""코스닥 신규상장(스팩 제외) 종목의 상장일 이후 일봉 수집 (네이버 차트 API).

입력: data/ipo_detail.csv
출력: data/daily/{code}.csv   상장일 ~ 상장일+400일 일봉
      data/day1_summary.csv   상장 첫날 지표 (공모가 대비)
"""
import csv, ast, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

DATA = Path(__file__).parent / "data"
DAILY = DATA / "daily"
DAILY.mkdir(exist_ok=True)
URL = "https://api.finance.naver.com/siseJson.naver"
PRICE_LIMIT_CHANGE = "2023-06-26"  # 상장일 가격제한폭 60~400% 제도 시행일


def num(s):
    s = str(s).replace(",", "").replace("%", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def fetch_daily(code, start, end):
    """캐시가 상장 후 400일을 다 채웠으면 그대로, 아니면 전 기간을 다시 받음 (수정주가 기준이 섞이지 않게)."""
    f = DAILY / f"{code}.csv"
    now = datetime.now()
    today = (now if now.hour >= 16 else now - timedelta(days=1)).strftime("%Y%m%d")  # 장중 미완성 일봉 제외
    end = min(end, today)
    old = pd.read_csv(f, dtype={"date": str}) if f.exists() else None
    if old is not None and len(old) and old["date"].iloc[-1] >= end:
        return old
    if old is not None and len(old) and (now - datetime.strptime(start, "%Y%m%d")).days > 430:
        return old
    r = requests.get(URL, params=dict(symbol=code, requestType=1, startTime=start,
                                      endTime=end, timeframe="day"),
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    rows = ast.literal_eval(r.text.strip().replace("null", "None"))
    df = pd.DataFrame(rows[1:], columns=["date", "open", "high", "low", "close", "volume", "foreign_pct"])
    if old is not None and len(df) < len(old):
        return old  # 상장폐지 등으로 응답이 줄면 기존 자료 유지
    df.to_csv(f, index=False)
    time.sleep(0.3)
    return df


def load_universe():
    df = pd.read_csv(DATA / "ipo_detail.csv", dtype=str)
    df = df[df["market"].str.contains("코스닥", na=False)]
    df = df[~df["name"].str.contains("스팩|기업인수목적", na=False)]
    df["list_dt"] = pd.to_datetime(df["list_date"], format="%Y/%m/%d")
    df = df[df["list_dt"] <= pd.Timestamp.today().normalize()]
    df["offer"] = df["confirmed_price"].map(num).fillna(df["offer_price"].map(num))
    return df


def load_kis_day1():
    """KIS의 첫날 정규장 시가·고가·저가·종가 (상장 당시 원주가). 1분 데이터가 있으면 그 값, 없으면 일봉(kis_day1.csv)."""
    out, cols = {}, ["code", "date", "open", "high", "low", "close"]
    f, m = DATA / "kis_day1.csv", DATA / "minute_first15.csv"
    if f.exists():
        out.update({(r.code, r.date): r for r in pd.read_csv(f, dtype={"code": str, "date": str})[cols].itertuples()})
    if m.exists():
        d = pd.read_csv(m, dtype={"code": str, "date": str})
        if "source" in d:
            d = d[d["source"] == "KIS"].rename(columns={"day_open": "open", "day_high_true": "high",
                                                       "day_low_true": "low", "day_close": "close"})
            out.update({(r.code, r.date): r for r in d[cols].itertuples()})
    return out


def main():
    uni = load_universe()
    kis = load_kis_day1()

    def load(r):
        s = r.list_dt.strftime("%Y%m%d")
        try:
            return fetch_daily(r.code, s, (r.list_dt + timedelta(days=400)).strftime("%Y%m%d"))
        except Exception as e:  # noqa
            f = DAILY / f"{r.code}.csv"
            print("fail", r.code, r.name, e, "(기존 자료 사용)" if f.exists() else "", file=sys.stderr)
            return pd.read_csv(f, dtype={"date": str}) if f.exists() else pd.DataFrame()

    with ThreadPoolExecutor(4) as ex:
        daily = list(ex.map(load, uni.itertuples()))
    out = []
    for i, r in enumerate(uni.itertuples()):
        start = r.list_dt.strftime("%Y%m%d")
        px = daily[i]
        rec = dict(code=r.code, name=r.name, list_date=r.list_dt.date().isoformat(),
                   sector=r.sector, underwriter=r.underwriter, offer=r.offer,
                   inst_competition=num(r.inst_competition), lockup_commit=num(r.lockup_commit),
                   sub_competition=num(r.sub_competition), offer_amount_mn=num(r.offer_amount_mn),
                   regime="2023.6.26 이후(60~400%)" if r.list_dt >= pd.Timestamp(PRICE_LIMIT_CHANGE)
                   else "이전(90~200% 시초가+30%)",
                   n_days=len(px))
        if len(px) and r.offer and str(px.iloc[0]["date"]) == start:
            d1 = px.iloc[0]
            # 네이버 일봉은 수정주가 → 38의 실제 시초가와의 비율로 수정계수 산출.
            # 수정 공모가(o)를 기준으로 모든 수익률을 계산하면 이후 날짜까지 일관됨.
            # KIS 값이 있으면 38보다 우선: 38 시초가 오류·시간외 종가 혼입 방지
            k = kis.get((r.code, start))
            open38, close38 = (k.open, k.close) if k else (num(r.open_price), num(r.day1_close))
            adj = d1.open / open38 if open38 else 1.0
            o = r.offer * adj
            # KIS가 없으면 첫날 시초가·종가는 38 값(미수정), 고가·저가는 네이버/수정계수
            # (2025.3 넥스트레이드 출범 이후 네이버 일봉엔 정규장 외 거래가 섞일 수 있음 → nxt_era 표시)
            op = open38 or d1.open / adj
            cl = close38 or d1.close / adj
            hi, lo = (k.high, k.low) if k else (d1.high / adj, d1.low / adj)
            rec.update(adj_factor=round(adj, 6), offer_adj=o,
                       nxt_era=r.list_dt >= pd.Timestamp("2025-03-04"),
                       d1_open=op, d1_high=round(hi), d1_low=round(lo), d1_close=cl,
                       d1_source="KIS" if k else "38+네이버",
                       d1_volume=d1.volume,
                       ret_open=op / r.offer - 1, ret_high=hi / r.offer - 1,
                       ret_low=lo / r.offer - 1, ret_close=cl / r.offer - 1,
                       high_vs_open=hi / op - 1, close_vs_open=cl / op - 1)
            for n in (5, 20, 60, 120, 250):
                if len(px) > n:
                    rec[f"ret_d{n}"] = px.iloc[n]["close"] / o - 1
            # 상장 후 1년 내 최고가(종가 기준)와 도달 거래일
            c = px["close"].reset_index(drop=True).astype(float)
            if k:
                c.iloc[0] = cl * adj
            rec.update(max_close_ret=c.max() / o - 1, max_close_day=int(c.idxmax()))
        out.append(rec)
        if i % 100 == 0:
            print(f"{i}/{len(uni)} {r.name}", file=sys.stderr)
    # 실행 환경(Windows/Linux)에 따라 끝자리가 달라지지 않게 반올림
    pd.DataFrame(out).round(8).to_csv(DATA / "day1_summary.csv", index=False, encoding="utf-8-sig")
    print(len(out), "stocks", file=sys.stderr)


if __name__ == "__main__":
    main()
