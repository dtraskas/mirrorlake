"""An in-memory HTTP transport for the official Databricks SDK."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Never
from unittest.mock import patch

import requests_mock
from databricks.sdk import WorkspaceClient

from ._clock import Clock
from ._waiter import bind_waiter
from .catalogs import CatalogStore
from .jobs import JobStore

HOST = "https://mirrorlake.invalid"
_sdk_init = WorkspaceClient.__init__


class _Controls(Clock):
    def __init__(self, start_time: float, jobs: JobStore) -> None:
        super().__init__(start_time)
        self._jobs = jobs

    def configure_run(
        self,
        run_id: int,
        *,
        start_after: float = 1,
        finish_after: float = 2,
        failure: str | None = None,
        output: str | None = None,
    ) -> None:
        """Schedule a run relative to the current simulated time."""
        self._jobs.configure_run(self, run_id, start_after, finish_after, failure, output)


def _unsupported(request: requests_mock.Request, context: requests_mock.Context) -> Never:
    raise NotImplementedError(f"Blocked unsupported route {request.method} {request.path}")


@contextmanager
def mock(*, start_time: float = 0) -> Iterator[_Controls]:
    """Share local state across new WorkspaceClient() instances in one synchronous scope.

    Each context block or decorated call starts empty and restores the constructor on exit.
    """
    jobs = JobStore()
    controls = _Controls(start_time, jobs)
    adapter = requests_mock.Adapter(case_sensitive=True)
    # The last matching route wins, so register the fallback first.
    adapter.register_uri(requests_mock.ANY, requests_mock.ANY, json=_unsupported)
    # The SDK probes host metadata during client construction.
    adapter.register_uri("GET", f"{HOST}/.well-known/databricks-config", json={})
    CatalogStore().register(adapter, HOST)
    jobs.register(adapter, HOST)

    def local_init(client: WorkspaceClient) -> None:
        _sdk_init(
            client,
            host=HOST,
            token="local-only",
            auth_type="pat",
            # An explicit empty profile overrides DATABRICKS_CONFIG_PROFILE.
            profile="",
            http_adapter=adapter,
        )
        bind_waiter(client.jobs, controls)

    with patch.object(WorkspaceClient, "__init__", local_init):
        yield controls
