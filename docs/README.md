# MirrorLake manual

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

- [Getting started](getting-started/README.md) covers installation, the first offline example and the repository smoke test.
- [Clients](guides/clients/README.md) explains both mocking styles, client lifetimes and the network guard.
- [Simulated time](guides/time/README.md) shows how to advance a scope's clock and schedule transitions.
- [Offline route coverage](guides/coverage/README.md) checks unsupported requests alongside a registered route.
- [Unity Catalog catalogs](api/unity-catalog/catalogs/README.md) covers catalog metadata, pagination, renames and forced deletion.
- [Unity Catalog schemas](api/unity-catalog/schemas/README.md) covers qualified names, per-catalog metadata and protected schemas.
- [Jobs](api/jobs/README.md) covers local job definitions.
- [Job runs](api/jobs/runs/README.md) covers one-time submissions, simulated outcomes, paginated listings and notebook output.
- [CI and packaging](guides/packaging/README.md) covers wheel installation and PyPI releases.

## Completing an API change

Run the offline tests, update the API chapter and run its example.
Link each new guide or API chapter here.
