import logging
import os
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

load_dotenv()

from app import llm  # noqa: E402  (after load_dotenv so env vars are visible)
from app.facts import CodeFacts, compute_facts  # noqa: E402
from app.linters import Finding, run_linters  # noqa: E402
from app.prompts import build_roast_prompt  # noqa: E402
from app.schemas import Categories, Issue, Verification  # noqa: E402
from app.verify import verify  # noqa: E402

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))

MAX_CODE_CHARS = 20_000

app = FastAPI(title="Code Roaster API")

cors_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class RoastRequest(BaseModel):
    code: str = Field(min_length=1)
    language: Literal["javascript", "typescript", "python"]
    level: Literal["mild", "medium", "savage"]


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


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/roast", response_model=RoastResponse, responses={502: {"description": '{"error": "..."}'}})
async def roast(req: RoastRequest) -> RoastResponse | JSONResponse:
    if len(req.code) > MAX_CODE_CHARS:
        raise HTTPException(status_code=413, detail=f"Code is too long (max {MAX_CODE_CHARS:,} characters).")

    # Linting is a blocking subprocess; run it off the event loop.
    lint = await run_in_threadpool(run_linters, req.code, req.language)
    facts = compute_facts(req.code, req.language)
    prompt = build_roast_prompt(code=req.code, language=req.language, level=req.level, lint=lint, facts=facts)
    try:
        result = await llm.roast(prompt, req.level)
    except llm.LLMError as e:
        return JSONResponse(status_code=e.status_code, content={"error": e.message})
    output, verification = verify(result.output, lint.findings, facts.line_count)
    return RoastResponse(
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
        usage=Usage(
            attempts=result.attempts,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_usd=result.cost_usd,
            latency_ms=round(result.latency_ms),
        ),
    )
