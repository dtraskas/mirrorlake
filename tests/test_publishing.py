"""Exercise release validation without network access or publication credentials."""

import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECK = str(ROOT / ".github/check_dist.py")


@pytest.fixture
def release(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("RELEASED_V003", "true")
    Path("pyproject.toml").write_text('[project]\nversion = "0.0.3"\n')
    dist = Path("dist")
    dist.mkdir()
    return dist


@pytest.mark.parametrize(
    ("event", "ref", "version"),
    [
        ("release", "refs/heads/main", "0.0.3"),
        ("workflow_dispatch", "refs/heads/other", "0.0.3"),
        ("workflow_dispatch", "refs/tags/v0.0.3", "0.0.3"),
        ("workflow_dispatch", "refs/heads/main", "0.0.4"),
    ],
)
def test_original_files_require_manual_main_dispatch(release, monkeypatch, event, ref, version):
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.setenv("GITHUB_REF", ref)
    Path("pyproject.toml").write_text(f'[project]\nversion = "{version}"\n')
    with pytest.raises(SystemExit, match="Expected manual verification"):
        runpy.run_path(CHECK)


def test_only_the_two_reviewed_archives_are_accepted(release):
    (release / "mirrorlake-0.0.3-py3-none-any.whl").write_bytes(b"changed")
    with pytest.raises(SystemExit, match="exactly the two"):
        runpy.run_path(CHECK)
    (release / "mirrorlake-0.0.3.tar.gz").touch()
    with pytest.raises(SystemExit, match="checksum mismatch"):
        runpy.run_path(CHECK)
    (release / "other.whl").touch()
    with pytest.raises(SystemExit, match="exactly the two"):
        runpy.run_path(CHECK)


@pytest.mark.parametrize("ref", ["refs/heads/main", "refs/tags/v0.0.2"])
def test_ordinary_dispatch_still_requires_matching_tag(release, monkeypatch, ref):
    monkeypatch.delenv("RELEASED_V003")
    monkeypatch.setenv("GITHUB_REF", ref)
    with pytest.raises(SystemExit, match="Expected release tag"):
        runpy.run_path(CHECK)


def test_only_manual_owner_approval_can_publish():
    workflow = (ROOT / ".github/workflows/publish.yml").read_text()
    verification, publishing = workflow.split("  publish:\n")
    assert "default: false" in verification
    assert "id-token: write" not in verification
    assert "needs: verify" in publishing
    assert "github.event_name == 'workflow_dispatch'" in publishing
    assert "github.actor == 'dtraskas' && github.triggering_actor == 'dtraskas'" in publishing
    assert "inputs.approve_pypi == true" in publishing
    assert "github.ref == 'refs/heads/main' && inputs.approved_tag == 'v0.0.3'" in publishing
    assert "github.ref_type == 'tag' && inputs.approved_tag == github.ref_name" in publishing
    assert "name: pypi" in publishing and "id-token: write" in publishing
    assert "actions/checkout" not in publishing
