import os
from pathlib import Path

import pytest

from app import linters

# <root>/api/tests/conftest.py -> <root>/evals/cases (same layout inside the Docker image).
CASES_DIR = Path(os.environ.get("EVAL_CASES_DIR", Path(__file__).resolve().parents[2] / "evals" / "cases"))


def _linters_available() -> str | None:
    """Return None if both linters can run, else a reason."""
    try:
        linters.eslint_command()
        linters.ruff_command()
    except linters.LinterError as e:
        return str(e)
    return None


def pytest_collection_modifyitems(config, items):
    # Outside Docker the linters may be missing: skip those tests locally. Inside the image,
    # REQUIRE_LINTERS=1 makes them run (and fail loudly) instead of silently skipping.
    if os.environ.get("REQUIRE_LINTERS") == "1":
        return
    reason = _linters_available()
    if reason is None:
        return
    skip = pytest.mark.skip(reason=f"linters not available ({reason}); run inside Docker")
    for item in items:
        if "linters" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def no_real_supabase(monkeypatch):
    """Tests never reach a real Supabase, even if api/.env has keys. Tests that need storage
    set the env vars and swap in a mock transport themselves."""
    from app import storage

    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)

    def blocked():
        raise AssertionError("This test tried to call Supabase without mocking it.")

    monkeypatch.setattr(storage, "make_client", blocked)


@pytest.fixture(autouse=True)
def fresh_protection_state(monkeypatch):
    """Rate limits, the daily budget and /stats counters are process-wide; start each test clean
    and ignore any protection settings in api/.env."""
    from app import ratelimit, usage

    for name in ("TRUST_PROXY", "TRUSTED_PROXY_HOPS", "DAILY_BUDGET_USD", "ADMIN_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    ratelimit.roast_limiter.reset()
    ratelimit.repo_limiter.reset()
    usage.tracker.reset()


@pytest.fixture
def case():
    def read(name: str) -> str:
        return (CASES_DIR / name).read_text(encoding="utf-8")

    return read
