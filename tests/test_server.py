"""End-to-end over a real WebSocket: client ops -> command bus -> runtime -> broadcasts."""

import asyncio
import json
import struct

from aiohttp.test_utils import TestClient, TestServer

from genesis_studio.server.app import STARTUP_TASK, StudioSession, make_app

BOX = {"type": "morphs.Box", "params": {"size": [0.05, 0.05, 0.05], "pos": [0.4, 0.0, 0.025]}}


def strict_loads(text):
    """Parse like a browser's JSON.parse: NaN / Infinity are errors."""

    def reject(name):
        raise ValueError(f"non-standard JSON constant {name}")

    return json.loads(text, parse_constant=reject)


class Client:
    def __init__(self, ws):
        self.ws, self.rid, self.inbox = ws, 0, []

    async def request(self, op, **kw):
        self.rid += 1
        await self.ws.send_str(json.dumps({"op": op, "rid": self.rid, **kw}))
        while True:
            msg = await asyncio.wait_for(self.ws.receive(), 120)
            if msg.type.name == "TEXT":
                data = strict_loads(msg.data)
                if data.get("type") == "reply" and data["rid"] == self.rid:
                    return data
                self.inbox.append(data)
            else:
                self.inbox.append(msg.data)

    def last(self, kind):
        return next(m for m in reversed(self.inbox) if isinstance(m, dict) and m.get("type") == kind)


def run(coro):
    return asyncio.run(coro)


def test_websocket_roundtrip(runtime, tmp_path):
    async def scenario():
        session = StudioSession(None, runtime=runtime)
        server = TestServer(make_app(session))
        async with TestClient(server) as http:
            await asyncio.wait_for(http.app[STARTUP_TASK], 600)
            ws = await http.ws_connect("/ws")
            c = Client(ws)

            # hello, stage, status, geometry header + blob
            first = [strict_loads((await ws.receive()).data) for _ in range(4)]
            assert [m["type"] for m in first] == ["hello", "stage", "status", "geometry"]
            geom = first[3]
            resp = await http.get(geom["url"], headers={"Accept-Encoding": "gzip"})
            assert resp.status == 200 and resp.headers.get("Content-Encoding") == "gzip"
            assert len(await resp.read()) == geom["bytes"]
            assert (await http.get("/geometry/999.bin")).status == 404

            r = await c.request("command", name="add_entity", args={"morph": BOX, "name": "box"})
            assert r["ok"] and r["result"]["rebuilt"]
            assert [e["name"] for e in c.last("stage")["stage"]["entities"]] == ["ground", "box"]
            assert c.last("log")["line"].startswith("box = scene.add_entity(gs.morphs.Box(")

            bad = await c.request("command", name="set_param",
                                  args={"target": "nope/morph", "key": "pos", "value": [0, 0, 0]})
            assert not bad["ok"]

            box_id = c.last("stage")["stage"]["entities"][-1]["id"]
            r = await c.request("command", name="set_transform",
                                args={"id": box_id, "pos": [0, 0.3, 0.2], "quat": [1, 0, 0, 0]})
            assert r["ok"] and not r["result"]["rebuilt"]

            assert (await c.request("control", action="play"))["result"]["mode"] == "playing"
            assert (await c.request("control", action="stop"))["result"]["mode"] == "edit"

            r = await c.request("undo")
            assert r["ok"] and r["result"]["label"] == "Move box"
            assert c.last("stage")["history"]["canRedo"]

            code = (await c.request("export_python"))["result"]["code"]
            assert "box = scene.add_entity(gs.morphs.Box(size=(0.05, 0.05, 0.05), pos=(0.4, 0.0, 0.025)), name='box')" in code

            saved = await c.request("save", path=str(tmp_path / "t.gstudio"))
            assert saved["ok"] and (tmp_path / "t.gstudio" / "stage.json").exists()
            assert c.last("stage")["dirty"] is False

            d = await c.request("describe", type="morphs.Box")
            assert "size" in d["result"]["schema"]["properties"]
            # URDF/MJCF schemas carry inf defaults; they must still be browser-parsable.
            for t in ("morphs.URDF", "morphs.MJCF", "morphs.Mesh"):
                assert (await c.request("describe", type=t))["ok"]
            assets = (await c.request("assets"))["result"]["files"]
            assert "xml/franka_emika_panda/panda.xml" in assets

            # pose frames arrive as binary tag-2 messages
            frames = [m for m in c.inbox if isinstance(m, bytes) and struct.unpack("<I", m[:4])[0] == 2]
            assert frames
            await ws.close()

    run(scenario())
