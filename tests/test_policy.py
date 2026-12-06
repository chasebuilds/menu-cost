"""The policy file: every threshold is a local example, checked on load."""

from fractions import Fraction

import pytest

from menu_cost.policy import (
    METHODS,
    POLICY_TOML,
    PolicyError,
    default_policy,
    load_policy,
    load_policy_text,
    parse_policy,
)


def test_default_policy_values():
    p = default_policy()
    assert p.cost_method == "latest" and p.average_days == 28 and p.price_jump_pct == 15
    assert p.variance_tolerance_pct == 5 and p.popularity_pct == 70
    assert p.portion_max_each == 6 and p.story_min_periods == 4
    assert p.targets == {"starter": 28, "main": 32, "dessert": 26, "drink": 22}
    assert p.portion_max["protein"] == (Fraction(450), "g")
    assert p.portion_max["beverage"] == (Fraction(500), "ml")


def test_policy_text_says_example_and_not_advice():
    flat = " ".join(POLICY_TOML.replace("#", " ").split())
    assert "LOCAL POLICY EXAMPLES" in flat and "not accounting advice" in flat
    assert "Synthetic Bistro (fictional)" in POLICY_TOML


def test_target_lookup():
    p = default_policy()
    assert p.target("main") == 32 and p.target("brunch") is None


def test_empty_file_gives_defaults():
    p = load_policy_text("")
    assert p.cost_method == "latest" and p.targets["main"] == 32


def test_methods():
    assert METHODS == ("latest", "weighted_average")
    assert load_policy_text('[policy]\ncost_method = "weighted_average"\n').cost_method == (
        "weighted_average")


@pytest.mark.parametrize("text,msg", [
    ('[policy]\ncost_method = "fifo"\n', "cost_method"),
    ("[policy]\nprice_jump_pct = 0\n", "price_jump_pct"),
    ("[policy]\nprice_jump_pct = -5\n", "price_jump_pct"),
    ('[policy]\nprice_jump_pct = "15"\n', "price_jump_pct"),
    ("[policy]\nprice_jump_pct = true\n", "price_jump_pct"),
    ("[policy]\nvariance_tolerance_pct = 101\n", "variance_tolerance_pct"),
    ("[policy]\npopularity_pct = 0\n", "popularity_pct"),
    ("[policy]\naverage_days = 0\n", "average_days"),
    ("[policy]\naverage_days = 2.5\n", "average_days"),
    ("[policy]\nportion_max_each = 0\n", "portion_max_each"),
    ("[policy]\nstory_min_periods = 0\n", "story_min_periods"),
    ("[policy]\nstory_min_period_share = 0\n", "story_min_period_share"),
    ("[policy]\nstory_min_rise_pct = 0\n", "story_min_rise_pct"),
    ("[targets]\nmain = 0\n", "targets.main"),
    ("[targets]\nmain = 120\n", "targets.main"),
    ('[targets]\nmain = "x"\n', "targets.main"),
    ('[portion_max]\nprotein = "450"\n', "portion_max.protein"),
    ('[portion_max]\nprotein = "450 kg"\n', "g or ml"),
    ('[portion_max]\nprotein = "abc g"\n', "portion_max.protein"),
    ('[portion_max]\nprotein = "0 g"\n', "more than zero"),
    ("[portion_max]\nprotein = 450\n", "portion_max.protein"),
    ('[portion_max]\nfish = "1 g"\n', "unknown categories"),
    ("policy = 3\n", "must be a table"),
    ("[policy\n", "not valid TOML")])
def test_bad_policy(text, msg):
    with pytest.raises(PolicyError, match=msg):
        load_policy_text(text)


def test_empty_targets_table():
    with pytest.raises(PolicyError, match="at least one"):
        parse_policy({"targets": {}})


def test_load_policy_none_is_default():
    assert load_policy(None) == default_policy()


def test_load_policy_file(tmp_path):
    f = tmp_path / "p.toml"
    f.write_text("[targets]\nmain = 30\n", encoding="utf-8")
    assert load_policy(f).targets == {"main": 30}


def test_load_policy_missing(tmp_path):
    with pytest.raises(PolicyError, match="cannot read"):
        load_policy(tmp_path / "none.toml")


def test_policy_is_frozen():
    with pytest.raises(AttributeError):
        default_policy().cost_method = "x"  # type: ignore[misc]
