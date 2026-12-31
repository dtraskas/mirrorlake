from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from databricks.sdk.service.catalog import CatalogInfo

import mirrorlake


def provision():
    first = WorkspaceClient()
    try:
        first.catalogs.get(name="payments")
    except NotFound:
        pass
    else:
        raise AssertionError("Expected a fresh catalog store")

    first.catalogs.create(name="payments")
    catalog = WorkspaceClient().catalogs.get(name="payments")
    assert isinstance(catalog, CatalogInfo)
    assert catalog.name == "payments"
    return catalog.name


@mirrorlake.mock()
def decorated():
    return provision()


if __name__ == "__main__":
    with mirrorlake.mock():
        print(f"Context: {provision()}")
    print(f"Decorator: {decorated()}")
