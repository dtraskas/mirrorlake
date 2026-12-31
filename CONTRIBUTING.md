# Contributing to MirrorLake

For a bug report, include a minimal example, your Python and Databricks SDK
versions, and what you expected to happen. Remove credentials and customer data.

## Get started

Use Python 3.11+ and [uv](https://docs.astral.sh/uv/). From the repository root,
create a `feature/<name>` branch. Use `hotfix/<name>` for urgent fixes.

```sh
git switch -c feature/catalog-list
uv sync --locked
uv run --locked --offline python -m pytest -q tests/test_getting_started.py
```

## Submit a change

- Keep tests offline. Exercise the official SDK inside a `mirrorlake.mock()`
  scope and cover both success and failure cases.
- For an API change, update the [manual](docs/README.md), the supported API
  list in the [README](README.md) and a [runnable example](examples/api_jobs.py).
- Follow the [coverage guide](docs/guides/coverage/README.md) to update the
  SDK inventory and exercise each new route.
- Open a focused pull request describing the behaviour and the checks you ran.
  CI runs the offline suite and verifies that the built wheel installs with pip.

## Quality and security

Run these checks after syncing the project. The first run downloads the CLI tools.

```sh
uvx ruff@0.17.8 check src tests examples .github
uvx ruff@0.17.8 format --check src tests examples .github
uvx mypy@1.19.1 --python-executable .venv/bin/python src/mirrorlake
```

CI limits cyclomatic complexity to 10 per function. Python 3.12 tests must
cover at least 90% of statements and 85% of branches, measured separately.
The package job scans commit history with Gitleaks and audits locked Python
dependencies with pip-audit. Dependency review rejects high and critical
vulnerabilities introduced by a pull request.

Use a GitHub no-reply address for private commit attribution. Check the email
selected in GitHub before confirming a squash merge. Resolve all conversations
before merging. Report vulnerabilities [privately](SECURITY.md).
