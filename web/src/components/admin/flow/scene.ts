// The factory line of /admin/flow, drawn with three.js from the parts modelled in Blender (public/factory/*.glb,
// source: docs/factory-kit/). One scene, three floor plans ("line", "loop", "stacks"); it only draws what it is told:
// update(cases) moves each crate to its station, and the lamps, heads and belts follow the station's state.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { STATIONS, countStations, lightOf, type FlowCase, type FlowState, type StationId } from "@/lib/admin/flow-place";

export type Layout = "line" | "loop" | "stacks";
/** Where a station's name tag goes on the canvas. side: the tag sits to the right of the machine (tall screens), not above it. */
export type Anchor = { id: StationId; x: number; y: number; side: boolean };
type Light = ReturnType<typeof lightOf>;

const COL = { run: 0x12a150, wait: 0xf59e0b, stop: 0xe5352b, idle: 0x9aa4b2, done: 0x12a150 } as const;
const PARTS = ["beltseg", "station", "robot", "crate", "pallet", "dock"] as const;
const SPACING = 4; // metres between stations along the belt
const BELT_Y = 0.8;
const QUEUE_GAP = 0.85;
const MAX_ON_BELT = 4; // crates drawn at one station (the label carries the real count)
const MAX_IN_DOCK = 6;
const MAX_STACK = 9;
const ROBOT_AT: StationId[] = ["create", "parts", "check"]; // the stations the worker runs in Merimen

type Pt = { x: number; z: number };
/** A polyline the crates travel along; s = metres from the start. */
class Path {
  private len: number[] = [0];
  constructor(readonly pts: Pt[]) {
    for (let i = 1; i < pts.length; i++) this.len.push(this.len[i - 1] + Math.hypot(pts[i].x - pts[i - 1].x, pts[i].z - pts[i - 1].z));
  }
  get total() { return this.len[this.len.length - 1]; }
  at(s: number): { x: number; z: number; rot: number } {
    const c = Math.min(Math.max(s, 0), this.total);
    let i = 1;
    while (i < this.pts.length - 1 && this.len[i] < c) i++;
    const a = this.pts[i - 1], b = this.pts[i], seg = this.len[i] - this.len[i - 1] || 1, t = (c - this.len[i - 1]) / seg;
    return { x: a.x + (b.x - a.x) * t, z: a.z + (b.z - a.z) * t, rot: Math.atan2(-(b.z - a.z), b.x - a.x) };
  }
}

type Station = {
  id: StationId; s: number; group: THREE.Group; head: THREE.Object3D | null; headY: number; beacon: THREE.MeshStandardMaterial | null;
  screen: { ctx: CanvasRenderingContext2D; tex: THREE.CanvasTexture } | null; belt: THREE.Texture[]; robot: Record<string, THREE.Object3D> | null;
  light: Light; phase: number; top: THREE.Vector3;
};
type Crate = { group: THREE.Group; s: number; ts: number; target: THREE.Vector3; rot: number; byPath: boolean; plate: string; state: FlowState; body: THREE.MeshStandardMaterial; label: { ctx: CanvasRenderingContext2D; tex: THREE.CanvasTexture }; seen: boolean; fresh: boolean };

function plan(layout: Layout): { path: Path; at: number[] } {
  const n = STATIONS.length;
  if (layout === "loop") {
    // out along the back row, across, and home along the front row: the line folds so it fits a narrow screen
    const W = 2 * SPACING + 2.5, D = 4.5;
    const path = new Path([{ x: -2.5, z: -D }, { x: W, z: -D }, { x: W, z: D }, { x: -3.2, z: D }]);
    const row = W + 2.5; // length of the first leg
    return { path, at: [2.5, 2.5 + SPACING, 2.5 + 2 * SPACING, row + D, row + 2 * D + 2.5, row + 2 * D + 2.5 + SPACING, row + 2 * D + 2.5 + 2 * SPACING + 1.2] };
  }
  const gap = layout === "stacks" ? 3.3 : SPACING;
  const path = new Path([{ x: -2.6, z: 0 }, { x: (n - 1) * gap + 0.8, z: 0 }]);
  return { path, at: STATIONS.map((_, i) => 2.6 + i * gap) };
}

function chevrons(): THREE.CanvasTexture {
  const c = document.createElement("canvas"); c.width = 128; c.height = 128;
  const g = c.getContext("2d")!;
  g.fillStyle = "#30353d"; g.fillRect(0, 0, 128, 128);
  g.strokeStyle = "#4a515c"; g.lineWidth = 10; g.lineJoin = "miter";
  for (const x of [8, 72]) { g.beginPath(); g.moveTo(x, 24); g.lineTo(x + 40, 64); g.lineTo(x, 104); g.stroke(); }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.repeat.set(2, 1);
  return t;
}
function board(w: number, h: number) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  return { ctx: c.getContext("2d")!, tex };
}
const hex = (n: number) => `#${n.toString(16).padStart(6, "0")}`;

export class FlowScene {
  private renderer: THREE.WebGLRenderer;
  private scene = new THREE.Scene();
  private cam = new THREE.OrthographicCamera(-10, 10, 10, -10, 0.1, 200);
  private kit: Record<string, THREE.Object3D> = {};
  private stations: Station[] = [];
  private crates = new Map<string, Crate>();
  private path: Path; private at: number[];
  private raf = 0; private last = 0; private running = false; private still: boolean;
  private box = new THREE.Box3();
  private azimuth = 0; private portrait = false;
  private get sideTags() { return this.portrait && this.layout !== "loop"; }
  ready = false;
  onFrame: ((anchors: Anchor[]) => void) | null = null;

  constructor(private canvas: HTMLCanvasElement, private layout: Layout, opts: { still?: boolean } = {}) {
    this.still = !!opts.still;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.shadowMap.enabled = true; this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping; this.renderer.toneMappingExposure = 1.05;
    ({ path: this.path, at: this.at } = plan(layout));
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0xcfd6e0, 1.5));
    const sun = new THREE.DirectionalLight(0xffffff, 2.2);
    sun.position.set(-8, 18, 10); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
    Object.assign(sun.shadow.camera, { left: -24, right: 24, top: 24, bottom: -24, near: 1, far: 60 });
    sun.shadow.bias = -0.0005; sun.shadow.normalBias = 0.03;
    sun.target.position.set(10, 0, 0); this.scene.add(sun, sun.target);
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(200, 200), new THREE.ShadowMaterial({ opacity: 0.16 }));
    floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; this.scene.add(floor);
  }

  async load(base = "/factory") {
    const loader = new GLTFLoader();
    await Promise.all(PARTS.map(async (p) => {
      const g = await loader.loadAsync(`${base}/${p}.glb`);
      g.scene.traverse((o) => { if ((o as THREE.Mesh).isMesh) { o.castShadow = true; o.receiveShadow = true; } });
      this.kit[p] = g.scene;
    }));
    this.build();
    this.ready = true;
    this.resize();
  }

  private clone(part: string) { return this.kit[part].clone(true); }

  private build() {
    const tex = chevrons();
    // belts: 2 m tiles laid along every leg of the path
    const tiles: { mid: number; tex: THREE.Texture }[] = [];
    if (this.layout !== "stacks") {
      const pts = this.path.pts; let run = 0;
      for (let i = 1; i < pts.length; i++) {
        const a = pts[i - 1], b = pts[i], len = Math.hypot(b.x - a.x, b.z - a.z), n = Math.max(1, Math.round(len / 2)), rot = Math.atan2(-(b.z - a.z), b.x - a.x);
        for (let k = 0; k < n; k++) {
          const t = (k + 0.5) / n, seg = this.clone("beltseg");
          seg.position.set(a.x + (b.x - a.x) * t, 0, a.z + (b.z - a.z) * t); seg.rotation.y = rot; seg.scale.x = len / n / 2;
          const mine = tex.clone(); mine.needsUpdate = true;
          const top = new THREE.Mesh(new THREE.PlaneGeometry(2, 0.98), new THREE.MeshStandardMaterial({ map: mine, roughness: 0.85 }));
          top.rotation.x = -Math.PI / 2; top.position.y = BELT_Y + 0.003; top.receiveShadow = true; seg.add(top);
          this.scene.add(seg); tiles.push({ mid: run + len * t, tex: mine });
        }
        run += len;
      }
    }
    STATIONS.forEach((id, i) => {
      const s = this.at[i], p = this.path.at(s), group = new THREE.Group();
      group.position.set(p.x, 0, p.z); group.rotation.y = p.rot; this.scene.add(group);
      const st: Station = { id, s, group, head: null, headY: 0, beacon: null, screen: null, belt: [], robot: null, light: "idle", phase: i * 1.7, top: new THREE.Vector3() };
      if (id === "ready") {
        const dock = this.clone("dock");
        if (this.layout === "stacks") dock.position.z = 2.3;
        group.add(dock);
        st.top.set(0.3, 1.1, this.layout === "stacks" ? 2.3 : 0);
      } else {
        const m = this.clone("station"); group.add(m);
        st.head = m.getObjectByName("Head") ?? null; st.headY = st.head?.position.y ?? 0;
        const beacon = m.getObjectByName("Beacon") as THREE.Mesh | undefined;
        if (beacon) { st.beacon = (beacon.material as THREE.MeshStandardMaterial).clone(); beacon.material = st.beacon; }
        st.screen = board(512, 136);
        for (const side of [-1, 1]) {
          const scr = new THREE.Mesh(new THREE.PlaneGeometry(1.46, 0.38), new THREE.MeshBasicMaterial({ map: st.screen.tex, toneMapped: false }));
          scr.position.set(side * 0.482, 2.58, 0); scr.rotation.y = side * Math.PI / 2; group.add(scr);
        }
        st.top.set(0, 3.35, 0);
        if (this.layout === "stacks") { const pal = this.clone("pallet"); pal.position.set(0, 0, 2.3); pal.rotation.y = Math.PI / 2; group.add(pal); }
        else if (ROBOT_AT.includes(id)) {
          const r = this.clone("robot"); r.position.set(2, 0, -1.2); r.rotation.y = Math.PI * 0.62; group.add(r);
          st.robot = Object.fromEntries(["ArmTurn", "ArmLower", "ArmUpper"].map((n) => [n, r.getObjectByName(n)!]).filter(([, o]) => o));
        }
      }
      // the belt tiles that feed this station stop with it
      st.belt = tiles.filter((t) => t.mid <= s + 1 && t.mid > (i ? this.at[i - 1] + 1 : -99)).map((t) => t.tex);
      this.stations.push(st);
      this.paint(st, 0);
    });
    this.box.makeEmpty();
    for (const st of this.stations) this.box.expandByObject(st.group);
    for (const p of this.path.pts) this.box.expandByPoint(new THREE.Vector3(p.x, 0, p.z));
    this.box.expandByScalar(0.6);
  }

  /** The words on a station's own screen: its number on the line and what it is doing. */
  private paint(st: Station, total: number) {
    if (!st.screen) return;
    const { ctx: g, tex } = st.screen, w = 512, h = 136, c = hex(COL[st.light]);
    g.fillStyle = "#0f1722"; g.fillRect(0, 0, w, h);
    g.fillStyle = c; g.fillRect(0, 0, 14, h);
    g.font = "700 76px system-ui, -apple-system, 'Segoe UI', sans-serif"; g.textBaseline = "middle"; g.textAlign = "left";
    g.fillStyle = "#ffffff"; g.fillText(String(STATIONS.indexOf(st.id) + 1), 40, h / 2 + 4);
    g.font = "700 44px system-ui, -apple-system, 'Segoe UI', sans-serif"; g.fillStyle = c;
    g.fillText({ run: "RUNNING", wait: "WAITING", stop: "STOPPED", idle: "IDLE" }[st.light], 120, h / 2 + 4);
    if (total) { g.textAlign = "right"; g.fillStyle = "#ffffff"; g.fillText(String(total), w - 26, h / 2 + 4); }
    tex.needsUpdate = true;
  }

  private makeCrate(plate: string): Crate {
    const group = this.clone("crate") as THREE.Group;
    const bodyMesh = group.getObjectByName("CrateBody") as THREE.Mesh;
    const body = (bodyMesh.material as THREE.MeshStandardMaterial).clone(); bodyMesh.material = body;
    const label = board(256, 160);
    const top = new THREE.Mesh(new THREE.PlaneGeometry(0.5, 0.31), new THREE.MeshBasicMaterial({ map: label.tex, toneMapped: false }));
    top.rotation.x = -Math.PI / 2; top.rotation.z = Math.PI / 2; top.position.y = 0.434; group.add(top);
    this.scene.add(group);
    return { group, s: 0, ts: 0, target: new THREE.Vector3(), rot: 0, byPath: true, plate, state: "run", body, label, seen: true, fresh: true };
  }
  private paintCrate(c: Crate) {
    const { ctx: g, tex } = c.label;
    g.fillStyle = "#ffffff"; g.fillRect(0, 0, 256, 160);
    g.fillStyle = hex(COL[c.state]); g.fillRect(0, 0, 256, 26);
    g.fillStyle = "#1d1d1f"; g.textAlign = "center"; g.textBaseline = "middle";
    const [a, b] = c.plate.includes(" ") ? [c.plate.split(" ")[0], c.plate.split(" ").slice(1).join(" ")] : [c.plate, ""];
    g.font = `700 ${b ? 58 : 50}px ui-monospace, 'SF Mono', Menlo, monospace`;
    if (b) { g.fillText(a, 128, 64, 236); g.fillText(b, 128, 122, 236); } else g.fillText(a, 128, 94, 236);
    tex.needsUpdate = true;
    c.body.color.set(c.state === "stop" ? 0xe8907f : 0xd7a86e);
  }

  /** New truth from the server: every case goes to its place; cases that left the list leave the floor. */
  update(cases: FlowCase[], doneToday = 0) {
    if (!this.ready) return;
    const counts = countStations(cases, doneToday);
    for (const c of this.crates.values()) c.seen = false;
    const order: Record<FlowState, number> = { stop: 0, run: 1, wait: 2, done: 3 };
    this.stations.forEach((st, i) => {
      const light = st.id === "ready" ? "idle" : lightOf(counts[i]);
      st.light = light; this.paint(st, counts[i].total);
      const here = cases.filter((c) => c.station === st.id).sort((a, b) => order[a.state] - order[b.state]);
      const cap = st.id === "ready" ? MAX_IN_DOCK : this.layout === "stacks" ? MAX_STACK : MAX_ON_BELT;
      here.slice(0, cap).forEach((fc, k) => {
        let c = this.crates.get(fc.id);
        if (!c) { c = this.makeCrate(fc.plate); this.crates.set(fc.id, c); }
        c.seen = true;
        if (c.state !== fc.state || c.fresh || c.plate !== fc.plate) { c.state = fc.state; c.plate = fc.plate; this.paintCrate(c); }
        const g = st.group, local = new THREE.Vector3();
        if (st.id === "ready") { local.set(-0.35 + (k % 2) * 0.7, 0.12 + Math.floor(k / 4) * 0.44, -0.33 + (Math.floor(k / 2) % 2) * 0.66 + (this.layout === "stacks" ? 2.3 : 0)); c.byPath = false; }
        else if (this.layout === "stacks") { local.set(-0.3 + (k % 2) * 0.6, 0.14 + Math.floor(k / 4) * 0.44, 2.3 - 0.33 + (Math.floor(k / 2) % 2) * 0.66); c.byPath = false; }
        else { c.byPath = true; }
        if (c.byPath) { const s = st.s - k * QUEUE_GAP; const p = this.path.at(s); c.target.set(p.x, BELT_Y, p.z); c.ts = s; c.rot = p.rot; }
        else { g.updateMatrixWorld(); c.target.copy(g.localToWorld(local)); c.rot = g.rotation.y + Math.PI / 2; c.ts = st.s; }
        if (c.fresh) { c.fresh = false; c.s = c.ts; c.group.position.copy(c.target); c.group.rotation.y = c.rot; }
      });
    });
    for (const [id, c] of this.crates) if (!c.seen) { this.scene.remove(c.group); c.label.tex.dispose(); c.body.dispose(); this.crates.delete(id); }
    if (this.still) this.frame(0, true);
  }

  resize() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.portrait = h > w * 1.05;
    this.fit(w / h);
    if (this.still && this.ready) this.frame(0, true);
  }

  /** Looks down at the floor from a corner and zooms until the whole line fills the canvas, whatever its shape. */
  private fit(aspect: number) {
    if (this.box.isEmpty()) return;
    const centre = this.box.getCenter(new THREE.Vector3());
    // a wide screen sees the line run left to right; a tall one turns it to run up the screen
    const longX = this.layout !== "loop";
    const dir = this.portrait && longX ? new THREE.Vector3(-1, 1.05, 0.18) : this.layout === "loop" && this.portrait ? new THREE.Vector3(-1, 1.15, 0.22) : new THREE.Vector3(-0.4, 0.62, 1);
    dir.applyAxisAngle(new THREE.Vector3(0, 1, 0), this.azimuth).normalize();
    this.cam.position.copy(centre).addScaledVector(dir, 60); this.cam.up.set(0, 1, 0); this.cam.lookAt(centre); this.cam.updateMatrixWorld();
    const inv = this.cam.matrixWorldInverse.copy(this.cam.matrixWorld).invert();
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    const { min, max } = this.box, v = new THREE.Vector3();
    const tagRoom = this.sideTags ? 6 : 0; // tall screens: the name tags stand beside the machines
    for (const x of [min.x, max.x]) for (const y of [0, 3.6]) for (const z of [min.z, max.z + tagRoom]) {
      v.set(x, y, z).applyMatrix4(inv); x0 = Math.min(x0, v.x); x1 = Math.max(x1, v.x); y0 = Math.min(y0, v.y); y1 = Math.max(y1, v.y);
    }
    if (!this.sideTags) y1 += 0.9; // room for the name tags above the machines
    const cw = x1 - x0, ch = y1 - y0, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const half = Math.max(ch / 2, cw / 2 / aspect) * 1.04;
    this.cam.left = cx - half * aspect; this.cam.right = cx + half * aspect; this.cam.top = cy + half; this.cam.bottom = cy - half;
    this.cam.updateProjectionMatrix();
  }

  private frame = (now: number, once = false) => {
    const dt = Math.min(0.05, this.last ? (now - this.last) / 1000 : 0.016); this.last = now;
    const t = now / 1000;
    for (const st of this.stations) {
      const run = st.light === "run" && !this.still;
      if (st.beacon) {
        const blink = st.light === "stop" && !this.still ? (Math.sin(t * 7) > 0 ? 1 : 0.12) : st.light === "idle" ? 0.15 : 1;
        st.beacon.color.set(COL[st.light]); st.beacon.emissive.set(COL[st.light]); st.beacon.emissiveIntensity = blink * 1.6;
      }
      if (st.head) { const want = run ? st.headY - 0.42 * (0.5 + 0.5 * Math.sin(t * 3 + st.phase)) : st.headY; st.head.position.y += (want - st.head.position.y) * Math.min(1, dt * 8); }
      if (st.robot && run) {
        if (st.robot.ArmTurn) st.robot.ArmTurn.rotation.y = Math.sin(t * 1.3 + st.phase) * 0.7;
        if (st.robot.ArmLower) st.robot.ArmLower.rotation.z = 0.44 + Math.sin(t * 2.1 + st.phase) * 0.22;
        if (st.robot.ArmUpper) st.robot.ArmUpper.rotation.z = -0.6 + Math.sin(t * 2.6 + st.phase) * 0.3;
      }
      if (run || (st.light === "wait" && !this.still)) for (const b of st.belt) b.offset.x -= dt * (run ? 0.55 : 0.12);
    }
    for (const c of this.crates.values()) {
      const ts = c.ts;
      if (this.still) { c.s = ts; c.group.position.copy(c.target); c.group.rotation.y = c.rot; continue; }
      if (Math.abs(ts - c.s) > 0.01) {
        // ride the belt to the next station
        c.s += Math.sign(ts - c.s) * Math.min(Math.abs(ts - c.s), dt * 3.2);
        const p = this.path.at(c.s); c.group.position.set(p.x, BELT_Y, p.z); c.group.rotation.y = p.rot;
      } else { c.group.position.lerp(c.target, Math.min(1, dt * 6)); c.group.rotation.y = c.rot; }
    }
    this.renderer.render(this.scene, this.cam);
    if (this.onFrame) {
      const w = this.canvas.clientWidth, h = this.canvas.clientHeight, v = new THREE.Vector3();
      const side = this.sideTags, off = this.layout === "stacks" ? 3.2 : 1.35;
      this.onFrame(this.stations.map((st) => {
        if (side) v.set(0, st.id === "ready" ? 0.5 : 1.6, off + (st.id === "ready" && this.layout !== "stacks" ? -0.3 : 0)); else v.copy(st.top);
        st.group.localToWorld(v).project(this.cam);
        return { id: st.id, x: (v.x * 0.5 + 0.5) * w, y: (-v.y * 0.5 + 0.5) * h, side };
      }));
    }
    if (this.running && !once) this.raf = requestAnimationFrame(this.frame);
  };

  start() { if (this.running || this.still) { if (this.still && this.ready) this.frame(0, true); return; } this.running = true; this.last = 0; this.raf = requestAnimationFrame(this.frame); }
  stop() { this.running = false; cancelAnimationFrame(this.raf); }
  /** Drag to look around: turns the camera about the floor. */
  turn(rad: number) { this.azimuth = Math.max(-1.2, Math.min(1.2, this.azimuth + rad)); this.fit(this.canvas.clientWidth / Math.max(1, this.canvas.clientHeight)); if (this.still) this.frame(0, true); }
  dispose() {
    this.stop();
    this.scene.traverse((o) => { const m = o as THREE.Mesh; if (m.isMesh) { m.geometry.dispose(); const mats = Array.isArray(m.material) ? m.material : [m.material]; for (const x of mats) { (x as THREE.MeshStandardMaterial).map?.dispose(); x.dispose(); } } });
    this.renderer.dispose();
  }
}
