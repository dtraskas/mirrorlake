"""Enforce separate floors on raw counts, without display rounding."""

import json
import sys
from pathlib import Path


def check(totals):
    failures = []
    for kind, minimum in (("statements", 90), ("branches", 85)):
        covered = totals["covered_lines" if kind == "statements" else "covered_branches"]
        total = totals[f"num_{kind}"]
        if total <= 0 or covered * 100 < minimum * total:
            failures.append(f"{kind} below {minimum}% ({covered}/{total})")
        else:
            print(f"{kind} {covered / total:.2%} ({covered}/{total})")
    if failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    check(json.loads(Path(sys.argv[1]).read_text())["totals"])
