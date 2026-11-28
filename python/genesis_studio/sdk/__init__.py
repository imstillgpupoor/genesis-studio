"""Genesis Studio extension SDK.

Everything importable from ``genesis_studio.sdk`` is the **stable** extension API (SemVer-guarded, with deprecations
announced at least two minor releases ahead). Names marked *provisional* in their docstring may still change.

An extension is a Python class registered under the ``genesis_studio.extensions`` entry-point group::

    # pyproject.toml
    [project.entry-points."genesis_studio.extensions"]
    acme_tools = "acme_tools:AcmeTools"

    # acme_tools/__init__.py
    from genesis_studio.sdk import Extension, Panel

    class AcmeTools(Extension):
        id = "acme.tools"
        name = "Acme tools"

        def activate(self, ctx):
            ctx.add_op("hello", lambda args: {"greeting": f"hi {args.get('who', 'there')}"})
            ctx.add_panel(Panel(id="main", title="Acme", script=Path(__file__).parent / "panel.js"))

Web panels are plain ES modules exporting ``mount(element, studio)``; see ``web-api.d.ts`` next to this file for the
``studio`` object they receive.
"""

from __future__ import annotations

from genesis_studio.core.commands import (
    AddEntity,
    Command,
    CommandError,
    Macro,
    RemoveEntity,
    RenameEntity,
    SetParam,
    SetTransform,
)
from genesis_studio.core.stage import EntityNode, OptionRef, Stage
from genesis_studio.sdk.extension import Action, Distribution, Extension, ExtensionContext, Panel

SDK_VERSION = "1.0"

__all__ = [
    "SDK_VERSION",
    "Action",
    "AddEntity",
    "Command",
    "CommandError",
    "Distribution",
    "EntityNode",
    "Extension",
    "ExtensionContext",
    "Macro",
    "OptionRef",
    "Panel",
    "RemoveEntity",
    "RenameEntity",
    "SetParam",
    "SetTransform",
    "Stage",
]
