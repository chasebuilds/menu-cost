"""Count periods, theoretical against actual usage, waste on its own line, exact dollars."""

from datetime import date
from fractions import Fraction

import pytest
from helpers import COUNTS, SALES, count, load, replace_count, run, sale, waste

from menu_cost.usage import Period, periods, sold_by_period, summarize


def row(an, ing, k=0):
    return next(r for r in an.usage if r["ingredient"] == ing and r["period"] == k)


def test_period_is_open_at_start_and_closed_at_end():
    p = Period(date(2026, 2, 1), date(2026, 2, 8))
    assert not p.has(date(2026, 2, 1)) and p.has(date(2026, 2, 2)) and p.has(date(2026, 2, 8))
    assert not p.has(date(2026, 2, 9)) and p.label == "2026-02-01 to 2026-02-08"


def test_periods_come_from_count_dates():
    more = COUNTS + [count("beef", "13.5", "2026-02-15")]
    ps = periods(load(counts=more))
    assert [p.label for p in ps] == ["2026-02-01 to 2026-02-08", "2026-02-08 to 2026-02-15"]


def test_one_count_date_means_no_periods():
    inp = load(counts=[count("beef", "5")])
    assert periods(inp) == []


def test_voids_are_not_made_and_comps_are():
    inp = load(sales=SALES + [sale("Burger", "2", flag="void"), sale("Burger", "3", flag="comp")])
    assert sold_by_period(inp, periods(inp))[0]["Burger"] == 13


def test_sales_outside_every_period_are_dropped():
    inp = load(sales=SALES + [sale("Burger", "7", "2026-02-01"), sale("Burger", "7", "2026-02-09")])
    assert sold_by_period(inp, periods(inp))[0]["Burger"] == 10


def test_clean_world_is_all_ok_and_exact():
    an = run()
    assert {r["status"] for r in an.usage} == {"ok"}
    assert all(r["unexplained"] == 0 for r in an.usage)
    assert all(r["variance_cost"] == 0 for r in an.usage)


@pytest.mark.parametrize("ing,theo", [
    ("beef", Fraction(3, 2)), ("tomato", Fraction(625, 1000) + Fraction(1, 2) + Fraction(5, 4)),
    ("oil", Fraction(5, 100) + Fraction(1, 10)), ("flour", Fraction(1, 2)),
    ("egg", Fraction(8)), ("cream", Fraction(2, 10))])
def test_theoretical_usage(ing, theo):
    assert row(run(), ing)["theoretical"] == theo


def test_purchases_count_only_inside_the_period():
    r = row(run(), "beef")
    assert r["purchased"] == 10 and r["opening"] == 5 and r["closing"] == Fraction(27, 2)


def test_actual_is_opening_plus_purchases_less_closing():
    r = row(run(counts=replace_count("beef", "2026-02-08", "13")), "beef")
    assert r["actual"] == 2 and r["variance"] == Fraction(1, 2) and r["status"] == "over"
    assert r["unexplained_pct"] == 33.3


def test_waste_explains_variance():
    an = run(counts=replace_count("beef", "2026-02-08", "13"), wastes=[waste("beef", "0.5")])
    r = row(an, "beef")
    assert r["waste"] == Fraction(1, 2) and r["unexplained"] == 0 and r["status"] == "ok"
    assert r["waste_cost"] == 500 and r["variance_cost"] == 500 and r["unexplained_cost"] == 0


def test_waste_in_another_unit_converts():
    an = run(counts=replace_count("beef", "2026-02-08", "13"), wastes=[waste("beef", "250", "g")])
    assert row(an, "beef")["unexplained"] == Fraction(1, 4)


def test_waste_outside_the_period_is_not_counted():
    an = run(wastes=[waste("beef", "1", date="2026-02-01")])
    assert row(an, "beef")["waste"] == 0


def test_under_usage():
    r = row(run(counts=replace_count("beef", "2026-02-08", "14")), "beef")
    assert r["status"] == "under" and r["unexplained"] == Fraction(-1, 2)
    assert r["unexplained_cost"] == -500


def test_inside_tolerance_is_ok():
    r = row(run(counts=replace_count("beef", "2026-02-08", "13.45")), "beef")
    assert r["unexplained"] == Fraction(5, 100) and r["status"] == "ok"


def test_negative_actual_usage():
    r = row(run(counts=replace_count("beef", "2026-02-08", "20")), "beef")
    assert r["actual"] == Fraction(-5) and r["status"] == "negative"


def test_missing_closing_count():
    counts = [c for c in COUNTS if (c["ingredient"], c["date"]) != ("beef", "2026-02-08")]
    r = row(run(counts=counts), "beef")
    assert r["status"] == "no count" and r["actual"] is None and r["actual_cost"] is None
    assert r["theoretical_cost"] == 1500


def test_count_in_another_unit():
    r = row(run(counts=replace_count("beef", "2026-02-08", "13500", "g")), "beef")
    assert r["closing"] == Fraction(27, 2) and r["status"] == "ok"


def test_dollar_columns_add_up_exactly():
    an = run(counts=replace_count("tomato", "2026-02-08", "5.3"), wastes=[waste("tomato", "0.1")])
    r = row(an, "tomato")
    assert r["variance_cost"] == r["actual_cost"] - r["theoretical_cost"]
    assert r["unexplained_cost"] == r["variance_cost"] - r["waste_cost"]


def test_uncounted_ingredient_has_no_rows():
    counts = [c for c in COUNTS if c["ingredient"] != "cream"]
    assert all(r["ingredient"] != "cream" for r in run(counts=counts).usage)


def test_summary_sorts_by_unexplained_dollars():
    counts = replace_count("beef", "2026-02-08", "13")
    an = run(counts=counts)
    assert an.usage_summary[0]["ingredient"] == "beef"
    assert an.usage_summary[0]["over"] == 1 and an.usage_summary[0]["measured"] == 1


def test_summary_skips_unmeasured_periods():
    rows = [{"ingredient": "x", "unit": "kg", "actual": None, "status": "no count"}]
    s = summarize(rows)[0]
    assert s["periods"] == 1 and s["measured"] == 0 and s["unexplained_pct"] is None


def test_close_line_points_at_the_closing_count():
    an = run()
    assert row(an, "beef")["close_line"] == 8


def test_price_on_the_period_end_prices_every_column():
    r = row(run(), "beef")
    assert r["theoretical_cost"] == 1500 and r["actual_cost"] == 1500 and r["priced"]
