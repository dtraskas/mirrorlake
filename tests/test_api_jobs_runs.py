import time
from datetime import timedelta

import pytest
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import InvalidParameterValue, NotFound
from databricks.sdk.service import jobs as sdk_jobs
from databricks.sdk.service.jobs import (
    BaseRun,
    NotebookTask,
    Run,
    RunLifeCycleState,
    RunNowResponse,
    RunOutput,
    RunType,
    SubmitRunResponse,
    SubmitTask,
)

import mirrorlake


@pytest.fixture
def no_sleep(monkeypatch):
    def reject_sleep(seconds):
        pytest.fail("The SDK waiter tried to sleep in real time")

    monkeypatch.setattr(time, "sleep", reject_sleep)


@mirrorlake.mock()
def test_run_now():
    client = WorkspaceClient()
    job_id = client.jobs.create(name="daily").job_id
    waiter = client.jobs.run_now(job_id=job_id)
    assert isinstance(waiter.response, RunNowResponse)
    assert waiter.run_id == waiter.response.run_id
    assert isinstance(waiter.run_id, int) and waiter.run_id != job_id
    assert client.config.http_adapter.last_request.path == "/api/2.2/jobs/run-now"
    assert client.config.http_adapter.last_request.json() == {"job_id": job_id}
    assert client.jobs.run_now(job_id=job_id).run_id != waiter.run_id


@mirrorlake.mock()
def test_missing_job_creates_no_run():
    client = WorkspaceClient()
    job_id = client.jobs.create(name="daily").job_id
    with pytest.raises(NotFound):
        client.jobs.run_now(job_id=404)
    with pytest.raises(NotFound):
        client.jobs.get_run(run_id=job_id + 1)
    assert client.jobs.run_now(job_id=job_id).run_id == job_id + 1


@mirrorlake.mock()
def test_invalid_run_parameters():
    client = WorkspaceClient()
    job_id = client.jobs.create(name="daily").job_id
    with pytest.raises(InvalidParameterValue):
        client.jobs.run_now(job_id=job_id, job_parameters={"date": 123})


@mirrorlake.mock()
def test_get_run():
    client = WorkspaceClient()
    job_id = client.jobs.create(name="daily").job_id
    run_id = client.jobs.run_now(
        job_id=job_id, job_parameters={"day": "Monday"}, notebook_params={"region": "eu"}
    ).run_id
    run = WorkspaceClient().jobs.get_run(run_id=run_id)
    assert isinstance(run, Run)
    assert (run.job_id, run.run_id) == (job_id, run_id)
    assert run.state.life_cycle_state == RunLifeCycleState.PENDING
    assert run.status.state.value == "PENDING"
    assert {p.name: p.value for p in run.job_parameters} == {"day": "Monday"}
    assert run.overriding_parameters.notebook_params == {"region": "eu"}
    assert client.config.http_adapter.last_request.path == "/api/2.2/jobs/runs/get"
    assert client.config.http_adapter.last_request.qs["run_id"] == [str(run_id)]


@mirrorlake.mock()
def test_missing_run():
    client = WorkspaceClient()
    with pytest.raises(NotFound) as error:
        client.jobs.get_run(run_id=404)
    assert error.value.error_code == "RESOURCE_DOES_NOT_EXIST"


@mirrorlake.mock()
def test_idempotent_run():
    first, second = WorkspaceClient(), WorkspaceClient()
    job_id = first.jobs.create(name="daily").job_id
    original = first.jobs.run_now(
        job_id=job_id, idempotency_token="a", job_parameters={"day": "Monday"}
    )
    retry = second.jobs.run_now(
        job_id=job_id, idempotency_token="a", job_parameters={"day": "Tuesday"}
    )
    assert retry.run_id == original.run_id
    assert retry.response == original.response
    run = second.jobs.get_run(run_id=retry.run_id)
    assert run.job_parameters[0].value == "Monday"
    other = first.jobs.run_now(job_id=job_id, idempotency_token="b")
    assert other.run_id == original.run_id + 1


def test_token_scope():
    def run(client):
        job_id = client.jobs.create(name="daily").job_id
        return client.jobs.run_now(job_id=job_id, idempotency_token="a").run_id

    with mirrorlake.mock():
        first = WorkspaceClient()
        first.jobs.create(name="other")
        first_id = run(first)
    with mirrorlake.mock():
        assert run(WorkspaceClient()) != first_id


@pytest.mark.parametrize("token", ["", "x" * 65])
@mirrorlake.mock()
def test_invalid_token(token):
    client = WorkspaceClient()
    job_id = client.jobs.create(name="daily").job_id
    with pytest.raises(InvalidParameterValue):
        client.jobs.run_now(job_id=job_id, idempotency_token=token)


@mirrorlake.mock()
def test_list_runs():
    client = WorkspaceClient()
    jobs = client.jobs
    job = jobs.create(name="daily").job_id
    first = jobs.run_now(job_id=job).run_id
    other = jobs.run_now(job_id=jobs.create(name="weekly").job_id).run_id
    second = jobs.run_now(job_id=job).run_id
    runs = list(jobs.list_runs(job_id=job, limit=1))
    assert all(isinstance(run, BaseRun) and run.job_id == job for run in runs)
    assert [run.run_id for run in runs] == [second, first]
    assert client.config.http_adapter.last_request.qs["page_token"] == ["1"]
    assert [r.run_id for r in jobs.list_runs(job_id=job, page_token="1")] == [first]
    assert [r.run_id for r in jobs.list_runs()] == [second, other, first]
    assert list(jobs.list_runs(job_id=404)) == []


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 101}, {"page_token": "bad"}, {"job_id": -1}, {"active_only": True}],
)
@mirrorlake.mock()
def test_list_runs_invalid(params):
    with pytest.raises(InvalidParameterValue):
        list(WorkspaceClient().jobs.list_runs(**params))


def test_run_output():
    with mirrorlake.mock() as mock:
        jobs = WorkspaceClient().jobs
        job = jobs.create(name="daily").job_id
        first = jobs.run_now(job_id=job).run_id
        second = jobs.run_now(job_id=job).run_id
        mock.configure_run(first, output="one")
        mock.configure_run(second, output="two")
        with pytest.raises(InvalidParameterValue):
            jobs.get_run_output(first)
        mock.advance(seconds=2)
        result = WorkspaceClient().jobs.get_run_output(first)
        assert isinstance(result, RunOutput)
        assert result.metadata.run_id == first
        assert result.notebook_output.result == "one"
        assert result.notebook_output.truncated is False
        result.notebook_output.result = "edited"
        assert jobs.get_run_output(first).notebook_output.result == "one"
        assert jobs.get_run_output(second).notebook_output.result == "two"
        with pytest.raises(NotFound):
            jobs.get_run_output(404)


def test_output_boundaries():
    with mirrorlake.mock() as mock:
        jobs = WorkspaceClient().jobs
        job = jobs.create(name="daily").job_id
        canceled = jobs.run_now(job_id=job).run_id
        with pytest.raises(ValueError):
            mock.configure_run(canceled, output=123)
        with pytest.raises(ValueError):
            mock.configure_run(canceled, failure="error", output="text")
        mock.configure_run(canceled, output="private")
        jobs.cancel_run(canceled)
        empty = jobs.run_now(job_id=job).run_id
        mock.configure_run(empty)
        mock.advance(seconds=2)
        for run_id in (canceled, empty):
            with pytest.raises(InvalidParameterValue):
                jobs.get_run_output(run_id)
        with pytest.raises(InvalidParameterValue):
            jobs.get_run_output(None)


def test_submit(no_sleep):
    with mirrorlake.mock() as mock:
        jobs = WorkspaceClient().jobs
        task = SubmitTask(task_key="load", notebook_task=NotebookTask(notebook_path="/load"))
        waiter = jobs.submit(run_name="once", tasks=[task])
        assert isinstance(waiter.response, SubmitRunResponse)
        assert waiter.response.run_id == waiter.run_id
        run = WorkspaceClient().jobs.get_run(waiter.run_id)
        assert run.run_type == RunType.SUBMIT_RUN and run.job_id is None
        assert run.run_name == "once" and run.tasks[0].task_key == "load"
        assert run.tasks[0].notebook_task.notebook_path == "/load"
        assert run.state.life_cycle_state == RunLifeCycleState.PENDING
        assert not list(jobs.list())
        assert [r.run_id for r in jobs.list_runs()] == [waiter.run_id]
        assert not list(jobs.list_runs(job_id=waiter.run_id))
        with pytest.raises(NotFound):
            jobs.get(waiter.run_id)
        mock.configure_run(waiter.run_id, output="ready")
        result = waiter.result()
        assert result.state.result_state.value == "SUCCESS"
        assert result.tasks[0].state == result.state
        assert jobs.get_run_output(waiter.run_id).notebook_output.result == "ready"
        assert not list(jobs.list())


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"tasks": []},
        {"tasks": [SubmitTask(task_key=" ")]},
        {"tasks": [SubmitTask(task_key="a"), SubmitTask(task_key="b")]},
        {"tasks": [SubmitTask(task_key="a")], "timeout_seconds": 5},
        {"tasks": [SubmitTask(task_key="a")], "run_name": ""},
        {"tasks": [SubmitTask(task_key="a")], "idempotency_token": ""},
    ],
)
@mirrorlake.mock()
def test_submit_invalid(options):
    jobs = WorkspaceClient().jobs
    with pytest.raises(InvalidParameterValue):
        jobs.submit(**options)
    assert not list(jobs.list_runs())
    assert not list(jobs.list())


@mirrorlake.mock()
def test_submit_retry():
    jobs = WorkspaceClient().jobs
    job_id = jobs.create(name="daily").job_id
    regular = jobs.run_now(job_id=job_id, idempotency_token="once")
    first = jobs.submit(tasks=[SubmitTask(task_key="first")], idempotency_token="once")
    retry = WorkspaceClient().jobs.submit(
        tasks=[SubmitTask(task_key="retry")], idempotency_token="once"
    )
    assert first.run_id == retry.run_id != regular.run_id
    assert jobs.get_run(retry.run_id).tasks[0].task_key == "first"
    assert [run.run_id for run in jobs.list_runs(job_id=job_id)] == [regular.run_id]


def test_submit_failure(no_sleep):
    with mirrorlake.mock() as mock:
        jobs = WorkspaceClient().jobs
        task = SubmitTask(task_key="load")
        waiter = jobs.submit(tasks=[task])
        mock.configure_run(waiter.run_id, failure="Missing input")
        result = waiter.result()
        assert result.state.result_state.value == "FAILED"
        assert result.tasks[0].state.state_message == "Missing input"
        other = jobs.submit(tasks=[task])
        canceled = jobs.cancel_run(other.run_id).result()
        assert canceled.tasks[0].state.result_state.value == "CANCELED"


def test_scheduled_run_success():
    with mirrorlake.mock(start_time=100) as mock:
        client = WorkspaceClient()
        job_id = client.jobs.create(name="daily").job_id
        run_id = client.jobs.run_now(job_id=job_id, idempotency_token="daily").run_id
        mock.configure_run(run_id, start_after=2, finish_after=5)
        mock.advance(seconds=1)
        assert client.jobs.get_run(run_id).state.life_cycle_state == RunLifeCycleState.PENDING
        mock.advance(seconds=1)
        running = WorkspaceClient().jobs.get_run(run_id)
        assert running.state.life_cycle_state == RunLifeCycleState.RUNNING
        assert running.status.state.value == "RUNNING"
        mock.advance(seconds=2)
        assert client.jobs.get_run(run_id).state.life_cycle_state == RunLifeCycleState.RUNNING
        mock.advance(seconds=1)
        result = client.jobs.get_run(run_id)
        assert (result.job_id, result.run_id) == (job_id, run_id)
        assert result.state.life_cycle_state == RunLifeCycleState.TERMINATED
        assert result.state.result_state.value == "SUCCESS"
        assert result.status.termination_details.code.value == "SUCCESS"
        assert client.jobs.run_now(job_id=job_id, idempotency_token="daily").run_id == run_id
        mock.advance(seconds=10)
        assert client.jobs.get_run(run_id) == result


def test_scheduled_run_failure():
    with mirrorlake.mock() as mock:
        client = WorkspaceClient()
        job_id = client.jobs.create(name="daily").job_id
        run_id = client.jobs.run_now(job_id=job_id).run_id
        mock.configure_run(run_id, failure="Missing input")
        mock.advance(seconds=2)
        failed = client.jobs.get_run(run_id)
        assert failed.state.life_cycle_state == RunLifeCycleState.TERMINATED
        assert failed.state.result_state.value == "FAILED"
        assert failed.state.state_message == "Missing input"
        assert failed.status.termination_details.message == "Missing input"
        assert client.jobs.get_run(run_id) == failed
        client.jobs.cancel_run(run_id)
        assert client.jobs.get_run(run_id) == failed


@pytest.mark.parametrize("elapsed", [0, 1])
def test_cancel_active_run(elapsed):
    with mirrorlake.mock() as mock:
        client = WorkspaceClient()
        job_id = client.jobs.create(name="daily").job_id
        run_id = client.jobs.run_now(job_id=job_id).run_id
        mock.configure_run(run_id)
        mock.advance(seconds=elapsed)
        assert WorkspaceClient().jobs.cancel_run(run_id).run_id == run_id
        request = client.config.http_adapter.last_request
        assert request.path == "/api/2.2/jobs/runs/cancel"
        assert request.json() == {"run_id": run_id}
        result = client.jobs.get_run(run_id)
        assert result.state.life_cycle_state == RunLifeCycleState.TERMINATED
        assert result.state.result_state.value == "CANCELED"
        assert result.status.termination_details.code.value == "USER_CANCELED"
        mock.advance(seconds=10)
        assert client.jobs.get_run(run_id) == result


def test_invalid_run_controls():
    with mirrorlake.mock() as mock:
        client = WorkspaceClient()
        job_id = client.jobs.create(name="daily").job_id
        run_id = client.jobs.run_now(job_id=job_id).run_id
        with pytest.raises(NotFound):
            client.jobs.cancel_run(404)
        with pytest.raises(InvalidParameterValue):
            client.jobs.cancel_run(None)
        with pytest.raises(ValueError):
            mock.configure_run(404)
        with pytest.raises(ValueError):
            mock.configure_run(run_id, start_after=3, finish_after=2)
        with pytest.raises(ValueError):
            mock.configure_run(run_id, failure="")
        mock.advance(seconds=10)
        assert client.jobs.get_run(run_id).state.life_cycle_state == RunLifeCycleState.PENDING
        mock.configure_run(run_id)
        with pytest.raises(ValueError):
            mock.configure_run(run_id)
        with mirrorlake.mock() as inner:
            inner.advance(seconds=10)
        assert client.jobs.get_run(run_id).state.life_cycle_state == RunLifeCycleState.PENDING


@pytest.mark.parametrize("failure,expected", [(None, "SUCCESS"), ("Missing input", "FAILED")])
def test_sdk_waiter_result(no_sleep, failure, expected):
    with mirrorlake.mock(start_time=100) as mock:
        jobs = WorkspaceClient().jobs
        job_id = jobs.create(name="daily").job_id
        waiter = jobs.run_now(job_id=job_id)
        mock.configure_run(waiter.run_id, failure=failure)
        polls = []
        run = waiter.result(
            timeout=timedelta(seconds=10),
            callback=lambda r: polls.append(r.state.life_cycle_state.value),
        )
        assert polls == ["PENDING", "RUNNING"]
        assert run.run_id == waiter.run_id
        assert run.state.result_state.value == expected
        if failure:
            assert run.state.state_message == failure
        assert mock.now == 103
        assert waiter.result() == run
        assert mock.now == 103


def test_sdk_waiter_timeout(no_sleep):
    with mirrorlake.mock() as mock:
        jobs = WorkspaceClient().jobs
        waiter = jobs.run_now(job_id=jobs.create(name="daily").job_id)
        mock.configure_run(waiter.run_id, start_after=1, finish_after=4)
        with pytest.raises(TimeoutError, match="timed out"):
            waiter.result(timeout=timedelta(seconds=1.5))
        assert mock.now == 1.5
        assert jobs.get_run(waiter.run_id).state.life_cycle_state == RunLifeCycleState.RUNNING
        assert waiter.result(timeout=timedelta(seconds=10)).state.result_state.value == "SUCCESS"


def test_sdk_waiter_fractional_deadline(no_sleep):
    with mirrorlake.mock(start_time=0.1) as mock:
        jobs = WorkspaceClient().jobs
        waiter = jobs.run_now(job_id=jobs.create(name="daily").job_id)
        polls = []

        def check_progress(run):
            # Bound the regression even if simulated time stops advancing.
            assert not polls, "waiter polled again at its deadline"
            polls.append(mock.now)

        with pytest.raises(TimeoutError, match="timed out"):
            waiter.result(timeout=timedelta(seconds=0.2), callback=check_progress)
        assert polls == [0.1]
        assert mock.now == 0.3


def test_sdk_waiter_restores_polling_after_callback_error(no_sleep):
    original_time, original_random = sdk_jobs.time, sdk_jobs.random

    def stop(run):
        raise RuntimeError("stop polling")

    with mirrorlake.mock() as mock:
        jobs = WorkspaceClient().jobs
        waiter = jobs.run_now(job_id=jobs.create(name="daily").job_id)
        with pytest.raises(RuntimeError, match="stop polling"):
            waiter.result(callback=stop)
        assert mock.now == 0
        assert sdk_jobs.time is original_time
        assert sdk_jobs.random is original_random
        assert jobs.cancel_run(waiter.run_id).result().state.result_state.value == "CANCELED"
