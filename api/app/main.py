import logging
import os
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv()

from app import llm  # noqa: E402  (after load_dotenv so env vars are visible)
from app.facts import CodeFacts, compute_facts  # noqa: E402
from app.linters import Finding, run_linters  # noqa: E402
from app.prompts import build_roast_prompt  # noqa: E402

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


class RoastResponse(BaseModel):
    roast: str
    findings: list[Finding]
    linter_ok: bool
    linter: str
    linter_error: str | None
    facts: CodeFacts
    model: str
    served_by_fallback: bool


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/roast", response_model=RoastResponse)
async def roast(req: RoastRequest) -> RoastResponse:
    if len(req.code) > MAX_CODE_CHARS:
        raise HTTPException(status_code=413, detail=f"Code is too long (max {MAX_CODE_CHARS:,} characters).")

    # Linting is a blocking subprocess; run it off the event loop.
    lint = await run_in_threadpool(run_linters, req.code, req.language)
    facts = compute_facts(req.code, req.language)
    prompt = build_roast_prompt(code=req.code, language=req.language, level=req.level, lint=lint, facts=facts)
    try:
        result = await llm.complete(prompt)
    except llm.LLMError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message) from e
    return RoastResponse(
        roast=result.text,
        findings=lint.findings,
        linter_ok=lint.linter_ok,
        linter=lint.tool,
        linter_error=lint.error,
        facts=facts,
        model=result.model,
        served_by_fallback=result.served_by_fallback,
    )
