import * as THREE from "three";
import { ICE, glow } from "./room";
import { BOT_R, type Bot, type Face } from "./bot";
import type { Look } from "./looks";

/**
 * The scan ball with a face (the other look of the ball; `bot.ts` is the lens ball): the brand's mascot as an object in the bay. A pearl-white ball, a black glass visor in a thin
 * metal rim, two white lights for eyes. It is lit by the room, like the car, so the two belong to one picture.
 * It faces +z (so `group.lookAt(p)` turns its face to p). Its face is a small drawing, redrawn only when it changes.
 *   mode 0  two open eyes        mode 1  one scan bar with a light running along it
 *   mode 2  three working dots   mode 3  done: one eye stays, the other becomes a white tick
 * With its two eyes open (mode 0) it can also glance: `look` slides the eyes inside the visor.
 * Between two modes the eyes close to two short lines and open again as the next one.
 */

// the patch of the ball the face is drawn on: how far it wraps round, and from how far below the middle to how far above
const LON = 0.97;
const LAT0 = -0.618;
const LAT1 = 0.782;
const TW = 512;
const PX = TW / (LON * 2); // pixels to a radian, the same both ways
const TH = Math.round((LAT1 - LAT0) * PX);
// the visor in that drawing: a pill, 1.36 ball radii wide seen from the front
const PILL_W = 396;
const PILL_H = 222;
const RIM = 9;
const EYE = "#ffffff";
const EYE_W = 52;
const EYE_H = 112;
const EYE_X = 82;
// how far a glance moves the eyes, in pixels of the face drawing
const LOOK_X = 44;
const LOOK_Y = 20;

/** For the shaders: where on the ball a point is, and how far it is from the edge of the visor, in pixels of the drawing (below zero: on the glass). */
const ON_BALL = `
  varying vec3 vBall;
  uniform mat3 normalMatrix;
  float fromVisor( vec2 p ) { return length( vec2( max( abs( p.x ) - ${((PILL_W - PILL_H) / 2).toFixed(1)}, 0.0 ), p.y ) ) - ${(PILL_H / 2).toFixed(1)}; }
  // the way out from the visor, over the ball's skin
  vec3 outward( vec3 n, vec2 p ) {
    vec2 q = vec2( sign( p.x ) * max( abs( p.x ) - ${((PILL_W - PILL_H) / 2).toFixed(1)}, 0.0 ), p.y );
    q /= max( length( q ), 1e-3 );
    vec3 east = normalize( vec3( n.z, 0.0, - n.x ) + vec3( 1e-5, 0.0, 0.0 ) );
    return east * q.x + cross( n, east ) * q.y;
  }`;

/** The shell's own surface: a fine cast grain under clear lacquer. Heights as smooth noise, with their slope; no picture, so no seam and nothing to download. */
const GRAIN = `
  float hash1( vec3 p ) { p = fract( p * 0.3183099 + vec3( 0.11, 0.17, 0.13 ) ); p *= 17.0; return fract( p.x * p.y * p.z * ( p.x + p.y + p.z ) ); }
  vec4 grain( vec3 x ) {
    vec3 i = floor( x ), w = fract( x );
    vec3 u = w * w * ( 3.0 - 2.0 * w ), du = 6.0 * w * ( 1.0 - w );
    float a = hash1( i ), b = hash1( i + vec3( 1, 0, 0 ) ), c = hash1( i + vec3( 0, 1, 0 ) ), d = hash1( i + vec3( 1, 1, 0 ) );
    float e = hash1( i + vec3( 0, 0, 1 ) ), f = hash1( i + vec3( 1, 0, 1 ) ), g = hash1( i + vec3( 0, 1, 1 ) ), h = hash1( i + vec3( 1, 1, 1 ) );
    float k1 = b - a, k2 = c - a, k3 = e - a, k4 = a - b - c + d, k5 = a - c - e + g, k6 = a - b - e + f, k7 = - a + b + c - d + e - f - g + h;
    return vec4( du * vec3( k1 + k4 * u.y + k6 * u.z + k7 * u.y * u.z, k2 + k5 * u.z + k4 * u.x + k7 * u.z * u.x, k3 + k6 * u.x + k5 * u.y + k7 * u.x * u.y ), a + k1 * u.x + k2 * u.y + k3 * u.z + k4 * u.x * u.y + k5 * u.y * u.z + k6 * u.z * u.x + k7 * u.x * u.y * u.z );
  }`;

function pill(g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number) {
  const r = Math.min(w, h) / 2;
  g.beginPath();
  g.moveTo(x + r, y);
  g.arcTo(x + w, y, x + w, y + h, r);
  g.arcTo(x + w, y + h, x, y + h, r);
  g.arcTo(x, y + h, x, y, r);
  g.arcTo(x, y, x + w, y, r);
  g.closePath();
  g.fill();
}

/**
 * `look`: the ball's finish in the picture it belongs to, and `env`, what its shell mirrors there.
 * `ink`: for a frame that is shown as its own negative (the account pages draw the bay in ink on white paper).
 * The ball is made bright there, shell and visor both, with dark eyes, so that it comes out dark with light eyes.
 */
export function buildFaceBot({ ink = false, look, env = null }: { ink?: boolean; look?: Look["ball"]; env?: THREE.Texture | null } = {}): Bot {
  const group = new THREE.Group();
  const tilt = new THREE.Group();
  tilt.rotation.z = 0.12; // the mascot's head is always a little to one side
  group.add(tilt);
  const disposables: { dispose(): void }[] = [];
  const keep = <T extends { dispose(): void }>(x: T) => { disposables.push(x); return x; };

  // pearl shell: it takes its light and its reflections from the room, the same as the car's paint
  const body = new THREE.Mesh(
    keep(new THREE.SphereGeometry(BOT_R, 64, 48)),
    keep(new THREE.MeshPhysicalMaterial({ color: 0xd3dae2, roughness: 0.34, metalness: 0.08, clearcoat: 1, clearcoatRoughness: 0.12, emissive: 0xbfd3e6, emissiveIntensity: 0.035, envMapIntensity: 1.25, sheen: 0.4, sheenRoughness: 0.5, sheenColor: 0xbfe9ff })),
  );
  body.castShadow = true;
  if (look) {
    const m = body.material;
    m.color.set(look.shell); m.roughness = look.roughness; m.clearcoat = look.coat; m.clearcoatRoughness = 0.05; m.metalness = 0; m.sheen = 0;
    m.emissive.set(0xffffff); m.emissiveIntensity = look.lift; m.envMap = env; m.envMapIntensity = look.env;
  }
  if (ink) { body.material.emissive.set(0xffffff); body.material.emissiveIntensity = 0.62; }
  tilt.add(body);

  // a patch of a slightly larger ball, facing +z
  const patch = (r: number) => keep(new THREE.SphereGeometry(r, 48, 28, Math.PI / 2 - LON, LON * 2, Math.PI / 2 - LAT1, LAT1 - LAT0));
  // every drawing here is kept in ordinary memory (willReadFrequently): when the graphics card is really taken away and comes back,
  // the browser empties the others, and the ball had no face any more
  const mask = (grow: number) => {
    const c = document.createElement("canvas");
    c.width = TW; c.height = TH;
    const m = c.getContext("2d", { willReadFrequently: true })!;
    m.fillStyle = "#000"; m.fillRect(0, 0, TW, TH);
    m.fillStyle = "#fff"; pill(m, (TW - PILL_W) / 2 - grow, (TH - PILL_H) / 2 - grow, PILL_W + grow * 2, PILL_H + grow * 2);
    return keep(new THREE.CanvasTexture(c));
  };
  // the rim the glass sits in: a hair of dark metal that catches the tubes
  const rim = new THREE.Mesh(
    patch(BOT_R * 1.006),
    keep(new THREE.MeshStandardMaterial({ color: 0x6f7a86, roughness: 0.3, metalness: 1, envMapIntensity: 1.6, alphaMap: mask(RIM), transparent: true, depthWrite: false })),
  );
  rim.renderOrder = 4;
  if (look) { rim.material.color.set(look.rim); rim.material.envMap = env; rim.material.envMapIntensity = look.env; }
  tilt.add(rim);
  const visor = new THREE.Mesh(
    patch(BOT_R * 1.012),
    keep(new THREE.MeshPhysicalMaterial({ color: 0x020304, roughness: 0.22, metalness: 0, specularIntensity: 0.3, clearcoat: 0.14, clearcoatRoughness: 0.05, alphaMap: mask(0), transparent: true, depthWrite: false })),
  );
  visor.renderOrder = 5;
  if (look) {
    // black glass: it mirrors the studio, softly
    const m = visor.material;
    m.roughness = 0.16; m.specularIntensity = 0.8; m.clearcoat = 0.5; m.clearcoatRoughness = 0.16; m.envMap = env; m.envMapIntensity = look.glass;
    rim.material.roughness = 0.5; body.material.name = "shell"; rim.material.name = "rim"; m.name = "glass";
  }
  if (ink) { visor.material.emissive.set(0xffffff); visor.material.emissiveIntensity = 0.95; }
  tilt.add(visor);

  const eyeCanvas = document.createElement("canvas");
  eyeCanvas.width = TW; eyeCanvas.height = TH;
  const g = eyeCanvas.getContext("2d", { willReadFrequently: true })!;
  const eyeTex = keep(new THREE.CanvasTexture(eyeCanvas));
  eyeTex.colorSpace = THREE.SRGBColorSpace;
  const eyes = new THREE.Mesh(
    patch(BOT_R * 1.02),
    keep(new THREE.MeshBasicMaterial({ map: eyeTex, color: glow(new THREE.Color(0xffffff), 1.25), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false })),
  );
  eyes.renderOrder = 6;
  eyes.material.name = "eyes";
  // in ink the eyes are a dark drawing on the bright glass: the same texture, used as its own cut-out
  if (ink) { eyes.material.map = null; eyes.material.alphaMap = eyeTex; eyes.material.blending = THREE.NormalBlending; eyes.material.color.set(0x000000); }
  tilt.add(eyes);

  // seen from above, a straight face on a ball looks like a smile, and from below like a frown: every column of the drawing
  // slides up or down by just that much, so the visor and what is in it stay straight to the viewer
  const uBend = { value: 0 };
  const straighten = (m: THREE.Material, at: string, surface?: (fragment: string) => string) => {
    m.onBeforeCompile = (shader) => {
      if (surface) {
        shader.vertexShader = shader.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vBall;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvBall = normalize( position );");
        shader.fragmentShader = surface(shader.fragmentShader);
      }
      shader.uniforms.uBend = uBend;
      if (at) shader.vertexShader = "uniform float uBend;\n" + shader.vertexShader.replace("#include <uv_vertex>", `#include <uv_vertex>\n${at}.y += uBend * ( 1.0 - cos( ( uv.x - 0.5 ) * ${(LON * 2).toFixed(3)} ) );`);
    };
    m.customProgramCacheKey = () => `face ${m.name}`;
  };
  if (look) {
    const p = `( vAlphaMapUv - 0.5 ) * vec2( ${TW}.0, ${TH}.0 )`;
    const bent = (tilt: string) => (f: string) => f.replace("#include <common>", `#include <common>\n${ON_BALL}`)
      .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
        vec2 pAt = ${p}; vec3 nAt = normalize( vBall ); float dAt = fromVisor( pAt );
        normal = normalize( normalMatrix * ( nAt + outward( nAt, pAt ) * ( ${tilt} ) ) );`)
      // the small lamps of the scene leave no hot dot on it: it mirrors the studio's soft boxes, and nothing else
      .replace("#include <lights_fragment_end>", "#include <lights_fragment_end>\nreflectedLight.directSpecular *= 0.0;");
    // the rim is a rounded bead: its inner side leans in to the glass, its outer side out to the shell
    straighten(rim.material, "vAlphaMapUv", bent(`( clamp( dAt / ${RIM}.0, 0.0, 1.0 ) - 0.5 ) * 1.7`));
    // the glass is ground round at its edge
    straighten(visor.material, "vAlphaMapUv", (f) => bent("0.7 * smoothstep( -30.0, 0.0, dAt )")(f)
      .replace("#include <clearcoat_normal_fragment_maps>", "#include <clearcoat_normal_fragment_maps>\nclearcoatNormal = normal;")
      .replace("reflectedLight.directSpecular *= 0.0;", "reflectedLight.directSpecular *= 0.0;\nclearcoatSpecularDirect *= 0.0;"));
    // the eyes are lamps behind that glass: a little less bright toward their edges, and a breath of their light in the glass round them
    straighten(eyes.material, "vMapUv", (f) => f.replace("#include <map_fragment>", `
      float lampAt = texture2D( map, vMapUv ).r;
      float round1 = texture2D( map, vMapUv, 4.4 ).r;
      diffuseColor.rgb *= lampAt * ( 0.84 + 0.2 * smoothstep( 0.25, 0.95, round1 ) ) + ( 1.0 - lampAt ) * 0.1 * round1;`));
    // the shell: grain, a clear coat over it, and the soft shade where it goes down to the visor
    straighten(body.material, "", (f) => f.replace("#include <common>", `#include <common>\nuniform float uBend;\n${ON_BALL}\n${GRAIN}`)
      .replace("#include <roughnessmap_fragment>", `#include <roughnessmap_fragment>
        vec3 nAt = normalize( vBall );
        float dotAt = length( fwidth( vBall ) );
        vec4 fine = grain( nAt * 44.0 + 7.0 ), coarse = grain( nAt * 23.0 + 3.0 ), wide1 = grain( nAt * 3.1 + 1.0 );
        float seeFine = 1.0 - smoothstep( 0.35, 0.85, dotAt * 44.0 ), seeCoarse = 1.0 - smoothstep( 0.35, 0.85, dotAt * 23.0 );
        roughnessFactor = clamp( roughnessFactor + ( fine.w - 0.5 ) * 0.22 * seeFine + ( wide1.w - 0.5 ) * 0.16, 0.05, 1.0 );`)
      .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
        // none of it at the very edge of the ball, where a grain seen from the side only makes the outline ragged
        vec3 slope = ( fine.xyz * 0.11 * seeFine + coarse.xyz * 0.05 * seeCoarse ) * smoothstep( 0.1, 0.5, dot( normal, normalize( vViewPosition ) ) );
        normal = normalize( normalMatrix * ( nAt - ( slope - nAt * dot( slope, nAt ) ) ) );`)
      // the lacquer: the studio's soft boxes stand clearly in it, over the grain; at the very edge, where all of it mirrors, it only made bright dots
      .replace("#include <lights_fragment_end>", "#include <lights_fragment_end>\nclearcoatSpecularIndirect *= mix( 0.3, 2.6, smoothstep( 0.05, 0.5, dot( nonPerturbedNormal, geometryViewDir ) ) );")
      .replace("#include <opaque_fragment>", `
        float lon = atan( nAt.x, max( nAt.z, 1e-4 ) );
        vec2 pAt = vec2( lon * ${PX.toFixed(2)}, ( asin( clamp( nAt.y, -1.0, 1.0 ) ) - ${((LAT0 + LAT1) / 2).toFixed(4)} ) * ${PX.toFixed(2)} + uBend * ${TH}.0 * ( 1.0 - cos( lon ) ) );
        float downAt = nAt.z > 0.0 ? max( fromVisor( pAt ) - ${RIM}.0, 0.0 ) : 200.0;
        outgoingLight *= ( 1.0 - 0.42 * exp( - downAt / 7.0 ) ) * ( 1.0 - 0.16 * exp( - downAt / 30.0 ) );
        outgoingLight *= 1.0 + ( fine.w - 0.5 ) * 0.13 * seeFine + ( coarse.w - 0.5 ) * 0.1 * seeCoarse;
        #include <opaque_fragment>`));
  }

  const light = new THREE.PointLight(look ? look.lightColor : ICE, 1, 5.5, 1.6);
  group.add(light);

  const haloCanvas = document.createElement("canvas");
  haloCanvas.width = haloCanvas.height = 128;
  const hg = haloCanvas.getContext("2d", { willReadFrequently: true })!;
  const grd = hg.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, "rgba(255,255,255,0.9)"); grd.addColorStop(0.3, "rgba(255,255,255,0.28)"); grd.addColorStop(1, "rgba(255,255,255,0)");
  hg.fillStyle = grd; hg.fillRect(0, 0, 128, 128);
  const halo = keep(new THREE.SpriteMaterial({ map: keep(new THREE.CanvasTexture(haloCanvas)), color: glow(ICE, 1), transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false }));
  const haloSprite = new THREE.Sprite(halo);
  haloSprite.scale.setScalar(BOT_R * 7);
  haloSprite.renderOrder = 4;
  haloSprite.visible = !ink && look?.halo !== 0; // in ink a glow would come out as a smudge
  group.add(haloSprite);

  const EX = [TW / 2 - EYE_X, TW / 2 + EYE_X];
  const CX = TW / 2;
  const CY = TH / 2;
  let drawn = "";

  function setFace(f: Face) {
    const open = Math.max(0, Math.min(1, f.open));
    // the open eyes can glance: they slide inside the visor, a little, never out of it
    const lx = f.mode === 0 && f.look ? Math.round(Math.max(-1, Math.min(1, f.look[0])) * LOOK_X) : 0;
    const ly = f.mode === 0 && f.look ? Math.round(Math.max(-1, Math.min(1, f.look[1])) * LOOK_Y) : 0;
    uBend.value = ((f.bend ?? 0) * PX) / TH;
    const key = `${f.mode}|${open.toFixed(2)}|${f.mode === 0 ? `${lx},${ly}` : f.mode === 3 ? 0 : f.phase.toFixed(2)}`;
    if (key === drawn) return;
    drawn = key;
    g.globalCompositeOperation = "source-over";
    g.globalAlpha = 1;
    g.fillStyle = "#000";
    g.fillRect(0, 0, TW, TH);
    const flat = (a: number, x: number) => {
      if (a <= 0.01) return;
      g.globalAlpha = a; g.fillStyle = EYE;
      pill(g, x - EYE_W / 2, CY - 5, EYE_W, 10);
      g.globalAlpha = 1;
    };
    const eye = (x: number, y = CY) => { g.fillStyle = EYE; const h = 10 + (EYE_H - 10) * open; pill(g, x - EYE_W / 2, y - h / 2, EYE_W, h); };
    if (f.mode === 0) {
      for (const x of EX) eye(x + lx, CY - ly);
    } else if (f.mode === 1) {
      // the two lines reach for each other and become one bar
      g.fillStyle = EYE;
      const L = CX - PILL_W / 2 + 52; // where the bar ends, inside the visor
      const x0 = EX[0] - EYE_W / 2 + (L - (EX[0] - EYE_W / 2)) * open;
      const x1 = EX[0] + EYE_W / 2 + (CX + 2 - (EX[0] + EYE_W / 2)) * open;
      pill(g, x0, CY - 6, x1 - x0, 12);
      pill(g, TW - x1, CY - 6, x1 - x0, 12);
      if (open > 0.6) {
        const hx = L + f.phase * (TW - L * 2);
        const hgr = g.createLinearGradient(hx - 46, 0, hx + 46, 0);
        hgr.addColorStop(0, "rgba(255,255,255,0)"); hgr.addColorStop(0.5, `rgba(255,255,255,${((open - 0.6) / 0.4).toFixed(2)})`); hgr.addColorStop(1, "rgba(255,255,255,0)");
        g.fillStyle = hgr;
        g.save(); g.beginPath(); g.rect(L, CY - 9, TW - L * 2, 18); g.clip();
        g.fillRect(hx - 46, CY - 9, 92, 18);
        g.restore();
      }
    } else if (f.mode === 2) {
      // the closed eyes are gone before the dots come: never two faces at once
      for (const x of EX) flat(1 - open * 2.5, x);
      g.fillStyle = EYE;
      const come = Math.max(0, (open - 0.4) / 0.6);
      for (let i = 0; i < 3; i++) {
        const lift = Math.max(0, Math.sin((f.phase - i * 0.16) * Math.PI * 2));
        g.globalAlpha = come * (0.5 + 0.5 * lift);
        g.beginPath(); g.arc(CX + (i - 1) * 60, CY - lift * 9, 15, 0, Math.PI * 2); g.fill();
      }
      g.globalAlpha = 1;
    } else {
      // done: one eye opens as it always does; the other is drawn as a tick, short stroke first
      eye(EX[0]);
      flat(1 - open * 2.5, EX[1]);
      const u = 94;
      const x = EX[1] + 4;
      const a: [number, number] = [x - 0.5 * u, CY - 0.02 * u];
      const b: [number, number] = [x - 0.14 * u, CY + 0.36 * u];
      const d: [number, number] = [x + 0.52 * u, CY - 0.4 * u];
      const l1 = Math.hypot(b[0] - a[0], b[1] - a[1]);
      const l2 = Math.hypot(d[0] - b[0], d[1] - b[1]);
      const len = Math.max(0, (open - 0.25) / 0.75) * (l1 + l2);
      if (len > 0.5) {
        g.strokeStyle = EYE; g.lineWidth = 27; g.lineCap = "round"; g.lineJoin = "round";
        g.beginPath(); g.moveTo(a[0], a[1]);
        const k1 = Math.min(1, len / l1);
        g.lineTo(a[0] + (b[0] - a[0]) * k1, a[1] + (b[1] - a[1]) * k1);
        if (len > l1) { const k2 = (len - l1) / l2; g.lineTo(b[0] + (d[0] - b[0]) * k2, b[1] + (d[1] - b[1]) * k2); }
        g.stroke();
      }
    }
    eyeTex.needsUpdate = true;
  }
  setFace({ mode: 0, open: 1, phase: 0 });

  // the white ball is lit by the room; it needs no lamp of its own, so this one stays dark
  const key = new THREE.PointLight(0xffffff, 0, 1, 2);
  return { group, light, key, halo, setFace, dispose() { for (const d of disposables) d.dispose(); } };
}
