# Architecture

```
browser (React + three.js + dockview)                         agents (MCP)
        │  WebSocket: JSON ops / replies / pushes                  │ stdio
        │  binary pose frames (28 B per link)              gs-studio mcp ── same WebSocket
        │  HTTP: quantized mesh blob (gzip, cached)                │
┌───────┴──────────────────────────────── studio server (aiohttp, asyncio thread) ───────┐
│ StudioSession: ordered per-client send queues · extension host · branding               │
│ CommandBus: do / undo / to_python, validated by instantiating Genesis options           │
│ Stage document: type keys + explicitly-set params only                                   │
└──────────────┬───────────────────────────────────────────────────────────────────────────┘
               │ futures
┌──────────────┴─────────────── runtime (one thread owns Genesis) ──────────────────────────┐
│ Runtime: build via gs.InteractiveScene (rebuild in place), live setters, play/stop snapshots│
│ AttachedRuntime: same API, but runs inside a user script's scene.step() (pre-step callback) │
│ gsapi/geometry: per-link meshes in link frames, deduplicated and quantized                 │
└─────────────────────────────────────────────────────────────────────────────────────────────┘
```

## Principles in code

- **Every click is a line of Python.** Each `Command` has `to_python()`. The console shows it, and `codegen.export_script` turns the stage into a standalone script.
- **The stage stores only what you set.** Genesis validators fill in derived fields (a Box's `lower`/`upper`, `quat` from `euler`). Storing those would freeze them, so the stage never does. Attach mode reduces snapshots to their minimal parameters for the same reason.
- **One thread owns Genesis.** All Genesis calls go through `Runtime.submit`. The server never touches Genesis directly.
- **Live where possible, rebuild where needed.** `diff_stages` decides: pose and friction changes call setters, and anything else rebuilds in place through `gs.InteractiveScene`. Rebuilds always pass fresh scene options, because the resolved ones carry sizes Genesis derived for the old scene (see the Phase 0 findings).
- **Only `gsapi/` imports Genesis internals**, so upstream API changes land in one place.

## Wire protocol

- Client → server: `{"op", "rid", ...}`. Every op gets `{"type": "reply", "rid", "ok", "result" | "error"}`.
- Server pushes: `hello` (version, logs, branding, extension manifests), `stage`, `status`, `geometry` (header and blob URL), `log`, `error`.
- Binary pose frame: `u32 tag=2, u32 generation, u32 step, f32 t`, then `n_links × (pos xyz, quat wxyz)` as float32. Frames from an older generation are dropped by the client.
- JSON is strict (`inf`/`nan` become strings), because browsers reject Python's `Infinity`.

## Rendering

The interactive viewport renders on the client. Meshes are uploaded once and poses are streamed, so it stays smooth over SSH. Server-rendered views (Nyx, Luisa, batched) are on the roadmap. On macOS only the rasterizer exists (see the Phase 0 findings).
