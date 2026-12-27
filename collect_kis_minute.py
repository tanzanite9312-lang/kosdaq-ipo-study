"""한국투자증권(KIS) Open API로 상장 첫날 1분 데이터 수집.

필요한 환경 변수 (값은 절대 코드나 저장소에 넣지 말 것):
  KIS_APP_KEY, KIS_APP_SECRET
  KIS_BASE (선택) 기본값 https://openapi.koreainvestment.com:9443 (실전)

사용:
  python3 collect_kis_minute.py probe 0012G0 20261218   # 한 종목·하루 조회해 원본 응답 확인
  python3 collect_kis_minute.py depth 036200            # 과거 몇 일 전까지 1분 데이터가 나오는지 탐색
  python3 collect_kis_minute.py ipo [YYYY-MM-DD]        # 그 날짜 이후 상장 종목의 첫날 1분 데이터 전부 수집

  python3 collect_kis_minute.py day1                    # 2018년 이후 전 종목 첫날 시가·고가·저가·종가 (data/kis_day1.csv)

출력: data/minute/{code}_{yyyymmdd}.csv (time, price, cum_volume, open, high, low, volume)
      data/minute_first15.csv 갱신 (collect_minute.first15 사용)
"""
import json, os, sys, time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).parent
DATA = ROOT / "data"
MIN = DATA / "minute"
MIN.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("KIS_BASE", "https://openapi.koreainvestment.com:9443")
TOKEN_CACHE = Path(os.environ.get("KIS_TOKEN_CACHE", Path.home() / ".kis_token.json"))  # 저장소 밖


def _keys():
    k, s = os.environ.get("KIS_APP_KEY"), os.environ.get("KIS_APP_SECRET")
    if not k or not s:
        sys.exit("KIS_APP_KEY / KIS_APP_SECRET 환경 변수가 없습니다.")
    return k, s


def token():
    """접근 토큰(24시간 유효). 발급은 1분에 1회 제한이 있어 파일에 캐시."""
    if TOKEN_CACHE.exists():
        c = json.loads(TOKEN_CACHE.read_text())
        if c.get("base") == BASE and c["expires"] > time.time() + 600:
            return c["token"]
    k, s = _keys()
    r = requests.post(f"{BASE}/oauth2/tokenP", json={"grant_type": "client_credentials", "appkey": k, "appsecret": s}, timeout=30)
    r.raise_for_status()
    j = r.json()
    TOKEN_CACHE.write_text(json.dumps({"base": BASE, "token": j["access_token"],
                                       "expires": time.time() + int(j.get("expires_in", 86400))}))
    TOKEN_CACHE.chmod(0o600)
    return j["access_token"]


def minute_bars(code, ymd, hhmmss="153000"):
    """주식일별분봉조회(FHKST03010230): 지정 일자·시각부터 과거 방향으로 최대 120개 1분봉."""
    k, s = _keys()
    r = requests.get(f"{BASE}/uapi/domestic-stock/v1/quotations/inquire-time-dailychartprice",
                     headers={"authorization": f"Bearer {token()}", "appkey": k, "appsecret": s,
                              "tr_id": "FHKST03010230", "custtype": "P"},
                     params={"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code,
                             "FID_INPUT_HOUR_1": hhmmss, "FID_INPUT_DATE_1": ymd,
                             "FID_PW_DATA_INCU_YN": "Y", "FID_FAKE_TICK_INCU_YN": ""}, timeout=30)
    time.sleep(0.12)  # 초당 호출 제한 대비
    r.raise_for_status()
    return r.json()


def day_minutes(code, ymd):
    """하루 정규장(09:00~15:30) 1분봉 전체. 120개씩 과거 방향으로 이어 받음."""
    rows, t = {}, "153000"
    for _ in range(6):
        j = minute_bars(code, ymd, t)
        out = [b for b in (j.get("output2") or []) if b.get("stck_bsop_date") == ymd]
        if not out:
            break
        for b in out:
            rows[b["stck_cntg_hour"]] = b
        earliest = min(b["stck_cntg_hour"] for b in out)
        if earliest <= "090000":
            break
        t = (datetime.strptime(earliest, "%H%M%S") - timedelta(minutes=1)).strftime("%H%M%S")
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame([{
        "time": ymd + h[:4], "price": int(b["stck_prpr"]), "open": int(b["stck_oprc"]),
        "high": int(b["stck_hgpr"]), "low": int(b["stck_lwpr"]), "volume": int(b["cntg_vol"]),
    } for h, b in rows.items()]).sort_values("time")
    df = df[df["time"].str[-4:].between("0900", "1530")]
    df["cum_volume"] = df["volume"].cumsum()
    return df[["time", "price", "cum_volume", "open", "high", "low", "volume"]].reset_index(drop=True)


def adj_ratio(code, ymd):
    """수정주가/원주가 비율. 분봉은 수정주가로만 나오므로 상장 당시 가격으로 되돌릴 때 사용."""
    k, s = _keys()
    close = {}
    for flag in ("0", "1"):  # 0: 수정주가, 1: 원주가
        r = requests.get(f"{BASE}/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice",
                         headers={"authorization": f"Bearer {token()}", "appkey": k, "appsecret": s,
                                  "tr_id": "FHKST03010100", "custtype": "P"},
                         params={"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code,
                                 "FID_INPUT_DATE_1": ymd, "FID_INPUT_DATE_2": ymd,
                                 "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": flag}, timeout=30)
        time.sleep(0.12)
        r.raise_for_status()
        bar = [b for b in (r.json().get("output2") or []) if b.get("stck_bsop_date") == ymd]
        if not bar:
            raise RuntimeError(f"일봉 없음: {code} {ymd}")
        close[flag] = int(bar[0]["stck_clpr"])
    return close["0"] / close["1"]


def to_raw(df, ratio):
    """수정주가 분봉 → 상장 당시 원주가·원거래량."""
    if ratio == 1:
        return df
    df = df.copy()
    for c in ("price", "open", "high", "low"):
        df[c] = (df[c] / ratio).round().astype(int)
    df["volume"] = (df["volume"] * ratio).round().astype(int)
    df["cum_volume"] = df["volume"].cumsum()
    return df


def cmd_probe(code, ymd):
    j = minute_bars(code, ymd, "091500")
    print(json.dumps({k: (v[:3] if isinstance(v, list) else v) for k, v in j.items()}, ensure_ascii=False, indent=1))
    df = day_minutes(code, ymd)
    print(len(df), "rows"); print(df.head(16).to_string())


def cmd_depth(code):
    """며칠 전까지 1분 데이터가 나오는지: 30일, 90일, 180일, 1년, 2년, 3년 전 영업일 시도."""
    for days in (30, 90, 180, 365, 540, 730, 1095, 1500, 2200, 3000):
        d = date.today() - timedelta(days=days)
        while d.weekday() >= 5:
            d -= timedelta(days=1)
        ymd = d.strftime("%Y%m%d")
        out = [b for b in (minute_bars(code, ymd, "100000").get("output2") or []) if b.get("stck_bsop_date") == ymd]
        print(f"{days:5d}일 전 {ymd}: {len(out)}개")


def cmd_day1():
    """2018년 이후 전 종목의 상장 첫날 정규장 시가·고가·저가·종가(원주가) → data/kis_day1.csv. 받은 종목은 건너뜀."""
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from collect_prices import load_universe
    f = DATA / "kis_day1.csv"
    old = pd.read_csv(f, dtype={"code": str, "date": str}) if f.exists() else pd.DataFrame(columns=["code", "date"])
    done = set(zip(old["code"], old["date"]))
    todo = [(r.code, r.list_dt.strftime("%Y%m%d"), r.name) for r in load_universe().itertuples()]
    settled = (date.today() - timedelta(days=7)).strftime("%Y%m%d")  # 최근 며칠은 일봉 종가에 시간외가 섞여 제외 (분봉 값 사용)
    todo = [t for t in todo if t[:2] not in done and t[1] <= settled]
    (k, s), tok, lock, slot = _keys(), token(), threading.Lock(), [0.0]

    def one(t):
        code, ymd, name = t
        for attempt in range(4):
            with lock:  # 전체 합쳐 초당 8회 이하
                wait = slot[0] - time.time()
                if wait > 0:
                    time.sleep(wait)
                slot[0] = time.time() + 0.125
            r = requests.get(f"{BASE}/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice",
                             headers={"authorization": f"Bearer {tok}", "appkey": k, "appsecret": s,
                                      "tr_id": "FHKST03010100", "custtype": "P"},
                             params={"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code,
                                     "FID_INPUT_DATE_1": ymd, "FID_INPUT_DATE_2": ymd,
                                     "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": "1"}, timeout=30)
            if r.ok and r.json().get("rt_cd") == "0":
                b = next((x for x in (r.json().get("output2") or []) if x.get("stck_bsop_date") == ymd), None)
                if b is None:
                    print("없음", name, ymd, file=sys.stderr)
                    return None
                return dict(code=code, date=ymd, open=int(b["stck_oprc"]), high=int(b["stck_hgpr"]),
                            low=int(b["stck_lwpr"]), close=int(b["stck_clpr"]), volume=int(b["acml_vol"]))
            time.sleep(1 + attempt)
        print("실패", name, ymd, r.status_code, file=sys.stderr)
        return None

    with ThreadPoolExecutor(4) as ex:
        new = [x for x in ex.map(one, todo) if x]
    if new:
        pd.concat([old, pd.DataFrame(new)]).sort_values(["date", "code"], ascending=[False, True]).to_csv(f, index=False)
    print(f"{len(new)}/{len(todo)} 저장", file=sys.stderr)


def cmd_ipo(since="2018-01-01"):
    from collect_minute import first15
    d = pd.read_csv(DATA / "ipo_detail.csv", dtype=str)
    d = d[d["market"].str.contains("코스닥", na=False) & ~d["name"].str.contains("스팩|기업인수목적", na=False)]
    d["ymd"] = d["list_date"].str.replace("/", "")
    d = d[(d["list_date"] >= since.replace("-", "/")) & (d["ymd"] <= date.today().strftime("%Y%m%d"))]
    summ_f = DATA / "minute_first15.csv"
    summ = pd.read_csv(summ_f, dtype=str).to_dict("records") if summ_f.exists() else []
    done = {(s["code"], s["date"]) for s in summ if s.get("source") == "KIS"}  # 네이버로 받은 종목은 KIS로 교체
    if datetime.now().strftime("%H%M") < "1540":  # 오늘 상장 종목은 장이 끝난 뒤에만
        d = d[d["ymd"] < date.today().strftime("%Y%m%d")]
    miss = 0
    for r in d.sort_values("ymd", ascending=False).itertuples():
        f = MIN / f"{r.code}_{r.ymd}.csv"
        if (r.code, r.ymd) in done and f.exists():
            continue
        df = day_minutes(r.code, r.ymd)
        if df.empty:
            miss += 1
            print("없음", r.name, r.ymd, file=sys.stderr)
            if miss >= 10:
                print("연속으로 데이터가 없어 중단 (보관 기간을 넘은 것으로 보임)", file=sys.stderr)
                break
            continue
        miss = 0
        df = to_raw(df, adj_ratio(r.code, r.ymd))
        df.to_csv(f, index=False)
        offer = float(str(r.confirmed_price or r.offer_price).replace(",", ""))
        hi = df.loc[df["high"].idxmax()]
        w15 = df[df["time"].str[-4:] <= "0915"]
        h15 = w15.loc[w15["high"].idxmax()] if len(w15) else None
        summ = [s for s in summ if (s["code"], s["date"]) != (r.code, r.ymd)]
        summ.append(dict(code=r.code, name=r.name, date=r.ymd, offer=offer, day_open=df["open"].iloc[0],
                         day_high_true=int(df["high"].max()), day_high_true_time=hi["time"][-4:],
                         day_low_true=int(df["low"].min()), source="KIS",
                         high_15m_true=None if h15 is None else int(h15["high"]),
                         high_15m_true_time=None if h15 is None else h15["time"][-4:], **first15(df[["time", "price", "cum_volume"]], offer)))
        print("저장", r.name, r.ymd, len(df), file=sys.stderr)
    pd.DataFrame(summ).to_csv(summ_f, index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    cmd, *args = sys.argv[1:] or ["help"]
    {"probe": cmd_probe, "depth": cmd_depth, "ipo": cmd_ipo, "day1": cmd_day1}.get(cmd, lambda *a: print(__doc__))(*args)
