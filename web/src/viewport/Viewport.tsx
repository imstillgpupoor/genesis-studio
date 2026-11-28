import { useEffect, useRef, useState } from "react";
import { net } from "../net";
import { actions, useStudio } from "../store";
import type { GeometryHeader } from "../types";
import { themes, type ThemeColors } from "../design/tokens";
import { ViewportEngine } from "./engine";

const POSE_TAG = 2;

export let engine: ViewportEngine | null = null;

function withAccent(theme: ThemeColors, accent: string | null): ThemeColors {
  return accent ? ({ ...theme, "accent.base": accent } as ThemeColors) : theme;
}

export function Viewport() {
  const host = useRef<HTMLDivElement>(null);
  const status = useStudio((s) => s.status);
  const selection = useStudio((s) => s.selection);
  const gizmoMode = useStudio((s) => s.gizmoMode);
  const gizmoSpace = useStudio((s) => s.gizmoSpace);
  const [fps, setFps] = useState(0);
  const theme = useStudio((s) => s.theme);
  const [scale, setScale] = useState<{ px: number; label: string } | null>(null);

  useEffect(() => {
    const e = new ViewportEngine(host.current!, {
      onPick: (nodeId, link) => useStudio.getState().select(nodeId, link),
      onPreviewTransform: (id, pos, quat) => void net.request("preview_transform", { id, pos, quat }).catch(() => {}),
      onCommitTransform: (id, pos, quat) => void actions.setTransform(id, pos, quat),
    }, withAccent(themes[useStudio.getState().theme], useStudio.getState().branding?.accent ?? null));
    engine = e;
    // Geometry arrives as a header over the socket; the quantized mesh blob is fetched over HTTP (gzip, cached).
    let wanted = -1;
    const load = (header: GeometryHeader | null) => {
      if (!header) return;
      wanted = header.generation;
      fetch(header.url)
        .then((r) => {
          if (!r.ok) throw new Error(`${header.url}: ${r.status}`);
          return r.arrayBuffer();
        })
        .then((buf) => {
          if (header.generation !== wanted) return; // a newer rebuild superseded this one
          e.setGeometry(header, buf);
          e.setSelection(useStudio.getState().selection);
        })
        .catch((err) => useStudio.getState().log(`geometry: ${err.message}`, "error"));
    };
    load(useStudio.getState().geometry);
    const unsub = useStudio.subscribe((s, prev) => {
      if (s.geometry !== prev.geometry) load(s.geometry);
    });
    net.onBinary = (buf) => {
      if (new DataView(buf).getUint32(0, true) === POSE_TAG) e.applyPoses(buf);
    };
    const timer = setInterval(() => {
      setFps(e.framesReceived);
      e.framesReceived = 0;
    }, 1000);
    // Scale bar: the largest 1-2-5 length that fits in ~120 px at the orbit target's depth.
    const scaler = setInterval(() => {
      const mpp = e.metresPerPixel;
      if (!mpp) return;
      const target = mpp * 120;
      const p = 10 ** Math.floor(Math.log10(target));
      const nice = [5, 2, 1].map((k) => k * p).find((v) => v <= target) ?? p;
      const label = nice >= 1 ? `${nice} m` : nice >= 0.01 ? `${Math.round(nice * 100)} cm` : `${Math.round(nice * 1000)} mm`;
      setScale((s) => (s && s.label === label && Math.abs(s.px - nice / mpp) < 0.5 ? s : { px: nice / mpp, label }));
    }, 200);
    // Real-time factor: simulated time advanced per wall second, measured over a sliding ~1 s window.
    const samples: [number, number][] = [];
    const clock = setInterval(() => {
      const now = performance.now();
      samples.push([now, e.simTime]);
      while (samples.length > 1 && now - samples[0][0] > 1200) samples.shift();
      const [w0, s0] = samples[0];
      const playing = useStudio.getState().status?.mode === "playing";
      const rtf = playing && now - w0 > 500 ? (e.simTime - s0) / ((now - w0) / 1000) : null;
      const st = useStudio.getState();
      if (st.simTime !== e.simTime || st.realtimeFactor !== rtf) useStudio.setState({ simTime: e.simTime, realtimeFactor: rtf });
    }, 100);
    return () => {
      clearInterval(timer);
      clearInterval(scaler);
      clearInterval(clock);
      unsub();
      net.onBinary = () => {};
      e.dispose();
      engine = null;
    };
  }, []);

  useEffect(() => engine?.setSelection(selection), [selection]);
  const brandAccent = useStudio((s) => s.branding?.accent ?? null);
  // A distribution's accent replaces sodium in the 3D scene too (selection outline and wash).
  useEffect(() => engine?.setTheme(withAccent(themes[theme], brandAccent)), [theme, brandAccent]);
  useEffect(() => engine?.setGizmoMode(gizmoMode, gizmoSpace), [gizmoMode, gizmoSpace]);

  return (
    <div className="viewport" ref={host}>
      <div className="hud hud-caption">
        <span>perspective</span><span>z-up · metres</span>{status?.mode === "playing" && <span>stream {fps} hz</span>}
      </div>
      {scale && (
        <div className="hud hud-scale" aria-label={`Scale: ${scale.label}`}>
          <div className="scale-bar" style={{ width: `${scale.px}px` }} />
          <span>{scale.label}</span>
        </div>
      )}
      <div className="hud hud-axes"><i className="ax x">x</i><i className="ax y">y</i><i className="ax z">z</i></div>
      {status?.building && (
        <div className="overlay">
          <div className="spinner" />
          <div>Building scene…</div>
          <small>The first build on a machine compiles kernels and can take a minute.</small>
        </div>
      )}
    </div>
  );
}
