import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app import github, llm, main, storage
from app.github import RepoFile, RepoSnapshot
from app.linters import Finding, LintResult
from app.main import app

client = TestClient(app)
# Captured at import, before conftest's autouse guard swaps it out for each test.
REAL_MAKE_CLIENT = storage.make_client

SUPABASE_URL = "https://abcd.supabase.co"
SECRET = "sb_secret_test_key_123"
NEW_ID = "8f14e45f-ceea-467a-9575-6f1d6c2a0b11"
FINDING = Finding(tool="eslint", rule="no-var", line=1, column=1, message="Unexpected var.", severity="error")
LINT = LintResult(findings=[FINDING], linter_ok=True, tool="eslint")
OUTPUT = {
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


def fake_response(tool_input=OUTPUT):
    return SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", id="toolu_1", name="submit_roast", input=tool_input)],
        usage=SimpleNamespace(input_tokens=100, output_tokens=50, iterations=None),
        model="claude-sonnet-5-5",
        stop_reason="tool_use",
        _request_id="req_test",
    )


@pytest.fixture
def llm_mock(monkeypatch):
    create = AsyncMock(return_value=fake_response())
    fake = SimpleNamespace(messages=SimpleNamespace(create=create), beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    monkeypatch.setattr(llm, "get_client", lambda: fake)
    monkeypatch.setenv("ROAST_MODEL", "claude-sonnet-5-5")
    monkeypatch.setattr(main, "run_linters", lambda code, language, path=None: LINT)
    return create


@pytest.fixture
def supabase(monkeypatch):
    """A fake Supabase REST API. Set `.responses` to control replies; `.requests` records calls."""
    state = SimpleNamespace(requests=[], rows={}, fail_status=None)

    def handler(request: httpx.Request) -> httpx.Response:
        state.requests.append(request)
        assert request.url.host == "abcd.supabase.co"
        assert request.url.path == "/rest/v1/roasts"
        if state.fail_status:
            return httpx.Response(state.fail_status, json={"message": "boom"})
        if request.method == "POST":
            row = json.loads(request.content)
            state.rows[NEW_ID] = row
            return httpx.Response(201, json=[{"id": NEW_ID}])
        wanted = request.url.params["id"].removeprefix("eq.")
        row = state.rows.get(wanted)
        return httpx.Response(200, json=[] if row is None else [{"id": wanted, **row}])

    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL + "/")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", SECRET)
    def make_client():
        return httpx.AsyncClient(
            base_url=f"{SUPABASE_URL}/rest/v1",
            headers=_real_headers(),
            transport=httpx.MockTransport(handler),
        )

    monkeypatch.setattr(storage, "make_client", make_client)
    return state


def _real_headers() -> dict:
    """Headers exactly as storage.make_client builds them (checked separately below)."""
    return {"apikey": SECRET, "User-Agent": "code-roaster-api", "Accept": "application/json"}


PASTE = {"code": "var x = 1;", "language": "javascript", "level": "medium"}


def test_save_false_never_calls_supabase(llm_mock, supabase):
    r = client.post("/roast", json=PASTE)
    assert r.status_code == 200
    assert r.json()["id"] is None
    assert supabase.requests == []


def test_save_is_off_by_default_even_when_configured(llm_mock, supabase):
    client.post("/roast", json={**PASTE, "save": False})
    client.post("/roast", json=PASTE)
    assert supabase.requests == []


def test_save_true_inserts_and_returns_id(llm_mock, supabase):
    r = client.post("/roast", json={**PASTE, "save": True})
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == NEW_ID
    assert body["save_error"] is None

    [req] = supabase.requests
    assert req.method == "POST"
    assert req.url.params["select"] == "id"
    assert req.headers["prefer"] == "return=representation"
    row = json.loads(req.content)
    assert row["source_type"] == "paste"
    assert row["source_ref"] is None
    assert row["code"] == "var x = 1;"
    assert row["files"] is None
    assert row["result"]["score"] == 4
    assert row["result"]["roast"] == OUTPUT["roast"]
    assert row["result"]["verification"]["dropped_bad_file"] == 0
    assert row["findings"][0]["rule"] == "no-var"
    assert (row["model"], row["input_tokens"], row["output_tokens"]) == ("claude-sonnet-5-5", 100, 50)
    assert row["cost_usd"] == pytest.approx((100 * 2 + 50 * 10) / 1e6)


def test_repo_roast_save_stores_paths_not_code(llm_mock, supabase, monkeypatch):
    files = [RepoFile(path="index.js", language="javascript", code="var x = 1;\n")]
    monkeypatch.setattr(
        github,
        "fetch_repo",
        AsyncMock(side_effect=lambda ref: RepoSnapshot(ref=ref, branch="main", files=files, skipped={"test": 2}, tree_truncated=False)),
    )
    llm_mock.return_value = fake_response({**OUTPUT, "issues": [{**OUTPUT["issues"][0], "file": "index.js"}]})
    r = client.post("/roast-repo", json={"repo_url": "https://github.com/octo/hello/", "level": "mild", "save": True})
    assert r.status_code == 200, r.text
    assert r.json()["id"] == NEW_ID
    row = json.loads(supabase.requests[0].content)
    assert row["source_type"] == "repo"
    assert row["source_ref"] == "https://github.com/octo/hello"
    assert row["code"] is None
    assert row["files"] == ["index.js"]
    assert row["findings"] == {"index.js": [FINDING.model_dump()]}
    assert row["result"]["skipped"] == {"test": 2}


def test_save_without_supabase_config_is_503_before_roasting(llm_mock):
    r = client.post("/roast", json={**PASTE, "save": True})
    assert r.status_code == 503
    assert "SUPABASE_URL" in r.json()["error"]
    llm_mock.assert_not_awaited()


def test_roasting_works_without_supabase_config(llm_mock):
    assert client.post("/roast", json=PASTE).status_code == 200


def test_failed_insert_still_returns_the_roast(llm_mock, supabase):
    supabase.fail_status = 500
    r = client.post("/roast", json={**PASTE, "save": True})
    assert r.status_code == 200
    body = r.json()
    assert body["roast"] == OUTPUT["roast"]
    assert body["id"] is None
    assert "saving it failed" in body["save_error"]


def test_get_saved_roast(llm_mock, supabase):
    client.post("/roast", json={**PASTE, "save": True})
    r = client.get(f"/roasts/{NEW_ID.upper()}")  # any uuid spelling is normalized
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == NEW_ID
    assert body["result"]["score"] == 4
    get = supabase.requests[-1]
    assert get.method == "GET"
    assert get.url.params["id"] == f"eq.{NEW_ID}"
    assert "cost_usd" not in get.url.params["select"]


def test_get_missing_roast_is_404(supabase):
    r = client.get("/roasts/00000000-0000-4000-8000-000000000000")
    assert r.status_code == 404
    assert r.json() == {"error": "Roast not found."}


@pytest.mark.parametrize("bad", ["nope", "123", "8f14e45f-ceea-467a-9575", "' or 1=1 --", "eq.8f14e45f"])
def test_get_bad_id_is_400_and_never_queried(supabase, bad):
    r = client.get(f"/roasts/{bad}")
    assert r.status_code == 400
    assert supabase.requests == []


def test_rejected_key_is_reported_clearly(supabase):
    supabase.fail_status = 401
    r = client.get(f"/roasts/{NEW_ID}")
    assert r.status_code == 502
    assert "SUPABASE_SECRET_KEY" in r.json()["error"]


# --- the real client: headers for the new sb_secret_ keys ---------------------------------------


def test_real_client_sends_secret_key_as_apikey_only(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", SUPABASE_URL + "/")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", SECRET)
    c = REAL_MAKE_CLIENT()
    try:
        assert c.headers["apikey"] == SECRET
        # sb_secret_ keys aren't JWTs: never send them as a Bearer token.
        assert "authorization" not in c.headers
        # Secret keys are refused for browser User-Agents.
        assert c.headers["user-agent"] == "code-roaster-api"
        assert str(c.base_url) == f"{SUPABASE_URL}/rest/v1/"
        assert c.follow_redirects is False
        assert c.timeout.read == storage.SUPABASE_TIMEOUT_SECONDS
        assert _real_headers() == {k: c.headers[k] for k in ("apikey", "User-Agent", "Accept")}
    finally:
        asyncio.run(c.aclose())


def test_real_client_refuses_when_not_configured():
    with pytest.raises(storage.StorageError) as e:
        REAL_MAKE_CLIENT()
    assert e.value.status_code == 503
