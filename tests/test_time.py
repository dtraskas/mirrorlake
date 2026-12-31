import time

import pytest

import mirrorlake


def test_clock_is_scoped_and_does_not_sleep(monkeypatch):
    def reject_sleep(seconds):
        pytest.fail("Simulated time must not sleep")

    monkeypatch.setattr(time, "sleep", reject_sleep)
    with mirrorlake.mock(start_time=100) as outer:
        assert outer.now == 100
        with mirrorlake.mock(start_time=10) as inner:
            inner.advance(seconds=60)
            assert inner.now == 70
            assert outer.now == 100
        outer.advance(seconds=0.5)
        assert outer.now == 100.5
    with mirrorlake.mock() as fresh:
        assert fresh.now == 0


def test_deadlines_are_ordered_and_run_once():
    with mirrorlake.mock(start_time=10) as clock:
        events = []
        clock.schedule(2, lambda: events.append(("first", clock.now)))
        clock.schedule(1, lambda: events.append(("early", clock.now)))
        clock.schedule(2, lambda: events.append(("second", clock.now)))
        clock.advance(seconds=0.9)
        assert events == []
        clock.advance(seconds=0.1)
        assert events == [("early", 11)]
        clock.advance(seconds=5)
        assert events == [("early", 11), ("first", 12), ("second", 12)]
        assert clock.now == 16
        clock.advance(seconds=0)
        assert len(events) == 3


@pytest.mark.parametrize("duration", [-1, float("nan"), float("inf")])
def test_invalid_duration_preserves_time_and_queue(duration):
    with mirrorlake.mock() as clock:
        events = []
        clock.schedule(1, lambda: events.append("due"))
        with pytest.raises(ValueError):
            clock.advance(seconds=duration)
        with pytest.raises(ValueError):
            clock.schedule(duration, lambda: events.append("invalid"))
        assert clock.now == 0
        clock.advance(seconds=1)
        assert events == ["due"]
