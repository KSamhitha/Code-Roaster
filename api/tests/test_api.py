from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import llm, main
from app.linters import Finding, LintResult
from app.main import app

client = TestClient(app)


def fake_response(text: str, model: str = "claude-sonnet-5-5", iterations=None, stop_reason="end_turn"):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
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
    create = AsyncMock(return_value=fake_response("Your code is a crime scene."))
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

    mock_anthropic.assert_awaited_once()
    kwargs = mock_anthropic.call_args.kwargs
    assert kwargs["model"] == "claude-sonnet-5-5"
    prompt = kwargs["messages"][0]["content"]
    assert "var x = 1;" in prompt
    assert "Roast level: savage" in prompt
    assert "Language: javascript" in prompt
    assert "line 1, col 1: [no-var] Unexpected var." in prompt
    assert "Indentation: none" in prompt
    assert "{{" not in prompt


def test_roast_reports_fallback_model(mock_anthropic, caplog):
    mock_anthropic.return_value = fake_response(
        "Roasted by the understudy.",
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
    resp = fake_response("", iterations=[SimpleNamespace(type="fallback_message")], stop_reason="refusal")
    assert llm.served_by_fallback(resp) is False


def test_roast_rejects_oversized_code(mock_anthropic):
    r = client.post(
        "/roast",
        json={"code": "x" * 20_001, "language": "python", "level": "mild"},
    )
    assert r.status_code == 413
    mock_anthropic.assert_not_awaited()
