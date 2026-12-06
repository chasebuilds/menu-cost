"""Self-contained HTML report: inline SVG charts, tabs, light and dark, no external assets.

Tabs are chosen with a ?tab= query (and ?theme=light or dark), never a #hash, so a link or a
headless screenshot can open any tab directly. Every chart prints its values or marks its
series with shapes and line styles as well as colour, and sits in its own horizontal scroller.
"""

from __future__ import annotations

from html import escape
from typing import Any

from menu_cost import __version__
from menu_cost._style import CSS as BASE_CSS
from menu_cost.analysis import Analysis, rule_counts
from menu_cost.reports import NOTE, all_findings, cost_text, held_text, method_text
from menu_cost.rules import DATA_RULES, REVIEW_RULES, RULES
from menu_cost.story import INVESTIGATE
from menu_cost.values import money, num, qty, qty_text

TABS = (("overview", "Overview"), ("costs", "Plate costs"), ("menu", "Menu engineering"),
        ("prices", "Prices"), ("usage", "Usage"), ("findings", "Findings"),
        ("data", "Data quality"))

EXTRA_CSS = """
.ln.dash{stroke-dasharray:6 4}.ln.dot{stroke-dasharray:2 3}
.mk0{fill:var(--accent)}.mk1{fill:var(--blue)}.mk2{fill:var(--ok)}.mk3{fill:var(--warn)}
.vtabs{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}
.vtabs button{border:1px solid var(--edge);background:var(--pill);color:var(--ink);
border-radius:999px;padding:4px 12px;font:inherit;font-size:12px;cursor:pointer}
.vtabs button.on{background:var(--pill-on);color:var(--pill-on-ink)}
.callout{border-left:4px solid var(--accent);padding:8px 14px;margin:0 0 14px;font-size:14px}
.chart{overflow-x:auto}.chart svg{display:block;min-width:640px;max-width:860px}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,640px),1fr));gap:16px}
.two>div{min-width:0}
.two h3,.chartbox h3{font-size:14px;margin:0 0 8px}
.tile .n{font-size:12px;color:var(--muted);margin-top:4px}
.quad{stroke:var(--muted);stroke-width:1;stroke-dasharray:4 3}
"""

JS = """
(function(){
var p=new URLSearchParams(location.search),t=p.get('theme');
if(t==='dark'||t==='light'){document.documentElement.setAttribute('data-theme',t);}
var tabs=%TABS%;
function show(id){if(tabs.indexOf(id)<0)id='overview';
tabs.forEach(function(x){var s=document.getElementById(x);if(s)s.hidden=(x!==id);
var a=document.querySelector('nav a[data-tab="'+x+'"]');if(a)a.classList.toggle('on',x===id);});}
document.querySelectorAll('nav a[data-tab]').forEach(function(a){
a.addEventListener('click',function(ev){ev.preventDefault();var id=a.getAttribute('data-tab');
var q=new URLSearchParams(location.search);q.set('tab',id);
history.replaceState(null,'','?'+q.toString());show(id);window.scrollTo(0,0);});});
show(p.get('tab')||'overview');window.scrollTo(0,0);
setTimeout(function(){window.scrollTo(0,0);},0);
document.getElementById('theme').addEventListener('click',function(){
var r=document.documentElement,d=r.getAttribute('data-theme');
var dark=d?d==='dark':matchMedia('(prefers-color-scheme: dark)').matches;
r.setAttribute('data-theme',dark?'light':'dark');});
function group(sel,panel){document.querySelectorAll(sel+' button').forEach(function(b){
b.addEventListener('click',function(){var k=b.getAttribute('data-k');
document.querySelectorAll(sel+' button').forEach(function(x){x.classList.toggle('on',x===b);});
document.querySelectorAll(panel).forEach(function(pn){pn.hidden=pn.getAttribute('data-k')!==k;});});});}
group('#ifilter','.ipanel');group('#cfilter','.cpanel');
document.querySelectorAll('#rfilter button').forEach(function(b){
b.addEventListener('click',function(){var r=b.getAttribute('data-k');
document.querySelectorAll('#rfilter button').forEach(function(x){x.classList.toggle('on',x===b);});
document.querySelectorAll('#findtable tbody tr').forEach(function(tr){
tr.hidden=!(r==='all'||tr.getAttribute('data-rule')===r);});});});
})();
""".replace("%TABS%", "[" + ",".join(f"'{k}'" for k, _ in TABS) + "]")

SHAPES = ("circle", "square", "triangle", "diamond")
STYLES = ("", "dash", "dot", "")
QUAD_SHAPE = {"Star": "circle", "Plowhorse": "square", "Puzzle": "triangle", "Dog": "diamond"}


def _e(v: object) -> str:
    return escape(str(v), quote=True)


def _tile(k: str, v: str, hi: bool = False, note: str = "") -> str:
    n = f'<div class="n">{_e(note)}</div>' if note else ""
    return (f'<div class="tile{" hi" if hi else ""}"><div class="k">{_e(k)}</div>'
            f'<div class="v">{_e(v)}</div>{n}</div>')


def _table(headers: list[str], rows: list[list[Any]], left: int = 1,
           ids: list[str] | None = None, table_id: str = "") -> str:
    head = "".join(f'<th scope="col" class="{"" if i < left else "n"}">{_e(h)}</th>'
                   for i, h in enumerate(headers))
    body = []
    for k, r in enumerate(rows):
        cells = "".join(f'<td class="{"" if i < left else "n"}">{_e(c)}</td>'
                        for i, c in enumerate(r))
        attr = f' data-rule="{_e(ids[k])}"' if ids else ""
        body.append(f"<tr{attr}>{cells}</tr>")
    tid = f' id="{table_id}"' if table_id else ""
    return (f'<div class="scroll"><table{tid}><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def _svg(w: int, h: int, aria: str, body: str) -> str:
    return (f'<div class="chart"><svg viewBox="0 0 {w} {h}" width="100%" role="img" '
            f'aria-label="{_e(aria)}" xmlns="http://www.w3.org/2000/svg">{body}</svg></div>')


def hbar(items: list[tuple[str, float, int, str]], aria: str, left: int = 120,
         right: int = 160) -> str:
    """Horizontal bars from zero. Each item is (label, value, colour index, value text); the
    value text is printed beside every bar, so colour is never the only signal."""
    if not items or max(v for _, v, _, _ in items) <= 0:
        return '<p class="note">Nothing to show.</p>'
    w, row = 640, 24
    top = max(v for _, v, _, _ in items)
    p = []
    for i, (label, v, c, text) in enumerate(items):
        y = 4 + row * i
        bw = (w - left - right) * max(v, 0) / top
        p.append(f'<text class="muted" x="{left - 8}" y="{y + 15}" text-anchor="end">'
                 f'{_e(label)}</text><rect class="bar b{c}" x="{left}" y="{y + 3}" '
                 f'width="{max(bw, 1.5):.1f}" height="{row - 8}" rx="4"><title>{_e(label)}: '
                 f'{_e(text)}</title></rect><text x="{left + bw + 6:.1f}" y="{y + 15}">'
                 f'{_e(text)}</text>')
    return _svg(w, 8 + row * len(items), aria, "".join(p))


def _marker(shape: str, cls: str, x: float, y: float, tip: str) -> str:
    t = f"<title>{_e(tip)}</title>"
    if shape == "square":
        return (f'<rect class="{cls}" x="{x - 4:.1f}" y="{y - 4:.1f}" width="8" '
                f'height="8">{t}</rect>')
    if shape == "triangle":
        return (f'<path class="{cls}" d="M{x:.1f},{y - 5:.1f}L{x + 5:.1f},{y + 4:.1f}'
                f'L{x - 5:.1f},{y + 4:.1f}Z">{t}</path>')
    if shape == "diamond":
        return (f'<path class="{cls}" d="M{x:.1f},{y - 5:.1f}L{x + 5:.1f},{y:.1f}'
                f'L{x:.1f},{y + 5:.1f}L{x - 5:.1f},{y:.1f}Z">{t}</path>')
    return f'<circle class="{cls}" cx="{x:.1f}" cy="{y:.1f}" r="3.8">{t}</circle>'


def lines(labels: list[str], series: list[tuple[str, list[float]]], aria: str,
          unit: str = "%") -> str:
    """Line chart. Each series has its own colour, line style and marker shape, and its name
    and last value are printed at the right end of the line."""
    if not labels or not series or not any(vs for _, vs in series):
        return '<p class="note">Nothing to show.</p>'
    w, h, left, right, top_pad, bottom = 720, 260, 52, 190, 14, 28
    vals = [v for _, vs in series for v in vs]
    lo, hi = min(vals), max(vals)
    pad = max((hi - lo) * 0.12, 1.0)
    ymin, ymax = lo - pad, hi + pad
    plot = h - top_pad - bottom
    step = (w - left - right) / max(len(labels) - 1, 1)

    def y(v: float) -> float:
        return top_pad + plot * (1 - (v - ymin) / (ymax - ymin))

    p = []
    span = ymax - ymin
    tick_step = next(s for s in (0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000, 5000)
                     if span / s <= 6)
    tick = (int(ymin / tick_step) + 1) * tick_step
    while tick < ymax:
        p.append(f'<line class="axis" x1="{left}" x2="{w - right}" y1="{y(tick):.1f}" '
                 f'y2="{y(tick):.1f}"/><text class="muted" x="{left - 6}" '
                 f'y="{y(tick) + 4:.1f}" text-anchor="end">{tick:g}{_e(unit)}</text>')
        tick += tick_step
    every = max(1, len(labels) // 6)
    for i, m in enumerate(labels):
        if i % every == 0 or i == len(labels) - 1:
            p.append(f'<text class="muted" x="{left + i * step:.1f}" y="{h - 8}" '
                     f'text-anchor="middle">{_e(m)}</text>')
    ends: list[float] = []
    for k, (name, vs) in enumerate(series):
        c = k % 4
        path = " ".join(f'{"M" if i == 0 else "L"}{left + i * step:.1f},{y(v):.1f}'
                        for i, v in enumerate(vs))
        p.append(f'<path class="ln l{c} {STYLES[c]}" d="{path}"/>')
        for i, v in enumerate(vs):
            p.append(_marker(SHAPES[c], f"mk{c}", left + i * step, y(v),
                             f"{name}, {labels[i]}: {num(v)}{unit}"))
        ly = y(vs[-1]) + 4
        while any(abs(ly - e) < 14 for e in ends):
            ly += 14
        ends.append(ly)
        p.append(_marker(SHAPES[c], f"mk{c}", w - right + 12, ly - 4, name)
                 + f'<text x="{w - right + 22}" y="{ly:.1f}">{_e(name)} {num(vs[-1])}'
                 f"{_e(unit)}</text>")
    return _svg(w, h, aria, "".join(p))


def scatter(points: list[dict[str, Any]], aria: str) -> str:
    """Menu engineering: sales mix across, margin up, the 70% line and the average margin
    dashed. Each point is labelled with its item and drawn in the shape of its quadrant."""
    if not points:
        return '<p class="note">Nothing to show.</p>'
    w, h, left, right, top_pad, bottom = 720, 300, 56, 200, 16, 34
    xs = [p["mix_pct"] for p in points] + [points[0]["threshold_pct"]]
    ys = [p["margin"] / 100 for p in points] + [points[0]["avg_margin"] / 100]
    x0, x1 = 0.0, max(xs) * 1.15
    y0, y1 = min(0.0, min(ys)), max(ys) * 1.15

    def sx(v: float) -> float:
        return left + (w - left - right) * (v - x0) / (x1 - x0)

    def sy(v: float) -> float:
        return top_pad + (h - top_pad - bottom) * (1 - (v - y0) / (y1 - y0))

    tx, ty = sx(points[0]["threshold_pct"]), sy(points[0]["avg_margin"] / 100)
    q = [f'<line class="axis" x1="{left}" x2="{w - right}" y1="{sy(y0):.1f}" '
         f'y2="{sy(y0):.1f}"/>',
         f'<line class="quad" x1="{tx:.1f}" x2="{tx:.1f}" y1="{top_pad}" y2="{sy(y0):.1f}"/>',
         f'<line class="quad" x1="{left}" x2="{w - right}" y1="{ty:.1f}" y2="{ty:.1f}"/>',
         f'<text class="muted" x="{tx + 4:.1f}" y="{top_pad + 10}">70% rule '
         f'{num(points[0]["threshold_pct"])}%</text>',
         f'<text class="muted" x="{w - right + 6}" y="{ty - 6:.1f}">average margin '
         f'{money(points[0]["avg_margin"])}</text>',
         f'<text class="muted" x="{(left + w - right) / 2:.0f}" y="{h - 6}" '
         'text-anchor="middle">share of category items sold, %</text>',
         f'<text class="muted" x="{left - 6}" y="{top_pad + 4}" text-anchor="end">'
         f'{money(round(y1 * 100))}</text>',
         f'<text class="muted" x="{left - 6}" y="{sy(y0):.1f}" text-anchor="end">'
         f'{money(round(y0 * 100))}</text>']
    used: list[tuple[float, float]] = []
    for pt in points:
        x, y = sx(pt["mix_pct"]), sy(pt["margin"] / 100)
        ly = y + 4
        while any(abs(ly - b) < 13 and abs(x - a) < 120 for a, b in used):
            ly += 13
        used.append((x, ly))
        cls = {"Star": "mk2", "Plowhorse": "mk1", "Puzzle": "mk3", "Dog": "mk0"}[pt["quadrant"]]
        q.append(_marker(QUAD_SHAPE[pt["quadrant"]], cls, x, y,
                         f"{pt['item']}: {num(pt['mix_pct'])}% of sales, margin "
                         f"{money(pt['margin'])}, {pt['quadrant']}")
                 + f'<text x="{x + 8:.1f}" y="{ly:.1f}">{_e(pt["item"])} '
                 f'({_e(pt["quadrant"])})</text>')
    return _svg(w, h, aria, "".join(q))


def _pct(v: float | None) -> str:
    return "-" if v is None else f"{num(v)}%"


def _usage_panels(an: Analysis) -> tuple[str, str]:
    order = [s["ingredient"] for s in an.usage_summary]
    story = an.story["variance"]["ingredient"] if an.story and an.story["variance"] else ""
    if story in order:
        order.remove(story)
        order.insert(0, story)
    buttons = "".join(f'<button class="{"on" if i == 0 else ""}" data-k="{_e(n)}">{_e(n)}'
                      "</button>" for i, n in enumerate(order))
    panels = []
    for i, ing in enumerate(order):
        rows = [r for r in an.usage if r["ingredient"] == ing]
        unit = rows[0]["unit"]
        ok = [r for r in rows if r["actual"] is not None]
        chart = lines([r["end"][5:] for r in ok],
                      [("Theoretical", [qty(r["theoretical"]) for r in ok]),
                       ("Actual", [qty(r["actual"]) for r in ok]),
                       ("Theoretical + waste", [qty(r["theoretical"] + r["waste"])
                                                for r in ok])],
                      f"Theoretical and actual usage of {ing} by count period, {unit}",
                      f" {unit}")
        table = _table(["Period", "Opening", "Purchased", "Closing", "Theoretical", "Actual",
                        "Waste", "Unexplained", "Unexplained %", "Unexplained $", "Status"],
                       [[r["start"] + " to " + r["end"],
                         *("-" if r[k] is None else qty_text(r[k])
                           for k in ("opening", "purchased", "closing", "theoretical",
                                     "actual", "waste", "unexplained")),
                         _pct(r["unexplained_pct"]),
                         "-" if r["unexplained_cost"] is None else money(r["unexplained_cost"]),
                         r["status"]] for r in rows], 1)
        panels.append(f'<div class="ipanel" data-k="{_e(ing)}"{"" if i == 0 else " hidden"}>'
                      f'<p class="note">{_e(ing)}, quantities in {_e(unit)}. Circles: '
                      "theoretical; squares, dashed: actual; triangles, dotted: theoretical "
                      f"plus logged waste.</p>{chart}{table}</div>")
    return buttons, "".join(panels)


def to_html(an: Analysis) -> str:
    t, pol = an.totals, an.policy
    counts = rule_counts(an)
    tiles = "".join([
        _tile("Menu items", str(t["items"]), note=f"{t['items_costed']} with a complete cost"),
        _tile("Items above target", str(t["items_above"]), True,
              note="complete cost, last count date"),
        _tile("Ingredients", str(t["ingredients"]),
              note=f"{t['counted']} counted, {t['priced']} invoiced"),
        _tile("Count periods", str(t["periods"]), note=f"{t['start']} to {t['end']}"),
        _tile("Review findings", str(t["review_findings"]), True,
              note=f"on {t['subjects_with_findings']} items, ingredients or recipes"),
        _tile("Data-quality errors", str(t["data_issues"]), note="rows left out")])
    money_tiles = "".join([
        _tile("Food sales", money(t["food_sales"]), note=f"{t['sold']:,} items sold"),
        _tile("Comps", money(t["comp_value"]), note=f"{t['comps']} items at menu price, "
              "not in sales"),
        _tile("Theoretical food cost", _pct(t["theoretical_fc"]), True,
              note="plate cost x sold / sales"),
        _tile("Usage variance", money(t["clean_variance"]), True,
              note="actual - theoretical, counted ingredients without an open recipe finding"),
        _tile("Logged waste", money(t["clean_waste"]), note="shown apart, never netted"),
        _tile("Unexplained", money(t["clean_unexplained"]), True,
              note=f"variance less logged waste; by ingredient, over "
                   f"{money(t['unexplained_over'])}, under {money(t['unexplained_under'])}")])
    held = (f'<p class="note">{_e(held_text(t))}. With them, the totals are variance '
            f"{_e(money(t['counted_variance']))}, logged waste "
            f"{_e(money(t['counted_waste']))} and unexplained "
            f"{_e(money(t['counted_unexplained']))}.</p>"
            if t["held_ingredients"] else "")
    overlap = (
        '<p class="note">Counts and dollars are kept apart and never added together, and '
        "quantities of different ingredients are never added together either. Items, "
        "ingredients, recipe lines and findings are different counts that overlap: one "
        "ingredient sits in many recipes, one sub-recipe feeds several items, and one item or "
        f"ingredient can carry more than one finding, so {t['review_findings']} findings sit "
        f"on {t['subjects_with_findings']} items, ingredients or recipes. Dollars on the "
        "usage tiles cover counted ingredients without an open recipe finding; theoretical "
        "food cost covers items with a complete plate cost.</p>")
    story = (f'<p class="callout"><b>Story found.</b> {_e(an.story["text"])}</p>'
             if an.story else '<p class="note">No story found by the story finder.</p>')
    period_chart = lines([p["end"][5:] for p in an.periods],
                         [("Theoretical food cost", [p["fc"] for p in an.periods])],
                         "Theoretical food cost percent by count period")
    rule_bars = hbar([(f"{r} {RULES[r].title[:32]}", counts[r], 0, str(counts[r]))
                      for r in REVIEW_RULES], "Review findings by rule", 280, 60)
    # plate costs
    cat_bars = hbar([(c["category"], c["fc"], 4 if c["target"] and c["fc"] > c["target"]
                      else 1, f"{_pct(c['fc'])} (target {_pct(c['target'])})")
                     for c in an.categories], "Food cost percent by menu category", 90, 170)
    cat_rows = [[c["category"], c["items"], c["sold"], money(c["revenue"]),
                 money(c["cost_sold"]), _pct(c["fc"]), _pct(c["target"]), c["above"],
                 c["incomplete"]] for c in an.categories]
    item_rows = [[r["item"], r["category"], money(r["price"]), cost_text(r, "cost_start"),
                  cost_text(r, "cost"), _pct(r["fc_start"]), _pct(r["fc"]), _pct(r["target"]),
                  r["status"], cost_text(r, "margin"), r["sold"], r["comps"], r["voids"],
                  "; ".join(r["missing"]) or "-"] for r in an.plates]
    above = [r["item"] for r in sorted(an.plates, key=lambda r: -(r["fc"] or 0))
             if r["status"] == "above"][:4]
    trend = lines([d[5:] for d in an.dates],
                  [(i, an.trend[i]) for i in above if i in an.trend],
                  "Food cost percent on each count date, items above target")
    # menu engineering
    cats = [c["category"] for c in an.categories
            if any(e["category"] == c["category"] for e in an.engineering)]
    cbuttons = "".join(f'<button class="{"on" if i == 0 else ""}" data-k="{_e(c)}">{_e(c)}'
                       "</button>" for i, c in enumerate(cats))
    cpanels = "".join(
        f'<div class="cpanel" data-k="{_e(c)}"{"" if i == 0 else " hidden"}>'
        + scatter([e for e in an.engineering if e["category"] == c],
                  f"Menu engineering, {c}: sales mix against contribution margin")
        + _table(["Item", "Sold", "Mix", "70% line", "Margin", "Average margin", "Popular",
                  "High margin", "Quadrant"],
                 [[e["item"], e["sold"], _pct(e["mix_pct"]), _pct(e["threshold_pct"]),
                   money(e["margin"]), money(e["avg_margin"]), "yes" if e["popular"] else "no",
                   "yes" if e["high_margin"] else "no", e["quadrant"]]
                  for e in an.engineering if e["category"] == c], 1)
        + "</div>" for i, c in enumerate(cats))
    # prices
    top = an.creep[:4]
    creep_chart = lines([d[5:] for d in an.dates],
                        [(c["ingredient"], [100 * s / c["first"] if c["first"] else 0
                                            for s in c["series"]]) for c in top],
                        "Unit price index, first count date = 100, largest risers", "")
    creep_rows = [[c["ingredient"], c["category"], c["unit"], money(c["first"]),
                   money(c["last"]), _pct(c["change_pct"]), c["lines"],
                   ", ".join(c["suppliers"]), c["switched"] or "-"] for c in an.creep]
    change_rows = [[c["item"], money(c["price"]), money(c["cost"]), _pct(c["fc"]),
                    _pct(c["target"]), money(c["new_price"]), _pct(c["new_fc"]),
                    money(c["per_plate"]), c["sold"], money(c["added"])]
                   for c in an.price_changes]
    # usage
    over = [s for s in an.usage_summary if s["unexplained_cost"] > 0][:10]
    var_bars = hbar([(s["ingredient"], s["unexplained_cost"],
                      4 if s["over"] * 100 >= pol.story_min_period_share * max(s["measured"], 1)
                      else 1, f"{money(s['unexplained_cost'])}, over in {s['over']} of "
                      f"{s['measured']}") for s in over],
                    "Unexplained usage variance by ingredient, dollars", 130, 190)
    sum_rows = [[s["ingredient"], s["unit"], s["measured"], s["over"], s["under"],
                 s["negative"], qty_text(s["theoretical"]), qty_text(s["actual"]),
                 qty_text(s["waste"]), qty_text(s["unexplained"]), _pct(s["unexplained_pct"]),
                 money(s["theoretical_cost"]), money(s["actual_cost"]), money(s["waste_cost"]),
                 money(s["unexplained_cost"]),
                 "yes" if s["ingredient"] in t["held_ingredients"] else "no"]
                for s in an.usage_summary]
    ibuttons, ipanels = _usage_panels(an)
    # findings and data
    filt = '<button class="on" data-k="all">all</button>' + "".join(
        f'<button data-k="{r}">{r}</button>' for r in REVIEW_RULES if counts[r])
    f_rows = [[f.rule, f.file, f.line or "-", f.subject, f.field, f.text, money(f.dollars)]
              for f in an.findings]
    rule_rows = [[r, RULES[r].title, counts[r]] for r in REVIEW_RULES]
    dq_rows = [[r, RULES[r].title, counts[r]] for r in DATA_RULES]
    dq_list = [[i.file, i.line, i.rule, i.subject or "-", i.field, i.text] for i in an.issues]
    counted = {c.ingredient for c in an.inputs.counts}
    not_counted = sorted(set(an.inputs.ingredients) - counted)
    gaps = [["Ingredients never counted", len(not_counted),
             ", ".join(not_counted) + ": theoretical usage only, no actual usage"],
            ["Ingredient-periods without both counts", t["usage_rows"] - t["measured_rows"],
             "no actual usage for them (see MC009)"],
            ["Items with an incomplete plate cost", t["items_incomplete"],
             "left out of category food cost and menu engineering"],
            ["Voided items", t["voids"], "not made and not sold: no usage, no sales"]]
    nav = "".join(f'<a href="?tab={k}" data-tab="{k}">{v}</a>' for k, v in TABS)
    head = ('<header><div><h1>menu-cost report</h1><div class="sub">Synthetic Bistro '
            f'(fictional), {_e(pol.name)}, as of {_e(t["as_of"])}, menu-cost {__version__}'
            f'</div></div><nav>{nav}<button id="theme" type="button">Theme</button></nav>'
            "</header>")
    targets = ", ".join(f"{k} {v:g}%" for k, v in pol.targets.items())
    sections = f"""
<section id="overview"><div class="panel"><h2>Overview</h2>{overlap}
<div class="tiles">{tiles}</div>
<div class="tiles" style="margin-top:12px">{money_tiles}</div>{held}</div>
<div class="panel"><h2>Story</h2>{story}</div>
<div class="panel"><h2>Theoretical food cost by count period</h2><p class="note">Plate cost on
the period's last day times items sold, over food sales, for items with a complete cost. The
value is printed at the end of the line and on every marker.</p>{period_chart}</div>
<div class="panel"><h2>Findings to review</h2><p class="note">Each finding is a difference in
the records worth a second look, not a conclusion about anyone.</p>{rule_bars}</div>
</section>
<section id="costs" hidden><div class="panel"><h2>Food cost by menu category</h2><p
class="note">Plate cost on {_e(t["as_of"])} times items sold, over food sales, items with a
complete cost only. Targets: {_e(targets)}. Cost method: {_e(method_text(an))}.</p>{cat_bars}
{_table(["Category", "Items", "Sold", "Sales", "Plate cost x sold", "Food cost", "Target",
         "Above", "Incomplete"], cat_rows, 1)}</div>
<div class="panel"><h2>Items above target, by count date</h2><p class="note">Food cost
percent of each item on every count date, with its menu price held where menu.csv has it.
</p>{trend}</div>
<div class="panel"><h2>Every menu item</h2><p class="note">Plate cost is one portion, yield
applied, sub-recipes rolled up, rounded half up on the cent. "Cost first" uses prices on the
first count date (or the first known price).</p>
{_table(["Item", "Category", "Price", "Cost first", "Cost last", "Food cost first",
         "Food cost", "Target", "Status", "Margin", "Sold", "Comps", "Voids", "Incomplete"],
        item_rows, 2)}</div></section>
<section id="menu" hidden><div class="panel"><h2>Menu engineering</h2><p class="note">Within
each category: an item is popular when its share of the category's items sold is at least
{pol.popularity_pct:g}% of an even share (the common 70% rule), and high margin when its
contribution margin (menu price less plate cost) is at least the category's average margin
weighted by items sold. Star: popular, high margin. Plowhorse: popular, low margin. Puzzle:
less popular, high margin. Dog: less popular, low margin. Each point is labelled and drawn in
its quadrant's shape (circle, square, triangle, diamond).</p>
<div class="vtabs" id="cfilter">{cbuttons}</div>{cpanels}</div></section>
<section id="prices" hidden><div class="panel"><h2>Price creep</h2><p class="note">Unit price
per count unit on each count date by the cost method, as an index with the first count date
at 100.</p>{creep_chart}
{_table(["Ingredient", "Category", "Unit", "First", "Last", "Change", "Invoice lines",
         "Suppliers", "Supplier changed"], creep_rows, 3)}</div>
<div class="panel"><h2>Impact of a menu price change</h2><p class="note">For each item above
target: the lowest menu price, in steps of 25 cents, that brings it back to target, and what
that adds over the window if the same number of items sold. Volume would likely move with
price; this is the arithmetic, not a forecast.</p>
{_table(["Item", "Price", "Plate cost", "Food cost", "Target", "New price", "New food cost",
         "Per plate", "Sold", "Added"], change_rows, 1)}</div></section>
<section id="usage" hidden><div class="panel"><h2>Unexplained usage variance</h2><p
class="note">Actual usage (opening count + purchases - closing count) less theoretical usage
(recipes times items made) less logged waste, valued at each period's closing price. Logged
waste is never netted silently: it has its own column. A period is over or under when the
unexplained part is more than {pol.variance_tolerance_pct:g}% of theoretical usage. Each bar's
label says in how many periods it was over; a bar over in at least
{pol.story_min_period_share:g}% of its periods is also drawn in the accent colour. An ingredient
marked "yes" under Recipe finding is on a recipe line with an open review finding and is left
out of the overview usage tiles. {_e(INVESTIGATE)}</p>{var_bars}
{_table(["Ingredient", "Unit", "Measured", "Over", "Under", "Negative", "Theoretical",
         "Actual", "Waste", "Unexplained", "Unexplained %", "Theoretical $", "Actual $",
         "Waste $", "Unexplained $", "Recipe finding"], sum_rows, 2)}</div>
<div class="panel"><h2>By count period</h2><div class="vtabs" id="ifilter">{ibuttons}</div>
{ipanels}</div></section>
<section id="findings" hidden><div class="panel"><h2>Review rules</h2>
{_table(["Rule", "Title", "Findings"], rule_rows, 2)}</div>
<div class="panel"><h2>Every finding</h2><p class="note">Dollars is the size of the difference
where the rule has one. A finding is a pattern to review in the records.</p>
<div class="filters" id="rfilter">{filt}</div>
{_table(["Rule", "File", "Line", "Subject", "Field", "Text", "Dollars"], f_rows, 6,
        [f.rule for f in an.findings], "findtable")}</div></section>
<section id="data" hidden><div class="panel"><h2>Data-quality rules</h2><p class="note">A row
with one of these errors cannot be trusted and leaves every measure and check.</p>
{_table(["Rule", "Title", "Rows"], dq_rows, 2)}
{_table(["File", "Line", "Rule", "Subject", "Field", "Text"], dq_list, 6)}</div>
<div class="panel"><h2>What else to know</h2>
{_table(["What", "Count", "Effect"], gaps, 1)}</div></section>"""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>menu-cost report</title><style>{BASE_CSS}{EXTRA_CSS}</style></head><body>"
            f'<div class="wrap">{head}{sections}<footer>{_e(NOTE)} {len(all_findings(an))} '
            f"rows in findings.csv.</footer></div><script>{JS}</script></body></html>\n")
