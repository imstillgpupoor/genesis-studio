"""``gs-studio``: open a project (or a new scene) in the browser, plus the mcp / new-extension / new-distribution tools."""

from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING

from aiohttp import web

from genesis_studio import __version__

if TYPE_CHECKING:
    from genesis_studio.sdk import Distribution

SUBCOMMANDS = {
    "mcp": "MCP server (stdio) so agents can drive a running studio",
    "new-extension": "create an extension project from the template",
    "new-distribution": "create a branded distribution project from the template",
}


def main(argv: list[str] | None = None) -> None:
    run(None, argv)


def run(distribution: Distribution | None, argv: list[str] | None = None) -> None:
    """Start the studio. Distributions call this with their branding: ``run(DISTRIBUTION)``."""
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in SUBCOMMANDS:
        return {"mcp": mcp_main, "new-extension": scaffold_main, "new-distribution": scaffold_main}[argv[0]](argv)

    prog = Path(sys.argv[0]).name if distribution else "gs-studio"
    title = distribution.name if distribution else "Genesis Studio"
    parser = argparse.ArgumentParser(
        prog=prog,
        description=f"{title}: a scene editor for Genesis World.",
        epilog="Other commands: " + "; ".join(f"'{prog} {k}' {v}" for k, v in SUBCOMMANDS.items()),
    )
    parser.add_argument("project", nargs="?", help="Project to open or create (a .gstudio directory)")
    parser.add_argument("-b", "--backend", default="cpu", choices=["cpu", "gpu", "cuda", "metal", "amdgpu", "vulkan"],
                        help="Genesis backend (default: cpu)")
    parser.add_argument("--host", default="127.0.0.1", help="Interface to listen on (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="Don't open a browser tab")
    parser.add_argument("--no-extensions", action="store_true", help="Don't load installed extensions")
    parser.add_argument("--version", action="version", version=f"genesis-studio {__version__}")
    args = parser.parse_args(argv)

    from genesis_studio.sdk.extension import discover
    from genesis_studio.server.app import StudioSession, make_app

    project = args.project or (str(distribution.default_project) if distribution and distribution.default_project
                               else None)
    extensions = [] if args.no_extensions else discover(distribution.extensions if distribution else None)
    session = StudioSession(project, backend=args.backend, extensions=extensions, distribution=distribution)
    app = make_app(session)
    url = f"http://{'localhost' if args.host in ('127.0.0.1', '0.0.0.0') else args.host}:{args.port}"

    async def announce(_app):
        loaded = ", ".join(session.extensions) or "none"
        print(f"{title} {__version__} → {url}  (backend: {args.backend}; extensions: {loaded}; Ctrl+C to quit)",
              flush=True)
        if not args.no_browser:
            webbrowser.open(url)

    app.on_startup.append(announce)
    web.run_app(app, host=args.host, port=args.port, print=None)


def mcp_main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="gs-studio mcp", description=SUBCOMMANDS["mcp"])
    parser.add_argument("--url", default="ws://127.0.0.1:8765/ws", help="Studio WebSocket URL")
    args = parser.parse_args(argv[1:])
    try:
        from genesis_studio.mcp_bridge import main as serve
    except ImportError as e:  # the mcp SDK is an optional extra
        raise SystemExit(f"{e}. Install it with: pip install 'genesis-studio[mcp]'") from e
    serve(args.url)


def scaffold_main(argv: list[str]) -> None:
    kind = argv[0].removeprefix("new-")
    parser = argparse.ArgumentParser(prog=f"gs-studio {argv[0]}", description=SUBCOMMANDS[argv[0]])
    parser.add_argument("name", help=f"Name of the {kind}, e.g. 'acme tools'")
    parser.add_argument("--dir", default=".", help="Where to create it (default: current directory)")
    args = parser.parse_args(argv[1:])
    from genesis_studio.scaffold import render

    root = render(kind, args.name, Path(args.dir))
    print(f"Created {root}")
    if kind == "extension":
        print(f"Next: pip install -e '{root}[dev]' && gs-studio   (tests: pytest {root})")
    else:
        print(f"Next: pip install -e '{root}' && {root.name}")


if __name__ == "__main__":
    main()
