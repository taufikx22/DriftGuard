"""Retry wrapper with bounded exponential backoff and jitter."""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def execute_with_retry(
    fn: Callable[[], T],
    max_retries: int = 2,
    base_delay_seconds: float = 0.05,
    max_delay_seconds: float = 1.0,
) -> tuple[T, int]:
    """Run `fn`, retrying transient exceptions with exponential backoff.

    Returns `(result, retry_count)`.
    """
    attempt = 0
    while True:
        try:
            return fn(), attempt
        except Exception:
            if attempt >= max_retries:
                raise
            delay = min(max_delay_seconds, base_delay_seconds * (2**attempt))
            delay *= random.uniform(0.7, 1.3)
            time.sleep(delay)
            attempt += 1
