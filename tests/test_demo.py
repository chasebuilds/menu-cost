"""The generator: exact planted counts on every seed, realistic noise, and the story found."""

import csv
import io
import re
from collections import Counter
from datetime import date
from functools import lru_cache

import pytest
from helpers import POLICY

from menu_cost import demo
from menu_cost.analysis import analyze
from menu_cost.loader import load_text
from menu_cost.rules import RULES

SEEDS = [demo.SEED, 1, 2, 3, 4]


@lru_cache(maxsize=8)
def analysis(seed):
    return analyze(load_text(*demo.generate(seed).texts()), POLICY)


def found(seed):
    an = analysis(seed)
    return Counter(f.rule for f in an.inputs.issues) + Counter(f.rule for f in an.findings)


def table(text):
    return list(csv.DictReader(io.StringIO(text)))


def test_planted_covers_every_rule():
    assert set(demo.PLANTED) == set(RULES)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("rule", list(RULES))
def test_rule_fires_exactly_its_planted_count(seed, rule):
    assert found(seed)[rule] == demo.PLANTED[rule]


@pytest.mark.parametrize("seed", SEEDS)
def test_nothing_else_fires(seed):
    assert dict(found(seed)) == demo.PLANTED


@pytest.mark.parametrize("seed", SEEDS)
def test_story_finds_the_price_creep(seed):
    p = analysis(seed).story["price"]
    assert p["ingredient"] == demo.STORY_INGREDIENT
    assert sorted(i["item"] for i in p["items"]) == sorted(demo.STORY_ITEMS)
    assert p["change_pct"] >= 25 and p["supplier_first"] == "Northfield Provisions"
    assert p["supplier_last"] == "Copperline Meats" and p["switched"]


@pytest.mark.parametrize("seed", SEEDS)
def test_story_items_kept_their_menu_price(seed):
    an = analysis(seed)
    menu = an.inputs.menu
    for item in demo.STORY_ITEMS:
        r = next(x for x in an.plates if x["item"] == item)
        assert r["fc_start"] <= r["target"] < r["fc"] and menu[item].price == r["price"]


@pytest.mark.parametrize("seed", SEEDS)
def test_story_finds_the_variance(seed):
    v = analysis(seed).story["variance"]
    assert v["ingredient"] == demo.VARIANCE_INGREDIENT
    assert v["measured"] >= 15 and 8 <= v["unexplained_pct"] <= 19
    assert v["over"] * 100 >= POLICY.story_min_period_share * v["measured"]
    assert v["unexplained_cost"] > 0


@pytest.mark.parametrize("seed", SEEDS)
def test_variance_ingredient_has_quiet_periods(seed):
    """A real line is not over every single week: some periods sit near the recipe."""
    rows = [r for r in analysis(seed).usage if r["ingredient"] == demo.VARIANCE_INGREDIENT
            and r["unexplained_pct"] is not None]
    assert sum(r["status"] != "over" for r in rows) >= 2
    assert min(abs(r["unexplained_pct"]) for r in rows) < POLICY.variance_tolerance_pct


@pytest.mark.parametrize("seed", SEEDS)
def test_variance_is_not_explained_by_waste(seed):
    v = analysis(seed).story["variance"]
    assert v["waste_cost"] < v["unexplained_cost"]


@pytest.mark.parametrize("seed", SEEDS)
def test_no_other_ingredient_runs_over_most_periods(seed):
    for s in analysis(seed).usage_summary:
        if s["ingredient"] != demo.VARIANCE_INGREDIENT and s["measured"]:
            assert s["over"] * 100 < POLICY.story_min_period_share * s["measured"], s


@pytest.mark.parametrize("seed", SEEDS)
def test_story_text_frames_it_to_investigate(seed):
    t = analysis(seed).story["text"]
    assert t.endswith("To investigate: portioning, receiving or recipe accuracy.")
    assert not re.search(r"the" + r"ft|ste" + r"al|sto" + r"le|fra" + r"ud", t, re.I)


@pytest.mark.parametrize("seed", SEEDS)
def test_price_creep_is_not_a_straight_line(seed):
    p = analysis(seed).story["price"]
    steps = [b - a for a, b in zip(p["series"], p["series"][1:], strict=False)]
    assert len(set(steps)) > 8 and min(steps) < max(steps) / 3


@pytest.mark.parametrize("seed", SEEDS)
def test_variance_is_not_a_constant(seed):
    rows = [r for r in analysis(seed).usage if r["ingredient"] == demo.VARIANCE_INGREDIENT
            and r["unexplained_pct"] is not None]
    assert len({r["unexplained_pct"] for r in rows}) > 8


@pytest.mark.parametrize("seed", SEEDS)
def test_other_ingredients_wobble_both_ways(seed):
    rows = [r for r in analysis(seed).usage if r["ingredient"] != demo.VARIANCE_INGREDIENT
            and r["unexplained"] is not None and r["theoretical"]]
    assert sum(r["unexplained"] > 0 for r in rows) > 50
    assert sum(r["unexplained"] < 0 for r in rows) > 50


@pytest.mark.parametrize("seed", SEEDS)
def test_switch_week_is_five_to_seven(seed):
    assert demo.generate(seed).facts["switch_week"] in (5, 6, 7)


@pytest.mark.parametrize("seed", SEEDS)
def test_one_item_above_target_besides_the_story(seed):
    above = {r["item"] for r in analysis(seed).plates if r["status"] == "above"}
    assert above - set(demo.STORY_ITEMS) == {"Grilled salmon"}


@pytest.mark.parametrize("seed", SEEDS)
def test_theoretical_food_cost_is_plausible(seed):
    assert 20 <= analysis(seed).totals["theoretical_fc"] <= 33


def test_generation_is_deterministic():
    assert demo.Gen(7).run() == demo.Gen(7).run()


def test_seeds_differ():
    assert demo.generate(1).invoices != demo.generate(2).invoices


D = demo.generate()
INV, REC, MENU, SALES = table(D.invoices), table(D.recipes), table(D.menu), table(D.sales)
COUNTS, WASTE = table(D.counts), table(D.waste)


def test_sizes():
    assert len(INV) > 1000 and len(SALES) > 2000 and len(COUNTS) > 500 and len(WASTE) > 100
    assert len(MENU) == len(demo.ITEMS) == 21
    assert len(table(D.ingredients)) == len(demo.INGREDIENTS) == 42


def test_count_dates_are_weekly_sundays():
    days = sorted({r["date"] for r in COUNTS if re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["date"])})
    assert days == [d.isoformat() for d in demo.COUNT_DATES]
    assert all(d.weekday() == 6 for d in demo.COUNT_DATES) and demo.AS_OF == date(2026, 9, 27)


def test_suppliers_are_the_fictional_ones():
    assert {r["supplier"] for r in INV if r["supplier"]} <= set(demo.SUPPLIERS)


def test_company_name():
    assert demo.COMPANY == "Synthetic Bistro (fictional)"


def test_weekends_sell_more_than_mondays():
    by = Counter()
    for r in SALES:
        try:
            d = date.fromisoformat(r["date"])
            by[d.weekday()] += int(r["quantity"])
        except ValueError:
            continue
    assert by[5] > by[0] * 1.6


def test_comps_and_voids_are_present():
    flags = Counter(r["flag"] for r in SALES)
    assert flags["comp"] > 20 and flags["void"] > 10


def test_waste_has_varied_reasons():
    assert len({r["reason"] for r in WASTE}) >= 4


def test_prices_wobble_for_steady_ingredients():
    prices = {r["price"] for r in INV if r["ingredient"] == "onions"}
    assert len(prices) > 5


def test_menu_prices_are_round_to_quarters():
    for r in MENU:
        assert int(r["price"].replace(".", "")) % 25 == 0, r


def test_retired_item_has_an_end_date():
    row = next(r for r in MENU if r["item"] == demo.RETIRED_ITEM)
    assert row["active_to"] == "2026-08-31"


def test_planted_rows_are_flagged_where_planted():
    an = analysis(demo.SEED)
    files = Counter((i.file, i.rule) for i in an.inputs.issues)
    assert files[("sales.csv", "DQ001")] == 1 and files[("waste.csv", "DQ001")] == 1
    assert files[("recipes.csv", "DQ002")] == 1 and files[("sales.csv", "DQ003")] == 2
    assert files[("counts.csv", "DQ005")] == 1


def test_never_invoiced_ingredients_give_mc001():
    subjects = {f.text.split()[0] for f in analysis(demo.SEED).findings if f.rule == "MC001"}
    assert subjects == {"saffron", "truffle"}


def test_cycle_is_the_herb_oil_pair():
    f = [f for f in analysis(demo.SEED).findings if f.rule == "MC003"]
    assert {f[0].subject} <= {"herb oil", "salsa verde"}


def test_story_ingredient_is_on_new_pack_after_switch():
    assert any(r["pack_unit"] == "lb" for r in INV if r["ingredient"] == demo.STORY_INGREDIENT)


def test_write_demo_inputs_only(tmp_path):
    files = demo.write_demo(tmp_path, inputs_only=True)
    assert sorted(p.name for p in files) == sorted(
        ["ingredients.csv", "conversions.csv", "invoices.csv", "recipes.csv", "menu.csv",
         "sales.csv", "counts.csv", "waste.csv", "policy.toml"])
    assert not (tmp_path / "out").exists()


def test_plant_error_when_too_few_candidates():
    with pytest.raises(demo.PlantError):
        demo.Gen(1).pick([], 1, "nothing")
