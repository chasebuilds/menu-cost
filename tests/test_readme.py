"""README claims are backed by real output: demo numbers, links, counts and the rule table."""

import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from menu_cost import demo
from menu_cost.analysis import analyze
from menu_cost.loader import FILES, REQUIRED, load_text
from menu_cost.policy import default_policy
from menu_cost.rules import RULES
from menu_cost.values import money

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
FLAT = " ".join(README.split())
POLICY = default_policy()
D = demo.generate()
AN = analyze(load_text(*D.texts()), POLICY)
T = AN.totals


def rows(text):
    return text.count("\n") - 1


def test_first_line():
    assert README.splitlines()[0] == "# menu-cost"


def test_badge_line_is_second_block():
    badge = README.split("\n\n")[1]
    assert badge.startswith("[![ci](https://github.com/chasebuilds/menu-cost/actions/"
                            "workflows/ci.yml/badge.svg)](https://github.com/chasebuilds/"
                            "menu-cost/actions)")


def test_top_section_order():
    order = ["**Who it's for:**", "**All data in this repository is synthetic.**",
             "**This is a review tool, not accounting advice.**",
             "![Overview of the menu-cost report, light theme](docs/overview-light.png)",
             "(docs/usage-dark.png)",
             "[Live example report](https://chasebuilds.github.io/menu-cost/"
             "example-report.html)", "## What it answers"]
    at = [README.index(s) for s in order]
    assert at == sorted(at)


def test_who_its_for():
    who = README.split("**Who it's for:**")[1].split("\n\n")[0].lower()
    assert "chefs" in who and "kitchen managers" in who and "restaurant owners" in who


def test_related_repos_line():
    assert "[inv-valuation](https://github.com/chasebuilds/inv-valuation)" in README
    assert "[bom-cost](https://github.com/chasebuilds/bom-cost)" in README


def test_framing():
    assert "not a conclusion about anyone" in FLAT
    assert "something to investigate: portioning, receiving or recipe accuracy" in FLAT
    assert "not accounting advice" in FLAT


def test_fictional_company_and_suppliers():
    assert "Synthetic Bistro (fictional)" in FLAT
    for name in demo.SUPPLIERS:
        assert name in FLAT
    assert f"a {len(demo.ITEMS)}-item menu bought from seven invented suppliers" in FLAT
    assert len(demo.SUPPLIERS) == 7


def test_file_rows_claim():
    raw = [rows(t) for t in D.texts()[2:]]
    assert (f"{raw[0]:,} invoice rows, {raw[1]:,} recipe rows, {raw[3]:,} sales rows, "
            f"{raw[4]:,} count rows and {raw[5]:,} waste rows; {T['data_issues']} rows have a "
            "data-quality error and leave the analysis") in FLAT
    assert (f"which keeps {T['invoice_lines']:,} invoice lines, {T['recipe_lines']:,} recipe "
            f"lines, {T['sales_rows']:,} sales rows, {T['count_rows']:,} count rows and "
            f"{T['waste_rows']:,} waste rows") in FLAT


def test_every_rule_fires_exactly_planted():
    found = Counter(i.rule for i in AN.inputs.issues) + Counter(f.rule for f in AN.findings)
    assert dict(found) == demo.PLANTED


def test_span_claim():
    assert (f"17 weekly counts on Sundays from {T['start']} to {T['end']}, so "
            f"{T['periods']} count periods, {T['ingredients']} ingredients and {T['items']} "
            "menu items") in FLAT
    assert T["count_dates"] == 17


def test_sales_claim():
    assert (f"Food sales were {money(T['food_sales'])} on {T['sold']:,} items sold (comps of "
            f"{T['comps']} items and voids of {T['voids']} items") in FLAT
    assert (f"Theoretical food cost is {T['theoretical_fc']:.1f}%" in FLAT)
    assert f"for the {T['items_costed']} items with a complete cost" in FLAT


def test_above_target_claim():
    above = [r for r in AN.plates if r["status"] == "above"]
    assert f"Which plates are above target? {len(above)} items." in FLAT
    for r in above:
        assert f"{r['item']} at {r['fc']:.1f}%" in FLAT


def test_price_change_claim():
    for c in AN.price_changes:
        assert f"{c['item']} {money(c['price'])} to {money(c['new_price'])}" in FLAT


def test_story_claim_is_the_story_text():
    assert AN.story["text"] in FLAT


def test_usage_claim():
    assert (f"Over the {T['measured_rows']} measured ingredient-periods, theoretical usage was "
            f"{money(T['counted_theoretical'])} and actual usage {money(T['counted_actual'])}, "
            f"a variance of {money(T['counted_variance'])}, of which logged waste is "
            f"{money(T['counted_waste'])} and the unexplained part "
            f"{money(T['counted_unexplained'])}") in FLAT


def test_headline_without_flagged_recipes_claim():
    assert T["held_ingredients"] == ["onions", "potatoes"]
    assert (f"Without them, over {T['clean_rows']} ingredient-periods, the variance is "
            f"{money(T['clean_variance'])}, logged waste {money(T['clean_waste'])} and the "
            f"unexplained part {money(T['clean_unexplained'])}, made of "
            f"{money(T['unexplained_over'])} over and {money(T['unexplained_under'])} under"
            ) in FLAT


def test_quiet_mozzarella_periods_claim():
    rows = [r for r in AN.usage if r["ingredient"] == demo.VARIANCE_INGREDIENT
            and r["actual"] is not None]
    quiet = sum(r["status"] != "over" for r in rows)
    assert quiet == demo.QUIET_WEEKS == 3
    assert "the three mozzarella periods near zero are planted" in FLAT


def test_typo_explanation_claim():
    s = {x["ingredient"]: x for x in AN.usage_summary}
    for ing in ("potatoes", "onions"):
        assert f"{ing} ({money(s[ing]['unexplained_cost'])})" in FLAT
        assert s[ing]["under"] == s[ing]["measured"] == 16
    mc010 = [f for f in AN.findings if f.rule == "MC010"]
    assert {f.subject for f in mc010} == {"Pork shoulder"}
    assert "1,500.00 g of potatoes" in mc010[0].text + mc010[1].text


def test_findings_claim():
    assert (f"{T['review_findings']} review findings on {T['subjects_with_findings']} recipes, "
            "items and ingredients") in FLAT


def test_planted_sentence_matches_generator():
    p = demo.PLANTED
    assert all(p[f"DQ00{n}"] == 2 for n in range(1, 6))
    for n in range(1, 11):
        rule = f"MC{n:03d}"
        assert f"`{rule}` {p[rule]}" in FLAT, rule


def test_noise_claims():
    assert demo.RETIRED_ITEM == "Summer gazpacho" and "retired on 2026-08-31" in FLAT
    assert "a dessert added on 2026-07-01" in FLAT
    assert demo.NEW_PACK[0] == "case 20 lb" and "a 20 lb case" in FLAT
    assert "waste with five reasons" in FLAT and len(demo.REASONS) == 5
    assert "up to 2.5% per ingredient" in FLAT


def _collected():
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(
        p for p in (str(ROOT / "src"), os.environ.get("PYTHONPATH")) if p)}
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p",
                        "no:cacheprovider", str(ROOT / "tests")], capture_output=True, text=True,
                       cwd=ROOT, check=False, env=env)
    m = re.search(r"(\d+) tests? collected", r.stdout)
    assert m, r.stdout[-500:]
    return int(m.group(1))


def test_test_count_line_form_and_truth():
    m = re.search(r"- (\d+) tests \(the suite collects (\d+) when this was written\), ruff "
                  r"clean\.", README)
    assert m and m.group(1) == m.group(2)
    stated = int(m.group(1))
    assert stated >= 700 and _collected() == stated


@pytest.mark.parametrize("rid", list(RULES))
def test_rule_table_matches_rules(rid):
    m = re.search(rf"\| {rid} \| (\w+) \| (.+?) \|", README)
    assert m and m.group(1) == RULES[rid].severity


def test_rule_ranges_stated():
    assert "`MC001` to `MC010`" in FLAT and "`DQ001` to `DQ005`" in FLAT


@pytest.mark.parametrize("cmd", ["demo", "check", "report", "policy", "rules"])
def test_quickstart_commands_exist(cmd):
    assert f"menu-cost {cmd}" in README


@pytest.mark.parametrize("name", [*FILES, "policy.toml", "out/report.html",
                                  "out/findings.csv"])
def test_committed_example_paths_exist(name):
    assert (ROOT / "examples" / "demo" / name).exists()


@pytest.mark.parametrize("col", sorted({c for cols in REQUIRED.values() for c in cols}))
def test_readme_input_columns_match_the_loader(col):
    section = README.split("## Input")[1].split("## Definitions")[0]
    assert col in section


@pytest.mark.parametrize("name", FILES)
def test_readme_describes_every_file(name):
    section = README.split("## Input")[1].split("## Definitions")[0]
    assert f"`{name}`" in section


@pytest.mark.parametrize("term", [
    "count unit", "yield", "unit price", "cost method", "plate cost", "food cost percent",
    "target", "food sales", "count period", "theoretical usage", "actual usage",
    "logged waste", "variance", "unexplained", "menu engineering", "price creep",
    "price to target", "story"])
def test_definitions_table_has_term(term):
    assert f"| {term} |" in README


@pytest.mark.parametrize("key,val", [("cost_method", '"latest"'), ("average_days", 28),
                                     ("variance_tolerance_pct", "5%"),
                                     ("popularity_pct", "70%"), ("story_min_rise_pct", "15%"),
                                     ("story_min_period_share", "75%"),
                                     ("story_min_periods", 4), ("price_jump_pct", "15%"),
                                     ("portion_max_each", 6)])
def test_definitions_quote_policy_defaults(key, val):
    assert f"`{key}` ({val})" in FLAT
    assert str(getattr(POLICY, key)).removesuffix(".0") == str(val).strip('"%')


def test_targets_quoted():
    t = POLICY.targets
    assert (f"starter {t['starter']:g}%, main {t['main']:g}%, dessert {t['dessert']:g}%, "
            f"drink {t['drink']:g}%") in FLAT


def test_portion_max_quoted():
    assert POLICY.portion_max["protein"][0] == 450 and "450 g of protein" in FLAT


def test_definitions_match_code_behaviour():
    assert "voids are not made" in FLAT and "rounded up to the next 25 cents" in FLAT
    assert 'shown as "-", never $0.00' in FLAT
