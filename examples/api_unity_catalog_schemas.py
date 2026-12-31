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
