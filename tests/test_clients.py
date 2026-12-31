import pytest
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from databricks.sdk.service.catalog import CatalogInfo

import mirrorlake


def test_public_api():
    assert mirrorlake.__all__ == ["mock"]
    assert not hasattr(mirrorlake, "Environment")


@mirrorlake.mock()
def test_local_client():
    client = WorkspaceClient()

    assert isinstance(client, WorkspaceClient)
    assert client.config.host == "https://mirrorlake.invalid"
    assert client.config.token == "local-only"
    request = client.config.http_adapter.last_request
    assert request.method == "GET"
    assert request.url == "https://mirrorlake.invalid/.well-known/databricks-config"


@mirrorlake.mock()
def test_client_ignores_profile(monkeypatch, tmp_path):
    profile = tmp_path / "profile.ini"
    profile.write_text(
        "[dev]\nhost = https://profile.invalid\ntoken = fake\ncluster_id = external\n"
    )
    monkeypatch.setenv("DATABRICKS_CONFIG_FILE", str(profile))
    monkeypatch.setenv("DATABRICKS_CONFIG_PROFILE", "dev")
    monkeypatch.setenv("DATABRICKS_TOKEN", "fake")

    client = WorkspaceClient()
    assert client.config.token == "local-only"
    assert client.config.cluster_id is None


@pytest.fixture
def client_with_jobs_list():
    with mirrorlake.mock():
        client = WorkspaceClient()
        client.config.http_adapter.register_uri(
            "GET", f"{client.config.host}/api/2.2/jobs/list", json={"jobs": [{"job_id": 7}]}
        )
        assert [job.job_id for job in client.jobs.list()] == [7]
        yield client


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_unsupported_request(method, client_with_jobs_list):
    client = client_with_jobs_list
    adapter = client.config.http_adapter
    path = "/api/2.1/mirrorlake/Unsupported"

    with pytest.raises(NotImplementedError) as error:
        client.api_client.do(method, path, query={"page": 1})

    assert str(error.value) == f"Blocked unsupported route {method} {path}"
    assert adapter.last_request.path == path
    assert adapter.last_request.method == method


@mirrorlake.mock()
def test_clients_share_catalogs():
    first = WorkspaceClient()
    second = WorkspaceClient()
    assert first is not second

    first.catalogs.create(name="payments")
    result = second.catalogs.get(name="payments")
    assert isinstance(result, CatalogInfo)
    assert result.name == "payments"
    assert first.catalogs.get(name="payments") == result


def test_context_client():
    with mirrorlake.mock() as scope:
        assert not hasattr(scope, "client")
        client = WorkspaceClient()
        client.catalogs.create(name="payments")
        assert WorkspaceClient().catalogs.get(name="payments").name == "payments"


def test_context_restores_constructor():
    original = WorkspaceClient.__init__
    with mirrorlake.mock():
        assert WorkspaceClient.__init__ is not original
    assert WorkspaceClient.__init__ is original


def test_context_restores_after_exception():
    original = WorkspaceClient.__init__
    with pytest.raises(RuntimeError, match="app failed"):
        with mirrorlake.mock():
            WorkspaceClient().catalogs.create(name="payments")
            raise RuntimeError("app failed")
    assert WorkspaceClient.__init__ is original


def test_successive_scopes_are_isolated():
    with mirrorlake.mock():
        WorkspaceClient().catalogs.create(name="payments")
    with mirrorlake.mock():
        with pytest.raises(NotFound):
            WorkspaceClient().catalogs.get(name="payments")


def test_nested_scopes_restore_outer_state():
    with mirrorlake.mock():
        WorkspaceClient().catalogs.create(name="payments")
        with mirrorlake.mock():
            with pytest.raises(NotFound):
                WorkspaceClient().catalogs.get(name="payments")
        assert WorkspaceClient().catalogs.get(name="payments").name == "payments"


def provision_catalog(name):
    return WorkspaceClient().catalogs.create(name=name)


def test_decorator_isolates_calls():
    original = WorkspaceClient.__init__

    @mirrorlake.mock()
    def check(name):
        with pytest.raises(NotFound):
            WorkspaceClient().catalogs.get(name=name)
        created = provision_catalog(name)
        assert WorkspaceClient().catalogs.get(name=name) == created
        return created.name

    for _ in range(2):
        assert check("payments") == "payments"
        assert WorkspaceClient.__init__ is original


def test_decorator_restores_after_exception():
    original = WorkspaceClient.__init__

    @mirrorlake.mock()
    def fail():
        provision_catalog("payments")
        raise RuntimeError("app failed")

    with pytest.raises(RuntimeError, match="app failed"):
        fail()
    assert WorkspaceClient.__init__ is original


@mirrorlake.mock()
def test_explicit_client_injection():
    def provision(client):
        return client.catalogs.create(name="payments")

    created = provision(WorkspaceClient())
    assert WorkspaceClient().catalogs.get(name="payments") == created


def test_preexisting_and_retained_clients():
    with mirrorlake.mock():
        existing = WorkspaceClient()
        existing.catalogs.create(name="loans")
    with mirrorlake.mock():
        retained = WorkspaceClient()
        retained.catalogs.create(name="payments")
        assert existing.catalogs.get(name="loans").name == "loans"
        with pytest.raises(NotFound):
            existing.catalogs.get(name="payments")

    assert retained.catalogs.get(name="payments").name == "payments"
    with mirrorlake.mock():
        with pytest.raises(NotFound):
            WorkspaceClient().catalogs.get(name="payments")
