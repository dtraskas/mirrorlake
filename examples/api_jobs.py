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
