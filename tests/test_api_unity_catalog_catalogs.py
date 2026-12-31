import pytest
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import AlreadyExists, InvalidParameterValue, NotFound, ResourceConflict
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
        {"name": "payments", "storage_root": "unsupported"},
        {"name": "payments", "comment": 42},
        {"name": "payments", "properties": {"tier": 1}},
        {"name": "payments", "properties": ["wrong"]},
        {"name": "a.b"},
        {"name": "2items"},
    ],
)
@mirrorlake.mock()
def test_reject_unsupported_catalog_input(fields):
    client = WorkspaceClient()
    with pytest.raises(InvalidParameterValue):
        client.catalogs.create(**fields)
    with pytest.raises(NotFound):
        client.catalogs.get("payments")


@mirrorlake.mock()
def test_catalog_metadata():
    client = WorkspaceClient()
    properties = {"tier": "gold"}
    created = client.catalogs.create(name="payments", comment="Ledger", properties=properties)
    assert created.comment == "Ledger" and created.properties == properties
    properties["tier"] = "changed"
    created.properties.clear()
    read = WorkspaceClient().catalogs.get("payments")
    assert read.comment == "Ledger" and read.properties == {"tier": "gold"}
    read.properties["tier"] = "new"
    assert client.catalogs.get("payments").properties == {"tier": "gold"}


@mirrorlake.mock()
def test_duplicate_catalog_preserves_original():
    client = WorkspaceClient()
    original = client.catalogs.create("payments", comment="First")
    with pytest.raises(AlreadyExists):
        client.catalogs.create("payments", comment="Second")
    assert client.catalogs.get("payments") == original


@pytest.mark.parametrize("body", [[], {}, {"name": "payments", "extra": True}, {"name": 1}])
@mirrorlake.mock()
def test_malformed_catalog_body(body):
    client = WorkspaceClient()
    with pytest.raises(InvalidParameterValue):
        client.api_client.do("POST", "/api/2.1/unity-catalog/catalogs", body=body)
    with pytest.raises(NotFound):
        client.catalogs.get("payments")


@mirrorlake.mock()
def test_invalid_catalog_json_and_lookup_options():
    client = WorkspaceClient()
    client.catalogs.create("payments")
    with pytest.raises(InvalidParameterValue):
        client.api_client.do("POST", "/api/2.1/unity-catalog/catalogs", data=b"{")
    with pytest.raises(NotImplementedError):
        client.catalogs.get("payments", include_browse=True)
    assert client.catalogs.get("payments").name == "payments"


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


@mirrorlake.mock()
def test_update_catalog_metadata():
    client = WorkspaceClient()
    client.catalogs.create("payments", comment="Original", properties={"tier": "raw"})
    sibling = client.catalogs.create("loans", comment="Keep")
    child = client.schemas.create("bronze", "payments", comment="Keep")
    result = client.catalogs.update("payments", comment="Updated")
    assert isinstance(result, CatalogInfo)
    assert result.properties == {"tier": "raw"}
    updated = client.catalogs.update("payments", properties={"tier": "gold"})
    assert updated.comment == "Updated"
    updated.properties.clear()
    reader = WorkspaceClient()
    assert reader.catalogs.get("payments").properties == {"tier": "gold"}
    assert reader.catalogs.get("loans") == sibling
    assert reader.schemas.get("payments.bronze") == child
    assert client.catalogs.update("payments", properties={}).properties == {}


@pytest.mark.parametrize("bad", [{"owner": "user"}, {"properties": {"tier": 4}}, {"comment": 2}])
@mirrorlake.mock()
def test_invalid_catalog_update(bad):
    client = WorkspaceClient()
    original = client.catalogs.create("payments", comment="Keep", properties={"tier": "raw"})
    with pytest.raises(InvalidParameterValue):
        client.catalogs.update("payments", **{"comment": "Lost", **bad})
    assert client.catalogs.get("payments") == original
    with pytest.raises(NotFound):
        client.catalogs.update("missing", comment="x")


@mirrorlake.mock()
def test_rename_hierarchy():
    client = WorkspaceClient()
    client.catalogs.create("payments", comment="Ledger", properties={"region": "eu"})
    client.catalogs.create("loans")
    client.schemas.create("bronze", "payments", comment="Incoming", properties={"tier": "raw"})
    client.schemas.create("silver", "payments")
    client.schemas.create("bronze", "loans", comment="Unrelated")
    renamed = client.catalogs.update("payments", new_name="finance")
    assert (renamed.name, renamed.comment, renamed.properties) == (
        "finance",
        "Ledger",
        {"region": "eu"},
    )
    assert client.schemas.get("finance.bronze").catalog_name == "finance"
    child = client.schemas.update("finance.bronze", new_name="raw")
    assert child.full_name == "finance.raw"
    final = WorkspaceClient().schemas.get("finance.raw")
    assert final.name == "raw" and final.comment == "Incoming"
    assert final.properties == {"tier": "raw"}
    assert [c.name for c in client.catalogs.list(max_results=1)] == ["finance", "loans"]
    assert [s.full_name for s in client.schemas.list("finance", max_results=1)] == [
        "finance.default",
        "finance.information_schema",
        "finance.raw",
        "finance.silver",
    ]
    assert client.schemas.get("loans.bronze").comment == "Unrelated"
    with pytest.raises(NotFound):
        client.catalogs.get("payments")
    for old in ("payments.bronze", "payments.default", "finance.bronze"):
        with pytest.raises(NotFound):
            client.schemas.get(old)


@mirrorlake.mock()
def test_rename_collisions():
    client = WorkspaceClient()
    for parent in ("payments", "loans"):
        client.catalogs.create(parent, comment=parent)
        client.schemas.create("bronze", parent, comment=parent)
    client.schemas.create("silver", "payments")
    with pytest.raises(AlreadyExists):
        client.catalogs.update("payments", new_name="loans", comment="Lost")
    with pytest.raises(AlreadyExists):
        client.schemas.update("payments.bronze", new_name="silver", comment="Lost")
    for name in ("loans.bronze", "payments.raw", "bad/name", "information_schema", "default"):
        with pytest.raises(InvalidParameterValue):
            client.schemas.update("payments.bronze", new_name=name, comment="Lost")
    with pytest.raises(InvalidParameterValue):
        client.catalogs.update("payments", new_name="wrong.name", comment="Lost")
    for parent in ("payments", "loans"):
        assert client.catalogs.get(parent).comment == parent
        assert client.schemas.get(f"{parent}.bronze").comment == parent
    assert client.schemas.get("payments.silver").comment is None


@mirrorlake.mock()
def test_rename_with_metadata():
    client = WorkspaceClient()
    client.catalogs.create("payments", comment="Original")
    client.schemas.create("bronze", "payments", comment="Keep")
    with pytest.raises(InvalidParameterValue):
        client.catalogs.update("payments", new_name="finance", properties={"bad": 1})
    assert client.catalogs.get("payments").comment == "Original"
    client.catalogs.update("payments", new_name="finance", comment="Ledger")
    assert client.catalogs.get("finance").comment == "Ledger"
    client.schemas.update("finance.bronze", new_name="raw", properties={"tier": "gold"})
    assert client.schemas.get("finance.raw").properties == {"tier": "gold"}
    assert client.schemas.get("finance.raw").comment == "Keep"


@pytest.mark.parametrize("force", [None, False])
@mirrorlake.mock()
def test_delete_system_only_catalog(force):
    client = WorkspaceClient()
    client.catalogs.create("payments")
    assert client.catalogs.delete("payments", force=force) is None
    with pytest.raises(NotFound):
        client.catalogs.get("payments")
    for name in ("default", "information_schema"):
        with pytest.raises(NotFound):
            client.schemas.get(f"payments.{name}")
    assert list(client.catalogs.list()) == []
    with pytest.raises(NotFound):
        client.catalogs.delete("payments", force=True)


@mirrorlake.mock()
def test_catalog_force_deletion():
    client = WorkspaceClient()
    catalog = client.catalogs.create("payments", comment="Keep")
    sibling = client.catalogs.create("loans")
    child = client.schemas.create("bronze", "payments", comment="Keep")
    other = client.schemas.create("bronze", "loans", comment="Unrelated")
    for force in (None, False):
        with pytest.raises(ResourceConflict):
            client.catalogs.delete("payments", force=force)
        assert client.catalogs.get("payments") == catalog
        assert client.schemas.get("payments.bronze") == child
    with pytest.raises(InvalidParameterValue):
        client.catalogs.delete("payments", force="yes")
    assert client.schemas.get("payments.bronze") == child
    assert client.catalogs.delete("payments", force=True) is None
    reader = WorkspaceClient()
    assert list(reader.catalogs.list(max_results=1)) == [sibling]
    assert reader.schemas.get("loans.bronze") == other
    with pytest.raises(NotFound):
        reader.catalogs.get("payments")
    with pytest.raises(NotFound):
        list(reader.schemas.list("payments"))
    for name in ("default", "information_schema", "bronze"):
        with pytest.raises(NotFound):
            reader.schemas.get(f"payments.{name}")
    client.catalogs.create("payments")
    assert [s.name for s in reader.schemas.list("payments")] == ["default", "information_schema"]


@mirrorlake.mock()
def test_delete_after_child_removal():
    client = WorkspaceClient()
    client.catalogs.create("payments")
    client.schemas.create("bronze", "payments")
    client.schemas.delete("payments.bronze")
    client.catalogs.delete("payments")
    assert not list(client.catalogs.list())
