"""Attach mode: a script owns the scene and its loop; Studio rides its scene.step() calls."""

import asyncio
import json
import threading
import time

import pytest
from aiohttp import ClientSession

import genesis_studio


@pytest.fixture
def user_script(runtime):
    """Run a 'user script' on the Genesis thread: build a scene, attach, and step until told to stop."""
    stop = threading.Event()
    started = threading.Event()
    box: dict = {}

    def script():
        import genesis as gs

        scene = gs.Scene(show_viewer=False, sim_options=gs.options.SimOptions(dt=0.01))
        scene.add_entity(gs.morphs.Plane(), name="ground")
        cube = scene.add_entity(gs.morphs.Box(size=(0.05, 0.05, 0.05), pos=(0.3, 0.0, 0.025)), name="cube")
        scene.build()
        box["studio"] = genesis_studio.attach(scene, port=0, open_browser=False)
        box["scene"], box["cube"] = scene, cube
        started.set()
        while not stop.is_set():
            scene.step()
            time.sleep(0.002)
        box["studio"].close()
        box["final_pos"] = cube.get_pos().cpu().numpy().tolist()
        scene.step()  # still works after detaching
        scene.destroy()

    fut = runtime.submit(script)
    try:
        # The script runs on the shared Genesis thread: whatever happens, stop it, or every later test waits on it.
        if not started.wait(300):
            raise AssertionError(fut.exception(0) if fut.done() else "script did not start within 300 s")
        yield box
    finally:
        stop.set()
        fut.result(120)


def test_attach_serves_live_scene_and_applies_edits(user_script):
    url = user_script["studio"].url.replace("http", "ws") + "/ws"

    async def scenario():
        async with ClientSession() as http, http.ws_connect(url, max_msg_size=0) as ws:
            msgs, rid = [], 0

            async def request(op, **kw):
                nonlocal rid
                rid += 1
                await ws.send_str(json.dumps({"op": op, "rid": rid, **kw}))
                while True:
                    m = await asyncio.wait_for(ws.receive(), 30)
                    if m.type.name == "TEXT":
                        d = json.loads(m.data)
                        if d.get("type") == "reply" and d["rid"] == rid:
                            return d
                        msgs.append(d)

            await request("assets")  # drain hello messages
            stage = next(m for m in msgs if m["type"] == "stage")["stage"]
            assert [e["name"] for e in stage["entities"]] == ["ground", "cube"]
            assert stage["entities"][1]["morph"] == {
                "type": "morphs.Box", "params": {"pos": [0.3, 0.0, 0.025], "size": [0.05, 0.05, 0.05]}}
            status = next(m for m in msgs if m["type"] == "status")
            assert status["backend"] == "attached" and status["mode"] == "playing"

            cube_id = stage["entities"][1]["id"]
            r = await request("command", name="set_transform",
                              args={"id": cube_id, "pos": [0.0, 0.4, 0.025], "quat": [1, 0, 0, 0]})
            assert r["ok"], r
            # Structural edits are refused: the script owns the scene's construction.
            r = await request("command", name="set_param",
                              args={"target": f"{cube_id}/morph", "key": "size", "value": [0.1, 0.1, 0.1]})
            assert not r["ok"] and "Attach mode" in r["error"]

            assert (await request("control", action="pause"))["result"]["mode"] == "paused"
            s1 = (await request("entity_state", id="cube"))["result"][0]
            assert s1["pos"][1] == pytest.approx(0.4, abs=1e-3)

    asyncio.run(scenario())
    assert user_script["scene"].is_built


def test_detach_unhooks_from_scene(user_script):
    studio, scene = user_script["studio"], user_script["scene"]
    runtime = studio._runtime
    assert runtime._pre_step in scene._pre_step_callbacks
    studio.close()
    assert runtime._pre_step not in scene._pre_step_callbacks
    user_script["studio"] = type("Closed", (), {"close": lambda self: None})()  # fixture teardown closes again


def test_attach_can_start_paused(runtime):
    def script():
        import genesis as gs

        scene = gs.Scene(show_viewer=False)
        scene.add_entity(gs.morphs.Box(size=(0.05, 0.05, 0.05), pos=(0, 0, 0.5)), name="box")
        scene.build()
        studio = genesis_studio.attach(scene, port=0, open_browser=False, paused=True)
        try:
            for _ in range(5):
                scene.step()  # vetoed: the studio holds the script until Play
            held = scene.sim.cur_step_global
            studio._runtime.mode = "playing"
            for _ in range(5):
                scene.step()
            return held, scene.sim.cur_step_global
        finally:
            studio.close()
            scene.destroy()

    held, after = runtime.call(script)
    assert held == 0 and after == 5
