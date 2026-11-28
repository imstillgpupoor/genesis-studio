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


# Generous: on a cold CI runner Genesis compiles its kernels on first use, which can take several minutes.
COLD_COMPILE_TIMEOUT = 1200


def _warm_up():
    """Build and step the kinds of scenes the tests use, so kernel compilation happens once, here, with a long
    timeout, instead of inside whichever test happens to run first."""
    import genesis as gs

    scene = gs.Scene(show_viewer=False)
    scene.add_entity(gs.morphs.Plane())
    scene.add_entity(gs.morphs.MJCF(file="xml/franka_emika_panda/panda.xml"))
    scene.add_entity(gs.morphs.Box(size=(0.05, 0.05, 0.05), pos=(0.5, 0.0, 0.3)))
    scene.add_entity(gs.morphs.Sphere(radius=0.03, pos=(0.4, 0.2, 0.3)))
    scene.build()
    state = scene.get_state()
    for _ in range(20):
        scene.step()
    scene.reset(state=state)
    scene.destroy()


@pytest.fixture(scope="session")
def runtime(events):
    """One Genesis runtime (CPU) per test session; gs.init happens on its thread."""
    rt = Runtime("cpu", on_event=events).start(timeout=COLD_COMPILE_TIMEOUT)
    rt.call(_warm_up, timeout=COLD_COMPILE_TIMEOUT)
    yield rt
    rt.close()


@pytest.fixture(scope="session")
def gs_ready(runtime):
    """Genesis option classes need gs.init(); depend on this in pure-core tests."""
    return True
