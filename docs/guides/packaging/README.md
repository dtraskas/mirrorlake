# CI and PyPI releases

MirrorLake v0.0.1 and v0.0.2 use [GitHub Releases](https://github.com/dtraskas/mirrorlake/releases)
exclusively. The first PyPI upload can use the original v0.0.3 files.
Every upload requires separate approval. Publishing a GitHub release
only runs verification.

[CI](../../../.github/workflows/ci.yml) runs on branch pushes and pull requests.
It runs the offline tests on Python 3.11–3.14, including the manual link and
example checks. No Databricks credentials are needed. A separate job builds a
source distribution and wheel, checks the archives and installs the wheel
with pip in a fresh environment.

See the [SDK compatibility checks](../coverage/README.md) for the pinned
baseline and the offline comparison command.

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
   Require owner review and allow release tags matching `v*`. Also allow
   the protected `main` branch for the first upload only.
2. In [PyPI publishing settings](https://pypi.org/manage/account/publishing/),
   add a pending GitHub publisher for project `mirrorlake`, owner `dtraskas`,
   repository `mirrorlake`, workflow `publish.yml` and environment `pypi`.
   For an existing project you own, use its publishing settings instead.
3. Confirm the project name is available or under your control. Publishing
   makes the distributions and their source code public even if GitHub is private.

## Publish an approved release

After owner approval, publish a stable GitHub release on the approved commit.
Use a tag matching the package version exactly, such as `v0.0.3` for
`0.0.3`. The [release workflow](../../../.github/workflows/publish.yml)
reruns CI on the release commit. Check that the publishing job was skipped
and install the GitHub wheel in a fresh environment.

## Verify the existing v0.0.3 release

The workflow stored in the v0.0.3 tag skips PyPI. Use the updated
[workflow on main](../../../.github/workflows/publish.yml) for this version.
Run the following command from the repository to rehearse without publishing.

```sh
gh workflow run publish.yml --ref main -f approved_tag=v0.0.3 -f approve_pypi=false
```

Check that verification succeeds and the publish job is skipped. CI compares
the package sources, manifest and lockfile with the original release commit,
checks both GitHub downloads against their recorded SHA-256 hashes and
tests the wheel in a clean environment. A rebuild cannot replace either file.

The original package description still links to the previous GitHub wheel.
Review that description before approving publication. To upload the exact
v0.0.3 archives, the owner runs the same workflow on `main` with
`approved_tag` set to `v0.0.3`, enables `approve_pypi` and reviews the
`pypi` deployment in GitHub. After success, remove the `main` deployment
rule and retire the one-time path. Keep the original tag intact.

Verify a published version from outside the checkout using Python 3.11 or later.

```sh
uv run --no-project --isolated --with mirrorlake==0.0.3 python -I -c 'import mirrorlake; print(mirrorlake.mock)'
```

## Approve a later PyPI deployment

For a later stable release, the repository owner must explicitly approve
the exact tag. In GitHub Actions, select the release tag as the workflow
ref, enter that same tag in `approved_tag` and enable `approve_pypi`.
The workflow checks the published release, reruns CI and uses a short-lived
credential to upload the verified distributions. GitHub publication alone
never triggers a PyPI upload.
