"""Thread-safe in-memory cooldown cache to prevent alert storms from spamming LLM/Slack."""

from __future__ import annotations

import threading
import time
from typing import Callable


class AlertDeduplicator:
    def __init__(
        self,
        cooldown_seconds: int = 900,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._cooldown_seconds = max(0, cooldown_seconds)
        self._clock = clock
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def should_investigate(self, key: str) -> bool:
        """Return True if this alert key should be investigated now, recording the attempt."""
        if self._cooldown_seconds == 0:
            return True

        now = self._clock()
        with self._lock:
            self._prune(now)
            last_seen = self._seen.get(key)
            if last_seen is not None and (now - last_seen) < self._cooldown_seconds:
                return False
            self._seen[key] = now
            return True

    def clear(self, key: str) -> None:
        """Forget a key (e.g., when an alert resolves)."""
        with self._lock:
            self._seen.pop(key, None)

    def _prune(self, now: float) -> None:
        cutoff = now - self._cooldown_seconds
        expired = [k for k, ts in self._seen.items() if ts <= cutoff]
        for k in expired:
            del self._seen[k]
