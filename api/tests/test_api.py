from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import llm, main
from app.linters import Finding, LintResult
from app.main import app

client = TestClient(app)


VALID_OUTPUT = {
    "roast": "Your code is a crime scene.",
    "score": 4,
    "categories": {"bugs": 2, "readability": 3, "naming": 1, "best_practices": 5},
    "issues": [
        {
            "source": "linter",
            "file": None,
            "line": 1,
            "rule": "no-var",
            "title": "var in 2026",
            "explanation": "var is function-scoped.",
            "failing_input": None,
            "fix": "Use const.",
        }
    ],
}


def tool_call(tool_input, tool_id="toolu_1"):
    return SimpleNamespace(type="tool_use", id=tool_id, name="submit_roast", input=tool_input)


def fake_response(
    tool_input=VALID_OUTPUT, model: str = "claude-sonnet-5-5", iterations=None, stop_reason="tool_use", content=None
):
    return SimpleNamespace(
        content=content if content is not None else [tool_call(tool_input)],
        usage=SimpleNamespace(input_tokens=100, output_tokens=50, iterations=iterations),
        model=model,
        stop_reason=stop_reason,
        _request_id="req_test",
    )


FAKE_LINT = LintResult(
    findings=[Finding(tool="eslint", rule="no-var", line=1, column=1, message="Unexpected var.", severity="error")],
    linter_ok=True,
    tool="eslint",
)


@pytest.fixture
def mock_anthropic(monkeypatch):
    create = AsyncMock(return_value=fake_response())
    fake_client = SimpleNamespace(
        messages=SimpleNamespace(create=create),
        beta=SimpleNamespace(messages=SimpleNamespace(create=create)),
    )
    monkeypatch.setattr(llm, "get_client", lambda: fake_client)
    monkeypatch.setenv("ROAST_MODEL", "claude-sonnet-5-5")
    # Keep these tests independent of the real linters (those are covered in test_linters.py).
    monkeypatch.setattr(main, "run_linters", lambda code, language: FAKE_LINT)
    return create


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_roast_returns_roast_and_fills_prompt(mock_anthropic):
    r = client.post(
        "/roast",
        json={"code": "var x = 1;", "language": "javascript", "level": "savage"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["roast"] == "Your code is a crime scene."
    assert body["linter_ok"] is True
    assert body["linter"] == "eslint"
    assert body["linter_error"] is None
    assert body["findings"][0]["rule"] == "no-var"
    assert body["facts"]["line_count"] == 1
    assert body["model"] == "claude-sonnet-5-5"
    assert body["served_by_fallback"] is False
    assert body["usage"]["attempts"] == 1

    mock_anthropic.assert_awaited_once()
    kwargs = mock_anthropic.call_args.kwargs
    assert kwargs["model"] == "claude-sonnet-5-5"
    assert [t["name"] for t in kwargs["tools"]] == ["submit_roast"]
    assert "temperature" not in kwargs
    prompt = kwargs["messages"][0]["content"]
    assert "var x = 1;" in prompt
    assert "Roast level: savage" in prompt
    assert "Language: javascript" in prompt
    assert "line 1, col 1: [no-var] Unexpected var." in prompt
    assert "Indentation: none" in prompt
    assert "{{" not in prompt


def test_roast_reports_fallback_model(mock_anthropic, caplog):
    mock_anthropic.return_value = fake_response(
        model="claude-opus-5",
        iterations=[SimpleNamespace(type="message"), SimpleNamespace(type="fallback_message")],
    )
    with caplog.at_level("INFO", logger="roaster.llm"):
        r = client.post("/roast", json={"code": "let x = 1", "language": "javascript", "level": "mild"})
    assert r.status_code == 200
    body = r.json()
    assert body["model"] == "claude-opus-5"
    assert body["served_by_fallback"] is True

    log = next(rec.getMessage() for rec in caplog.records if "llm_call" in rec.getMessage())
    assert "requested_model=claude-sonnet-5-5" in log
    assert "model=claude-opus-5 " in log
    assert "served_by_fallback=True" in log
    # Priced as claude-opus-5 ($5/$25 per MTok), not ROAST_MODEL: 100*5/1e6 + 50*25/1e6
    assert "cost_usd=0.001750" in log


def test_roast_still_works_when_linter_unavailable(mock_anthropic, monkeypatch):
    down = LintResult(findings=[], linter_ok=False, tool="eslint", error="eslint timed out after 15s")
    monkeypatch.setattr(main, "run_linters", lambda code, language: down)
    r = client.post("/roast", json={"code": "let x = 1", "language": "javascript", "level": "mild"})
    assert r.status_code == 200
    body = r.json()
    assert body["linter_ok"] is False
    assert body["linter_error"] == "eslint timed out after 15s"
    prompt = mock_anthropic.call_args.kwargs["messages"][0]["content"]
    assert "Linter unavailable for this request" in prompt
    assert "No issues found" not in prompt


def test_fallback_that_also_refused_is_not_served_by_fallback():
    resp = fake_response(content=[], iterations=[SimpleNamespace(type="fallback_message")], stop_reason="refusal")
    assert llm.served_by_fallback(resp) is False


def test_roast_rejects_oversized_code(mock_anthropic):
    r = client.post(
        "/roast",
        json={"code": "x" * 20_001, "language": "python", "level": "mild"},
    )
    assert r.status_code == 413
    assert r.json() == {"error": "Code is too long (max 20,000 characters)."}
    mock_anthropic.assert_not_awaited()


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"code": "x", "language": "ruby", "level": "mild"}, "language: Input should be"),
        ({"code": "x", "language": "python"}, "level: Field required"),
        ({"code": "", "language": "python", "level": "mild"}, "code: String should have at least 1 character"),
    ],
)
def test_validation_errors_use_the_error_shape(mock_anthropic, body, expected):
    r = client.post("/roast", json=body)
    assert r.status_code == 422
    assert list(r.json()) == ["error"]
    assert r.json()["error"].startswith(expected)
    mock_anthropic.assert_not_awaited()


def test_malformed_json_uses_the_error_shape():
    r = client.post("/roast", content=b"{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    assert list(r.json()) == ["error"]


def test_unknown_route_uses_the_error_shape():
    r = client.get("/nope")
    assert r.status_code == 404
    assert r.json() == {"error": "Not Found"}


# --- structured output ---------------------------------------------------------------------

ROAST_REQ = {"code": "var x = 1;", "language": "javascript", "level": "medium"}


def test_valid_structured_output_passes_through_unchanged(mock_anthropic):
    r = client.post("/roast", json=ROAST_REQ)
    assert r.status_code == 200
    body = r.json()
    for key in ("roast", "score", "categories", "issues"):
        assert body[key] == VALID_OUTPUT[key]
    assert body["verification"] == {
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
        fake_response({**VALID_OUTPUT, "score": "very bad"}),  # wrong type
        fake_response({"roast": "no other fields"}),  # missing fields
        fake_response("{not json"),  # input that isn't a JSON object
        fake_response(content=[SimpleNamespace(type="text", text="Here is my roast!")], stop_reason="end_turn"),
    ],
)
def test_invalid_output_twice_returns_502(mock_anthropic, bad):
    mock_anthropic.return_value = bad
    r = client.post("/roast", json=ROAST_REQ)
    assert r.status_code == 502
    assert "invalid roast twice" in r.json()["error"]
    assert mock_anthropic.await_count == 2


def test_invalid_then_valid_succeeds_on_retry(mock_anthropic, caplog):
    bad = fake_response(content=[tool_call({**VALID_OUTPUT, "score": 42}, tool_id="toolu_bad")])
    mock_anthropic.side_effect = [bad, fake_response()]
    with caplog.at_level("INFO", logger="roaster.llm"):
        r = client.post("/roast", json=ROAST_REQ)
    assert r.status_code == 200
    body = r.json()
    assert body["score"] == VALID_OUTPUT["score"]
    assert body["usage"]["attempts"] == 2
    assert body["usage"]["input_tokens"] == 200  # summed over both calls

    # The retry carries the first answer and the validation error as an error tool_result.
    messages = mock_anthropic.call_args.kwargs["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]
    result = messages[2]["content"][0]
    assert result["type"] == "tool_result"
    assert result["tool_use_id"] == "toolu_bad"
    assert result["is_error"] is True
    assert "score" in result["content"] and "less than or equal to 10" in result["content"]

    assert len([rec for rec in caplog.records if "llm_call" in rec.getMessage()]) == 2
    assert "structured_output_invalid attempt=1" in caplog.text


def test_missing_tool_call_is_retried_with_text_message(mock_anthropic):
    text_only = fake_response(content=[SimpleNamespace(type="text", text="Roast!")], stop_reason="end_turn")
    mock_anthropic.side_effect = [text_only, fake_response()]
    r = client.post("/roast", json=ROAST_REQ)
    assert r.status_code == 200
    retry = mock_anthropic.call_args.kwargs["messages"][2]
    assert retry["role"] == "user"
    assert "no submit_roast tool call" in retry["content"]


def test_verification_runs_on_api_output(mock_anthropic):
    invented = {**VALID_OUTPUT["issues"][0], "rule": "no-undef"}
    far_line = {**VALID_OUTPUT["issues"][0], "source": "opinion", "rule": None, "line": 999}
    mock_anthropic.return_value = fake_response({**VALID_OUTPUT, "issues": [invented, far_line], "score": 9})
    body = client.post("/roast", json=ROAST_REQ).json()
    assert body["issues"] == []
    assert body["verification"] == {
        "dropped_invented_linter": 1,
        "dropped_bad_line": 1,
        "dropped_missing_input": 0,
        "dropped_bad_file": 0,
        "score_inconsistent": True,
        "category_inconsistent": False,
    }
    assert body["findings"][0]["rule"] == "no-var"  # real findings are untouched


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("claude-sonnet-5-5", {"type": "auto", "disable_parallel_tool_use": True}),
        ("claude-opus-5-5", {"type": "auto", "disable_parallel_tool_use": True}),
        ("claude-opus-5", {"type": "tool", "name": "submit_roast", "disable_parallel_tool_use": True}),
    ],
)
def test_tool_choice_forced_only_where_the_model_allows_it(mock_anthropic, monkeypatch, model, expected):
    monkeypatch.setenv("ROAST_MODEL", model)
    mock_anthropic.return_value = fake_response(model=model)
    assert client.post("/roast", json=ROAST_REQ).status_code == 200
    assert mock_anthropic.call_args.kwargs["tool_choice"] == expected


def test_refusal_returns_422(mock_anthropic):
    mock_anthropic.return_value = fake_response(content=[], stop_reason="refusal")
    r = client.post("/roast", json=ROAST_REQ)
    assert r.status_code == 422
    assert r.json() == {"error": "The model declined to roast this code."}
    mock_anthropic.assert_awaited_once()
