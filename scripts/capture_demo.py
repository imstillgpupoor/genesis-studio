"""Capture the README media: an animated GIF of the TIAGo Dual demo in the studio, plus stills in both themes.

    pip install playwright        # drives your installed Google Chrome; no browser download
    python scripts/capture_demo.py

Starts examples/tiago_dual_demo.py paused, opens the studio in headless Chrome, and steps the simulation exactly
`--frame-dt` seconds per frame, so the GIF plays in real time regardless of how fast the machine renders.
"""

from __future__ import annotations

import argparse
import io
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "media"

STEP_JS = """
async ([target]) => {
  if (!window.__cap) {
    const ws = new WebSocket(`ws://${location.host}/ws`);
    await new Promise(r => ws.onopen = r);
    let rid = 1000; const pending = new Map();
    ws.onmessage = ev => { if (typeof ev.data === 'string') { const m = JSON.parse(ev.data);
      if (m.type === 'reply' && pending.has(m.rid)) { pending.get(m.rid)(m); pending.delete(m.rid); } } };
    const req = (op, extra) => new Promise(res => { const id = ++rid; pending.set(id, res);
      ws.send(JSON.stringify({op, rid: id, ...extra})); });
    const simT = () => { const t = document.querySelector('.clock-digits').textContent.split(':'); return +t[0] * 60 + +t[1]; };
    window.__cap = { req, simT };
  }
  const { req, simT } = window.__cap;
  const steps = Math.round((target - simT()) / 0.01);
  if (steps > 0) await req('control', {action: 'step', steps});
  for (let i = 0; i < 600 && Math.abs(simT() - target) > 0.006; i++) await new Promise(r => setTimeout(r, 10));
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));  // let the pose frame paint
  return simT();
}
"""


def wait_for(url: str, timeout: float = 180) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except OSError:
            time.sleep(0.5)
    raise TimeoutError(f"{url} did not come up")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--seconds", type=float, default=13.0)
    ap.add_argument("--frame-dt", type=float, default=0.1)
    ap.add_argument("--width", type=int, default=960, help="GIF width in pixels")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    demo = subprocess.Popen([sys.executable, str(ROOT / "examples" / "tiago_dual_demo.py"), "--paused", "--no-browser",
                             "--port", str(args.port)], cwd=ROOT)
    url = f"http://127.0.0.1:{args.port}/"
    try:
        wait_for(url)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True, args=["--use-angle=swiftshader"])
            page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            page.goto(url)
            page.wait_for_selector(".tree .entity", timeout=180_000)
            page.wait_for_function("!document.querySelector('.overlay')", timeout=180_000)
            page.wait_for_timeout(1500)
            page.click(".row.scene")           # nothing selected: no gizmo in the shot
            page.mouse.move(700, 450)
            page.keyboard.press("0")             # three-quarter view, framed on the scene
            page.wait_for_timeout(800)

            def shot() -> Image.Image:
                return Image.open(io.BytesIO(page.screenshot(type="png"))).convert("RGB")

            frames = []
            n = round(args.seconds / args.frame_dt)
            for i in range(n + 1):
                page.evaluate(STEP_JS, [round(i * args.frame_dt, 3)])
                frames.append(shot())
                if i % 20 == 0:
                    print(f"frame {i}/{n}", flush=True)

            # Stills for the README: mid-reach in Cyanotype, and in Vellum.
            stills = {"studio-cyanotype.png": 6.5, "studio-vellum.png": 6.5}
            page.evaluate(STEP_JS, [args.seconds])  # finish the loop; the demo resets itself at 13 s
            for name, t in stills.items():
                if "vellum" in name:
                    page.click("button[title^='Theme']")
                    page.wait_for_timeout(400)
                page.evaluate(STEP_JS, [round(args.seconds + t, 3)])
                shot().save(OUT / name, optimize=True)
            browser.close()
    finally:
        demo.terminate()
        demo.wait(10)

    h = round(frames[0].height * args.width / frames[0].width)
    small = [f.resize((args.width, h), Image.LANCZOS) for f in frames]
    # One 256-colour palette sampled across the whole clip (a single frame's palette drops colours that appear
    # later), no dithering (dither noise shimmers frame to frame and bloats the file).
    samples = small[:: max(1, len(small) // 8)]
    atlas = Image.new("RGB", (args.width, h * len(samples)))
    for k, f in enumerate(samples):
        atlas.paste(f, (0, k * h))
    palette = atlas.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    gif = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in small]
    gif[0].save(OUT / "tiago-dual-demo.gif", save_all=True, append_images=gif[1:],
                duration=int(args.frame_dt * 1000), loop=0, optimize=True, disposal=1)
    size = (OUT / "tiago-dual-demo.gif").stat().st_size
    print(f"wrote {OUT / 'tiago-dual-demo.gif'} ({len(gif)} frames, {size / 1e6:.1f} MB) and stills")


if __name__ == "__main__":
    main()
