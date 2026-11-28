// Imperative three.js viewport: per-link meshes (link-local), streamed poses, picking, and the transform gizmo.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { TransformControls } from "three/addons/controls/TransformControls.js";
import type { GeometryHeader, LinkInfo } from "../types";

const PALETTE = [0xc6ccd8, 0x5aa9ff, 0xffb35a, 0x7bd88f, 0xe07a7a, 0xb48ead, 0x5fd3c8, 0xe5c07b];
const SELECT_EMISSIVE = 0x1f5aa6;

export interface EngineCallbacks {
  onPick: (nodeId: string | null, linkIdx: number | null) => void;
  onPreviewTransform: (nodeId: string, pos: number[], quatWxyz: number[]) => void;
  onCommitTransform: (nodeId: string, pos: number[], quatWxyz: number[]) => void;
}

export class ViewportEngine {
  readonly renderer: THREE.WebGLRenderer;
  readonly scene = new THREE.Scene();
  readonly camera = new THREE.PerspectiveCamera(40, 1, 0.01, 200);
  private orbit: OrbitControls;
  private gizmo: TransformControls;
  private proxy = new THREE.Object3D(); // the gizmo moves this; the entity follows via the server
  private links: (THREE.Group | undefined)[] = [];
  private baseLinkOf = new Map<string, number>();
  private pickable: THREE.Object3D[] = [];
  private generation = -1;
  private selectedNode: string | null = null;
  private dragging = false;
  private lastPreview = 0;
  private raf = 0;
  private ro: ResizeObserver;
  framesReceived = 0;
  simTime = 0;

  constructor(private host: HTMLElement, private cb: EngineCallbacks) {
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    host.appendChild(this.renderer.domElement);

    this.scene.background = new THREE.Color(0x0e1014);
    this.camera.up.set(0, 0, 1); // Genesis is Z-up
    this.camera.position.set(2.4, 1.6, 1.6);
    this.orbit = new OrbitControls(this.camera, this.renderer.domElement);
    this.orbit.target.set(0.3, 0, 0.35);
    this.orbit.enableDamping = true;
    this.orbit.dampingFactor = 0.15;

    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x2a2d36, 1.25));
    const sun = new THREE.DirectionalLight(0xffffff, 1.5);
    sun.position.set(3, 2, 5);
    this.scene.add(sun);
    const grid = new THREE.GridHelper(10, 100, 0x3a4152, 0x23272f);
    grid.rotation.x = Math.PI / 2;
    grid.position.z = 0.0005;
    this.scene.add(grid);
    this.scene.add(new THREE.AxesHelper(0.25));

    this.scene.add(this.proxy);
    this.gizmo = new TransformControls(this.camera, this.renderer.domElement);
    this.gizmo.setSize(0.8);
    this.scene.add(this.gizmo.getHelper());
    this.gizmo.addEventListener("dragging-changed", (e) => {
      this.dragging = (e as unknown as { value: boolean }).value;
      this.orbit.enabled = !this.dragging;
      if (!this.dragging && this.selectedNode) {
        const [p, q] = this.proxyPose();
        this.cb.onCommitTransform(this.selectedNode, p, q);
      }
    });
    this.gizmo.addEventListener("objectChange", () => {
      if (!this.dragging || !this.selectedNode) return;
      const now = performance.now();
      if (now - this.lastPreview < 33) return; // ~30 Hz preview while dragging
      this.lastPreview = now;
      const [p, q] = this.proxyPose();
      this.cb.onPreviewTransform(this.selectedNode, p, q);
    });

    this.installPicking();
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(host);
    this.resize();
    const loop = () => {
      this.raf = requestAnimationFrame(loop);
      this.orbit.update();
      this.renderer.render(this.scene, this.camera);
    };
    loop();
  }

  dispose() {
    cancelAnimationFrame(this.raf);
    this.ro.disconnect();
    this.gizmo.dispose();
    this.orbit.dispose();
    this.clearGeometry();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }

  private resize() {
    const r = this.host.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return;
    this.renderer.setSize(r.width, r.height, false);
    this.camera.aspect = r.width / r.height;
    this.camera.updateProjectionMatrix();
  }

  // ---------------------------------------------------------------- geometry & poses
  private sharedGeometries: THREE.BufferGeometry[] = [];

  private clearGeometry() {
    for (const g of this.links) {
      if (!g) continue;
      g.traverse((o) => {
        if (o instanceof THREE.Mesh) (o.material as THREE.Material).dispose();
      });
      this.scene.remove(g);
    }
    for (const geo of this.sharedGeometries) geo.dispose();
    this.sharedGeometries = [];
    this.links = [];
    this.pickable = [];
    this.baseLinkOf.clear();
  }

  /** Decode the quantized mesh blob (see gsapi/geometry.py). Deduplicated meshes share one BufferGeometry. */
  setGeometry(header: GeometryHeader, blob: ArrayBuffer) {
    this.clearGeometry();
    this.generation = header.generation;
    const geometries = header.meshes.map((m) => {
      const q = new Uint16Array(blob, m.positions, m.vCount * 3);
      const pos = new Float32Array(m.vCount * 3);
      for (let i = 0; i < pos.length; i++) {
        const axis = i % 3;
        pos[i] = m.min[axis] + (q[i] / 65535) * m.extent[axis];
      }
      const idx = m.indexType === 16
        ? new Uint16Array(blob.slice(m.indices, m.indices + m.iCount * 2))
        : new Uint32Array(blob.slice(m.indices, m.indices + m.iCount * 4));
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
      g.setIndex(new THREE.BufferAttribute(idx, 1));
      g.computeVertexNormals();
      return g;
    });
    this.sharedGeometries = geometries;
    const entityColor = new Map<string, number>();
    for (const L of header.links) {
      if (!entityColor.has(L.entity)) entityColor.set(L.entity, PALETTE[entityColor.size % PALETTE.length]);
      const group = new THREE.Group();
      group.userData = { link: L };
      const isGround = L.morph === "morphs.Plane";
      for (const m of L.meshes) {
        const color = isGround
          ? new THREE.Color(0x14171d)
          : m.color
            ? new THREE.Color(m.color[0], m.color[1], m.color[2])
            : new THREE.Color(entityColor.get(L.entity)!);
        const mat = new THREE.MeshStandardMaterial({ color, metalness: 0.05, roughness: 0.75, side: THREE.DoubleSide });
        if (isGround) {
          mat.transparent = true;
          mat.opacity = 0.55;
          mat.depthWrite = false;
        }
        const mesh = new THREE.Mesh(geometries[m.mesh], mat);
        mesh.userData = { link: L, ground: isGround };
        group.add(mesh);
        if (!isGround) this.pickable.push(mesh);
      }
      this.links[L.idx] = group;
      this.scene.add(group);
      // A USD stage is several bodies; it's edited as a unit by rebuilding, so it gets no gizmo.
      if (L.isBase && L.nodeId && L.morph !== "morphs.USD") this.baseLinkOf.set(L.nodeId, L.idx);
    }
    this.applySelectionHighlight();
    this.attachGizmo();
  }

  applyPoses(buf: ArrayBuffer) {
    const dv = new DataView(buf);
    if (dv.getUint32(4, true) !== this.generation) return; // stale frame from before a rebuild
    this.simTime = dv.getFloat32(12, true);
    const P = new Float32Array(buf, 16);
    const n = Math.min(this.links.length, P.length / 7);
    for (let i = 0; i < n; i++) {
      const g = this.links[i];
      if (!g) continue;
      const b = i * 7;
      g.position.set(P[b], P[b + 1], P[b + 2]);
      g.quaternion.set(P[b + 4], P[b + 5], P[b + 6], P[b + 3]); // wxyz -> xyzw
    }
    if (!this.dragging) this.syncProxy();
    this.framesReceived++;
  }

  // ---------------------------------------------------------------- selection & gizmo
  setSelection(nodeId: string | null) {
    this.selectedNode = nodeId;
    this.applySelectionHighlight();
    this.attachGizmo();
  }

  setGizmoMode(mode: "translate" | "rotate", space: "world" | "local") {
    this.gizmo.setMode(mode);
    this.gizmo.setSpace(space);
  }

  private applySelectionHighlight() {
    for (const g of this.links) {
      if (!g) continue;
      const selected = this.selectedNode !== null && g.userData.link.nodeId === this.selectedNode;
      g.traverse((o) => {
        if (o instanceof THREE.Mesh && !o.userData.ground) {
          (o.material as THREE.MeshStandardMaterial).emissive.setHex(selected ? SELECT_EMISSIVE : 0x000000);
        }
      });
    }
  }

  private attachGizmo() {
    const base = this.selectedNode ? this.baseLinkOf.get(this.selectedNode) : undefined;
    if (base === undefined || !this.links[base]) {
      this.gizmo.detach();
      return;
    }
    this.syncProxy();
    this.gizmo.attach(this.proxy);
  }

  private syncProxy() {
    const base = this.selectedNode ? this.baseLinkOf.get(this.selectedNode) : undefined;
    const g = base !== undefined ? this.links[base] : undefined;
    if (!g) return;
    this.proxy.position.copy(g.position);
    this.proxy.quaternion.copy(g.quaternion);
  }

  private proxyPose(): [number[], number[]] {
    const p = this.proxy.position;
    const q = this.proxy.quaternion;
    const r = (v: number) => Math.round(v * 1e6) / 1e6;
    return [[r(p.x), r(p.y), r(p.z)], [r(q.w), r(q.x), r(q.y), r(q.z)]];
  }

  focusSelection() {
    const box = new THREE.Box3();
    for (const g of this.links) if (g && g.userData.link.nodeId === this.selectedNode) box.expandByObject(g);
    if (box.isEmpty()) return;
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3()).length() || 0.5;
    const dir = this.camera.position.clone().sub(this.orbit.target).normalize();
    this.orbit.target.copy(center);
    this.camera.position.copy(center.clone().add(dir.multiplyScalar(Math.max(size * 1.8, 0.4))));
  }

  // ---------------------------------------------------------------- picking
  private installPicking() {
    const ray = new THREE.Raycaster();
    const ndc = new THREE.Vector2();
    let down: [number, number] | null = null;
    const el = this.renderer.domElement;
    el.addEventListener("pointerdown", (e) => (down = [e.clientX, e.clientY]));
    el.addEventListener("pointerup", (e) => {
      if (!down || this.dragging || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
      if ((this.gizmo as unknown as { axis: string | null }).axis) return; // clicked the gizmo
      const r = el.getBoundingClientRect();
      ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
      ray.setFromCamera(ndc, this.camera);
      const hit = ray.intersectObjects(this.pickable, false)[0];
      const link: LinkInfo | undefined = hit?.object.userData.link;
      this.cb.onPick(link?.nodeId ?? null, link?.idx ?? null);
    });
  }
}
