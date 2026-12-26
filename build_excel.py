"""수집 결과를 엑셀 한 파일로 정리: output/kosdaq_ipo_day1.xlsx"""
from pathlib import Path

import pandas as pd
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).parent
DATA, OUT = ROOT / "data", ROOT / "output"
OUT.mkdir(exist_ok=True)
SEMI = "반도체|특수 목적용 기계|전자부품"

COLS = {
    "code": "종목코드", "name": "종목명", "list_date": "상장일", "regime": "첫날 가격제한 제도",
    "sector": "업종", "underwriter": "주관사", "offer": "공모가", "offer_amount_mn": "공모금액(백만)",
    "inst_competition": "기관경쟁률", "lockup_commit": "의무보유확약(%)", "sub_competition": "청약경쟁률",
    "d1_open": "시초가", "d1_high": "장중고가", "d1_low": "장중저가", "d1_close": "종가",
    "ret_open": "시초가/공모가", "ret_high": "장중고가/공모가", "ret_low": "장중저가/공모가",
    "ret_close": "종가/공모가", "high_vs_open": "고가/시초가", "close_vs_open": "종가/시초가",
    "ret_d5": "5일후/공모가", "ret_d20": "20일후/공모가", "ret_d60": "60일후/공모가",
    "ret_d120": "120일후/공모가", "ret_d250": "250일후/공모가",
    "max_close_ret": "1년내 최고종가/공모가", "max_close_day": "최고종가 거래일(0=첫날)",
    "adj_factor": "수정계수", "nxt_era": "넥스트레이드 이후", "d1_source": "첫날 가격 출처",
}
PCT = [v for k, v in COLS.items() if k.startswith(("ret_", "high_vs", "close_vs", "max_close_ret"))]


def stats(g):
    return pd.Series({
        "종목수": len(g),
        "시초가/공모가 중앙값": g.ret_open.median(),
        "장중고가/공모가 중앙값": g.ret_high.median(),
        "종가/공모가 중앙값": g.ret_close.median(),
        "고가/시초가 중앙값": g.high_vs_open.median(),
        "종가가 시초가보다 높은 비율": (g.close_vs_open > 0).mean(),
        "종가가 공모가 밑인 비율": (g.ret_close < 0).mean(),
        "20일후/공모가 중앙값": g.ret_d20.median(),
        "120일후/공모가 중앙값": g.ret_d120.median(),
        "250일후/공모가 중앙값": g.ret_d250.median(),
    })


def fmt(ws, pct_headers):
    for i, c in enumerate(ws[1], 1):
        ws.column_dimensions[get_column_letter(i)].width = max(10, min(28, len(str(c.value)) * 2))
        if c.value in pct_headers:
            for cell in ws.iter_cols(min_col=i, max_col=i, min_row=2):
                for x in cell:
                    x.number_format = "0.0%"
    ws.freeze_panes = "C2"


def main():
    s = pd.read_csv(DATA / "day1_summary.csv", dtype={"code": str}).dropna(subset=["ret_open"])
    s = s.sort_values("list_date", ascending=False)
    semi = s[s.sector.str.contains(SEMI, na=False)]

    tbl = pd.concat({
        "코스닥 전체": s.groupby("regime").apply(stats),
        "반도체·장비·전자부품": semi.groupby("regime").apply(stats),
    }).T

    path = OUT / "kosdaq_ipo_day1.xlsx"
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        tbl.to_excel(xw, sheet_name="요약")
        s[list(COLS)].rename(columns=COLS).to_excel(xw, sheet_name="첫날_전체", index=False)
        semi[list(COLS)].rename(columns=COLS).to_excel(xw, sheet_name="첫날_반도체장비", index=False)
        mf = DATA / "minute_first15.csv"
        if mf.exists():
            pd.read_csv(mf, dtype={"code": str, "date": str}).to_excel(xw, sheet_name="15분_최근", index=False)
        pd.DataFrame({"항목": [
            "범위", "제외", "출처", "수정주가", "넥스트레이드", "제도 구분", "15분 데이터", "업종 그룹"],
            "설명": [
            "2018-01-01 ~ 코스닥 신규상장 (스팩 제외), 첫날 데이터 있는 종목",
            "스팩, 유가증권시장 종목, 첫날 시세가 없는 2건(바로팜, 인제니아테라퓨틱스)",
            "상장정보·공모가: 38커뮤니케이션 / 이후 일봉: 네이버 차트 API / 첫날 시가·고가·저가·종가: 2025-12-16 이후 상장은 한국투자증권(정규장), 그 전은 38(시초가·종가)과 네이버(고가·저가). 첫날 가격 출처 열 참고",
            "네이버 일봉은 무상증자 등 수정주가 → 수정계수로 공모가를 맞춰 수익률 계산 (반올림 오차 소수 존재)",
            "2025.3.4~2025.12.15 상장 종목은 네이버 고가·저가에 정규장 외 거래가 섞였을 수 있음",
            "2023.6.26부터 상장 첫날 가격 범위가 공모가의 60~400%로 변경 (이전: 시초가 90~200% 후 ±30%)",
            "2025년 12월 중순 이후 상장 종목. 한국투자증권 API(source=KIS)와 네이버. high_15m, day_high_1m은 각 1분 마지막 체결가 기준이라 실제 고가와 다를 수 있음 (KIS 종목의 실제 고가는 *_true 열)",
            "업종명에 '반도체', '특수 목적용 기계', '전자부품'이 들어간 종목 (1차 기준, 조정 가능)",
        ]}).to_excel(xw, sheet_name="설명", index=False)

        for name, ws in xw.sheets.items():
            if name == "요약":
                for row in ws.iter_rows(min_row=2):
                    if row[0].value != "종목수":
                        for x in row[1:]:
                            x.number_format = "0.0%"
                ws.column_dimensions["A"].width = 30
                for i in range(2, 6):
                    ws.column_dimensions[get_column_letter(i)].width = 24
            elif name.startswith("첫날"):
                fmt(ws, PCT)
            elif name == "설명":
                ws.column_dimensions["A"].width = 14
                ws.column_dimensions["B"].width = 110
            elif name == "15분_최근":
                fmt(ws, ["ret_high_15m", "ret_0915"])
    print(path)


if __name__ == "__main__":
    main()
