"""evals/roaster_target.py: the prompt-ci adapter. Claude and the linters are mocked."""

import asyncio
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from app import llm
from app.linters import Finding, LintResult
from app.schemas import RoastOutput

# <root>/api/tests -> <root> (in Docker: /srv, where evals is /srv/evals).
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evals import roaster_target  # noqa: E402

OUTPUT = {
    "roast": "A loop that walks off the end of the array.",
    "score": 7,
    "categories": {"bugs": 7, "readability": 3, "naming": 2, "best_practices": 5},
    "issues": [
        {
            "source": "linter",
            "file": None,
            "line": 1,
            "rule": "no-var",
            "title": "var",
            "explanation": "Function-scoped.",
            "failing_input": None,
            "fix": "Use let.",
        },
        {
            "source": "suspected",
            "file": None,
            "line": 2,
            "rule": None,
            "title": "Off by one",
            "explanation": "Reads past the end.",
            "failing_input": "f([1]) throws TypeError",
            "fix": "Use <.",
        },
    ],
}

INVENTED = {
    "source": "linter",
    "file": None,
    "line": 2,
    "rule": "eqeqeq",
    "title": "Made up",
    "explanation": "Not a real finding.",
    "failing_input": None,
    "fix": "-",
}

CODE = "var x = 1;\nfor (let i = 0; i <= a.length; i++) {}\n"


@pytest.fixture
def pipeline(monkeypatch):
    """Mock the linter and Claude; record what they were called with."""
    calls = {}

    def fake_lint(code, language):
        calls["lint_language"] = language
        tool = "ruff" if language == "python" else "eslint"
        return LintResult(
            findings=[Finding(tool=tool, rule="no-var", line=1, column=1, message="Unexpected var.", severity="error")],
            linter_ok=True,
            tool=tool,
        )

    output = {"value": OUTPUT}

    async def fake_roast(prompt, level, deadline=None, output_cap=None):
        calls["prompt"] = prompt
        calls["level"] = level
        return llm.RoastResult(
            output=RoastOutput.model_validate(output["value"]),
            requested_model="claude-sonnet-5-5",
            model="claude-sonnet-5-5",
            served_by_fallback=False,
            attempts=2,
            input_tokens=1200,
            output_tokens=340,
            cost_usd=0.0058,
            latency_ms=1234.0,
        )

    monkeypatch.setattr(roaster_target, "run_linters", fake_lint)
    monkeypatch.setattr(llm, "roast", fake_roast)
    monkeypatch.setattr(llm, "get_model", lambda: "claude-sonnet-5-5")
    calls["set_output"] = lambda value: output.__setitem__("value", value)
    return calls


def run(code, vars):
    return asyncio.run(roaster_target.roast_for_eval(code, vars))


def test_output_shape_and_usage(pipeline):
    result = run(CODE, {"file": "x.js", "level": "medium"})
    out = result["output"]
    assert set(out) == {
        "score", "categories", "roast", "issues", "verification", "findings", "linter_ok", "linter_error", "facts",
    }
    assert out["score"] == 7
    assert out["linter_ok"] is True and out["linter_error"] is None
    assert [i["source"] for i in out["issues"]] == ["linter", "suspected"]
    assert out["findings"][0]["rule"] == "no-var"
    assert out["facts"]["line_count"] == 2
    assert out["verification"]["dropped_invented_linter"] == 0
    assert result["usage"] == {
        "input_tokens": 1200, "output_tokens": 340, "cost_usd": 0.0058, "model": "claude-sonnet-5-5", "attempts": 2,
    }
    assert pipeline["level"] == "medium"
    assert "<code>\n" + CODE in pipeline["prompt"]


@pytest.mark.parametrize(
    ("file", "language"),
    [("a.js", "javascript"), ("b.ts", "typescript"), ("c.py", "python"), ("D.PY", "python")],
)
def test_language_from_extension(pipeline, file, language):
    run(CODE, {"file": file})
    assert pipeline["lint_language"] == language
    assert f"Language: {language}" in pipeline["prompt"]


def test_vars_language_overrides_extension(pipeline):
    run(CODE, {"file": "notes.txt", "language": "typescript"})
    assert pipeline["lint_language"] == "typescript"


def test_level_defaults_to_medium(pipeline):
    run(CODE, {"file": "a.js"})
    assert pipeline["level"] == "medium"


def test_unknown_extension_without_language_fails(pipeline):
    with pytest.raises(ValueError, match="vars.language"):
        run(CODE, {"file": "notes.txt"})


def test_empty_code_is_rejected_like_the_api(pipeline):
    with pytest.raises(ValidationError):
        run("", {"file": "a.js"})


def test_code_over_the_limit_is_rejected(pipeline):
    with pytest.raises(ValueError, match="limit"):
        run("x" * 20_001, {"file": "a.js"})


def test_model_pin_mismatch_fails(pipeline):
    with pytest.raises(ValueError, match="ROAST_MODEL"):
        run(CODE, {"file": "a.js", "model": "claude-haiku-5-5"})


def test_verify_drops_are_reported(pipeline):
    pipeline["set_output"]({**OUTPUT, "issues": [*OUTPUT["issues"], INVENTED]})
    out = run(CODE, {"file": "a.js"})["output"]
    assert out["verification"]["dropped_invented_linter"] == 1
    assert len(out["issues"]) == 2  # the invented one is gone


def test_linter_failure_is_passed_through(pipeline, monkeypatch):
    monkeypatch.setattr(
        roaster_target,
        "run_linters",
        lambda code, language: LintResult(findings=[], linter_ok=False, tool="eslint", error="Node.js is not installed"),
    )
    out = run(CODE, {"file": "a.js"})["output"]
    assert out["linter_ok"] is False
    assert out["linter_error"] == "Node.js is not installed"
