from datetime import timedelta

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from databricks.sdk.service.jobs import RunLifeCycleState, SubmitTask

import mirrorlake


@mirrorlake.mock()
def start_run():
    client = WorkspaceClient()
    job_id = client.jobs.create(name="daily").job_id
    run = client.jobs.run_now(job_id=job_id, job_parameters={"day": "Monday"})
    assert run.run_id != job_id
    print(f"Started run {run.run_id} for job {job_id}")
    result = WorkspaceClient().jobs.get_run(run_id=run.run_id)
    assert result.job_id == job_id and result.state.life_cycle_state == RunLifeCycleState.PENDING
    assert {p.name: p.value for p in result.job_parameters} == {"day": "Monday"}
    print(f"Run state: {result.state.life_cycle_state.value}")
    try:
        client.jobs.run_now(job_id=404)
    except NotFound:
        print("Cannot start a run for a missing job")
    else:
        raise AssertionError("Expected a missing job")
    try:
        client.jobs.get_run(run_id=404)
    except NotFound:
        print("Missing run: 404")
    else:
        raise AssertionError("Expected a missing run")


@mirrorlake.mock()
def retry_run():
    client = WorkspaceClient()
    job_id = client.jobs.create(name="daily").job_id
    first = client.jobs.run_now(job_id=job_id, idempotency_token="monday")
    retry = client.jobs.run_now(job_id=job_id, idempotency_token="monday")
    second = client.jobs.run_now(job_id=job_id, idempotency_token="tuesday")
    assert first.run_id == retry.run_id != second.run_id
    print(f"Reused run {retry.run_id} and created run {second.run_id}")


def simulate_runs():
    with mirrorlake.mock() as mock:
        jobs = WorkspaceClient().jobs
        job_id = jobs.create(name="report").job_id
        success = jobs.run_now(job_id=job_id).run_id
        failed = jobs.run_now(job_id=job_id).run_id
        canceled = jobs.run_now(job_id=job_id).run_id
        mock.configure_run(success)
        mock.configure_run(failed, failure="Missing input")
        mock.configure_run(canceled)
        mock.advance(seconds=1)
        assert jobs.get_run(success).state.life_cycle_state == RunLifeCycleState.RUNNING
        jobs.cancel_run(canceled)
        mock.advance(seconds=1)
        assert jobs.get_run(failed).state.state_message == "Missing input"
        outcomes = [jobs.get_run(i).state.result_state.value for i in (success, failed, canceled)]
        assert outcomes == ["SUCCESS", "FAILED", "CANCELED"]
        print("Outcomes:", *outcomes)


def wait_for_run():
    with mirrorlake.mock() as mock:
        jobs = WorkspaceClient().jobs
        waiter = jobs.run_now(job_id=jobs.create(name="report").job_id)
        mock.configure_run(waiter.run_id)
        run = waiter.result(timeout=timedelta(seconds=10))
        assert run.state.result_state.value == "SUCCESS"
        print(f"Waiter: {run.state.result_state.value} at {mock.now:g} simulated seconds")


def read_output():
    with mirrorlake.mock() as mock:
        jobs = WorkspaceClient().jobs
        job_id = jobs.create(name="report").job_id
        first = jobs.run_now(job_id=job_id).run_id
        latest = jobs.run_now(job_id=job_id).run_id
        mock.configure_run(latest, output="ready")
        mock.advance(seconds=2)
        runs = list(jobs.list_runs(job_id=job_id, limit=1))
        assert [run.run_id for run in runs] == [latest, first]
        result = jobs.get_run_output(runs[0].run_id)
        print("Latest output:", result.notebook_output.result)


def submit_once():
    with mirrorlake.mock() as mock:
        jobs = WorkspaceClient().jobs
        waiter = jobs.submit(run_name="once", tasks=[SubmitTask(task_key="load")])
        mock.configure_run(waiter.run_id)
        run = waiter.result()
        assert run.job_id is None and not list(jobs.list())
        print("One-time run:", run.tasks[0].task_key, run.state.result_state.value)


if __name__ == "__main__":
    start_run()
    retry_run()
    simulate_runs()
    wait_for_run()
    submit_once()
    read_output()
