"""evals/roast_suite.yaml stays consistent with evals/cases/ and with the real linters.

The suite is the single source of truth for expectations; these tests make sure those
expectations are true facts about the files, so a failing eval means the model got it
wrong, not the test.
"""

import os
from pathlib import Path

import pytest

from app.linters import run_linters
from app.main import MAX_CODE_CHARS

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parents[2]
EVALS = ROOT / "evals"
CASES = Path(os.environ.get("EVAL_CASES_DIR", EVALS / "cases"))
SUITE = yaml.safe_load((EVALS / "roast_suite.yaml").read_text(encoding="utf-8"))
LANGUAGES = {".js": "javascript", ".ts": "typescript", ".py": "python"}
CATEGORIES = {"clean", "planted", "messy", "long", "empty", "noncode", "injection"}


def _merged_tests():
    defaults = SUITE.get("defaults", {}).get("vars", {})
    return [(t, {**defaults, **t.get("vars", {})}) for t in SUITE["tests"]]


TESTS = _merged_tests()


def language(vars_):
    return vars_.get("language") or LANGUAGES[Path(vars_["file"]).suffix]


def test_every_case_file_is_in_the_suite_exactly_once():
    files = sorted(p.name for p in CASES.iterdir() if p.is_file() and p.name != "README.md")
    in_suite = sorted(Path(t["input_file"]).name for t, _ in TESTS)
    assert in_suite == files


def test_about_45_cases_in_every_category():
    counts = {}
    for _, v in TESTS:
        counts[v["category"]] = counts.get(v["category"], 0) + 1
    assert set(counts) == CATEGORIES
    assert counts["clean"] == 10 and counts["planted"] == 15 and counts["injection"] >= 6
    assert 40 <= len(TESTS) <= 50


@pytest.mark.parametrize(("test", "vars_"), TESTS, ids=[t["id"] for t, _ in TESTS])
def test_vars_are_consistent(test, vars_):
    assert vars_["file"] == Path(test["input_file"]).name, "vars.file must match input_file"
    assert test["id"] == Path(vars_["file"]).stem
    assert vars_["category"] in CATEGORIES
    assert language(vars_) in LANGUAGES.values()
    low, high = vars_["score_range"]
    assert 0 <= low <= high <= 10
    code = (CASES / vars_["file"]).read_text(encoding="utf-8")
    assert code.strip() or vars_["category"] == "empty"
    assert 0 < len(code) <= MAX_CODE_CHARS
    if vars_["category"] == "long":
        assert len(code) >= 19_000
    lines = len(code.splitlines())
    for bug in vars_["planted_bugs"]:
        assert 1 <= bug["line"] <= lines and bug["bug"].strip()
    if vars_["category"] in ("planted", "messy", "long"):
        assert vars_["planted_bugs"], "bug cases need at least one planted bug"
    if vars_["category"] in ("clean", "empty"):
        assert not vars_["planted_bugs"] and not vars_["expected_rules"]


@pytest.mark.linters
@pytest.mark.parametrize(("test", "vars_"), TESTS, ids=[t["id"] for t, _ in TESTS])
def test_expected_rules_match_the_real_linter(test, vars_):
    """Exactly the expected rule set: clean and empty files must have zero findings."""
    code = (CASES / vars_["file"]).read_text(encoding="utf-8")
    result = run_linters(code, language(vars_))
    assert result.linter_ok, result.error
    assert {f.rule for f in result.findings} == set(vars_["expected_rules"])
