"""한국 시간 기준 현재 시각. 클라우드(UTC)에서도 장 마감 판단이 맞도록 모든 스크립트가 이 함수를 씀."""
from datetime import datetime, timedelta, timezone


def now():
    return datetime.now(timezone(timedelta(hours=9))).replace(tzinfo=None)


def today():
    return now().date()
