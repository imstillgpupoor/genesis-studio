// Scene stats panel. A reference for extension panels: plain DOM, styled with the studio's CSS tokens.
// mount(element, studio) is called when the panel opens; return a cleanup function.

export function mount(el, studio) {
  el.innerHTML = `
    <div class="gs-ext-pad">
      <dl class="gs-kv" data-summary></dl>
      <table class="gs-table"><thead><tr><th>entity</th><th>links</th><th>dofs</th></tr></thead><tbody></tbody></table>
    </div>`;
  const summary = el.querySelector("[data-summary]");
  const tbody = el.querySelector("tbody");

  async function refresh() {
    let s;
    try {
      s = await studio.call("stats");
    } catch (e) {
      summary.textContent = String(e.message || e);
      return;
    }
    if (!s.built) {
      summary.textContent = "Scene is building…";
      return;
    }
    const rows = [["entities", s.entities], ["links", s.links], ["dofs", s.dofs], ["geoms", s.geoms],
      ["dt", `${s.dt} s`], ["envs", s.envs || 1]];
    summary.innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
    tbody.innerHTML = s.per_entity
      .map((e) => `<tr><td>${escapeHtml(e.name)}</td><td>${e.links}</td><td>${e.dofs}</td></tr>`)
      .join("");
  }

  refresh();
  const unsubscribe = studio.subscribe((state, prev) => {
    if (state.status?.generation !== prev.status?.generation) refresh();
  });
  return unsubscribe;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
}
