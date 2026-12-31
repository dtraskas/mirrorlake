"""Run the upstream SDK probe in a disposable environment."""

import json
import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path


def actionable(report, test_exit):
    return test_exit != 0 or any(change["severity"] != "additive" for change in report["changes"])


def main():
    output = Path(sys.argv[1])
    output.mkdir()
    with (output / "comparison.log").open("w") as log:
        probe = subprocess.run(
            [sys.executable, ".github/sdk_compatibility.py", "report"],
            stdout=subprocess.PIPE,
            stderr=log,
            text=True,
        )
    if probe.returncode:
        report = {
            "candidate": version("databricks-sdk"),
            "changes": [{"severity": "review", "kind": "SDK inspection failed"}],
        }
    else:
        report = json.loads(probe.stdout)

    with (output / "tests.log").open("w") as log:
        tests = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "tests",
                "--deselect=tests/test_sdk_compatibility.py::test_pinned_baseline",
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    report["pytest_exit"] = tests.returncode
    report["actionable"] = actionable(report, tests.returncode)
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    summary = (
        f"SDK {report['candidate']} against {report.get('pinned', 'the pinned SDK')}\n"
        f"Changes: {len(report['changes'])}\n"
        f"Offline pytest exit code: {tests.returncode}\n"
        f"Actionable: {report['actionable']}\n"
    )
    print(summary)
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as stream:
            print(f"actionable={str(report['actionable']).lower()}", file=stream)
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as stream:
            print(summary, file=stream)


if __name__ == "__main__":
    main()
