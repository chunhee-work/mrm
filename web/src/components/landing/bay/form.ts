import * as THREE from "three";
import { CAPPED } from "./hdr";
import { light, type Look } from "./looks";
import { lerp, rng, seg } from "./math";
import { ROWS } from "./stage";

/**
 * The claim form: a pane of dark glass in a thin frame. On it the car from above with its five damaged parts marked, and
 * one amber row per part that types itself and is ticked. No words: every line of writing is a bar.
 * It stands upright beside the car on a wide screen; on a phone it is the same form lying down, a card under the car.
 */

type Box = [number, number, number, number]; // x, y, width, height
type Layout = {
  w: number; h: number;
  /** corner of the pane, and how thick the frame is, in the drawing's own units */
  round: number; frame: number;
  title: Box; sub: Box; pill: Box | null;
  car: Box; row: (i: number) => Box;
  /** a row with only its name, its amount and its tick */
  brief: boolean;
  foot: { rule: Box; label: Box; sum: Box; sign: [number, number, number]; stamp: [number, number, number] } | null;
};
const UPRIGHT: Layout = {
  w: 760, h: 1270, round: 34, frame: 2.2,
  title: [48, 56, 236, 26], sub: [48, 98, 150, 11], pill: [572, 48, 140, 50],
  car: [48, 150, 664, 296], row: (i) => [48, 474 + i * 110, 664, 98], brief: false,
  foot: { rule: [48, 1040, 664, 1.5], label: [48, 1074, 112, 12], sum: [712, 1064, 230, 30], sign: [48, 1168, 1], stamp: [676, 1160, 34] },
};
const LYING: Layout = {
  w: 1200, h: 634, round: 40, frame: 3.4,
  title: [48, 52, 210, 26], sub: [48, 94, 130, 12], pill: null,
  car: [48, 138, 500, 446], row: (i) => [588, 48 + i * 109, 564, 100], brief: true,
  foot: null,
};

export type Form = {
  group: THREE.Group;
  /** the pane is this wide for a height of 1 */
  aspect: number;
  /** `up` 0..1 it comes, first the glass, then what is on it; `gone` 0..1 it goes, all in one; `typed` and `ticked` per row; `signed` 0..1 the claim is closed */
  set(up: number, gone: number, typed: number[], ticked: number[], signed: number): void;
  /** the small square at the left end of a row, in the room: where a part's light lands */
  rowAt(row: number, out: THREE.Vector3): THREE.Vector3;
  dispose(): void;
};

function rounded(g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  const k = Math.max(0, Math.min(r, w / 2, h / 2));
  g.beginPath();
  g.moveTo(x + k, y);
  g.arcTo(x + w, y, x + w, y + h, k);
  g.arcTo(x + w, y + h, x, y + h, k);
  g.arcTo(x, y + h, x, y, k);
  g.arcTo(x, y, x + w, y, k);
  g.closePath();
}

const ice = (a: number) => `rgba(208,228,240,${a})`;
/** amber while a thing is being worked on, green once it is done */
const work = (done: number, a: number) => `rgba(${Math.round(lerp(255, 61, done))},${Math.round(lerp(176, 220, done))},${Math.round(lerp(32, 151, done))},${a})`;

/** The car from above, nose to the left, in a space of 520 x 230 with its middle at 0, 0. The car's left side is the lower one. */
function drawCar(g: CanvasRenderingContext2D, typed: number[], ticked: number[]) {
  const fill = (c: string) => { g.fillStyle = c; g.fill(); };
  const stroke = (c: string, w: number) => { g.strokeStyle = c; g.lineWidth = w; g.stroke(); };
  g.save();
  g.translate(-369, -275);
  for (const [x, y] of [[212, 176], [212, 364], [520, 176], [520, 364]] as const) { rounded(g, x, y, 78, 14, 6); fill(ice(0.3)); }
  g.beginPath();
  g.moveTo(206, 184); g.lineTo(560, 184);
  g.bezierCurveTo(606, 184, 622, 214, 622, 275);
  g.bezierCurveTo(622, 336, 606, 366, 560, 366);
  g.lineTo(206, 366);
  g.bezierCurveTo(160, 366, 148, 330, 148, 275);
  g.bezierCurveTo(148, 220, 160, 184, 206, 184);
  g.closePath(); fill("rgba(10,12,14,0.9)"); stroke(ice(0.72), 2.5);
  // windscreen, roof, rear window
  g.beginPath(); g.moveTo(300, 204); g.quadraticCurveTo(280, 275, 300, 346); g.lineTo(338, 334); g.quadraticCurveTo(326, 275, 338, 216); g.closePath(); fill(ice(0.1)); stroke(ice(0.5), 1.5);
  rounded(g, 346, 214, 170, 122, 16); stroke(ice(0.42), 1.5);
  g.beginPath(); g.moveTo(524, 218); g.quadraticCurveTo(536, 275, 524, 332); g.lineTo(552, 342); g.quadraticCurveTo(566, 275, 552, 208); g.closePath(); fill(ice(0.08)); stroke(ice(0.42), 1.5);
  // door lines and mirrors
  g.strokeStyle = ice(0.3); g.lineWidth = 1.5;
  for (const x of [344, 432, 520]) { g.beginPath(); g.moveTo(x, 186); g.lineTo(x, 214); g.moveTo(x, 336); g.lineTo(x, 364); g.stroke(); }
  rounded(g, 318, 170, 16, 14, 4); fill(ice(0.5)); rounded(g, 318, 366, 16, 14, 4); fill(ice(0.5));
  // the damaged parts: bonnet, left head lamp, grille, left wing, front bumper
  const zone = (i: number, path: () => void) => {
    const k = ticked[i], live = seg(typed[i], 0, 0.08) * (1 - k);
    path(); fill(work(k, 0.62 + 0.33 * live)); stroke(work(k, 1), 1.5 + 1.5 * live);
  };
  zone(0, () => { g.beginPath(); g.moveTo(206, 208); g.lineTo(288, 204); g.quadraticCurveTo(270, 275, 288, 346); g.lineTo(206, 342); g.quadraticCurveTo(180, 275, 206, 208); g.closePath(); });
  zone(1, () => { g.beginPath(); g.moveTo(160, 318); g.quadraticCurveTo(170, 352, 200, 358); g.lineTo(200, 340); g.quadraticCurveTo(180, 334, 174, 312); g.closePath(); });
  zone(2, () => rounded(g, 150, 244, 16, 62, 6));
  zone(3, () => { g.beginPath(); g.moveTo(208, 349); g.lineTo(296, 352); g.lineTo(296, 364); g.lineTo(208, 364); g.closePath(); });
  zone(4, () => { g.beginPath(); g.moveTo(141, 200); g.quadraticCurveTo(126, 275, 141, 350); g.lineTo(134, 352); g.quadraticCurveTo(116, 275, 134, 198); g.closePath(); });
  g.restore();
}

/** A tick, drawn as it is written: `k` 0..1 of its length. */
function tick(g: CanvasRenderingContext2D, x: number, y: number, s: number, k: number, color: string, w: number) {
  if (k < 0.02) return;
  const p = [[x - s, y + s * 0.05], [x - s * 0.25, y + s * 0.75], [x + s, y - s * 0.75]];
  const l1 = Math.hypot(p[1][0] - p[0][0], p[1][1] - p[0][1]), l2 = Math.hypot(p[2][0] - p[1][0], p[2][1] - p[1][1]);
  const len = k * (l1 + l2), a = Math.min(1, len / l1), b = Math.max(0, (len - l1) / l2);
  g.beginPath(); g.moveTo(p[0][0], p[0][1]);
  g.lineTo(p[0][0] + (p[1][0] - p[0][0]) * a, p[0][1] + (p[1][1] - p[0][1]) * a);
  if (b > 0) g.lineTo(p[1][0] + (p[2][0] - p[1][0]) * b, p[1][1] + (p[2][1] - p[1][1]) * b);
  g.strokeStyle = color; g.lineWidth = w; g.stroke();
}

type State = { typed: number[]; ticked: number[]; signed: number };

function draw(g: CanvasRenderingContext2D, L: Layout, s: State, widths: number[][]) {
  const box = (b: Box, r: number, c: string) => { rounded(g, b[0], b[1], b[2], b[3], r); g.fillStyle = c; g.fill(); };
  const line = (c: string, w: number) => { g.strokeStyle = c; g.lineWidth = w; g.stroke(); };
  g.clearRect(0, 0, L.w, L.h);
  g.lineCap = "round"; g.lineJoin = "round";
  const prog = s.ticked.reduce((a, b) => a + b, 0) / ROWS, c = s.signed;

  box(L.title, 7, ice(0.92));
  box(L.sub, 5, ice(0.36));
  if (L.pill) {
    const [x, y, w, h] = L.pill;
    rounded(g, x, y, w, h, h / 2); g.fillStyle = work(c, 0.13); g.fill();
    g.beginPath(); g.arc(x + 27, y + h / 2, 8, 0, Math.PI * 2); g.fillStyle = work(c, 1); g.fill();
    box([x + 46, y + h / 2 - 7, (w - 68) * (0.3 + 0.7 * prog), 14], 7, work(c, 0.9));
  }

  const [cx, cy, cw, ch] = L.car;
  box(L.car, 20, ice(0.045));
  g.save();
  g.translate(cx + cw / 2, cy + ch / 2);
  const k = Math.min((cw * 0.84) / 506, (ch * 0.82) / 210);
  g.scale(k, k);
  drawCar(g, s.typed, s.ticked);
  g.restore();

  for (let i = 0; i < ROWS; i++) {
    const [x, y, w, h] = L.row(i);
    const typed = s.typed[i], done = s.ticked[i], begun = seg(typed, 0, 0.08), live = begun * (1 - done);
    const [nameW, subW, amtW] = widths[i];
    // every row is a card in the working colour: quiet while it waits, bright while it is written, settled once it is ticked
    box([x, y, w, h], 16, work(Math.max(c, 2 * done * (1 - done)), lerp(lerp(0.06, 0.26, begun), 0.13, done)));
    if (live > 0.01) { rounded(g, x + 1, y + 1, w - 2, h - 2, 15); line(work(done, 0.9 * live), 2.2); }
    const mid = y + h / 2;
    box([x + 22, mid - 17, 34, 34], 10, work(done, lerp(0.3, 0.95, begun)));
    const left = x + 80;
    if (typed > 0.001) {
      const ny = L.brief ? mid - 10 : mid - 21;
      box([left, ny, nameW * typed, 20], 8, ice(0.95));
      if (typed < 0.999) { g.fillStyle = work(0, begun * (1 - seg(typed, 0.94, 1))); g.fillRect(left + nameW * typed + 7, ny - 4, 4, 28); }
      if (!L.brief) {
        box([left, mid + 11, subW * seg(typed, 0.3, 1), 9], 4, ice(0.36));
        const chips = seg(typed, 0.5, 0.75);
        if (chips > 0.01) { g.globalAlpha = chips; box([x + 336, mid - 13, 60, 26], 8, ice(0.15)); box([x + 347, mid - 4, 38, 8], 4, ice(0.62)); box([x + 408, mid - 13, 44, 26], 8, ice(0.15)); box([x + 419, mid - 4, 22, 8], 4, ice(0.62)); g.globalAlpha = 1; }
      }
      const amt = amtW * seg(typed, 0.62, 1);
      if (amt > 1) box([x + w - 84 - amt, mid - 8, amt, 16], 7, ice(0.72));
    }
    if (begun < 0.99) box([left, mid - 6, 150, 12], 6, work(0, 0.3 * (1 - begun)));
    rounded(g, x + w - 58, mid - 18, 36, 36, 11); line(work(done, lerp(0.55, 1, begun)), 2.4);
    tick(g, x + w - 40, mid, 11, done, work(1, 1), 5);
  }

  const f = L.foot;
  if (!f) return;
  g.fillStyle = ice(0.2); g.fillRect(...f.rule);
  box(f.label, 6, ice(0.4));
  const sum = f.sum[2] * prog;
  if (sum > 1) box([f.sum[0] - sum, f.sum[1], sum, f.sum[3]], 10, work(c, 0.95));
  const [sx, sy] = f.sign, [tx, ty, tr] = f.stamp;
  if (c < 0.999) {
    g.globalAlpha = 1 - c;
    g.beginPath(); g.moveTo(sx, sy + 14); g.lineTo(sx + 216, sy + 14); line(ice(0.24), 1.6);
    g.beginPath(); g.arc(tx, ty, tr, 0, Math.PI * 2); line(ice(0.24), 1.6);
    g.globalAlpha = 1;
  }
  if (c > 0.01) {
    // a signature, written from left to right, and a round stamp with a tick in it
    g.save(); g.beginPath(); g.rect(sx - 8, sy - 50, 240 * c, 90); g.clip();
    g.beginPath(); g.moveTo(sx + 4, sy + 8); g.bezierCurveTo(sx + 24, sy - 44, sx + 44, sy - 44, sx + 48, sy + 2); g.bezierCurveTo(sx + 52, sy + 32, sx + 74, sy - 34, sx + 90, sy - 5); g.bezierCurveTo(sx + 101, sy + 17, sx + 112, sy - 18, sx + 130, sy - 3); g.bezierCurveTo(sx + 152, sy + 13, sx + 183, sy - 11, sx + 222, sy - 9);
    line(work(1, 1), 4); g.restore();
    g.globalAlpha = c;
    g.beginPath(); g.arc(tx, ty, tr, 0, Math.PI * 2); g.fillStyle = work(1, 0.16); g.fill(); line(work(1, 1), 2.6);
    tick(g, tx, ty, 14, 1, work(1, 1), 5);
    g.globalAlpha = 1;
  }
}

export function buildForm(look: Look, narrow: boolean, layer: number): Form {
  const L = narrow ? LYING : UPRIGHT;
  const aspect = L.w / L.h;
  const group = new THREE.Group(); // its origin is the middle of the pane, which is 1 high
  const plane = new THREE.PlaneGeometry(aspect, 1);
  const glass = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, depthTest: false, side: THREE.DoubleSide,
    uniforms: { uUp: { value: 0 }, uGlass: { value: light(look.form.glass) }, uFrame: { value: light(look.form.frame) }, uCover: { value: look.form.cover } },
    vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }",
    fragmentShader: `
      uniform float uUp; uniform vec3 uGlass; uniform vec3 uFrame; uniform float uCover; varying vec2 vUv;
      ${CAPPED}
      void main() {
        const vec2 SIZE = vec2( ${L.w.toFixed(1)}, ${L.h.toFixed(1)} );
        // how far outside the rounded pane this point is, in the drawing's units
        vec2 p = abs( ( vUv - 0.5 ) * SIZE ) - SIZE * 0.5 + ${(L.round + 3).toFixed(1)};
        float d = length( max( p, 0.0 ) ) + min( max( p.x, p.y ), 0.0 ) - ${L.round.toFixed(1)};
        float px = max( fwidth( d ), 1e-3 );
        float inside = 1.0 - smoothstep( - 0.5 * px, 0.5 * px, d );
        float frame = 1.0 - smoothstep( ${(L.frame / 2).toFixed(2)}, ${(L.frame / 2).toFixed(2)} + px, abs( d + ${(L.frame / 2).toFixed(2)} ) );
        // smoked glass, a breath lighter toward the top, as glass under a light is
        vec3 col = uGlass * ( 0.75 + 0.6 * vUv.y ) + uFrame * frame * ( 0.45 + 0.55 * vUv.y );
        gl_FragColor = capped( vec4( col, max( uCover, frame ) * inside * uUp ) );
      }`,
  });
  const pane = new THREE.Mesh(plane, glass);
  pane.renderOrder = 20;

  const canvas = document.createElement("canvas");
  canvas.width = L.w * (narrow ? 1 : 1.25); canvas.height = L.h * (narrow ? 1 : 1.25);
  // in ordinary memory: it outlives a lost graphics card (see bot-face.ts)
  const g = canvas.getContext("2d", { willReadFrequently: true })!;
  g.scale(canvas.width / L.w, canvas.height / L.h);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  const ink = new THREE.MeshBasicMaterial({ map: texture, color: new THREE.Color().setScalar(look.form.bright), transparent: true, depthWrite: false, depthTest: false, side: THREE.DoubleSide });
  const sheet = new THREE.Mesh(plane, ink);
  sheet.renderOrder = 21;
  sheet.position.z = 0.004;
  group.add(pane, sheet);
  pane.layers.set(layer); sheet.layers.set(layer);
  group.visible = false;

  // what each row writes: bars of different lengths, the same on every load
  const r = rng(5);
  const widths = Array.from({ length: ROWS }, () => [150 + r() * 90, 70 + r() * 60, 64 + r() * 46]);
  let drawn = "";

  return {
    group, aspect,
    set(up, gone, typed, ticked, signed) {
      group.visible = up > 0.002 && gone < 0.998;
      if (!group.visible) return;
      glass.uniforms.uUp.value = up * (1 - gone);
      ink.opacity = seg(up, 0.35, 1) * (1 - gone);
      const key = [signed.toFixed(2), ...typed.map((x) => x.toFixed(2)), ...ticked.map((x) => x.toFixed(2))].join("|");
      if (key !== drawn) { drawn = key; draw(g, L, { typed, ticked, signed }, widths); texture.needsUpdate = true; }
    },
    rowAt(row, out) {
      const [x, y, , h] = L.row(row);
      group.updateWorldMatrix(true, false);
      return group.localToWorld(out.set(((x + 39) / L.w - 0.5) * aspect, 0.5 - (y + h / 2) / L.h, 0.004));
    },
    dispose() { plane.dispose(); glass.dispose(); ink.dispose(); texture.dispose(); },
  };
}
