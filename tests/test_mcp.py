"""The MCP tool surface, driven against a real studio server (in-process) through the WebSocket bridge."""

import asyncio

import pytest
from aiohttp.test_utils import TestServer

from genesis_studio.mcp_bridge import StudioClient, StudioError, build_server
from genesis_studio.server.app import STARTUP_TASK, StudioSession, make_app

pytest.importorskip("mcp")


def test_mcp_tools_drive_the_studio(runtime):
    async def scenario():
        session = StudioSession(None, runtime=runtime)
        server = TestServer(make_app(session))
        await server.start_server()
        try:
            await asyncio.wait_for(server.app[STARTUP_TASK], 600)
            client = StudioClient(str(server.make_url("/ws")).replace("http", "ws"))
            mcp = build_server(client)
            tools = {t.name for t in await mcp.list_tools()}
            assert {"get_scene", "add_entity", "add_asset", "set_param", "move_entity", "step",
                    "get_entity_state", "export_python", "undo"} <= tools

            async def call(tool, **args):
                return await mcp.call_tool(tool, args)

            await call("add_entity", morph_type="morphs.Box",
                       params={"size": [0.06, 0.06, 0.06], "pos": [0.4, 0.0, 0.5]}, name="crate")
            await call("add_asset", path="xml/franka_emika_panda/panda.xml", name="franka")
            scene = await client.current_stage()
            assert [e["name"] for e in scene["stage"]["entities"]] == ["ground", "crate", "franka"]

            await call("move_entity", entity="crate", pos=[0.2, 0.3, 0.5], euler_deg=[0, 0, 45])
            await call("set_param", entity="crate", section="material", key="friction", value=0.9)
            await call("step", n=60)
            state = await client.request("entity_state", id=client.stage["stage"]["entities"][1]["id"])
            assert state[0]["pos"][2] < 0.1  # fell onto the ground
            assert abs(state[0]["pos"][1] - 0.3) < 0.02

            await call("simulate", action="stop")
            code = await client.request("export_python")
            assert "crate = scene.add_entity(gs.morphs.Box(" in code["code"] and "friction=0.9" in code["code"]

            await call("run_command", name="macro", args={"label": "two", "commands": [
                {"name": "add_entity", "args": {"morph": {"type": "morphs.Sphere", "params": {"radius": 0.03}}}},
                {"name": "add_entity", "args": {"morph": {"type": "morphs.Sphere", "params": {"radius": 0.03}}}},
            ]})
            assert [e["name"] for e in client.stage["stage"]["entities"]][-2:] == ["sphere", "sphere_1"]
            await call("undo")
            fields = await call("describe_option_type", type_key="materials.Rigid")
            assert fields  # rendered tool result
            await call("undo")
            with pytest.raises(StudioError):
                await client.node("nope")
            await client.close()
        finally:
            await server.close()

    asyncio.run(scenario())
