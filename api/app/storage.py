"""Save and load roasts in Supabase (Postgres) through its REST API (PostgREST), with httpx.

Why not the supabase Python client: it doesn't declare Python 3.14 support, and its changelog
says nothing about the new sb_secret_ key format. The REST API needs one header and two calls.

Auth with the new keys (https://supabase.com/docs/guides/api/api-keys):
- The secret key goes in the `apikey` header ONLY. It is not a JWT, so it must not be sent as
  `Authorization: Bearer ...` (the gateway only tolerates that if it exactly equals `apikey`).
- Secret keys are refused for browser User-Agents, so we send our own User-Agent.
- The key bypasses RLS. The roasts table has RLS on and no policies, so nothing else can read it.
The key is never logged.
"""

import logging
import os
import time
import uuid
from typing import Any

import httpx

logger = logging.getLogger("roaster.storage")

SUPABASE_TIMEOUT_SECONDS = float(os.environ.get("SUPABASE_TIMEOUT_SECONDS", "10"))
TABLE = "roasts"
# Columns returned by GET /roasts/{id}. Token counts and cost stay private.
PUBLIC_COLUMNS = "id,created_at,source_type,source_ref,language,level,code,files,result,findings,model"


class StorageError(Exception):
    """Raised for any failure talking to Supabase. `status_code` is what the API should return."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


NOT_CONFIGURED = "Saving is not set up on this server (SUPABASE_URL and SUPABASE_SECRET_KEY are missing)."


def is_configured() -> bool:
    return bool(os.environ.get("SUPABASE_URL", "").strip() and os.environ.get("SUPABASE_SECRET_KEY", "").strip())


def make_client() -> httpx.AsyncClient:
    """Separate function so tests can swap in a mock transport."""
    if not is_configured():
        raise StorageError(NOT_CONFIGURED, 503)
    base = os.environ["SUPABASE_URL"].strip().rstrip("/")
    return httpx.AsyncClient(
        base_url=f"{base}/rest/v1",
        headers={
            "apikey": os.environ["SUPABASE_SECRET_KEY"].strip(),
            "User-Agent": "code-roaster-api",
            "Accept": "application/json",
        },
        timeout=SUPABASE_TIMEOUT_SECONDS,
        follow_redirects=False,
    )


def parse_id(value: str) -> str | None:
    """Canonical uuid string, or None if `value` isn't a uuid."""
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError, TypeError):
        return None


async def _request(method: str, path: str, **kwargs) -> httpx.Response:
    start = time.perf_counter()
    async with make_client() as client:
        try:
            resp = await client.request(method, path, **kwargs)
        except httpx.TimeoutException as e:
            raise StorageError(f"Supabase didn't answer within {SUPABASE_TIMEOUT_SECONDS:.0f}s.", 504) from e
        except httpx.HTTPError as e:
            raise StorageError("Could not reach Supabase.", 502) from e
    logger.info(
        "supabase_call method=%s table=%s status=%d latency_ms=%.0f",
        method,
        TABLE,
        resp.status_code,
        (time.perf_counter() - start) * 1000,
    )
    if resp.status_code in (401, 403):
        raise StorageError("Supabase rejected the server's key. Check SUPABASE_SECRET_KEY.", 502)
    if resp.status_code >= 400:
        # PostgREST errors are JSON {code, message, ...}; never echo the request back.
        try:
            detail = resp.json().get("message", "")
        except ValueError:
            detail = ""
        logger.warning("supabase_error status=%d message=%r", resp.status_code, detail[:300])
        raise StorageError(f"Supabase error ({resp.status_code}).", 502)
    return resp


async def save_roast(row: dict[str, Any]) -> str:
    """Insert one row into roasts and return its new id."""
    resp = await _request(
        "POST",
        f"/{TABLE}",
        params={"select": "id"},
        json=row,
        headers={"Content-Type": "application/json", "Prefer": "return=representation"},
    )
    try:
        new_id = resp.json()[0]["id"]
    except (ValueError, LookupError, TypeError) as e:
        raise StorageError("Supabase returned an unexpected insert response.", 502) from e
    logger.info("roast_saved id=%s source_type=%s", new_id, row.get("source_type"))
    return str(new_id)


async def get_roast(roast_id: str) -> dict[str, Any] | None:
    """Load one saved roast by (already validated) uuid, or None if there is none."""
    resp = await _request("GET", f"/{TABLE}", params={"id": f"eq.{roast_id}", "select": PUBLIC_COLUMNS, "limit": "1"})
    try:
        rows = resp.json()
    except ValueError as e:
        raise StorageError("Supabase returned an invalid response.", 502) from e
    if not isinstance(rows, list):
        raise StorageError("Supabase returned an unexpected response.", 502)
    return rows[0] if rows else None
