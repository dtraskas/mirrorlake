import json
import runpy
import tomllib
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
compat = runpy.run_path(str(ROOT / ".github/sdk_compatibility.py"))
snapshot = compat["snapshot"]
compare = compat["compare"]


def test_union_spelling():
    name = compat["type_name"]
    assert name(Optional[str]) == name(str | None) == "Optional[str]"
    assert name(list[int | None]) == name(list[Optional[int]])
    assert name(str | int) == name(int | str)


def test_pinned_baseline():
    current = snapshot()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert f"databricks-sdk=={current['sdk']}" in project["dependencies"]
    assert current == json.loads(compat["BASELINE"].read_text())
    assert compare(current, snapshot()) == []
    assert "task_key" in current["models"]["jobs.Task"]
    assert "PENDING" in current["enums"]["jobs.RunLifeCycleState"]


def test_sdk_changes():
    before = {
        "methods": {
            "jobs.get": {"job_id": "int", "name": "str", "return": "Job"},
            "jobs.delete": {},
        },
        "models": {"Job": {"name": "str"}},
        "enums": {"State": {"PENDING": "PENDING"}},
    }
    after = {
        "methods": {
            "jobs.get": {
                "name": "int",
                "return": "BaseJob",
                "limit": "int = None",
                "required": "str",
            },
            "jobs.new": {},
        },
        "models": {"Job": {"name": "int", "tags": "dict = None"}},
        "enums": {"State": {"NEW": "NEW"}},
    }
    changes = compare(before, after)
    assert {(c["kind"], c["change"], c["severity"]) for c in changes} == {
        ("method", "added", "additive"),
        ("method", "removed", "breaking"),
        ("parameter", "removed", "breaking"),
        ("parameter", "changed", "breaking"),
        ("parameter", "added", "breaking"),
        ("parameter", "added", "additive"),
        ("return type", "changed", "breaking"),
        ("model field", "changed", "breaking"),
        ("model field", "added", "additive"),
        ("enum member", "added", "review"),
        ("enum member", "removed", "breaking"),
    }
    assert changes == compare(before, after)
