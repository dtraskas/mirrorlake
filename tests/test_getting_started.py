import re
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANUAL = ROOT / "docs"
CHAPTERS = {
    "guides/time": ("guides_time.py", ["Ready at 105 seconds"]),
    "api/jobs": ("api_jobs.py", ["Created jobs"]),
    "api/jobs/runs": (
        "api_jobs_runs.py",
        [
            "Started run",
            "Cannot start a run for a missing job",
            "Outcomes: SUCCESS FAILED CANCELED",
            "Waiter: SUCCESS at 3 simulated seconds",
            "One-time run: load SUCCESS",
            "Latest output: ready",
        ],
    ),
    "getting-started": ("getting_started.py", ["Context: payments", "Decorator: payments"]),
    "guides/clients": (
        "guides_clients.py",
        [
            "Local workspace: https://mirrorlake.invalid",
            "Shared catalog: payments",
            "Blocked unsupported route GET",
            "Fresh scope: payments is absent",
            "Context: payments",
            "Decorator: payments",
        ],
    ),
    "api/unity-catalog/schemas": (
        "api_unity_catalog_schemas.py",
        [
            "payments.bronze",
            "Missing schema: payments.absent",
            "Schemas: default information_schema bronze",
            "Deleted schema: payments.bronze",
            "Schema tier: refined",
            "Renamed schema: payments.clean",
        ],
    ),
    "api/unity-catalog/catalogs": (
        "api_unity_catalog_catalogs.py",
        [
            "payments",
            "Duplicate catalog: payments",
            "Missing catalog: absent",
            "Catalogs: payments loans",
            "Catalog comment: Updated ledger",
            "Renamed catalog: finance.bronze",
            "Deleted catalogs: loans and finance",
        ],
    ),
}


def test_offline_smoke():
    """Load the local package and both integrations without opening a workspace."""
    import requests_mock
    from databricks.sdk import WorkspaceClient

    import mirrorlake

    assert mirrorlake.__spec__ is not None
    assert callable(WorkspaceClient)
    adapter = requests_mock.Adapter()
    route = adapter.register_uri("GET", "https://mirrorlake.invalid/health", json={})
    assert route.call_count == 0


def local_links(page):
    for target in re.findall(r"\]\(([^)]+)\)", page.read_text()):
        if "://" not in target:
            yield (page.parent / target.split("#", 1)[0]).resolve()


def test_manual_links():
    index = MANUAL / "README.md"
    assert index in local_links(ROOT / "README.md")
    assert MANUAL / "guides/coverage/README.md" in local_links(index)
    coverage = set(local_links(MANUAL / "getting-started/README.md"))
    for test_file in ("test_clients.py", "test_api_unity_catalog_catalogs.py", "test_offline.py"):
        assert ROOT / "tests" / test_file in coverage
    for chapter in CHAPTERS:
        assert MANUAL / chapter / "README.md" in local_links(index)
    for page in [ROOT / "README.md", *MANUAL.rglob("README.md")]:
        for target in local_links(page):
            assert target.is_file(), f"Broken link in {page}: {target}"


@pytest.mark.parametrize("chapter", CHAPTERS)
def test_manual_examples(chapter, capsys):
    script, expected = CHAPTERS[chapter]
    page = MANUAL / chapter / "README.md"
    example = ROOT / "examples" / script
    assert example in local_links(page), f"Link {example.name} from {page}"
    if chapter != "guides/clients":
        assert example.read_text() in page.read_text(), f"Outdated snippet in {page}"
    runpy.run_path(str(example), run_name="__main__")
    output = capsys.readouterr().out
    for line in expected:
        assert any(row.startswith(line) for row in output.splitlines()), (
            f"{script} did not demonstrate {line}"
        )


def test_quick_start_snippets():
    readme = (ROOT / "README.md").read_text().split("## Development")[0]
    snippets = re.findall(r"```python\n(.*?)```", readme, re.DOTALL)
    assert len(snippets) == 2
    for snippet in snippets:
        namespace = {}
        exec(snippet, namespace)
        if "test_provision" in namespace:
            namespace["test_provision"]()
