import logging
import random
import time

log = logging.getLogger(__name__)

RETRYABLE_CODES = {429, 500, 502, 503, 504}


def is_retryable(exc: Exception) -> bool:
    return getattr(exc, "code", None) in RETRYABLE_CODES


def call_with_retry(fn, attempts: int = 3, base_delay: float = 1.0, sleep=time.sleep):
    """Call fn(). On a temporary error wait 1x, 2x, 4x... base_delay (plus jitter), then retry."""
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as exc:
            if attempt >= attempts or not is_retryable(exc):
                raise
            delay = base_delay * 2 ** (attempt - 1) + random.uniform(0, base_delay / 2)
            log.warning(
                "temporary model error (code %s), retry %d of %d in %.1fs",
                getattr(exc, "code", None), attempt, attempts - 1, delay,
            )
            sleep(delay)