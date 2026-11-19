import asyncio
import hmac
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

load_dotenv()

from app import github, llm, ratelimit, storage, usage  # noqa: E402  (after load_dotenv so env vars are visible)
from app.facts import CodeFacts, compute_facts  # noqa: E402
from app.linters import Finding, LintResult, run_linters  # noqa: E402
from app.prompts import PromptFile, build_repo_prompt, build_roast_prompt  # noqa: E402
from app.schemas import Categories, Issue, Verification  # noqa: E402
from app.verify import FileContext, verify, verify_repo  # noqa: E402

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
logger = logging.getLogger("roaster.api")

MAX_CODE_CHARS = 20_000
# ESLint is a Node process per file; cap how many run at once for a repo roast.
MAX_PARALLEL_LINTS = 4
# Mirrors PASTE_TIMEOUT_MS / REPO_TIMEOUT_MS in web/app/page.tsx (startup warns if a deadline isn't below).
BROWSER_TIMEOUT_SECONDS = 180
BROWSER_REPO_TIMEOUT_SECONDS = 240

DEFAULT_ALLOWED_ORIGINS = "http://localhost:3000"


def parse_allowed_origins(raw: str | None) -> list[str]:
    """Comma-separated exact origins. Wildcards are never allowed: every roast costs money, so
    only our own site may call the API from a browser."""
    origins = []
    for origin in (raw if raw is not None else DEFAULT_ALLOWED_ORIGINS).split(","):
        # Browsers send Origin without a trailing slash, so a pasted "https://x.vercel.app/" would never match.
        origin = origin.strip().rstrip("/")
        if not origin:
            continue
        if "*" in origin:
            logger.error("ALLOWED_ORIGINS: ignoring %r (wildcards are not allowed; list exact origins)", origin)
            continue
        origins.append(origin)
    return origins


def configure_cors(target: FastAPI, origins: list[str]) -> None:
    target.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        # Lets the page read Retry-After on a 429 (the message also says when to try again).
        expose_headers=["Retry-After"],
    )


if os.environ.get("CORS_ORIGINS") and "ALLOWED_ORIGINS" not in os.environ:
    logger.warning("CORS_ORIGINS was renamed to ALLOWED_ORIGINS and is ignored; using %s.", DEFAULT_ALLOWED_ORIGINS)
ALLOWED_ORIGINS = parse_allowed_origins(os.environ.get("ALLOWED_ORIGINS"))


def check_startup_config() -> None:
    """Fail fast without the Claude key: a deploy without it should fail, not serve 500s."""
    if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        logger.critical(
            "ANTHROPIC_API_KEY is not set. The API can't roast without it: set it (on Render, in the "
            "service's Environment tab; locally, in api/.env) and restart."
        )
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    if not storage.is_configured():
        logger.warning(
            "Supabase is not configured (SUPABASE_URL / SUPABASE_SECRET_KEY): share links are disabled. "
            "Roasting still works."
        )
    logger.info(
        "startup model=%s daily_budget_usd=%.2f roast_limit=%d/h repo_limit=%d/h trust_proxy=%s "
        "proxy_hops=%d allowed_origins=%s admin_stats=%s deadline_s=%.0f repo_deadline_s=%.0f sdk_retries=%d",
        llm.get_model(),
        usage.daily_budget_usd(),
        ratelimit.roast_limiter.limit,
        ratelimit.repo_limiter.limit,
        ratelimit.trust_proxy(),
        ratelimit.trusted_proxy_hops(),
        ",".join(ALLOWED_ORIGINS) or "(none)",
        "on" if os.environ.get("ADMIN_TOKEN", "").strip() else "off",
        llm.roast_deadline_seconds(),
        llm.repo_roast_deadline_seconds(),
        llm.SDK_MAX_RETRIES,
    )
    # The page gives up after 180s (paste) / 240s (repo); past that the user never sees our 504.
    for name, deadline, browser in (
        ("ROAST_DEADLINE_SECONDS", llm.roast_deadline_seconds(), BROWSER_TIMEOUT_SECONDS),
        ("REPO_ROAST_DEADLINE_SECONDS", llm.repo_roast_deadline_seconds(), BROWSER_REPO_TIMEOUT_SECONDS),
    ):
        if deadline >= browser:
            logger.warning("%s=%.0f is not below the browser's %ds timeout; users will see a generic error", name, deadline, browser)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    check_startup_config()  # raising here makes uvicorn exit before serving
    yield


app = FastAPI(title="Code Roaster API", lifespan=lifespan)
configure_cors(app, ALLOWED_ORIGINS)


# Every error response is {"error": "<message>"}, including FastAPI's own (HTTPException,
# unknown routes, request validation), so clients only need to read one field.
@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else "Request failed."
    return JSONResponse(status_code=exc.status_code, content={"error": message}, headers=exc.headers)


def validation_message(exc: RequestValidationError) -> str:
    """One readable line from the first validation error, e.g. "level: Input should be 'mild', ..."."""
    errors = exc.errors()
    if not errors:
        return "Invalid request."
    first = errors[0]
    field = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
    message = first.get("msg", "Invalid value.")
    return f"{field}: {message}" if field else message


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"error": validation_message(exc)})


class RoastRequest(BaseModel):
    code: str = Field(min_length=1)
    language: Literal["javascript", "typescript", "python"]
    level: Literal["mild", "medium", "savage"]
    # Off by default: people paste private code. Only true stores the code and roast.
    save: bool = False


class Usage(BaseModel):
    attempts: int
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    latency_ms: float


class RoastResponse(BaseModel):
    # Structured result (issues are the ones that survived verification).
    roast: str
    score: int
    categories: Categories
    issues: list[Issue]
    verification: Verification
    # Grounding and metadata.
    findings: list[Finding]
    linter_ok: bool
    linter: str
    linter_error: str | None
    facts: CodeFacts
    model: str
    served_by_fallback: bool
    usage: Usage
    # Set only when save=true: the share id, or why saving failed (the roast is still returned).
    id: str | None = None
    save_error: str | None = None


class RepoRoastRequest(BaseModel):
    repo_url: str = Field(max_length=500)
    level: Literal["mild", "medium", "savage"]
    save: bool = False


class RepoFileResult(BaseModel):
    path: str
    language: str
    findings: list[Finding]
    linter_ok: bool
    linter: str
    linter_error: str | None
    facts: CodeFacts


class RepoRoastResponse(BaseModel):
    repo: str
    repo_url: str
    branch: str
    roast: str
    score: int
    categories: Categories
    issues: list[Issue]
    verification: Verification
    files: list[RepoFileResult]
    # How many files were not roasted, by reason (e.g. {"test": 4, "excluded_dir": 120}).
    skipped: dict[str, int]
    skipped_total: int
    tree_truncated: bool
    model: str
    served_by_fallback: bool
    usage: Usage
    id: str | None = None
    save_error: str | None = None


def _usage(result: llm.RoastResult) -> Usage:
    return Usage(
        attempts=result.attempts,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        cost_usd=result.cost_usd,
        latency_ms=round(result.latency_ms),
    )


def _save_unavailable() -> JSONResponse | None:
    """Refuse save=true up front (before paying for a roast) if storage isn't set up."""
    if storage.is_configured():
        return None
    return JSONResponse(status_code=503, content={"error": storage.NOT_CONFIGURED})


def _result_json(output, verification: Verification) -> dict:
    return {
        "score": output.score,
        "categories": output.categories.model_dump(),
        "roast": output.roast,
        "issues": [i.model_dump() for i in output.issues],
        "verification": verification.model_dump(),
    }


def _usage_columns(result: llm.RoastResult) -> dict:
    return {
        "model": result.model,
        "input_tokens": result.input_tokens,
        "output_tokens": result.output_tokens,
        "cost_usd": result.cost_usd,
        "latency_ms": round(result.latency_ms),
    }


async def _save(row: dict) -> tuple[str | None, str | None]:
    """Return (id, None) or (None, error). The roast was already paid for, so it's still returned."""
    try:
        return await storage.save_roast(row), None
    except storage.StorageError as e:
        logger.warning("save_failed error=%s", e.message)
        return None, f"The roast worked, but saving it failed: {e.message}"


def _guard(endpoint: str, limiter: ratelimit.RateLimiter, what: str):
    """Runs before the request is handled: daily budget first (503), then the per-IP limit (429).
    Both are checked before any linting or Claude call."""

    async def check(request: Request) -> None:
        if usage.tracker.budget_exhausted():
            usage.tracker.record_budget_rejection()
            raise HTTPException(status_code=503, detail=usage.BUDGET_EXHAUSTED)
        wait = limiter.hit(ratelimit.client_ip(request))
        if wait is not None:
            usage.tracker.record_rate_limited(endpoint)
            retry_after = ratelimit.retry_after_seconds(wait)
            logger.info("rate_limited endpoint=%s retry_after_s=%d", endpoint, retry_after)
            raise HTTPException(
                status_code=429,
                detail=ratelimit.limit_message(limiter.limit, what, retry_after),
                headers={"Retry-After": str(retry_after)},
            )

    return check


roast_guard = _guard("roast", ratelimit.roast_limiter, "roasts")
repo_guard = _guard("roast_repo", ratelimit.repo_limiter, "repo roasts")


def _record_roast(endpoint: str, result: llm.RoastResult, verification: Verification) -> None:
    usage.tracker.record_roast(
        endpoint,
        cost_usd=result.cost_usd,
        latency_ms=result.latency_ms,
        served_by_fallback=result.served_by_fallback,
        verification=verification,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/stats", include_in_schema=False)
def stats(request: Request) -> dict:
    expected = os.environ.get("ADMIN_TOKEN", "").strip()
    if not expected:
        # Same response as an unknown route: with no token configured, /stats doesn't exist.
        raise HTTPException(status_code=404, detail="Not Found")
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    # compare_digest takes the same time wherever the first difference is, so response timing
    # doesn't reveal how much of a guessed token was right.
    if scheme.lower() != "bearer" or not hmac.compare_digest(token.strip().encode(), expected.encode()):
        raise HTTPException(
            status_code=401, detail="Missing or wrong admin token.", headers={"WWW-Authenticate": "Bearer"}
        )
    return usage.tracker.snapshot()


@app.post(
    "/roast",
    response_model=RoastResponse,
    dependencies=[Depends(roast_guard)],
    responses={502: {"description": '{"error": "..."}'}, 429: {"description": "Rate limited"}},
)
async def roast(req: RoastRequest) -> RoastResponse | JSONResponse:
    # The clock starts now: linting and every Claude call share this one deadline.
    deadline = llm.deadline_after(llm.roast_deadline_seconds())
    if len(req.code) > MAX_CODE_CHARS:
        raise HTTPException(status_code=413, detail=f"Code is too long (max {MAX_CODE_CHARS:,} characters).")
    if req.save and (refusal := _save_unavailable()):
        return refusal

    # Linting is a blocking subprocess; run it off the event loop.
    lint = await run_in_threadpool(run_linters, req.code, req.language)
    facts = compute_facts(req.code, req.language)
    prompt = build_roast_prompt(code=req.code, language=req.language, level=req.level, lint=lint, facts=facts)
    try:
        result = await llm.roast(prompt, req.level, deadline, llm.max_tokens())
    except llm.LLMError as e:
        return JSONResponse(status_code=e.status_code, content={"error": e.message})
    output, verification = verify(result.output, lint.findings, facts.line_count)
    _record_roast("roast", result, verification)
    roast_id = save_error = None
    if req.save:
        roast_id, save_error = await _save(
            {
                "source_type": "paste",
                "source_ref": None,
                "language": req.language,
                "level": req.level,
                "code": req.code,
                "files": None,
                "result": _result_json(output, verification),
                "findings": [f.model_dump() for f in lint.findings],
                **_usage_columns(result),
            }
        )
    return RoastResponse(
        id=roast_id,
        save_error=save_error,
        roast=output.roast,
        score=output.score,
        categories=output.categories,
        issues=output.issues,
        verification=verification,
        findings=lint.findings,
        linter_ok=lint.linter_ok,
        linter=lint.tool,
        linter_error=lint.error,
        facts=facts,
        model=result.model,
        served_by_fallback=result.served_by_fallback,
        usage=_usage(result),
    )


@app.post("/roast-repo", response_model=RepoRoastResponse, dependencies=[Depends(repo_guard)])
async def roast_repo(req: RepoRoastRequest) -> RepoRoastResponse | JSONResponse:
    # The clock starts now: GitHub, linting and every Claude call share this one deadline.
    deadline = llm.deadline_after(llm.repo_roast_deadline_seconds())
    # Parse only: the user's URL is never fetched. All GitHub URLs are built from owner/repo.
    try:
        ref = github.parse_repo_url(req.repo_url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if req.save and (refusal := _save_unavailable()):
        return refusal

    try:
        snapshot = await github.fetch_repo(ref)
    except github.GitHubError as e:
        return JSONResponse(status_code=e.status_code, content={"error": e.message})
    ref = snapshot.ref  # the current name, if the repo was renamed or transferred

    limit = asyncio.Semaphore(MAX_PARALLEL_LINTS)

    async def lint(f: github.RepoFile) -> LintResult:
        async with limit:
            return await run_in_threadpool(run_linters, f.code, f.language, f.path)

    lints = await asyncio.gather(*(lint(f) for f in snapshot.files))
    prompt_files = [
        PromptFile(path=f.path, language=f.language, code=f.code, lint=lint_result, facts=compute_facts(f.code, f.language))
        for f, lint_result in zip(snapshot.files, lints, strict=True)
    ]
    prompt = build_repo_prompt(
        repo=ref.full_name, branch=snapshot.branch, level=req.level, files=prompt_files
    )
    try:
        result = await llm.roast(prompt, req.level, deadline, llm.repo_max_tokens())
    except llm.LLMError as e:
        return JSONResponse(status_code=e.status_code, content={"error": e.message})

    output, verification = verify_repo(
        result.output, {f.path: FileContext(f.lint.findings, f.facts.line_count) for f in prompt_files}
    )
    _record_roast("roast_repo", result, verification)
    roast_id = save_error = None
    if req.save:
        roast_id, save_error = await _save(
            {
                "source_type": "repo",
                "source_ref": ref.url,
                "language": ",".join(sorted({f.language for f in prompt_files})),
                "level": req.level,
                "code": None,
                "files": [f.path for f in prompt_files],
                "result": {
                    **_result_json(output, verification),
                    "repo": ref.full_name,
                    "branch": snapshot.branch,
                    "skipped": snapshot.skipped,
                    "skipped_total": sum(snapshot.skipped.values()),
                },
                "findings": {f.path: [x.model_dump() for x in f.lint.findings] for f in prompt_files},
                **_usage_columns(result),
            }
        )
    return RepoRoastResponse(
        id=roast_id,
        save_error=save_error,
        repo=ref.full_name,
        repo_url=ref.url,
        branch=snapshot.branch,
        roast=output.roast,
        score=output.score,
        categories=output.categories,
        issues=output.issues,
        verification=verification,
        files=[
            RepoFileResult(
                path=f.path,
                language=f.language,
                findings=f.lint.findings,
                linter_ok=f.lint.linter_ok,
                linter=f.lint.tool,
                linter_error=f.lint.error,
                facts=f.facts,
            )
            for f in prompt_files
        ],
        skipped=snapshot.skipped,
        skipped_total=sum(snapshot.skipped.values()),
        tree_truncated=snapshot.tree_truncated,
        model=result.model,
        served_by_fallback=result.served_by_fallback,
        usage=_usage(result),
    )


@app.get("/roasts/{roast_id}")
async def get_saved_roast(roast_id: str) -> JSONResponse:
    canonical = storage.parse_id(roast_id)
    if canonical is None:
        return JSONResponse(status_code=400, content={"error": "That isn't a valid roast id."})
    if not storage.is_configured():
        return JSONResponse(status_code=503, content={"error": storage.NOT_CONFIGURED})
    try:
        row = await storage.get_roast(canonical)
    except storage.StorageError as e:
        return JSONResponse(status_code=e.status_code, content={"error": e.message})
    if row is None:
        return JSONResponse(status_code=404, content={"error": "Roast not found."})
    return JSONResponse(content=row)
