import time
from collections import defaultdict, deque
from typing import Deque, Dict
from fastapi import HTTPException, Request, status
from backend.core.config import get_settings


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int = 60, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._buckets[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            retry_after = max(1, int(self.window_seconds - (now - bucket[0])))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait before trying again.",
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)

    def reset(self):
        self._buckets.clear()


_default_limiter = SlidingWindowRateLimiter(max_requests=get_settings().RATE_LIMIT_PER_MINUTE, window_seconds=60)
_strict_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)


def rate_limit(strict: bool = False):
    limiter = _strict_limiter if strict else _default_limiter

    async def _dependency(request: Request):
        client_ip = request.client.host if request.client else "unknown"
        key = f"{client_ip}:{request.url.path}"
        limiter.check(key)

    return _dependency
