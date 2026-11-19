"""Claude API wrapper: structured roast via one tool, with retry, timeout, error mapping and
usage/cost/latency logging for every call."""

import asyncio
import json
import logging
import math
import os
import time
from dataclasses import dataclass

import anthropic
from pydantic import ValidationError

from app import usage as usage_module
from app.schemas import ROAST_TOOL, ROAST_TOOL_NAME, RoastOutput

logger = logging.getLogger("roaster.llm")

DEFAULT_MODEL = "claude-sonnet-5-5"
# Upper bound for ONE HTTP request to Claude. The per-request deadline below usually cuts it shorter.
LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "90"))

# Output token caps per call, about 2.5x the largest real output seen (rounded up), from the
# llm_call logs on 2026-11-19: snippet roasts peaked at 1,704 tokens out (Day 3 eval costs imply
# at most about 2,000), and repo roasts at 5,450 (8-file repo). Hitting the cap means invalid
# output (retried once, then 502), and the cap bounds what a timed-out call can cost.
DEFAULT_MAX_TOKENS = 5000
DEFAULT_REPO_MAX_TOKENS = 14000

# Overall time budget per roast request (linting, GitHub, every Claude call and retry), kept below
# the browser's own timeouts (180s paste, 240s repo in web/app/page.tsx) so the user gets our 504
# message instead of a generic abort.
DEFAULT_ROAST_DEADLINE_SECONDS = 150.0
DEFAULT_REPO_ROAST_DEADLINE_SECONDS = 210.0
# Don't start a Claude call (a roast attempt or an SDK retry) with less time left than this:
# it would most likely be cut off, and we'd pay for it anyway.
MIN_CALL_SECONDS = 15.0
# The SDK retries once (429, 5xx, connection errors, timeouts), but only when a full retry still
# fits before the deadline. Its backoff before a retry is a few seconds; this leaves room for it.
SDK_MAX_RETRIES = 1
RETRY_BACKOFF_ALLOWANCE_SECONDS = 5.0
TIMEOUT_MESSAGE = "The roast took too long, please try again."

# USD per 1M tokens (input, output). Unknown models log cost as None.
PRICING: dict[str, tuple[float, float]] = {
    "claude-fable-5-1": (10.00, 50.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-5": (5.00, 25.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

# Models that accept server-side refusal fallback (`fallbacks: "default"`).
FALLBACK_MODELS = {"claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# Forced tool use (tool_choice "tool"/"any") returns a 400 on these models. For them we send
# tool_choice "auto" + a strict tool + a prompt instruction naming the tool.
NO_FORCED_TOOL_CHOICE = {"claude-fable-5-1", "claude-mythos-5-1", "claude-opus-5-5", "claude-sonnet-5-5"}

MAX_ATTEMPTS = 2  # first try + one retry with the validation error

# Intended sampling temperature per roast level. NOT SENT: the anthropic SDK in use (2.x) sends
# API version 2026-10-21, which rejects `temperature` on every model (and the SDK no longer has
# the parameter). Tone is controlled by the level instructions in prompts/roast.md instead.
LEVEL_TEMPERATURE = {"mild": 0.5, "medium": 0.7, "savage": 0.9}


class LLMError(Exception):
    """Raised for any failure talking to the LLM. `status_code` is what the API should return."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def get_model() -> str:
    return os.environ.get("ROAST_MODEL") or DEFAULT_MODEL


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    price = PRICING.get(model)
    if price is None:
        return None
    return (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000


def budget_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Cost charged to the daily budget. An unpriced model is charged at the highest known
    prices, so the cap still holds (over-counting is safer than not counting)."""
    cost = estimate_cost(model, input_tokens, output_tokens)
    if cost is not None:
        return cost
    max_in = max(p[0] for p in PRICING.values())
    max_out = max(p[1] for p in PRICING.values())
    return (input_tokens * max_in + output_tokens * max_out) / 1_000_000


_client: anthropic.AsyncAnthropic | None = None


def get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise LLMError("ANTHROPIC_API_KEY is not set on the server.", status_code=500)
        _client = anthropic.AsyncAnthropic(timeout=LLM_TIMEOUT_SECONDS, max_retries=SDK_MAX_RETRIES)
    return _client


def _env_seconds(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        value = -1.0
    if not math.isfinite(value) or value <= 0:
        logger.warning("%s=%r is invalid; using %.0f", name, raw, default)
        return default
    return value


def _env_tokens(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = 0
    if value < 1:
        logger.warning("%s=%r is invalid; using %d", name, raw, default)
        return default
    return value


def max_tokens() -> int:
    """Output cap for a snippet roast (/roast)."""
    return _env_tokens("MAX_TOKENS", DEFAULT_MAX_TOKENS)


def repo_max_tokens() -> int:
    """Output cap for a repo roast (/roast-repo): more files, more issues."""
    return _env_tokens("REPO_MAX_TOKENS", DEFAULT_REPO_MAX_TOKENS)


def roast_deadline_seconds() -> float:
    return _env_seconds("ROAST_DEADLINE_SECONDS", DEFAULT_ROAST_DEADLINE_SECONDS)


def repo_roast_deadline_seconds() -> float:
    return _env_seconds("REPO_ROAST_DEADLINE_SECONDS", DEFAULT_REPO_ROAST_DEADLINE_SECONDS)


def deadline_after(seconds: float) -> float:
    """A deadline on the time.monotonic() clock."""
    return time.monotonic() + seconds


def call_plan(remaining: float) -> tuple[float, int]:
    """(per-request timeout, SDK max_retries) for a call with `remaining` seconds left.

    A retry is allowed only if the first request AND the retry can each run to their timeout and
    still finish before the deadline, so the SDK never starts a retry it can't finish.
    """
    if remaining >= 2 * MIN_CALL_SECONDS + RETRY_BACKOFF_ALLOWANCE_SECONDS:
        return min(LLM_TIMEOUT_SECONDS, (remaining - RETRY_BACKOFF_ALLOWANCE_SECONDS) / 2), SDK_MAX_RETRIES
    return min(LLM_TIMEOUT_SECONDS, remaining), 0


def timed_out_call_cost(model: str, messages: list[dict], output_cap: int) -> float:
    """Budget charge for a call that timed out, so it has no usage to read.

    We can't know what it cost: the API may finish (and bill) the request after we stop waiting.
    So charge the worst case: the whole prompt (about 3 characters per token, an overestimate for
    code) plus the call's full output cap (max_tokens).
    """
    chars = len(json.dumps(messages, default=str)) + len(json.dumps(ROAST_TOOL))
    return budget_cost(model, math.ceil(chars / 3), output_cap)


def served_by_fallback(response) -> bool:
    """True when a fallback model (not the requested one) produced this response.

    Per the server-side fallback beta, a `fallback_message` entry in usage.iterations means a
    fallback model ran (this also covers sticky turns, which carry no `fallback` content block).
    A final refusal means the fallback declined too, so it didn't serve the response.
    """
    iterations = getattr(response.usage, "iterations", None) or []
    ran = any(getattr(entry, "type", None) == "fallback_message" for entry in iterations)
    return ran and response.stop_reason != "refusal"


@dataclass
class RoastResult:
    output: RoastOutput
    requested_model: str
    model: str  # the model that answered the final (accepted) attempt
    served_by_fallback: bool
    attempts: int
    # Summed over all attempts; cost is None if any attempt's model has no known price.
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    latency_ms: float


async def roast(
    prompt: str, level: str, deadline: float | None = None, output_cap: int | None = None
) -> RoastResult:
    """Ask for a structured roast via one tool call; on invalid output (including a response cut
    off at max_tokens), retry once with the error.

    `deadline` (time.monotonic()) bounds the whole thing; it defaults to ROAST_DEADLINE_SECONDS
    from now. `output_cap` is max_tokens per call; it defaults to the snippet cap (MAX_TOKENS).
    Raises LLMError(502) if the second attempt is invalid too, and LLMError(504) if there's no
    time left to start an attempt or a call runs into the deadline.
    """
    if deadline is None:
        deadline = deadline_after(roast_deadline_seconds())
    if output_cap is None:
        output_cap = max_tokens()
    model = get_model()
    client = get_client()
    logger.info(
        "roast_params model=%s level=%s temperature_for_level=%s temperature_sent=False tool_choice=%s",
        model,
        level,
        LEVEL_TEMPERATURE.get(level),
        "auto" if model in NO_FORCED_TOOL_CHOICE else "tool",
    )
    messages: list[dict] = [{"role": "user", "content": prompt}]
    tokens_in = tokens_out = 0
    costs: list[float | None] = []
    latency = 0.0

    for attempt in range(1, MAX_ATTEMPTS + 1):
        response, call_ms = await _send(client, model, messages, attempt, deadline, output_cap)
        latency += call_ms
        tokens_in += response.usage.input_tokens
        tokens_out += response.usage.output_tokens
        costs.append(estimate_cost(response.model, response.usage.input_tokens, response.usage.output_tokens))

        if response.stop_reason == "refusal":
            raise LLMError("The model declined to roast this code.", 422)

        output, error, tool_use_id = parse_roast(response)
        if output is not None:
            total_cost = None if None in costs else sum(costs)
            logger.info(
                "roast_done attempts=%d tokens_in=%d tokens_out=%d cost_usd=%s latency_ms=%.0f",
                attempt,
                tokens_in,
                tokens_out,
                _fmt_cost(total_cost),
                latency,
            )
            return RoastResult(
                output=output,
                requested_model=model,
                model=response.model,
                served_by_fallback=served_by_fallback(response),
                attempts=attempt,
                input_tokens=tokens_in,
                output_tokens=tokens_out,
                cost_usd=total_cost,
                latency_ms=latency,
            )

        logger.warning("structured_output_invalid attempt=%d error=%s", attempt, error)
        if attempt == MAX_ATTEMPTS:
            raise LLMError(f"The model returned an invalid roast twice: {error}", 502)

        # Append-only retry: keep the model's turn exactly as returned, then report the error.
        messages.append({"role": "assistant", "content": response.content})
        retry_text = f"Your output was invalid: {error}. Call the {ROAST_TOOL_NAME} tool again with corrected input."
        if tool_use_id:
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": tool_use_id, "is_error": True, "content": retry_text}
                    ],
                }
            )
        else:
            messages.append({"role": "user", "content": retry_text})

    raise AssertionError("unreachable")


def parse_roast(response) -> tuple[RoastOutput | None, str | None, str | None]:
    """Return (output, error, tool_use_id). Exactly one of output/error is set."""
    calls = [b for b in response.content if b.type == "tool_use" and b.name == ROAST_TOOL_NAME]
    tool_use_id = calls[0].id if calls else None
    # Checked first: a cut-off response is never parsed, even if the partial tool input happens
    # to validate (e.g. the issues list stopped early). It's invalid output, so it gets retried.
    if response.stop_reason == "max_tokens":
        return None, "the output was cut off (max_tokens); keep it shorter", tool_use_id
    if not calls:
        return None, f"no {ROAST_TOOL_NAME} tool call in the response", None
    call = calls[0]
    try:
        return RoastOutput.model_validate(call.input), None, call.id
    except ValidationError as e:
        return None, _format_validation_error(e), call.id


def _format_validation_error(e: ValidationError) -> str:
    parts = []
    for err in e.errors(include_url=False)[:10]:
        loc = ".".join(str(x) for x in err["loc"]) or "input"
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)


async def _send(client, model: str, messages: list[dict], attempt: int, deadline: float, output_cap: int):
    """One Messages API call (plus at most one SDK retry), bounded by `deadline`, with error
    mapping and usage/cost/latency logging."""
    remaining = deadline - time.monotonic()
    if remaining < MIN_CALL_SECONDS:
        logger.warning("roast_deadline_skip attempt=%d remaining_s=%.1f (not starting a call)", attempt, remaining)
        raise LLMError(TIMEOUT_MESSAGE, 504)
    timeout, retries = call_plan(remaining)
    if retries != SDK_MAX_RETRIES:
        client = client.with_options(max_retries=retries)
    params = {
        "model": model,
        "max_tokens": output_cap,
        "messages": messages,
        "tools": [ROAST_TOOL],
        "tool_choice": _tool_choice(model),
        "timeout": timeout,
    }
    start = time.perf_counter()
    try:
        if model in FALLBACK_MODELS:
            call = client.beta.messages.create(**params, betas=[FALLBACK_BETA], fallbacks="default")
        else:
            call = client.messages.create(**params)
        # Hard stop at the deadline, whatever the SDK is doing (e.g. sleeping before a retry
        # because the API sent a long Retry-After).
        response = await asyncio.wait_for(call, timeout=max(deadline - time.monotonic(), 0.001))
    except (anthropic.APITimeoutError, TimeoutError) as e:
        # No usage to read, but the request(s) may still be billed: charge the worst case for
        # each request that may have run long. A second one (the SDK retry) can only have run if
        # we waited longer than one request's timeout; fast failures before a retry aren't billed.
        waited = time.perf_counter() - start
        requests = 1 + retries if waited > timeout else 1
        charge = timed_out_call_cost(model, messages, output_cap) * requests
        usage_module.tracker.record_llm_timeout(charge, attempt)
        logger.warning(
            "llm_timeout model=%s attempt=%d request_timeout_s=%.0f sdk_retries=%d waited_ms=%.0f "
            "charged_requests=%d budget_charge_usd=%.6f (estimated)",
            model,
            attempt,
            timeout,
            retries,
            waited * 1000,
            requests,
            charge,
        )
        raise LLMError(TIMEOUT_MESSAGE, 504) from e
    except anthropic.AuthenticationError as e:
        raise LLMError("LLM authentication failed. Check ANTHROPIC_API_KEY.", 500) from e
    except anthropic.NotFoundError as e:
        raise LLMError(f"Model not found: {model}. Check ROAST_MODEL.", 500) from e
    except anthropic.RateLimitError as e:
        raise LLMError("LLM rate limit hit. Try again shortly.", 503) from e
    except anthropic.BadRequestError as e:
        raise LLMError(f"LLM rejected the request: {e.message}", 502) from e
    except anthropic.APIStatusError as e:
        raise LLMError(f"LLM error ({e.status_code}).", 502) from e
    except anthropic.APIConnectionError as e:
        raise LLMError("Could not reach the LLM API.", 502) from e
    latency_ms = (time.perf_counter() - start) * 1000

    usage = response.usage
    cost = estimate_cost(response.model, usage.input_tokens, usage.output_tokens)
    # Every call counts toward the daily budget, including retries whose output was rejected.
    usage_tracker = usage_module.tracker
    usage_tracker.record_llm_call(budget_cost(response.model, usage.input_tokens, usage.output_tokens), attempt)
    if cost is None:
        usage_tracker.record_unpriced_call()
    logger.info(
        "llm_call requested_model=%s model=%s served_by_fallback=%s tokens_in=%d tokens_out=%d "
        "cost_usd=%s latency_ms=%.0f stop=%s attempt=%d request_id=%s",
        model,
        response.model,
        served_by_fallback(response),
        usage.input_tokens,
        usage.output_tokens,
        _fmt_cost(cost),
        latency_ms,
        response.stop_reason,
        attempt,
        getattr(response, "_request_id", None),
    )
    return response, latency_ms


def _tool_choice(model: str) -> dict:
    if model in NO_FORCED_TOOL_CHOICE:
        # The prompt names the tool; parse_roast treats a missing call as invalid output (retried).
        return {"type": "auto", "disable_parallel_tool_use": True}
    return {"type": "tool", "name": ROAST_TOOL_NAME, "disable_parallel_tool_use": True}

def _fmt_cost(cost: float | None) -> str:
    return "unknown" if cost is None else f"{cost:.6f}"
