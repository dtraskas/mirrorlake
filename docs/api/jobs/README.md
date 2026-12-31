# Jobs

See [Job runs](runs/README.md) to start a pending run for a stored definition.

## Create a job

`jobs.create(name="daily")` sends a POST to `/api/2.2/jobs/create`. The
SDK returns a `CreateResponse` containing a local integer `job_id`.
Each creation gets a separate ID, even when the names match. The adapter
stores the definition and treats task descriptions as data.

Submit a nonblank name and optional SDK tasks. Blank names and unsupported
settings raise `InvalidParameterValue`. IDs belong to a single mock scope. A fresh
context or decorator call starts its own sequence.

## Read a job

Use `jobs.get(job_id=job_id)` with a local ID. A second client in the same
scope receives a `Job` with the stored name and task definitions in
`settings`. Editing that returned SDK object leaves the stored job intact.
Unknown IDs raise `NotFound` with `RESOURCE_DOES_NOT_EXIST`. Retrieval
supports a single definition by ID.

## List jobs

`jobs.list(name="daily", limit=1)` yields `BaseJob` results with IDs and names,
newest first. The optional name filter matches exactly, ignoring case. The SDK
follows page tokens automatically. The limit defaults to 20 and accepts 1–100.
Use the returned numeric token to resume a listing. Invalid limits, malformed
tokens and unsupported list options raise `InvalidParameterValue`.

## Update settings

`jobs.update(job_id=job_id, new_settings=JobSettings(name="weekly"))`
renames a job and preserves omitted tasks. Supplied tasks replace entries by
task key or add new entries. The SDK returns `None` on success. Invalid
settings and removal options raise `InvalidParameterValue` before the store
changes. A missing job raises `NotFound`.

## Reset a definition

Use `jobs.reset` with the job ID and a complete `JobSettings` replacement.
The ID stays the same. Omit a task to remove it, or omit all tasks to clear
the list. The SDK returns `None` on success. Invalid settings raise
`InvalidParameterValue` and leave the earlier definition intact. A missing
ID raises `NotFound`.

## Delete a job

`jobs.delete(job_id=job_id)` removes the definition for that local ID and
returns `None`. It disappears from listings and subsequent lookups raise
`NotFound`. Deleting a missing job also raises `NotFound`. Other definitions
remain intact and the scope does not reuse deleted IDs.

## Validate task dependencies

Each task needs a unique, nonblank `task_key`. Use `TaskDependency` to name
predecessors in the same job. A two-task chain is valid. Duplicate keys,
missing predecessors and cycles raise `InvalidParameterValue` before the
adapter allocates an ID or writes a definition. Updates and resets check the
resulting graph before replacing stored settings. No task runs during validation.

Run the [Jobs example](../../../examples/api_jobs.py) from the checkout root.

```sh
uv run --locked --offline python examples/api_jobs.py
```

```python
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import InvalidParameterValue, NotFound
from databricks.sdk.service.jobs import JobSettings, Task, TaskDependency

import mirrorlake


@mirrorlake.mock()
def create_in_test():
    return WorkspaceClient().jobs.create(name="daily").job_id


def create_jobs():
    with mirrorlake.mock():
        client = WorkspaceClient()
        first = client.jobs.create(name="daily").job_id
        second = client.jobs.create(name="daily").job_id
        assert first != second
    # A fresh scope starts its own ID sequence.
    assert create_in_test() == first
    print(f"Created jobs {first} and {second} in one scope")


@mirrorlake.mock()
def read_job():
    task = Task(task_key="report")
    job_id = WorkspaceClient().jobs.create(name="daily", tasks=[task]).job_id
    reader = WorkspaceClient()
    job = reader.jobs.get(job_id=job_id)
    assert job.settings.name == "daily"
    assert job.settings.tasks[0].as_dict() == task.as_dict()
    print(f"Read job {job_id} from a second client")
    try:
        reader.jobs.get(job_id=404)
    except NotFound:
        print("Missing job: 404")
    else:
        raise AssertionError("Expected a missing job")


@mirrorlake.mock()
def list_jobs():
    client = WorkspaceClient()
    first = client.jobs.create(name="daily").job_id
    client.jobs.create(name="weekly")
    second = client.jobs.create(name="daily").job_id
    ids = [job.job_id for job in client.jobs.list(name="daily", limit=1)]
    assert ids == [second, first]
    print(f"Daily jobs: {ids}")

    client.jobs.delete(job_id=second)
    assert [job.job_id for job in client.jobs.list(name="daily")] == [first]
    try:
        client.jobs.get(job_id=second)
    except NotFound:
        print(f"Deleted job {second}")
    else:
        raise AssertionError("Deleted job still exists")


@mirrorlake.mock()
def update_job():
    client = WorkspaceClient()
    job_id = client.jobs.create(name="daily", tasks=[Task(task_key="report")]).job_id
    client.jobs.update(job_id=job_id, new_settings=JobSettings(name="weekly"))
    settings = client.jobs.get(job_id=job_id).settings
    assert settings.name == "weekly" and settings.tasks[0].task_key == "report"
    print("Renamed the job and retained its task")

    client.jobs.reset(job_id=job_id, new_settings=JobSettings(name="empty"))
    reset = client.jobs.get(job_id=job_id)
    assert reset.job_id == job_id and not reset.settings.tasks
    print("Reset the job and removed its task")


@mirrorlake.mock()
def create_pipeline():
    client = WorkspaceClient()
    tasks = [
        Task(task_key="extract"),
        Task(task_key="load", depends_on=[TaskDependency("extract")]),
    ]
    job_id = client.jobs.create(name="pipeline", tasks=tasks).job_id
    assert client.jobs.get(job_id=job_id).settings.tasks[1].depends_on[0].task_key == "extract"
    try:
        client.jobs.create(name="invalid", tasks=tasks[1:])
    except InvalidParameterValue:
        print("Rejected a missing predecessor")
    else:
        raise AssertionError("Expected dependency validation")


if __name__ == "__main__":
    create_jobs()
    read_job()
    list_jobs()
    update_job()
    create_pipeline()
```

[Offline tests](../../../tests/test_api_jobs.py) · [Manual index](../../README.md)
