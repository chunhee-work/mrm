import * as THREE from "three";
import type { Car, Part } from "./car";
import type { Look } from "./looks";
import { light } from "./looks";
import { CAPPED } from "./hdr";

/**
 * The head lamps at the ending. Each has a glow round it, the way a lamp has in the air of a dark room: hot in the middle,
 * soft and round, wider and fainter outward without an end one could point at, and no rays. Round that stand two thin soft
 * rings, as when a lamp is seen through glass: the owner asked to keep them (2026-12-26), but never glaring. And both lamps
 * together put a warm pool of light on the floor in front of the car, in which its front tyres stand.
 */

const QUAD_VERTEX = "varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }";

export type Lamps = {
  /**
   * `lit` 0..1; `facing` 0..1, how squarely the car faces the viewer; `lean`: the mouse, -1..1 each way, already eased;
   * `side`: which way the car's own right is on the screen (-1 or 1)
   */
  set(lit: number, facing: number, lean: { x: number; y: number }, side: number, view: { quat: THREE.Quaternion; right: THREE.Vector3; up: THREE.Vector3 }): void;
  dispose(): void;
};

/** how wide the glow is all in all, in metres, and how strong its three rounds are, from the hot middle outward */
const GLOW = 4.6, ROUNDS = [0.46, 0.08, 0.018];
/** the two rings round a lamp: how far out, how soft (both in metres) and how strong. Never even all the way round */
const RINGS = [[0.62, 0.045, 0.034], [1.08, 0.075, 0.013]] as const;
/** the light on the floor: a warm white, how strong, and the piece of floor it lies on (metres along the car from `from`, and across) */
const POOL = { color: [1.0, 0.965, 0.91] as const, light: 0.13, from: 0.7, long: 8, wide: 9 };
/** how far the light on the floor swings after the mouse, each way */
const SWING = (7 * Math.PI) / 180;

export function buildLamps(scene: THREE.Scene, car: Car, look: Look, layer: number): Lamps {
  const color = light(look.lamps.color);
  const blending = look.picture.blend === "add" ? THREE.AdditiveBlending : THREE.NormalBlending;
  const quad = new THREE.PlaneGeometry(1, 1);
  const at = new THREE.Vector3();
  const each = car.lamps.map((lamp: Part) => {
    const material = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, depthTest: false, blending,
      uniforms: { uColor: { value: color }, uK: { value: 0 }, uLean: { value: new THREE.Vector2() }, uTurn: { value: Math.sign(lamp.home.z) * 1.1 } },
      vertexShader: QUAD_VERTEX,
      fragmentShader: `
        uniform vec3 uColor; uniform float uK; uniform vec2 uLean; uniform float uTurn; varying vec2 vUv;
        ${CAPPED}
        void main() {
          vec2 p = ( vUv - 0.5 ) * ${GLOW.toFixed(1)};
          float r2 = dot( p, p );
          vec2 q = p - uLean; // the wide part of it drifts a little after the mouse
          float k = ${ROUNDS[0]} * exp( - r2 / 0.0081 ) + ${ROUNDS[1]} * exp( - r2 / 0.052 ) + ${ROUNDS[2]} * exp( - dot( q, q ) / 0.42 );
          float far = length( q );
          float turn = far > 0.01 ? atan( q.y, q.x ) + uTurn : 0.0;
          float some = 0.68 + 0.2 * sin( turn * 2.0 ) + 0.12 * sin( turn * 5.0 + 1.7 );
${RINGS.map(([out, soft, much]) => `          k += ${much} * some * exp( - ( far - ${out} ) * ( far - ${out} ) / ${(soft * soft).toFixed(5)} );`).join("\n")}
          k *= 1.0 - smoothstep( ${(GLOW * 0.34).toFixed(2)}, ${(GLOW * 0.5).toFixed(2)}, sqrt( r2 ) );
          gl_FragColor = capped( vec4( uColor, uK * k ) );
        }`,
    });
    const glow = new THREE.Mesh(quad, material);
    glow.renderOrder = 12;
    glow.visible = false;
    glow.scale.setScalar(GLOW);
    glow.layers.set(layer);
    scene.add(glow);
    return { lamp, glow, material };
  });

  // the floor: seen from low in front this is a narrow strip, so it is one soft shape for both lamps
  const nose = Math.max(...car.lamps.map((l) => l.home.x)), apart = Math.max(...car.lamps.map((l) => Math.abs(l.home.z)));
  const tyre = car.parts.find((p) => p.name === "wheelFL")?.home ?? new THREE.Vector3(1.4, 0, 0.75);
  const floorGeo = new THREE.PlaneGeometry(POOL.long, POOL.wide);
  floorGeo.rotateX(-Math.PI / 2);
  floorGeo.translate(POOL.long / 2 + POOL.from - nose, 0, 0);
  const floor = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending,
    uniforms: { uColor: { value: new THREE.Color().setRGB(...POOL.color) }, uK: { value: 0 } },
    vertexShader: "varying vec2 vAt; void main() { vAt = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }",
    fragmentShader: `
      uniform vec3 uColor; uniform float uK; varying vec2 vAt;
      ${CAPPED}
      float sq( float x ) { return x * x; }
      void main() {
        // metres ahead of the lamps, and across: a pool from each lamp, wider the further it reaches, and what the lit floor sends back under the bumper
        float x = vAt.x, z = abs( vAt.y );
        float ahead = max( x, 0.0 );
        float wide = 0.44 + 0.34 * ahead;
        float two = exp( - sq( ( z - ${apart.toFixed(3)} ) / wide ) ) + exp( - sq( ( z + ${apart.toFixed(3)} ) / wide ) );
        float far = smoothstep( - 1.5, 0.35, x ) * exp( - sq( ahead / 1.35 ) );
        // where a tyre stands no light gets in: the darkest spot is right at its foot
        float foot = exp( - sq( ( x - ${(tyre.x - nose).toFixed(3)} ) / 0.34 ) - sq( ( z - ${Math.abs(tyre.z).toFixed(3)} ) / 0.2 ) );
        float edge = ( 1.0 - smoothstep( 3.4, 4.4, z ) ) * ( 1.0 - smoothstep( 4.5, 6.5, x ) );
        gl_FragColor = capped( vec4( uColor, uK * two * far * edge * ( 1.0 - 0.9 * foot ) ) );
      }`,
  });
  const pool = new THREE.Mesh(floorGeo, floor);
  pool.renderOrder = 2;
  pool.layers.set(layer);
  pool.visible = false;
  pool.position.set(nose, 0.006, 0); // it turns about the lamps, so it can swing a little to one side
  car.group.add(pool);

  return {
    set(lit, facing, lean, side, view) {
      const x = lean.x * lit, y = lean.y * lit;
      pool.visible = lit > 0.003;
      pool.rotation.y = -x * side * SWING;
      floor.uniforms.uK.value = lit * POOL.light;
      for (const l of each) {
        const k = lit * facing;
        l.glow.visible = k > 0.002;
        at.copy(l.lamp.home).add(l.lamp.source).applyMatrix4(car.group.matrixWorld);
        // the lamp on the mouse's side burns a touch brighter
        const near = THREE.MathUtils.clamp(at.dot(view.right) * 1.4, -1, 1) * x;
        l.glow.position.copy(at); l.glow.quaternion.copy(view.quat);
        l.material.uniforms.uLean.value.set(x * 0.16, y * 0.1);
        l.material.uniforms.uK.value = k * (1 + near * 0.18);
      }
    },
    dispose() {
      quad.dispose(); floorGeo.dispose(); floor.dispose();
      for (const l of each) l.material.dispose();
    },
  };
}
