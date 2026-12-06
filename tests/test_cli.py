"""The command line: every command, exit codes, overrides and a child process."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from menu_cost import __version__
from menu_cost.cli import main

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "demo"


def test_rules(capsys):
    assert main(["rules"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 15 and out[0].startswith("DQ001") and out[-1].startswith("MC010")


def test_policy_to_stdout_and_file(capsys, tmp_path):
    assert main(["policy"]) == 0
    assert "[policy]" in capsys.readouterr().out
    f = tmp_path / "p.toml"
    assert main(["policy", "-o", str(f)]) == 0
    assert "price_jump_pct" in f.read_text(encoding="utf-8")


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0 and __version__ in capsys.readouterr().out


@pytest.mark.parametrize("fmt,marker", [("text", "menu-cost 0.1.0"), ("json", '"tool"'),
                                        ("html", "<!doctype html>")])
def test_report_formats(capsys, fmt, marker):
    assert main(["report", str(EX), "--format", fmt]) == 0
    assert marker in capsys.readouterr().out


def test_report_to_file(tmp_path):
    f = tmp_path / "r.json"
    assert main(["report", str(EX), "--format", "json", "-o", str(f)]) == 0
    assert json.loads(f.read_text(encoding="utf-8"))["as_of"] == "2026-09-27"


def test_cost_method_override(tmp_path):
    f = tmp_path / "r.json"
    assert main(["report", str(EX), "--format", "json", "--cost-method", "weighted_average",
                 "-o", str(f)]) == 0
    data = json.loads(f.read_text(encoding="utf-8"))
    assert data["cost_method"] == "weighted_average"
    base = json.loads((EX / "out" / "report.json").read_text(encoding="utf-8"))
    assert data["totals"]["cost_sold"] != base["totals"]["cost_sold"]


def test_check_exit_codes(capsys):
    assert main(["check", str(EX)]) == 1
    capsys.readouterr()
    assert main(["check", str(EX), "--rule", "mc004"]) == 0
    rows = capsys.readouterr().out.strip().splitlines()
    assert len(rows) == 4 and all(",MC004," in r for r in rows[1:])
    assert main(["check", str(EX), "--rule", "DQ003"]) == 1


def test_check_unknown_rule(capsys):
    assert main(["check", str(EX), "--rule", "XX1"]) == 2
    assert "unknown rule" in capsys.readouterr().err


def test_missing_input(capsys, tmp_path):
    assert main(["report", str(tmp_path / "nope")]) == 2
    assert "error:" in capsys.readouterr().err


def test_bad_policy(capsys, tmp_path):
    f = tmp_path / "p.toml"
    f.write_text("[policy]\nprice_jump_pct = -1\n", encoding="utf-8")
    assert main(["report", str(EX), "--policy", str(f)]) == 2
    assert "price_jump_pct" in capsys.readouterr().err


def test_bad_cost_method_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as e:
        main(["report", str(EX), "--cost-method", "fifo"])
    assert e.value.code == 2


def test_demo_with_seed(tmp_path, capsys):
    assert main(["demo", str(tmp_path / "d"), "--inputs-only", "--seed", "3"]) == 0
    assert "wrote 9 files" in capsys.readouterr().out
    assert (tmp_path / "d" / "sales.csv").read_text(encoding="utf-8") != (
        EX / "sales.csv").read_text(encoding="utf-8")


def _child(*args):
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(
        p for p in (str(ROOT / "src"), os.environ.get("PYTHONPATH")) if p)}
    return subprocess.run([sys.executable, "-m", "menu_cost", *args], capture_output=True,
                          text=True, cwd=ROOT, env=env, check=False, encoding="utf-8")


def test_child_process_rules():
    r = _child("rules")
    assert r.returncode == 0 and "MC010" in r.stdout


def test_child_process_check_exit_one():
    r = _child("check", str(EX))
    assert r.returncode == 1 and r.stdout.startswith("file,line,rule")


def test_child_process_bad_args():
    r = _child("report")
    assert r.returncode == 2 and "usage" in r.stderr


def test_child_process_report_matches_committed_text():
    r = _child("report", str(EX))
    assert r.returncode == 0
    assert r.stdout == (EX / "out" / "report.txt").read_text(encoding="utf-8")
