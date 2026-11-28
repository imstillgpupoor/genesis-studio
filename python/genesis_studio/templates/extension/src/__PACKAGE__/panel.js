// __TITLE__ panel. `studio` API: call(op, args), command(name, args), getState(), subscribe(fn), select(id), log(text).
// Use the studio's CSS classes (gs-ext-pad, gs-kv, gs-table, gs-button) so the panel matches the editor's theme.

export function mount(el, studio) {
  el.innerHTML = `
    <div class="gs-ext-pad">
      <p data-greeting></p>
      <dl class="gs-kv"><dt>entities</dt><dd data-count>–</dd></dl>
      <button class="gs-button" data-drop>Drop marker</button>
    </div>`;

  async function refresh() {
    const s = await studio.call("summary");
    el.querySelector("[data-greeting]").textContent = s.greeting;
    el.querySelector("[data-count]").textContent = s.entities.length;
  }

  el.querySelector("[data-drop]").onclick = () => studio.call("drop_marker", { pos: [0.5, 0, 0.3] });
  refresh();
  return studio.subscribe((state, prev) => {
    if (state.stage !== prev.stage) refresh();
  });
}
