# Clients

Use `with mirrorlake.mock():` for a block or `@mirrorlake.mock()` for a whole
synchronous test. Both route new `WorkspaceClient()` instances to the same
local store for the duration of the scope.

To migrate from `Environment().client()`, wrap the workflow in one mock scope
and replace each factory call with `WorkspaceClient()`. For independent stores,
use separate scopes.

## Create and share local clients

The official SDK uses the synthetic host `https://mirrorlake.invalid` and a
local token. The adapter answers the SDK's discovery request in memory.
If your application accepts a client, pass it one created inside the scope.

```python
from databricks.sdk import WorkspaceClient
import mirrorlake

def provision(client):
    client.catalogs.create(name="payments")

with mirrorlake.mock():
    writer = WorkspaceClient()
    provision(writer)
    catalog = WorkspaceClient().catalogs.get(name="payments")
    assert writer.catalogs.get(name="payments") == catalog
```

## Restore the SDK constructor

The patch affects the entire process, so keep the block single-threaded.

```python
from databricks.sdk import WorkspaceClient
import mirrorlake

original = WorkspaceClient.__init__
with mirrorlake.mock():
    WorkspaceClient().catalogs.create(name="payments")
    catalog = WorkspaceClient().catalogs.get(name="payments")
    assert catalog.name == "payments"
assert WorkspaceClient.__init__ is original
```

The constructor is restored even when an exception escapes. The runnable
example checks both exits and catches the exception outside the block.

## Isolate successive tests

Each `mirrorlake.mock()` block starts with an empty store. After the previous
example creates `payments`, the next block reports it missing.

```python
from databricks.sdk.errors import NotFound

with mirrorlake.mock():
    try:
        WorkspaceClient().catalogs.get(name="payments")
    except NotFound:
        print("Fresh scope: payments is absent")
    else:
        raise AssertionError("Catalog leaked into the second scope")
```

For nested blocks, exiting the inner block restores the outer store.

## Client lifetime and limits

Both mocking styles temporarily patch `WorkspaceClient.__init__` process-wide.
Only new, argument-free `WorkspaceClient()` calls inside the scope use its
store. Avoid concurrent tests, async functions and background threads while
the patch is active.

Clients created before entry keep their original transport and credentials.
A pre-existing real client can still contact its workspace. A local client
retained after exit can still read its own store. Constructor restoration
affects future clients. To isolate tests, create a fresh scope for each and
discard references to previous clients.

```python
with mirrorlake.mock():
    existing = WorkspaceClient()
    existing.catalogs.create(name="loans")
with mirrorlake.mock():
    retained = WorkspaceClient()
    retained.catalogs.create(name="payments")
    assert existing.catalogs.get(name="loans").name == "loans"
assert retained.catalogs.get(name="payments").name == "payments"
```

## Decorate a synchronous test

Use `@mirrorlake.mock()` when the whole test needs the same scope. The
application function and the test can each construct their own bare client.
Every invocation starts empty and restores the constructor on success or failure.

```python
from databricks.sdk import WorkspaceClient
import mirrorlake

def provision():
    WorkspaceClient().catalogs.create(name="payments")

@mirrorlake.mock()
def test_provision():
    provision()
    assert WorkspaceClient().catalogs.get(name="payments").name == "payments"
```

## Unsupported requests

The adapter raises `NotImplementedError` for an unregistered route. The
message includes the HTTP method and path, omitting query parameters.
The request stays local.

```python
with mirrorlake.mock():
    try:
        WorkspaceClient().api_client.do("GET", "/api/2.1/mirrorlake/Unsupported")
    except NotImplementedError as error:
        print(error)
```

Run the [client example](../../../examples/guides_clients.py) from the repository root.

```sh
uv run --offline python examples/guides_clients.py
```

The example exercises the context manager and the decorator. It
checks the lifetime of existing and retained clients, shows the blocked route
diagnostic and prints `Decorator: payments` twice with a fresh store each time.

## Offline test isolation

The [pytest fixture](../../../tests/conftest.py) clears `DATABRICKS_*` settings
for each test and points `DATABRICKS_CONFIG_FILE` at a fresh, unused path.
It blocks Python DNS lookups, socket connections and datagram sends. The
fixture fails at teardown if code catches a blocked operation. Pytest restores
the original settings after each test.

Run the [guard checks](../../../tests/test_offline.py) from the repository root.

```sh
uv run --offline python -m pytest -q tests/test_offline.py
```

Expect two passing tests. The second runs a disposable pytest session where
SDK discovery catches a blocked lookup and a socket caller catches connection
errors. The outer test verifies that both attempts still fail at teardown.

[Manual index](../../README.md)
