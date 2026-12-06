"""Run everything on loaded inputs: prices, recipes, usage, review rules, measures and story."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from menu_cost.checks import review
from menu_cost.costing import PriceBook, Recipes
from menu_cost.measures import (
    categories,
    creep,
    engineering,
    item_trend,
    period_food_cost,
    plates,
    price_changes,
    window,
)
from menu_cost.model import Finding, Inputs
from menu_cost.policy import Policy
from menu_cost.rules import RULES
from menu_cost.story import find_story
from menu_cost.usage import periods, summarize, usage_table
from menu_cost.values import pct


@dataclass
class Analysis:
    inputs: Inputs
    policy: Policy
    recipes: Recipes
    book: PriceBook
    findings: list[Finding]
    dates: list[str]
    usage: list[dict[str, Any]]
    usage_summary: list[dict[str, Any]]
    plates: list[dict[str, Any]]
    categories: list[dict[str, Any]]
    engineering: list[dict[str, Any]]
    creep: list[dict[str, Any]]
    trend: dict[str, list[float]]
    periods: list[dict[str, Any]]
    price_changes: list[dict[str, Any]]
    story: dict[str, Any] | None
    totals: dict[str, Any]

    @property
    def issues(self) -> list[Finding]:
        return sorted(self.inputs.issues, key=lambda f: (f.file, f.line, f.rule))


def rule_counts(an: Analysis) -> dict[str, int]:
    c = Counter(f.rule for f in an.inputs.issues) + Counter(f.rule for f in an.findings)
    return {r: c.get(r, 0) for r in RULES}


def analyze(inp: Inputs, pol: Policy) -> Analysis:
    book = PriceBook(inp, pol)
    rec = Recipes(inp)
    rows = usage_table(inp, rec, book, pol)
    summary = summarize(rows)
    findings = review(inp, rec, book, pol, rows)
    pl = plates(inp, rec, book, pol)
    cats = categories(pl, pol)
    eng = engineering(pl, pol)
    cr = creep(inp, book)
    dates = [d.isoformat() for d in inp.count_dates]
    trend = item_trend(inp, rec, book)
    pfc = period_food_cost(inp, rec, book, periods(inp), pl)
    changes = price_changes(pl)
    story = find_story(rec, pl, cr, summary, dates or [inp.as_of.isoformat()], pol)
    start, end = window(inp)
    measured = [r for r in rows if r["actual"] is not None]
    # A counted ingredient named on a recipe line with an open review finding (a typo'd
    # quantity, a unit that cannot convert) has a theoretical usage nobody can trust, so the
    # headline usage dollars leave it out and report it on its own line.
    flagged = {f.line for f in findings if f.file == "recipes.csv"}
    counted = {c.ingredient for c in inp.counts}
    held = sorted({r.component for r in inp.recipes if r.line in flagged} & counted)
    clean = [r for r in measured if r["ingredient"] not in held]
    by_ing = [s["unexplained_cost"] for s in summary if s["ingredient"] not in held]
    revenue = sum(r["revenue"] for r in pl)
    costed = [r for r in pl if r["complete"]]
    cost_sold = sum(r["cost_sold"] for r in costed)
    rev_costed = sum(r["revenue"] for r in costed)
    totals: dict[str, Any] = {
        "as_of": inp.as_of.isoformat(), "start": start.isoformat(), "end": end.isoformat(),
        "count_dates": len(dates), "periods": max(len(dates) - 1, 0),
        "ingredients": len(inp.ingredients),
        "counted": len(counted),
        "priced": len(book.lines), "items": len(inp.menu),
        "items_costed": len(costed), "items_above": sum(r["status"] == "above" for r in pl),
        "items_incomplete": sum(not r["complete"] for r in pl),
        "invoice_lines": len(inp.invoices), "recipe_lines": len(inp.recipes),
        "sales_rows": len(inp.sales), "count_rows": len(inp.counts),
        "waste_rows": len(inp.waste),
        "data_issues": len(inp.issues), "review_findings": len(findings),
        "subjects_with_findings": len({f.subject for f in findings if f.subject}),
        "food_sales": revenue, "sold": sum(r["sold"] for r in pl),
        "comps": sum(r["comps"] for r in pl), "voids": sum(r["voids"] for r in pl),
        "comp_value": sum(r["comp_value"] for r in pl),
        "purchases": sum(x.total for x in inp.invoices if start < x.day <= end),
        "theoretical_fc": pct(cost_sold, rev_costed), "cost_sold": cost_sold,
        "revenue_costed": rev_costed,
        "counted_theoretical": sum(r["theoretical_cost"] for r in measured),
        "counted_actual": sum(r["actual_cost"] for r in measured),
        "counted_waste": sum(r["waste_cost"] for r in measured),
        "counted_variance": sum(r["variance_cost"] for r in measured),
        "counted_unexplained": sum(r["unexplained_cost"] for r in measured),
        "measured_rows": len(measured), "usage_rows": len(rows),
        "held_ingredients": held,
        "held_unexplained": sum(r["unexplained_cost"] for r in measured
                                if r["ingredient"] in held),
        "clean_rows": len(clean),
        "clean_theoretical": sum(r["theoretical_cost"] for r in clean),
        "clean_actual": sum(r["actual_cost"] for r in clean),
        "clean_waste": sum(r["waste_cost"] for r in clean),
        "clean_variance": sum(r["variance_cost"] for r in clean),
        "clean_unexplained": sum(r["unexplained_cost"] for r in clean),
        "unexplained_over": sum(v for v in by_ing if v > 0),
        "unexplained_under": sum(v for v in by_ing if v < 0),
    }
    return Analysis(inp, pol, rec, book, findings, dates, rows, summary, pl, cats, eng, cr,
                    trend, pfc, changes, story, totals)
