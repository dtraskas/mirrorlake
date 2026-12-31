import pytest
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import AlreadyExists, InvalidParameterValue, NotFound
from databricks.sdk.service.catalog import CatalogInfo, SchemaInfo

import mirrorlake


@mirrorlake.mock()
def test_schema_metadata():
    client = WorkspaceClient()
    client.catalogs.create("payments")
    properties = {"tier": "raw"}
    created = client.schemas.create("bronze", "payments", comment="Incoming", properties=properties)
    assert isinstance(created, SchemaInfo)
    assert (created.catalog_name, created.name, created.full_name) == (
        "payments",
        "bronze",
        "payments.bronze",
    )
    assert created.comment == "Incoming" and created.properties == properties
    properties.clear()
    created.properties["tier"] = "edited"
    read = WorkspaceClient().schemas.get("payments.bronze")
    assert read.full_name == "payments.bronze"
    assert read.comment == "Incoming" and read.properties == {"tier": "raw"}
    read.properties.clear()
    assert client.schemas.get("payments.bronze").properties == {"tier": "raw"}


@mirrorlake.mock()
def test_schema_isolation():
    client = WorkspaceClient()
    for parent in ("payments", "loans"):
        client.catalogs.create(parent)
        client.schemas.create("bronze", parent, comment=parent)
    with pytest.raises(AlreadyExists):
        client.schemas.create("bronze", "payments", comment="duplicate")
    for parent in ("payments", "loans"):
        assert client.schemas.get(f"{parent}.bronze").comment == parent
    with mirrorlake.mock():
        with pytest.raises(NotFound):
            WorkspaceClient().schemas.get("payments.bronze")


@mirrorlake.mock()
def test_missing_schema_or_parent():
    client = WorkspaceClient()
    with pytest.raises(NotFound):
        client.schemas.create("bronze", "payments")
    client.catalogs.create("payments")
    with pytest.raises(NotFound):
        client.schemas.get("payments.bronze")
    with pytest.raises(NotFound):
        client.schemas.get("absent.bronze")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"name": "bad.name"},
        {"name": "Bronze"},
        {"name": ""},
        {"name": "x" * 256},
        {"catalog_name": "BAD"},
        {"comment": 1},
        {"properties": {"tier": False}},
        {"storage_root": "unsupported"},
    ],
)
@mirrorlake.mock()
def test_invalid_schema(kwargs):
    client = WorkspaceClient()
    client.catalogs.create("payments")
    with pytest.raises(InvalidParameterValue):
        client.schemas.create(**{"name": "bronze", "catalog_name": "payments", **kwargs})
    with pytest.raises(NotFound):
        client.schemas.get("payments.bronze")


@pytest.mark.parametrize(
    "name", ["bronze", "payments.", "payments.bronze.extra", "payments.Bronze"]
)
@mirrorlake.mock()
def test_invalid_qualified_name(name):
    with pytest.raises(InvalidParameterValue):
        WorkspaceClient().schemas.get(name)


@mirrorlake.mock()
def test_list_catalogs_and_schemas():
    client = WorkspaceClient()
    assert list(client.catalogs.list()) == []
    client.catalogs.create("payments", comment="Ledger")
    client.catalogs.create("loans")
    client.schemas.create("bronze", "payments", properties={"tier": "raw"})
    client.schemas.create("silver", "loans")
    catalogs = list(client.catalogs.list())
    assert all(isinstance(c, CatalogInfo) for c in catalogs)
    assert [c.name for c in catalogs] == ["payments", "loans"]
    assert catalogs[0].comment == "Ledger"
    schemas = list(WorkspaceClient().schemas.list("payments"))
    assert all(isinstance(s, SchemaInfo) for s in schemas)
    assert [s.full_name for s in schemas] == [
        "payments.default",
        "payments.information_schema",
        "payments.bronze",
    ]
    assert schemas[-1].properties == {"tier": "raw"}
    assert client.schemas.get("payments.default") == schemas[0]
    assert [s.name for s in client.schemas.list("loans")] == [
        "default",
        "information_schema",
        "silver",
    ]
    with pytest.raises(NotFound):
        list(client.schemas.list("missing"))


@pytest.mark.parametrize("limit", [None, 0, 1, 100, 101, 10000])
@mirrorlake.mock()
def test_page_limits(limit):
    client = WorkspaceClient()
    for i in range(101):
        client.catalogs.create(f"catalog_{i}")
    for i in range(99):
        client.schemas.create(f"schema_{i}", "catalog_0")
    catalogs = list(client.catalogs.list(max_results=limit))
    schemas = list(client.schemas.list("catalog_0", max_results=limit))
    assert [c.name for c in catalogs] == [f"catalog_{i}" for i in range(101)]
    assert [s.name for s in schemas] == ["default", "information_schema"] + [
        f"schema_{i}" for i in range(99)
    ]
    for service in ("catalogs", "schemas"):
        pages = [
            r
            for r in client.config.http_adapter.request_history
            if r.method == "GET" and r.path.endswith("/" + service)
        ]
        assert len(pages) == (102 if limit == 1 else 2)
        assert len({r.query for r in pages}) == len(pages)


@mirrorlake.mock()
def test_empty_page_and_token_scope():
    client = WorkspaceClient()
    for name in ("payments", "loans"):
        client.catalogs.create(name)
    for service, params in [(client.catalogs, {}), (client.schemas, {"catalog_name": "payments"})]:
        iterator = service.list(max_results=1, **params)
        first = next(iterator)
        path = client.config.http_adapter.last_request.path
        page = client.api_client.do("GET", path, query={**params, "max_results": 1})
        token = page["next_page_token"]
        empty = client.api_client.do(
            "GET", path, query={**params, "max_results": 1, "page_token": token}
        )
        assert empty[path.rsplit("/", 1)[-1]] == [] and empty["next_page_token"] != token
        remaining = list(iterator)
        assert len(remaining) == 1 and remaining[0] != first
        assert list(service.list(page_token=token, **params)) == remaining
        with pytest.raises(InvalidParameterValue):
            list(client.schemas.list("loans", page_token=token))
        other = client.catalogs.list if params else client.schemas.list
        with pytest.raises(InvalidParameterValue):
            list(other(page_token=token, **({} if params else {"catalog_name": "payments"})))


@pytest.mark.parametrize(
    "options",
    [
        {"max_results": -1},
        {"page_token": "bad"},
        {"page_token": ""},
        {"include_browse": True},
    ],
)
@mirrorlake.mock()
def test_invalid_pagination(options):
    client = WorkspaceClient()
    client.catalogs.create("payments")
    with pytest.raises(InvalidParameterValue):
        list(client.catalogs.list(**options))
    with pytest.raises(InvalidParameterValue):
        list(client.schemas.list("payments", **options))


@mirrorlake.mock()
def test_delete_schema():
    client = WorkspaceClient()
    client.catalogs.create("payments")
    sibling = client.schemas.create("silver", "payments", comment="Keep")
    client.schemas.create("bronze", "payments")
    assert client.schemas.delete("payments.bronze") is None
    with pytest.raises(NotFound):
        client.schemas.get("payments.bronze")
    assert [s.name for s in client.schemas.list("payments")] == [
        "default",
        "information_schema",
        "silver",
    ]
    assert WorkspaceClient().schemas.get("payments.silver") == sibling
    with pytest.raises(NotFound):
        client.schemas.delete("payments.bronze")
    assert client.schemas.create("bronze", "payments").full_name == "payments.bronze"


@pytest.mark.parametrize("name", ["information_schema", "default"])
@mirrorlake.mock()
def test_protected_schema(name):
    client = WorkspaceClient()
    client.catalogs.create("payments")
    original = client.schemas.get(f"payments.{name}")
    with pytest.raises(AlreadyExists):
        client.schemas.create(name, "payments")
    for force in (None, False, True):
        with pytest.raises(InvalidParameterValue):
            client.schemas.delete(original.full_name, force=force)
    assert [s for s in client.schemas.list("payments") if s.name == name] == [original]


@mirrorlake.mock()
def test_invalid_schema_delete():
    client = WorkspaceClient()
    client.catalogs.create("payments")
    original = client.schemas.create("bronze", "payments")
    with pytest.raises(InvalidParameterValue):
        client.schemas.delete("bronze")
    with pytest.raises(InvalidParameterValue):
        client.schemas.delete("payments.bronze", force="yes")
    with pytest.raises(NotFound):
        client.schemas.delete("missing.bronze")
    assert client.schemas.get("payments.bronze") == original
    client.schemas.delete("payments.bronze", force=False)


@mirrorlake.mock()
def test_update_schema_metadata():
    client = WorkspaceClient()
    parent = client.catalogs.create("payments", comment="Keep")
    sibling = client.schemas.create("silver", "payments", comment="Keep")
    client.schemas.create("bronze", "payments", comment="Old", properties={"tier": "raw"})
    result = client.schemas.update("payments.bronze", properties={"tier": "gold"})
    assert isinstance(result, SchemaInfo) and result.comment == "Old"
    client.schemas.update("payments.bronze", comment="New")
    read = WorkspaceClient().schemas.get("payments.bronze")
    assert read.comment == "New" and read.properties == {"tier": "gold"}
    assert client.catalogs.get("payments") == parent
    assert client.schemas.get("payments.silver") == sibling


@pytest.mark.parametrize(
    "options",
    [
        {"owner": "unsupported"},
        {"properties": {"tier": False}},
        {"comment": 123},
    ],
)
@mirrorlake.mock()
def test_invalid_schema_update(options):
    client = WorkspaceClient()
    client.catalogs.create("payments")
    original = client.schemas.create("bronze", "payments", comment="Keep")
    with pytest.raises(InvalidParameterValue):
        client.schemas.update(original.full_name, **{"comment": "Lost", **options})
    assert client.schemas.get(original.full_name) == original
    with pytest.raises(NotFound):
        client.schemas.update("payments.missing", comment="x")


@mirrorlake.mock()
def test_protected_schema_update():
    client = WorkspaceClient()
    client.catalogs.create("payments")
    original = client.schemas.get("payments.information_schema")
    with pytest.raises(InvalidParameterValue):
        client.schemas.update(original.full_name, comment="Lost", properties={"tier": "gold"})
    assert client.schemas.get(original.full_name) == original


@pytest.mark.parametrize("name", ["default", "information_schema"])
@mirrorlake.mock()
def test_reserved_schema_rename(name):
    client = WorkspaceClient()
    client.catalogs.create("payments")
    original = client.schemas.get(f"payments.{name}")
    with pytest.raises(InvalidParameterValue):
        client.schemas.update(original.full_name, new_name="renamed")
    assert client.schemas.get(original.full_name) == original
    with pytest.raises(NotFound):
        client.schemas.get("payments.renamed")
