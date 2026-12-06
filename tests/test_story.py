"""The story finder: price creep pushing items over target, and a variance to investigate."""

from dataclasses import replace

import pytest
from helpers import INVOICES, POLICY, inv, replace_count, run

from menu_cost.story import INVESTIGATE

ONE = replace(POLICY, story_min_periods=1)
RISE = INVOICES[:6] + [inv(i["ingredient"], "2026-02-05") if i["ingredient"] != "beef" else
                       inv("beef", "2026-02-05", price="230.00", supplier="Second Supplier")
                       for i in INVOICES[6:]]
OVER = replace_count("beef", "2026-02-08", "13")


def test_no_story_in_a_clean_kitchen():
    assert run().story is None


def test_price_creep_story():
    st = run(invoices=RISE).story
    p = st["price"]
    assert p["ingredient"] == "beef" and p["change_pct"] == 130.0
    assert [i["item"] for i in p["items"]] == ["Burger"]
    assert p["items"][0]["fc_start"] == 16.7 and p["items"][0]["fc"] == 32.9
    assert "supplier changed from Test Supplier to Second Supplier on 2026-02-05" in st["text"]
    assert "With menu prices unchanged, 1 menu item that uses it moved above target" in st["text"]
    assert st["variance"] is None


def test_small_rise_is_not_a_story():
    rows = INVOICES + [inv("beef", "2026-02-07", price="110.00", invoice="X")]
    assert run(invoices=rows).story is None


def test_rise_without_a_crossing_is_not_a_story():
    rows = INVOICES + [inv("oil", "2026-02-07", price="100.00", invoice="X")]
    assert run(invoices=rows).story is None


def test_variance_story_needs_enough_periods():
    assert run(counts=OVER).story is None
    st = run(ONE, counts=OVER).story
    v = st["variance"]
    assert v["ingredient"] == "beef" and v["over"] == 1 and v["measured"] == 1
    assert v["unexplained_cost"] == 500 and st["text"].endswith(INVESTIGATE)
    assert st["text"].startswith("beef used more than its recipes account for in 1 of 1")


def test_under_usage_is_not_a_variance_story():
    assert run(ONE, counts=replace_count("beef", "2026-02-08", "14")).story is None


def test_both_stories_join_with_separately():
    st = run(ONE, invoices=RISE, counts=OVER).story
    assert st["price"] and st["variance"] and "Separately, beef used more" in st["text"]


def test_story_threshold_is_policy():
    rows = INVOICES + [inv("beef", "2026-02-07", price="230.00", invoice="X")]
    assert run(replace(POLICY, story_min_rise_pct=200), invoices=rows).story is None


@pytest.mark.parametrize("word", ["theft", "steal", "stole", "fraud", "thief", "shrink"])
def test_story_text_names_no_one(word):
    st = run(ONE, invoices=RISE, counts=OVER).story
    assert word not in st["text"].lower()


def test_investigate_line():
    assert INVESTIGATE == "To investigate: portioning, receiving or recipe accuracy."
