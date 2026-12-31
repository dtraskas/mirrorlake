# Getting started

From the checkout root, use `uv sync --locked` to install MirrorLake, pytest,
requests-mock and the Databricks SDK. The initial setup may need internet access.
With the dependencies installed, run the [smoke test](../../tests/test_getting_started.py) offline.

```sh
uv run --offline python -m pytest -q tests/test_getting_started.py::test_offline_smoke
```

Expect one passing test. It imports the installed package and SDK and registers
a synthetic route on a local requests-mock adapter. No workspace configuration
is required. To run every test offline, use `uv run --offline python -m pytest -q`.

## Create and read a catalog

Run the [getting-started example](../../examples/getting_started.py) from the checkout root.

```sh
uv run --offline python examples/getting_started.py
```

Expect `Context: payments` and `Decorator: payments`. Each scope starts with
an empty store. The example checks that `payments` is absent, creates it and
reads it through a second SDK client. The context manager scopes a block and
the decorator scopes a synchronous function call.

```python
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
```

## MVP coverage

| Behaviour | Offline checks | Runnable example |
| --- | --- | --- |
| Local SDK clients, shared state, isolated scopes and unsupported requests | [Client tests](../../tests/test_clients.py) | [Clients](../guides/clients/README.md) |
| `catalogs.create`, `catalogs.get` and missing names | [Catalog tests](../../tests/test_api_unity_catalog_catalogs.py) | [Catalogs](../api/unity-catalog/catalogs/README.md) |
| Credential isolation and blocked network attempts | [Guard tests](../../tests/test_offline.py) | [Offline test isolation](../guides/clients/README.md) |

The MVP supports catalog creation and lookup with simple lowercase names.
See [Jobs](../api/jobs/README.md) for the current Jobs API. Catalog listing,
updates, deletion and schema operations raise `NotImplementedError`.
See the [client guide](../guides/clients/README.md)
for process-wide patching limits.

Run the [manual checks](../../tests/test_getting_started.py) to verify links,
execute the examples under the network guard and exercise the quick start.

```sh
uv run --offline python -m pytest -q tests/test_getting_started.py
```

[Manual index](../README.md)
