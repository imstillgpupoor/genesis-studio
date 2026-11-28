"""``genesis_studio.attach(scene)``: open the studio on a scene your own script builds and steps.

    import genesis as gs
    import genesis_studio

    gs.init()
    scene = gs.Scene()
    ...
    scene.build()
    studio = genesis_studio.attach(scene)   # prints a URL; the browser shows the live scene
    for _ in range(100_000):
        scene.step()                        # Studio's edits and Pause apply here
    studio.close()

The studio server runs on a background thread. Everything that touches Genesis runs inside ``scene.step()``.
"""

from __future__ import annotations

import asyncio
import threading
import webbrowser
from dataclasses import dataclass
from typing import Self

from aiohttp import web


@dataclass
class StudioHandle:
    url: str
    _loop: asyncio.AbstractEventLoop
    _runner: web.AppRunner
    _thread: threading.Thread
    _runtime: object

    def close(self) -> None:
        """Stop the server and unhook from the scene. The script's scene keeps working."""
        self._runtime.close()
        fut = asyncio.run_coroutine_threadsafe(self._runner.cleanup(), self._loop)
        try:
            fut.result(timeout=10)
        finally:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=10)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def attach(scene, port: int = 8765, host: str = "127.0.0.1", open_browser: bool = True,
           project: str | None = None, paused: bool = False) -> StudioHandle:
    """Serve Genesis Studio for ``scene`` (already built). Returns once the server is listening.

    ``project`` is where "Save" writes the snapshot of the live scene (default: ``./attached.gstudio``).
    Pass ``port=0`` to pick a free port. ``paused=True`` holds the script's first ``scene.step()`` until you press
    Play (or Step) in the studio.
    """
    from genesis_studio.gsapi.attached import AttachedRuntime
    from genesis_studio.server.app import StudioSession, make_app

    if not getattr(scene, "is_built", False):
        raise RuntimeError("attach() needs a built scene: call scene.build() first")
    runtime = AttachedRuntime(scene).start()
    if paused:
        runtime.mode = "paused"
    session = StudioSession(project, runtime=runtime, stage=runtime.built.clone())
    app = make_app(session)
    loop = asyncio.new_event_loop()
    runner = web.AppRunner(app)
    ready = threading.Event()
    box: dict = {}

    def serve() -> None:
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(runner.setup())
            site = web.TCPSite(runner, host, port)
            loop.run_until_complete(site.start())
            box["port"] = site._server.sockets[0].getsockname()[1]
        except BaseException as e:  # noqa: BLE001
            box["error"] = e
            ready.set()
            return
        ready.set()
        loop.run_forever()

    thread = threading.Thread(target=serve, name="genesis-studio-server", daemon=True)
    thread.start()
    ready.wait(30)
    if "error" in box:
        runtime.close()
        raise box["error"]
    url = f"http://{'localhost' if host in ('127.0.0.1', '0.0.0.0') else host}:{box['port']}"
    print(f"Genesis Studio attached → {url}", flush=True)
    if open_browser:
        webbrowser.open(url)
    return StudioHandle(url, loop, runner, thread, runtime)
