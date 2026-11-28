# Web panels

A panel is a plain ES module served by the studio. No bundler or framework is required:

```js
// panel.js
export function mount(el, studio) {
  el.innerHTML = `<div class="gs-ext-pad"><dl class="gs-kv"><dt>entities</dt><dd data-n>–</dd></dl></div>`;
  const refresh = async () => {
    const s = await studio.call("summary");
    el.querySelector("[data-n]").textContent = s.entities.length;
  };
  refresh();
  return studio.subscribe((state, prev) => state.stage !== prev.stage && refresh());   // cleanup
}
```

Files next to the panel script are served too, so a panel can `import "./chart.js"` or fetch `./data.json`. The full API is typed in `genesis_studio/sdk/web-api.d.ts`:

| `studio.` | |
|---|---|
| `call(op, args)` | One of your ops by short name, or any `"ext.id/op"` |
| `command(name, args)` | Any undoable command (core or `"ext.id.command"`) |
| `request(op, args)` | Raw protocol: `control`, `undo`, `export_python`, `describe`… |
| `getState()` / `subscribe(fn)` | `{stage, status, selection}`. `fn(state, previous)` |
| `select(id)`, `log(text)` | |

## Styling

Use the studio's classes so your panel follows the theme: `gs-ext-pad` (padding and stack), `gs-kv` (key/value list), `gs-table`, `gs-button`. Use the CSS variables for anything custom: `--text`, `--muted`, `--line`, `--accent`, `--panel`, `--mono`. The tokens are listed in the [design system](../design-system.md).
