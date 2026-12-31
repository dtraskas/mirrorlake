from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import AlreadyExists, NotFound
from databricks.sdk.service.catalog import CatalogInfo

import mirrorlake

with mirrorlake.mock():
    client = WorkspaceClient()
    catalog = client.catalogs.create(name="payments", comment="Ledger", properties={"tier": "gold"})
    assert isinstance(catalog, CatalogInfo)
    assert catalog.name == "payments"
    read_back = client.catalogs.get(name="payments")
    assert isinstance(read_back, CatalogInfo)
    assert read_back.name == catalog.name
    assert read_back.comment == "Ledger" and read_back.properties == {"tier": "gold"}
    print(read_back.name)

    try:
        client.catalogs.create(name="payments")
    except AlreadyExists:
        print("Duplicate catalog: payments")
    else:
        raise AssertionError("Expected a duplicate catalog")

    try:
        client.catalogs.get(name="absent")
    except NotFound:
        print("Missing catalog: absent")
    else:
        raise AssertionError("Expected a missing catalog")

    client.catalogs.create("loans")
    names = [c.name for c in client.catalogs.list(max_results=1)]
    assert names == ["payments", "loans"]
    print("Catalogs:", *names)

    client.catalogs.update("payments", comment="Updated ledger")
    updated = WorkspaceClient().catalogs.get("payments")
    assert updated.properties == {"tier": "gold"}
    print("Catalog comment:", updated.comment)

    client.schemas.create("bronze", "payments", comment="Incoming")
    client.catalogs.update("payments", new_name="finance")
    renamed = client.schemas.get("finance.bronze")
    assert renamed.comment == "Incoming"
    print("Renamed catalog:", renamed.full_name)

    client.catalogs.delete("loans")
    client.catalogs.delete("finance", force=True)
    assert not list(client.catalogs.list())
    print("Deleted catalogs: loans and finance")
