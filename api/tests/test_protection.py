"""Public-deployment protection: rate limits, client IP behind a proxy, daily budget, /stats, CORS
and startup checks. Claude and the linters are mocked; nothing here touches the network."""

import logging
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.requests import Request

from app import llm, main, ratelimit, usage
from app.linters import LintResult
from app.main import app

PASTE = {"code": "let x = 1;", "language": "javascript", "level": "mild"}
VALID_OUTPUT = {
    "roast": "Fine. Suspiciously fine.",
    "score": 1,
    "categories": {"bugs": 0, "readability": 1, "naming": 1, "best_practices": 1},
    "issues": [],
}


def fake_response(input_tokens=100, output_tokens=50):
    return SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", id="toolu_1", name="submit_roast", input=VALID_OUTPUT)],
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens, iterations=None),
        model="claude-sonnet-5-5",
        stop_reason="tool_use",
        _request_id="req_test",
    )


@pytest.fixture
def claude(monkeypatch):
    create = AsyncMock(return_value=fake_response())
    fake_client = SimpleNamespace(
        messages=SimpleNamespace(create=create),
        beta=SimpleNamespace(messages=SimpleNamespace(create=create)),
    )
    monkeypatch.setattr(llm, "get_client", lambda: fake_client)
    monkeypatch.setenv("ROAST_MODEL", "claude-sonnet-5-5")
    monkeypatch.setattr(main, "run_linters", lambda code, language: LintResult(findings=[], linter_ok=True, tool="eslint"))
    # The documented defaults, even if api/.env overrides them locally.
    monkeypatch.setattr(ratelimit.roast_limiter, "limit", 10)
    monkeypatch.setattr(ratelimit.repo_limiter, "limit", 3)
    return create


def client_from(ip: str) -> TestClient:
    return TestClient(app, client=(ip, 50000))


# --- rate limits ---------------------------------------------------------------------------------


def test_eleventh_roast_in_an_hour_gets_429_with_retry_after(claude):
    alice = client_from("203.0.113.10")
    for _ in range(10):
        assert alice.post("/roast", json=PASTE).status_code == 200

    r = alice.post("/roast", json=PASTE)
    assert r.status_code == 429
    retry_after = int(r.headers["Retry-After"])
    assert 3500 <= retry_after <= 3600
    message = r.json()["error"]
    assert "10 roasts per hour" in message
    assert "Try again in 60 minutes" in message
    assert claude.await_count == 10  # the rejected request never reached Claude

    # Another client is unaffected.
    assert client_from("198.51.100.7").post("/roast", json=PASTE).status_code == 200


def test_repo_roast_limit_is_three_per_hour(claude):
    c = client_from("203.0.113.20")
    # Bad URLs still count (they're rejected after the limit check), so no GitHub mock is needed.
    for _ in range(3):
        assert c.post("/roast-repo", json={"repo_url": "nope", "level": "mild"}).status_code == 400
    r = c.post("/roast-repo", json={"repo_url": "nope", "level": "mild"})
    assert r.status_code == 429
    assert "3 repo roasts per hour" in r.json()["error"]
    assert "Retry-After" in r.headers
    # Separate budgets: paste roasts still work for the same client.
    assert c.post("/roast", json=PASTE).status_code == 200


def test_rate_limit_window_slides():
    now = [1000.0]
    limiter = ratelimit.RateLimiter(limit=2, window=3600, clock=lambda: now[0])
    assert limiter.hit("a") is None
    now[0] += 600
    assert limiter.hit("a") is None
    assert limiter.hit("a") == pytest.approx(3000)  # the first hit expires at t=4600
    now[0] += 3000
    assert limiter.hit("a") is None  # first hit has left the window
    assert limiter.hit("a") == pytest.approx(600)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(1, "1 second."), (45, "45 seconds."), (60, "1 minute."), (61, "2 minutes."), (3600, "60 minutes.")],
)
def test_limit_message_says_when(seconds, expected):
    assert ratelimit.limit_message(10, "roasts", seconds).endswith(f"Try again in {expected}")


# --- client IP / X-Forwarded-For -----------------------------------------------------------------


def test_forwarded_for_is_ignored_without_trust_proxy(claude):
    c = client_from("203.0.113.30")
    for i in range(10):
        r = c.post("/roast", json=PASTE, headers={"X-Forwarded-For": f"10.0.0.{i}"})
        assert r.status_code == 200
    # A new "address" in the header changes nothing: the limit is keyed on the TCP peer.
    r = c.post("/roast", json=PASTE, headers={"X-Forwarded-For": "10.9.9.9"})
    assert r.status_code == 429


def test_spoofed_first_address_does_not_bypass_limit_with_trust_proxy(claude, monkeypatch):
    monkeypatch.setenv("TRUST_PROXY", "true")
    proxy = client_from("10.1.1.1")  # every request arrives from the proxy
    for i in range(10):
        # The client forged the first entry; the proxy appended the real address at the end.
        headers = {"X-Forwarded-For": f"1.2.3.{i}, 203.0.113.40"}
        assert proxy.post("/roast", json=PASTE, headers=headers).status_code == 200
    r = proxy.post("/roast", json=PASTE, headers={"X-Forwarded-For": "9.9.9.9, 203.0.113.40"})
    assert r.status_code == 429

    # A different real client behind the same proxy is still allowed.
    r = proxy.post("/roast", json=PASTE, headers={"X-Forwarded-For": "1.2.3.0, 198.51.100.40"})
    assert r.status_code == 200


def _request(peer: str, *forwarded: str) -> Request:
    headers = [(b"x-forwarded-for", value.encode()) for value in forwarded]
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


def test_client_ip_rules(monkeypatch):
    assert ratelimit.client_ip(_request("10.0.0.1", "1.1.1.1")) == "10.0.0.1"

    monkeypatch.setenv("TRUST_PROXY", "true")
    assert ratelimit.client_ip(_request("10.0.0.1", "1.1.1.1, 2.2.2.2")) == "2.2.2.2"
    # Several headers count as one list, in order.
    assert ratelimit.client_ip(_request("10.0.0.1", "1.1.1.1", "2.2.2.2")) == "2.2.2.2"
    # No header: fall back to the peer. Garbage in the proxy's slot: also the peer.
    assert ratelimit.client_ip(_request("10.0.0.1")) == "10.0.0.1"
    assert ratelimit.client_ip(_request("10.0.0.1", "1.1.1.1, not-an-ip")) == "10.0.0.1"
    # IPv6 is grouped by /64; IPv4-mapped addresses count as IPv4.
    assert ratelimit.client_ip(_request("10.0.0.1", "2001:db8:1:2:aaaa::1")) == "2001:db8:1:2::/64"
    assert ratelimit.client_ip(_request("10.0.0.1", "::ffff:2.2.2.2")) == "2.2.2.2"

    # Two proxies appending (e.g. CDN + load balancer): the client is 2nd from the right.
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "2")
    assert ratelimit.client_ip(_request("10.0.0.1", "6.6.6.6, 2.2.2.2, 172.16.0.1")) == "2.2.2.2"
    assert ratelimit.client_ip(_request("10.0.0.1", "2.2.2.2")) == "2.2.2.2"


# --- daily budget --------------------------------------------------------------------------------


def test_budget_used_up_returns_503_without_calling_claude(claude, monkeypatch):
    monkeypatch.setenv("DAILY_BUDGET_USD", "1.00")
    usage.tracker.record_llm_call(1.00, attempt=1)

    r = client_from("203.0.113.50").post("/roast", json=PASTE)
    assert r.status_code == 503
    assert r.json() == {"error": "Daily roast budget used up, try again tomorrow."}
    r = client_from("203.0.113.50").post("/roast-repo", json={"repo_url": "https://github.com/a/b", "level": "mild"})
    assert r.status_code == 503
    claude.assert_not_awaited()
    assert usage.tracker.budget_rejections == 2


def test_budget_counts_real_call_costs(claude, monkeypatch):
    # One mocked call: 100 in + 50 out on Sonnet 5.5 = $0.0007.
    monkeypatch.setenv("DAILY_BUDGET_USD", "0.0007")
    c = client_from("203.0.113.51")
    assert c.post("/roast", json=PASTE).status_code == 200
    assert usage.tracker.cost_today == pytest.approx(0.0007)
    assert c.post("/roast", json=PASTE).status_code == 503
    assert claude.await_count == 1


def test_budget_warns_once_at_80_percent(monkeypatch, caplog):
    monkeypatch.setenv("DAILY_BUDGET_USD", "1.00")
    tracker = usage.UsageTracker()
    with caplog.at_level(logging.WARNING, logger="roaster.usage"):
        tracker.record_llm_call(0.79, attempt=1)
        assert "daily_budget_warning" not in caplog.text
        tracker.record_llm_call(0.02, attempt=1)
        tracker.record_llm_call(0.05, attempt=1)
    assert caplog.text.count("daily_budget_warning") == 1
    assert not tracker.budget_exhausted()


def test_budget_resets_at_utc_midnight(monkeypatch):
    monkeypatch.setenv("DAILY_BUDGET_USD", "1.00")
    day = [date(2026, 11, 18)]
    tracker = usage.UsageTracker(today=lambda: day[0])
    tracker.record_llm_call(1.50, attempt=1)
    assert tracker.budget_exhausted()
    day[0] = date(2026, 11, 19)
    assert not tracker.budget_exhausted()
    assert tracker.cost_today == 0


def test_unpriced_model_is_charged_at_highest_price():
    assert llm.estimate_cost("claude-unknown", 1_000_000, 0) is None
    assert llm.budget_cost("claude-unknown", 1_000_000, 0) == max(p[0] for p in llm.PRICING.values())


# --- /stats --------------------------------------------------------------------------------------


def test_stats_is_404_without_admin_token():
    r = client_from("203.0.113.60").get("/stats", headers={"Authorization": "Bearer anything"})
    assert r.status_code == 404
    assert r.json() == {"error": "Not Found"}


@pytest.mark.parametrize("header", [None, "Bearer wrong-token", "Basic s3cret-token-123", "s3cret-token-123"])
def test_stats_is_401_with_missing_or_wrong_token(monkeypatch, header):
    monkeypatch.setenv("ADMIN_TOKEN", "s3cret-token-123")
    headers = {"Authorization": header} if header else {}
    r = client_from("203.0.113.61").get("/stats", headers=headers)
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "Bearer"


def test_stats_with_right_token(claude, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "s3cret-token-123")
    c = client_from("203.0.113.62")
    for _ in range(11):
        c.post("/roast", json=PASTE)

    r = c.get("/stats", headers={"Authorization": "Bearer s3cret-token-123"})
    assert r.status_code == 200
    body = r.json()
    assert body["today"]["roasts"] == 10
    assert body["today"]["cost_usd"] == pytest.approx(0.007)
    assert body["today"]["budget_usd"] == 1.0
    since = body["since_start"]
    assert since["roasts"] == 10
    assert since["avg_cost_usd"] == pytest.approx(0.0007)
    assert since["avg_latency_ms"] is not None
    assert since["retries"] == 0
    assert since["served_by_fallback"] == 0
    assert since["verification_drops"] == {"invented_linter": 0, "bad_line": 0, "missing_input": 0, "bad_file": 0}
    assert since["rate_limit_rejections"] == {"roast": 1, "roast_repo": 0}


# --- CORS ----------------------------------------------------------------------------------------


def _cors_app(origins: list[str]) -> TestClient:
    small = FastAPI()
    main.configure_cors(small, origins)
    small.get("/ping")(lambda: {"ok": True})
    return TestClient(small)


def test_cors_allows_listed_origin_and_rejects_others():
    c = _cors_app(main.parse_allowed_origins("https://roaster.vercel.app, http://localhost:3000"))
    ok = c.options("/ping", headers={"Origin": "https://roaster.vercel.app", "Access-Control-Request-Method": "POST"})
    assert ok.status_code == 200
    assert ok.headers["access-control-allow-origin"] == "https://roaster.vercel.app"

    bad = c.options("/ping", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert bad.status_code == 400
    assert "access-control-allow-origin" not in bad.headers
    simple = c.get("/ping", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in simple.headers


def test_real_app_uses_allowed_origins():
    c = TestClient(app)
    allowed = main.ALLOWED_ORIGINS[0]
    r = c.get("/health", headers={"Origin": allowed})
    assert r.headers["access-control-allow-origin"] == allowed
    r = c.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_allowed_origins_parsing_never_allows_wildcards():
    assert main.parse_allowed_origins(None) == ["http://localhost:3000"]
    assert main.parse_allowed_origins(" https://a.vercel.app/ ,, http://localhost:3000 ") == [
        "https://a.vercel.app",
        "http://localhost:3000",
    ]
    assert main.parse_allowed_origins("*") == []
    assert main.parse_allowed_origins("https://*.vercel.app,https://a.app") == ["https://a.app"]


def test_429_is_readable_cross_origin(claude, monkeypatch):
    monkeypatch.setattr(ratelimit.roast_limiter, "limit", 1)
    c = client_from("203.0.113.70")
    origin = main.ALLOWED_ORIGINS[0]
    c.post("/roast", json=PASTE, headers={"Origin": origin})
    r = c.post("/roast", json=PASTE, headers={"Origin": origin})
    assert r.status_code == 429
    # Without these the browser hides the body and the page can't show the message.
    assert r.headers["access-control-allow-origin"] == origin
    assert "retry-after" in r.headers["access-control-expose-headers"].lower()


# --- startup -------------------------------------------------------------------------------------


def test_startup_fails_fast_without_api_key(monkeypatch, caplog):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with caplog.at_level(logging.CRITICAL, logger="roaster.api"), pytest.raises(RuntimeError), TestClient(app):
        pass
    assert "ANTHROPIC_API_KEY is not set" in caplog.text


def test_startup_logs_when_share_links_are_disabled(monkeypatch, caplog):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    with caplog.at_level(logging.INFO, logger="roaster.api"), TestClient(app) as c:
        assert c.get("/health").status_code == 200
    assert caplog.text.count("share links are disabled") == 1
    assert "startup model=" in caplog.text
