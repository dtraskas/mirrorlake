"""Validate the same distributions that the release job uploads."""

import hashlib
import os
import tarfile
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path

project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
version = project["version"]
# The v0.0.3 tag predates PyPI support. Only the reviewed release files
# may pass the one-time verification from the protected main branch.
if os.environ.get("RELEASED_V003") == "true":
    if (
        os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
        or os.environ.get("GITHUB_REF") != "refs/heads/main"
        or version != "0.0.3"
    ):
        raise SystemExit("Expected manual verification of v0.0.3 from main")
    hashes = {
        "mirrorlake-0.0.3-py3-none-any.whl": (
            "1433109bfcb4ce3acee245417ead477b2b644f468dd6ec4df0a76f81f33b2d6a"
        ),
        "mirrorlake-0.0.3.tar.gz": (
            "f4ff7b1dace902c89a5662d1ee0a7481e274a9663fac0023f2645c5defdafcfb"
        ),
    }
    if {path.name for path in Path("dist").iterdir()} != set(hashes):
        raise SystemExit("Expected exactly the two v0.0.3 release files")
    for filename, expected in hashes.items():
        with (Path("dist") / filename).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise SystemExit(f"Release checksum mismatch for {filename}")
elif os.environ.get("GITHUB_EVENT_NAME") in {"release", "workflow_dispatch"}:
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
