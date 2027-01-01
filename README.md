<h1 align="center">
  <img src="logo.svg?v=2" alt="MirrorLake" width="280">
</h1>

<p align="center">
  <a href="https://github.com/dtraskas/mirrorlake/actions/workflows/ci.yml?query=branch%3Amain"><img src="https://github.com/dtraskas/mirrorlake/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status on main" /></a>
  <a href="https://github.com/dtraskas/mirrorlake/releases/tag/v0.0.3"><img src="https://img.shields.io/badge/release-v0.0.3-blue.svg" alt="Release v0.0.3" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-Apache%202.0-blue.svg" alt="Licence: Apache 2.0" /></a>
</p>

Test Databricks provisioning code offline with the official Python SDK.
MirrorLake handles SDK requests in memory, so your tests can manage catalogs and schemas,
manage job definitions and simulate runs without a workspace or credentials.

## Quick start

MirrorLake requires Python 3.11 or later. Install it from [PyPI](https://pypi.org/project/mirrorlake/)
in an active virtual environment with pip.

```sh
pip install mirrorlake
```

Or add it to an existing [uv](https://docs.astral.sh/uv/) project.

```sh
uv add mirrorlake
```

Both commands install the Databricks SDK as a dependency.

## Use it

Import `mirrorlake` and create `WorkspaceClient()` inside the mock scope.
Clients created there share state. Each new scope starts empty.

### Scope a block

Use the context manager when only part of a synchronous test needs local clients.

```python
from databricks.sdk import WorkspaceClient
import mirrorlake

with mirrorlake.mock():
    writer = WorkspaceClient()
    reader = WorkspaceClient()
    writer.catalogs.create(name="payments")
    assert reader.catalogs.get(name="payments").name == "payments"
```

### Decorate a test

Use the decorator when the whole synchronous test needs local clients.
Each invocation starts with an empty store.

```python
from databricks.sdk import WorkspaceClient
import mirrorlake

@mirrorlake.mock()
def test_provision():
    client = WorkspaceClient()
    job = client.jobs.create(name="daily_report")
    run = client.jobs.run_now(job_id=job.job_id, idempotency_token="daily-001")
    result = WorkspaceClient().jobs.get_run(run_id=run.run_id)
    assert result.state.life_cycle_state.value == "PENDING"
```

## Supported APIs

The table describes the current checkout. See the [changelog](CHANGELOG.md)
for features available in the published wheel.

| Area | SDK methods | Local behaviour |
| --- | --- | --- |
| [Unity Catalog](docs/api/unity-catalog/catalogs/README.md) | `catalogs.create`, `catalogs.get`, `catalogs.list`, `catalogs.update`, `catalogs.delete` | Create, list, read, update and rename catalogs. Delete catalogs with explicit force for user schemas. |
| [Schemas](docs/api/unity-catalog/schemas/README.md) | `schemas.create`, `schemas.get`, `schemas.list`, `schemas.delete`, `schemas.update` | Create, read and list schemas by catalog. Update metadata, rename schemas and delete empty user schemas. |
| [Job definitions](docs/api/jobs/README.md) | `jobs.create`, `jobs.get`, `jobs.list`, `jobs.update`, `jobs.reset`, `jobs.delete` | Store names and tasks, validate dependencies, filter by name and paginate results. |
| [Job runs](docs/api/jobs/runs/README.md) | `jobs.run_now`, `jobs.submit`, `jobs.get_run`, `jobs.list_runs`, `jobs.get_run_output`, `jobs.cancel_run` | Submit one-time tasks or run saved jobs, page through runs by job, read notebook output, reuse IDs on retry, schedule outcomes, cancel runs and exercise SDK waiters. |

## Documentation

- [Website](https://dtraskas.github.io/mirrorlake/)
- [Changelog](CHANGELOG.md)
- [Manual](docs/README.md) and [getting started](docs/getting-started/README.md)
- [Client setup and test isolation](docs/guides/clients/README.md)
- [Simulated time](docs/guides/time/README.md) and its [runnable example](examples/guides_time.py)
- [Offline route coverage, SDK inventory and compatibility monitoring](docs/guides/coverage/README.md)
- [CI, packaging and PyPI releases](docs/guides/packaging/README.md)
- Runnable examples for [catalogs](examples/api_unity_catalog_catalogs.py), [schemas](examples/api_unity_catalog_schemas.py), [jobs](examples/api_jobs.py) and [job runs](examples/api_jobs_runs.py)

## Limits

- Runs execute no task code. They stay pending until configured or canceled. Use `waiter.run_id` for immediate inspection or `waiter.result()` to poll on the simulated clock.
- Unsupported routes raise `NotImplementedError` with the HTTP method and path. Missing catalogs, schemas, jobs and runs raise `NotFound`.
- The context manager and decorator patch the SDK constructor process-wide. Use them in a single thread. Existing clients keep their original transport, including any live workspace connection.
- Local tests cover the supported SDK operations. They cannot establish workspace permissions or service parity.

## Development

To try the examples from a checkout, use [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/dtraskas/mirrorlake.git
cd mirrorlake
uv sync --locked
uv run --offline python examples/getting_started.py
```

The first sync may download dependencies. From then on, the examples run
offline. The example creates `payments` and reads it from a second client
in two independent scopes.

```text
Context: payments
Decorator: payments
```

See [Contributing](CONTRIBUTING.md) for setup, branch names and API changes.
Report security issues [privately](SECURITY.md).

Run the smoke test or the full offline suite from the repository root.

```sh
uv run --locked --offline python -m pytest -q tests/test_getting_started.py::test_offline_smoke
uv run --locked --offline python -m pytest -q
```

<!-- supported-features:start -->
## Supported Features

| Feature area | Status |
| --- | --- |
| Getting started | Supported |
| Client setup and test isolation | Partial |
| Catalogs | Partial |
| API coverage and contributions | Partial |
| Job definitions | Supported |
| Job runs and tasks | Partial |
| Shared test infrastructure | Partial |
| SDK compatibility | Supported |
| Catalog and schema management | Supported |

## Published releases

[v0.0.1](https://github.com/dtraskas/mirrorlake/releases/tag/v0.0.1), [v0.0.2](https://github.com/dtraskas/mirrorlake/releases/tag/v0.0.2), [v0.0.3](https://github.com/dtraskas/mirrorlake/releases/tag/v0.0.3)
<!-- supported-features:end -->

## Contributors

- [Dimitris Traskas (@dtraskas)](https://github.com/dtraskas) — creator and maintainer

## Licence

Copyright © 2026 Dimitris Traskas. MirrorLake is licensed under the
[Apache License, Version 2.0](LICENSE).

MirrorLake is an independent open-source project. It is not affiliated with,
endorsed by, or sponsored by Databricks, Inc.
