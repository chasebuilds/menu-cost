"""Plate cost and food cost percent, categories, menu engineering, price creep, price changes."""

from dataclasses import replace
from datetime import date

import pytest
from helpers import (
    INVOICES,
    MENU,
    POLICY,
    RECIPES,
    SALES,
    count,
    inv,
    load,
    menu_row,
    rline,
    run,
    sale,
)

from menu_cost.measures import QUADRANTS, engineering, window


def plate(an, item):
    return next(r for r in an.plates if r["item"] == item)


def test_window_is_first_to_last_count_date():
    assert window(load()) == (date(2026, 2, 1), date(2026, 2, 8))


def test_window_without_two_counts_uses_sales_days():
    inp = load(counts=[count("beef", "5")])
    assert window(inp) == (date(2026, 2, 1), date(2026, 2, 2))


@pytest.mark.parametrize("item,cost,fc,status", [
    ("Burger", 200, 16.7, "within"), ("Salad", 120, 15.0, "within"), ("Pie", 98, 16.3, "within"),
    ("Special", 0, None, "incomplete")])
def test_plate_rows(item, cost, fc, status):
    r = plate(run(), item)
    assert (r["cost"], r["fc"], r["status"]) == (cost, fc, status)


def test_food_sales_are_sold_times_price_without_comps_or_voids():
    an = run(sales=SALES + [sale("Burger", "2", flag="comp"), sale("Burger", "3", flag="void")])
    r = plate(an, "Burger")
    assert r["sold"] == 10 and r["comps"] == 2 and r["voids"] == 3
    assert r["revenue"] == 12000 and r["comp_value"] == 2400 and r["cost_sold"] == 2000
    assert an.totals["food_sales"] == 12000 + 4000 + 2400


def test_sales_outside_window_are_left_out():
    an = run(sales=SALES + [sale("Burger", "5", "2026-02-09")])
    assert plate(an, "Burger")["sold"] == 10


def test_margin_is_price_less_cost():
    assert plate(run(), "Burger")["margin"] == 1000


def test_above_target():
    an = run(menu=[menu_row("Burger", price="6.00")] + MENU[1:])
    r = plate(an, "Burger")
    assert r["fc"] == 33.3 and r["status"] == "above"


def test_no_target_for_unknown_category():
    an = run(menu=[menu_row("Burger", "brunch")] + MENU[1:])
    r = plate(an, "Burger")
    assert r["status"] == "no target" and r["target"] is None


def test_categories_leave_out_incomplete_items():
    an = run(sales=SALES + [sale("Special", "1")])
    main = next(c for c in an.categories if c["category"] == "main")
    assert main["revenue"] == 14000 and main["revenue_costed"] == 12000
    assert main["incomplete"] == 1 and main["fc"] == 16.7


def test_categories_follow_policy_order():
    assert [c["category"] for c in run().categories] == ["starter", "main", "dessert"]


def test_theoretical_food_cost_total():
    an = run()
    # (2000 + 600 + 392) / (12000 + 4000 + 2400)
    assert an.totals["cost_sold"] == 2992 and an.totals["theoretical_fc"] == 16.3


def test_engineering_quadrants():
    rows = [{"item": n, "category": "main", "complete": True, "sold": s, "margin": m}
            for n, s, m in [("A", 50, 1000), ("B", 40, 500), ("C", 5, 1500), ("D", 5, 100)]]
    got = {r["item"]: r["quadrant"] for r in engineering(rows, POLICY)}
    assert got == {"A": "Star", "B": "Plowhorse", "C": "Puzzle", "D": "Dog"}


def test_engineering_uses_sold_weighted_average_margin():
    rows = [{"item": "A", "category": "main", "complete": True, "sold": 90, "margin": 1000},
            {"item": "B", "category": "main", "complete": True, "sold": 10, "margin": 2000}]
    eng = engineering(rows, POLICY)
    assert eng[0]["avg_margin"] == 1100 and eng[0]["mix_pct"] == 90.0
    assert eng[0]["threshold_pct"] == 35.0 and eng[1]["popular"] is False


def test_engineering_seventy_percent_boundary():
    rows = [{"item": n, "category": "main", "complete": True, "sold": s, "margin": 1}
            for n, s in [("A", 35), ("B", 65)]]
    eng = {r["item"]: r["popular"] for r in engineering(rows, POLICY)}
    assert eng == {"A": True, "B": True}
    rows[0]["sold"] = 34
    rows[1]["sold"] = 66
    assert not {r["item"]: r["popular"] for r in engineering(rows, POLICY)}["A"]


def test_engineering_skips_unsold_and_incomplete():
    rows = [{"item": "A", "category": "main", "complete": False, "sold": 5, "margin": 1},
            {"item": "B", "category": "main", "complete": True, "sold": 0, "margin": 1}]
    assert engineering(rows, POLICY) == []


def test_engineering_is_per_category():
    eng = run().engineering
    assert {r["category"] for r in eng} == {"main", "starter", "dessert"}
    assert all(r["quadrant"] in QUADRANTS.values() for r in eng)


def test_creep_series_and_supplier_switch():
    rows = INVOICES + [inv("beef", "2026-02-07", price="130.00", supplier="New Supplier",
                           invoice="X")]
    an = run(invoices=rows)
    c = next(x for x in an.creep if x["ingredient"] == "beef")
    assert c["series"] == [1000, 1300] and c["change_pct"] == 30.0
    assert c["switched"] == "2026-02-07" and c["supplier_last"] == "New Supplier"
    assert an.creep[0]["ingredient"] == "beef"


def test_creep_flat_prices():
    c = next(x for x in run().creep if x["ingredient"] == "oil")
    assert c["change_pct"] == 0.0 and c["switched"] == "" and c["lines"] == 2


def test_item_trend_per_count_date():
    rows = INVOICES + [inv("beef", "2026-02-07", price="200.00", invoice="X")]
    assert run(invoices=rows).trend["Burger"] == [16.7, 29.2]


def test_trend_skips_items_without_recipe():
    assert "Special" not in run().trend


def test_period_food_cost():
    p = run().periods
    assert len(p) == 1 and p[0]["revenue"] == 18400 and p[0]["cost"] == 2992 and p[0]["fc"] == 16.3


def test_price_change_rounds_up_to_25_cents():
    an = run(menu=[menu_row("Burger", price="6.00")] + MENU[1:])
    ch = an.price_changes
    # 200 / 0.32 = 625 cents exactly
    assert ch[0]["new_price"] == 625 and ch[0]["per_plate"] == 25 and ch[0]["added"] == 250
    assert ch[0]["new_fc"] == 32.0


def test_price_change_rounds_a_fraction_up():
    an = run(menu=[menu_row("Burger", price="5.50")] + MENU[1:],
             recipes=RECIPES + [rline("Burger", "oil", "1", "ml")])
    ch = an.price_changes[0]
    assert ch["new_price"] % 25 == 0 and ch["new_fc"] <= 32.0


def test_no_price_changes_when_all_within():
    assert run().price_changes == []


def test_targets_are_policy():
    an = run(policy=replace(POLICY, targets={**POLICY.targets, "main": 10.0}))
    assert plate(an, "Burger")["status"] == "above"
