# Unity Catalog catalogs

## Create and read a catalog

Use `client.catalogs.create(name="payments")` with a local SDK client.
The SDK sends a POST to `/api/2.1/unity-catalog/catalogs` with the name in
the JSON body. It decodes the response into a `CatalogInfo` with the supplied
name and catalog type `MANAGED_CATALOG`.

MirrorLake stores the catalog in memory. A GET to
`/api/2.1/unity-catalog/catalogs/payments` returns a new `CatalogInfo` with
the stored name and type. An absent name returns HTTP 404, which the SDK
maps to `NotFound`.

```python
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
```

Run the [example](../../../../examples/api_unity_catalog_catalogs.py) from the
repository root. It prints `payments` followed by `Missing catalog: absent`.

```sh
uv run --offline python examples/api_unity_catalog_catalogs.py
```

The local handler accepts only `name`. Use 1–255 characters starting with
a lowercase ASCII letter, followed by lowercase letters, digits or underscores.
Invalid names and extra fields raise the SDK's `InvalidParameterValue`.
Lookup uses the exact name. Clients created in the same scope share the catalog.
Repeated creates replace the entry for that name. Other routes and lookup
options raise `NotImplementedError`.

[Manual index](../../../README.md)
