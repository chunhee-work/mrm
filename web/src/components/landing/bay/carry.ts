import * as THREE from "three";
import type { Look } from "./looks";
import { light } from "./looks";
import { CAPPED } from "./hdr";
import { smooth } from "./math";

/**
 * What takes a damaged part to its row on the claim form: one small round light with a thin tail. It leaves the part
 * upward, goes over the car through the air and lands on the row, which then starts to write. One at a time, no line left behind.
 */

const N = 24;
/** the tail's length, as a share of the way */
const TAIL = 0.26;
/** in css pixels: half the tail's width at the light, and half the light's own width with its glow */
const THIN = 0.75, ROUND = 9;

export type Carried = {
  mesh: THREE.Mesh;
  /** `k` 0..1 of the way along a curve of four points; `pixel`: metres under one css pixel, one metre from the viewer */
  set(k: number, way: [THREE.Vector3, THREE.Vector3, THREE.Vector3, THREE.Vector3], eye: THREE.Vector3, pixel: number): void;
  dispose(): void;
};

export function buildCarried(look: Look): Carried {
  const geometry = new THREE.BufferGeometry();
  const count = (N + 1) * 2 + 4;
  // the tail is a ribbon (x: how far along it, y: across), the light a small square after it (z = 1, x and y across it)
  const pos = new Float32Array(count * 3), at = new Float32Array(count * 3);
  const index: number[] = [];
  for (let i = 0; i <= N; i++) {
    at.set([i / N, -1, 0, i / N, 1, 0], i * 6);
    if (i < N) index.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2);
  }
  const h = (N + 1) * 2;
  at.set([-1, -1, 1, 1, -1, 1, 1, 1, 1, -1, 1, 1], h * 3);
  index.push(h, h + 1, h + 2, h, h + 2, h + 3);
  geometry.setAttribute("position", new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage));
  geometry.setAttribute("aAt", new THREE.BufferAttribute(at, 3));
  geometry.setIndex(index);
  const material = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, depthTest: false, side: THREE.DoubleSide,
    blending: look.picture.blend === "add" ? THREE.AdditiveBlending : THREE.NormalBlending,
    uniforms: { uColor: { value: light(look.carried.color, look.carried.light) }, uCore: { value: light(look.carried.core, look.carried.light) }, uK: { value: 0 } },
    vertexShader: "attribute vec3 aAt; varying vec3 vAt; void main() { vAt = aAt; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }",
    fragmentShader: `
      uniform vec3 uColor; uniform vec3 uCore; uniform float uK; varying vec3 vAt;
      ${CAPPED}
      void main() {
        if ( vAt.z > 0.5 ) {
          float r = length( vAt.xy );
          float core = 1.0 - smoothstep( 0.24, 0.36, r );
          float gone = 1.0 - smoothstep( 0.0, 1.0, r );
          gl_FragColor = capped( vec4( mix( uColor, uCore, core ), uK * max( core, 0.3 * gone * gone ) ) );
        } else {
          float along = clamp( vAt.x, 0.0, 1.0 );
          gl_FragColor = capped( vec4( uColor, uK * 0.55 * along * along * ( 1.0 - smoothstep( 0.2, 1.0, abs( vAt.y ) ) ) ) );
        }
      }`,
  });
  const mesh = new THREE.Mesh(geometry, material);
  mesh.frustumCulled = false;
  mesh.visible = false;
  const p = new THREE.Vector3(), q = new THREE.Vector3(), side = new THREE.Vector3(), out = new THREE.Vector3(), over = new THREE.Vector3();
  const curve = ([a, b, c, d]: THREE.Vector3[], u: number, to: THREE.Vector3) => {
    const v = 1 - u;
    return to.set(0, 0, 0).addScaledVector(a, v * v * v).addScaledVector(b, 3 * v * v * u).addScaledVector(c, 3 * v * u * u).addScaledVector(d, u * u * u);
  };
  return {
    mesh,
    set(k, way, eye, pixel) {
      mesh.visible = k > 0.001 && k < 0.999;
      if (!mesh.visible) return;
      const head = smooth(k);
      for (let i = 0; i <= N; i++) {
        const u = Math.max(0, head - TAIL * (1 - i / N));
        curve(way, u, p); curve(way, Math.min(1, u + 0.004), q);
        out.subVectors(p, eye);
        const far = out.length();
        side.subVectors(q, p).cross(out);
        if (side.lengthSq() < 1e-14) side.set(0, 1, 0); else side.normalize();
        const w = far * pixel * THIN * (0.6 + 0.4 * (i / N));
        pos.set([p.x - side.x * w, p.y - side.y * w, p.z - side.z * w, p.x + side.x * w, p.y + side.y * w, p.z + side.z * w], i * 6);
        if (i < N) continue;
        // the light itself, square to the viewer
        over.copy(side).cross(out).normalize();
        const r = far * pixel * ROUND;
        [[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach(([x, y], c) => pos.set([p.x + (side.x * x + over.x * y) * r, p.y + (side.y * x + over.y * y) * r, p.z + (side.z * x + over.z * y) * r], (h + c) * 3));
      }
      geometry.attributes.position.needsUpdate = true;
      material.uniforms.uK.value = Math.min(1, k * 8, (1 - k) * 9);
    },
    dispose() { geometry.dispose(); material.dispose(); },
  };
}
