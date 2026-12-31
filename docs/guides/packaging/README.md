# CI and PyPI releases

[v0.0.1](https://github.com/dtraskas/mirrorlake/releases/tag/v0.0.1) is distributed
through GitHub Releases only. Its release workflow runs verification and skips
the PyPI upload. The PyPI setup below applies to subsequent releases.

[CI](../../../.github/workflows/ci.yml) runs on branch pushes and pull requests.
It runs the offline tests on Python 3.11–3.14, including the manual link and
example checks. No Databricks credentials are needed. A separate job builds a
source distribution and wheel, checks the archives and installs the wheel
with pip in a fresh environment.

## Try the package locally

From a clean checkout on macOS or Linux, run the following commands.
Dependency installation and the build may require network access.

```sh
uv sync --locked
uv run --locked --offline python -m pytest -q tests
uv build --no-sources
uv run --locked --offline python .github/check_dist.py
tmp=$(mktemp -d)
uv run --locked --offline python -m venv "$tmp/smoke"
"$tmp/smoke/bin/python" -m pip install dist/*.whl
"$tmp/smoke/bin/python" -m pip check
"$tmp/smoke/bin/python" -I examples/getting_started.py
```

Use a clean dist directory so only one version is present. The
[example](../../../examples/getting_started.py) should print both
`Context: payments` and `Decorator: payments`.

## Configure publishing once

1. Create a GitHub environment named `pypi` in the repository settings.
   Restrict deployments to release tags matching `v*` and enable a required
   reviewer where available.
2. In [PyPI publishing settings](https://pypi.org/manage/account/publishing/),
   add a pending GitHub publisher for project `mirrorlake`, owner `dtraskas`,
   repository `mirrorlake`, workflow `publish.yml` and environment `pypi`.
   For an existing project you own, use its publishing settings instead.
3. Confirm the project name is available or under your control. Publishing
   makes the distributions and their source code public even if GitHub is private.

## Publish an approved release

After owner approval, publish a stable GitHub release on the approved commit.
Use a tag matching the package version exactly, for example `v0.0.2` for
`0.0.2`. A branch push, tag push, draft or prerelease cannot publish to PyPI.

The [publish workflow](../../../.github/workflows/publish.yml) reruns CI on
the release commit. Only after all checks pass can the publishing job obtain
a short-lived PyPI credential and upload the verified distributions.
No stored PyPI API token is needed. Check the Actions run and verify the
released version in a fresh environment with `python -m pip install mirrorlake==0.0.2`,
substituting the version you published.
