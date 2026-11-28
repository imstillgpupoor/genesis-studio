import pytest

from genesis_studio.gsapi.runtime import Runtime


class EventLog:
    def __init__(self):
        self.events = []

    def __call__(self, kind, payload):
        self.events.append((kind, payload))

    def kinds(self):
        return [k for k, _ in self.events]

    def clear(self):
        self.events.clear()


@pytest.fixture(scope="session")
def events():
    return EventLog()


@pytest.fixture(scope="session")
def runtime(events):
    """One Genesis runtime (CPU) per test session; gs.init happens on its thread."""
    rt = Runtime("cpu", on_event=events).start()
    yield rt
    rt.close()


@pytest.fixture(scope="session")
def gs_ready(runtime):
    """Genesis option classes need gs.init(); depend on this in pure-core tests."""
    return True
