"""Review rules MC001 to MC010: one change to the clean kitchen, one finding."""

from dataclasses import replace

import pytest
from helpers import (
    COUNTS,
    INVOICES,
    MENU,
    POLICY,
    RECIPES,
    SALES,
    counts_of,
    inv,
    menu_row,
    replace_count,
    rline,
    run,
    sale,
    waste,
)


def only(an, rule):
    return [f for f in an.findings if f.rule == rule]


def test_clean_world_has_no_findings():
    an = run()
    assert an.findings == [] and an.inputs.issues == []


# MC001 no price
def test_mc001_ingredient_never_invoiced():
    rows = [x for x in INVOICES if x["ingredient"] != "cream"]
    an = run(invoices=rows)
    f = only(an, "MC001")
    assert len(f) == 1 and f[0].subject == "Pie" and f[0].file == "recipes.csv"
    assert "no price" in f[0].text


def test_mc001_once_per_recipe_line():
    rows = [x for x in INVOICES if x["ingredient"] != "tomato"]
    assert counts_of(invoices=rows)["MC001"] == 4


# MC002 units
def test_mc002_recipe_unit_without_bridge():
    an = run(recipes=RECIPES + [rline("Salad", "egg", "10", "g")])
    f = only(an, "MC002")
    assert len(f) == 1 and f[0].field == "unit" and "no conversion row" in f[0].text


def test_mc002_sub_recipe_unit():
    an = run(recipes=RECIPES + [rline("Salad", "sauce", "10", "g")])
    assert "sub-recipe sauce" in only(an, "MC002")[0].text


def test_mc002_invoice_pack_unit():
    an = run(invoices=INVOICES + [inv("beef", "2026-02-07", pack_unit="l", invoice="X")])
    f = only(an, "MC002")
    assert f[0].file == "invoices.csv" and f[0].dollars == 10000


def test_mc002_count_unit():
    an = run(counts=replace_count("beef", "2026-02-08", "13.5", "l"))
    assert only(an, "MC002")[0].file == "counts.csv"


def test_mc002_waste_unit():
    an = run(wastes=[waste("beef", "1", "l")])
    assert only(an, "MC002")[0].file == "waste.csv"


# MC003 cycle
def test_mc003_cycle():
    rows = RECIPES + [rline("a", "b", "1", "l", "1", "l"), rline("b", "a", "1", "l", "1", "l")]
    f = only(run(recipes=rows), "MC003")
    assert len(f) == 1 and "leads back" in f[0].text


# MC004 price jump
def test_mc004_price_jump():
    an = run(invoices=INVOICES + [inv("beef", "2026-02-07", price="120.00", invoice="X")])
    f = only(an, "MC004")
    assert len(f) == 1 and "up 20.0%" in f[0].text and f[0].dollars == 2000


@pytest.mark.parametrize("price,n", [("115.00", 0), ("115.01", 1), ("90.00", 0),
                                     ("200.00", 1)])
def test_mc004_boundary(price, n):
    rows = INVOICES + [inv("beef", "2026-02-07", price=price, invoice="X")]
    assert counts_of(invoices=rows).get("MC004", 0) == n


def test_mc004_compares_unit_prices_not_pack_prices():
    rows = INVOICES + [inv("beef", "2026-02-07", price="200.00", pack_qty="20", invoice="X")]
    assert counts_of(invoices=rows).get("MC004", 0) == 0


def test_mc004_limit_is_policy():
    rows = INVOICES + [inv("beef", "2026-02-07", price="110.00", invoice="X")]
    assert counts_of(replace(POLICY, price_jump_pct=5), invoices=rows)["MC004"] == 1


# MC005 pack unit against history
def test_mc005_pack_unit_change_from_same_supplier():
    rows = INVOICES + [inv("beef", "2026-02-07", pack_qty="22", pack_unit="lb", invoice="X")]
    f = only(run(invoices=rows), "MC005")
    assert len(f) == 1 and "in kg before (2 lines)" in f[0].text


def test_mc005_new_supplier_has_no_history():
    rows = INVOICES + [inv("beef", "2026-02-07", pack_qty="22", pack_unit="lb", invoice="X",
                           supplier="Other Supplier")]
    assert "MC005" not in counts_of(invoices=rows)


# MC006 no recipe
def test_mc006_once_per_item():
    an = run(sales=SALES + [sale("Special", "2"), sale("Special", "3", "2026-02-03")])
    f = only(an, "MC006")
    assert len(f) == 1 and "5 portions" in f[0].text and f[0].line == 5


def test_mc006_voids_do_not_count():
    assert "MC006" not in counts_of(sales=SALES + [sale("Special", "2", flag="void")])


# MC007 inactive
def test_mc007_sold_while_inactive():
    an = run(sales=SALES + [sale("Old dish", "2")])
    f = only(an, "MC007")
    assert len(f) == 1 and f[0].dollars == 1800 and "2026-01-01 to 2026-01-31" in f[0].text


def test_mc007_once_per_row():
    rows = SALES + [sale("Old dish", "2"), sale("Old dish", "1", "2026-02-03")]
    assert counts_of(sales=rows)["MC007"] == 2


def test_mc007_comp_has_no_dollars():
    f = only(run(sales=SALES + [sale("Old dish", "2", flag="comp")]), "MC007")
    assert f[0].dollars == 0


def test_mc007_before_active_from():
    menu = MENU[:4] + [menu_row("Special", "main", "20.00", "2026-03-01")]
    an = run(menu=menu, sales=SALES + [sale("Special", "1")])
    assert "from 2026-03-01" in only(an, "MC007")[0].text


# MC008 negative usage
def test_mc008_negative_usage():
    f = only(run(counts=replace_count("beef", "2026-02-08", "20")), "MC008")
    assert len(f) == 1 and f[0].line == 8 and "-5.00 kg" in f[0].text
    assert f[0].dollars == 5000


# MC009 missing count
def test_mc009_missing_count():
    counts = [c for c in COUNTS if (c["ingredient"], c["date"]) != ("beef", "2026-02-08")]
    f = only(run(counts=counts), "MC009")
    assert len(f) == 1 and f[0].line == 0 and "2026-02-08" in f[0].text


def test_mc009_not_when_unused():
    counts = [c for c in COUNTS if (c["ingredient"], c["date"]) != ("cream", "2026-02-08")]
    sales = [s for s in SALES if s["item"] != "Pie"]
    assert "MC009" not in counts_of(counts=counts, sales=sales)


# MC010 implausible portion
def test_mc010_mass_portion():
    f = only(run(recipes=RECIPES + [rline("Salad", "beef", "500", "g")]), "MC010")
    assert len(f) == 1 and "over the 450 g limit for protein" in f[0].text


def test_mc010_count_portion():
    f = only(run(recipes=RECIPES + [rline("Salad", "egg", "1", "dozen")]), "MC010")
    assert len(f) == 1 and "12.00 each" in f[0].text


def test_mc010_skips_sub_recipe_batches():
    rows = RECIPES + [rline("stock", "beef", "5", "kg", "10", "l")]
    assert "MC010" not in counts_of(recipes=rows)


@pytest.mark.parametrize("q,n", [("450", 0), ("451", 1)])
def test_mc010_boundary(q, n):
    assert counts_of(recipes=RECIPES + [rline("Salad", "beef", q, "g")]).get("MC010", 0) == n


def test_findings_are_sorted_and_review_severity():
    rows = SALES + [sale("Old dish", "2"), sale("Special", "1")]
    an = run(sales=rows)
    assert [f.rule for f in an.findings] == ["MC006", "MC007"]
    assert {f.severity for f in an.findings} == {"review"}


def test_dollars_never_negative():
    an = run(invoices=INVOICES + [inv("beef", "2026-02-07", price="200.00", invoice="X")],
             counts=replace_count("beef", "2026-02-08", "30"))
    assert all(f.dollars >= 0 for f in an.findings)
