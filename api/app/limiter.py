from __future__ import annotations

import time

from api.app.config import get_settings

_buckets: dict[str, list[float]] = {}


def reset_rate_limit() -> None:
    _buckets.clear()


def allow(ip: str) -> bool:
    limit = max(1, get_settings().rate_limit_per_minute)
    now = time.monotonic()
    bucket = [stamp for stamp in _buckets.get(ip, []) if now - stamp < 60]
    if len(bucket) >= limit:
        _buckets[ip] = bucket
        return False
    bucket.append(now)
    _buckets[ip] = bucket
    return True
