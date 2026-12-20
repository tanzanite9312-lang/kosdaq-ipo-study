"""38커뮤니케이션 신규상장 목록 + 상세정보 수집 (2018-01-01 이후).

출력:
  data/ipo_list_raw.csv     목록 페이지 원자료 (전 시장)
  data/ipo_detail.csv       상세 페이지 파싱 결과
"""
import csv, re, ssl, sys, time, html
from pathlib import Path

import subprocess

BASE = "https://www.38.co.kr/html/fund/index.htm"
START = "2018/01/01"
DATA = Path(__file__).parent / "data"
DATA.mkdir(exist_ok=True)
CACHE = DATA / "cache_38"
CACHE.mkdir(exist_ok=True)


def fetch(url):
    # 38.co.kr 서버가 오래된 DH 키를 써서 OpenSSL 기본 보안수준에서 거부됨 (인증서 검증은 유지)
    r = subprocess.run(["curl", "-sf", "-m", "30", "--ciphers", "DEFAULT@SECLEVEL=0",
                        "-A", "Mozilla/5.0", url], capture_output=True)
    if r.returncode:
        raise RuntimeError(f"curl exit {r.returncode}")
    return r.stdout


def get(url, cache_name):
    f = CACHE / cache_name
    if f.exists():
        return f.read_text(encoding="utf-8")
    for i in range(4):
        try:
            txt = fetch(url).decode("cp949", errors="replace")
            f.write_text(txt, encoding="utf-8")
            time.sleep(0.7)
            return txt
        except Exception as e:  # noqa
            print("retry", url, e, file=sys.stderr)
            time.sleep(2 * (i + 1))
    raise RuntimeError(url)


def clean(s):
    s = re.sub(r"<[^>]*>", " ", s)
    s = html.unescape(s).replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip()


ROW = re.compile(r"<tr bgColor=\"#(?:FFFFFF|F8F8F8)\">(.*?)</tr>", re.S | re.I)


def parse_list(txt):
    rows = []
    for m in ROW.finditer(txt):
        body = m.group(1)
        no = re.search(r"o=v&amp;no=(\d+)", body)
        code = re.search(r"code=([0-9A-Z]{6})", body)
        tds = [clean(t) for t in re.findall(r"<td[^>]*>(.*?)</td>", body, re.S)]
        if not no or len(tds) < 9 or not re.match(r"\d{4}/\d{2}/\d{2}", tds[1]):
            continue
        rows.append(dict(no=no.group(1), code=code.group(1) if code else "", name=tds[0],
                         list_date=tds[1], offer_price=tds[4], open_price=tds[6],
                         open_vs_offer=tds[7], day1_close=tds[8]))
    return rows


def collect_list():
    out, page = [], 1
    while True:
        txt = get(f"{BASE}?o=nw&page={page}", f"list_{page}.html")
        rows = parse_list(txt)
        if not rows:
            break
        out += rows
        print(f"page {page}: {rows[0]['list_date']} ~ {rows[-1]['list_date']}", file=sys.stderr)
        if rows[-1]["list_date"] < START:
            break
        page += 1
    out = [r for r in out if r["list_date"] >= START]
    with open(DATA / "ipo_list_raw.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader(); w.writerows(out)
    return out


FIELDS = {
    "market": "시장구분", "sector": "업종", "company_type": "기업구분", "underwriter": "주간사",
    "hope_price": "희망공모가액", "confirmed_price": "확정공모가", "offer_shares": "총공모주식수",
    "offer_amount_mn": "공모금액", "sub_competition": "청약경쟁률", "inst_competition": "기관경쟁률",
    "lockup_commit": "의무보유확약", "revenue_mn": "매출액", "net_income_mn": "순이익",
    "listing_date": "상장일",
}


def parse_detail(txt):
    t = clean(txt)
    d = {k: "" for k in FIELDS}
    for k, pat in [("market", r"시장구분 (.+?) 종목코드"), ("sector", r"업종 (.+?) 대표자"),
                   ("company_type", r"기업구분 (.+?) 본점소재지"),
                   ("listing_date", r"신규상장일 (\d{4}\.\d{2}\.\d{2})")]:
        m = re.search(pat, t)
        d[k] = m.group(1).strip() if m else ""
    d["inst_competition"] = (re.search(r"기관경쟁률 ([\d,.]+):1", t) or [None, ""])[1]
    d["lockup_commit"] = (re.search(r"의무보유확약 ([\d.]+)%", t) or [None, ""])[1]
    d["sub_competition"] = (re.search(r"청약경쟁률 ([\d,.]+):1", t) or [None, ""])[1]
    d["confirmed_price"] = (re.search(r"확정공모가 ([\d,]+) 원", t) or [None, ""])[1]
    d["offer_amount_mn"] = (re.search(r"공모금액 ([\d,]+) \(백만원\)", t) or [None, ""])[1]
    d["revenue_mn"] = (re.search(r"매출액 (-?[\d,]+) \(백만원\)", t) or [None, ""])[1]
    d["net_income_mn"] = (re.search(r"순이익 (-?[\d,]+) \(백만원\)", t) or [None, ""])[1]
    d["offer_shares"] = (re.search(r"총공모주식수 ([\d,]+) 주", t) or [None, ""])[1]
    d["hope_price"] = (re.search(r"희망공모가액 ([\d,]+ ~ [\d,]+) 원", t) or [None, ""])[1]
    d["underwriter"] = (re.search(r"주간사 (.+?) 주식수:", t) or [None, ""])[1].strip()
    return d


def collect_detail(rows):
    out = []
    for i, r in enumerate(rows):
        txt = get(f"{BASE}?o=v&no={r['no']}&l=", f"detail_{r['no']}.html")
        d = {**r, **parse_detail(txt)}
        out.append(d)
        if i % 50 == 0:
            print(f"detail {i}/{len(rows)} {r['name']} {d['market']}", file=sys.stderr)
    with open(DATA / "ipo_detail.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader(); w.writerows(out)
    return out


if __name__ == "__main__":
    rows = collect_list()
    print(len(rows), "listings since", START, file=sys.stderr)
    collect_detail(rows)
