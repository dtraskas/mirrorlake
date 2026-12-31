# MirrorLake manual

- [Getting started](getting-started/README.md) covers installation, the smoke test and the MVP examples.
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
