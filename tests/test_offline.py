import os
import shutil
import subprocess
import sys
from pathlib import Path


def test_credentials_are_isolated(tmp_path):
    """The SDK must see only the test's empty configuration."""
    assert {key for key in os.environ if key.startswith("DATABRICKS_")} == {
        "DATABRICKS_CONFIG_FILE"
    }
    config = Path(os.environ["DATABRICKS_CONFIG_FILE"])
    assert config.parent == tmp_path
    assert not config.exists()


def test_guard_catches_swallowed_attempts(tmp_path):
    # Exercise the actual fixture in a child pytest run so the expected
    # teardown errors cannot be mistaken for a failure of this test.
    shutil.copyfile(Path(__file__).with_name("conftest.py"), tmp_path / "conftest.py")
    (tmp_path / "test_probe.py").write_text(
        """import socket
import requests_mock
from databricks.sdk.core import Config


def test_discovery():
    def resolve(request, context):
        socket.getaddrinfo("localhost", 443)

    adapter = requests_mock.Adapter()
    adapter.register_uri("GET", requests_mock.ANY, json=resolve)
    # SDK host discovery catches exceptions and falls back to explicit settings.
    Config(host="https://mirrorlake.invalid", token="local-only", http_adapter=adapter)


def test_socket():
    with socket.socket() as client:
        for connect in (client.connect, client.connect_ex):
            try:
                connect(("127.0.0.1", 0))
            except AssertionError:
                pass
"""
    )
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "test_probe.py"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1, result.stdout
    assert "2 passed, 2 errors" in result.stdout
    assert "Blocked network access: getaddrinfo" in result.stdout
    assert "Blocked network access: connect, connect_ex" in result.stdout
