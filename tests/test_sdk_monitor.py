import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
monitor = runpy.run_path(str(ROOT / ".github/sdk_monitor.py"))


@pytest.mark.parametrize(
    ("severity", "test_exit", "actionable"),
    [
        ("additive", 0, False),
        ("review", 0, True),
        ("breaking", 0, True),
        ("additive", 1, True),
        ("additive", 2, True),
    ],
)
def test_actionable_changes(severity, test_exit, actionable):
    report = {"pinned": "1.0", "candidate": "1.1", "changes": [{"severity": severity}]}
    assert monitor["actionable"](report, test_exit) == actionable


def test_monitor_is_separate_from_ci():
    workflow = (ROOT / ".github/workflows/sdk-monitor.yml").read_text()
    assert "schedule:" in workflow and "workflow_dispatch:" in workflow
    probe, issue = workflow.split("  issue:\n")
    assert "issues: write" not in probe
    assert "issues: write" in issue and "github.ref == 'refs/heads/main'" in issue
    assert "uv pip install" in probe and "databricks-sdk" in probe
    assert "generate" not in probe and "uv lock" not in probe
    assert ".github/sdk_monitor.py" in probe
    assert "checkout" not in issue
