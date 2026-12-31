# Job runs

## Start a pending run

Create a [job](../README.md) and pass its local ID to `jobs.run_now`.
The SDK returns a waiter with an immediate `run_id` distinct from the job
ID. MirrorLake records a pending run without executing task code.
Read the ID directly to inspect the run.

The adapter accepts the job ID and optional `job_parameters` and
`notebook_params` maps of strings. Invalid parameters and unsupported
options raise `InvalidParameterValue`. A missing job raises `NotFound`
before any run is stored.

## Read the initial state

`jobs.get_run(run_id=run_id)` returns an SDK `Run` with the parent job ID,
run ID and initial `PENDING` state. Read job parameters as name/value entries
in `run.job_parameters` and notebook parameters in
`run.overriding_parameters.notebook_params`. Clients from the same scope
can read the same run. Unknown IDs raise `NotFound` with
`RESOURCE_DOES_NOT_EXIST`. An unconfigured run stays pending until canceled.

## Schedule an outcome

Use the [mock clock](../../../guides/time/README.md) to configure an individual
pending run once. `mock.configure_run(run_id, start_after=1, finish_after=2)`
schedules the running and terminal states one and two seconds from the current
time. The start delay must be non-negative and shorter than the finish delay.
Pass `failure="Missing input"` to simulate a failure with that message.
Invalid schedules and unknown run IDs raise `ValueError`.

Advance the clock with `mock.advance(seconds=1)` and poll with `jobs.get_run`.
At completion `run.state.life_cycle_state` is `TERMINATED` and
`run.state.result_state` is `SUCCESS` or `FAILED`. Calling
`jobs.cancel_run(run_id)` on a pending or running job immediately produces
`CANCELED`. Later callbacks and repeated cancellations preserve terminal results.

## Wait for completion

Call `waiter.result(timeout=timedelta(seconds=10))` on the SDK waiter returned
by `jobs.run_now`. The SDK polls `jobs.get_run` and its polling delays advance
the same clock without sleeping. MirrorLake disables random jitter. The
default schedule completes at two seconds and the SDK observes the result
at its next poll, at three seconds.

The SDK returns a terminated `Run` for success, failure or cancellation.
Check `run.state.result_state` and read `run.state.state_message` for the
reason. A run that has not reached a terminal state before the timeout
raises `TimeoutError`. The timeout leaves the run available for later reads
or another wait. Use `waiter.run_id` to inspect a pending run without advancing
time. The same polling rules apply to the waiter from `jobs.cancel_run`.

## Retry a submission

Pass an `idempotency_token` of 1–64 characters to `jobs.run_now`. Reusing a
token in the same scope returns the original run ID and preserves its
parameters. A different token or a request without one creates a new run.
Each scope keeps its own token history. Invalid tokens raise
`InvalidParameterValue`.

## List runs and read output

`jobs.list_runs(job_id=job_id, limit=1)` yields SDK `BaseRun` items newest
first. The SDK follows page tokens automatically. Omit the job ID to list
all runs. An unknown job ID yields an empty iterator. The page size defaults
to 20 and accepts 1–100. Use a numeric `page_token` to resume at an offset.
Invalid filters, limits and tokens raise `InvalidParameterValue`.

Pass a string to `mock.configure_run(run_id, output="ready")` to simulate
notebook output. After success, `jobs.get_run_output(run_id)` returns a
`RunOutput` with run metadata and the string in `notebook_output.result`.
Each run has one output fixture. Combining output with a failure raises
`ValueError`. Unknown runs raise `NotFound`. Reading a pending, canceled,
failed or unconfigured output raises `InvalidParameterValue`.

## Submit a one-time run

Use `jobs.submit(tasks=[SubmitTask(task_key="load")])` for one ad hoc task.
The returned SDK waiter exposes a run ID immediately. The run appears in
unfiltered listings with type `SUBMIT_RUN` and no job ID. Its single task
shares the run ID and lifecycle. Use the same clock controls, output fixture,
cancellation and waiter as for a saved job.

Supply exactly one task with a nonblank key and no dependencies. An optional
`run_name` must be nonblank. An optional `idempotency_token` of 1–64 characters
reuses the first submission within the scope. Tokens for `run_now` and
`submit` are independent. Invalid submissions and unsupported options raise
`InvalidParameterValue` before creating a run. Task definitions are stored
as data. No job definition is created.

Run the [example](../../../../examples/api_jobs_runs.py) from the checkout root.

```sh
uv run --locked --offline python examples/api_jobs_runs.py
```

```python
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
```

[Offline tests](../../../../tests/test_api_jobs_runs.py) · [Manual index](../../../README.md)
