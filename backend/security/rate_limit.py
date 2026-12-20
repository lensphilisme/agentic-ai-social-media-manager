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



    def allow_all(self, keys: list[str]) -> bool:
        """Allow only if EVERY key is under the limit, counting the
        request against all of them or none of them.

        A denied request must not consume budget from the buckets
        that would have allowed it (e.g. a team member blocked by
        the shared workspace bucket must not also burn their
        per-actor sub-limit on a request that never ran).
        """
        unique = list(dict.fromkeys(keys))
        if not unique:
            return True
        if len(unique) == 1:
            return self.allow(unique[0])
        now = time.time()
        window = int(now // 60)
        if self._redis is not None:
            redis_keys = [
                f"api-rate:{self.namespace}:{window}:"
                f"{hashlib.sha256(key.encode()).hexdigest()}"
                for key in unique
            ]
            # Atomic check-then-increment across all keys: if any
            # bucket is already at the limit, increment none.
            count = self._redis.eval(
                "for i=1,#KEYS do "
                "if tonumber(redis.call('GET',KEYS[i]) or '0') >= "
                "tonumber(ARGV[1]) then return 0 end end "
                "for i=1,#KEYS do local n=redis.call('INCR',KEYS[i]); "
                "if n==1 then redis.call('EXPIRE',KEYS[i],120) end end "
                "return 1",
                len(redis_keys), *redis_keys, self._max)
            return int(count) == 1
        prefixed = [f"{self.namespace}:{key}" for key in unique]
        with self._lock:
            if len(self._buckets) >= 10000:
                self._buckets = {
                    k: b for k, b in self._buckets.items()
                    if b.window_start == window}
                if (len(self._buckets) >= 10000
                        and any(k not in self._buckets
                                for k in prefixed)):
                    return False
            for key in prefixed:
                bucket = self._buckets.get(key)
                if (bucket is not None
                        and int(bucket.window_start) == window
                        and bucket.count >= self._max):
                    return False
            for key in prefixed:
                bucket = self._buckets.get(key)
                if bucket is None or int(bucket.window_start) != window:
                    self._buckets[key] = Bucket(
                        window_start=float(window), count=1)
                else:
                    bucket.count += 1
            return True


def write_bucket_keys(*, actor_id: int | None,
                      workspace_owner_id: int | None,
                      client_key: str) -> list[str]:
    """Bucket keys one write request must draw from (wave 8).

    Authenticated writes draw from BOTH:

    - the WORKSPACE bucket (``global:workspace:<owner id>``) — every
      team member acting in the same workspace shares one write
      budget, so adding members cannot multiply the workspace's
      write rate; and
    - the per-ACTOR sub-limit (``global:account:<actor id>``) — one
      actor who belongs to many workspaces cannot multiply their
      own write rate by hopping between workspaces.

    Solo users (owner == actor) draw from both keys at the same
    limit, so their effective budget is exactly what it was before
    workspace bucketing. Unauthenticated writes keep the single
    per-client (gateway/IP) bucket.
    """
    if actor_id is None:
        return [f"global:{client_key}"]
    owner_id = workspace_owner_id if workspace_owner_id is not None \
        else actor_id
    return [f"global:workspace:{int(owner_id)}",
            f"global:account:{int(actor_id)}"]
