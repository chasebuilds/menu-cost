"""Dates, quantities and money in whole cents, so no total ever carries float noise.

Money is read from text straight into integer cents (no float in between) and printed back
with two decimals. Quantities are read into exact fractions, so 0.1 kg is exactly one tenth of
a kilogram and a unit conversion never drifts. A cost computed from a quantity and a unit price
is an exact fraction of a cent until it is rounded, half up on the cent, once, where it is
reported. Dates are ISO `YYYY-MM-DD` only.
"""

from __future__ import annotations

import re
from datetime import date
from fractions import Fraction

_MONEY = re.compile(r"^(-)?\$?(\d{1,9})(?:\.(\d{1,2}))?$")
_QTY = re.compile(r"^(\d{1,9})(?:\.(\d{1,12}))?$")
_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


class ValueParseError(ValueError):
    """A cell cannot be read as the value it should be."""


def parse_cents(text: str) -> int:
    """'1,234.5' or '1234.50' or '$12' to cents. Commas between thousands are allowed."""
    s = text.strip().replace(",", "")
    m = _MONEY.match(s)
    if not m:
        raise ValueParseError(f"{text!r} is not an amount")
    sign, whole, frac = m.groups()
    cents = int(whole) * 100 + int((frac or "0").ljust(2, "0"))
    return -cents if sign and cents else cents


def parse_qty(text: str) -> Fraction:
    """'2.5' to Fraction(5, 2): a plain non-negative decimal, read exactly."""
    m = _QTY.match(text.strip())
    if not m:
        raise ValueParseError(f"{text!r} is not a quantity")
    whole, frac = m.groups()
    return Fraction(int(whole)) + (Fraction(int(frac), 10 ** len(frac)) if frac else 0)


def parse_date(text: str) -> date:
    m = _DATE.match(text.strip())
    if not m:
        raise ValueParseError(f"{text!r} is not a date in the form YYYY-MM-DD")
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError as e:
        raise ValueParseError(f"{text!r} is not a real date") from e


def round_half_up(x: Fraction | int) -> int:
    """Nearest whole number, halves away from zero, so -2.5 and 2.5 mirror each other."""
    f = Fraction(x)
    q, r = divmod(abs(f.numerator), f.denominator)
    if 2 * r >= f.denominator:
        q += 1
    return -q if f < 0 else q


def money(cents: int) -> str:
    """Cents to '$1,234.56', '-$5.00' for a negative amount, and never '-$0.00'."""
    sign = "-" if cents < 0 else ""
    c = abs(cents)
    return f"{sign}${c // 100:,}.{c % 100:02d}"


def per_unit(unit: str) -> str:
    """'a kg' after a price, but plain 'each' for a count unit ('$0.60 each', not 'a each')."""
    return "each" if unit == "each" else f"a {unit}"


def plain(cents: int) -> str:
    """Cents to '1234.56' for CSV text."""
    sign = "-" if cents < 0 else ""
    c = abs(cents)
    return f"{sign}{c // 100}.{c % 100:02d}"


def dollars(cents: int) -> float:
    """Cents to a float with exactly two decimals for JSON numbers."""
    return round(cents / 100, 2) + 0.0 if cents else 0.0


def qty(q: Fraction | int, places: int = 2) -> float:
    """A quantity rounded for display or JSON, never a negative zero."""
    v = round_half_up(Fraction(q) * 10 ** places) / 10 ** places
    return 0.0 if v == 0 else v


def qty_text(q: Fraction | int, places: int = 2) -> str:
    """A quantity as text with fixed decimals: '12.50', never '-0.00'."""
    return f"{qty(q, places):,.{places}f}"


def pct(part: float | Fraction, whole: float | Fraction, places: int = 1) -> float:
    """Percent rounded half up, 0.0 when there is nothing to divide by, never negative zero."""
    if not whole:
        return 0.0
    v = round_half_up(Fraction(part) * 100 * 10 ** places / Fraction(whole)) / 10 ** places
    return 0.0 if v == 0 else v


def num(v: float | None, places: int = 1) -> str:
    """A rounded number for display: a dash when missing, never a negative zero."""
    if v is None:
        return "-"
    r = round(v, places)
    return f"{0.0 if r == 0 else r:,.{places}f}"
