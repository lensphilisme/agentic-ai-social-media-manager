from __future__ import annotations

import time
import hashlib
import re
import threading
from dataclasses import dataclass


@dataclass
class Bucket:
    window_start: float
    count: int


class FixedWindowRateLimiter:
    """
    Simple fixed-window rate limiter.

    Notes:
    - In production, prefer a shared store (Redis) so multiple API instances share limits.
    - Every limiter MUST have its own ``namespace``: the namespace is
      part of both the Redis key and the in-memory bucket key, so
      e.g. the read budget and the write budget can never draw from
      the same counter for the same client (601 GETs must not 429
      the next POST just because both used key "global:<client>").
    """

    def __init__(self, *, max_per_minute: int, redis_url: str | None = None,
                 namespace: str = "default") -> None:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", namespace or ""):
            raise ValueError(f"invalid rate-limit namespace: {namespace!r}")
        self.namespace = namespace
        self._max = max(1, int(max_per_minute))
        self._buckets: dict[str, Bucket] = {}
        self._lock = threading.Lock()
        self._redis = None
        if redis_url:
            import redis
            self._redis = redis.Redis.from_url(redis_url, socket_timeout=2, socket_connect_timeout=2)

    def allow(self, key: str) -> bool:
        now = time.time()
        window = int(now // 60)
        if self._redis is not None:
            digest = hashlib.sha256(key.encode()).hexdigest()
            count = self._redis.eval("local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],120) end; return n",
                                     1, f"api-rate:{self.namespace}:{window}:{digest}")
            return int(count) <= self._max
        key = f"{self.namespace}:{key}"
        with self._lock:
            if len(self._buckets) >= 10000:
                self._buckets = {k: b for k, b in self._buckets.items() if b.window_start == window}
                if len(self._buckets) >= 10000 and key not in self._buckets:
                    return False
            bucket = self._buckets.get(key)
            if bucket is None or int(bucket.window_start) != window:
                self._buckets[key] = Bucket(window_start=float(window), count=1)
                return True
            if bucket.count >= self._max:
                return False
            bucket.count += 1
            return True

