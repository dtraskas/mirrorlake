# Offline route coverage

Keep the unsupported-route check independent of service coverage. The
[client test](../../../tests/test_clients.py) registers a Jobs listing fixture
and verifies that `jobs.list()` returns its job. It then sends GET and POST
to the synthetic path `/api/2.1/mirrorlake/Unsupported`.

Both requests must raise `NotImplementedError` with the method and path.
The [network guard](../../../tests/conftest.py) fails the test if a request
attempts DNS or a socket connection. Keep the synthetic path unregistered
when adding service routes.

Run the route check and manual link check from the checkout root.

```sh
uv run --locked --offline python -m pytest -q tests/test_clients.py::test_unsupported_request tests/test_getting_started.py::test_manual_links
```

## Check the SDK inventory

The [operation inventory](../../../.github/operations.json) maps each supported
SDK method to its HTTP verb, path, accepted parameters, response type and
limitations. For iterators the response is the item type. For waiters it is
the immediate SDK return type. The entries describe offline behaviour.

For a new route, add an entry and a matching call in the
[inventory test](../../../tests/test_sdk_inventory.py). Use all supported
parameters. The test compares real SDK requests with the inventory and checks
that each registered service route has exactly one entry.

```sh
uv run --locked --offline python -m pytest -q tests/test_sdk_inventory.py
```

## Compare SDK versions

The [baseline](../../../.github/sdk_baseline.json) records public method names
for Jobs, Catalogs and Schemas. For inventoried methods it also records signatures,
return types and the fields and enum values reachable through those types.

```sh
uv run --locked --offline python .github/sdk_compatibility.py check
uv run --locked --offline python .github/sdk_compatibility.py report
```

The report lists the two SDK versions and an empty changes array for matching
surfaces. It classifies removals, changed types and new required inputs as
breaking. Optional additions are additive. New enum values need review.

After changing the inventory, inspect the report and explicitly run
`uv run --locked --offline python .github/sdk_compatibility.py generate` with
the pinned SDK. Review the resulting diff before committing the baseline.
CI checks the committed file without rewriting it.

## Monitor the latest stable SDK

The [SDK monitor](../../../.github/workflows/sdk-monitor.yml) runs on Mondays
at 06:17 UTC and on manual dispatch. It installs the latest stable SDK in a
temporary environment and runs offline tests against the checkout. It skips
the pinned equality test and compares the candidate with the baseline instead.

Download the `sdk-compatibility` artifact for the JSON report and logs.
On main, breaking changes, review items or test failures open or update one
compatibility issue. Additive changes alone appear in the report. The monitor
runs independently of required checks. SDK upgrades and baseline changes
require a reviewed pull request.

To exercise the reporting path locally with the pinned SDK, use a fresh
output directory.

```sh
uv run --locked --offline python .github/sdk_monitor.py sdk-report
```

[Manual index](../../README.md)
