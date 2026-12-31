import pytest
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import InvalidParameterValue, NotFound
from databricks.sdk.service.jobs import (
    CreateResponse,
    Job,
    JobSettings,
    NotebookTask,
    Task,
    TaskDependency,
)

import mirrorlake


@mirrorlake.mock()
def test_create_named_job():
    client = WorkspaceClient()
    first = client.jobs.create(name="daily")
    second = client.jobs.create(name="daily")
    assert isinstance(first, CreateResponse)
    assert isinstance(first.job_id, int) and first.job_id > 0
    assert second.job_id != first.job_id
    request = client.config.http_adapter.last_request
    assert request.method == "POST"
    assert request.path == "/api/2.2/jobs/create"
    assert request.json() == {"name": "daily"}


@mirrorlake.mock()
def test_create_does_not_execute_tasks():
    client = WorkspaceClient()
    task = Task(task_key="report", notebook_task=NotebookTask(notebook_path="/missing"))
    client.jobs.create(name="daily", tasks=[task])
    assert client.config.http_adapter.last_request.json()["tasks"] == [task.as_dict()]
    assert [request.path for request in client.config.http_adapter.request_history] == [
        "/.well-known/databricks-config",
        "/api/2.2/jobs/create",
    ]


@mirrorlake.mock()
def test_create_rejects_invalid_name():
    client = WorkspaceClient()
    with pytest.raises(InvalidParameterValue):
        client.jobs.create(name="  ")


def test_create_scopes_are_isolated():
    @mirrorlake.mock()
    def create():
        return WorkspaceClient().jobs.create(name="daily").job_id

    with mirrorlake.mock():
        first = WorkspaceClient().jobs.create(name="daily").job_id
        assert create() == first
        second = WorkspaceClient().jobs.create(name="daily").job_id
        assert second == first + 1
    assert create() == first


@mirrorlake.mock()
def test_get_job():
    first, second = WorkspaceClient(), WorkspaceClient()
    task = Task(task_key="report", notebook_task=NotebookTask(notebook_path="/daily"))
    job_id = first.jobs.create(name="daily", tasks=[task]).job_id
    result = second.jobs.get(job_id=job_id)
    assert isinstance(result, Job)
    assert result.job_id == job_id
    assert result.settings.name == "daily"
    assert [item.as_dict() for item in result.settings.tasks] == [task.as_dict()]
    result.settings.tasks.clear()
    assert first.jobs.get(job_id=job_id).settings.tasks[0].as_dict() == task.as_dict()


@mirrorlake.mock()
def test_get_missing_job():
    client = WorkspaceClient()
    with pytest.raises(NotFound) as error:
        client.jobs.get(job_id=404)
    assert error.value.error_code == "RESOURCE_DOES_NOT_EXIST"


@mirrorlake.mock()
def test_list_jobs():
    client = WorkspaceClient()
    ids = [client.jobs.create(name=name).job_id for name in ("Daily", "other", "daily", "daily")]
    listed = list(client.jobs.list(name="DAILY", limit=1))
    assert [job.job_id for job in listed] == [ids[3], ids[2], ids[0]]
    history = client.config.http_adapter.request_history
    pages = [r for r in history if r.path.endswith("/jobs/list")]
    assert [r.qs.get("page_token") for r in pages] == [None, ["1"], ["2"]]
    assert [job.job_id for job in client.jobs.list(name="daily", page_token="1")] == [
        ids[2],
        ids[0],
    ]
    assert list(client.jobs.list(name="absent")) == []


@pytest.mark.parametrize("options", [{"limit": 0}, {"limit": 101}, {"page_token": "bad"}])
@mirrorlake.mock()
def test_invalid_page(options):
    with pytest.raises(InvalidParameterValue):
        list(WorkspaceClient().jobs.list(**options))


@mirrorlake.mock()
def test_update_job():
    client = WorkspaceClient()
    job_id = client.jobs.create(name="daily", tasks=[Task(task_key="report")]).job_id
    client.jobs.update(job_id=job_id, new_settings=JobSettings(name="weekly"))
    updated = client.jobs.get(job_id=job_id)
    assert updated.settings.name == "weekly"
    assert [task.task_key for task in updated.settings.tasks] == ["report"]
    assert [j.job_id for j in client.jobs.list(name="weekly")] == [job_id]
    assert not list(client.jobs.list(name="daily"))

    client.jobs.update(job_id=job_id, new_settings=JobSettings(tasks=[Task(task_key="notify")]))
    tasks = client.jobs.get(job_id=job_id).settings.tasks
    assert [task.task_key for task in tasks] == ["report", "notify"]


@mirrorlake.mock()
def test_invalid_update_preserves_definition():
    client = WorkspaceClient()
    job_id = client.jobs.create(name="daily", tasks=[Task(task_key="report")]).job_id
    original = client.jobs.get(job_id=job_id)
    with pytest.raises(InvalidParameterValue):
        client.jobs.update(
            job_id=job_id, new_settings=JobSettings(name="", tasks=[Task(task_key="other")])
        )
    with pytest.raises(InvalidParameterValue):
        client.jobs.update(job_id=job_id, new_settings=JobSettings(tasks=[Task(task_key="")]))
    assert client.jobs.get(job_id=job_id) == original


@mirrorlake.mock()
def test_reset_job():
    client = WorkspaceClient()
    tasks = [Task(task_key="report"), Task(task_key="notify")]
    job_id = client.jobs.create(name="daily", tasks=tasks).job_id
    client.jobs.reset(job_id=job_id, new_settings=JobSettings(name="weekly", tasks=tasks[:1]))
    result = client.jobs.get(job_id=job_id)
    assert result.job_id == job_id
    assert result.settings.name == "weekly"
    assert [task.task_key for task in result.settings.tasks] == ["report"]
    client.jobs.reset(job_id=job_id, new_settings=JobSettings(name="empty"))
    assert not client.jobs.get(job_id=job_id).settings.tasks


@mirrorlake.mock()
def test_invalid_reset():
    client = WorkspaceClient()
    job_id = client.jobs.create(name="daily").job_id
    with pytest.raises(InvalidParameterValue):
        client.jobs.reset(job_id=job_id, new_settings=JobSettings(name=""))
    assert client.jobs.get(job_id=job_id).settings.name == "daily"
    with pytest.raises(NotFound):
        client.jobs.reset(job_id=404, new_settings=JobSettings(name="daily"))


@mirrorlake.mock()
def test_delete_job():
    first, second = WorkspaceClient(), WorkspaceClient()
    removed = first.jobs.create(name="daily").job_id
    kept = first.jobs.create(name="weekly").job_id
    before = first.jobs.get(job_id=kept)
    second.jobs.delete(job_id=removed)
    with pytest.raises(NotFound):
        first.jobs.get(job_id=removed)
    assert [job.job_id for job in first.jobs.list()] == [kept]
    assert first.jobs.get(job_id=kept) == before
    with pytest.raises(NotFound):
        first.jobs.delete(job_id=removed)
    assert first.jobs.create(name="new").job_id not in (removed, kept)


@mirrorlake.mock()
def test_linear_tasks():
    client = WorkspaceClient()
    tasks = [
        Task(task_key="extract"),
        Task(task_key="load", depends_on=[TaskDependency("extract")]),
    ]
    job_id = client.jobs.create(name="daily", tasks=tasks).job_id
    result = client.jobs.get(job_id=job_id).settings.tasks
    assert [task.as_dict() for task in result] == [task.as_dict() for task in tasks]


@pytest.mark.parametrize(
    "tasks",
    [
        [Task(task_key="a"), Task(task_key="a")],
        [Task(task_key="a", depends_on=[TaskDependency("missing")])],
        [Task(task_key="a", depends_on=[TaskDependency("a")])],
        [
            Task(task_key="a", depends_on=[TaskDependency("b")]),
            Task(task_key="b", depends_on=[TaskDependency("a")]),
        ],
    ],
)
@mirrorlake.mock()
def test_invalid_task_graph(tasks):
    client = WorkspaceClient()
    with pytest.raises(InvalidParameterValue):
        client.jobs.create(name="invalid", tasks=tasks)
    assert not list(client.jobs.list())
    assert client.jobs.create(name="valid").job_id == 1


@mirrorlake.mock()
def test_invalid_task_change():
    client = WorkspaceClient()
    job_id = client.jobs.create(name="daily", tasks=[Task(task_key="a")]).job_id
    before = client.jobs.get(job_id=job_id)
    bad = JobSettings(name="changed", tasks=[Task(task_key="a", depends_on=[TaskDependency("b")])])
    for change in (client.jobs.update, client.jobs.reset):
        with pytest.raises(InvalidParameterValue):
            change(job_id=job_id, new_settings=bad)
        assert client.jobs.get(job_id=job_id) == before


@pytest.mark.parametrize(
    "method, options",
    [
        ("get", {"job_id": -1}),
        ("get_run", {"run_id": -1}),
        ("list", {"expand_tasks": True}),
    ],
)
@mirrorlake.mock()
def test_rejects_unsupported_queries(method, options):
    jobs = WorkspaceClient().jobs
    with pytest.raises(InvalidParameterValue):
        if method == "list":
            list(jobs.list(**options))
        else:
            getattr(jobs, method)(**options)
