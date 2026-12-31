import pytest
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import InvalidParameterValue, NotFound
from databricks.sdk.service.catalog import CatalogInfo, CatalogType

import mirrorlake


@pytest.mark.parametrize("name", ["payments", "loans_2"])
@mirrorlake.mock()
def test_create_catalog(name):
    client = WorkspaceClient()
    catalog = client.catalogs.create(name=name)

    request = client.config.http_adapter.last_request
    assert request.method == "POST"
    assert request.url == "https://mirrorlake.invalid/api/2.1/unity-catalog/catalogs"
    assert request.json() == {"name": name}
    assert isinstance(catalog, CatalogInfo)
    assert catalog.name == name
    assert catalog.catalog_type == CatalogType.MANAGED_CATALOG


@pytest.mark.parametrize(
    "fields",
    [
        {"name": ""},
        {"name": "Payments"},
        {"name": "wrong/name"},
        {"name": "x" * 256},
        {"name": "payments", "comment": "optional field"},
    ],
)
@mirrorlake.mock()
def test_reject_unsupported_catalog_input(fields):
    client = WorkspaceClient()
    with pytest.raises(InvalidParameterValue, match="catalog name"):
        client.catalogs.create(**fields)


@mirrorlake.mock()
def test_get_catalog():
    client = WorkspaceClient()
    created = client.catalogs.create(name="payments")
    client.catalogs.create(name="loans")
    created.name = "changed locally"

    result = client.catalogs.get(name="payments")
    assert isinstance(result, CatalogInfo)
    assert result.name == "payments"
    assert result.catalog_type == CatalogType.MANAGED_CATALOG
    assert client.config.http_adapter.last_request.method == "GET"
    assert (
        client.config.http_adapter.last_request.path == "/api/2.1/unity-catalog/catalogs/payments"
    )


@mirrorlake.mock()
def test_missing_catalog():
    client = WorkspaceClient()
    with pytest.raises(NotFound, match="absent"):
        client.catalogs.get(name="absent")
