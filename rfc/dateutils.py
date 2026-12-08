"""Date parsing, formatting and the schedule arithmetic the RFC engine relies on.

Every rule here is taken from the sample fee schedule for card holder C001:
the next due date always lands on the billing-cycle day inside the card's
anniversary month, in the first such month that falls after the charge date.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

DISPLAY = "%B %-d, %Y"  # not portable on Windows; format_date() does it manually

# Month-first before day-first: a sheet exported from Excel on this machine
# writes 03/05/2025 for 5 March, so an ambiguous pair is read that way. A pair
# that can only be day-first (30/11/2026) still parses, further down the list.
_INPUT_FORMATS = (
    "%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y",
    "%d %B %Y", "%d %b %Y", "%d-%B-%Y", "%d-%b-%Y",
    "%Y-%m-%d", "%Y/%m/%d",
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M",    # a date cell read out of Excel
    "%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y",
    "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
)

# Excel keeps dates as days since 1899-12-30. Bounds that cover 1954 to 2119
# and cannot be confused with a billing day or a fee amount.
_EXCEL_EPOCH = date(1899, 12, 30)
_EXCEL_MIN, _EXCEL_MAX = 20000, 80000

_MONTHS = ("January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December")


def parse_date(value) -> date | None:
    """Parse the many shapes a date arrives in. Returns None for blanks."""
    if value is None:
        return None
    from datetime import datetime
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text or text.lower() in {"nan", "nat", "none", "-"}:
        return None
    text = re.sub(r"\s+", " ", text)
    for fmt in _INPUT_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue

    # A date cell that came through as Excel's own day count.
    serial = text[:-2] if text.endswith(".0") else text
    if serial.isdigit() and _EXCEL_MIN <= int(serial) <= _EXCEL_MAX:
        return _EXCEL_EPOCH + timedelta(days=int(serial))

    # Last resort: let pandas try, if it is available. Only for something that
    # actually looks like a date - a bare number is a quantity, not a day.
    if not re.search(r"[A-Za-z]|[/.-]", text):
        return None
    try:
        import pandas as pd
        parsed = pd.to_datetime(text, errors="coerce", dayfirst=False)
        if parsed is not None and not pd.isna(parsed):
            return parsed.date()
    except Exception:
        pass
    return None


def format_date(value) -> str:
    """Render a date the way the fee schedule writes it: 'March 5, 2026'."""
    d = parse_date(value)
    if d is None:
        return ""
    return f"{_MONTHS[d.month - 1]} {d.day}, {d.year}"


def month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def clamp_day(year: int, month: int, day: int) -> date:
    """A billing day of 31 in a 30-day month lands on the last day of it."""
    return date(year, month, min(int(day), calendar.monthrange(year, month)[1]))


def add_years(d: date, n: int) -> date:
    """Same day, n years on. 29 February lands on the 28th in a common year."""
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return d.replace(year=d.year + n, day=28)


def next_due_date(charge_date: date, anniversary_month: int, billing_day: int) -> date:
    """First billing-cycle day in the anniversary month that is after charge_date."""
    for year in (charge_date.year, charge_date.year + 1, charge_date.year + 2):
        candidate = clamp_day(year, anniversary_month, billing_day)
        if candidate > charge_date:
            return candidate
    raise ValueError("could not derive a next due date")


def due_after_activation(anniversary: date, activation: date,
                         billing_day: int) -> date:
    """The next due date once a card is activated.

    The billing-cycle day of the anniversary month, in the anniversary year
    that follows the activation - because the anniversary year the activation
    falls in is the year the charge on activation has just bought.

    Taking the next occurrence of the billing day instead would cut that first
    year short wherever the billing day falls later in the month than the
    activation: a card on a 1 March anniversary, activated 1 March with a
    billing cycle day of 10, would fall due again nine days later instead of
    on 10 March the following year.
    """
    step = 1
    while step <= 60:
        boundary = add_years(anniversary, step)
        if boundary > activation:
            return clamp_day(boundary.year, anniversary.month, billing_day)
        step += 1
    raise ValueError("could not derive a due date after activation")


def resume_on(activation: date, billing_day: int) -> date:
    """The billing-cycle day of the month a card is activated in.

    A card that was off and has come back does not pay on the day the card
    holder switches it on: the fee that was held falls on the billing-cycle day
    of that month. Activated on 1 June with a billing cycle day of 5, the fee
    is taken on 5 June. Where that day has already gone by when the card is
    activated, it is the next month's.
    """
    candidate = clamp_day(activation.year, activation.month, billing_day)
    if candidate >= activation:
        return candidate
    year = activation.year + 1 if activation.month == 12 else activation.year
    month = 1 if activation.month == 12 else activation.month + 1
    return clamp_day(year, month, billing_day)


def billing_on_or_after(anniversary: date, billing_day: int) -> date:
    """The billing-cycle day of the anniversary month, never before the anniversary.

    A card whose anniversary becomes 2 January with a billing cycle day of 5
    first falls due on 5 January the same year. Where the billing day has
    already gone by when the anniversary lands - the 1st, say, against an
    anniversary of the 2nd - the first charge is the same day a year on.
    """
    candidate = clamp_day(anniversary.year, anniversary.month, billing_day)
    if candidate >= anniversary:
        return candidate
    return clamp_day(anniversary.year + 1, anniversary.month, billing_day)


def months_inclusive(start: date, end: date) -> int:
    """Calendar months from one date's month through another's, inclusive.

    January 2029 through March 2029 is three months, which is how an unused
    annual fee is counted back when a card holder moves product mid-year.
    """
    if end < start:
        return 0
    return (end.year - start.year) * 12 + (end.month - start.month) + 1


def expiry_for(created: date, validity_years: int) -> date:
    """When a card created on this date expires.

    The card runs for its validity in years and then to the end of that month:
    a plastic created 5 November 2026 with six years of validity expires on
    30 November 2032. The day of creation never shortens the last month.
    """
    return month_end(created.year + int(validity_years), created.month)


def coverage_primary(charge_date: date, next_due: date) -> tuple[date, date]:
    """'Due date to Expiry-1': charge date through the day before the next due date."""
    return charge_date, next_due - timedelta(days=1)


def coverage_upcoming(next_due: date, anniversary_month: int,
                      billing_day: int) -> tuple[date, date]:
    """What the charge standing at next_due will cover.

    'Due Date to Onwards' always reads forward from the due date in the row:
    that date through the day before the one after it. On a schedule row the
    due date is the next one, so once a charge advances the schedule the span
    advances with it.
    """
    following = next_due_date(next_due, anniversary_month, billing_day)
    return next_due, following - timedelta(days=1)


def format_range(span: tuple[date, date] | None) -> str:
    if not span:
        return ""
    return f"{format_date(span[0])} to {format_date(span[1])}"
