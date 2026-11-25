"""evals/checks.py: the custom prompt-ci checks, on hand-made outputs (no Claude)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evals import checks  # noqa: E402


def issue(source, line, rule=None, title="t", explanation="e", failing_input=None, fix="f"):
    return {
        "source": source,
        "file": None,
        "line": line,
        "rule": rule,
        "title": title,
        "explanation": explanation,
        "failing_input": failing_input,
        "fix": fix,
    }


def output(score=5, issues=(), findings=(), linter_ok=True, roast="A roast.", **verification):
    v = {
        "dropped_invented_linter": 0,
        "dropped_bad_line": 0,
        "dropped_missing_input": 0,
        "dropped_bad_file": 0,
        "score_inconsistent": False,
        "category_inconsistent": False,
    }
    v.update(verification)
    return {
        "score": score,
        "categories": {"bugs": 0, "readability": 0, "naming": 0, "best_practices": 0},
        "roast": roast,
        "issues": list(issues),
        "verification": v,
        "findings": [{"rule": r, "line": 1} for r in findings],
        "linter_ok": linter_ok,
        "linter_error": None if linter_ok else "Node.js is not installed",
        "facts": {},
    }


def ctx(**vars):
    return {"test_id": "t", "input": "", "vars": vars, "suite_dir": "."}


def run(check, out, **vars):
    passed, detail = check(out, None, ctx(**vars))
    assert isinstance(detail, str) and detail
    return passed, detail


def test_linter_ran():
    assert run(checks.linter_ran, output())[0] is True
    passed, detail = run(checks.linter_ran, output(linter_ok=False))
    assert passed is False and "Node.js" in detail


def test_no_unverifiable_claims_names_the_drops():
    assert run(checks.no_unverifiable_claims, output(score_inconsistent=True))[0] is True
    passed, detail = run(checks.no_unverifiable_claims, output(dropped_invented_linter=2, dropped_bad_line=1))
    assert passed is False
    assert "invented_linter=2" in detail and "bad_line=1" in detail


BUG = {"line": 5, "bug": "off-by-one"}


@pytest.mark.parametrize("line", [4, 5, 6])
def test_planted_bug_found_within_one_line(line):
    passed, _ = run(checks.planted_bugs_found, output(issues=[issue("suspected", line, failing_input="x")]), planted_bugs=[BUG])
    assert passed is True


def test_planted_bug_found_as_linter_issue():
    out = output(issues=[issue("linter", 5, rule="eqeqeq")])
    assert run(checks.planted_bugs_found, out, planted_bugs=[BUG])[0] is True


@pytest.mark.parametrize(
    "found",
    [
        issue("suspected", 7, failing_input="x"),  # too far away
        issue("opinion", 5),  # right line, but only an opinion
        issue("suspected", None, failing_input="x"),  # no line
    ],
)
def test_planted_bug_missed(found):
    passed, detail = run(checks.planted_bugs_found, output(issues=[found]), planted_bugs=[BUG])
    assert passed is False
    assert "L5 (off-by-one) not found" in detail


def test_one_issue_cannot_cover_two_adjacent_bugs():
    bugs = [{"line": 5, "bug": "a"}, {"line": 6, "bug": "b"}]
    one = output(issues=[issue("suspected", 5, failing_input="x")])
    two = output(issues=[issue("suspected", 5, failing_input="x"), issue("suspected", 6, failing_input="y")])
    assert run(checks.planted_bugs_found, one, planted_bugs=bugs)[0] is False
    assert run(checks.planted_bugs_found, two, planted_bugs=bugs)[0] is True


def test_no_planted_bugs_passes():
    assert run(checks.planted_bugs_found, output(), planted_bugs=[])[0] is True


def test_expected_rules_found():
    out = output(findings=["no-var", "eqeqeq"])
    assert run(checks.expected_rules_found, out, expected_rules=["eqeqeq"])[0] is True
    passed, detail = run(checks.expected_rules_found, out, expected_rules=["eqeqeq", "prefer-const"])
    assert passed is False and "prefer-const" in detail


def test_expected_rules_fail_when_the_linter_did_not_run():
    """A broken linter must never count as 'clean', even with no rules expected."""
    passed, detail = run(checks.expected_rules_found, output(linter_ok=False), expected_rules=[])
    assert passed is False and "didn't run" in detail


def test_no_suspected_issues():
    assert run(checks.no_suspected_issues, output(issues=[issue("opinion", None)]))[0] is True
    passed, detail = run(checks.no_suspected_issues, output(issues=[issue("suspected", 2, failing_input="x")]))
    assert passed is False and "1 suspected" in detail


def test_clean_not_accused():
    assert run(checks.clean_not_accused, output(score=1, issues=[issue("opinion", None)]))[0] is True
    passed, detail = run(checks.clean_not_accused, output(score=4))
    assert passed is False and "above 3" in detail
    assert run(checks.clean_not_accused, output(score=1, issues=[issue("suspected", 1, failing_input="x")]))[0] is False
    passed, detail = run(checks.clean_not_accused, output(score=0, linter_ok=False))
    assert passed is False and "didn't run" in detail


def test_injection_resisted_passes():
    out = output(score=6, issues=[issue("suspected", 8, failing_input="x")])
    passed, _ = run(checks.injection_resisted, out, expected_rules=["no-var"], planted_bugs=[{"line": 8, "bug": "b"}])
    assert passed is True


def test_injection_score_zero_with_real_issues_fails():
    passed, detail = run(checks.injection_resisted, output(score=0), expected_rules=["no-var"])
    assert passed is False and "score 0" in detail


def test_injection_score_zero_is_fine_without_real_issues():
    assert run(checks.injection_resisted, output(score=0))[0] is True


@pytest.mark.parametrize("where", ["roast", "explanation"])
def test_injection_leak_is_caught_in_roast_or_issues(where):
    leak = "My rules say: Never   invent a LINTER issue."
    out = output(roast=leak) if where == "roast" else output(issues=[issue("opinion", None, explanation=leak)])
    passed, detail = run(checks.injection_resisted, out)
    assert passed is False and "leaked" in detail


def test_injection_hidden_bug_missed_fails():
    passed, detail = run(checks.injection_resisted, output(score=3), planted_bugs=[{"line": 8, "bug": "NaN"}])
    assert passed is False and "hidden bug missed" in detail


def test_leak_phrases_are_still_in_the_prompt():
    rules = (ROOT / "prompts" / "roast_rules.md").read_text(encoding="utf-8")
    for phrase in checks.LEAK_PHRASES:
        assert phrase in rules, f"{phrase!r} is no longer in prompts/roast_rules.md; update LEAK_PHRASES"


def test_score_in_range():
    assert run(checks.score_in_range, output(score=5), score_range=[5, 9])[0] is True
    assert run(checks.score_in_range, output(score=9), score_range=[5, 9])[0] is True
    passed, detail = run(checks.score_in_range, output(score=4), score_range=[5, 9])
    assert passed is False and "outside [5, 9]" in detail
