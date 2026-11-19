"""In-memory cost and usage tracking: the daily budget cap and the counters behind GET /stats.

Single instance only: everything here lives in this process, so it's per instance and resets on
restart (including today's spend). The Anthropic Console spend limit is the hard backstop.
"""

import logging
import math
import os
import threading
import time
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime

logger = logging.getLogger("roaster.usage")

DEFAULT_DAILY_BUDGET_USD = 1.00
WARN_AT_FRACTION = 0.8
BUDGET_EXHAUSTED = "Daily roast budget used up, try again tomorrow."
DROP_REASONS = ("invented_linter", "bad_line", "missing_input", "bad_file")


def daily_budget_usd() -> float:
    raw = os.environ.get("DAILY_BUDGET_USD", "").strip()
    if not raw:
        return DEFAULT_DAILY_BUDGET_USD
    try:
        value = float(raw)
    except ValueError:
        value = -1.0
    if not math.isfinite(value) or value < 0:
        logger.warning("DAILY_BUDGET_USD=%r is invalid; using %.2f", raw, DEFAULT_DAILY_BUDGET_USD)
        return DEFAULT_DAILY_BUDGET_USD
    return value  # 0 is allowed: it switches roasting off.


def _utc_today() -> date:
    return datetime.now(UTC).date()


class UsageTracker:
    def __init__(self, today: Callable[[], date] = _utc_today):
        self._today = today
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        self.started_at = datetime.now(UTC)
        self._started_monotonic = time.monotonic()
        # Today (UTC). Cost counts every Claude call, including retries and failed roasts.
        self.day = self._today()
        self.cost_today = 0.0
        self.roasts_today = 0
        self._warned_today = False
        self._exhausted_logged_today = False
        # Since the process started.
        self.llm_calls = 0
        self.unpriced_llm_calls = 0
        self.llm_timeouts = 0
        self.retries = 0
        self.roasts: Counter[str] = Counter()
        self._roast_cost_sum = 0.0
        self._roast_cost_n = 0
        self._latency_sum_ms = 0.0
        self.served_by_fallback = 0
        self.drops: Counter[str] = Counter({reason: 0 for reason in DROP_REASONS})
        self.score_inconsistent = 0
        self.category_inconsistent = 0
        self.rate_limited: Counter[str] = Counter({"roast": 0, "roast_repo": 0})
        self.budget_rejections = 0

    def _roll_day(self) -> None:
        today = self._today()
        if today != self.day:
            self.day = today
            self.cost_today = 0.0
            self.roasts_today = 0
            self._warned_today = False
            self._exhausted_logged_today = False

    # --- budget -------------------------------------------------------------------------------

    def budget_exhausted(self) -> bool:
        with self._lock:
            self._roll_day()
            return self.cost_today >= daily_budget_usd()

    def record_llm_call(self, cost_usd: float, attempt: int) -> None:
        """Called once per Claude API call (every call is billed, even if its output is rejected)."""
        budget = daily_budget_usd()
        with self._lock:
            self._roll_day()
            self.llm_calls += 1
            if attempt > 1:
                self.retries += 1
            self.cost_today += cost_usd
            if not self._warned_today and self.cost_today >= WARN_AT_FRACTION * budget:
                self._warned_today = True
                logger.warning(
                    "daily_budget_warning spent_usd=%.4f budget_usd=%.2f (%.0f%% used)",
                    self.cost_today,
                    budget,
                    100 * self.cost_today / budget if budget else 100,
                )
            if not self._exhausted_logged_today and self.cost_today >= budget:
                self._exhausted_logged_today = True
                logger.warning(
                    "daily_budget_reached spent_usd=%.4f budget_usd=%.2f; roasts are off until 00:00 UTC",
                    self.cost_today,
                    budget,
                )

    def record_llm_timeout(self, estimated_cost_usd: float, attempt: int) -> None:
        """A Claude call that ran into the deadline: no usage came back, so the caller passes a
        worst-case estimate. It counts toward today's budget like any other call."""
        self.record_llm_call(estimated_cost_usd, attempt)
        with self._lock:
            self.llm_timeouts += 1

    def record_unpriced_call(self) -> None:
        with self._lock:
            self.unpriced_llm_calls += 1

    def record_budget_rejection(self) -> None:
        with self._lock:
            self.budget_rejections += 1

    # --- stats --------------------------------------------------------------------------------

    def record_rate_limited(self, endpoint: str) -> None:
        with self._lock:
            self.rate_limited[endpoint] += 1

    def record_roast(
        self,
        endpoint: str,
        cost_usd: float | None,
        latency_ms: float,
        served_by_fallback: bool,
        verification,
    ) -> None:
        """Called once per successful roast (after verification)."""
        with self._lock:
            self._roll_day()
            self.roasts[endpoint] += 1
            self.roasts_today += 1
            if cost_usd is not None:
                self._roast_cost_sum += cost_usd
                self._roast_cost_n += 1
            self._latency_sum_ms += latency_ms
            if served_by_fallback:
                self.served_by_fallback += 1
            for reason in DROP_REASONS:
                self.drops[reason] += getattr(verification, f"dropped_{reason}", 0)
            self.score_inconsistent += int(verification.score_inconsistent)
            self.category_inconsistent += int(verification.category_inconsistent)

    def snapshot(self) -> dict:
        budget = daily_budget_usd()
        with self._lock:
            self._roll_day()
            total = sum(self.roasts.values())
            return {
                "started_at": self.started_at.isoformat(timespec="seconds"),
                "uptime_seconds": round(time.monotonic() - self._started_monotonic),
                "note": "In-memory, per instance: everything resets when the API restarts.",
                "today": {
                    "date_utc": self.day.isoformat(),
                    "roasts": self.roasts_today,
                    "cost_usd": round(self.cost_today, 6),
                    "budget_usd": budget,
                    "budget_used_pct": round(100 * self.cost_today / budget, 1) if budget else None,
                    "budget_exhausted": self.cost_today >= budget,
                },
                "since_start": {
                    "roasts": total,
                    "roasts_by_endpoint": {"roast": self.roasts["roast"], "roast_repo": self.roasts["roast_repo"]},
                    "llm_calls": self.llm_calls,
                    "unpriced_llm_calls": self.unpriced_llm_calls,
                    "llm_timeouts": self.llm_timeouts,
                    "avg_cost_usd": round(self._roast_cost_sum / self._roast_cost_n, 6) if self._roast_cost_n else None,
                    "avg_latency_ms": round(self._latency_sum_ms / total) if total else None,
                    "retries": self.retries,
                    "served_by_fallback": self.served_by_fallback,
                    "verification_drops": dict(self.drops),
                    "score_inconsistent": self.score_inconsistent,
                    "category_inconsistent": self.category_inconsistent,
                    "rate_limit_rejections": dict(self.rate_limited),
                    "budget_rejections": self.budget_rejections,
                },
            }


tracker = UsageTracker()
