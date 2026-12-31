import time
from datetime import timedelta

import pytest
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import InvalidParameterValue, NotFound
from databricks.sdk.service import jobs as sdk_jobs
from databricks.sdk.service.jobs import Run, RunLifeCycleState, RunNowResponse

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
