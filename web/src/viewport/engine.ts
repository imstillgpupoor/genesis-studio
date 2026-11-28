// Imperative three.js viewport: per-link meshes (link-local), streamed poses, picking, and the transform gizmo.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { TransformControls } from "three/addons/controls/TransformControls.js";
import type { ThemeColors } from "../design/tokens";
import type { GeometryHeader, LinkInfo } from "../types";

// Colors come from the design tokens, so the 3D scene changes with the UI theme. A mesh's "role" decides which token
// paints it: robots (articulated) in porcelain, single bodies cycling through five earth tones, and colors the
// scene authored itself are kept.
type Role = "ground" | "articulated" | `body-${1 | 2 | 3 | 4 | 5}` | "authored";
const BODY_ROLES: Role[] = ["body-1", "body-2", "body-3", "body-4", "body-5"];
const EDGE_THRESHOLD_DEG = 28; // creases sharper than this are inked on the selection outline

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

  private theme: ThemeColors;
  private gridMinor: THREE.LineSegments;
  private gridMajor: THREE.LineSegments;
  private axes: THREE.AxesHelper;
  private hemi: THREE.HemisphereLight;
  private key: THREE.DirectionalLight;
  private outline: (THREE.LineSegments | THREE.Mesh)[] = [];
  private edgeCache = new WeakMap<THREE.BufferGeometry, THREE.EdgesGeometry>();
  /** Metres per CSS pixel at the orbit target, for the scale bar. */
  metresPerPixel = 0;

  constructor(private host: HTMLElement, private cb: EngineCallbacks, theme: ThemeColors) {
    this.theme = theme;
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    host.appendChild(this.renderer.domElement);

    this.camera.up.set(0, 0, 1); // Genesis is Z-up
    this.camera.position.set(2.6, -2.2, 1.7); // three-quarter view from front-right, robots face +x
    this.orbit = new OrbitControls(this.camera, this.renderer.domElement);
    this.orbit.target.set(0.4, 0, 0.5);
    this.orbit.enableDamping = true;
    this.orbit.dampingFactor = 0.15;

    this.hemi = new THREE.HemisphereLight(0xffffff, 0x000000, 1.1);
    this.key = new THREE.DirectionalLight(0xffffff, 1.6);
    this.key.position.set(3, 2, 5);
    this.scene.add(this.hemi, this.key);

    // A drafting grid: 10 cm minor and 1 m major rules over 20 m, lying in z = 0.
    this.gridMinor = this.makeGrid(20, 0.1, 0.0004);
    this.gridMajor = this.makeGrid(20, 1.0, 0.0008);
    this.scene.add(this.gridMinor, this.gridMajor);
    this.axes = new THREE.AxesHelper(0.3);
    (this.axes.material as THREE.LineBasicMaterial).depthTest = false;
    this.axes.renderOrder = 2;
    this.scene.add(this.axes);
    this.applyTheme();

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
      this.updateScale();
      this.renderer.render(this.scene, this.camera);
    };
    loop();
  }

  private makeGrid(size: number, step: number, z: number) {
    const pts: number[] = [];
    const half = size / 2;
    const n = Math.round(size / step);
    for (let i = 0; i <= n; i++) {
      const v = -half + i * step;
      pts.push(-half, v, z, half, v, z, v, -half, z, v, half, z);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
    return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ transparent: true, depthWrite: false }));
  }

  /** Recolor everything from the theme tokens: background, grid, lights, axes, materials, outline. */
  setTheme(theme: ThemeColors) {
    this.theme = theme;
    this.applyTheme();
  }

  private applyTheme() {
    const t = this.theme;
    this.scene.background = new THREE.Color(t["surface.canvas"]);
    // Linework recedes into the paper: the grid (and distant objects) fade toward the canvas color.
    this.scene.fog = new THREE.Fog(t["surface.canvas"], 5, 16);
    (this.gridMinor.material as THREE.LineBasicMaterial).color.set(t["viewport.grid-minor"]);
    (this.gridMajor.material as THREE.LineBasicMaterial).color.set(t["viewport.grid-major"]);
    this.hemi.color.set(t["viewport.key-light"]);
    this.hemi.groundColor.set(t["viewport.fill-light"]);
    this.key.color.set(t["viewport.key-light"]);
    this.axes.setColors(new THREE.Color(t["axis.x"]), new THREE.Color(t["axis.y"]), new THREE.Color(t["axis.z"]));
    for (const g of this.links) {
      g?.traverse((o) => {
        if (o instanceof THREE.Mesh) this.paint(o.material as THREE.MeshStandardMaterial, o.userData.role, o.userData.authored);
      });
    }
    for (const l of this.outline) (l.material as THREE.LineBasicMaterial | THREE.MeshBasicMaterial).color.set(t["accent.base"]);
    this.applySelectionHighlight();
  }

  private paint(mat: THREE.MeshStandardMaterial, role: Role, authored?: THREE.Color) {
    const t = this.theme;
    if (role === "authored" && authored) mat.color.copy(authored);
    else if (role === "ground") mat.color.set(t["viewport.ground"]);
    else mat.color.set(t[`viewport.${role}` as keyof ThemeColors] ?? t["viewport.articulated"]);
  }

  private updateScale() {
    const dist = this.camera.position.distanceTo(this.orbit.target);
    const h = this.renderer.domElement.clientHeight || 1;
    this.metresPerPixel = (2 * dist * Math.tan((this.camera.fov * Math.PI) / 360)) / h;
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
        if (o instanceof THREE.Mesh || o instanceof THREE.LineSegments) (o.material as THREE.Material).dispose();
      });
      this.scene.remove(g);
    }
    for (const geo of this.sharedGeometries) geo.dispose();
    this.sharedGeometries = [];
    this.outline = [];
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
    // Roles: an entity with several links is articulated (a robot); single bodies take the next earth tone.
    const linkCount = new Map<string, number>();
    for (const L of header.links) linkCount.set(L.entity, (linkCount.get(L.entity) ?? 0) + 1);
    const bodyRole = new Map<string, Role>();
    for (const L of header.links) {
      const group = new THREE.Group();
      group.userData = { link: L };
      const isGround = L.morph === "morphs.Plane";
      for (const m of L.meshes) {
        let role: Role;
        if (isGround) role = "ground";
        else if (m.color) role = "authored";
        else if ((linkCount.get(L.entity) ?? 1) > 1) role = "articulated";
        else {
          if (!bodyRole.has(L.entity)) bodyRole.set(L.entity, BODY_ROLES[bodyRole.size % BODY_ROLES.length]);
          role = bodyRole.get(L.entity)!;
        }
        const authored = m.color ? new THREE.Color(m.color[0], m.color[1], m.color[2]) : undefined;
        const mat = new THREE.MeshStandardMaterial({ metalness: 0.0, roughness: 0.82, side: THREE.DoubleSide });
        this.paint(mat, role, authored);
        if (isGround) {
          mat.transparent = true;
          mat.opacity = 0.5;
          mat.depthWrite = false;
        }
        const mesh = new THREE.Mesh(geometries[m.mesh], mat);
        mesh.userData = { link: L, ground: isGround, role, authored };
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

  /** Selection reads like a redline: a faint sodium wash plus inked creases, so the shape stays legible. */
  private applySelectionHighlight() {
    for (const l of this.outline) {
      l.parent?.remove(l);
      (l.material as THREE.Material).dispose();
    }
    this.outline = [];
    const wash = new THREE.Color(this.theme["accent.base"]).multiplyScalar(0.06);
    for (const g of this.links) {
      if (!g) continue;
      const selected = this.selectedNode !== null && g.userData.link.nodeId === this.selectedNode;
      // Collect first: the loop below adds outline children, which a live traversal would then visit.
      const meshes: THREE.Mesh[] = [];
      g.traverse((o) => {
        if (o instanceof THREE.Mesh && !o.userData.ground && !o.userData.outline) meshes.push(o);
      });
      meshes.forEach((o) => {
        (o.material as THREE.MeshStandardMaterial).emissive.copy(selected ? wash : new THREE.Color(0x000000));
        if (!selected) return;
        let edges = this.edgeCache.get(o.geometry);
        if (!edges) {
          edges = new THREE.EdgesGeometry(o.geometry, EDGE_THRESHOLD_DEG);
          this.edgeCache.set(o.geometry, edges);
        }
        const line = new THREE.LineSegments(edges, new THREE.LineBasicMaterial({
          color: this.theme["accent.base"], depthTest: true,
        }));
        line.renderOrder = 1;
        line.userData.outline = true;
        o.add(line);
        this.outline.push(line);
        // Silhouette: an inverted hull pushed out along the normals, so smooth shapes get a contour too.
        const hull = new THREE.Mesh(o.geometry, this.hullMaterial());
        hull.renderOrder = 0;
        hull.userData.outline = true;
        hull.raycast = () => {}; // never pickable
        o.add(hull);
        this.outline.push(hull);
      });
    }
  }

  private hullMaterial() {
    const mat = new THREE.MeshBasicMaterial({ color: this.theme["accent.base"], side: THREE.BackSide });
    mat.onBeforeCompile = (shader) => {
      shader.vertexShader = shader.vertexShader.replace(
        "#include <begin_vertex>",
        "#include <begin_vertex>\n  transformed += normalize(normal) * 0.0035;",
      );
    };
    return mat;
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

  /** Look along an axis at the selection (or the whole scene): "front" looks along -x (at the robot's face),
   *  "side" along +y, "top" down -z, "persp" the default three-quarter view. Keeps the current framing distance. */
  setView(view: "front" | "side" | "top" | "persp") {
    const dirs = { front: [1, 0, 0.0001], side: [0, -1, 0.0001], top: [0.0001, 0, 1], persp: [0.62, -0.52, 0.4] };
    const dist = this.camera.position.distanceTo(this.orbit.target);
    const dir = new THREE.Vector3(...(dirs[view] as [number, number, number])).normalize();
    this.camera.position.copy(this.orbit.target).add(dir.multiplyScalar(dist));
    this.focusSelection();
  }

  /** Frame the selection, or with nothing selected, everything except the ground plane. */
  focusSelection() {
    const box = new THREE.Box3();
    for (const g of this.links) {
      if (!g || g.userData.link.morph === "morphs.Plane") continue;
      if (this.selectedNode === null || g.userData.link.nodeId === this.selectedNode) box.expandByObject(g);
    }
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
