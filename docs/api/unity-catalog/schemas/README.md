# Unity Catalog schemas

## Create and read a schema

Create the [catalog](../catalogs/README.md) first. Supply a schema name and
its parent to `schemas.create`. Both names follow the lowercase catalog
rules. The optional `comment` and `properties` accept strings and a string
map. The SDK returns a `SchemaInfo` with `name`, `catalog_name` and
`full_name`. Use the qualified name, such as `payments.bronze`, for lookup.

Clients within a scope share the schema. Each read returns a separate SDK
object. The same schema name can exist under different catalogs. Creating it
twice in one catalog raises `AlreadyExists`. Missing parents and unknown
schemas raise `NotFound`. Invalid identifiers, malformed names or unsupported
creation fields raise `InvalidParameterValue` before any change.

## List schemas

Each new catalog includes `default` and `information_schema` once. Call
`schemas.list("payments", max_results=1)` to iterate over the system entries
and user schemas in creation order. The SDK follows the next page token even
when an intermediate page is empty.

Omitting the size or passing zero uses 100 items per page. Larger limits
are capped at 100. Negative sizes, browse options and malformed tokens raise
`InvalidParameterValue`. Use a token only for the same parent and collection
in the same scope. An unknown parent raises `NotFound`.

## Delete an empty schema

`schemas.delete("payments.bronze")` removes that schema and returns
`None`. The SDK raises `NotFound` for an unknown name. Both system schemas
are protected. Creating either again raises `AlreadyExists`, and deleting
either raises `InvalidParameterValue`, even with `force=True`. All user
schemas are empty in this simulation. Start a new listing after a deletion.

## Update metadata

Use `schemas.update("payments.silver", properties={"tier": "refined"})`
to replace a user schema's property map. Pass `comment` to change its
description. The SDK returns a `SchemaInfo` and omitted fields retain their
values. Invalid inputs, unsupported fields and system schema changes raise
`InvalidParameterValue` before any field changes. Unknown schemas raise
`NotFound`.

## Rename a schema

`schemas.update("payments.silver", new_name="clean")` changes only the
schema name. The new name must be unqualified. Moving between catalogs and
renaming to or from a system name raise `InvalidParameterValue`. A collision
raises `AlreadyExists` and preserves both schemas. The new qualified path
appears in listings and the previous path raises `NotFound`.

Run the [example](../../../../examples/api_unity_catalog_schemas.py) from the
repository root.

```sh
uv run --locked --offline python examples/api_unity_catalog_schemas.py
```

```python
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from databricks.sdk.service.catalog import SchemaInfo

import mirrorlake

with mirrorlake.mock():
    client = WorkspaceClient()
    client.catalogs.create("payments")
    created = client.schemas.create(
        "bronze", "payments", comment="Incoming", properties={"tier": "raw"}
    )
    schema = WorkspaceClient().schemas.get(created.full_name)
    assert isinstance(schema, SchemaInfo)
    assert schema.comment == "Incoming" and schema.properties == {"tier": "raw"}
    print(schema.full_name)

    try:
        client.schemas.get("payments.absent")
    except NotFound:
        print("Missing schema: payments.absent")
    else:
        raise AssertionError("Expected a missing schema")

    names = [item.name for item in client.schemas.list("payments", max_results=1)]
    assert names == ["default", "information_schema", "bronze"]
    print("Schemas:", *names)

    client.schemas.delete("payments.bronze")
    assert [s.name for s in client.schemas.list("payments")] == ["default", "information_schema"]
    print("Deleted schema: payments.bronze")

    client.schemas.create("silver", "payments", comment="Cleaned")
    client.schemas.update("payments.silver", properties={"tier": "refined"})
    updated = WorkspaceClient().schemas.get("payments.silver")
    assert updated.comment == "Cleaned"
    print("Schema tier:", updated.properties["tier"])

    client.schemas.update("payments.silver", new_name="clean")
    renamed = client.schemas.get("payments.clean")
    assert renamed.properties == {"tier": "refined"}
    print("Renamed schema:", renamed.full_name)
```

[Manual index](../../../README.md)
