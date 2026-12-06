"""Headline usage dollars leave out ingredients whose recipe line has an open finding."""

from helpers import COUNTS, RECIPES, inv, rline, run

from menu_cost import values
from menu_cost.html_report import to_html
from menu_cost.reports import to_json, to_text

# The burger's beef line keyed as 1500 g instead of 150 g: MC010, and beef looks "under".
TYPO = [rline("Burger", "beef", "1500", "g"), *RECIPES[1:]]


def test_clean_world_holds_nothing_back():
    t = run().totals
    assert t["held_ingredients"] == [] and t["held_unexplained"] == 0
    for k in ("theoretical", "actual", "waste", "variance", "unexplained"):
        assert t[f"clean_{k}"] == t[f"counted_{k}"]


def test_recipe_typo_ingredient_is_left_out_of_the_headline():
    an = run(recipes=TYPO)
    t = an.totals
    assert any(f.rule == "MC010" for f in an.findings)
    assert t["held_ingredients"] == ["beef"]
    assert t["counted_unexplained"] < 0 and t["clean_unexplained"] == 0
    assert t["held_unexplained"] + t["clean_unexplained"] == t["counted_unexplained"]
    assert t["clean_rows"] == t["measured_rows"] - 1


def test_over_and_under_are_shown_apart():
    t = run(recipes=TYPO).totals
    assert t["unexplained_over"] >= 0 >= t["unexplained_under"]
    assert t["unexplained_over"] + t["unexplained_under"] == t["clean_unexplained"]


def test_uncounted_ingredient_on_a_flagged_line_is_not_listed():
    counts = [c for c in COUNTS if c["ingredient"] != "beef"]
    t = run(recipes=TYPO, counts=counts).totals
    assert t["held_ingredients"] == [] and t["clean_unexplained"] == t["counted_unexplained"]


def test_reports_say_what_was_left_out():
    an = run(recipes=TYPO)
    text, html = to_text(an), to_html(an)
    assert "Left out: beef (unexplained -$" in text
    assert "Left out: beef (unexplained -$" in html and "Recipe finding" in html
    assert '"held_ingredients": [\n      "beef"\n    ]' in to_json(an)


def test_overview_unexplained_tile_uses_the_clean_figure():
    an = run(recipes=TYPO)
    html = to_html(an)
    tile = html.split('<div class="k">Unexplained</div>')[1].split("</div>")[0]
    assert tile == '<div class="v">$0.00'


def test_per_unit_reads_for_count_units():
    assert values.per_unit("kg") == "a kg" and values.per_unit("each") == "each"


def test_price_jump_text_for_an_each_ingredient():
    an = run(invoices=[inv("egg", "2026-02-01"), inv("egg", "2026-02-05", price="80.00")])
    f = next(f for f in an.findings if f.rule == "MC004")
    assert " each, up " in f.text and "a each" not in f.text
