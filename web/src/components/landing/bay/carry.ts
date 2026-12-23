import * as THREE from "three";
import type { Look } from "./looks";
import { light } from "./looks";
import { CAPPED } from "./hdr";
import { smooth } from "./math";

/**
 * What takes a damaged part to its row on the claim form: one small amber light with a short tail. It leaves the part
 * upward, goes over the car through the air and lands on the row, which then starts to write. One at a time, no line left behind.
 */

const N = 22;
/** the tail's length, as a share of the way */
const TAIL = 0.2;

export type Carried = {
  mesh: THREE.Mesh;
  /** `k` 0..1 of the way along a curve of four points; `pixel`: metres under one css pixel, one metre from the viewer */
  set(k: number, way: [THREE.Vector3, THREE.Vector3, THREE.Vector3, THREE.Vector3], eye: THREE.Vector3, pixel: number): void;
  dispose(): void;
};

export function buildCarried(look: Look): Carried {
  const geometry = new THREE.BufferGeometry();
  const pos = new Float32Array((N + 1) * 6), at = new Float32Array((N + 1) * 4);
  const index: number[] = [];
  for (let i = 0; i <= N; i++) {
    at.set([i / N, -1, i / N, 1], i * 4);
    if (i < N) index.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2);
  }
  geometry.setAttribute("position", new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage));
  geometry.setAttribute("aAt", new THREE.BufferAttribute(at, 2));
  geometry.setIndex(index);
  const material = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, depthTest: false, side: THREE.DoubleSide,
    blending: look.picture.blend === "add" ? THREE.AdditiveBlending : THREE.NormalBlending,
    uniforms: { uColor: { value: light(look.carried.color, look.carried.light) }, uK: { value: 0 } },
    vertexShader: "attribute vec2 aAt; varying vec2 vAt; void main() { vAt = aAt; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }",
    fragmentShader: `
      uniform vec3 uColor; uniform float uK; varying vec2 vAt;
      ${CAPPED}
      void main() {
        // vAt.x: 0 at the end of the tail, 1 at the head, which is round
        float head = smoothstep( 0.0, 1.0, clamp( vAt.x, 0.0, 1.0 ) );
        float across = 1.0 - smoothstep( 0.1, 1.0, abs( vAt.y ) );
        float end = 1.0 - smoothstep( 0.965, 1.0, vAt.x );
        gl_FragColor = capped( vec4( uColor, uK * across * head * head * end ) );
      }`,
  });
  const mesh = new THREE.Mesh(geometry, material);
  mesh.frustumCulled = false;
  mesh.visible = false;
  const p = new THREE.Vector3(), q = new THREE.Vector3(), side = new THREE.Vector3(), out = new THREE.Vector3();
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
        const w = far * pixel * (0.5 + 2.1 * (i / N));
        pos.set([p.x - side.x * w, p.y - side.y * w, p.z - side.z * w, p.x + side.x * w, p.y + side.y * w, p.z + side.z * w], i * 6);
      }
      geometry.attributes.position.needsUpdate = true;
      material.uniforms.uK.value = Math.min(1, k * 7, (1 - k) * 9);
    },
    dispose() { geometry.dispose(); material.dispose(); },
  };
}
