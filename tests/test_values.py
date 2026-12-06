"""Money in cents, exact quantities, dates and percents: half up, never negative zero."""

from datetime import date
from fractions import Fraction

import pytest

from menu_cost.values import (
    ValueParseError,
    dollars,
    money,
    num,
    parse_cents,
    parse_date,
    parse_qty,
    pct,
    plain,
    qty,
    qty_text,
    round_half_up,
)


@pytest.mark.parametrize("text,cents", [
    ("0", 0), ("0.00", 0), ("1", 100), ("1.5", 150), ("1.05", 105), ("12.34", 1234),
    ("1,234.56", 123456), ("$75.00", 7500), ("  42.10 ", 4210), ("-5.00", -500),
    ("-0.00", 0), ("999999999.99", 99999999999), ("0.1", 10), ("0.01", 1), ("1000", 100000),
    ("-$3.20", -320)])
def test_parse_cents(text, cents):
    assert parse_cents(text) == cents


@pytest.mark.parametrize("text", ["", "abc", "1.234", "1O5.00", "1..2", "1.2.3", "$", "--1",
                                  "1e3", "nan", "inf", "12,34.5x", ".5"])
def test_parse_cents_rejects(text):
    with pytest.raises(ValueParseError):
        parse_cents(text)


def test_parse_cents_never_goes_through_float():
    assert parse_cents("0.29") == 29 and parse_cents("1.15") == 115 and parse_cents("4.35") == 435


@pytest.mark.parametrize("text,value", [
    ("0", Fraction(0)), ("1", Fraction(1)), ("0.1", Fraction(1, 10)), ("2.5", Fraction(5, 2)),
    ("453.59237", Fraction(45359237, 100000)), (" 12 ", Fraction(12)),
    ("0.125", Fraction(1, 8)), ("14.78676478125", Fraction(1478676478125, 10 ** 11))])
def test_parse_qty_is_exact(text, value):
    assert parse_qty(text) == value


@pytest.mark.parametrize("text", ["", "-1", "1,5", "4,5", "two", "1e3", ".5", "1.", "1/2",
                                  "0.1234567890123", "nan"])
def test_parse_qty_rejects(text):
    with pytest.raises(ValueParseError):
        parse_qty(text)


def test_tenths_add_up_exactly():
    assert sum((parse_qty("0.1") for _ in range(10)), Fraction(0)) == 1


@pytest.mark.parametrize("x,out", [
    (Fraction(5, 2), 3), (Fraction(-5, 2), -3), (Fraction(3, 2), 2), (Fraction(7, 3), 2),
    (Fraction(-7, 3), -2), (Fraction(0), 0), (10, 10), (Fraction(1, 2), 1),
    (Fraction(-1, 2), -1), (Fraction(49, 100), 0)])
def test_round_half_up(x, out):
    assert round_half_up(x) == out


@pytest.mark.parametrize("cents,text", [
    (0, "$0.00"), (1, "$0.01"), (100, "$1.00"), (123456, "$1,234.56"), (-500, "-$5.00"),
    (-1, "-$0.01"), (100000000, "$1,000,000.00"), (99, "$0.99")])
def test_money(cents, text):
    assert money(cents) == text


@pytest.mark.parametrize("cents,text", [(0, "0.00"), (5, "0.05"), (-1250, "-12.50"),
                                        (123456, "1234.56")])
def test_plain(cents, text):
    assert plain(cents) == text


@pytest.mark.parametrize("cents,value", [(0, 0.0), (1, 0.01), (-150, -1.5), (123456, 1234.56),
                                         (10, 0.1), (29, 0.29)])
def test_dollars_are_exact_two_decimals(cents, value):
    assert dollars(cents) == value and repr(dollars(cents)) == repr(value)


def test_dollars_never_negative_zero():
    assert str(dollars(0)) == "0.0"


@pytest.mark.parametrize("q,places,out", [
    (Fraction(1, 3), 2, 0.33), (Fraction(2, 3), 2, 0.67), (Fraction(-1, 1000), 2, 0.0),
    (Fraction(5, 1000), 2, 0.01), (Fraction(1234567, 1000), 1, 1234.6), (3, 2, 3.0)])
def test_qty(q, places, out):
    v = qty(q, places)
    assert v == out and str(v) != "-0.0"


@pytest.mark.parametrize("q,out", [(Fraction(-1, 1000), "0.00"), (Fraction(25, 2), "12.50"),
                                   (Fraction(123456, 100), "1,234.56")])
def test_qty_text(q, out):
    assert qty_text(q) == out


@pytest.mark.parametrize("text,d", [("2026-01-31", date(2026, 1, 31)),
                                    ("2024-02-29", date(2024, 2, 29)),
                                    (" 2026-10-01 ", date(2026, 10, 1))])
def test_parse_date(text, d):
    assert parse_date(text) == d


@pytest.mark.parametrize("text", ["2026-02-30", "2026-13-01", "2026/03/01", "03/01/2026",
                                  "2026-3-1", "", "2026-00-10", "2025-02-29", "20260301",
                                  "2026-03-01T00:00", "2026-06-31", "07/14/2026"])
def test_parse_date_rejects(text):
    with pytest.raises(ValueParseError):
        parse_date(text)


@pytest.mark.parametrize("part,whole,out", [(1, 3, 33.3), (2, 3, 66.7), (0, 0, 0.0),
                                            (5, 0, 0.0), (-0.0001, 1, 0.0), (1, 1, 100.0),
                                            (1, 8, 12.5), (Fraction(1, 3), 1, 33.3),
                                            (-1, 8, -12.5)])
def test_pct(part, whole, out):
    v = pct(part, whole)
    assert v == out and str(v) != "-0.0"


def test_pct_rounds_half_up():
    assert pct(1, 16) == 6.3 and pct(3, 16) == 18.8


@pytest.mark.parametrize("v,places,out", [(None, 1, "-"), (-0.04, 1, "0.0"),
                                          (1234.56, 1, "1,234.6"), (2.0, 2, "2.00"),
                                          (-1.25, 1, "-1.2")])
def test_num_never_negative_zero(v, places, out):
    assert num(v, places) == out
