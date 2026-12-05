"""Мелкие помощники: деньги, время, телефоны."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .config import settings

NBSP = "\u00a0"


def tz() -> ZoneInfo:
    return ZoneInfo(settings.shop_timezone)


def rub(kop: int | None, with_sign: bool = True) -> str:
    """4490_00 -> '4 490 ₽', 449050 -> '4 490,50 ₽'."""
    kop = int(kop or 0)
    sign = "−" if kop < 0 else ""
    kop = abs(kop)
    r, k = divmod(kop, 100)
    s = f"{r:,}".replace(",", NBSP)
    if k:
        s += f",{k:02d}"
    return f"{sign}{s}{NBSP}₽" if with_sign else f"{sign}{s}"


def to_kop(value) -> int:
    """'4 490,50' / 4490.5 / '4490' -> копейки."""
    if value is None or value == "":
        return 0
    if isinstance(value, (int, float)):
        return int(round(float(value) * 100))
    s = str(value).replace(NBSP, "").replace(" ", "").replace("₽", "").replace(",", ".")
    return int(round(float(s) * 100))


def now_local() -> datetime:
    return datetime.now(tz())


def utc_to_local(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc).astimezone(tz())


def local_to_utc_naive(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz())
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def iso(dt: datetime | None) -> str | None:
    """Время для API: ISO с часовым поясом UTC."""
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc).isoformat()


RU_MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
             "сентября", "октября", "ноября", "декабря"]
RU_WD = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


def human_date(d: str | date) -> str:
    if isinstance(d, str):
        if not d:
            return ""
        d = date.fromisoformat(d)
    today = now_local().date()
    if d == today:
        return "сегодня"
    if d == today + timedelta(days=1):
        return "завтра"
    return f"{d.day} {RU_MONTHS[d.month - 1]}, {RU_WD[d.weekday()]}"


def normalize_phone(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 11 and digits[0] in "78":
        digits = "7" + digits[1:]
    elif len(digits) == 10 and digits[0] == "9":
        digits = "7" + digits
    else:
        return None
    return f"+7 {digits[1:4]} {digits[4:7]}-{digits[7:9]}-{digits[9:11]}"


def plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(n) % 100
    if 11 <= n <= 19:
        return many
    n %= 10
    if n == 1:
        return one
    if 2 <= n <= 4:
        return few
    return many
