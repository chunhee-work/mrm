import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { FXAAShader } from "three/addons/shaders/FXAAShader.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/addons/libs/meshopt_decoder.module.js";
import { BOT_R, buildBot, type Face } from "./bot";
import { buildFaceBot } from "./bot-face";
import { buildCar, CAR_FILE, CAR_FILE_SMALL, soundNormals } from "./car";
import { buildAnswer } from "./answer";
import { buildCarried } from "./carry";
import { buildConsole, type Viewer } from "./console";
import { buildForm } from "./form";
import { capSurfaces, ditherOutput, guardBloom, guardMirror, guardOutput } from "./hdr";
import { buildLamps } from "./lamps";
import { buildLogo } from "./logo";
import { light, LOOKS, type LookName } from "./looks";
import { clamp01, lerp, pulse, seg, smooth, softMin } from "./math";
import { buildOutlines } from "./outlines";
import { keepReflections } from "./reflections";
import { buildEnvironment, buildRoom } from "./room";
import { buildSheet } from "./scan";
import { KEYED, ROWS, SCANNED, SCAN_FROM, SCAN_REST, acrossStill, amberAt, apartAt, carLightAt, carriedAt, clearOf, closingAt, fieldFor, flashAt, formGoneAt, formUpAt, headingAt, lampsAt, levelAt, ringAt, scanAhead, scanAt, scanLight, settledAt, shots, signedAt, squeezeFor, tickedAt, typedAt, viewAt, wordAt, type Frame, type View } from "./stage";
import { buildSurface } from "./surface";

/**
 * The studio, as one function of `t`:
 *   0     the car at rest on its turntable, the scan ball waiting beside it
 *   0.2   Upload     the case file flies into the machine; the ball watches it go in
 *   0.45  Scan       one slow pass of a thin sheet of light, from the tail to the damaged front corner
 *   0.7   Autopilot  the damaged parts have turned amber, the car has come apart in one full turn, and the parts are keyed row by row on a glass form
 *   1     Done       the car is whole again and faces you, lamps on; the ball flies into the logo and becomes its "o"
 * The numbers of the story (cameras, turntable, scan, timing) are in stage.ts, the numbers of the mood (light, paint,
 * colours) in looks.ts. `render(time)` adds only idle motion: a breath of camera drift and, once the page has stopped
 * moving, a slow rise and fall of everything that is in the air. Pass 0 for a still.
 */

/** Which ball flies in the bay: the black lens ball (a scanned model) or the white ball with a face (drawn in code). */
export type BotLook = "lens" | "face";
export const BOT_LOOK: BotLook = "face";
export type BayOptions = {
  mobile: boolean;
  bot?: BotLook;
  look?: LookName;
  /** the picture behind the account pages, shown there as its negative: a scene of its own, see ink.ts */
  ink?: boolean;
};
/** Where the page keeps the logo's place at the ending, in canvas pixels: the middle and width of the wordmark, and the middle and height of the whole block of words under it. */
export type Dock = { cx: number; cy: number; w: number; by: number; bh: number };
export type BayBoxes = Record<"car" | "form" | "ball" | "machine", Frame | []>;
export type Bay = {
  setProgress(t: number): void;
  setDock(d: Dock | null): void;
  /** where the viewer's mouse is in the frame, -1..1 each way (right and up are positive); the head lamps lean after it at the ending */
  setPointer(x: number, y: number): void;
  /** turn the turntable by hand, in radians, on top of where the page has it */
  setSpin(rad: number): void;
  /** (account pages) the ball leaves the turntable and drifts round the car, `rad` radians from its place */
  setBotDrift(rad: number): void;
  /** where the ball is in the frame, as fractions of its width and height from the top left */
  botAt(): [number, number];
  /** where things show in the frame: left, top, right, bottom as fractions of it; empty when a thing is not there */
  boxes(): BayBoxes;
  render(timeMs: number): void;
  resize(): void;
  /**
   * A still picture stood in for the room until now, `shape` times as wide as it is high (its drawn-out sides left out), and gives way to it in
   * the next moments. The ball starts where that picture has it and glides to its place in this window: there are never two of them.
   */
  follow?(shape: number): void;
  /** how sharp the picture is, 0 to 2, and when: see pace.ts. False when that changes nothing. */
  sharpen(step: number): boolean;
  /** drop one step of quality; false when there is nothing left to drop */
  degrade(): boolean;
  dispose(): void;
};

const TAU = Math.PI * 2;
const RAD = Math.PI / 180;
/** the light the floor throws up at the car once the head lamps are on: warm, and only for what is matt */
const BOUNCE = new THREE.Color().setRGB(5, 4.8, 4.5);
/** things on this layer are seen by the viewer but not by the floor's mirror */
const ABOVE = 1;

type Spot = { x: number; y: number; depth: number };
// where the ball waits in the frame (in a narrower window: in the picture, see levelAt), and how far from the viewer: at the hero, over the machine, at the end of its scan, beside the form
const BALL_WIDE = { rest: { x: 0.13, y: 0.5, depth: 5.7 }, watch: { x: 0.55, y: 0.25, depth: 6.6 }, perch: { x: 0.46, y: 0.24 }, desk: { x: 0.662, y: 0.2, depth: 3.3 }, deskSize: 0.46 };
/** and over the machine on a phone on its side: there the words begin beside it, and close to them it would read as a dot in front of the line */
const WATCH_LOW = 0.49;
const BALL_TALL: typeof BALL_WIDE = { rest: { x: 0.17, y: 0.46, depth: 8.6 }, watch: { x: 0.86, y: 0.635, depth: 5.9 }, perch: { x: 0.26, y: 0.42 }, desk: { x: 0.88, y: 0.3, depth: 3.3 }, deskSize: 0.22 };
// the claim form's place in the frame, metres from the viewer, and how far it is turned toward the car
const FORM_WIDE = { frame: [0.72, 0.15, 0.965, 0.88] as Frame, depth: 3.3, yaw: -0.13 };
const FORM_TALL: typeof FORM_WIDE = { frame: [0.03, 0.655, 0.97, 0.885], depth: 3.3, yaw: 0 };
/** where the ball sets out from on its scan, in the car's space: over the tail, on the viewer's side */
const SET_OUT = new THREE.Vector3(SCAN_FROM, 1.95, -1.3);
const DOCK_DEPTH = 2.6;
/** how much of the top of the frame the page's menu bar covers, in pixels */
const MENU = 46;
/** how much of the bottom of the frame is left to the page's round chat button, with a little air over it, in pixels */
const CORNER = 84;
/** how far to the right the ball may stand while it scans, in fractions of the frame */
const EDGE = 0.955;
/** After a still picture has given way to the live room, in ms: how long the two lie over each other (the page's own fade), how long the ball then takes to its place, and until the idle motion is up */
const FADE = 700, GLIDE = 1400, AWAKE = 2000;
/** How many pixels are drawn: what a middling graphics chip does comfortably, and what a quick one gets (a 4K screen, a new phone). `most` is for each css pixel. */
const PIXELS = {
  wide: { usual: { most: 2, all: 3.6e6 }, sharp: { most: 3, all: 8.3e6 } },
  small: { usual: { most: 1.5, all: 3.6e6 }, sharp: { most: 2.5, all: 2.1e6 } },
};

export async function createBay(canvas: HTMLCanvasElement, opts: BayOptions): Promise<Bay> {
  if (opts.ink) return (await import("./ink")).createInkBay(canvas);
  const narrow = opts.mobile;
  // a phone on its side shows the wide picture, but it is still a phone: it gets the lighter drawing
  const small = narrow || window.matchMedia("(pointer: coarse) and (max-height: 500px)").matches;
  const look = LOOKS[opts.look ?? "night"];
  const faceBot = (opts.bot ?? BOT_LOOK) === "face";
  // the models and the picture of the case file come first: without them there is no scene, and the caller shows the stills instead
  const loader = new GLTFLoader();
  loader.setMeshoptDecoder(MeshoptDecoder);
  const [carFile, botFile, casefile, casefileHero] = await Promise.all([
    loader.loadAsync(small ? CAR_FILE_SMALL : CAR_FILE),
    faceBot ? Promise.resolve(null) : loader.loadAsync("/landing/bot.glb"),
    new THREE.TextureLoader().loadAsync("/landing/casefile.webp"),
    new THREE.TextureLoader().loadAsync("/landing/casefile-hero.webp"),
  ]);

  capSurfaces();
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, powerPreference: "high-performance" });
  const pixels = PIXELS[small ? "small" : "wide"];
  let sharp = 0; // 2: drawn at the screen's own dots, see pace.ts
  let steps = 0; // how often the picture had to be made lighter
  /** drawn pixels for each css pixel of a frame that size */
  const ratioOf = (w: number, h: number, kind: "usual" | "sharp") =>
    Math.max(1, Math.min(window.devicePixelRatio || 1, steps > 0 ? 1 : pixels[kind].most, Math.sqrt(pixels[kind].all / (w * h))));
  renderer.setClearColor(light(look.wall.color), 1);
  renderer.toneMapping = look.picture.tone;
  renderer.toneMappingExposure = look.picture.exposure;

  const scene = new THREE.Scene();
  const mirrored = keepReflections(canvas, scene, () => buildEnvironment(renderer, look.studio), () => render(lastTime));
  const env = mirrored.texture;
  scene.environmentIntensity = look.studio.light;
  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 80);
  camera.layers.enable(ABOVE);

  // ── lights: the soft boxes in the reflections do nearly all of it; these only lift what does not shine
  const sky = new THREE.HemisphereLight(look.lights.sky, look.lights.ground, look.lights.fill);
  const ground = sky.groundColor.clone();
  const key = new THREE.DirectionalLight(look.lights.keyColor, look.lights.key);
  key.position.set(...look.lights.keyAt);
  // a lamp that never comes on still costs every pixel of the car, so one the look has no use for is not there at all
  key.visible = look.lights.key > 0;
  // one lamp in front of the logo, at the end. It does not reach the car: there it would be a white point in the badge
  const spare = new THREE.PointLight(0xffffff, 0, 4, 1.6);
  scene.add(sky, key, spare);

  // ── things
  const surface = buildSurface(look);
  const answer = buildAnswer(surface.dress);
  const car = buildCar(carFile, { finishes: look.car, surface: answer.dress, up: look.lamps.up, mend: true });
  scene.add(car.group);
  for (const p of car.damaged) {
    p.mesh.geometry.computeBoundingBox();
    const { min, max } = p.mesh.geometry.boundingBox!;
    surface.reach(p.name, p.home.x + min.x, p.home.x + max.x);
  }
  for (const m of car.materials) if (m.inside) surface.inside(m.material);
  const skins = car.materials.map((m) => m.material);
  // the lenses of the head lamps: while the light is with the machine they are dark glass, and only the line of light round them shows
  const lenses = car.materials.filter((m) => m.finish === "headGlow").map((m) => m.material);
  if (car.frame && !car.frameFits) car.frame.traverse((o) => {
    const m = (o as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined;
    if (!m) return;
    m.color.copy(light(look.frame.color));
    skins.push(m);
  });
  const inside = skins.map((m) => car.materials.some((x) => x.material === m && x.inside));
  const shine = skins.map((m) => (car.materials.some((x) => x.material === m) ? 1 : look.frame.light));
  for (const m of skins) m.envMap = env;
  const frameScale = car.frame ? car.frame.scale.x : 1;
  const outlines = buildOutlines(car.parts, { width: look.lines.width, feather: look.lines.feather, color: light(look.lines.color), warm: light(look.lines.warm), add: look.picture.blend === "add" }, ABOVE);
  answer.hang(car.damaged, light(look.lines.warm));
  // under the engine of the closed car: without it the green line on the floor behind the car shows for a moment through the lowest slot of the grille
  const tray = new THREE.Mesh(new THREE.PlaneGeometry(1.2, 0.35), new THREE.MeshBasicMaterial({ color: 0 }));
  tray.position.set(1.2, 0.325, 0);
  tray.rotation.y = Math.PI / 2;
  tray.layers.set(ABOVE);
  car.group.add(tray);
  const wheel = (n: string) => car.parts.find((p) => p.name === n)?.home ?? new THREE.Vector3();
  const front = wheel("wheelFL"), rear = wheel("wheelRL");
  const room = buildRoom(look, { foot: [1.95, 0.72], wheels: [(front.x + rear.x) / 2, (front.x - rear.x) / 2, Math.abs(front.z)] }, narrow, !small);
  surface.hubs(front, rear);
  scene.add(room.group);
  const machine = buildConsole(narrow, casefile, casefileHero, look, env, ABOVE);
  scene.add(machine.group);
  const form = buildForm(look, narrow, ABOVE);
  scene.add(form.group);
  const bot = botFile ? buildBot(botFile) : buildFaceBot({ look: look.ball, env });
  bot.group.matrixAutoUpdate = false; // see roundOff()
  scene.add(bot.group);
  bot.light.visible = look.ball.light + look.scan.lamp > 0;
  if (!faceBot) scene.add(bot.key);
  car.open(false); // the fan ends on the skin of the shut car
  const sheet = buildSheet(car.parts, look);
  sheet.mesh.traverse((o) => o.layers.set(ABOVE));
  car.group.add(sheet.mesh);
  const carried = car.damaged.map(() => buildCarried(look));
  for (const c of carried) { c.mesh.renderOrder = 24; c.mesh.layers.set(ABOVE); scene.add(c.mesh); }
  const lamps = buildLamps(scene, car, look, ABOVE);
  // the logo, for the ending: the wordmark as a solid thing in the room. Its "o" is the ball itself (the lens ball gets a ring to sit in)
  const logo = buildLogo({ ring: !faceBot, look: look.logo, env });
  logo.group.traverse((o) => o.layers.set(ABOVE));
  scene.add(logo.group);
  // parts that stand on the floor slide; everything else is in the air and breathes
  const floats = car.parts.map((p) => !/^(wheel|brake|under)/.test(p.name));

  // every mesh in the room, once it has its final normals: no point is left without a direction
  scene.traverse((o) => { const g = (o as THREE.Mesh).geometry; if (g && g.isBufferGeometry) soundNormals(g); });

  // ── post
  const size = new THREE.Vector2();
  const target = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType });
  const composer = new EffectComposer(renderer, target);
  // Only the buffer the scene is drawn into smooths its edges. The passes after it have none to smooth, and four samples for each pixel are most of the memory.
  const drawn = composer.renderTarget2;
  drawn.samples = small ? 0 : 4;
  composer.addPass(new RenderPass(scene, camera));
  const { strength, radius, threshold } = look.picture.bloom;
  const bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), strength, radius, threshold);
  composer.addPass(bloom);
  const output = new OutputPass();
  composer.addPass(output);
  // a phone starts without the graphics card's own smoothing of edges: there one cheap pass over the finished picture does it, until the phone has shown what it can do
  const edges = small ? new ShaderPass(FXAAShader) : null;
  if (edges) composer.addPass(edges);
  // one pixel that is not a number must stay one pixel: see hdr.ts
  guardBloom(bloom);
  guardOutput(output);
  ditherOutput(output);
  if (room.reflector) {
    guardMirror(room.reflector);
    // the mirror draws the whole car a second time, and small and soft: what stands deep in the open car is left out of it
    const draw = room.reflector.onBeforeRender;
    room.reflector.onBeforeRender = (...to) => {
      const was = rims.map((m) => m.envMapIntensity);
      for (const m of rims) m.envMapIntensity *= rimsBelow;
      car.below(true); draw(...to); car.below(false);
      rims.forEach((m, i) => { m.envMapIntensity = was[i]; });
    };
  }

  /** how much of the wheels' bright metal the floor mirrors: seen from low in front, their inner rims stand in it as two small flames */
  let rimsBelow = 1;
  const rims = car.materials.filter((m) => /alloy/i.test(m.finish)).map((m) => m.material);
  const spots = narrow ? BALL_TALL : BALL_WIDE;
  const watch: Spot = { ...spots.watch };
  /** how far the window is a phone on its side, so low that the words reach down to the car */
  let low = 0;
  const formAt = narrow ? FORM_TALL : FORM_WIDE;
  let cur: View = viewAt(0, narrow);
  const va = new THREE.Vector3(), vb = new THREE.Vector3(), vc = new THREE.Vector3(), ve = new THREE.Vector3();
  const right = new THREE.Vector3(), up = new THREE.Vector3(), fwd = new THREE.Vector3();
  const ball = new THREE.Vector3(), desk = new THREE.Vector3(), formMid = new THREE.Vector3(), gaze = new THREE.Vector3(), aimed = new THREE.Vector3();
  /** where the scan light leaves the ball: the middle of its face */
  const muzzle = new THREE.Vector3();
  const ballToCar = new THREE.Matrix4();
  /** where the ball stops at the end of its scan, in the car's space; and where in the frame it leaves the car from */
  const perch = new THREE.Vector3(SCAN_REST, 1.9, -0.9);
  const left: Spot = { x: 0.46, y: 0.24, depth: 5 }, leftAim = new THREE.Vector3(0, -1, 0);
  /** where in the frame it is on its way over the logo */
  const hop: Spot = { x: 0, y: 0, depth: 1 };
  /** where a part's light sets out from */
  const from: Spot = { x: 0, y: 0, depth: 1 };
  const slot = machine.slotWorld(new THREE.Vector3());
  const headQ = new THREE.Quaternion(), squash = new THREE.Matrix4();
  const yawQ = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), formAt.yaw);
  const way: [THREE.Vector3, THREE.Vector3, THREE.Vector3, THREE.Vector3] = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  let dock: Dock | null = null;
  let W = 1, H = 1;
  let t = 0;
  // the viewer's mouse in the frame, and the same thing eased: the lamps lean after it, they do not jump
  const aimTo = new THREE.Vector2(), aim = new THREE.Vector2();
  let moved = true;
  let lastMove = 0, lastTime = 0, breath = 0;
  /** how long the room has been live, in ms; and the shape of the still picture that stood in for it (0: there was none) */
  let since = 0, pictured = 0;
  /** 0 at the first live frame, which is as still as the picture before it, then up to 1; and how much of the ball's way from its place in that picture is still ahead of it */
  let awake = 1, behind = 0;
  let handSpin = 0;

  function setProgress(tt: number) {
    const next = clamp01(tt);
    if (Math.abs(next - t) > 2e-5) moved = true;
    t = next;
    cur = viewAt(t, narrow);
  }

  /** Points the camera at a moment of the page: the frame a wide or a tall window sees, with the picture slid to its place in it. */
  function aimCamera(v: View, dx = 0, dy = 0) {
    camera.position.set(v.pos[0] + dx, v.pos[1] + dy, v.pos[2]);
    camera.aspect = W / H;
    camera.fov = fieldFor(v.fov, camera.aspect, narrow);
    camera.lookAt(...v.look);
    // slide the picture inside the frame without bending its perspective
    camera.setViewOffset(W, H, -v.shift[0] * W, -v.shift[1] * H, W, H);
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld(true);
    right.setFromMatrixColumn(camera.matrixWorld, 0);
    up.setFromMatrixColumn(camera.matrixWorld, 1);
    fwd.setFromMatrixColumn(camera.matrixWorld, 2).negate();
  }
  /** how tall the frame is, `depth` metres in front of the viewer */
  const tall = (depth: number) => 2 * depth * Math.tan((camera.fov * RAD) / 2);
  /** The point `depth` metres in front of the viewer that shows at (fx, fy) of the frame (0..1, from the top left). */
  function inFrame(fx: number, fy: number, depth: number, out: THREE.Vector3) {
    const h = tall(depth);
    return out.copy(camera.position)
      .addScaledVector(fwd, depth)
      .addScaledVector(right, (fx - 0.5 - cur.shift[0]) * h * (W / H))
      .addScaledVector(up, -(fy - 0.5 - cur.shift[1]) * h);
  }
  /** The other way round: where a point of the room shows in the frame, and how far away it is. */
  function spotOf(p: THREE.Vector3, out: Spot) {
    out.depth = vc.copy(p).sub(camera.position).dot(fwd);
    vc.copy(p).project(camera);
    out.x = 0.5 + vc.x * 0.5; out.y = 0.5 - vc.y * 0.5;
  }
  const spot = (s: Spot, out: THREE.Vector3) => inFrame(s.x, s.y, s.depth, out);
  /** a height in the frame, as the picture was composed */
  const level = (y: number) => levelAt(y, 0.5 + cur.shift[1], squeezeFor(W / H, narrow));
  const stand = (s: Spot, out: THREE.Vector3) => inFrame(s.x, level(s.y), s.depth, out);
  const viewer: Viewer = { at: inFrame, tall, squeeze: 1, middle: 0.5, quat: camera.quaternion, up, away: (p) => vc.copy(p).sub(camera.position).dot(fwd) };

  /** Where the ball has to stop so that, at the Scan stop, it stands at its place in the frame with the light on the damaged corner; and where in the frame it is when it leaves the car. */
  function findPerch() {
    const keep = cur;
    cur = viewAt(0.45, narrow);
    aimCamera(cur);
    turnCar(headingAt(0.45) * RAD);
    inFrame(spots.perch.x, level(spots.perch.y), 1, va).sub(camera.position).transformDirection(surface.toCar);
    vb.copy(camera.position).applyMatrix4(surface.toCar);
    const s = Math.abs(va.x) > 1e-4 ? (SCAN_REST - vb.x) / va.x : 5;
    perch.copy(vb).addScaledVector(va, s);

    cur = viewAt(SCANNED, narrow);
    aimCamera(cur);
    turnCar(headingAt(SCANNED) * RAD);
    overCar(SCANNED, ball);
    spotOf(ball, left);
    leftAim.copy(aimed);
    cur = keep;
  }

  function turnCar(spin: number) {
    car.group.rotation.y = spin;
    car.group.updateMatrixWorld(true);
    surface.toCar.copy(car.group.matrixWorld).invert();
  }

  /** A ball away from the middle of a picture is drawn as an egg, longer the further out it is. It is made flatter by just that much along the way from the middle, face and all, so to the eye it is round wherever it stands. */
  function roundOff() {
    va.subVectors(ball, camera.position).normalize();
    const k = va.dot(fwd);
    vb.copy(fwd).addScaledVector(va, -k); // across the line of sight, toward the middle
    bot.group.updateMatrix();
    if (k < 0.3 || vb.lengthSq() < 1e-8) return;
    const { x, y, z } = vb.normalize(), s = k - 1;
    squash.set(1 + s * x * x, s * x * y, s * x * z, 0, s * x * y, 1 + s * y * y, s * y * z, 0, s * x * z, s * y * z, 1 + s * z * z, 0, 0, 0, 0, 1);
    bot.group.matrix.setPosition(0, 0, 0).premultiply(squash).setPosition(ball);
  }

  /** Where the ball is while it scans: over the car, on the viewer's side, with its face in the sheet of light. Leaves the way it faces in `aimed`. */
  function overCar(tt: number, out: THREE.Vector3) {
    const cut = scanAt(tt);
    const f = smooth(clamp01((cut - SCAN_FROM) / (SCAN_REST - SCAN_FROM)));
    out.set(cut, lerp(SET_OUT.y, perch.y, f), lerp(SET_OUT.z, perch.z, f)).applyMatrix4(car.group.matrixWorld);
    // the light starts on the tail, and over the tail is outside the picture: until the light has come to it, the ball waits at the edge
    spotOf(out, hop);
    hop.x = softMin(hop.x, EDGE - BOT_R / (tall(hop.depth) * (W / H)), 0.1);
    spot(hop, out);
    // it is turned from the viewer toward the car, but only so far that its face still is one: lower down on the ball the visor looks like a mouth
    va.set(cut * 0.6, 0.7, 0).applyMatrix4(car.group.matrixWorld).sub(out).normalize();
    vb.copy(camera.position).sub(out).normalize();
    const between = Math.max(-1, Math.min(1, va.dot(vb)));
    const turn = Math.min(Math.acos(between) * 0.36, 26 * RAD);
    vc.copy(va).addScaledVector(vb, -between); // the side of the picture the car is on, seen from the ball
    if (vc.lengthSq() < 1e-6) vc.copy(right);
    vc.normalize();
    aimed.copy(vb).multiplyScalar(Math.cos(turn)).addScaledVector(vc, Math.sin(turn)).normalize();
    // the sheet stands at its face, so the ball itself is a hand's width beside it
    const ahead = ve.copy(aimed).transformDirection(surface.toCar).x * BOT_R * 1.05;
    return out.addScaledVector(ve.set(1, 0, 0).transformDirection(car.group.matrixWorld), -ahead);
  }

  /** Everything in the room for the current `t`. `time` only adds the breathing; 0 gives the plain still. */
  function pose(time: number) {
    const wave = time * (TAU / 4200); // one breath every 4.2 s
    const idle = time ? breath : 0;

    // ── the turntable
    const spin = headingAt(t) * RAD + handSpin;
    turnCar(spin);

    // ── the claim form rises beside the car, turned a little toward it
    const formUp = formUpAt(t), formGone = formGoneAt(t);
    const [x0, top, x1, foot] = formAt.frame;
    const y0 = level(top), y1 = Math.min(level(foot), 1 - CORNER / H);
    const formH = Math.min((y1 - y0) * tall(formAt.depth), ((x1 - x0) * tall(formAt.depth) * (W / H)) / form.aspect);
    inFrame((x0 + x1) / 2, (y0 + y1) / 2, formAt.depth, formMid);
    // it comes up out of the dark, and goes off to its own side: out of the way of the logo beside it, or on a phone of the car that comes down to its place
    formMid.addScaledVector(right, (narrow ? 0 : 0.16) * formGone * formH);
    formMid.addScaledVector(up, (formUp - 1 - (narrow ? formGone : 0)) * 0.07 * formH + Math.sin(wave + 1.1) * 0.008 * idle);
    form.group.position.copy(formMid);
    form.group.quaternion.copy(camera.quaternion).multiply(yawQ);
    form.group.scale.setScalar(formH);
    form.set(formUp, formGone, Array.from({ length: ROWS }, (_, i) => typedAt(t, i)), Array.from({ length: ROWS }, (_, i) => tickedAt(t, i)), signedAt(t));

    viewer.squeeze = squeezeFor(W / H, narrow);
    viewer.middle = 0.5 + cur.shift[1];
    machine.set(t, time, viewer);

    // ── the logo: the word stands up where the page keeps its place, swinging round to face you as it does
    const wordUp = dock ? wordAt(t) : 0;
    logo.set(wordUp);
    if (dock && wordUp > 0) {
      inFrame(dock.cx / W, dock.cy / H, DOCK_DEPTH, logo.group.position);
      logo.group.quaternion.copy(camera.quaternion);
      logo.group.rotateY(-(1 - smooth(wordUp)) * 0.32 + (time ? Math.sin(time * 0.00055) * 0.07 : 0));
      logo.group.rotateX(time ? Math.sin(time * 0.0004 + 1.3) * 0.025 : 0);
      logo.group.scale.setScalar((dock.w / H) * (tall(DOCK_DEPTH) / logo.width));
      logo.group.updateMatrixWorld(true);
    }

    // ── the ball: where it is
    const toWatch = seg(t, 0.045, 0.165);
    const toScan = seg(t, 0.268, 0.316);
    const toDesk = seg(t, SCANNED, 0.6);
    const toDock = seg(t, 0.857, 0.915);
    const cut = scanAt(t); // where along the car the light stands
    stand(spots.rest, ball).lerp(stand(watch, va), toWatch);
    ball.addScaledVector(up, Math.sin(toWatch * Math.PI) * 0.12);
    if (toScan > 0) {
      overCar(t, desk);
      if (t > SCANNED) { spot(left, desk); aimed.copy(leftAim); } // the car turns away under it: from here on its place is one in the frame
      ball.lerp(desk, toScan);
      ball.addScaledVector(up, Math.sin(toScan * Math.PI) * 0.18);
    }
    let scale = 1;
    if (toDesk > 0) {
      stand(spots.desk, desk);
      desk.addScaledVector(up, Math.sin(wave + 1.1) * 0.008 * idle);
      ball.lerp(desk, toDesk);
      scale = lerp(1, spots.deskSize, toDesk);
    }
    // into the logo: the ball is the word's first "o". White is lost behind white, so it goes up and over the letters while they stand up, and comes down into its gap among them
    const over = dock ? seg(t, 0.85, 0.878) * (1 - seg(t, 0.898, 0.925)) : 0;
    if (toDock > 0 || over > 0) {
      let sizeTo = 0.2;
      if (dock) { va.copy(logo.o).applyMatrix4(logo.group.matrixWorld); sizeTo = (logo.ballRadius * logo.group.scale.x) / BOT_R; }
      else inFrame(0.5, 0.2, DOCK_DEPTH, va);
      ball.lerp(va, toDock);
      scale = lerp(scale, sizeTo, seg(t, 0.85, 0.88)); // small enough to pass between the letters and the page's menu
      if (dock && over > 0) {
        spotOf(ball, hop);
        hop.depth -= 0.3 * over; // nearer than the letters: a low window has no room above them, there it passes in front of their tops
        const r = (BOT_R * scale) / tall(hop.depth);
        const clear = Math.max((dock.cy - (dock.w * logo.rise) / logo.width) / H - 1.25 * r, MENU / H + r);
        hop.y = lerp(hop.y, Math.min(hop.y, clear), over);
        spot(hop, ball);
      }
    }
    // it starts where the still picture had it
    if (behind > 0 && toDock < 1) {
      spotOf(ball, hop);
      hop.x = lerp(hop.x, acrossStill(hop.x, 0.5 + cur.shift[0], pictured, W / H, narrow), behind * (1 - toDock));
      spot(hop, ball);
    }
    // it is never quite still; more so when the page is
    ball.y += Math.sin(wave + 0.6) * 0.035 * scale * (time ? (0.4 + 0.6 * breath) * awake : 0) * (1 - toDock) * (1 - toScan * (1 - toDesk) * 0.7);

    // ── what it looks at: the viewer, the slot, the car, the form, the viewer again
    gaze.set(0, 0, 0)
      .addScaledVector(va.copy(camera.position).lerp(vb.set(0.6, 0.9, 0), 0.25), 1 - toWatch)
      .addScaledVector(vb.copy(slot).lerp(camera.position, 0.27), toWatch * (1 - toScan))
      .addScaledVector(ve.copy(aimed).multiplyScalar(2).add(ball), toScan * (1 - toDesk))
      .addScaledVector(va.copy(formMid).lerp(camera.position, 0.55), toDesk * (1 - toDock))
      .addScaledVector(camera.position, toDock);
    // as the logo's "o" it is alive: it turns its head a little after the mouse
    if (toDock > 0) gaze.addScaledVector(right, aim.x * 1.5 * toDock).addScaledVector(up, aim.y * 0.9 * toDock);
    bot.group.position.copy(ball);
    bot.group.scale.setScalar(scale);
    bot.group.updateMatrix(); // lookAt() asks the matrix where it stands
    bot.group.lookAt(gaze);
    roundOff();
    muzzle.subVectors(gaze, ball).normalize().multiplyScalar(BOT_R * scale * 1.05).add(ball);

    // ── its eyes: two eyes, the scan bar, three dots, the tick; and once it is the logo's "o", its own two eyes again
    const on = scanLight(t);
    let mode = 0, near = 1;
    for (const e of [0.3, 0.484, KEYED + 0.012, 0.912]) { if (t >= e) mode++; near = Math.min(near, Math.abs(t - e) / 0.014); }
    const home = mode === 4;
    if (home) mode = 0;
    let open = smooth(near);
    // while the file goes in, its eyes are on the slot too
    let lookX = -0.5 * toWatch * (1 - toScan), lookY = -0.9 * toWatch * (1 - toScan);
    if (mode === 0 && time) {
      // a blink now and then; in the logo, now and then two in a row
      const b = (time % 4300) / 150;
      if (b < 1) open *= Math.abs(b * 2 - 1);
      else if (home && b > 1.6 && b < 2.6 && Math.floor(time / 4300) % 3 === 2) open *= Math.abs((b - 1.6) * 2 - 1);
      if (home) {
        // its eyes go after the mouse; left alone, it glances to one side, then the other, like the icon in the browser tab
        const c = (time % 11000) / 11000;
        const alone = pulse(c, 0.3, 0.33, 0.43, 0.46) - pulse(c, 0.76, 0.79, 0.89, 0.92);
        const led = Math.min(1, Math.hypot(aim.x, aim.y) * 4);
        lookX = lerp(alone * 0.8, Math.max(-1, Math.min(1, aim.x * 1.6)), led);
        lookY = lerp(0, Math.max(-1, Math.min(1, aim.y * 1.6)), led);
      }
    }
    // from how far above, or below, the viewer looks at the face: it is drawn so that it is straight from there
    va.copy(camera.position).sub(ball).applyQuaternion(headQ.copy(bot.group.quaternion).invert());
    const bend = Math.max(-1.2, Math.min(1.2, va.y / Math.max(va.z, 0.4 * va.length(), 1e-3)));
    const face: Face = { mode: mode as Face["mode"], open, phase: mode === 1 ? (t * 31 + time * 0.0006) % 1 : (t * 60 + time * 0.0011) % 1, look: [lookX, lookY], bend };
    bot.setFace(face);
    bot.light.intensity = (look.ball.light + on * look.scan.lamp) * scale * scale;
    bot.halo.opacity = look.ball.halo * (1 - toDock);
    // the lens ball needs a small lamp of its own, up and to the viewer's side of it; the white one is lit by the room
    bot.key.intensity = faceBot ? 0 : 1.5 * scale * scale * (1 - toDock * 0.85);
    va.subVectors(camera.position, ball).normalize();
    bot.key.position.copy(ball).addScaledVector(va, 0.5 * scale).addScaledVector(up, 0.42 * scale).addScaledVector(right, -0.3 * scale);

    // ── the scan: a sheet of light from the ball's face across the car, and what it leaves on the paint and the floor
    car.group.worldToLocal(surface.ball.copy(muzzle));
    const at = cut + scanAhead(t);
    surface.scan(at, on);
    bot.group.updateMatrixWorld(true);
    sheet.set(on * open, at, ballToCar.multiplyMatrices(surface.toCar, bot.group.matrixWorld), bend, vb.copy(camera.position).applyMatrix4(surface.toCar));
    room.scan(at, on);

    // ── the car comes apart, is keyed, and goes back together
    let apart = 0, sum = 0;
    for (let i = 0; i < car.parts.length; i++) {
      const p = car.parts[i];
      const e = apartAt(t, p.lag, p.wait);
      apart = Math.max(apart, e);
      sum += e;
      p.mesh.position.copy(p.home).addScaledVector(p.out, e);
      if (floats[i] && time) p.mesh.position.y += Math.sin(wave + p.phase * 0.35) * 0.018 * breath * e;
    }
    car.open(apart > 0);
    tray.visible = t > 0.5 && apart === 0;
    surface.apart(seg(sum / car.parts.length, 0, 0.5), seg(apart, 0, 0.3));
    if (car.frame) {
      // through the windows of the closed car you see its seats (the file's own shade keeps the bare body behind them black). A file
      // without them shows the frame only as the panels leave it, and an older one, a little larger than the shell in places, once they are well off
      car.frame.visible = car.cabin || apart > (car.frameFits ? 0.002 : 0.02);
      if (!car.frameFits) car.frame.scale.setScalar(frameScale * lerp(0.93, 1, seg(apart, 0.02, 0.5)));
    }
    car.group.updateMatrixWorld(true);
    car.damaged.forEach((p, i) => surface.amber(p.name, amberAt(t, i)));
    outlines.set(t > 0.5 ? 9 : at + 0.06, lerp(look.lines.read, look.lines.apart, seg(t, 0.5, 0.56)) * (1 - seg(t, 0.82, 0.875)), (name) => amberAt(t, car.damaged.findIndex((p) => p.name === name)), look.lines.warmStrength * (1 - seg(t, 0.82, 0.875)));
    // each damaged part sends its light to its row, one after another, and answers when the row is ticked
    car.damaged.forEach((p, i) => answer.set(p.name, settledAt(t, i), flashAt(t, i)));
    const pixel = (tall(1) / H) * (narrow ? 0.62 : Math.max(0.8, H / 810));
    car.damaged.forEach((p, i) => {
      const k = carriedAt(t, i);
      if (k > 0 && k < 1) {
        // the way is laid out in the picture, not in the room: up out of the part, over, and down into the row
        spotOf(way[0].setFromMatrixPosition(p.mesh.matrixWorld), from);
        spotOf(form.rowAt(i, way[3]), hop);
        const dx = (hop.x - from.x) * W, long = Math.hypot(dx, (hop.y - from.y) * H);
        inFrame(from.x + (0.1 * dx) / W, from.y - (0.3 * long) / H, lerp(from.depth, hop.depth, 0.3), way[1]);
        inFrame(hop.x - (0.36 * dx) / W, hop.y - (0.15 * long) / H, lerp(from.depth, hop.depth, 0.75), way[2]);
      }
      carried[i].set(k, way, camera.position, pixel, 1 - idle);
    });

    // ── light: at Upload the machine has it, everywhere else the car
    const lit = carLightAt(t);
    // while the ball scans, the studio goes down a little on the car: the line is the brightest thing on it
    const calm = lit * (1 - look.scan.dims * on);
    const seen = seg(apart, 0, 0.18);
    surface.clear(car.frameFits ? lerp(car.cabin ? look.windows : 0, 1, seg(apart, 0.04, 0.45)) : 0);
    for (let i = 0; i < skins.length; i++) skins[i].envMapIntensity = shine[i] * look.studio.light * calm * (inside[i] && !car.cabin ? seen : 1);
    key.intensity = look.lights.key * lit;
    sky.intensity = look.lights.fill * lerp(0.4, 1, lit);
    room.turn(spin, apart, lit);
    const there = 1 - seg(lit, 0.26, 1); // how much the light on the floor is with the machine
    // the higher the viewer stands the more floor is behind the car, so the light goes there from the wall
    const above = seg(t, 0.47, 0.6) * (1 - seg(t, 0.82, 0.94));
    room.pool(slot.x * there, lerp(2.4 * above, slot.z, there), 1 + 0.3 * above, 1 + 0.5 * above, 1 + 0.2 * there + 1.5 * above, 0.3 * there);
    // and the light on the wall stays behind whatever the picture is about
    va.set(slot.x * there, 0.6, slot.z * there).sub(camera.position).normalize();
    room.wall(1 - 0.6 * above, va.x);

    // ── done: the turntable's line closes in green, the lamps come on
    room.done(ringAt(t));
    const lampsOn = lampsAt(t);
    va.set(1, 0, 0).transformDirection(car.group.matrixWorld);
    vb.copy(camera.position).normalize();
    const facing = smooth(clamp01((va.dot(vb) - 0.55) / 0.42)); // a glow only shows to someone the lamp is pointed at
    // they go dark as the car closes, so that it is the finished car that switches them on
    const dark = 1 - 0.88 * seg(t, 0.79, 0.83) * (1 - lampsOn);
    car.lit(lampsOn, lerp(0.25, 1, lit) * (1 - look.scan.dims * on) * dark, smooth(clamp01((-0.1 - va.dot(vb)) / 0.4)) / dark);
    for (const m of lenses) m.emissiveIntensity *= lit;
    // what their light on the floor sends back up: on the bumper, the tyres, everything that looks down
    sky.groundColor.copy(ground).lerp(BOUNCE, lampsOn);
    rimsBelow = 1 - 0.9 * lampsOn;
    const side = ve.set(0, 0, 1).transformDirection(car.group.matrixWorld).dot(right);
    lamps.set(lampsOn, facing, aim, side, { quat: camera.quaternion, right, up });

    inFrame(0.42, 0.02, DOCK_DEPTH * 0.55, spare.position);
    spare.intensity = wordUp * look.logo.key;
    // the word is as bright as a lamp at rest, but it must not glow: its letters stay sharp
    bloom.threshold = lerp(look.picture.bloom.threshold, look.logo.glows ?? look.picture.bloom.threshold, Math.min(1, wordUp * 1.5));
  }

  function resize() {
    const w = canvas.clientWidth || 1;
    const h = canvas.clientHeight || 1;
    if (w === W && h === H) return;
    W = w; H = h;
    const usual = ratioOf(w, h, "usual");
    const ratio = sharp === 2 ? ratioOf(w, h, "sharp") : usual;
    if (edges && edges.enabled !== (sharp === 0)) { edges.enabled = sharp === 0; drawn.samples = sharp ? 4 : 0; drawn.dispose(); }
    renderer.setPixelRatio(ratio);
    composer.setPixelRatio(ratio);
    renderer.setSize(w, h, false);
    renderer.getDrawingBufferSize(size);
    composer.setSize(w, h);
    // a glow is as wide as so many of its own pixels: it keeps the usual number of them, or it would shrink in the sharper picture
    if (ratio !== usual) bloom.setSize(w * usual, h * usual);
    bloom.resolution.set((w * usual) / 2, (h * usual) / 2);
    edges?.uniforms.resolution.value.set(1 / size.x, 1 / size.y);
    low = narrow || w < h * 1.7 ? 0 : clamp01((470 - h) / 140);
    watch.x = lerp(spots.watch.x, WATCH_LOW, low);
    findPerch();
  }

  function render(time: number) {
    resize();
    // stillness: a moment after the page stops moving, things in the air start to breathe; they settle as it moves again
    if (time) {
      const dt = lastTime ? Math.max(0, Math.min(100, time - lastTime)) : 16;
      lastTime = time;
      aim.lerp(aimTo, 1 - Math.exp(-dt / 260));
      if (moved) { lastMove = time; moved = false; }
      const want = smooth((time - lastMove - 140) / 650);
      breath += (want - breath) * (1 - Math.exp(-dt / 240));
      awake = smooth(clamp01(since / AWAKE));
      behind = pictured ? 1 - smooth(clamp01((since - FADE) / GLIDE)) : 0;
      since += dt;
    } else { breath = behind = 0; awake = 1; moved = false; aim.copy(aimTo); }
    const wanted = cur, closing = closingAt(t);
    // on a phone on its side the car stands further off and lower where the words stand above it
    if (low) {
      const early = 1 - seg(t, 0, 0.2), late = seg(t, SCANNED, 0.635) * (1 - closing);
      const further = 1 - 0.2 * low * (early + late);
      cur = { ...cur, fov: (2 * Math.atan(Math.tan((cur.fov * RAD) / 2) / further)) / RAD, shift: [cur.shift[0], cur.shift[1] + low * (0.105 * early + 0.06 * late)] };
    }
    // and at the ending in any low window: there the page says where its words end
    if (dock && closing > 0) {
      const { size: shows, lower } = clearOf((dock.by + dock.bh / 2) / H, 0.5 + shots(narrow)[4].shift[1], squeezeFor(W / H, narrow));
      if (shows < 1) cur = { ...cur, fov: (2 * Math.atan(Math.tan((cur.fov * RAD) / 2) / lerp(1, shows, closing))) / RAD, shift: [cur.shift[0], cur.shift[1] + lower * closing] };
    }
    // idle: a breath of drift, never enough to change what the frame says
    aimCamera(cur, time ? Math.sin(time * 0.00021) * 0.05 * awake : 0, time ? Math.sin(time * 0.00017 + 1.3) * 0.025 * awake : 0);
    pose(time);
    cur = wanted;
    composer.readBuffer = drawn; composer.writeBuffer = target; // the passes swap them, and the scene must land in the smooth one every time
    composer.render();
  }

  resize();
  setProgress(0);

  // every shader of the whole stretch and the photos of the case file are made ready now, behind the still picture: made at
  // the moment a thing first shows, they would hold the page up in the middle of a scroll
  renderer.setRenderTarget(target);
  const ready = renderer.compileAsync(scene, camera);
  renderer.setRenderTarget(null);
  for (const photo of [casefile, casefileHero]) renderer.initTexture(photo);
  await ready;
  for (const p of renderer.info.programs ?? []) p.getUniforms(); // asked for once, a shader is truly finished

  // ── where things show in the frame: from the outermost points of each thing, in 90 directions
  const hulls = new Map<THREE.Object3D, THREE.Vector3[]>();
  function hull(mesh: THREE.Mesh) {
    let pts = hulls.get(mesh);
    if (pts) return pts;
    const at = mesh.geometry.getAttribute("position");
    const best = new Float32Array(90).fill(-Infinity), who = new Int32Array(90);
    const v = new THREE.Vector3();
    for (let i = 0; i < at.count; i++) {
      v.fromBufferAttribute(at, i);
      for (let d = 0; d < 90; d++) {
        const y = 1 - (2 * d + 1) / 90, r = Math.sqrt(1 - y * y), a = d * 2.39996;
        const k = v.x * r * Math.cos(a) + v.y * y + v.z * r * Math.sin(a);
        if (k > best[d]) { best[d] = k; who[d] = i; }
      }
    }
    pts = [...new Set(who)].map((i) => new THREE.Vector3().fromBufferAttribute(at, i));
    hulls.set(mesh, pts);
    return pts;
  }
  function boxOf(roots: THREE.Object3D[]): Frame | [] {
    const b: Frame = [Infinity, Infinity, -Infinity, -Infinity];
    const shown = (o: THREE.Object3D | null): boolean => !o || (o.visible && shown(o.parent));
    for (const root of roots) root.traverse((o) => {
      const m = o as THREE.Mesh;
      if (!m.isMesh || (o as THREE.Mesh & { isLineSegments2?: boolean }).isLineSegments2 || m === sheet.mesh || !shown(o)) return;
      for (const p of hull(m)) {
        va.copy(p).applyMatrix4(m.matrixWorld).project(camera);
        const x = va.x * 0.5 + 0.5, y = 0.5 - va.y * 0.5;
        b[0] = Math.min(b[0], x); b[1] = Math.min(b[1], y); b[2] = Math.max(b[2], x); b[3] = Math.max(b[3], y);
      }
    });
    return b[0] < 1 && b[1] < 1 && b[2] > 0 && b[3] > 0 ? b : [];
  }

  return {
    setProgress,
    setDock(d) { dock = d; },
    setSpin(rad) { handSpin = rad; },
    setBotDrift() { /* the ball follows the page here */ },
    botAt() { va.setFromMatrixPosition(bot.group.matrixWorld).project(camera); return [va.x * 0.5 + 0.5, 0.5 - va.y * 0.5]; },
    boxes: () => ({ car: boxOf(car.parts.map((p) => p.mesh)), form: boxOf([form.group]), ball: boxOf([bot.group]), machine: boxOf([machine.body]) }),
    follow(shape) { pictured = shape; since = 0; },
    setPointer(x, y) { aimTo.set(THREE.MathUtils.clamp(x, -1, 1), THREE.MathUtils.clamp(y, -1, 1)); },
    render,
    resize,
    sharpen(step) {
      if (step === sharp || steps > 0) return false;
      if (step === 2 && ratioOf(W, H, "sharp") < ratioOf(W, H, "usual") * 1.08) return false; // nobody would see it
      if (step === 1 && !small) return false; // the wide picture has smooth edges from the start
      sharp = step;
      W = 0; // force the next resize() to rebuild the buffers
      resize();
      return true;
    },
    degrade() {
      if (steps >= 2) return false;
      // fewer pixels first; a screen that has no more than one for each css pixel goes straight to the second step
      steps = steps === 0 && renderer.getPixelRatio() > 1 ? 1 : 2;
      sharp = 0;
      if (steps === 2) { bloom.enabled = false; room.plain(); }
      W = 0;
      resize();
      return true;
    },
    dispose() {
      composer.dispose(); bloom.dispose(); bloom.materialHighPassFilter.dispose(); output.dispose(); edges?.dispose(); target.dispose(); mirrored.dispose();
      for (const x of [room, machine, form, bot, outlines, sheet, lamps, logo, car, ...carried]) x.dispose();
      tray.geometry.dispose(); tray.material.dispose();
      renderer.dispose();
    },
  };
}
