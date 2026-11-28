"""Extension SDK: reference extensions, the harness, templates, and distributions."""

import asyncio
import importlib
import sys

import pytest

from genesis_studio.ext.scatter import Scatter
from genesis_studio.ext.scene_stats import SceneStats
from genesis_studio.scaffold import names, render
from genesis_studio.sdk import Distribution, Extension, Panel
from genesis_studio.sdk.testing import ExtensionHarness, HarnessError


def run(coro):
    return asyncio.run(coro)


def test_reference_extensions_over_the_wire(runtime):
    async def scenario():
        async with ExtensionHarness(SceneStats(), Scatter(), runtime=runtime) as studio:
            ids = [m["id"] for m in studio.extension_manifests]
            assert ids == ["genesis.scene-stats", "genesis.scatter"]
            stats = await studio.call("genesis.scene-stats/stats")
            assert stats["built"] and stats["entities"] == 1

            await studio.call("genesis.scatter/scatter", count=3, seed=1)
            assert [e["name"] for e in studio.stage["entities"]] == ["ground", "box", "box_1", "box_2"]
            await studio.request("undo")  # the whole scatter is one undo step
            assert [e["name"] for e in studio.stage["entities"]] == ["ground"]

            # The command is also callable by name (panels, MCP).
            await studio.command("genesis.scatter.scatter", count=2, shape="sphere", seed=2)
            assert len(studio.stage["entities"]) == 3
            assert any("gs.morphs.Sphere(radius=0.02" in line for line in studio.logs)

            js = await studio.fetch("/ext/genesis.scene-stats/panel.js")
            assert "export function mount" in js
            with pytest.raises(HarnessError):
                await studio.fetch("/ext/genesis.scene-stats/..%2F__init__.py")
            with pytest.raises(HarnessError):
                await studio.call("genesis.scatter/nope")

    run(scenario())


def test_broken_extension_is_reported_not_fatal(runtime):
    class Broken(Extension):
        id = "broken.ext"

        def activate(self, ctx):
            raise RuntimeError("boom")

    class BadId(Extension):
        id = "Bad Id!"

    async def scenario():
        async with ExtensionHarness(Broken(), BadId(), SceneStats(), runtime=runtime) as studio:
            assert [m["id"] for m in studio.extension_manifests] == ["genesis.scene-stats"]
            assert any("broken.ext" in line and "boom" in line for line in studio.logs)

    run(scenario())


def test_extension_template_works_end_to_end(tmp_path, runtime):
    root = render("extension", "Acme Tools", tmp_path)
    assert (root / "src" / "acme_tools" / "panel.js").exists()
    assert 'acme_tools = "acme_tools:AcmeTools"' in (root / "pyproject.toml").read_text()
    sys.path.insert(0, str(root / "src"))
    try:
        mod = importlib.import_module("acme_tools")

        async def scenario():
            async with ExtensionHarness(mod.AcmeTools(), runtime=runtime) as studio:
                manifest = studio.extension_manifests[0]
                assert manifest["id"] == "acme.tools" and manifest["panels"][0]["url"] == "/ext/acme.tools/panel.js"
                assert (await studio.call("acme.tools/summary"))["entities"] == ["ground"]
                await studio.call("acme.tools/drop_marker", pos=[0.4, 0.0, 0.2])
                assert [e["name"] for e in studio.stage["entities"]] == ["ground", "marker"]
                assert "export function mount" in await studio.fetch("/ext/acme.tools/panel.js")

        run(scenario())
    finally:
        sys.path.remove(str(root / "src"))
        sys.modules.pop("acme_tools", None)
    with pytest.raises(FileExistsError):
        render("extension", "Acme Tools", tmp_path)


def test_distribution_template_and_branding(tmp_path, runtime):
    root = render("distribution", "Acme Sim", tmp_path)
    text = (root / "src" / "acme_sim" / "__init__.py").read_text()
    assert 'name="Acme Sim"' in text and "run(DISTRIBUTION)" in text
    assert 'acme-sim = "acme_sim:main"' in (root / "pyproject.toml").read_text()

    dist = Distribution(name="Acme Sim", accent="#d9642b", logo=root / "src" / "acme_sim" / "logo.svg")

    async def scenario():
        from aiohttp.test_utils import TestClient, TestServer

        from genesis_studio.server.app import STARTUP_TASK, StudioSession, make_app

        session = StudioSession(None, runtime=runtime, distribution=dist)
        async with TestClient(TestServer(make_app(session))) as http:
            await asyncio.wait_for(http.app[STARTUP_TASK], 600)
            assert session.branding()["name"] == "Acme Sim"
            resp = await http.get("/branding/logo")
            assert resp.status == 200 and "<svg" in await resp.text()

    run(scenario())


def test_names_and_panel_validation(tmp_path):
    assert names("my cool-ext", "extension")["__EXT_ID__"] == "my.cool.ext"
    assert names("3d tools", "extension")["__PACKAGE__"] == "_3d_tools"

    class NoScript(Extension):
        id = "x.y"

        def activate(self, ctx):
            ctx.add_panel(Panel(id="p", title="P", script=tmp_path / "missing.js"))

    from genesis_studio.sdk.extension import ExtensionContext

    with pytest.raises(FileNotFoundError):
        NoScript().activate(ExtensionContext(NoScript(), session=None))
