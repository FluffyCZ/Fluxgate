import time
from dataclasses import dataclass


@dataclass
class _Bucket:
    tokens: float
    last_refill: float


class TokenBucketRateLimiter:
    """Limits the number of requests on a single IP adress using the Token Bucket algorithm."""

    def __init__(self, capacity: int = 10, refill_rate: float = 2.0) -> None:
        if capacity <= 0 or refill_rate <= 0:
            raise ValueError("Capacity and speed of refill must be a whole number (>=0)")
        self.capacity = float(capacity)
        self.refill_rate = refill_rate
        self._buckets: dict[str, _Bucket] = {}

    def allow_request(self, client_ip: str) -> tuple[bool, float]:
        """
        Checks if clients has an available token.
        Returns (enabled: bool, wait_time_in_seconds: float)
        """
        now = time.monotonic()
        bucket = self._buckets.get(client_ip)

        if bucket is None:
            bucket = _Bucket(tokens=self.capacity, last_refill=now)
            self._buckets[client_ip] = bucket
        else:
            elapsed = now - bucket.last_refill
            bucket.tokens = min(self.capacity, bucket.tokens + elapsed * self.refill_rate)
            bucket.last_refill = now

        if bucket.tokens >= 1.0:
            bucket.tokens -= 1.0
            return True, 0.0

        wait_time = (1.0 - bucket.tokens) / self.refill_rate
        return False, wait_time