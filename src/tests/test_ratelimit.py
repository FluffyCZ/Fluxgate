import time

from fluxgate.middleware.ratelimit import TokenBucketRateLimiter


def test_rate_limiter_blocks_after_capacity_and_refills(monkeypatch):
    fake_time = 100.0
    monkeypatch.setattr(time, "monotonic", lambda: fake_time)

    limiter = TokenBucketRateLimiter(capacity=2, refill_rate=1.0)

    # First 2 requests go thru (runs out of capacity)
    assert limiter.allow_request("10.0.0.1") == (True, 0.0)
    assert limiter.allow_request("10.0.0.1") == (True, 0.0)

    # Third instant request gets blocked
    allowed, wait = limiter.allow_request("10.0.0.1")
    assert allowed is False
    assert wait == 1.0

    # A different IP has it's own bucket
    assert limiter.allow_request("10.0.0.2") == (True, 0.0)

    # Changes time by 1 second -> 1 token gets restored
    fake_time += 1.0
    assert limiter.allow_request("10.0.0.1") == (True, 0.0)