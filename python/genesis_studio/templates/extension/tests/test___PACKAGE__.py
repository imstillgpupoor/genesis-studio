"""Runs the extension against a headless Genesis Studio (Genesis CPU backend)."""

import asyncio

from __PACKAGE__ import __CLASS__

from genesis_studio.sdk.testing import ExtensionHarness


def test_ops_commands_and_panel():
    async def scenario():
        async with ExtensionHarness(__CLASS__()) as studio:
            summary = await studio.call("__EXT_ID__/summary")
            assert summary["entities"] == ["ground"]
            await studio.call("__EXT_ID__/drop_marker", pos=[0.4, 0.0, 0.2])
            assert [e["name"] for e in studio.stage["entities"]] == ["ground", "marker"]
            await studio.request("undo")
            assert [e["name"] for e in studio.stage["entities"]] == ["ground"]
            assert "export function mount" in await studio.fetch("/ext/__EXT_ID__/panel.js")

    asyncio.run(scenario())
