import * as THREE from "three";
import type { Car, Part } from "./car";
import type { Look } from "./looks";
import { light } from "./looks";
import { CAPPED } from "./hdr";

/**
 * Soft lights: a round glow that has no edge and no rays, always turned to the viewer; and the head lamps at the ending,
 * which are two of those each (a small hot core, a wide faint halo) and a pool of light on the floor in front of the car.
 */

const QUAD_VERTEX = "varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }";
const additive = (look: Look) => (look.picture.blend === "add" ? THREE.AdditiveBlending : THREE.NormalBlending);

export type SoftLight = { mesh: THREE.Mesh; set(at: THREE.Vector3, facing: THREE.Quaternion, size: number, strength: number): void; dispose(): void };

/** `tight`: how small its bright middle is (0.002 a point, 0.05 a cloud) */
export function softLight(look: Look, color: THREE.Color, tight: number, over = true): SoftLight {
  const geometry = new THREE.PlaneGeometry(1, 1);
  const material = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, depthTest: !over, blending: additive(look),
    uniforms: { uColor: { value: color }, uK: { value: 0 }, uTight: { value: tight } },
    vertexShader: QUAD_VERTEX,
    fragmentShader: `
      uniform vec3 uColor; uniform float uK; uniform float uTight; varying vec2 vUv;
      ${CAPPED}
      void main() {
        float r = length( vUv - 0.5 ) * 2.0;
        float gone = 1.0 - smoothstep( 0.0, 1.0, r );
        gl_FragColor = capped( vec4( uColor, uK * gone * gone * uTight / ( uTight + r * r ) ) );
      }`,
  });
  const mesh = new THREE.Mesh(geometry, material);
  mesh.renderOrder = 12;
  mesh.visible = false;
  return {
    mesh,
    set(at, facing, size, strength) {
      mesh.visible = strength > 0.002;
      if (!mesh.visible) return;
      mesh.position.copy(at); mesh.quaternion.copy(facing); mesh.scale.setScalar(size);
      material.uniforms.uK.value = strength;
    },
    dispose() { geometry.dispose(); material.dispose(); },
  };
}

export type Lamps = {
  /**
   * `lit` 0..1; `facing` 0..1, how squarely the car faces the viewer; `lean`: the mouse, -1..1 each way, already eased;
   * `side`: which way the car's own right is on the screen (-1 or 1)
   */
  set(lit: number, facing: number, lean: { x: number; y: number }, side: number, view: { quat: THREE.Quaternion; right: THREE.Vector3; up: THREE.Vector3 }): void;
  dispose(): void;
};

const BEAM = 9;
/** how far the light on the floor swings after the mouse, each way */
const SWING = (7 * Math.PI) / 180;

export function buildLamps(scene: THREE.Scene, car: Car, look: Look, narrow: boolean, layer: number): Lamps {
  const color = light(look.lamps.color);
  const beamGeo = new THREE.PlaneGeometry(BEAM, 5);
  beamGeo.rotateX(-Math.PI / 2);
  beamGeo.translate(BEAM / 2, 0, 0);
  const at = new THREE.Vector3();
  const each = car.lamps.map((lamp: Part) => {
    const core = softLight(look, color, 0.012), halo = softLight(look, color, 0.05);
    core.mesh.layers.set(layer); halo.mesh.layers.set(layer);
    halo.mesh.renderOrder = 11;
    scene.add(core.mesh, halo.mesh);
    const floor = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: additive(look),
      uniforms: { uColor: { value: color }, uK: { value: 0 } },
      vertexShader: QUAD_VERTEX,
      fragmentShader: `
        uniform vec3 uColor; uniform float uK; varying vec2 vUv;
        ${CAPPED}
        void main() {
          // u runs away from the car: hottest a step in front of it, wider and fainter from there on
          float u = clamp( vUv.x, 0.0, 1.0 );
          float v = ( vUv.y - 0.5 ) * 2.0 / ( 0.16 + 0.62 * u );
          float along = smoothstep( 0.0, 0.14, u ) * exp( - u * 3.2 ) * ( 1.0 - u * u );
          gl_FragColor = capped( vec4( uColor, uK * along * exp( - v * v ) ) );
        }`,
    });
    const pool = new THREE.Mesh(beamGeo, floor);
    pool.renderOrder = 2;
    pool.layers.set(layer);
    pool.visible = false;
    pool.position.set(lamp.home.x - 0.1, 0.007, lamp.home.z);
    car.group.add(pool); // it hangs from the lamp, so it can swing a little to one side
    return { lamp, core, halo, floor, pool };
  });
  return {
    set(lit, facing, lean, side, view) {
      const x = lean.x * lit, y = lean.y * lit;
      for (const l of each) {
        const k = lit * facing;
        l.pool.visible = lit > 0.003;
        l.pool.rotation.y = -x * side * SWING;
        l.floor.uniforms.uK.value = lit * look.lamps.floor;
        at.set(l.lamp.home.x + 0.05, l.lamp.home.y, l.lamp.home.z).applyMatrix4(car.group.matrixWorld);
        // the lamp on the mouse's side burns a touch brighter, and the glow round each one drifts a little that way
        const near = THREE.MathUtils.clamp(at.dot(view.right) * 1.4, -1, 1) * x;
        l.core.set(at, view.quat, 0.55, k * look.lamps.core * (1 + near * 0.18));
        at.addScaledVector(view.right, x * 0.16).addScaledVector(view.up, y * 0.1);
        l.halo.set(at, view.quat, narrow ? 2.6 : 3.4, k * look.lamps.halo * (1 + near * 0.18));
      }
    },
    dispose() {
      beamGeo.dispose();
      for (const l of each) { l.core.dispose(); l.halo.dispose(); l.floor.dispose(); }
    },
  };
}
