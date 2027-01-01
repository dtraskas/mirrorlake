# CI and PyPI releases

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

## Continuous integration

[CI](../../../.github/workflows/ci.yml) runs on branch pushes and pull requests.
It runs the offline tests on Python 3.11–3.14, including the manual link and
example checks. No Databricks credentials are needed. A separate job builds a
source distribution and wheel, checks the archives and installs the wheel
with pip in a fresh environment.

See the [SDK compatibility checks](../coverage/README.md) for the pinned
baseline and the offline comparison command.

## Test a local build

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
   Require owner review and restrict deployments to tags matching `v*`.
2. Verify the GitHub publisher in the [PyPI project settings](https://pypi.org/manage/project/mirrorlake/settings/publishing/).
   It uses owner `dtraskas`, repository `mirrorlake`, workflow `publish.yml`
   and environment `pypi`.
3. Check the README before building. PyPI displays the description from the
   first upload of each version.

## Publish an approved release

After owner approval, publish a stable GitHub release on the approved commit.
Use a tag matching the package version exactly, such as `v0.0.3` for
`0.0.3`. The [release workflow](../../../.github/workflows/publish.yml)
reruns CI on the release commit. Check that the publishing job was skipped
and install the GitHub wheel in a fresh environment.

## Approve a later PyPI deployment

For a later stable release, the repository owner must explicitly approve
the exact tag. In GitHub Actions, select the release tag as the workflow
ref, enter that same tag in `approved_tag` and enable `approve_pypi`.
The workflow checks the published release, reruns CI and uses a short-lived
credential to upload the verified distributions. GitHub publication alone
never triggers a PyPI upload.
