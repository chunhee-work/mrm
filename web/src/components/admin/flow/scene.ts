// The factory line of /admin/flow, drawn with three.js from the machines modelled and animated in Blender
// (public/factory/*.glb; source script and .blend in docs/factory-kit/). Each of the seven stations is its own machine with a
// five-second loop keyed in Blender. This file only stages them: update(cases) sends every case (a car with its number plate)
// to its station, and each station's lamps, screens and motion follow what is happening there (working: it moves; waiting or
// stuck: it stands still). The Mac mini that does the Merimen steps stands beside the line, wired to the stations it runs.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { STATIONS, STATION_LABEL, countStations, lightOf, type FlowCase, type FlowState, type StationId, type WorkerNow } from "@/lib/admin/flow-place";
import { SCREEN_KINDS, SCREEN_SIZE, drawScreen, type ScreenInfo, type ScreenKind } from "./screens";

/** Where a station's name tag goes on the canvas. side: the tag sits to the right of the machine (tall screens), not above it. */
export type Anchor = { id: StationId | "worker"; x: number; y: number; side: boolean; left: boolean; below?: boolean; off: boolean };
type Light = ReturnType<typeof lightOf>;

const COL = { run: 0x12a150, wait: 0xf59e0b, stop: 0xe5352b, idle: 0x9aa4b2, done: 0x12a150 } as const;
const FILE: Record<StationId, string> = { upload: "s1-upload", read: "s2-read", create: "s3-create", photos: "s4-photos", parts: "s5-parts", check: "s6-check", ready: "s7-ready" };
const SPACING = 6.6; // metres between stations along the belt
const BELT_Y = 0.8;
const QUEUE_GAP = 1.02;
const MAX_ON_BELT = 4; // cars drawn at one station (its name tag carries the real count)
const MAX_IN_DOCK = 6; // parking bays on the dock
const APPLE_PATH = "M12.152 6.896c-.948 0-2.415-1.078-3.96-1.04-2.04.027-3.91 1.183-4.961 3.014-2.117 3.675-.546 9.103 1.519 12.09 1.013 1.454 2.208 3.09 3.792 3.039 1.52-.065 2.09-.987 3.935-.987 1.831 0 2.35.987 3.96.948 1.637-.026 2.676-1.48 3.676-2.948 1.156-1.688 1.636-3.325 1.662-3.415-.039-.013-3.182-1.221-3.22-4.857-.026-3.04 2.48-4.494 2.597-4.559-1.429-2.09-3.623-2.324-4.39-2.376-2-.156-3.675 1.09-4.61 1.09zM15.53 3.83c.843-1.012 1.4-2.427 1.245-3.83-1.207.052-2.662.805-3.532 1.818-.78.896-1.454 2.338-1.273 3.714 1.338.104 2.715-.688 3.559-1.701";
/** The stations the Mac mini runs (it drives Merimen for them). */
const WORKER_RUNS: StationId[] = ["create", "parts", "check"];
/** Paint for the cars. No red and no amber: those two colours mean stuck and waiting on this floor. */
const PAINT = [0xe9ecf0, 0xbfc5cd, 0x39424e, 0x2f6fd0, 0x1f8a8a, 0x1d3557, 0xd9c8a9, 0x6b8f71];

type Pt = { x: number; z: number };
/** A polyline the cars travel along; s = metres from the start. */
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

type Board = { ctx: CanvasRenderingContext2D; tex: THREE.CanvasTexture };
type Station = {
  id: StationId; s: number; group: THREE.Group; mixer: THREE.AnimationMixer | null; speed: number;
  lamps: Partial<Record<"G" | "A" | "R", THREE.MeshStandardMaterial>>; screen: Board | null; belt: THREE.Texture[];
  views: { kind: ScreenKind; board: Board }[]; plate: string | null;
  light: Light; total: number; top: THREE.Vector3; stack: THREE.Vector3; pool: THREE.MeshBasicMaterial; glow: THREE.SpriteMaterial | null;
};
type Crate = {
  group: THREE.Group; s: number; ts: number; target: THREE.Vector3; rot: number; byPath: boolean; plate: string; state: FlowState;
  blink: THREE.MeshStandardMaterial[]; mats: THREE.Material[]; label: Board; sign: THREE.Mesh; alert: { root: THREE.Object3D; mixer: THREE.AnimationMixer } | null; seen: boolean; fresh: boolean;
};

function plan(): { path: Path; at: number[] } {
  const n = STATIONS.length;
  const path = new Path([{ x: -3, z: 0 }, { x: (n - 1) * SPACING - 1.45, z: 0 }]);
  return { path, at: STATIONS.map((_, i) => 3 + i * SPACING) };
}

function chevrons(): THREE.CanvasTexture {
  const c = document.createElement("canvas"); c.width = 256; c.height = 128;
  const g = c.getContext("2d")!;
  g.fillStyle = "#2b3038"; g.fillRect(0, 0, 256, 128);
  g.strokeStyle = "#3d444e"; g.lineWidth = 9;
  for (const x of [20, 148]) { g.beginPath(); g.moveTo(x, 30); g.lineTo(x + 34, 64); g.lineTo(x, 98); g.stroke(); }
  g.strokeStyle = "#353b44"; g.lineWidth = 2;
  for (let x = 0; x < 256; x += 16) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, 128); g.stroke(); }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return t;
}
/** The shop floor: pale epoxy, a faint slab grid, yellow walkway lines either side of the line. Drawn once. */
function floorTexture(): THREE.CanvasTexture {
  const c = document.createElement("canvas"); c.width = c.height = 512;
  const g = c.getContext("2d")!;
  g.fillStyle = "#eceff3"; g.fillRect(0, 0, 512, 512);
  g.strokeStyle = "#dfe4ea"; g.lineWidth = 3; g.strokeRect(0, 0, 512, 512);
  g.fillStyle = "#e4e8ee";
  for (let i = 0; i < 90; i++) g.fillRect((i * 197) % 512, (i * 331) % 512, 2 + (i % 3), 2);
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.repeat.set(30, 30); t.anisotropy = 8;
  return t;
}
function board(w: number, h: number): Board {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
  return { ctx: c.getContext("2d")!, tex };
}
const UP = new THREE.Vector3(0, 1, 0);
const hex = (n: number) => `#${n.toString(16).padStart(6, "0")}`;
/** Blender names repeat across the stations of one file ("Tag", "Tag.001" ...); the loader strips the dot. */
const named = (root: THREE.Object3D, name: string) => { const re = new RegExp(`^${name}(_?\\d+)?$`); let hit: THREE.Object3D | null = null; root.traverse((o) => { if (!hit && re.test(o.name)) hit = o; }); return hit as THREE.Object3D | null; };

export class FlowScene {
  private renderer: THREE.WebGLRenderer;
  private scene = new THREE.Scene();
  private cam = new THREE.OrthographicCamera(-10, 10, 10, -10, 0.1, 300);
  private kit: Record<string, { scene: THREE.Object3D; clips: THREE.AnimationClip[] }> = {};
  private stations: Station[] = [];
  private crates = new Map<string, Crate>();
  private path: Path; private at: number[];
  private raf = 0; private last = 0; private clock = 0; private running = false; private still: boolean;
  private box = new THREE.Box3();
  private azimuth = 0; private portrait = false;
  private focus: { id: StationId | "worker" | null; k: number } = { id: null, k: 0 };
  private view = { cx: 0, cy: 0, half: 10 };
  private get sideTags() { return this.portrait; }
  private worker: { group: THREE.Group; mixer: THREE.AnimationMixer | null; speed: number; led: THREE.MeshStandardMaterial | null; view: Board | null; top: THREE.Vector3; now: WorkerNow; doing: string | null; wires: { to: StationId; mesh: THREE.Mesh; mat: THREE.MeshStandardMaterial; curve: THREE.Curve<THREE.Vector3>; beads: THREE.Mesh[] }[] } | null = null;
  private drawn = -1;
  private spot = (() => { const c = document.createElement("canvas"); c.width = c.height = 128; const g = c.getContext("2d")!; const r = g.createRadialGradient(64, 64, 0, 64, 64, 64); r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(0.45, "rgba(255,255,255,0.45)"); r.addColorStop(1, "rgba(255,255,255,0)"); g.fillStyle = r; g.fillRect(0, 0, 128, 128); return new THREE.CanvasTexture(c); })();
  ready = false;
  onFrame: ((anchors: Anchor[]) => void) | null = null;

  constructor(private canvas: HTMLCanvasElement, opts: { still?: boolean } = {}) {
    this.still = !!opts.still;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.shadowMap.enabled = true; this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping; this.renderer.toneMappingExposure = 1.0;
    ({ path: this.path, at: this.at } = plan());
    const pm = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture; this.scene.environmentIntensity = 0.55; pm.dispose();
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0xd5dbe4, 0.7));
    const sun = new THREE.DirectionalLight(0xfff6ea, 2.4);
    const mid = this.path.at(this.path.total / 2);
    sun.position.set(mid.x - 14, 26, mid.z + 16); sun.castShadow = true; sun.shadow.mapSize.set(4096, 4096);
    Object.assign(sun.shadow.camera, { left: -26, right: 26, top: 16, bottom: -16, near: 1, far: 90 });
    sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.03; sun.shadow.radius = 4;
    sun.target.position.set(mid.x, 0, mid.z); this.scene.add(sun, sun.target);
    // the floor fades out at its edges, so the line stands on the page and not in a grey box
    const fade = document.createElement("canvas"); fade.width = fade.height = 256;
    const fg = fade.getContext("2d")!, grad = fg.createRadialGradient(128, 128, 60, 128, 128, 128);
    grad.addColorStop(0, "#fff"); grad.addColorStop(1, "#000"); fg.fillStyle = grad; fg.fillRect(0, 0, 256, 256);
    const span = this.path.total + 26;
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(span, span), new THREE.MeshStandardMaterial({ map: floorTexture(), alphaMap: new THREE.CanvasTexture(fade), transparent: true, roughness: 0.92, metalness: 0 }));
    floor.rotation.x = -Math.PI / 2; floor.position.set(mid.x, 0, mid.z); floor.receiveShadow = true; this.scene.add(floor);
  }

  async load(base = "/factory") {
    const loader = new GLTFLoader();
    await Promise.all(["belt", "car", "worker", "alert", ...Object.values(FILE)].map(async (p) => {
      const g = await loader.loadAsync(`${base}/${p}.glb`);
      g.scene.traverse((o) => {
        const m = o as THREE.Mesh; if (!m.isMesh) return;
        const mat = m.material as THREE.MeshStandardMaterial;
        m.castShadow = !mat.transparent; m.receiveShadow = true;
        if (mat.transparent) { mat.depthWrite = false; m.renderOrder = 2; }
        if (mat.emissiveIntensity > 1.4) mat.emissiveIntensity = 1.4; // Blender's lamp strengths wash out to white under the page's tone mapping
      });
      this.kit[p] = { scene: g.scene, clips: g.animations };
    }));
    this.build();
    this.ready = true;
    this.resize();
  }

  private build() {
    const tex = chevrons();
    const tiles: { mid: number; tex: THREE.Texture }[] = [];
    const lineMat = new THREE.MeshStandardMaterial({ color: 0xffb400, roughness: 0.7 });
    const pts = this.path.pts; let run = 0;
    for (let i = 1; i < pts.length; i++) {
      const a = pts[i - 1], b = pts[i], len = Math.hypot(b.x - a.x, b.z - a.z), n = Math.max(1, Math.round(len / 2)), rot = Math.atan2(-(b.z - a.z), b.x - a.x);
      for (let k = 0; k < n; k++) {
        const t = (k + 0.5) / n, seg = this.kit.belt.scene.clone(true);
        seg.position.set(a.x + (b.x - a.x) * t, 0, a.z + (b.z - a.z) * t); seg.rotation.y = rot; seg.scale.x = len / n / 2;
        const mine = tex.clone(); mine.needsUpdate = true; mine.repeat.set(2, 1);
        const top = new THREE.Mesh(new THREE.PlaneGeometry(2, 1.0), new THREE.MeshStandardMaterial({ map: mine, roughness: 0.9 }));
        top.rotation.x = -Math.PI / 2; top.position.y = BELT_Y + 0.002; top.receiveShadow = true; seg.add(top);
        this.scene.add(seg); tiles.push({ mid: run + len * t, tex: mine });
      }
      // yellow walkway lines painted on the floor either side of the leg
      for (const side of [-1, 1]) {
        const ln = new THREE.Mesh(new THREE.PlaneGeometry(len + 2, 0.1), lineMat);
        ln.rotation.x = -Math.PI / 2; ln.rotation.z = rot; ln.receiveShadow = true;
        const nx = -(b.z - a.z) / len, nz = (b.x - a.x) / len;
        ln.position.set((a.x + b.x) / 2 + nx * side * 3.1, 0.004, (a.z + b.z) / 2 + nz * side * 3.1); this.scene.add(ln);
      }
      run += len;
    }
    STATIONS.forEach((id, i) => {
      const s = this.at[i], p = this.path.at(s), group = new THREE.Group();
      group.position.set(p.x, 0, p.z); group.rotation.y = p.rot; this.scene.add(group);
      const kit = this.kit[FILE[id]], model = kit.scene; group.add(model);
      // a soft pool of the station's colour on the floor: readable from across the room, before any lamp is
      const pool = new THREE.MeshBasicMaterial({ map: this.spot, transparent: true, opacity: 0, depthWrite: false, toneMapped: false });
      const disc = new THREE.Mesh(new THREE.PlaneGeometry(5.4, 5.4), pool); disc.rotation.x = -Math.PI / 2; disc.position.y = 0.012; disc.renderOrder = 1; group.add(disc);
      const st: Station = { id, s, group, mixer: null, speed: 0, lamps: {}, screen: null, belt: [], views: [], plate: null, light: "idle", total: 0, top: new THREE.Vector3(0, 3.3, 0), stack: new THREE.Vector3(0, 0.28, 0), pool, glow: null };
      if (kit.clips.length) {
        st.mixer = new THREE.AnimationMixer(model);
        for (const clip of kit.clips) st.mixer.clipAction(clip).play();
        st.mixer.timeScale = 0; st.mixer.setTime(i * 0.7);
      }
      for (const k of ["G", "A", "R"] as const) {
        const m = named(model, `Lamp${k}`) as THREE.Mesh | null;
        if (m) { st.lamps[k] = (m.material as THREE.MeshStandardMaterial).clone(); m.material = st.lamps[k]!; }
        if (m && k === "A") {
          // one halo for the stack light; it takes the colour of whichever lamp is lit
          st.glow = new THREE.SpriteMaterial({ map: this.spot, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false });
          const halo = new THREE.Sprite(st.glow); halo.scale.set(1.5, 1.5, 1); m.getWorldPosition(halo.position); model.worldToLocal(halo.position); model.add(halo);
        }
      }
      const scr = named(model, "Screen") as THREE.Mesh | null;
      if (scr) { st.screen = board(560, 200); st.screen.tex.flipY = false; scr.material = new THREE.MeshBasicMaterial({ map: st.screen.tex, toneMapped: false }); }
      for (const kind of SCREEN_KINDS) { const m = named(model, kind) as THREE.Mesh | null; if (m) st.views.push({ kind, board: this.mount(m, kind) }); }
      const tag = named(model, "Tag"); if (tag) st.top.copy(tag.position);
      const stack = named(model, "Stack"); if (stack) st.stack.copy(stack.position);
      st.belt = tiles.filter((t) => t.mid <= s + 1 && t.mid > (i ? this.at[i - 1] + 1 : -99)).map((t) => t.tex);
      this.stations.push(st);
      this.paint(st);
    });
    this.box.makeEmpty();
    for (const st of this.stations) this.box.expandByPoint(st.group.position);
    for (const p of pts) this.box.expandByPoint(new THREE.Vector3(p.x, 0, p.z));
    this.box.min.z -= 2.6; this.box.max.z += 1.9; this.box.min.x -= 0.4; this.box.max.x += 1.9;
    this.buildWorker();
  }

  /** Puts a drawing canvas on one of the model's screens (a plane named Cv* in Blender). */
  private mount(m: THREE.Mesh, kind: ScreenKind): Board {
    const [w, h] = SCREEN_SIZE[kind], b = board(w, h);
    b.tex.flipY = false; m.material = new THREE.MeshBasicMaterial({ map: b.tex, toneMapped: false }); m.castShadow = false;
    return b;
  }

  /** The Mac mini: on its plinth in front of the line, a cable in the floor to every station it runs. */
  private buildWorker() {
    const kit = this.kit.worker, group = new THREE.Group(); group.add(kit.scene); this.scene.add(group);
    let mixer: THREE.AnimationMixer | null = null;
    if (kit.clips.length) { mixer = new THREE.AnimationMixer(kit.scene); for (const clip of kit.clips) mixer.clipAction(clip).play(); mixer.timeScale = 0; }
    const ledMesh = named(kit.scene, "WorkerLed") as THREE.Mesh | null, led = ledMesh ? (ledMesh.material as THREE.MeshStandardMaterial).clone() : null;
    if (ledMesh && led) ledMesh.material = led;
    // owner 2026-12-06: the Mac mini looks like the real machine: a square body with wide round corners, 0.4 as tall as it is wide, a crisp top
    // edge, a round foot, two upright USB-C ports and a headphone jack in front, the Apple mark on the lid. Shaped here from the model's own body
    // (same place, same metal); docs/factory-kit/build_kit_v4.py builds the same shape in Blender for the next export of worker.glb.
    const body = named(kit.scene, "MacBody") as THREE.Mesh | null;
    if (body?.parent && typeof document !== "undefined") {
      const mac = body.parent, W = 1.12, H = 0.45, R = 0.25, Z0 = 0.04, B = 0.014, F = W / 2 + 0.001, yp = Z0 + H * 0.46;
      for (const o of [...mac.children]) if (/^Mac(Foot|TopRing|Usb|Jack|Vent|Port)/.test(o.name)) o.visible = false;
      const h = W / 2 - B, r = R - B, sh = new THREE.Shape();
      sh.moveTo(-h + r, -h); sh.lineTo(h - r, -h); sh.absarc(h - r, -h + r, r, -Math.PI / 2, 0, false); sh.lineTo(h, h - r); sh.absarc(h - r, h - r, r, 0, Math.PI / 2, false);
      sh.lineTo(-h + r, h); sh.absarc(-h + r, h - r, r, Math.PI / 2, Math.PI, false); sh.lineTo(-h, -h + r); sh.absarc(-h + r, -h + r, r, Math.PI, Math.PI * 1.5, false);
      const geo = new THREE.ExtrudeGeometry(sh, { depth: H - 2 * B, bevelEnabled: true, bevelThickness: B, bevelSize: B, bevelSegments: 3, curveSegments: 14 });
      geo.rotateX(-Math.PI / 2); geo.translate(0, Z0 + B, 0);
      body.geometry.dispose(); body.geometry = geo; body.position.set(0, 0, 0);
      body.material = new THREE.MeshStandardMaterial({ color: 0xe9eaed, roughness: 0.34, metalness: 0.55 }); // matte silver, as in the photo
      const dark = new THREE.MeshStandardMaterial({ color: 0x24262b, roughness: 0.55, metalness: 0.2 });
      const add = (g: THREE.BufferGeometry, x: number, y: number, z: number) => { const m = new THREE.Mesh(g, dark); m.position.set(x, y, z); mac.add(m); return m; };
      add(new THREE.CylinderGeometry(0.4, 0.4, Z0, 48), 0, Z0 / 2, 0);
      const pill = () => { const g = new THREE.CapsuleGeometry(0.015, 0.045, 4, 10); g.scale(1, 1, 0.3); return g; };
      for (const x of [-0.3, -0.19]) add(pill(), x, yp, F);
      const jack = new THREE.CylinderGeometry(0.02, 0.02, 0.01, 16); jack.rotateX(Math.PI / 2); add(jack, 0.19, yp, F);
      for (const x of [-0.27, -0.17, -0.07, 0.03]) add(pill(), x, Z0 + H * 0.55, -F);
      add(new THREE.BoxGeometry(0.09, 0.035, 0.01), 0.17, Z0 + H * 0.55, -F);
      if (ledMesh) ledMesh.position.set(0.3, yp, F);
      const cvs = document.createElement("canvas"); cvs.width = cvs.height = 256;
      const g = cvs.getContext("2d");
      if (g) {
        g.fillStyle = "#3a3d43"; g.translate(28, 28); g.scale(200 / 24, 200 / 24); g.fill(new Path2D(APPLE_PATH));
        const tex = new THREE.CanvasTexture(cvs); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
        const mark = new THREE.Mesh(new THREE.PlaneGeometry(0.36, 0.36), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 }));
        mark.rotation.x = -Math.PI / 2; mark.position.set(0, Z0 + H + 0.004, 0); mark.renderOrder = 2;
        mac.add(mark);
      }
    }
    const cv = named(kit.scene, "CvWorker") as THREE.Mesh | null, tag = named(kit.scene, "Tag");
    this.worker = { group, mixer, speed: 0, led, view: cv ? this.mount(cv, "CvWorker") : null, top: tag ? tag.position.clone() : new THREE.Vector3(0, 1.6, 0), now: { id: null, online: true, seenAgoSec: 0, busy: 0, slots: null, cpu: null, gpu: null, memUsedGb: null, memTotalGb: null, diskUsedGb: null, diskTotalGb: null, chip: null, cores: null }, doing: null, wires: [] };
    for (const to of WORKER_RUNS) {
      const mat = new THREE.MeshStandardMaterial({ color: 0x2b3038, roughness: 0.6, emissive: 0x2f8fff, emissiveIntensity: 0 });
      const mesh = new THREE.Mesh(new THREE.BufferGeometry(), mat); mesh.receiveShadow = true; this.scene.add(mesh);
      const beads = [0, 1, 2].map(() => { const b = new THREE.Mesh(new THREE.SphereGeometry(0.07, 12, 8), new THREE.MeshBasicMaterial({ color: 0x5fb0ff, toneMapped: false })); b.visible = false; this.scene.add(b); return b; });
      this.worker.wires.push({ to, mesh, mat, curve: new THREE.LineCurve3(new THREE.Vector3(), new THREE.Vector3(1, 0, 0)), beads });
    }
    this.placeWorker();
  }
  /** A wide screen has room in front of the line; a tall one keeps the front for the name tags, so the Mac mini stands behind. */
  private placeWorker() {
    const wk = this.worker; if (!wk) return;
    const side = this.portrait ? -1 : 1, mid = (this.at[3] + this.at[4]) / 2, p = this.path.at(mid), z = side * 4.35;
    wk.group.position.set(p.x, 0, z); wk.group.rotation.y = 0; // never turned round: its screen and the mark on the lid face the viewer on a tall screen too
    const lane = side * 2.95; // the cable duct runs along the walkway line
    for (const w of wk.wires) {
      const st = this.stations.find((s) => s.id === w.to)!, sx = st.group.position.x + (side > 0 ? (w.to === "parts" ? 0.95 : -0.95) : 0.2), sz = side > 0 ? 1.25 : -2.5;
      const start = new THREE.Vector3(p.x - 0.7, 0.03, side > 0 ? z - 0.93 : z + 0.8); // tall screen: the cables leave at the plinth's edge that faces the line
      const pts = [start, new THREE.Vector3(start.x, 0.03, lane), new THREE.Vector3(sx, 0.03, lane), new THREE.Vector3(sx, 0.03, sz)];
      const path = new THREE.CurvePath<THREE.Vector3>(); for (let i = 1; i < pts.length; i++) path.add(new THREE.LineCurve3(pts[i - 1], pts[i]));
      w.curve = path; w.mesh.geometry.dispose(); w.mesh.geometry = new THREE.TubeGeometry(path, 60, 0.04, 6, false);
    }
  }
  /** Is the worker alive? (its heartbeat, from the server) */
  setWorker(now: WorkerNow) { if (this.worker) { this.worker.now = now; this.drawn = -1; if (this.still && this.ready) this.frame(0, true); } }

  /** The station's own screen: its number, what it is doing, how many cases are there. */
  private paint(st: Station) {
    if (!st.screen) return;
    const { ctx: g, tex } = st.screen, w = 560, h = 200, c = hex(COL[st.light]);
    g.fillStyle = "#0c131c"; g.fillRect(0, 0, w, h);
    g.fillStyle = c; g.fillRect(0, 0, w, 14);
    g.textBaseline = "middle"; g.textAlign = "left";
    g.font = "700 120px system-ui, -apple-system, 'Segoe UI', sans-serif"; g.fillStyle = "#ffffff"; g.fillText(String(STATIONS.indexOf(st.id) + 1), 30, h / 2 + 12);
    g.font = "700 54px system-ui, -apple-system, 'Segoe UI', sans-serif"; g.fillStyle = c;
    g.fillText({ run: "RUNNING", wait: "WAITING", stop: "STOPPED", idle: "IDLE" }[st.light], 130, h / 2 - 18);
    g.font = "500 36px system-ui, -apple-system, 'Segoe UI', sans-serif"; g.fillStyle = "#9fb0c3";
    g.fillText(st.total === 1 ? "1 case" : `${st.total} cases`, 132, h / 2 + 44);
    tex.needsUpdate = true;
  }

  private makeCrate(plate: string): Crate {
    const group = this.kit.car.scene.clone(true) as THREE.Group;
    // every car keeps its own colour, picked from its plate
    let hash = 0; for (const ch of plate) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
    const paint = new THREE.Color(PAINT[hash % PAINT.length]), blink: THREE.MeshStandardMaterial[] = [];
    const own = new Map<THREE.Material, THREE.MeshStandardMaterial>();
    group.traverse((o) => {
      const m = o as THREE.Mesh; if (!m.isMesh) return;
      const name = (m.material as THREE.Material).name;
      if (name !== "CarPaint" && name !== "Indicator") return;
      let c = own.get(m.material as THREE.Material);
      if (!c) { c = (m.material as THREE.MeshStandardMaterial).clone(); own.set(m.material as THREE.Material, c); if (name === "CarPaint") c.color.copy(paint); else blink.push(c); }
      m.material = c;
    });
    // the number plate stands over the roof and always faces the viewer
    const label = board(384, 132), at = named(group, "Label");
    const sign = new THREE.Mesh(new THREE.PlaneGeometry(0.66, 0.227), new THREE.MeshBasicMaterial({ map: label.tex, toneMapped: false }));
    sign.position.set(0, at?.position.y ?? 0.66, 0); sign.renderOrder = 3; group.add(sign);
    this.scene.add(group);
    return { group, s: 0, ts: 0, target: new THREE.Vector3(), rot: 0, byPath: true, plate, state: "run", blink, mats: [...own.values()], label, sign, alert: null, seen: true, fresh: true };
  }
  private paintCrate(c: Crate) {
    // a Malaysian plate: white letters on black; the rim takes the colour of the case's state
    const { ctx: g, tex } = c.label;
    g.clearRect(0, 0, 384, 132);
    g.fillStyle = hex(COL[c.state]); g.beginPath(); g.roundRect(0, 0, 384, 132, 22); g.fill();
    g.fillStyle = "#101114"; g.beginPath(); g.roundRect(9, 9, 366, 114, 15); g.fill();
    g.fillStyle = "#ffffff"; g.textAlign = "center"; g.textBaseline = "middle";
    g.font = "800 78px 'Arial Narrow', 'Helvetica Neue', Arial, sans-serif"; g.fillText(c.plate, 192, 70, 340);
    tex.needsUpdate = true;
    // a red warning sign turns above a stuck case
    if (c.state === "stop" && !c.alert) {
      const root = this.kit.alert.scene.clone(true); root.position.y = 1.25; c.group.add(root);
      const mixer = new THREE.AnimationMixer(root); for (const clip of this.kit.alert.clips) mixer.clipAction(clip).play();
      c.alert = { root, mixer };
    } else if (c.state !== "stop" && c.alert) { c.group.remove(c.alert.root); c.alert = null; }
  }

  /** New truth from the server: every case goes to its place; cases that left the list leave the floor. */
  update(cases: FlowCase[], doneToday = 0) {
    if (!this.ready) return;
    const counts = countStations(cases, doneToday);
    for (const c of this.crates.values()) c.seen = false;
    const order: Record<FlowState, number> = { stop: 0, run: 1, wait: 2, done: 3 };
    this.stations.forEach((st, i) => {
      st.light = st.id === "ready" ? (counts[i].total ? "run" : "idle") : lightOf(counts[i]); st.total = counts[i].total; this.paint(st);
      const here = cases.filter((c) => c.station === st.id).sort((a, b) => order[a.state] - order[b.state]);
      st.plate = (here.find((c) => c.state === "run") ?? here[0])?.plate ?? null;
      here.slice(0, st.id === "ready" ? MAX_IN_DOCK : MAX_ON_BELT).forEach((fc, k) => {
        let c = this.crates.get(fc.id);
        if (!c) { c = this.makeCrate(fc.plate); this.crates.set(fc.id, c); }
        c.seen = true;
        if (c.state !== fc.state || c.fresh || c.plate !== fc.plate) { c.state = fc.state; c.plate = fc.plate; this.paintCrate(c); }
        if (st.id === "ready") {
          // parked on the dock, two to a row
          const local = st.stack.clone().add(new THREE.Vector3(-0.52 + (k % 2) * 1.04, 0, -0.5 + Math.floor(k / 2) * 0.5));
          st.group.updateMatrixWorld(); c.target.copy(st.group.localToWorld(local)); c.rot = st.group.rotation.y; c.byPath = false; c.ts = this.path.total;
        } else { const s = st.s - k * QUEUE_GAP, p = this.path.at(s); c.target.set(p.x, BELT_Y, p.z); c.rot = p.rot; c.byPath = true; c.ts = s; }
        if (c.fresh) { c.fresh = false; c.s = c.ts; c.group.position.copy(c.target); c.group.rotation.y = c.rot; }
      });
    });
    for (const [id, c] of this.crates) if (!c.seen) { this.scene.remove(c.group); c.label.tex.dispose(); c.sign.geometry.dispose(); (c.sign.material as THREE.Material).dispose(); for (const m of c.mats) m.dispose(); this.crates.delete(id); }
    // what the Mac mini is doing right now: the first case that is moving at one of its stations
    if (this.worker) { const busy = cases.find((c) => c.state === "run" && WORKER_RUNS.includes(c.station)); this.worker.doing = busy ? `${busy.plate} · ${STATION_LABEL[busy.station].name}` : null; }
    this.drawn = -1;
    if (this.still) this.frame(0, true);
  }

  resize() {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    const was = this.portrait; this.portrait = h > w * 1.05;
    if (was !== this.portrait) this.placeWorker();
    this.fit(w / h);
    if (this.still && this.ready) this.frame(0, true);
  }

  /** Looks down at the floor from a corner and zooms until the whole line fills the canvas, whatever its shape. */
  private fit(aspect: number) {
    if (this.box.isEmpty()) return;
    const centre = this.box.getCenter(new THREE.Vector3());
    // a wide screen sees the line run left to right; a tall one turns it to run up the screen
    const dir = this.sideTags ? new THREE.Vector3(-1, 1.1, 0.12) : new THREE.Vector3(-0.85, 0.85, 1);
    dir.applyAxisAngle(new THREE.Vector3(0, 1, 0), this.azimuth).normalize();
    this.cam.position.copy(centre).addScaledVector(dir, 90); this.cam.up.set(0, 1, 0); this.cam.lookAt(centre); this.cam.updateMatrixWorld();
    const inv = this.cam.matrixWorldInverse.copy(this.cam.matrixWorld).invert();
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    // fit to what really stands on the floor (each station's own footprint, the Mac mini's), not to one big box around it all
    const v = new THREE.Vector3(), tagRoom = this.sideTags ? 5.2 : 0; // tall screens: the name tags stand beside the machines
    const see = (x: number, y: number, z: number) => { v.set(x, y, z).applyMatrix4(inv); x0 = Math.min(x0, v.x); x1 = Math.max(x1, v.x); y0 = Math.min(y0, v.y); y1 = Math.max(y1, v.y); };
    for (const st of this.stations) { const p = st.group.position; for (const dx of [-2.3, 2.3]) for (const y of [0, 3.4]) for (const dz of [-2.6, 2.9 + tagRoom]) see(p.x + dx, y, p.z + dz); }
    for (const p of this.path.pts) see(p.x, 1, p.z);
    if (this.worker) { const p = this.worker.group.position; for (const dx of [-1.8, 1.8]) for (const y of [0, 2.4]) for (const dz of [-1.3, 1.3]) see(p.x + dx, y, p.z + dz); }
    if (!this.sideTags) y1 += 0.9; // room for the name tags above the machines
    const cw = x1 - x0, ch = y1 - y0;
    this.view = { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, half: Math.max(ch / 2, cw / 2 / aspect) * 1.03 };
    this.applyView(aspect);
  }
  /** The whole line, or (focus) eased in on one station. */
  private applyView(aspect: number) {
    let { cx, cy, half } = this.view;
    const f = this.focus;
    if (f.id && f.k > 0.001) {
      const at = f.id === "worker" ? this.worker!.group : this.stations.find((s) => s.id === f.id)!.group;
      const v = new THREE.Vector3(0, f.id === "worker" ? 1.0 : 1.4, 0); at.localToWorld(v).applyMatrix4(this.cam.matrixWorldInverse);
      const e = f.k * f.k * (3 - 2 * f.k), zoom = Math.min(half, aspect > 1 ? 2.5 : 2.9 / aspect);
      cx += (v.x - cx) * e; cy += (v.y - cy) * e; half += (zoom - half) * e;
    }
    // the viewer's own zoom and move (wheel, drag, the + and - buttons) come on top
    half /= this.user.zoom; cx += this.user.x; cy += this.user.y;
    this.cam.left = cx - half * aspect; this.cam.right = cx + half * aspect; this.cam.top = cy + half; this.cam.bottom = cy - half;
    this.cam.updateProjectionMatrix();
  }
  private user = { x: 0, y: 0, zoom: 1 };
  private get aspect() { return this.canvas.clientWidth / Math.max(1, this.canvas.clientHeight); }
  private moved() { const lim = this.view.half; this.user.x = Math.max(-lim * this.aspect, Math.min(lim * this.aspect, this.user.x)); this.user.y = Math.max(-lim, Math.min(lim, this.user.y)); this.applyView(this.aspect); this.drawn = -1; if (this.still && this.ready) this.frame(0, true); }
  /** How far the viewer has zoomed in (1 = the whole line). */
  get zoom() { return this.user.zoom; }
  /** Has the viewer zoomed or dragged the picture away from the whole line? (Reset is offered then.) */
  get changed() { return this.user.zoom > 1.001 || Math.abs(this.user.x) > 1e-3 || Math.abs(this.user.y) > 1e-3; }
  /** Zoom by a factor, keeping the point under the pointer (canvas pixels; default: the middle) where it is. */
  zoomBy(factor: number, px?: number, py?: number) {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight; if (!w || !h) return;
    const next = Math.max(1, Math.min(8, this.user.zoom * factor)), f = next / this.user.zoom; if (f === 1) return;
    const cx = (this.cam.left + this.cam.right) / 2, cy = (this.cam.top + this.cam.bottom) / 2;
    const vx = this.cam.left + ((px ?? w / 2) / w) * (this.cam.right - this.cam.left), vy = this.cam.top - ((py ?? h / 2) / h) * (this.cam.top - this.cam.bottom);
    this.user.zoom = next; this.user.x += (vx - cx) * (1 - 1 / f); this.user.y += (vy - cy) * (1 - 1 / f);
    if (next === 1) { this.user.x = 0; this.user.y = 0; }
    this.moved();
  }
  /** Move the picture by a drag of this many canvas pixels. */
  panBy(dx: number, dy: number) {
    const w = this.canvas.clientWidth, h = this.canvas.clientHeight; if (!w || !h) return;
    this.user.x -= dx * (this.cam.right - this.cam.left) / w; this.user.y += dy * (this.cam.top - this.cam.bottom) / h; this.moved();
  }
  /** Back to the whole line. */
  resetView() { this.user = { x: 0, y: 0, zoom: 1 }; this.moved(); }
  /** Zoom in on one station (null: back to the whole line). */
  setFocus(id: StationId | "worker" | null) { // (still: only once the models are in; before that there is nothing to aim at)
    // from one target straight to another: start the move again, or the camera would stay on the first one
    if (id && this.focus.id && id !== this.focus.id) this.focus.k = Math.min(this.focus.k, 0.5);
    if (id) this.user = { x: 0, y: 0, zoom: 1 }; // a picked step is framed by the page itself
    if (id) this.focus.id = id; this.focusWant = id ? 1 : 0; if (this.still && this.ready) { this.focus.k = this.focusWant; if (!id) this.focus.id = null; this.applyView(this.canvas.clientWidth / Math.max(1, this.canvas.clientHeight)); this.frame(0, true); } }
  private focusWant = 0;

  private frame = (now: number, once = false) => {
    const dt = Math.min(0.05, this.last ? (now - this.last) / 1000 : 0.016); this.last = now; this.clock += dt;
    const t = this.clock, live = !this.still;
    if (live && Math.abs(this.focusWant - this.focus.k) > 0.001) {
      this.focus.k += Math.sign(this.focusWant - this.focus.k) * Math.min(Math.abs(this.focusWant - this.focus.k), dt * 1.8);
      if (this.focus.k <= 0.001) this.focus.id = null;
      this.applyView(this.canvas.clientWidth / Math.max(1, this.canvas.clientHeight));
    }
    for (const st of this.stations) {
      const run = st.light === "run" && live;
      // the machine runs up and winds down, it does not snap
      st.speed += ((run ? 1 : 0) - st.speed) * Math.min(1, dt * 2.5);
      if (st.mixer) { st.mixer.timeScale = st.speed; if (live) st.mixer.update(dt); }
      const blink = live ? (Math.sin(t * 8) > 0 ? 1 : 0.05) : 1, breathe = live ? 0.75 + 0.25 * Math.sin(t * 2.2) : 1;
      const on = { G: st.light === "run" ? 1 : 0, A: st.light === "wait" ? breathe : 0, R: st.light === "stop" ? blink : 0 };
      for (const k of ["G", "A", "R"] as const) {
        const m = st.lamps[k]; if (!m) continue;
        const c = k === "G" ? COL.run : k === "A" ? COL.wait : COL.stop;
        m.emissive.set(c); m.emissiveIntensity = on[k] * 3.2; m.color.set(on[k] > 0.2 ? c : k === "G" ? 0x0d4526 : k === "A" ? 0x5c430c : 0x5a1512);
      }
      const lit = st.light === "idle" ? 0 : st.light === "stop" ? 0.3 + 0.5 * (live ? 0.5 + 0.5 * Math.sin(t * 5) : 1) : st.light === "wait" ? 0.42 * breathe : 0.3;
      st.pool.color.set(COL[st.light]); st.pool.opacity += (lit - st.pool.opacity) * (live ? Math.min(1, dt * 6) : 1);
      if (st.glow) { st.glow.color.set(COL[st.light]); st.glow.opacity = st.light === "idle" ? 0 : st.light === "stop" ? blink * 0.9 : st.light === "wait" ? breathe * 0.7 : 0.6; }
      if (live && st.speed > 0.01) for (const b of st.belt) b.offset.x = (b.offset.x - dt * 0.5 * st.speed) % 1;
    }
    this.screens(t, live);
    this.workerFrame(t, dt, live);
    const face = this.cam.quaternion, inv = new THREE.Quaternion();
    for (const c of this.crates.values()) {
      if (c.alert && live) c.alert.mixer.update(dt);
      c.sign.quaternion.copy(inv.setFromAxisAngle(UP, -c.group.rotation.y)).multiply(face);
      const haz = c.state === "stop" ? (live ? (Math.sin(t * 9) > 0 ? 1 : 0) : 1) : 0; // hazard lights on a stuck car
      for (const m of c.blink) { m.emissive.set(0xff9d00); m.emissiveIntensity = haz * 3; }
      if (!live) { c.s = c.ts; c.group.position.copy(c.target); c.group.rotation.y = c.rot; continue; }
      const gap = c.ts - c.s;
      if (c.byPath && Math.abs(gap) > 0.004) {
        // ride the belt to the next station: quick in the open, easing in to a stop
        c.s += Math.sign(gap) * Math.min(Math.abs(gap), dt * Math.min(3.4, 0.5 + Math.abs(gap) * 2.4));
        const p = this.path.at(c.s); c.group.position.set(p.x, BELT_Y, p.z); c.group.rotation.y = p.rot;
      } else if (!c.byPath && c.s < c.ts - 0.004) {
        // the last leg: to the end of the belt, then lifted over to its parking bay
        c.s += Math.min(c.ts - c.s, dt * 3.2);
        const p = this.path.at(c.s); c.group.position.set(p.x, BELT_Y, p.z); c.group.rotation.y = p.rot;
      } else {
        const d = c.group.position.distanceTo(c.target);
        if (d > 0.01) {
          const flat = Math.hypot(c.group.position.x - c.target.x, c.group.position.z - c.target.z);
          c.group.position.x += (c.target.x - c.group.position.x) * Math.min(1, dt * 3.2); c.group.position.z += (c.target.z - c.group.position.z) * Math.min(1, dt * 3.2);
          const wantY = c.target.y + Math.min(0.7, flat * 0.9); // an arc: up, across, down
          c.group.position.y += (wantY - c.group.position.y) * Math.min(1, dt * 5);
        } else c.group.position.copy(c.target);
        c.group.rotation.y += (c.rot - c.group.rotation.y) * Math.min(1, dt * 4);
        if (c.state === "stop") c.group.position.x += Math.sin(t * 38) * 0.004; // a stuck case trembles
      }
    }
    this.renderer.render(this.scene, this.cam);
    if (this.onFrame) {
      const w = this.canvas.clientWidth, h = this.canvas.clientHeight, v = new THREE.Vector3(), side = this.sideTags && this.focus.k < 0.5, zoomed = this.focus.k > 0.5, left = !this.portrait && this.focus.k < 0.5; // the line climbs to the right, so a tag leans left, over empty floor
      const wk = this.worker, extra: Anchor[] = [];
      if (wk) {
        // the Mac mini's tag hangs below it, to the right, so it never covers the machine or the line behind it
        v.copy(wk.top); wk.group.localToWorld(v).project(this.cam); const ty = (-v.y * 0.5 + 0.5) * h;
        v.set(wk.top.x, 0.3, wk.top.z); wk.group.localToWorld(v).project(this.cam); const u = Math.abs((-v.y * 0.5 + 0.5) * h - ty);
        extra.push({ id: "worker", x: (v.x * 0.5 + 0.5) * w + (this.portrait ? 0 : u * 0.75), y: (-v.y * 0.5 + 0.5) * h + u * (this.portrait ? 0.8 : 0.55), side: this.portrait, left: false, below: true, off: Math.abs(v.x) > 0.96 || Math.abs(v.y) > 1 || (zoomed && (Math.abs(v.x) > 0.8 || v.y > 0.84)) });
      }
      this.onFrame(this.stations.map((st): Anchor => {
        if (side) v.set(0, st.id === "ready" ? 0.6 : 1.5, st.id === "ready" ? 1.5 : 1.75); else v.copy(st.top);
        st.group.localToWorld(v).project(this.cam);
        return { id: st.id, x: (v.x * 0.5 + 0.5) * w, y: (-v.y * 0.5 + 0.5) * h, side, left: left && st.id !== "ready", off: Math.abs(v.x) > 0.96 || Math.abs(v.y) > 1 || (zoomed && (Math.abs(v.x) > 0.8 || v.y > 0.84)) };
      }).concat(extra));
    }
    if (this.running && !once) this.raf = requestAnimationFrame(this.frame);
  };

  /** Redraws the floor's screens: a few times a second while live, once when frozen. */
  private screens(t: number, live: boolean) {
    const beat = live ? Math.floor(t * 6) : 0;
    if (beat === this.drawn) return;
    this.drawn = beat;
    const tt = live ? t : 3.4;
    for (const st of this.stations) for (const v of st.views) {
      const info: ScreenInfo = { light: st.light, plate: st.plate, count: st.total };
      drawScreen(v.kind, v.board.ctx, tt, info); v.board.tex.needsUpdate = true;
    }
    const wk = this.worker;
    if (wk?.view) { drawScreen("CvWorker", wk.view.ctx, tt, { light: wk.now.online ? "run" : "stop", plate: null, count: 0, worker: { ...wk.now, doing: wk.doing } }); wk.view.tex.needsUpdate = true; }
  }
  /** The Mac mini's light, its turning ring, and the pulses that run down a cable to a station it is working at. */
  private workerFrame(t: number, dt: number, live: boolean) {
    const wk = this.worker; if (!wk) return;
    const on = wk.now.online, busy = on && !!wk.doing;
    wk.speed += ((on && live ? (busy ? 1 : 0.25) : 0) - wk.speed) * Math.min(1, dt * 2.5);
    if (wk.mixer) { wk.mixer.timeScale = wk.speed; if (live) wk.mixer.update(dt); }
    if (wk.led) { const c = on ? COL.run : COL.stop, k = on ? 0.7 + 0.3 * Math.sin(t * 3) : live ? (Math.sin(t * 8) > 0 ? 1 : 0.1) : 1; wk.led.color.set(c); wk.led.emissive.set(c); wk.led.emissiveIntensity = 3 * k; }
    for (const w of wk.wires) {
      const st = this.stations.find((s) => s.id === w.to)!, flowing = on && st.light === "run";
      w.mat.emissive.set(on ? 0x2f8fff : COL.stop); w.mat.emissiveIntensity = on ? (flowing ? 0.55 : 0.08) : 0.5;
      w.beads.forEach((b, i) => {
        b.visible = flowing;
        if (flowing) { const u = ((live ? t : 1.3) * 0.22 + i / w.beads.length) % 1; b.position.copy(w.curve.getPointAt(u)); b.position.y = 0.09; }
      });
    }
  }

  start() { if (this.still) { if (this.ready) this.frame(0, true); return; } if (this.running) return; this.running = true; this.last = 0; this.raf = requestAnimationFrame(this.frame); }
  stop() { this.running = false; cancelAnimationFrame(this.raf); }
  /** For filming: advance the whole floor by dt seconds and draw one frame, without the browser's clock. */
  step(dt: number) { this.fake += dt * 1000; this.last = this.fake - dt * 1000; this.frame(this.fake, true); }
  private fake = 1000;
  /** For filming and tests: put every loop at this second and draw once. */
  seek(sec: number) { for (const st of this.stations) if (st.mixer) { st.mixer.timeScale = 1; st.mixer.setTime(sec); } this.clock = sec; this.drawn = -1; this.frame(0, true); }
  /** Drag to look around: turns the camera about the floor. */
  turn(rad: number) { this.azimuth = Math.max(-1.2, Math.min(1.2, this.azimuth + rad)); this.fit(this.canvas.clientWidth / Math.max(1, this.canvas.clientHeight)); if (this.still) this.frame(0, true); }
  dispose() {
    this.stop();
    this.scene.traverse((o) => { const m = o as THREE.Mesh; if (m.isMesh) { m.geometry.dispose(); const mats = Array.isArray(m.material) ? m.material : [m.material]; for (const x of mats) { (x as THREE.MeshStandardMaterial).map?.dispose(); x.dispose(); } } });
    this.scene.environment?.dispose();
    this.renderer.dispose();
  }
}
