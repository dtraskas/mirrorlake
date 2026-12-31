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
```

Run the [example](../../../../examples/api_unity_catalog_catalogs.py) from the
repository root. It reports the catalog name, the duplicate and the missing name.

```sh
uv run --locked --offline python examples/api_unity_catalog_catalogs.py
```

Use 1–255 characters starting with a lowercase ASCII letter, followed by
lowercase letters, digits or underscores. Supply an optional string `comment`
and a `properties` map with string keys and values. Each client receives a
separate SDK object. Editing the input map or the returned metadata leaves
the stored catalog intact.

Invalid names, malformed bodies and unsupported creation fields raise
`InvalidParameterValue`. A duplicate raises `AlreadyExists` and preserves
the original catalog. Lookup uses the exact name. Unsupported routes and
lookup options raise `NotImplementedError`.

## List catalogs

`catalogs.list(max_results=1)` yields `CatalogInfo` objects in creation
order. The SDK follows continuation tokens automatically, including across
empty intermediate pages. Both [listings](../schemas/README.md) use a default
and maximum page size of 100. Zero selects the default and larger values
are capped. Negative sizes and tokens from a different collection raise
`InvalidParameterValue`. Use the returned `page_token` to resume a listing
within the same scope. Browse and binding filters are unsupported.

## Update metadata

`catalogs.update("payments", comment="Updated ledger")` returns the updated
`CatalogInfo`. Supply a comment, a string property map or both. A supplied map
replaces the previous one. Omitted fields and child schemas stay intact.
Invalid or unsupported fields reject the whole request with
`InvalidParameterValue`. A missing catalog raises `NotFound`.

## Rename a catalog

Pass `new_name="finance"` to `catalogs.update("payments", ...)`. The new
name follows the creation rules. Child schemas keep their metadata and move
to the new qualified paths. Old paths raise `NotFound`. A collision raises
`AlreadyExists` before any metadata changes. Start a new listing after
renaming.

## Delete a catalog

`catalogs.delete("loans")` removes a catalog containing only its system
schemas. A user schema blocks ordinary deletion with `ResourceConflict`.
Use `catalogs.delete("finance", force=True)` to remove that catalog and all
its schemas. Other catalogs stay accessible. Missing names raise `NotFound`
and invalid force values raise `InvalidParameterValue`. Start a new listing
after deletion.

[Manual index](../../../README.md)
