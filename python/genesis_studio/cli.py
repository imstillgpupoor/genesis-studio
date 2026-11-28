"""``gs-studio [PROJECT]``: open a project (or a new scene) in the browser."""

from __future__ import annotations

import argparse
import sys
import webbrowser

from aiohttp import web

from genesis_studio import __version__


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "mcp":
        return mcp_main(argv[1:])
    parser = argparse.ArgumentParser(
        prog="gs-studio",
        description="Genesis Studio: a scene editor for Genesis World.",
        epilog="Other commands: 'gs-studio mcp' runs an MCP server that lets agents drive a running studio.",
    )
    parser.add_argument("project", nargs="?", help="Project to open or create (a .gstudio directory)")
    parser.add_argument("-b", "--backend", default="cpu", choices=["cpu", "gpu", "cuda", "metal", "amdgpu", "vulkan"],
                        help="Genesis backend (default: cpu)")
    parser.add_argument("--host", default="127.0.0.1", help="Interface to listen on (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="Don't open a browser tab")
    parser.add_argument("--version", action="version", version=f"genesis-studio {__version__}")
    args = parser.parse_args(argv)

    from genesis_studio.server.app import StudioSession, make_app

    session = StudioSession(args.project, backend=args.backend)
    app = make_app(session)
    url = f"http://{'localhost' if args.host in ('127.0.0.1', '0.0.0.0') else args.host}:{args.port}"

    async def announce(_app):
        print(f"Genesis Studio {__version__} → {url}  (backend: {args.backend}; Ctrl+C to quit)", flush=True)
        if not args.no_browser:
            webbrowser.open(url)

    app.on_startup.append(announce)
    web.run_app(app, host=args.host, port=args.port, print=None)


def mcp_main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="gs-studio mcp", description="MCP server (stdio) for a running Genesis Studio.")
    parser.add_argument("--url", default="ws://127.0.0.1:8765/ws", help="Studio WebSocket URL")
    args = parser.parse_args(argv)
    try:
        from genesis_studio.mcp_bridge import main as run
    except ImportError as e:  # the mcp SDK is an optional extra
        raise SystemExit(f"{e}. Install it with: pip install 'genesis-studio[mcp]'") from e
    run(args.url)


if __name__ == "__main__":
    main()
