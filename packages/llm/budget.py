"""Requests-per-minute budget. Being refused here is cheaper than a 429 mid-demo."""

import time
from collections import deque
from collections.abc import Callable


class RequestBudget:
    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit = per_minute
        self._clock = clock
        self._recent: deque[float] = deque()

    def try_spend(self) -> bool:
        now = self._clock()
        while self._recent and now - self._recent[0] >= 60:
            self._recent.popleft()
        if len(self._recent) >= self._limit:
            return False
        self._recent.append(now)
        return True
