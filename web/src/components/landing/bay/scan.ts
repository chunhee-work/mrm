import * as THREE from "three";
import type { Part } from "./car";
import type { Look } from "./looks";
import { light } from "./looks";
import { BOT_R } from "./bot";
import { CAPPED } from "./hdr";
import { clamp01, lerp } from "./math";

/**
 * The sheet of light the ball holds over the car: a thin upright fan, square to the car, from the ball's face down to
 * the skin. It lives in the car's own space. It is only just there: brightest at the ball, soft on both sides, and it
 * ends where the car stops it.
 */

const BINS = 48;

export type Sheet = {
  mesh: THREE.Mesh;
  /** `from`: the ball's face in the car's space. `on` 0..1. `ahead`: how many metres nearer to the nose than the ball the light meets the car */
  set(from: THREE.Vector3, on: number, ahead: number): void;
  dispose(): void;
};

/** How high the car stands, and how far it reaches on the ball's side and on the other one, along its length: the fan is only as wide as what it lights. */
function section(parts: Part[]) {
  const x0 = -2.3, x1 = 2.3;
  const pts: [number, number][][] = Array.from({ length: BINS }, () => []);
  const v = new THREE.Vector3();
  for (const p of parts) {
    const at = p.mesh.geometry.getAttribute("position");
    const step = Math.max(1, Math.floor(at.count / 900));
    for (let i = 0; i < at.count; i += step) {
      v.fromBufferAttribute(at, i).multiply(p.mesh.scale).add(p.home); // a right-hand part is the left-hand one turned over
      const b = Math.floor(((v.x - x0) / (x1 - x0)) * BINS);
      if (b >= 0 && b < BINS) pts[b].push([v.y, v.z]);
    }
  }
  /** the angles, seen from a ball at (y, z), between which the car stands at `x`: 0 = straight down, larger = across the car */
  return (x: number, y: number, z: number): [number, number] => {
    const at = clamp01((x - x0) / (x1 - x0)) * (BINS - 1);
    const span = (b: number): [number, number] => {
      let a = Infinity, c = -Infinity;
      for (const [py, pz] of pts[Math.max(0, Math.min(BINS - 1, b))]) { const th = Math.atan2(pz - z, Math.max(0.05, y - py)); if (th < a) a = th; if (th > c) c = th; }
      return a <= c ? [a, c] : [0.2, 0.9];
    };
    const i = Math.floor(at), f = at - i;
    const p = span(i), q = span(i + 1);
    return [lerp(p[0], q[0], f), lerp(p[1], q[1], f)];
  };
}

export function buildSheet(parts: Part[], look: Look): Sheet {
  const widthAt = section(parts);
  // u runs across the fan, v out from the ball
  const geometry = new THREE.PlaneGeometry(1, 1, 24, 8);
  geometry.translate(0.5, 0.5, 0);
  const material = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide,
    blending: look.picture.blend === "add" ? THREE.AdditiveBlending : THREE.NormalBlending,
    uniforms: { uFrom: { value: new THREE.Vector3() }, uLean: { value: 0 }, uSpan: { value: new THREE.Vector2(0, 1) }, uOn: { value: 0 }, uColor: { value: light(look.scan.sheetColor) }, uK: { value: look.scan.sheet } },
    vertexShader: `
      uniform vec3 uFrom; uniform vec2 uSpan; uniform float uLean; varying vec2 vAt;
      const float REACH = 2.7;
      void main() {
        vAt = vec2( position.x, position.y * REACH );
        float a = mix( uSpan.x, uSpan.y, position.x );
        vec3 p = uFrom + vec3( uLean, - cos( a ), sin( a ) ) * vAt.y;
        vec4 eye = modelViewMatrix * vec4( p, 1.0 );
        gl_Position = projectionMatrix * eye;
        // where it leaves the ball it counts as in front of it, or the round shell would cut the light off with a sharp edge
        vec4 before = projectionMatrix * vec4( eye.xy, eye.z + ${(BOT_R * 2).toFixed(2)} * ( 1.0 - step( 0.5, vAt.y ) ), 1.0 );
        gl_Position.z = before.z / max( before.w, 0.05 ) * gl_Position.w;
      }`,
    fragmentShader: `
      uniform vec3 uColor; uniform float uOn; uniform float uK; varying vec2 vAt;
      ${CAPPED}
      void main() {
        // soft on both sides, hottest at the ball, thinning on the way, gone before its own end
        float side = smoothstep( 0.0, 0.5, vAt.x ) * ( 1.0 - smoothstep( 0.5, 1.0, vAt.x ) );
        float r = max( vAt.y, 0.0 );
        float far = 0.16 / ( r + 0.16 ) + 0.22;
        float gone = 1.0 - smoothstep( 1.5, 2.7, r );
        float born = smoothstep( 0.0, 0.03, r );
        gl_FragColor = capped( vec4( uColor, uK * uOn * side * far * gone * born ) );
      }`,
  });
  const mesh = new THREE.Mesh(geometry, material);
  mesh.frustumCulled = false;
  mesh.renderOrder = 7; // after the ball's face, which it starts on
  mesh.visible = false;
  return {
    mesh,
    set(from, on, ahead) {
      mesh.visible = on > 0.003;
      if (!mesh.visible) return;
      material.uniforms.uOn.value = on;
      material.uniforms.uFrom.value.copy(from);
      material.uniforms.uLean.value = ahead / 1.4;
      const [a, b] = widthAt(from.x, from.y, from.z);
      const pad = (b - a) * 0.3;
      material.uniforms.uSpan.value.set(a - pad, b + pad);
    },
    dispose() { geometry.dispose(); material.dispose(); },
  };
}
