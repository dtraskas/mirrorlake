# Changelog

## 0.0.3

### Added

- Create catalogs with comments and string properties.
- Create and retrieve schemas by qualified name within each catalog.
- List catalogs and schemas with automatic pagination and built-in schemas.
- Delete empty user schemas while protecting system schemas.
- Update catalog and schema comments and properties independently.
- Rename catalogs and schemas while preserving metadata and child relationships.
- Delete catalogs, requiring explicit force when user schemas exist.

### Fixed

- Reject duplicate catalog creation and preserve the original metadata.

## [0.0.2](https://github.com/dtraskas/mirrorlake/releases/tag/v0.0.2) — 2026-12-31

### Added

- Submit a one-time task without creating a job definition.
- List runs by job with automatic pagination and retrieve simulated notebook output.
- Check SDK compatibility against a pinned baseline and monitor new stable SDK releases.

## [0.0.1](https://github.com/dtraskas/mirrorlake/releases/tag/v0.0.1) — 2026-12-30

The first MirrorLake release supports offline tests with the official
Databricks Python SDK. No live workspace or credentials are required.

### Added

- Use `mirrorlake.mock()` as a context manager or decorator. Clients created
  in the same scope share state, and each new scope starts empty.
- Create and retrieve standard Unity Catalog catalogs.
- Set a starting time, schedule callbacks and advance each mock scope's clock
  without sleeping.
- Create, retrieve, list, update, reset and delete job definitions. Filter jobs
  by name, page through results and validate task dependencies.
- Submit a job run, inspect its parameters and reuse a run ID when retrying
  with the same idempotency token.
- Schedule a run to succeed or fail with a chosen reason. Cancel pending or
  running jobs with `jobs.cancel_run`.
- Exercise SDK waiters with deterministic polling and timeouts. Inspect
  the terminal result of a successful, failed or canceled run.
- Detect unsupported API calls locally with an error identifying the HTTP
  method and request path.

### Limitations

- Unconfigured runs stay pending until canceled. Runs execute no tasks.
- Mock scopes patch the SDK constructor process-wide. Use them in a single
  thread and create clients inside the scope.
