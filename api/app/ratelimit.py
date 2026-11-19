"""Per-client-IP rate limits, kept in memory.

Single instance only: the counters live in this process, so they are per instance and reset on
restart. That's fine for one API instance; several instances would need a shared store (e.g. Redis).
"""

import ipaddress
import logging
import math
import os
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import Request

logger = logging.getLogger("roaster.ratelimit")

WINDOW_SECONDS = 3600
# Once this many clients are tracked, forget the ones with no requests inside the window.
_SWEEP_AT_KEYS = 10_000


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        logger.warning("%s=%r is not a whole number; using %d", name, raw, default)
        return default
    if value < 1:
        logger.warning("%s must be at least 1; using %d", name, default)
        return default
    return value


class RateLimiter:
    """Sliding window: at most `limit` requests per `window` seconds per key."""

    def __init__(self, limit: int, window: float = WINDOW_SECONDS, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window = window
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> float | None:
        """Record a request and return None if it's allowed, else the seconds until it would be."""
        now = self._clock()
        with self._lock:
            if len(self._hits) >= _SWEEP_AT_KEYS:
                self._sweep(now)
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                # Rejected requests aren't recorded, so retrying early doesn't push the wait back.
                return hits[0] + self.window - now
            hits.append(now)
            return None

    def _sweep(self, now: float) -> None:
        for key in [k for k, hits in self._hits.items() if not hits or hits[-1] <= now - self.window]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


# /roast-repo costs more (GitHub calls, up to 8 lint runs, a bigger prompt), so it gets fewer.
roast_limiter = RateLimiter(_env_int("ROAST_LIMIT_PER_HOUR", 10))
repo_limiter = RateLimiter(_env_int("REPO_ROAST_LIMIT_PER_HOUR", 3))


def retry_after_seconds(wait: float) -> int:
    return max(1, math.ceil(wait))


def limit_message(limit: int, what: str, retry_after: int) -> str:
    if retry_after < 60:
        when = f"{retry_after} second{'s' if retry_after != 1 else ''}"
    else:
        minutes = math.ceil(retry_after / 60)
        when = f"{minutes} minute{'s' if minutes != 1 else ''}"
    return f"Slow down! The limit is {limit} {what} per hour. Try again in {when}."


def trust_proxy() -> bool:
    return os.environ.get("TRUST_PROXY", "").strip().lower() in {"1", "true", "yes"}


def trusted_proxy_hops() -> int:
    return _env_int("TRUSTED_PROXY_HOPS", 1)


def client_ip(request: Request) -> str:
    """The client address used as the rate-limit key.

    Without TRUST_PROXY, X-Forwarded-For is ignored completely and the TCP peer address is used:
    anyone can send that header, so believing it would let a client pick a fresh "IP" per request.

    With TRUST_PROXY=true (behind Render's proxy, where the TCP peer is the proxy itself), the
    address comes from X-Forwarded-For, read from the RIGHT. Each proxy appends the address it
    received the connection from, so the right-most entry was written by our own proxy and is the
    real client. Everything to its left was supplied by the client and may be forged: a request
    sent with "X-Forwarded-For: 1.2.3.4" arrives as "1.2.3.4, <real ip>". Taking the left-most
    entry would let anyone bypass the limit by changing that header on every request.

    TRUSTED_PROXY_HOPS (default 1) is the number of proxies that append to the header. If there
    are two (e.g. a CDN in front of the load balancer), the client is the 2nd entry from the right.
    """
    peer = request.client.host if request.client else "unknown"
    if not trust_proxy():
        return _rate_key(peer)

    # Several X-Forwarded-For headers are equivalent to one comma-joined header, in order.
    forwarded = [
        part.strip() for header in request.headers.getlist("x-forwarded-for") for part in header.split(",") if part.strip()
    ]
    if not forwarded:
        return _rate_key(peer)
    hops = trusted_proxy_hops()
    # Fewer entries than proxies: the left-most is what the first proxy saw.
    candidate = forwarded[-hops] if len(forwarded) >= hops else forwarded[0]
    key = _rate_key(candidate, fallback=peer)
    logger.debug("client_ip key=%s forwarded_for=%s peer=%s hops=%d", key, forwarded, peer, hops)
    return key


def _rate_key(address: str, fallback: str | None = None) -> str:
    """Normalize an address. IPv6 clients are grouped by /64: one home or server usually gets a
    whole /64, so limiting single IPv6 addresses would let one client rotate through billions."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        if fallback is not None:
            return _rate_key(fallback)
        return address  # e.g. "testclient"; still a stable key
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)
