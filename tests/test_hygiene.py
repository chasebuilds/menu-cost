"""Repo hygiene: food cost domain only, findings name no one, no em dash, packaging."""

import csv
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "build", "dist", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv"}
TEXT_EXT = {".py", ".md", ".toml", ".csv", ".json", ".txt", ".html", ".yml", ".yaml", ".cfg", ""}
EM_DASH = chr(0x2014)
LOCAL_PATH = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]|[\\/](Users|home)[\\/]")


def text_files():
    out = []
    for p in ROOT.rglob("*"):
        if not p.is_file() or any(part in SKIP_DIRS or part.endswith(".egg-info")
                                  for part in p.relative_to(ROOT).parts):
            continue
        if p.suffix in TEXT_EXT or p.name in {"LICENSE", ".gitignore", ".gitattributes"}:
            out.append(p)
    return sorted(out)


FILES = text_files()
ID = {"ids": lambda p: p.relative_to(ROOT).as_posix()}


def test_found_text_files():
    names = {p.name for p in FILES}
    assert {"README.md", "pyproject.toml", "LICENSE", "ci.yml", "findings.csv", "invoices.csv",
            "recipes.csv", "menu.csv", "sales.csv", "counts.csv", "waste.csv", "policy.toml",
            "report.html", "report.json", "report.txt", "example-report.html",
            "_style.py"} <= names


@pytest.mark.parametrize("path", FILES, **ID)
def test_no_em_dash(path):
    assert EM_DASH not in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", FILES, **ID)
def test_unix_line_endings(path):
    assert b"\r" not in path.read_bytes()


# Words from the projects this repo was cut from. Built in pieces so this file does not trip
# its own check.
OLD_WORDS = [re.compile(x, re.I) for x in (
    r"\bre" + "nt", r"\ble" + "ase", r"\bten" + "ant", "occu" + "pan", "re" + "nt_roll",
    "re" + "nt-roll", r"\bland" + "lord", "fu" + "el", "fle" + "et", "vehi" + "cle",
    "telem" + "atics", r"\bm" + r"pg\b", "odo" + "meter", "gall" + "on", r"\bdri" + "ver",
    "merch" + "ant")]
DOMAIN = [p for p in FILES if p.relative_to(ROOT).parts[0] in ("src", "tests", "docs",
                                                                "examples")
          or p.name in ("README.md", "pyproject.toml")]


@pytest.mark.parametrize("path", DOMAIN, **ID)
def test_no_words_from_the_old_domain(path):
    text = path.read_text(encoding="utf-8")
    for rx in OLD_WORDS:
        m = rx.search(text)
        assert not m, (rx.pattern, path.name, text[max(m.start() - 30, 0):m.end() + 30])


def test_old_word_check_catches_them():
    sample = ("the " + "Re" + "nt roll and " + "le" + "ase for a " + "ten" + "ant at full "
              + "occu" + "pancy, " + "fu" + "el for the " + "fle" + "et")
    assert sum(bool(rx.search(sample)) for rx in OLD_WORDS) >= 6


def test_old_word_check_allows_kitchen_words():
    sample = ("current price, released menu, recurrent variance, parent recipe, apparent "
              "usage, please count, sous chef, kitchen manager, supplier invoice, plate cost")
    assert not any(rx.search(sample) for rx in OLD_WORDS)


def test_css_is_free_of_the_old_domain():
    from menu_cost._style import CSS
    from menu_cost.html_report import EXTRA_CSS

    for rx in OLD_WORDS:
        assert not rx.search(CSS + EXTRA_CSS)


# Outputs never accuse anyone. Built in pieces for the same reason as above.
ACCUSE = re.compile(r"\b(" + "|".join((
    "the" + "ft", "ste" + "al\\w*", "sto" + "le", "sto" + "len", "thi" + "ef", "thie" + "ves",
    "pil" + "fer\\w*", "fra" + "ud\\w*", "embez" + "zl\\w*", "guil" + "ty", "cul" + "prit",
    "dis" + "honest", "sk" + "imming", "lia" + "rs?", "chea" + "t\\w*")) + r")\b", re.I)
SPEAKS = [p for p in FILES if p.relative_to(ROOT).parts[0] in ("src", "docs", "examples")
          or p.name == "README.md"]


@pytest.mark.parametrize("path", SPEAKS, **ID)
def test_no_words_that_accuse_anyone(path):
    m = ACCUSE.search(path.read_text(encoding="utf-8"))
    assert not m, (m.group(0) if m else "", path.name)


@pytest.mark.parametrize("word", ["The" + "ft", "ste" + "aling", "sto" + "le", "sto" + "len",
                                  "thi" + "ef", "Pil" + "fering", "fra" + "ud",
                                  "embez" + "zlement", "ste" + "al"])
def test_accuse_check_catches_them(word):
    assert ACCUSE.search(f"a {word} here")


def test_accuse_check_allows_kitchen_terms():
    assert not ACCUSE.search("stainless steel pan, steak, stale bread, stolon, portioning, "
                             "receiving, recipe accuracy, unexplained variance")


def test_outputs_frame_findings_as_differences_to_review():
    for name in ("report.txt", "report.html"):
        text = " ".join((ROOT / "examples" / "demo" / "out" / name).read_text(
            encoding="utf-8").split())
        assert "not a conclusion about anyone" in text
        assert "not accounting advice" in text
        assert "To investigate: portioning, receiving or recipe accuracy." in text


PUBLIC = [p for p in FILES
          if p.relative_to(ROOT).parts[0] in ("docs", "examples") or p.name == "README.md"]


@pytest.mark.parametrize("path", PUBLIC, **ID)
def test_no_local_paths_in_public_files(path):
    assert not LOCAL_PATH.search(path.read_text(encoding="utf-8"))


def test_local_path_regex_works():
    assert LOCAL_PATH.search("C:" + chr(92) + "x") and LOCAL_PATH.search("/" + "home" + "/x")
    assert not LOCAL_PATH.search("https://github.com/chasebuilds/menu-cost")


SRC = sorted((ROOT / "src" / "menu_cost").glob("*.py"))


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_no_builtin_hash_or_global_seed(path):
    text = path.read_text(encoding="utf-8")
    assert "hash" + "(" not in text and "random.seed(" not in text


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_stdlib_only_imports(path):
    allowed = set(sys.stdlib_module_names) | {"menu_cost", "__future__"}
    for m in re.finditer(r"^\s*(?:from|import)\s+([A-Za-z_]\w*)",
                         path.read_text(encoding="utf-8"), re.M):
        assert m.group(1) in allowed, m.group(1)


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_source_is_typed_with_future_annotations(path):
    if path.name in ("__init__.py", "__main__.py"):
        pytest.skip("no annotations here")
    assert "from __future__ import annotations" in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_functions_have_return_annotations(path):
    text = path.read_text(encoding="utf-8")
    for m in re.finditer(r"^\s*def \w+\((?:[^()]|\([^()]*\))*\)(\s*->)?", text, re.M):
        assert m.group(1), m.group(0)[:60]


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_source_has_a_docstring_or_is_tiny(path):
    text = path.read_text(encoding="utf-8")
    assert text.startswith('"""') or len(text) < 100


@pytest.mark.parametrize("path", SRC, ids=lambda p: p.name)
def test_money_is_never_a_float_or_decimal_in_source(path):
    text = path.read_text(encoding="utf-8")
    assert "float(row" not in text and "Decimal" not in text


def test_generator_uses_an_explicit_seeded_random():
    text = (ROOT / "src" / "menu_cost" / "demo.py").read_text(encoding="utf-8")
    assert "random.Random(seed)" in text
    assert "import time" not in text and "datetime.now" not in text and "today(" not in text


def _rows(name):
    with (ROOT / "examples" / "demo" / name).open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


@pytest.mark.parametrize("name", ["invoices.csv", "recipes.csv", "menu.csv", "sales.csv",
                                  "counts.csv", "waste.csv"])
def test_demo_has_no_personal_columns(name):
    head = (ROOT / "examples" / "demo" / name).read_text(
        encoding="utf-8").splitlines()[0].lower().split(",")
    for word in ("name", "employee", "staff", "server", "cook", "address", "phone", "email",
                 "card", "account"):
        assert not any(word in h for h in head), word


def test_suppliers_are_the_fictional_ones():
    assert {r["supplier"] for r in _rows("invoices.csv")} == {
        "Northfield Provisions", "Copperline Meats", "Riverbend Produce", "Hilltop Dairy",
        "Lakeshore Seafood", "Granary Dry Goods", "Summit Beverage Supply"}


def test_no_email_addresses_or_phone_numbers_in_examples():
    email = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
    phone = re.compile(r"\b\d{3}[-.]\d{3}[-.]\d{4}\b")
    for p in PUBLIC:
        if p.suffix == ".html" or p.name == "README.md":
            continue
        text = p.read_text(encoding="utf-8")
        assert not email.search(text) and not phone.search(text), p.name


@pytest.mark.parametrize("path", PUBLIC + SRC, **ID)
def test_no_street_addresses(path):
    rx = re.compile(r"\b\d{1,5} [A-Z][a-z]+ (Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|"
                    r"Boulevard|Blvd|Court|Ct|Way|Hwy|Place|Pl)\b")
    assert not rx.search(path.read_text(encoding="utf-8")), path.name


def test_fictional_company_named_plainly():
    assert "Synthetic Bistro (fictional)" in (ROOT / "README.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def pyproject():
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_pyproject_script_and_python(pyproject):
    assert pyproject["project"]["scripts"]["menu-cost"] == "menu_cost.cli:main"
    assert pyproject["project"]["requires-python"] == ">=3.11"
    assert pyproject["project"]["dependencies"] == []


def test_pyproject_identity(pyproject):
    assert pyproject["project"]["authors"] == [{"name": "chasebuilds"}]
    assert pyproject["project"]["name"] == "menu-cost"
    assert pyproject["project"]["urls"]["Homepage"] == "https://github.com/chasebuilds/menu-cost"


@pytest.mark.parametrize("word", ["Restaurant food cost", "chefs", "kitchen managers",
                                  "restaurant owners", "supplier invoices", "recipes",
                                  "POS sales", "inventory counts", "plate cost",
                                  "not accounting advice"])
def test_pyproject_description_is_food_cost_domain(pyproject, word):
    d = pyproject["project"]["description"]
    assert word in d
    assert not any(rx.search(d) for rx in OLD_WORDS) and not ACCUSE.search(d)


def test_pyproject_keywords_are_food_cost_domain(pyproject):
    kw = pyproject["project"]["keywords"]
    assert {"food-cost", "restaurant", "recipe-costing", "plate-cost", "menu-engineering",
            "inventory-variance"} <= set(kw)
    assert not any(rx.search(" ".join(kw)) for rx in OLD_WORDS)


@pytest.mark.parametrize("word", ["food cost", "plate cost", "supplier invoices", "recipes",
                                  "pos sales", "inventory counts", "theoretical usage",
                                  "actual usage", "menu engineering", "yield", "waste"])
def test_readme_is_food_cost_domain(word):
    text = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split()).lower()
    assert text.startswith("# menu-cost") and word in text


def test_pytest_config(pyproject):
    ini = pyproject["tool"]["pytest"]["ini_options"]
    assert ini["pythonpath"] == ["src"] and ini["testpaths"] == ["tests"]


def test_ruff_config(pyproject):
    assert {"build", "dist"} <= set(pyproject["tool"]["ruff"]["extend-exclude"])
    assert pyproject["tool"]["ruff"]["target-version"] == "py311"


def test_license_text():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.startswith("MIT License") and "Copyright (c) 2026 chasebuilds" in text


def test_ci_workflow():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for s in ("ubuntu-latest", "windows-latest", '"3.11"', '"3.14"', "actions/checkout@v7",
              "actions/setup-python@v7", "contents: read", "ruff check .", "pytest"):
        assert s in ci, s


def test_gitignore_covers_caches():
    text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for s in (".venv/", "__pycache__/", ".pytest_cache/", ".ruff_cache/", "*.egg-info/"):
        assert s in text


def test_gitattributes_normalizes_line_endings():
    assert "text=auto eol=lf" in (ROOT / ".gitattributes").read_text(encoding="utf-8")


def test_version_matches(pyproject):
    from menu_cost import __version__

    assert pyproject["project"]["version"] == __version__


def test_readme_urls_are_allowlisted():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for url in re.findall(r"https?://[^\s)\]>\"'`]+", text):
        assert url.startswith(("https://github.com/chasebuilds/", "https://img.shields.io/",
                               "https://chasebuilds.github.io/")), url


def test_docs_folder_contents():
    names = sorted(p.name for p in (ROOT / "docs").iterdir())
    assert names == ["example-report.html", "overview-light.png", "usage-dark.png"]


@pytest.mark.parametrize("name", ["overview-light.png", "usage-dark.png"])
def test_screenshots_are_real_pngs(name):
    data = (ROOT / "docs" / name).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 20000
    assert int.from_bytes(data[16:20], "big") == 1280
