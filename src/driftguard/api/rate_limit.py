"""In-memory rate limiting and concurrency guard for public live LLM reruns."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime


class LiveRerunLimiter:
    """Thread-safe limiter enforcing per-IP hourly, daily global, and concurrency caps."""

    def __init__(
        self,
        per_ip_per_hour: int = 6,
        daily_global_cap: int = 60,
        max_concurrent: int = 2,
    ) -> None:
        self.per_ip_per_hour = max(1, per_ip_per_hour)
        self.daily_global_cap = max(1, daily_global_cap)
        self.max_concurrent = max(1, max_concurrent)

        self._lock = threading.Lock()
        self._ip_hits: dict[str, deque[float]] = defaultdict(deque)
        self._current_day: str = datetime.now(UTC).strftime("%Y-%m-%d")
        self._daily_count: int = 0
        self._active_count: int = 0

    def _roll_day_locked(self) -> None:
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        if today != self._current_day:
            self._current_day = today
            self._daily_count = 0

    def acquire(self, client_ip: str) -> tuple[bool, str, int]:
        """Attempt to reserve a live rerun slot.

        Returns `(allowed, reason, retry_after_seconds)`.
        """
        now = time.monotonic()
        window_seconds = 3600.0
        with self._lock:
            self._roll_day_locked()

            if self._active_count >= self.max_concurrent:
                return (
                    False,
                    f"concurrency cap reached ({self.max_concurrent} active live evaluations)",
                    15,
                )

            if self._daily_count >= self.daily_global_cap:
                now_utc = datetime.now(UTC)
                seconds_left = (
                    (23 - now_utc.hour) * 3600
                    + (59 - now_utc.minute) * 60
                    + (60 - now_utc.second)
                )
                return (
                    False,
                    f"daily global cap reached ({self.daily_global_cap} live evaluations/day)",
                    max(60, seconds_left),
                )

            hits = self._ip_hits[client_ip]
            while hits and (now - hits[0]) >= window_seconds:
                hits.popleft()
            if len(hits) >= self.per_ip_per_hour:
                retry_after = max(1, int(window_seconds - (now - hits[0])))
                return (
                    False,
                    f"per-IP hourly limit reached ({self.per_ip_per_hour} live evaluations/hour)",
                    retry_after,
                )

            hits.append(now)
            self._daily_count += 1
            self._active_count += 1
            return (True, "", 0)

    def release(self) -> None:
        """Release an active concurrency slot once a live rerun completes."""
        with self._lock:
            self._active_count = max(0, self._active_count - 1)
