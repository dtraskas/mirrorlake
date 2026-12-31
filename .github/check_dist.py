"""Validate the same distributions that the release job uploads."""

import os
import tarfile
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path

project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
version = project["version"]
if os.environ.get("GITHUB_EVENT_NAME") in {"release", "workflow_dispatch"}:
    if os.environ.get("GITHUB_REF") != f"refs/tags/v{version}":
        raise SystemExit(f"Expected release tag v{version}")


def check(names, metadata, package):
    for name in names:
        parts = Path(name).parts
        if any(p.startswith(".") or p in {"__pycache__", "AGENTS.md"} for p in parts):
            raise SystemExit(f"Unexpected distribution entry: {name}")
    if f"{package}/__init__.py" not in names:
        raise SystemExit("Missing mirrorlake package")
    info = BytesParser().parsebytes(metadata)
    if info["Name"] != "mirrorlake" or info["Version"] != version:
        raise SystemExit("Distribution name or version mismatch")


(wheel,) = Path("dist").glob("*.whl")
(source,) = Path("dist").glob("*.tar.gz")
with zipfile.ZipFile(wheel) as archive:
    check(
        archive.namelist(), archive.read(f"mirrorlake-{version}.dist-info/METADATA"), "mirrorlake"
    )
with tarfile.open(source) as archive:
    root = f"mirrorlake-{version}"
    check(
        archive.getnames(), archive.extractfile(f"{root}/PKG-INFO").read(), f"{root}/src/mirrorlake"
    )
