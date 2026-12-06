"""The HTML report: tabs by query string, themes, accessible tables and charts, no assets."""

import re
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path

import pytest
from helpers import run

from menu_cost.demo import PLANTED
from menu_cost.html_report import TABS, hbar, lines, scatter, to_html

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "examples" / "demo" / "out" / "report.html").read_text(encoding="utf-8")
TAB_IDS = [k for k, _ in TABS]
VOID = ("meta", "line", "rect", "circle", "path", "br", "input")


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.svgs, self.ths, self.sections = [], [], [], []
        self.ok = True

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "svg":
            self.svgs.append((list(self.stack), a))
        if tag == "th":
            self.ths.append(a)
        if tag == "section":
            self.sections.append(a)
        if tag not in VOID:
            self.stack.append((tag, a.get("class", "")))

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        while self.stack:
            t, _ = self.stack.pop()
            if t == tag:
                return
        self.ok = False


@lru_cache(maxsize=1)
def parsed():
    p = Tags()
    p.feed(HTML)
    return p


def test_doctype_and_title():
    assert HTML.startswith("<!doctype html>") and "<title>menu-cost report</title>" in HTML


def test_tabs():
    assert TAB_IDS == ["overview", "costs", "menu", "prices", "usage", "findings", "data"]


@pytest.mark.parametrize("tab", TAB_IDS)
def test_every_tab_has_a_section_and_a_query_link(tab):
    assert f'<section id="{tab}"' in HTML and f'href="?tab={tab}"' in HTML


def test_only_overview_is_shown_by_default():
    secs = {s["id"]: s for s in parsed().sections}
    assert "hidden" not in secs["overview"] and all("hidden" in secs[t] for t in TAB_IDS[1:])


def test_tabs_use_query_string_not_hash():
    assert "location.hash" not in HTML and "URLSearchParams" in HTML and "p.get('tab')" in HTML


def test_theme_query_and_toggle():
    assert "p.get('theme')" in HTML and 'id="theme"' in HTML
    assert ":root[data-theme=dark]" in HTML and "prefers-color-scheme:dark" in HTML


def test_every_th_has_scope_col():
    assert len(parsed().ths) > 50 and all(t.get("scope") == "col" for t in parsed().ths)


def test_every_svg_sits_in_its_own_horizontal_scroller():
    svgs = parsed().svgs
    assert len(svgs) >= 20
    for stack, attrs in svgs:
        assert stack[-1] == ("div", "chart"), stack[-1]
        assert attrs.get("role") == "img" and attrs.get("aria-label")
    assert ".chart{overflow-x:auto}.chart svg{display:block;min-width:640px" in HTML


def test_one_svg_per_scroller():
    assert HTML.count('<div class="chart">') == HTML.count("<svg")


def test_html_is_well_nested():
    assert parsed().ok


def test_no_external_assets():
    assert not re.search(r"""(src|href)=["']https?://""", HTML)
    assert "@import" not in HTML and "<link" not in HTML and "<script src" not in HTML


def test_body_has_background():
    assert "html{background:var(--bg)" in HTML


def test_numbers_print_beside_bars():
    n = 0
    for m in re.finditer(r'<rect class="bar[^"]*"[^>]*><title>([^<]*)</title></rect><text[^>]*>'
                         r"([^<]+)</text>", HTML):
        n += 1
        assert m.group(2).strip() and m.group(2) in m.group(1)
    assert n == HTML.count('<rect class="bar') > 20


def test_lines_use_shapes_and_styles_not_only_colour():
    assert "<circle" in HTML and 'class="ln l1 dash"' in HTML and '<rect class="mk1"' in HTML
    assert 'class="ln l2 dot"' in HTML


def test_menu_engineering_labels_quadrants_in_text():
    for q in ("Star", "Plowhorse", "Puzzle", "Dog"):
        assert f"({q})</text>" in HTML
    assert "70% rule" in HTML and "average margin" in HTML


def test_story_callout():
    assert "<b>Story found.</b>" in HTML and "To investigate: portioning, receiving or recipe" \
        " accuracy." in HTML
    assert "ground beef" in HTML and "mozzarella" in HTML


def test_tile_note_explains_overlapping_counts():
    assert "never added together" in HTML and "different counts that overlap" in HTML


def test_footer_note():
    text = " ".join(HTML.split())
    assert "not accounting advice" in text and "Synthetic Bistro (fictional)" in text


def test_findings_filter_and_rows():
    assert 'id="rfilter"' in HTML and 'id="findtable"' in HTML
    review = sum(n for r, n in PLANTED.items() if r.startswith("MC"))
    assert len(re.findall(r'<tr data-rule="MC\d{3}"', HTML)) == review


def test_data_quality_rows_are_listed_with_file_and_line():
    dq = sum(n for r, n in PLANTED.items() if r.startswith("DQ"))
    rows = re.findall(r'<td class="">\w+\.csv</td><td class="">\d+</td><td class="">DQ\d{3}</td>',
                      HTML)
    assert len(rows) == dq


def test_usage_and_category_filters():
    assert 'id="ifilter"' in HTML and 'id="cfilter"' in HTML
    assert 'class="ipanel' in HTML and 'class="cpanel' in HTML


def test_no_em_dash_in_report():
    assert chr(0x2014) not in HTML


def test_hbar_empty_and_values():
    assert "Nothing to show" in hbar([], "x")
    assert "Nothing to show" in hbar([("a", 0, 0, "0")], "x")
    out = hbar([("a", 2, 0, "two"), ("b", 1, 1, "one")], "x")
    assert ">two</text>" in out and ">one</text>" in out and 'aria-label="x"' in out


def test_lines_chart():
    assert "Nothing to show" in lines([], [], "x")
    out = lines(["06-07", "06-14"], [("One", [30.0, 31.0]), ("Two", [20.0, 25.0])], "l")
    assert "One 31.0%" in out and "Two 25.0%" in out and "<rect" in out


def test_lines_unit():
    out = lines(["a", "b"], [("beef", [9.5, 10.0])], "price", unit="")
    assert "beef 10.0</text>" in out


def test_scatter():
    assert "Nothing to show" in scatter([], "x")
    pts = [{"item": "A", "mix_pct": 60.0, "margin": 900, "quadrant": "Star",
            "threshold_pct": 35.0, "avg_margin": 800},
           {"item": "B", "mix_pct": 40.0, "margin": 700, "quadrant": "Plowhorse",
            "threshold_pct": 35.0, "avg_margin": 800}]
    out = scatter(pts, "menu")
    assert "A (Star)</text>" in out and "B (Plowhorse)</text>" in out
    assert "average margin $8.00" in out and "70% rule 35.0%" in out


def test_escaping():
    out = hbar([("<b>", 1, 0, "&")], "a<b")
    assert "<b>" not in out and "&lt;b&gt;" in out and "&amp;" in out


def test_small_report_renders():
    an = run()
    h = to_html(an)
    assert h.endswith("</html>\n") and "No story found" in h
    for tab in TAB_IDS:
        assert f'<section id="{tab}"' in h


def test_small_report_with_story():
    from helpers import replace_count
    from test_story import ONE

    h = to_html(run(ONE, counts=replace_count("beef", "2026-02-08", "13")))
    assert "<b>Story found.</b> beef used more" in h


def test_incomplete_cost_shows_a_dash_not_zero():
    from helpers import SALES, sale

    h = to_html(run(sales=SALES + [sale("Special", "1")]))
    assert "Special" in h and "$0.00 (0.0%)" not in h
