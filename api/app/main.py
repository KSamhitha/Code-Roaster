import asyncio
import logging
import os
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

load_dotenv()

from app import github, llm, storage  # noqa: E402  (after load_dotenv so env vars are visible)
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

app = FastAPI(title="Code Roaster API")

cors_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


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


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/roast", response_model=RoastResponse, responses={502: {"description": '{"error": "..."}'}})
async def roast(req: RoastRequest) -> RoastResponse | JSONResponse:
    if len(req.code) > MAX_CODE_CHARS:
        raise HTTPException(status_code=413, detail=f"Code is too long (max {MAX_CODE_CHARS:,} characters).")
    if req.save and (refusal := _save_unavailable()):
        return refusal

    # Linting is a blocking subprocess; run it off the event loop.
    lint = await run_in_threadpool(run_linters, req.code, req.language)
    facts = compute_facts(req.code, req.language)
    prompt = build_roast_prompt(code=req.code, language=req.language, level=req.level, lint=lint, facts=facts)
    try:
        result = await llm.roast(prompt, req.level)
    except llm.LLMError as e:
        return JSONResponse(status_code=e.status_code, content={"error": e.message})
    output, verification = verify(result.output, lint.findings, facts.line_count)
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


@app.post("/roast-repo", response_model=RepoRoastResponse)
async def roast_repo(req: RepoRoastRequest) -> RepoRoastResponse | JSONResponse:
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
        result = await llm.roast(prompt, req.level)
    except llm.LLMError as e:
        return JSONResponse(status_code=e.status_code, content={"error": e.message})

    output, verification = verify_repo(
        result.output, {f.path: FileContext(f.lint.findings, f.facts.line_count) for f in prompt_files}
    )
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
