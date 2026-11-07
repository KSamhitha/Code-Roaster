from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.main import app

client = TestClient(app)


def fake_response(text: str):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(input_tokens=100, output_tokens=50),
        model="claude-sonnet-5-5",
        stop_reason="end_turn",
        _request_id="req_test",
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
    assert r.json() == {"roast": "Your code is a crime scene."}

    mock_anthropic.assert_awaited_once()
    kwargs = mock_anthropic.call_args.kwargs
    assert kwargs["model"] == "claude-sonnet-5-5"
    prompt = kwargs["messages"][0]["content"]
    assert "var x = 1;" in prompt
    assert "Roast level: savage" in prompt
    assert "Language: javascript" in prompt
    assert "none yet" in prompt
    assert "{{" not in prompt


def test_roast_rejects_oversized_code(mock_anthropic):
    r = client.post(
        "/roast",
        json={"code": "x" * 20_001, "language": "python", "level": "mild"},
    )
    assert r.status_code == 413
    mock_anthropic.assert_not_awaited()
