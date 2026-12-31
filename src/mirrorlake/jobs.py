"""In-memory Jobs API responses for the Databricks SDK."""

from __future__ import annotations

from functools import partial
from graphlib import CycleError, TopologicalSorter
from itertools import count
from typing import Any

import requests_mock

from ._clock import Clock


def invalid(context: requests_mock.Context, message: str) -> dict[str, str]:
    context.status_code = 400
    return {"error_code": "INVALID_PARAMETER_VALUE", "message": message}


def missing(context: requests_mock.Context, kind: str, identifier: int) -> dict[str, str]:
    context.status_code = 404
    return {
        "error_code": "RESOURCE_DOES_NOT_EXIST",
        "message": f"{kind} {identifier} does not exist.",
    }


def query_number(
    request: requests_mock.Request, key: str, default: int | None = None
) -> int | None:
    if key not in request.qs:
        return default
    values = request.qs.get(key, [])
    if len(values) == 1 and len(values[0]) <= 19 and values[0].isascii() and values[0].isdigit():
        return int(values[0])
    return None


def paginate(
    request: requests_mock.Request,
    context: requests_mock.Context,
    key: str,
    matches: list[dict[str, Any]],
) -> dict[str, Any]:
    limit = query_number(request, "limit", 20)
    start = query_number(request, "page_token", 0)
    if limit is None or not 1 <= limit <= 100 or start is None:
        return invalid(context, "Use a limit of 1–100 and a numeric page token.")
    end = start + limit
    page: dict[str, Any] = {key: matches[start:end]}
    if end < len(matches):
        page["next_page_token"] = str(end)
    return page


def validate_outcome(failure: str | None, output: str | None) -> None:
    if failure is not None and (not isinstance(failure, str) or not failure.strip()):
        raise ValueError("Expected a nonblank failure reason.")
    if output is not None and (failure is not None or not isinstance(output, str)):
        raise ValueError("Expected a string output for a successful run.")


def validate_settings(settings: object) -> str | None:
    if not isinstance(settings, dict):
        return "Expected job settings."
    name = settings.get("name")
    if not isinstance(name, str) or not name.strip():
        return "A nonblank job name is required."
    if settings.keys() - {"name", "tasks"}:
        return "Only name and tasks are supported."
    tasks = settings.get("tasks", [])
    if not isinstance(tasks, list) or not all(isinstance(task, dict) for task in tasks):
        return "Expected a list of task definitions."
    keys = set()
    for task in tasks:
        key = task.get("task_key")
        if not isinstance(key, str) or not key.strip():
            return "Each task requires a nonblank task_key."
        if key in keys:
            return f"Duplicate task key: {key}."
        keys.add(key)
    return None


def validate_dependencies(tasks: list[dict[str, Any]]) -> str | None:
    graph: dict[str, list[str]] = {task["task_key"]: [] for task in tasks}
    for task in tasks:
        key = task["task_key"]
        dependencies = task.get("depends_on", [])
        if not isinstance(dependencies, list):
            return f"Expected a dependency list for {key}."
        for dependency in dependencies:
            parent = dependency.get("task_key") if isinstance(dependency, dict) else None
            if not isinstance(parent, str) or parent not in graph:
                return f"Task {key} depends on an unknown task: {parent}."
            graph[key].append(parent)
    try:
        TopologicalSorter(graph).prepare()
    except CycleError:
        return "Task dependencies contain a cycle."
    return None


class JobStore:
    def __init__(self) -> None:
        self._ids = count(1)
        self._jobs: dict[int, dict[str, Any]] = {}
        self._runs: dict[int, dict[str, Any]] = {}
        self._tokens: dict[tuple[str, str], int] = {}
        self._scheduled: set[int] = set()
        self._outputs: dict[int, str] = {}

    def register(self, adapter: requests_mock.Adapter, host: str) -> None:
        url = f"{host}/api/2.2/jobs"
        adapter.register_uri("POST", f"{url}/create", json=self.create)
        adapter.register_uri("GET", f"{url}/get", json=self.get)
        adapter.register_uri("GET", f"{url}/list", json=self.list_jobs)
        adapter.register_uri(
            "POST", f"{url}/update", json=partial(self.change_settings, replace=False)
        )
        adapter.register_uri(
            "POST", f"{url}/reset", json=partial(self.change_settings, replace=True)
        )
        adapter.register_uri("POST", f"{url}/delete", json=self.delete)
        adapter.register_uri("POST", f"{url}/run-now", json=self.run_now)
        adapter.register_uri("POST", f"{url}/runs/submit", json=self.submit)
        adapter.register_uri("GET", f"{url}/runs/get", json=self.get_run)
        adapter.register_uri("GET", f"{url}/runs/list", json=self.list_runs)
        adapter.register_uri("GET", f"{url}/runs/get-output", json=self.get_run_output)
        adapter.register_uri("POST", f"{url}/runs/cancel", json=self.cancel_run)

    def create(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        settings = request.json()
        if error := validate_settings(settings):
            return invalid(context, error)
        if error := validate_dependencies(settings.get("tasks", [])):
            return invalid(context, error)
        job_id = next(self._ids)
        self._jobs[job_id] = settings
        return {"job_id": job_id}

    def get(self, request: requests_mock.Request, context: requests_mock.Context) -> dict[str, Any]:
        job_id = query_number(request, "job_id")
        if job_id is None:
            return invalid(context, "Expected a numeric job_id.")
        if job_id not in self._jobs:
            return missing(context, "Job", job_id)
        return {"job_id": job_id, "settings": self._jobs[job_id]}

    def list_jobs(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        if request.qs.keys() - {"name", "limit", "page_token"}:
            return invalid(context, "Only name, limit and page_token are supported.")
        names = request.qs.get("name")
        name = names[0] if names else None
        matches = [
            {"job_id": job_id, "settings": {"name": settings["name"]}}
            for job_id, settings in reversed(self._jobs.items())
            if name is None or settings["name"].casefold() == name.casefold()
        ]
        return paginate(request, context, "jobs", matches)

    def list_runs(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        if request.qs.keys() - {"job_id", "limit", "page_token"}:
            return invalid(context, "Only job_id, limit and page_token are supported.")
        job_id = query_number(request, "job_id")
        if "job_id" in request.qs and job_id is None:
            return invalid(context, "Expected a numeric job_id.")
        matches = [
            run
            for run in reversed(self._runs.values())
            if job_id is None or run.get("job_id") == job_id
        ]
        return paginate(request, context, "runs", matches)

    def change_settings(
        self, request: requests_mock.Request, context: requests_mock.Context, *, replace: bool
    ) -> dict[str, Any]:
        body = request.json()
        if not isinstance(body, dict):
            return invalid(context, "Expected a job settings change.")
        job_id = body.get("job_id")
        if type(job_id) is not int:
            return invalid(context, "Expected an integer job_id.")
        if job_id not in self._jobs:
            return missing(context, "Job", job_id)
        changes = body.get("new_settings")
        if (
            body.keys() != {"job_id", "new_settings"}
            or not isinstance(changes, dict)
            or not changes
        ):
            return invalid(context, "Supply nonempty new_settings without removal options.")
        current = self._jobs[job_id]
        candidate = changes if replace else {**current, **changes}
        if error := validate_settings(candidate):
            return invalid(context, error)
        if not replace and "tasks" in changes:
            tasks = {task["task_key"]: task for task in current.get("tasks", [])}
            for task in changes["tasks"]:
                tasks[task["task_key"]] = task
            candidate["tasks"] = list(tasks.values())
        if error := validate_dependencies(candidate.get("tasks", [])):
            return invalid(context, error)
        self._jobs[job_id] = candidate
        return {}

    def delete(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        body = request.json()
        if not isinstance(body, dict) or type(body.get("job_id")) is not int:
            return invalid(context, "Expected an integer job_id.")
        job_id = body["job_id"]
        if job_id not in self._jobs:
            return missing(context, "Job", job_id)
        del self._jobs[job_id]
        return {}

    def run_now(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        body = request.json()
        if not isinstance(body, dict) or type(body.get("job_id")) is not int:
            return invalid(context, "Expected an integer job_id.")
        job_id = body["job_id"]
        if job_id not in self._jobs:
            return missing(context, "Job", job_id)
        if body.keys() - {"job_id", "job_parameters", "notebook_params", "idempotency_token"}:
            return invalid(context, "Unsupported run option.")
        for key in ("job_parameters", "notebook_params"):
            parameters = body.get(key, {})
            if not isinstance(parameters, dict) or not all(
                isinstance(value, str) for value in parameters.values()
            ):
                return invalid(context, f"{key} must map names to strings.")
        return self._start_run(
            context,
            body.get("idempotency_token"),
            {
                "run_type": "JOB_RUN",
                "job_id": job_id,
                "job_parameters": [
                    {"name": key, "value": value}
                    for key, value in body.get("job_parameters", {}).items()
                ],
                "overriding_parameters": {"notebook_params": body.get("notebook_params", {})},
            },
        )

    def submit(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        body = request.json()
        if not isinstance(body, dict) or body.keys() - {"tasks", "run_name", "idempotency_token"}:
            return invalid(context, "Unsupported submission option.")
        tasks = body.get("tasks")
        if not isinstance(tasks, list) or len(tasks) != 1:
            return invalid(context, "Submit exactly one task.")
        name = body.get("run_name", "One-time run")
        if error := validate_settings({"name": name, "tasks": tasks}):
            return invalid(context, error)
        if error := validate_dependencies(tasks):
            return invalid(context, error)
        return self._start_run(
            context,
            body.get("idempotency_token"),
            {"run_type": "SUBMIT_RUN", "run_name": name, "tasks": tasks},
        )

    def _start_run(
        self, context: requests_mock.Context, token: object, run: dict[str, Any]
    ) -> dict[str, Any]:
        if token is not None and (not isinstance(token, str) or not 1 <= len(token) <= 64):
            return invalid(context, "An idempotency token must contain 1–64 characters.")
        key = (run["run_type"], token) if isinstance(token, str) else None
        if key is not None and key in self._tokens:
            run_id = self._tokens[key]
        else:
            run_id = next(self._ids)
            run["run_id"] = run_id
            self._set_state(run, {"life_cycle_state": "PENDING"}, {"state": "PENDING"})
            self._runs[run_id] = run
            if key is not None:
                self._tokens[key] = run_id
        if run["run_type"] == "JOB_RUN":
            return {"run_id": run_id, "number_in_job": run_id}
        return {"run_id": run_id}

    @staticmethod
    def _set_state(run: dict[str, Any], state: dict[str, str], status: dict[str, Any]) -> None:
        run.update(state=state, status=status)
        for task in run.get("tasks", []):
            task.update(run_id=run["run_id"], state=state, status=status)

    def configure_run(
        self,
        clock: Clock,
        run_id: int,
        start_after: float,
        finish_after: float,
        failure: str | None,
        output: str | None,
    ) -> None:
        if type(run_id) is not int or run_id not in self._runs:
            raise ValueError("Unknown run ID in this scope.")
        run = self._runs[run_id]
        if run_id in self._scheduled or run["status"]["state"] != "PENDING":
            raise ValueError("Only an unscheduled pending run can be configured.")
        if not 0 <= start_after < finish_after:
            raise ValueError("Expected 0 <= start_after < finish_after.")
        validate_outcome(failure, output)

        def start() -> None:
            if run["status"]["state"] == "PENDING":
                self._set_state(run, {"life_cycle_state": "RUNNING"}, {"state": "RUNNING"})

        def finish() -> None:
            if failure is None:
                self._terminate(run, "SUCCESS", "SUCCESS", "Run succeeded.")
            else:
                self._terminate(run, "FAILED", "RUN_EXECUTION_ERROR", failure)

        # Validate the longer duration before adding the earlier transition.
        clock.schedule(finish_after, finish)
        clock.schedule(start_after, start)
        self._scheduled.add(run_id)
        if output is not None:
            self._outputs[run_id] = output

    @staticmethod
    def _terminate(run: dict[str, Any], result: str, code: str, message: str) -> None:
        if run["status"]["state"] == "TERMINATED":
            return
        JobStore._set_state(
            run,
            {"life_cycle_state": "TERMINATED", "result_state": result, "state_message": message},
            {"state": "TERMINATED", "termination_details": {"code": code, "message": message}},
        )

    def cancel_run(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        body = request.json()
        if (
            not isinstance(body, dict)
            or body.keys() != {"run_id"}
            or type(body["run_id"]) is not int
        ):
            return invalid(context, "Expected an integer run_id.")
        run_id = body["run_id"]
        if run_id not in self._runs:
            return missing(context, "Run", run_id)
        self._terminate(self._runs[run_id], "CANCELED", "USER_CANCELED", "Run canceled.")
        return {}

    def get_run(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        run_id = query_number(request, "run_id")
        if run_id is None:
            return invalid(context, "Expected a numeric run_id.")
        if run_id not in self._runs:
            return missing(context, "Run", run_id)
        return self._runs[run_id]

    def get_run_output(
        self, request: requests_mock.Request, context: requests_mock.Context
    ) -> dict[str, Any]:
        run_id = query_number(request, "run_id")
        if run_id is None:
            return invalid(context, "Expected a numeric run_id.")
        if run_id not in self._runs:
            return missing(context, "Run", run_id)
        if (
            run_id not in self._outputs
            or self._runs[run_id]["state"].get("result_state") != "SUCCESS"
        ):
            return invalid(context, "No completed notebook output for this run.")
        return {
            "metadata": self._runs[run_id],
            "notebook_output": {"result": self._outputs[run_id], "truncated": False},
        }
