"""Output caps: separate max_tokens for snippet and repo roasts, and a response cut off at
max_tokens is invalid output (retried once, then 502), never parsed as a partial roast."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import github, llm, main
from app.github import RepoFile, RepoSnapshot
from app.linters import LintResult
from app.main import app

client = TestClient(app)
PASTE = {"code": "let x = 1;", "language": "javascript", "level": "mild"}
REPO = {"repo_url": "https://github.com/octo/hello", "level": "mild"}
VALID_OUTPUT = {
    "roast": "Fine.",
    "score": 1,
    "categories": {"bugs": 0, "readability": 1, "naming": 1, "best_practices": 1},
    "issues": [],
}


def response(stop_reason="tool_use", content=None, tool_input=VALID_OUTPUT):
    if content is None:
        content = [SimpleNamespace(type="tool_use", id="toolu_1", name="submit_roast", input=tool_input)]
    return SimpleNamespace(
        content=content,
        usage=SimpleNamespace(input_tokens=100, output_tokens=50, iterations=None),
        model="claude-sonnet-5-5",
        stop_reason=stop_reason,
        _request_id="req_test",
    )


@pytest.fixture
def claude(monkeypatch):
    create = AsyncMock(return_value=response())
    fake = SimpleNamespace(
        messages=SimpleNamespace(create=create), beta=SimpleNamespace(messages=SimpleNamespace(create=create))
    )
    monkeypatch.setattr(llm, "get_client", lambda: fake)
    monkeypatch.setenv("ROAST_MODEL", "claude-sonnet-5-5")
    monkeypatch.delenv("MAX_TOKENS", raising=False)
    monkeypatch.delenv("REPO_MAX_TOKENS", raising=False)
    monkeypatch.setattr(
        main, "run_linters", lambda code, language, path=None: LintResult(findings=[], linter_ok=True, tool="eslint")
    )
    files = [RepoFile(path="index.js", language="javascript", code="let a = 1;\n")]
    monkeypatch.setattr(
        github,
        "fetch_repo",
        AsyncMock(side_effect=lambda ref: RepoSnapshot(ref=ref, branch="main", files=files, skipped={}, tree_truncated=False)),
    )
    return create


# --- separate caps ---------------------------------------------------------------------------------


def test_snippet_and_repo_roasts_use_their_own_caps(claude):
    assert client.post("/roast", json=PASTE).status_code == 200
    assert claude.call_args.kwargs["max_tokens"] == 5000
    assert client.post("/roast-repo", json=REPO).status_code == 200
    assert claude.call_args.kwargs["max_tokens"] == 14000


def test_caps_come_from_env(claude, monkeypatch):
    monkeypatch.setenv("MAX_TOKENS", "3000")
    monkeypatch.setenv("REPO_MAX_TOKENS", "9000")
    client.post("/roast", json=PASTE)
    assert claude.call_args.kwargs["max_tokens"] == 3000
    client.post("/roast-repo", json=REPO)
    assert claude.call_args.kwargs["max_tokens"] == 9000


@pytest.mark.parametrize("bad", ["0", "-5", "lots"])
def test_invalid_cap_falls_back_to_default(monkeypatch, bad):
    monkeypatch.setenv("MAX_TOKENS", bad)
    monkeypatch.setenv("REPO_MAX_TOKENS", bad)
    assert llm.max_tokens() == 5000
    assert llm.repo_max_tokens() == 14000


# --- cut off at max_tokens -------------------------------------------------------------------------


def test_cut_off_response_is_retried_even_if_its_input_validates(claude):
    # The partial input would pass validation (e.g. the issues list stopped early). It must not be used.
    claude.side_effect = [response(stop_reason="max_tokens"), response()]
    r = client.post("/roast", json=PASTE)
    assert r.status_code == 200
    assert r.json()["usage"]["attempts"] == 2

    retry_messages = claude.call_args_list[1].kwargs["messages"]
    feedback = retry_messages[-1]["content"][0]
    assert feedback["type"] == "tool_result"
    assert feedback["tool_use_id"] == "toolu_1"
    assert feedback["is_error"] is True
    assert "cut off (max_tokens)" in feedback["content"]


def test_cut_off_twice_is_a_502_never_a_partial_roast(claude):
    claude.return_value = response(stop_reason="max_tokens")
    r = client.post("/roast", json=PASTE)
    assert r.status_code == 502
    assert "cut off (max_tokens)" in r.json()["error"]
    assert "roast" not in r.json()
    assert claude.await_count == 2


def test_cut_off_repo_roast_is_a_502_too(claude):
    claude.return_value = response(stop_reason="max_tokens")
    r = client.post("/roast-repo", json=REPO)
    assert r.status_code == 502
    assert "cut off (max_tokens)" in r.json()["error"]


def test_cut_off_before_the_tool_call_says_cut_off():
    text_only = response(stop_reason="max_tokens", content=[SimpleNamespace(type="text", text="Let me think...")])
    output, error, tool_use_id = llm.parse_roast(text_only)
    assert output is None
    assert "cut off (max_tokens)" in error
    assert tool_use_id is None


# --- timeout estimate follows the cap ---------------------------------------------------------------


def test_timeout_estimate_uses_the_calls_cap():
    messages = [{"role": "user", "content": "x" * 3000}]
    snippet = llm.timed_out_call_cost("claude-sonnet-5-5", messages, llm.max_tokens())
    repo = llm.timed_out_call_cost("claude-sonnet-5-5", messages, llm.repo_max_tokens())
    prompt_tokens = -(-(len(json.dumps(messages)) + len(json.dumps(llm.ROAST_TOOL))) // 3)
    assert snippet == pytest.approx((prompt_tokens * 2 + 5000 * 10) / 1_000_000)
    assert repo - snippet == pytest.approx(9000 * 10 / 1_000_000)
