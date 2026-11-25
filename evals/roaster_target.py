"""prompt-ci python target: the POST /roast pipeline, called in-process.

Runs the same steps as app.main.roast (linters, code facts, the prompt, the Claude call with
retry, verify.py) by calling the app's own functions, so rate limits, the daily budget and
storage don't apply. Used by evals/roast_suite.yaml.

Setup (once, from api/):  .\\.venv\\Scripts\\python.exe -m pip install -e ../../prompt-ci
"""

import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "api"

# Before importing app.*: llm.py and linters.py read env vars at import time.
os.environ.setdefault("LOG_LEVEL", "WARNING")  # keeps the prompt-ci table readable; set INFO to see llm_call logs
load_dotenv(API_DIR / ".env", override=False)
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app import llm  # noqa: E402
from app.facts import compute_facts  # noqa: E402
from app.linters import run_linters  # noqa: E402
from app.main import MAX_CODE_CHARS, RoastRequest  # noqa: E402
from app.prompts import build_roast_prompt  # noqa: E402
from app.verify import verify  # noqa: E402

LANGUAGES = {".js": "javascript", ".ts": "typescript", ".py": "python"}


def language_for(vars: dict) -> str:
    """vars.language if set, else from the extension of vars.file."""
    if vars.get("language"):
        return vars["language"]
    suffix = Path(vars.get("file") or "").suffix.lower()
    if suffix not in LANGUAGES:
        raise ValueError(f"set vars.language: can't tell the language of file {vars.get('file')!r}")
    return LANGUAGES[suffix]


async def roast_for_eval(input: str, vars: dict) -> dict:
    language = language_for(vars)
    # Same validation as the API (empty code, unknown language or level are rejected).
    req = RoastRequest(code=input, language=language, level=vars.get("level", "medium"))
    if len(req.code) > MAX_CODE_CHARS:
        raise ValueError(f"code is {len(req.code):,} characters; the API limit is {MAX_CODE_CHARS:,}")
    # ROAST_MODEL isn't part of prompt-ci's cache key; the suite pins it in vars instead.
    if vars.get("model") and vars["model"] != llm.get_model():
        raise ValueError(f"suite pins model {vars['model']!r} but ROAST_MODEL is {llm.get_model()!r}")

    lint = await asyncio.to_thread(run_linters, req.code, req.language)
    facts = compute_facts(req.code, req.language)
    prompt = build_roast_prompt(code=req.code, language=req.language, level=req.level, lint=lint, facts=facts)
    result = await llm.roast(prompt, req.level, llm.deadline_after(llm.roast_deadline_seconds()), llm.max_tokens())
    output, verification = verify(result.output, lint.findings, facts.line_count)

    return {
        "output": {
            "score": output.score,
            "categories": output.categories.model_dump(),
            "roast": output.roast,
            "issues": [i.model_dump() for i in output.issues],
            "verification": verification.model_dump(),
            "findings": [f.model_dump() for f in lint.findings],
            "linter_ok": lint.linter_ok,
            "linter_error": lint.error,
            "facts": facts.model_dump(),
        },
        "usage": {
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "cost_usd": result.cost_usd,
            "model": result.model,
            "attempts": result.attempts,
        },
    }
