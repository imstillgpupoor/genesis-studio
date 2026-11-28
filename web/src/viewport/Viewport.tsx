import { useEffect, useRef, useState } from "react";
import { net } from "../net";
import { actions, useStudio } from "../store";
import type { GeometryHeader } from "../types";
import { ViewportEngine } from "./engine";

const POSE_TAG = 2;

export let engine: ViewportEngine | null = null;

export function Viewport() {
  const host = useRef<HTMLDivElement>(null);
  const status = useStudio((s) => s.status);
  const simTime = useStudio((s) => s.simTime);
  const selection = useStudio((s) => s.selection);
  const gizmoMode = useStudio((s) => s.gizmoMode);
  const gizmoSpace = useStudio((s) => s.gizmoSpace);
  const [fps, setFps] = useState(0);

  useEffect(() => {
    const e = new ViewportEngine(host.current!, {
      onPick: (nodeId, link) => useStudio.getState().select(nodeId, link),
      onPreviewTransform: (id, pos, quat) => void net.request("preview_transform", { id, pos, quat }).catch(() => {}),
      onCommitTransform: (id, pos, quat) => void actions.setTransform(id, pos, quat),
    });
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
    const clock = setInterval(() => {
      if (useStudio.getState().simTime !== e.simTime) useStudio.setState({ simTime: e.simTime });
    }, 100);
    return () => {
      clearInterval(timer);
      clearInterval(clock);
      unsub();
      net.onBinary = () => {};
      e.dispose();
      engine = null;
    };
  }, []);

  useEffect(() => engine?.setSelection(selection), [selection]);
  useEffect(() => engine?.setGizmoMode(gizmoMode, gizmoSpace), [gizmoMode, gizmoSpace]);

  return (
    <div className="viewport" ref={host}>
      <div className="hud">
        {status ? `${status.mode} · t=${simTime.toFixed(2)}s · ${fps} frames/s` : "connecting…"}
      </div>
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
