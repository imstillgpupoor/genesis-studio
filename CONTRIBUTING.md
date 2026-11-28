# Contributing to Genesis Studio

Thanks for helping. Genesis Studio is Apache-2.0 and is meant to be a foundation many teams build on, so contributions to the core, the reference extensions and the docs are all welcome.

## Developer setup

```bash
uv venv -p 3.12 .venv
uv pip install torch      # Genesis needs PyTorch; pick the CPU/CUDA build you want
uv pip install -e ".[dev]"
(cd web && npm install && npm run build)
.venv/bin/python -m pytest          # Python: core, runtime, server, attach, MCP, extensions
.venv/bin/ruff check python tests examples
(cd web && npx tsc --noEmit)        # client type check
.venv/bin/mkdocs build              # docs (strict)
```

UI work: run `.venv/bin/gs-studio --no-browser --port 8765` and `npm run dev` in `web/` (Vite proxies the WebSocket), then open http://localhost:5173.

## Sign your commits (DCO)

We use the [Developer Certificate of Origin](https://developercertificate.org/) instead of a CLA. Add a sign-off to every commit:

```bash
git commit -s -m "Fix gizmo snapping in local space"
```

This adds `Signed-off-by: Your Name <you@example.com>`, certifying that you wrote the change or otherwise have the right to submit it under the project's license.

## What we look for

- **Tests that exercise real Genesis.** Runtime and server tests build actual scenes on the CPU backend. Bugs found in the browser get a regression test.
- **Genesis access only through `python/genesis_studio/gsapi/`.**
- **Stage edits only through commands**, so they are undoable and print as Python.
- **SDK changes.** Anything exported from `genesis_studio.sdk` or described in `sdk/web-api.d.ts` is stable API. Changing it needs an RFC (a short Markdown proposal in `rfcs/`) and a deprecation path.
- **UI** follows the [design system](docs/design-system.md). Change colours and sizes in `web/design/tokens/*.json` (then `npm run tokens`), use `--gs-*` variables, and never hard-code colours. The token build fails if a colour pair drops below its WCAG contrast threshold.

## Reporting bugs and security issues

Use the issue templates. For security problems, see [SECURITY.md](SECURITY.md). Please don't open public issues for those.

By participating you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
