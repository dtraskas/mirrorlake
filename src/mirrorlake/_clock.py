"""A manual clock shared by the services in one mock scope."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from heapq import heappop, heappush
from itertools import count
from math import isfinite


def _duration(seconds: float) -> timedelta:
    if not isfinite(seconds) or seconds < 0:
        raise ValueError("Expected a finite, non-negative duration in seconds.")
    return timedelta(seconds=seconds)


class Clock:
    def __init__(self, start_time: float) -> None:
        self._now = timedelta(seconds=start_time)
        self._order = count()
        self._events: list[tuple[timedelta, int, Callable[[], None]]] = []

    @property
    def now(self) -> float:
        return self._now.total_seconds()

    @property
    def instant(self) -> timedelta:
        """Read the clock at its native precision for deadline arithmetic."""
        return self._now

    def schedule(self, delay: float, callback: Callable[[], None]) -> None:
        deadline = self._now + _duration(delay)
        heappush(self._events, (deadline, next(self._order), callback))

    def advance(self, seconds: float) -> None:
        target = self._now + _duration(seconds)
        while self._events and self._events[0][0] <= target:
            self._now, _, callback = heappop(self._events)
            callback()
        self._now = max(self._now, target)
