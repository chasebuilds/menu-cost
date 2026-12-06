"""The committed examples are exactly what the generator writes, byte for byte."""

import csv
import json
import re
from pathlib import Path

import pytest

from menu_cost import demo
from menu_cost.cli import main
from menu_cost.loader import FILES

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "demo"
COMMITTED = sorted(p.relative_to(EX).as_posix() for p in EX.rglob("*") if p.is_file())
JSON = json.loads((EX / "out" / "report.json").read_text(encoding="utf-8"))


def test_expected_files_are_committed():
    assert COMMITTED == sorted([*FILES, "policy.toml", "out/findings.csv", "out/report.html",
                                "out/report.json", "out/report.txt"])


@pytest.fixture(scope="module")
def fresh(tmp_path_factory):
    d = tmp_path_factory.mktemp("fresh") / "demo"
    assert main(["demo", str(d)]) == 0
    return d


@pytest.mark.parametrize("name", COMMITTED)
def test_committed_file_matches_regenerated_bytes(fresh, name):
    assert (EX / name).read_bytes() == (fresh / name).read_bytes()


@pytest.mark.parametrize("name", COMMITTED)
def test_no_carriage_returns_in_committed_files(name):
    assert b"\r" not in (EX / name).read_bytes()


@pytest.mark.parametrize("name", COMMITTED)
def test_committed_files_end_with_newline(name):
    assert (EX / name).read_bytes().endswith(b"\n")


def test_docs_report_is_byte_identical_to_the_demo_report():
    assert (ROOT / "docs" / "example-report.html").read_bytes() == \
        (EX / "out" / "report.html").read_bytes()


def test_report_json_matches_planted():
    for rule, n in demo.PLANTED.items():
        assert JSON["rules"][rule]["count"] == n
    assert JSON["tool"] == "menu-cost" and "synthetic" in JSON["note"].lower()
    assert JSON["story"]["price"]["ingredient"] == demo.STORY_INGREDIENT
    assert JSON["story"]["variance"]["ingredient"] == demo.VARIANCE_INGREDIENT


def _floats(v):
    if isinstance(v, dict):
        for x in v.values():
            yield from _floats(x)
    elif isinstance(v, list):
        for x in v:
            yield from _floats(x)
    elif isinstance(v, float):
        yield v


def test_json_numbers_have_no_float_noise():
    n = 0
    for v in _floats(JSON):
        n += 1
        assert round(v, 2) == v and len(repr(v).split(".")[-1]) <= 2, v
    assert n > 1000


def test_json_money_is_dollars_that_add_up():
    t = JSON["totals"]
    assert round(t["counted_actual"] - t["counted_theoretical"], 2) == t["counted_variance"]
    assert round(t["counted_variance"] - t["counted_waste"], 2) == t["counted_unexplained"]
    assert t["food_sales"] > 100000


def test_json_usage_rows_add_up():
    for r in JSON["usage"]:
        if r["actual_cost"] is not None:
            assert round(r["actual_cost"] - r["theoretical_cost"], 2) == r["variance_cost"]
            assert round(r["variance_cost"] - r["waste_cost"], 2) == r["unexplained_cost"]


def test_json_plates_have_no_cost_without_a_recipe():
    special = next(r for r in JSON["plates"] if r["item"] == "Chef's daily special")
    assert special["fc"] is None and special["status"] == "incomplete"


NEG_ZERO = re.compile(r"-\$?0(\.0+)?(?![\d.])")


@pytest.mark.parametrize("name", ["out/report.json", "out/report.txt", "out/report.html",
                                  "out/findings.csv"])
def test_no_negative_zero_anywhere(name):
    m = NEG_ZERO.search((EX / name).read_text(encoding="utf-8"))
    assert not m, m.group(0) if m else ""


def test_negative_zero_regex_works():
    assert NEG_ZERO.search("x -0.0 y") and NEG_ZERO.search("-$0.00,") and NEG_ZERO.search("-0%")
    assert not NEG_ZERO.search("-0.05 -$0.01 -10 2026-04-01 rgba(0,0,0,.4)")


def test_findings_csv_lists_every_finding():
    with (EX / "out" / "findings.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == sum(demo.PLANTED.values())
    assert {r["rule"] for r in rows} == set(demo.PLANTED)
    assert list(rows[0]) == ["file", "line", "rule", "severity", "subject", "field", "dollars",
                             "text"]


def test_policy_example_is_the_built_in_policy():
    from menu_cost.policy import POLICY_TOML

    assert (EX / "policy.toml").read_text(encoding="utf-8") == POLICY_TOML


def test_check_on_committed_files(capsys):
    assert main(["check", str(EX), "--policy", str(EX / "policy.toml")]) == 1
    assert capsys.readouterr().out == (EX / "out" / "findings.csv").read_text(encoding="utf-8")


def test_text_report_on_committed_files(capsys):
    assert main(["report", str(EX)]) == 0
    assert capsys.readouterr().out == (EX / "out" / "report.txt").read_text(encoding="utf-8")


def test_text_report_has_the_story_and_the_note():
    text = " ".join((EX / "out" / "report.txt").read_text(encoding="utf-8").split())
    assert "To investigate: portioning, receiving or recipe accuracy." in text
    assert "not accounting advice" in text and "Synthetic Bistro (fictional)" in text


def test_gitattributes_forces_lf():
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "* text=auto eol=lf" in attrs and "*.png binary" in attrs
