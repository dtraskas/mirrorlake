import json
from pathlib import Path
from unittest.mock import Mock

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.jobs import JobSettings, SubmitTask, Task

import mirrorlake
from mirrorlake.catalogs import CatalogStore
from mirrorlake.jobs import JobStore

ROOT = Path(__file__).resolve().parents[1]


def test_inventory_matches_sdk_requests():
    with mirrorlake.mock() as mock:
        client = WorkspaceClient()
        observed = {}

        def check(operation, **params):
            service, method = operation.split(".")
            result = getattr(getattr(client, service), method)(**params)
            if method.startswith("list"):
                result = next(result)
            request = client.config.http_adapter.last_request
            path = request.path.replace("/payments", "/{name}")
            observed[operation] = {
                "method": request.method,
                "path": path,
                "parameters": sorted(params),
                "response": type(result).__name__,
            }
            return result

        check("catalogs.create", name="payments")
        check("catalogs.get", name="payments")
        tasks = [Task(task_key="load")]
        job_id = check("jobs.create", name="daily", tasks=tasks).job_id
        check("jobs.get", job_id=job_id)
        check("jobs.list", name="daily", limit=1, page_token="0")
        settings = JobSettings(name="daily", tasks=tasks)
        check("jobs.update", job_id=job_id, new_settings=settings)
        check("jobs.reset", job_id=job_id, new_settings=settings)
        run = check(
            "jobs.run_now",
            job_id=job_id,
            idempotency_token="daily",
            job_parameters={"day": "Monday"},
            notebook_params={"region": "eu"},
        )
        check("jobs.get_run", run_id=run.run_id)
        check("jobs.list_runs", job_id=job_id, limit=1, page_token="0")
        mock.configure_run(run.run_id, output="ok")
        mock.advance(seconds=2)
        check("jobs.get_run_output", run_id=run.run_id)
        check("jobs.cancel_run", run_id=run.run_id)
        check("jobs.delete", job_id=job_id)
        check(
            "jobs.submit",
            run_name="once",
            tasks=[SubmitTask(task_key="load")],
            idempotency_token="once",
        )

    inventory = json.loads((ROOT / ".github/operations.json").read_text())
    for entry in inventory.values():
        assert entry.pop("limitations").strip()
    assert inventory == observed


def test_inventory_covers_registered_routes():
    adapter = Mock()
    for store in (CatalogStore(), JobStore()):
        store.register(adapter, "https://mirrorlake.invalid")

    inventory = json.loads((ROOT / ".github/operations.json").read_text())
    routes = [(entry["method"], entry["path"]) for entry in inventory.values()]
    for call in adapter.register_uri.call_args_list:
        method, url = call.args
        matches = [
            route
            for route in routes
            if route[0] == method
            and (
                url == "https://mirrorlake.invalid" + route[1]
                if isinstance(url, str)
                else url.fullmatch("https://mirrorlake.invalid" + route[1])
            )
        ]
        assert len(matches) == 1, call
        routes.remove(matches[0])
    assert not routes
