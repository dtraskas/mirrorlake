from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from databricks.sdk.service.catalog import CatalogInfo

import mirrorlake

with mirrorlake.mock():
    client = WorkspaceClient()
    catalog = client.catalogs.create(name="payments")
    assert isinstance(catalog, CatalogInfo)
    assert catalog.name == "payments"
    read_back = client.catalogs.get(name="payments")
    assert isinstance(read_back, CatalogInfo)
    assert read_back.name == catalog.name
    print(read_back.name)

    try:
        client.catalogs.get(name="absent")
    except NotFound:
        print("Missing catalog: absent")
    else:
        raise AssertionError("Expected a missing catalog")
