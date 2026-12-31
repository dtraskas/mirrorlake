from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound

import mirrorlake


def provision_with_client(client):
    client.catalogs.create(name="payments")


@mirrorlake.mock()
def main():
    client = WorkspaceClient()
    assert isinstance(client, WorkspaceClient)
    print(f"Local workspace: {client.config.host}")

    provision_with_client(client)
    second = WorkspaceClient()
    catalog = second.catalogs.get(name="payments")
    assert client.catalogs.get(name="payments") == catalog
    print(f"Shared catalog: {catalog.name}")

    try:
        client.api_client.do("GET", "/api/2.1/mirrorlake/Unsupported")
    except NotImplementedError as error:
        print(error)
    else:
        raise AssertionError("Expected the local adapter to block the request")


def context_example(existing):
    original = WorkspaceClient.__init__
    with mirrorlake.mock():
        retained = WorkspaceClient()
        retained.catalogs.create(name="payments")
        catalog = WorkspaceClient().catalogs.get(name="payments")
        assert catalog.name == "payments"
        assert existing.catalogs.get(name="loans").name == "loans"
        print(f"Context: {catalog.name}")
    assert WorkspaceClient.__init__ is original
    assert retained.catalogs.get(name="payments") == catalog
    print("Existing and retained clients keep their stores")

    try:
        with mirrorlake.mock():
            try:
                WorkspaceClient().catalogs.get(name="payments")
            except NotFound:
                print("Fresh scope: payments is absent")
            else:
                raise AssertionError("Catalog leaked into the second scope")
            WorkspaceClient().catalogs.create(name="payments")
            raise RuntimeError("application failed")
    except RuntimeError as error:
        assert str(error) == "application failed"
    assert WorkspaceClient.__init__ is original
    print("Constructor restored after both exits")


def provision():
    WorkspaceClient().catalogs.create(name="payments")


@mirrorlake.mock()
def decorated_example():
    try:
        WorkspaceClient().catalogs.get(name="payments")
    except NotFound:
        pass
    else:
        raise AssertionError("Catalog leaked into the decorated call")
    provision()
    catalog = WorkspaceClient().catalogs.get(name="payments")
    assert catalog.name == "payments"
    print(f"Decorator: {catalog.name}")


if __name__ == "__main__":
    main()
    with mirrorlake.mock():
        existing = WorkspaceClient()
        existing.catalogs.create(name="loans")
    context_example(existing)
    original = WorkspaceClient.__init__
    for _ in range(2):
        decorated_example()
        assert WorkspaceClient.__init__ is original
