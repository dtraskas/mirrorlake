import mirrorlake

with mirrorlake.mock(start_time=100) as clock:
    events = []
    clock.schedule(5, lambda: events.append("ready"))
    clock.advance(seconds=4)
    assert not events
    clock.advance(seconds=1)
    assert events == ["ready"]
    print(f"Ready at {clock.now:g} seconds")
