"""Drive the SDK's Jobs polling loop with the clock of its originating client."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from functools import wraps
from unittest.mock import patch

from databricks.sdk.service import jobs as sdk_jobs

from ._clock import Clock


class _PollingTime:
    def __init__(self, clock: Clock, timeout: timedelta) -> None:
        self.clock = clock
        self.start = clock.instant
        self.timeout = timeout

    def time(self) -> float:
        # The SDK adds the timeout to its first reading. Start at zero so
        # fractional start times cannot round the deadline past the final tick.
        return (self.clock.instant - self.start).total_seconds()

    def sleep(self, seconds: float) -> None:
        remaining = self.timeout - (self.clock.instant - self.start)
        self.clock.advance(max(0.0, min(seconds, remaining.total_seconds())))

    @staticmethod
    def random() -> float:
        return 0.0


def bind_waiter(jobs: sdk_jobs.JobsAPI, clock: Clock) -> None:
    wait = jobs.wait_get_run_job_terminated_or_skipped

    @wraps(wait)
    def poll(
        run_id: int,
        timeout: timedelta = timedelta(minutes=20),
        callback: Callable[[sdk_jobs.Run], None] | None = None,
    ) -> sdk_jobs.Run:
        # The pinned SDK reads time and jitter from its Jobs module. Limit the
        # substitution to polling and leave Python's time and random modules alone.
        timing = _PollingTime(clock, timeout)
        with patch.object(sdk_jobs, "time", timing), patch.object(sdk_jobs, "random", timing):
            return wait(run_id=run_id, timeout=timeout, callback=callback)

    setattr(jobs, "wait_get_run_job_terminated_or_skipped", poll)
