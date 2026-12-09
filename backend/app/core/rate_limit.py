"""In-memory sliding-window limiter for failed sign-ins (per email and per client IP).

Scope: a single backend process (the MVP deployment). Multiple workers or replicas would each
keep their own counts; a shared store would be needed then.
"""

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable


class FailureLimiter:
    def __init__(
        self,
        max_failures: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_failures = max_failures
        self.window = window_seconds
        self._clock = clock
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        entries = self._failures[key]
        while entries and now - entries[0] >= self.window:
            entries.popleft()
        if not entries:
            self._failures.pop(key, None)
            return deque()
        return entries

    def retry_after(self, *keys: str) -> float | None:
        """Seconds until a blocked key frees up, or None if no key is blocked."""
        now = self._clock()
        with self._lock:
            waits = [
                self.window - (now - entries[0])
                for key in keys
                if len(entries := self._prune(key, now)) >= self.max_failures
            ]
        return max(waits) if waits else None

    def record_failure(self, *keys: str) -> None:
        now = self._clock()
        with self._lock:
            for key in keys:
                self._prune(key, now)
                self._failures[key].append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
