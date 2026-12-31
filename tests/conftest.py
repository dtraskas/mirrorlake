"""Keep each test isolated from developer credentials and the network."""

import os
import socket

import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    for key in list(os.environ):
        if key.startswith("DATABRICKS_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("DATABRICKS_CONFIG_FILE", str(tmp_path / "empty.ini"))

    attempts = []

    def block(operation):
        def deny(*args, **kwargs):
            attempts.append(operation)
            raise AssertionError(f"Blocked network access: {operation}")

        return deny

    for operation in (
        "getaddrinfo",
        "gethostbyname",
        "gethostbyname_ex",
        "gethostbyaddr",
        "getnameinfo",
    ):
        monkeypatch.setattr(socket, operation, block(operation))
    for operation in ("connect", "connect_ex", "sendto"):
        monkeypatch.setattr(socket.socket, operation, block(operation))

    yield
    # SDK discovery can swallow the original exception.
    if attempts:
        pytest.fail("Blocked network access: " + ", ".join(attempts))
