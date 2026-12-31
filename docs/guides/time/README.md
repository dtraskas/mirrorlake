# Simulated time

Each `mirrorlake.mock()` scope has its own clock. Use the context manager to
set the start time in seconds and read `clock.now`. The default is zero.
`clock.advance(seconds=...)` moves simulated time without sleeping.

`clock.schedule(delay, callback)` queues a callback relative to the current
time. Advancing through a deadline runs the callback once at that deadline.
Callbacks due together run in registration order. Negative and non-finite
durations raise `ValueError` before the clock or queue changes.

Run the [example](../../../examples/guides_time.py) from the checkout root.

```sh
uv run --locked --offline python examples/guides_time.py
```

```python
import mirrorlake

with mirrorlake.mock(start_time=100) as clock:
    events = []
    clock.schedule(5, lambda: events.append("ready"))
    clock.advance(seconds=4)
    assert not events
    clock.advance(seconds=1)
    assert events == ["ready"]
    print(f"Ready at {clock.now:g} seconds")
```

[Manual index](../../README.md)
