"""Per-request deadline: no Claude call starts too close to it, the SDK retries at most once (and
only when the retry fits), a timeout returns 504, and timed-out calls still count toward the daily
budget. Claude is mocked with slow fakes; deadlines are shrunk to fractions of a second."""

import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient

from app import llm, main, usage
from app.linters import LintResult
from app.main import app

PASTE = {"code": "let x = 1;", "language": "javascript", "level": "mild"}
TIMEOUT_BODY = {"error": "The roast took too long, please try again."}
VALID_OUTPUT = {
    "roast": "Fine.",
    "score": 1,
    "categories": {"bugs": 0, "readability": 1, "naming": 1, "best_practices": 1},
    "issues": [],
}


def response(tool_input=VALID_OUTPUT):
    return SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", id="toolu_1", name="submit_roast", input=tool_input)],
        usage=SimpleNamespace(input_tokens=100, output_tokens=50, iterations=None),
        model="claude-sonnet-5-5",
        stop_reason="tool_use",
        _request_id="req_test",
    )


class FakeClaude:
    """Each create() call sleeps for the next delay in `delays`, then returns the next response."""

    def __init__(self, delays, responses=None):
        self.delays = list(delays)
        self.responses = list(responses or [])
        self.create = AsyncMock(side_effect=self._create)
        self.messages = SimpleNamespace(create=self.create)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))
        self.with_options_calls: list[dict] = []

    async def _create(self, **kwargs):
        await asyncio.sleep(self.delays.pop(0))
        return self.responses.pop(0) if self.responses else response()

    def with_options(self, **kwargs):
        self.with_options_calls.append(kwargs)
        return self


@pytest.fixture
def fast_deadlines(monkeypatch):
    """Scale everything down: 0.5s deadline, no call starts with < 0.1s left."""
    monkeypatch.setenv("ROAST_MODEL", "claude-sonnet-5-5")
    monkeypatch.setenv("ROAST_DEADLINE_SECONDS", "0.5")
    monkeypatch.setenv("REPO_ROAST_DEADLINE_SECONDS", "0.5")
    monkeypatch.setattr(llm, "MIN_CALL_SECONDS", 0.1)
    monkeypatch.setattr(llm, "RETRY_BACKOFF_ALLOWANCE_SECONDS", 0.0)
    monkeypatch.setattr(main, "run_linters", lambda code, language: LintResult(findings=[], linter_ok=True, tool="eslint"))


def use(monkeypatch, fake: FakeClaude) -> FakeClaude:
    monkeypatch.setattr(llm, "get_client", lambda: fake)
    return fake


def test_slow_claude_call_returns_504_at_the_deadline(fast_deadlines, monkeypatch):
    fake = use(monkeypatch, FakeClaude(delays=[30]))
    start = time.monotonic()
    r = TestClient(app).post("/roast", json=PASTE)
    elapsed = time.monotonic() - start

    assert r.status_code == 504
    assert r.json() == TIMEOUT_BODY
    assert elapsed < 2  # cut off at the 0.5s deadline, not after the 30s call
    fake.create.assert_awaited_once()


def test_timed_out_call_still_counts_toward_the_budget(fast_deadlines, monkeypatch):
    use(monkeypatch, FakeClaude(delays=[30]))
    monkeypatch.setenv("DAILY_BUDGET_USD", "0.05")
    c = TestClient(app)
    assert c.post("/roast", json=PASTE).status_code == 504

    # Worst case: the whole prompt plus the full snippet output cap (5k x $10/M = $0.05 alone),
    # charged for 2 requests here (the call ran past its per-request timeout, so a retry may have run).
    assert usage.tracker.cost_today >= 2 * llm.max_tokens() * 10 / 1_000_000
    assert usage.tracker.llm_timeouts == 1
    assert usage.tracker.llm_calls == 1
    # That charge used up the $0.05 budget, so the next request never reaches Claude.
    r = c.post("/roast", json=PASTE)
    assert r.status_code == 503


def test_no_second_attempt_when_the_deadline_is_near(fast_deadlines, monkeypatch):
    # Attempt 1 returns invalid output after 0.45s; only 0.05s is left (< 0.1s), so no attempt 2.
    invalid = response({"roast": "x"})
    fake = use(monkeypatch, FakeClaude(delays=[0.45, 0], responses=[invalid, response()]))
    r = TestClient(app).post("/roast", json=PASTE)

    assert r.status_code == 504
    assert r.json() == TIMEOUT_BODY
    fake.create.assert_awaited_once()
    # The completed first attempt was billed and is counted ($0.0007 for 100 in / 50 out).
    assert usage.tracker.cost_today == pytest.approx(0.0007)
    assert usage.tracker.llm_timeouts == 0


def test_second_attempt_runs_when_there_is_time(fast_deadlines, monkeypatch):
    invalid = response({"roast": "x"})
    fake = use(monkeypatch, FakeClaude(delays=[0, 0], responses=[invalid, response()]))
    r = TestClient(app).post("/roast", json=PASTE)
    assert r.status_code == 200
    assert r.json()["usage"]["attempts"] == 2
    assert fake.create.await_count == 2


def test_slow_linting_leaves_no_time_so_claude_is_never_called(fast_deadlines, monkeypatch):
    def slow_lint(code, language):
        time.sleep(0.45)
        return LintResult(findings=[], linter_ok=True, tool="eslint")

    monkeypatch.setattr(main, "run_linters", slow_lint)
    fake = use(monkeypatch, FakeClaude(delays=[0]))
    r = TestClient(app).post("/roast", json=PASTE)
    assert r.status_code == 504
    assert r.json() == TIMEOUT_BODY
    fake.create.assert_not_awaited()
    assert usage.tracker.cost_today == 0  # nothing was sent, nothing to pay for


def test_sdk_timeout_error_maps_to_504_and_is_charged(fast_deadlines, monkeypatch):
    fake = FakeClaude(delays=[])
    fake.create.side_effect = anthropic.APITimeoutError(request=httpx.Request("POST", "https://api.anthropic.com"))
    use(monkeypatch, fake)
    r = TestClient(app).post("/roast", json=PASTE)
    assert r.status_code == 504
    assert r.json() == TIMEOUT_BODY
    assert usage.tracker.llm_timeouts == 1
    assert usage.tracker.cost_today > 0


def test_timeout_charges_a_second_request_only_if_one_could_have_run(fast_deadlines, monkeypatch):
    # The SDK gives up quickly (well inside one request's timeout): only one request ran long.
    fake = FakeClaude(delays=[])
    fake.create.side_effect = anthropic.APITimeoutError(request=httpx.Request("POST", "https://api.anthropic.com"))
    use(monkeypatch, fake)
    TestClient(app).post("/roast", json=PASTE)
    one = usage.tracker.cost_today

    # The call runs into the deadline (0.5s) after its per-request timeout (0.25s): the SDK
    # retry may have been sent too, so both are charged.
    usage.tracker.reset()
    use(monkeypatch, FakeClaude(delays=[30]))
    TestClient(app).post("/roast", json=PASTE)
    assert usage.tracker.cost_today == pytest.approx(2 * one, rel=0.01)


def test_sdk_retry_is_switched_off_when_it_would_not_fit(monkeypatch):
    fake = use(monkeypatch, FakeClaude(delays=[0]))
    monkeypatch.setenv("ROAST_MODEL", "claude-sonnet-5-5")
    # 20s left: not enough for two 15s requests, so this call gets no SDK retry.
    asyncio.run(llm.roast("prompt", "mild", deadline=time.monotonic() + 20))
    assert fake.with_options_calls == [{"max_retries": 0}]
    assert fake.create.call_args.kwargs["timeout"] == pytest.approx(20, abs=0.5)


def test_sdk_retry_kept_when_it_fits(monkeypatch):
    fake = use(monkeypatch, FakeClaude(delays=[0]))
    monkeypatch.setenv("ROAST_MODEL", "claude-sonnet-5-5")
    asyncio.run(llm.roast("prompt", "mild", deadline=time.monotonic() + 150))
    assert fake.with_options_calls == []  # client default: max_retries=1
    # First request + retry (+ backoff allowance) fit in 150s: (150 - 5) / 2.
    assert fake.create.call_args.kwargs["timeout"] == pytest.approx(72.5, abs=0.5)


@pytest.mark.parametrize(
    ("remaining", "plan"),
    [(300, (90, 1)), (150, (72.5, 1)), (35, (15, 1)), (34, (34, 0)), (16, (16, 0))],
)
def test_call_plan(remaining, plan):
    timeout, retries = llm.call_plan(remaining)
    assert (round(timeout, 1), retries) == plan
    # Whatever the plan, every request the SDK may send fits in the time left.
    assert timeout * (1 + retries) <= remaining


def test_sdk_client_retries_once(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setattr(llm, "_client", None)
    client = llm.get_client()
    assert client.max_retries == 1
    monkeypatch.setattr(llm, "_client", None)


def test_deadline_defaults_are_below_the_browser_timeouts(monkeypatch):
    monkeypatch.delenv("ROAST_DEADLINE_SECONDS", raising=False)
    monkeypatch.delenv("REPO_ROAST_DEADLINE_SECONDS", raising=False)
    assert llm.roast_deadline_seconds() == 150 < main.BROWSER_TIMEOUT_SECONDS == 180
    assert llm.repo_roast_deadline_seconds() == 210 < main.BROWSER_REPO_TIMEOUT_SECONDS == 240
    monkeypatch.setenv("ROAST_DEADLINE_SECONDS", "nonsense")
    assert llm.roast_deadline_seconds() == 150


def test_repo_roast_uses_the_repo_deadline(monkeypatch):
    seen = {}

    async def fake_roast(prompt, level, deadline, output_cap):
        seen["remaining"] = deadline - time.monotonic()
        seen["output_cap"] = output_cap
        raise llm.LLMError(llm.TIMEOUT_MESSAGE, 504)

    async def fake_fetch(ref):
        return SimpleNamespace(ref=ref, files=[], branch="main", skipped={}, tree_truncated=False)

    monkeypatch.setenv("REPO_ROAST_DEADLINE_SECONDS", "210")
    monkeypatch.setattr(llm, "roast", fake_roast)
    monkeypatch.setattr(main.github, "fetch_repo", fake_fetch)
    r = TestClient(app).post("/roast-repo", json={"repo_url": "https://github.com/a/b", "level": "mild"})
    assert r.status_code == 504
    assert r.json() == TIMEOUT_BODY
    assert 200 < seen["remaining"] <= 210
    assert seen["output_cap"] == llm.repo_max_tokens()
