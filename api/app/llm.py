"""Claude API wrapper: one call, with timeout, error mapping and usage/cost/latency logging."""

import logging
import os
import time

import anthropic

logger = logging.getLogger("roaster.llm")

DEFAULT_MODEL = "claude-sonnet-5-5"
LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "90"))
MAX_TOKENS = 16000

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


_client: anthropic.AsyncAnthropic | None = None


def get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise LLMError("ANTHROPIC_API_KEY is not set on the server.", status_code=500)
        _client = anthropic.AsyncAnthropic(timeout=LLM_TIMEOUT_SECONDS, max_retries=2)
    return _client


async def complete(prompt: str) -> str:
    """Send a single-turn prompt and return the text reply."""
    model = get_model()
    client = get_client()
    params = {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "messages": [{"role": "user", "content": prompt}],
    }

    start = time.perf_counter()
    try:
        if model in FALLBACK_MODELS:
            response = await client.beta.messages.create(
                **params, betas=[FALLBACK_BETA], fallbacks="default"
            )
        else:
            response = await client.messages.create(**params)
    except anthropic.APITimeoutError as e:
        raise LLMError(f"LLM timed out after {LLM_TIMEOUT_SECONDS:.0f}s.", 504) from e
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
    logger.info(
        "llm_call model=%s served_by=%s tokens_in=%d tokens_out=%d cost_usd=%s latency_ms=%.0f stop=%s request_id=%s",
        model,
        response.model,
        usage.input_tokens,
        usage.output_tokens,
        _fmt_cost(estimate_cost(response.model, usage.input_tokens, usage.output_tokens)),
        latency_ms,
        response.stop_reason,
        getattr(response, "_request_id", None),
    )

    if response.stop_reason == "refusal":
        raise LLMError("The model declined to roast this code.", 422)

    text = "".join(block.text for block in response.content if block.type == "text").strip()
    if not text:
        raise LLMError("LLM returned an empty response.", 502)
    return text


def _fmt_cost(cost: float | None) -> str:
    return "unknown" if cost is None else f"{cost:.6f}"
