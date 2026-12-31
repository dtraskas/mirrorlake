# Offline route coverage

Keep the unsupported-route check independent of service coverage. The
[client test](../../../tests/test_clients.py) registers a Jobs listing fixture
and verifies that `jobs.list()` returns its job. It then sends GET and POST
to the synthetic path `/api/2.1/mirrorlake/Unsupported`.

Both requests must raise `NotImplementedError` with the method and path.
The [network guard](../../../tests/conftest.py) fails the test if a request
attempts DNS or a socket connection. Keep the synthetic path unregistered
when adding service routes.

Run the route check and manual link check from the checkout root.

```sh
uv run --locked --offline python -m pytest -q tests/test_clients.py::test_unsupported_request tests/test_getting_started.py::test_manual_links
```

[Manual index](../../README.md)
