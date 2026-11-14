import logging

import pytest
from pydantic import ValidationError

from app.linters import Finding
from app.schemas import RoastOutput
from app.verify import verify

FINDINGS = [
    Finding(tool="eslint", rule="no-var", line=2, column=3, message="Unexpected var.", severity="error"),
    Finding(tool="eslint", rule="eqeqeq", line=4, column=18, message="Expected '==='.", severity="error"),
]
LINE_COUNT = 6


def issue(**overrides):
    base = {
        "source": "opinion",
        "line": None,
        "rule": None,
        "title": "A title",
        "explanation": "Why.",
        "failing_input": None,
        "fix": "Do better.",
    }
    return {**base, **overrides}


def output(issues, score=5, bugs=5):
    return RoastOutput.model_validate(
        {
            "roast": "Short roast.",
            "score": score,
            "categories": {"bugs": bugs, "readability": 3, "naming": 2, "best_practices": 4},
            "issues": issues,
        }
    )


CRASH = issue(
    source="suspected",
    line=3,
    title="Off-by-one",
    failing_input="getUser([{id: 1}], 2) throws TypeError",
)


def test_valid_output_passes_through_unchanged():
    out = output([issue(source="linter", line=2, rule="no-var"), CRASH, issue(title="Naming")], score=7)
    verified, v = verify(out, FINDINGS, LINE_COUNT)
    assert verified == out
    assert v.model_dump() == {
        "dropped_invented_linter": 0,
        "dropped_bad_line": 0,
        "dropped_missing_input": 0,
        "dropped_bad_file": 0,
        "score_inconsistent": False,
        "category_inconsistent": False,
    }


@pytest.mark.parametrize(
    "bad",
    [
        issue(source="linter", line=2, rule="no-undef"),  # rule not in findings
        issue(source="linter", line=5, rule="no-var"),  # real rule, wrong line
        issue(source="linter", line=2, rule=None),  # missing rule
    ],
)
def test_invented_linter_issue_is_dropped_and_counted(bad, caplog):
    with caplog.at_level(logging.WARNING, logger="roaster.verify"):
        verified, v = verify(output([bad, issue(source="linter", line=4, rule="eqeqeq")], score=4), FINDINGS, 6)
    assert [i.rule for i in verified.issues] == ["eqeqeq"]
    assert v.dropped_invented_linter == 1
    assert "reason=invented_linter" in caplog.text


@pytest.mark.parametrize("missing", [None, "", "   "])
def test_suspected_without_failing_input_is_dropped_and_counted(missing, caplog):
    no_input = {**CRASH, "failing_input": missing}
    with caplog.at_level(logging.WARNING, logger="roaster.verify"):
        verified, v = verify(output([no_input], score=2), FINDINGS, LINE_COUNT)
    assert verified.issues == []
    assert v.dropped_missing_input == 1
    assert "reason=missing_input" in caplog.text


@pytest.mark.parametrize("line", [999, 0, -1, 7])
def test_line_outside_file_is_dropped(line, caplog):
    with caplog.at_level(logging.WARNING, logger="roaster.verify"):
        verified, v = verify(output([issue(line=line)], score=1), FINDINGS, LINE_COUNT)
    assert verified.issues == []
    assert v.dropped_bad_line == 1
    assert v.dropped_invented_linter == v.dropped_missing_input == 0
    assert "reason=bad_line" in caplog.text


def test_each_dropped_issue_is_counted_once_by_first_reason():
    # Bad line AND invented linter AND (for the second) missing input: still one drop each.
    bad = [issue(source="linter", line=999, rule="nope"), {**CRASH, "line": 999, "failing_input": None}]
    _, v = verify(output(bad, score=1), FINDINGS, LINE_COUNT)
    assert (v.dropped_bad_line, v.dropped_invented_linter, v.dropped_missing_input) == (2, 0, 0)


def test_low_score_with_suspected_crash_is_inconsistent(caplog):
    with caplog.at_level(logging.WARNING, logger="roaster.verify"):
        verified, v = verify(output([CRASH], score=1), FINDINGS, LINE_COUNT)
    assert v.score_inconsistent is True
    assert verified.score == 1  # flagged, never changed
    assert "verify_score_inconsistent score=1" in caplog.text


@pytest.mark.parametrize(
    ("issues", "score", "inconsistent"),
    [
        ([], 0, False),
        ([], 3, False),
        ([], 4, True),
        ([issue(source="linter", line=2, rule="no-var")], 2, False),
        ([issue(source="linter", line=2, rule="no-var")], 6, False),
        ([issue(source="linter", line=2, rule="no-var")], 1, True),
        ([issue(source="linter", line=2, rule="no-var")], 7, True),
        ([CRASH], 5, False),
        ([CRASH], 10, False),
        ([CRASH], 4, True),
    ],
)
def test_scoring_guide(issues, score, inconsistent):
    _, v = verify(output(issues, score=score), FINDINGS, LINE_COUNT)
    assert v.score_inconsistent is inconsistent


def test_score_is_checked_against_surviving_issues_only():
    # The only suspected issue is dropped, so score 1 with no remaining issues is consistent.
    _, v = verify(output([{**CRASH, "failing_input": None}], score=1), FINDINGS, LINE_COUNT)
    assert v.score_inconsistent is False


# --- category check (Day 3 follow-up 4) ------------------------------------------------------


def test_high_bugs_category_without_bug_issues_is_inconsistent(caplog):
    with caplog.at_level(logging.WARNING, logger="roaster.verify"):
        verified, v = verify(output([issue(title="Naming")], score=2, bugs=5), FINDINGS, LINE_COUNT)
    assert v.category_inconsistent is True
    assert verified.categories.bugs == 5  # flagged, never changed
    assert "verify_category_inconsistent bugs=5" in caplog.text


@pytest.mark.parametrize(
    ("issues", "bugs", "inconsistent"),
    [
        ([], 0, False),
        ([], 2, False),
        ([], 3, True),
        ([issue(title="Naming")], 10, True),
        ([issue(source="linter", line=2, rule="no-var")], 5, False),
        ([CRASH], 9, False),
        # The bug issue was dropped by verification, so it can't back up bugs=5.
        ([{**CRASH, "failing_input": None}], 5, True),
    ],
)
def test_bugs_category_needs_surviving_bug_issues(issues, bugs, inconsistent):
    _, v = verify(output(issues, score=3, bugs=bugs), FINDINGS, LINE_COUNT)
    assert v.category_inconsistent is inconsistent


# --- schema validation ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "patch",
    [
        {"score": 11},
        {"score": -1},
        {"categories": {"bugs": 11, "readability": 0, "naming": 0, "best_practices": 0}},
        {"issues": [issue(source="bug")]},
        {"roast": "word " * 151},
        {"extra": "field"},
    ],
)
def test_schema_rejects_bad_output(patch):
    data = output([]).model_dump() | patch
    with pytest.raises(ValidationError):
        RoastOutput.model_validate(data)


def test_prompt_asks_for_fewer_words_than_the_hard_limit():
    from app.prompts import load_template
    from app.schemas import MAX_ROAST_WORDS, TARGET_ROAST_WORDS

    assert TARGET_ROAST_WORDS < MAX_ROAST_WORDS
    assert f"about {TARGET_ROAST_WORDS} words" in load_template("roast_rules")


def test_schema_accepts_exactly_150_words():
    data = output([]).model_dump() | {"roast": "word " * 150}
    assert RoastOutput.model_validate(data).roast
