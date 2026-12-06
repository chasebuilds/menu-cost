"""Prices from invoices by cost method, the recipe graph, yield, sub-recipes and plate cost."""

from dataclasses import replace
from datetime import date
from fractions import Fraction

import pytest
from helpers import INVOICES, POLICY, RECIPES, inv, load, rline

from menu_cost.costing import PriceBook, Recipes, plate_cost

AVG = replace(POLICY, cost_method="weighted_average")
D = date(2026, 2, 8)


def book(invoices=None, policy=POLICY, **kw):
    inp = load(invoices=invoices, **kw)
    return inp, PriceBook(inp, policy), Recipes(inp)


def test_unit_price_is_exact_cents_per_count_unit():
    _, b, _ = book()
    assert b.price("beef", D) == 1000 and b.price("tomato", D) == 400
    assert b.price("egg", D) == 30  # 15 dozen for $54.00
    assert b.price("flour", D) == 100


def test_pound_pack_converts_to_the_count_unit():
    _, b, _ = book(INVOICES + [inv("beef", "2026-02-07", pack_qty="20", pack_unit="lb",
                                   price="90.70", invoice="X")])
    assert b.price("beef", D) == Fraction(9070, 1) / (Fraction(20) * Fraction(45359237, 10 ** 8))


def test_latest_takes_the_most_recent_line_on_or_before_the_date():
    rows = INVOICES + [inv("beef", "2026-02-07", price="120.00", invoice="X")]
    _, b, _ = book(rows)
    assert b.price("beef", date(2026, 2, 6)) == 1000
    assert b.price("beef", date(2026, 2, 7)) == 1200
    assert b.price("beef", date(2026, 1, 31)) is None


def test_weighted_average_weights_by_quantity():
    rows = INVOICES + [inv("beef", "2026-02-07", price="240.00", packs="1", pack_qty="20",
                           invoice="X")]
    _, b, _ = book(rows, AVG)
    # 10 kg at $100, 10 kg at $100, 20 kg at $240: $440 over 40 kg
    assert b.price("beef", D) == 1100


def test_weighted_average_window_drops_old_lines():
    rows = INVOICES + [inv("beef", "2026-03-20", price="200.00", invoice="X")]
    _, b, _ = book(rows, AVG)
    assert b.price("beef", date(2026, 3, 20)) == 2000
    assert b.price("beef", date(2026, 3, 19)) == 1000  # nothing recent: the latest line


def test_price_or_first_uses_the_first_known_price():
    rows = [inv("beef", "2026-02-05", price="80.00")] + INVOICES[1:]
    _, b, _ = book(rows)
    assert b.price("beef", date(2026, 2, 1)) is None
    assert b.price_or_first("beef", date(2026, 2, 1)) == 800


def test_unconvertible_pack_has_no_price():
    rows = [r for r in INVOICES if r["ingredient"] != "beef"] + [
        inv("beef", "2026-02-05", pack_unit="l", pack_qty="5")]
    inp, b, _ = book(rows)
    assert b.price("beef", D) is None
    line = next(x for x in inp.invoices if x.ingredient == "beef")
    assert line.qty is None and line.unit_cost is None


def test_line_total_is_packs_times_price():
    inp, _, _ = book(INVOICES + [inv("oil", "2026-02-07", packs="3", invoice="X")])
    assert next(x for x in inp.invoices if x.invoice == "X").total == 15000


def test_yield_raises_what_is_bought():
    _, _, r = book()
    ex = r.expand("Salad")
    assert ex.usage["tomato"] == Fraction(1, 4)  # 200 g edible at 80% yield is 250 g
    assert ex.usage["oil"] == Fraction(2, 100)


def test_sub_recipe_takes_its_share_of_one_batch():
    _, _, r = book()
    ex = r.expand("Burger")
    # 50 g tomato direct (62.5 g bought) + 5% of a sauce batch with 800 g (1 kg bought)
    assert ex.usage["tomato"] == Fraction(625, 10000) + Fraction(5, 100)
    assert ex.usage["oil"] == Fraction(5, 1000)
    assert ex.usage["beef"] == Fraction(15, 100)


def test_nested_sub_recipes_roll_up():
    rows = RECIPES + [rline("glaze", "sauce", "0.5", "l", "2", "l"),
                      rline("glaze", "oil", "1", "l", "2", "l"),
                      rline("Special", "glaze", "100", "ml")]
    _, b, r = book(recipes=rows)
    ex = r.expand("Special")
    # 0.1 l of a 2 l glaze batch: 5% of 0.5 l sauce (2.5% of a sauce batch) and 5% of 1 l oil
    assert ex.usage["oil"] == Fraction(5, 100) + Fraction(25, 1000) * Fraction(1, 10)
    assert ex.usage["tomato"] == Fraction(25, 1000)
    assert plate_cost(r, b, "Special", D).complete


def test_plate_cost_rounds_once_half_up():
    _, b, r = book()
    assert plate_cost(r, b, "Burger", D).cents == 200
    assert plate_cost(r, b, "Salad", D).cents == 120
    assert plate_cost(r, b, "Pie", D).cents == 98  # 12.5 + 60 + 25


def test_cup_of_flour_uses_its_bridge():
    _, _, r = book()
    assert r.expand("Pie").usage["flour"] == Fraction(1, 8)


def test_no_recipe_is_incomplete():
    _, b, r = book()
    pc = plate_cost(r, b, "Special", D)
    assert not pc.complete and pc.missing == ["no recipe"] and pc.cents == 0


def test_unpriced_ingredient_makes_cost_incomplete():
    rows = [x for x in INVOICES if x["ingredient"] != "cream"]
    _, b, r = book(rows)
    pc = plate_cost(r, b, "Pie", D)
    assert not pc.complete and "no price for cream" in pc.missing and pc.cents == 73


def test_unconvertible_line_is_skipped_and_named():
    rows = RECIPES + [rline("Salad", "egg", "10", "g")]
    _, b, r = book(recipes=rows)
    pc = plate_cost(r, b, "Salad", D)
    assert not pc.complete and pc.cents == 120 and pc.missing[0].startswith("MC002 line")


def test_cycle_is_found_once_and_breaks_the_cost():
    rows = RECIPES + [rline("a", "b", "1", "l", "1", "l"), rline("b", "a", "1", "l", "1", "l"),
                      rline("a", "oil", "1", "l", "1", "l"), rline("Special", "a", "1", "l")]
    _, b, r = book(recipes=rows)
    assert [(x.recipe, x.component) for x in r.back_edges] == [("b", "a")]
    pc = plate_cost(r, b, "Special", D)
    assert not pc.complete and any(m.startswith("MC003") for m in pc.missing)


def test_self_reference_is_a_cycle():
    rows = RECIPES + [rline("loop", "loop", "1", "l", "1", "l")]
    _, _, r = book(recipes=rows)
    assert len(r.back_edges) == 1


def test_three_way_cycle_has_one_back_edge():
    rows = RECIPES + [rline("a", "b", "1", "l", "1", "l"), rline("b", "c", "1", "l", "1", "l"),
                      rline("c", "a", "1", "l", "1", "l")]
    _, _, r = book(recipes=rows)
    assert len(r.back_edges) == 1


def test_first_known_flag_changes_only_missing_early_prices():
    _, b, r = book()
    early = date(2026, 1, 15)
    assert not plate_cost(r, b, "Burger", early).complete
    assert plate_cost(r, b, "Burger", early, first_known=True).cents == 200


@pytest.mark.parametrize("item,cents", [("Burger", 200), ("Salad", 120), ("Pie", 98),
                                        ("Old dish", 50)])
def test_every_fixture_item_cost(item, cents):
    _, b, r = book()
    assert plate_cost(r, b, item, D).cents == cents


def test_has_and_batch():
    _, _, r = book()
    assert r.has("sauce") and not r.has("Special") and r.batch["sauce"] == (1, "l")
