"""Test an extension against a real, headless Genesis Studio.

    async with ExtensionHarness(MyExtension()) as studio:
        await studio.call("my.ext/op", x=1)
        studio.stage["entities"]
        await studio.request("undo")
        await studio.fetch("/ext/my.ext/panel.js")

The harness runs Genesis on the CPU backend. Genesis initializes once per process, so the runtime is shared by every
harness in a test session.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Self

from aiohttp.test_utils import TestClient, TestServer

from genesis_studio.core.stage import Stage
from genesis_studio.gsapi.runtime import Runtime
from genesis_studio.sdk.extension import Extension

_shared_runtime: Runtime | None = None


def shared_runtime() -> Runtime:
    global _shared_runtime
    if _shared_runtime is None:
        _shared_runtime = Runtime("cpu").start()
    return _shared_runtime


class HarnessError(Exception):
    pass


class ExtensionHarness:
    def __init__(self, *extensions: Extension, stage: Stage | None = None, runtime: Runtime | None = None):
        self.extensions = list(extensions)
        self._stage = stage
        self._runtime = runtime
        self.stage: dict[str, Any] = {}
        self.status: dict[str, Any] = {}
        self.extension_manifests: list[dict[str, Any]] = []
        self.logs: list[str] = []
        self._rid = 0

    async def __aenter__(self) -> Self:
        from genesis_studio.server.app import STARTUP_TASK, StudioSession, make_app

        self.session = StudioSession(None, runtime=self._runtime or shared_runtime(), stage=self._stage,
                                     extensions=self.extensions)
        self._client = TestClient(TestServer(make_app(self.session)))
        await self._client.start_server()
        await asyncio.wait_for(self._client.app[STARTUP_TASK], 600)
        self._ws = await self._client.ws_connect("/ws")
        await self.request("assets")  # drains the hello messages into self.stage etc.
        return self

    async def __aexit__(self, *exc) -> None:
        await self._ws.close()
        await self._client.close()

    def _absorb(self, data: dict[str, Any]) -> None:
        kind = data.get("type")
        if kind == "stage":
            self.stage = data["stage"]
        elif kind == "status":
            self.status = data
        elif kind == "hello":
            self.extension_manifests = data.get("extensions", [])
            self.logs += data.get("logs", [])
        elif kind == "log":
            self.logs.append(data["line"])
        elif kind == "error":
            self.logs.append(f"# ERROR: {data['message']}")

    async def request(self, op: str, **kwargs) -> Any:
        """Send one protocol op (``command``, ``undo``, ``control``, ``<ext id>/<op>`` …) and return its result."""
        self._rid += 1
        rid = self._rid
        await self._ws.send_str(json.dumps({"op": op, "rid": rid, **kwargs}))
        while True:
            msg = await asyncio.wait_for(self._ws.receive(), 300)
            if msg.type.name != "TEXT":
                continue
            data = json.loads(msg.data)
            if data.get("type") == "reply" and data.get("rid") == rid:
                if not data["ok"]:
                    raise HarnessError(data["error"])
                return data["result"]
            self._absorb(data)

    async def call(self, op: str, **args) -> Any:
        """Call an extension op, e.g. ``call("acme.tools/hello", who="you")``."""
        return await self.request(op, args=args)

    async def command(self, name: str, **args) -> Any:
        return await self.request("command", name=name, args=args)

    async def fetch(self, path: str) -> str:
        resp = await self._client.get(path)
        if resp.status != 200:
            raise HarnessError(f"GET {path} -> {resp.status}")
        return await resp.text()
