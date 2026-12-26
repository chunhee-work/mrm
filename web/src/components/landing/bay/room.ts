import * as THREE from "three";
import { Reflector } from "three/addons/objects/Reflector.js";
import { CAPPED, MIRROR_READ } from "./hdr";
import { light, type Look } from "./looks";
import { bake } from "./reflections";

/**
 * The studio: a wall that is almost nothing, a floor that is a quiet mirror near the car and turns into the wall
 * further out without an edge, one thin line round the turntable, and the soft boxes the paint mirrors.
 */

export const ICE = new THREE.Color(0xbfe9ff);
export const AMBER = new THREE.Color(0xffb020);
export const GO = new THREE.Color(0x3ddc97);

/** A colour brighter than white, so the bloom pass picks it up as a light. */
export const glow = (c: THREE.Color, k: number) => c.clone().multiplyScalar(k);

/** The mirror's own picture, in dots: as many as a square of 1024 has, in the shape of a window */
const MIRROR = [1360, 768] as const;

/** Radius of the turntable, in metres: a hand's width more than the car needs to turn on it. A phone's frame has room for a little less. */
const TABLE_R = { wide: 2.4, narrow: 2.25 };

/** What the car's paint and glass reflect: a few big soft boxes in a dark room, each one brightest in its middle. */
export function buildEnvironment(renderer: THREE.WebGLRenderer, studio: Look["studio"]): THREE.Texture {
  const scene = new THREE.Scene();
  scene.background = light(studio.dark);
  const plane = new THREE.PlaneGeometry(1, 1);
  const materials: THREE.ShaderMaterial[] = [];
  for (const b of studio.boxes) {
    const m = new THREE.ShaderMaterial({
      side: THREE.DoubleSide, transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending,
      uniforms: { uLight: { value: new THREE.Color(b.color ?? 0xffffff).multiplyScalar(b.light) }, uSoft: { value: new THREE.Vector2(Math.max(b.soft[0], 0.02), Math.max(b.soft[1], 0.02)) } },
      vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }",
      fragmentShader: `
        uniform vec3 uLight; uniform vec2 uSoft; varying vec2 vUv;
        ${CAPPED}
        void main() {
          vec2 e = min( vUv, 1.0 - vUv ) * 2.0;
          vec2 k = smoothstep( vec2( 0.0 ), uSoft, e );
          gl_FragColor = capped( vec4( uLight * k.x * k.y, 1.0 ) );
        }`,
    });
    materials.push(m);
    const mesh = new THREE.Mesh(plane, m);
    mesh.position.set(...b.at);
    if (Math.abs(b.at[0] - b.to[0]) + Math.abs(b.at[2] - b.to[2]) < 0.01) mesh.up.set(0, 0, 1);
    mesh.lookAt(...b.to);
    mesh.scale.set(b.size[0], b.size[1], 1);
    scene.add(mesh);
  }
  const tex = bake(renderer, scene, studio.blur);
  plane.dispose();
  for (const m of materials) m.dispose();
  return tex;
}

// The wall, as a colour for every direction the viewer can look in. The floor uses the same lines to turn into it.
const BACKDROP = `
  uniform vec3 uWall; uniform vec3 uGlow; uniform vec4 uGlowAt;
  vec3 backdrop( vec3 d ) {
    vec2 q = ( d.xy - uGlowAt.zw ) / uGlowAt.xy;
    return uWall + uGlow * exp( - dot( q, q ) ) * smoothstep( -0.2, 0.5, d.z );
  }`;

const FLOOR_VERTEX = `
  uniform mat4 textureMatrix; varying vec4 vUv; varying vec3 vAt;
  void main() {
    vUv = textureMatrix * vec4( position, 1.0 );
    vec4 w = modelMatrix * vec4( position, 1.0 );
    vAt = w.xyz;
    gl_Position = projectionMatrix * viewMatrix * w;
  }`;

/** The floor's own shader. With a mirror it reads the room through \`sane()\`, which guardMirror() writes in: see hdr.ts. */
export const floorShader = (mirror: boolean) => `
  uniform vec3 color; uniform sampler2D tDiffuse;
  uniform vec3 uFloor; uniform vec3 uPool; uniform vec4 uPoolAt; uniform vec2 uUnder; uniform vec4 uMirror; uniform vec2 uDot; uniform float uShade;
  uniform vec2 uTurn; uniform vec3 uFoot; uniform vec3 uWheels; uniform vec2 uEnds;
  uniform vec3 uRing; uniform vec3 uDone; uniform float uSweep; uniform vec3 uDots; uniform vec3 uScanAt; uniform float uR;
  varying vec4 vUv; varying vec3 vAt;
  float sq( float x ) { return x * x; }
  ${BACKDROP}
  ${CAPPED}
  void main() {
    vec3 ray = vAt - cameraPosition;
    ray /= max( length( ray ), 1e-4 );
    float r = length( vAt.xz );
    // the same place on the turntable, which turns with the car
    vec2 q = vec2( vAt.x * uTurn.x - vAt.z * uTurn.y, vAt.x * uTurn.y + vAt.z * uTurn.x );
    // how far from the car's footprint, in metres (below zero: under it)
    vec2 b = abs( q ) - uFoot.xy;
    float d = length( max( b, 0.0 ) ) + min( max( b.x, b.y ), 0.0 ) - uFoot.z;
    float off = max( d, 0.0 );

    // what falls on it: a pool of light, and the car's soft shade in the middle of it, darkest where the tyres stand
    vec2 pq = ( vAt.xz - uPoolAt.xy ) / uPoolAt.zw;
    vec3 col = uFloor + uPool * exp( - dot( pq, pq ) ) * ( 1.0 - uUnder.x * exp( - sq( length( vAt.xz - uPoolAt.xy ) / uUnder.y ) ) );
    vec2 wq = ( abs( q - vec2( uWheels.x, 0.0 ) ) - vec2( uWheels.y, uWheels.z ) ) / vec2( 0.3, 0.17 );
    float shade = max( exp( - sq( off / 0.34 ) ), 0.55 * exp( - off / 0.8 ) );
    shade = 1.0 - ( 1.0 - shade * uShade ) * ( 1.0 - 0.85 * uShade * exp( - dot( wq, wq ) ) );
    col *= 1.0 - shade;

    // what it mirrors: more of it the flatter you look; a polished floor is no looking-glass, so it is soft even at the tyres,
    // and softer and fainter away from the car
    vec3 seen = backdrop( vec3( ray.x, - ray.y, ray.z ) );
    ${mirror ? `
    ${MIRROR_READ}
    // never sharper than a few dots of the mirror's picture, or its bright edges tear into steps; and stretched toward the
    // viewer, the way a lacquered floor draws a light out. White is the most it shows: a lamp would leave a burnt streak
    float lod = clamp( log2( 2.6 + off * uMirror.w ), 0.0, 6.0 );
    vec2 at = vUv.xy / max( vUv.w, 1e-4 );
    vec2 px = exp2( lod ) * uDot * 0.7;
    vec3 soft = min( sane( textureLod( tDiffuse, at, lod ).rgb ), 1.0 ) * 0.22;
    soft += min( sane( textureLod( tDiffuse, at + px * vec2( 0.3, 1.1 ), lod ).rgb ), 1.0 ) * 0.18;
    soft += min( sane( textureLod( tDiffuse, at + px * vec2( -0.3, -1.1 ), lod ).rgb ), 1.0 ) * 0.18;
    soft += min( sane( textureLod( tDiffuse, at + px * vec2( -0.4, 2.3 ), lod ).rgb ), 1.0 ) * 0.11;
    soft += min( sane( textureLod( tDiffuse, at + px * vec2( 0.4, -2.3 ), lod ).rgb ), 1.0 ) * 0.11;
    soft += min( sane( textureLod( tDiffuse, at + px * vec2( 1.0, -0.2 ), lod ).rgb ), 1.0 ) * 0.1;
    soft += min( sane( textureLod( tDiffuse, at + px * vec2( -1.0, 0.2 ), lod ).rgb ), 1.0 ) * 0.1;
    vec3 shown = mix( soft, min( base.rgb, 1.0 ), 0.06 * ( 1.0 - smoothstep( 0.0, 0.1, off ) ) );
    seen = mix( seen, shown, exp( - off / uMirror.z ) );` : ""}
    float flat1 = 1.0 - clamp( - ray.y, 0.0, 1.0 );
    float much = uMirror.x + uMirror.y * flat1 * flat1 * flat1 * flat1 * flat1;
    col += seen * much * mix( 0.35, 1.0, smoothstep( -0.35, 0.06, d ) ); // under the car itself there is little to mirror

    // the dotted glow under the car while the light passes: strongest beside the sheet, soft on every side
    if ( uScanAt.y > 0.002 ) {
      vec2 g = q / 0.075;
      float px2 = fwidth( g.x ) + fwidth( g.y );
      float dot1 = ( 1.0 - smoothstep( 0.12, 0.2 + px2 * 0.5, length( fract( g ) - 0.5 ) ) ) * ( 1.0 - smoothstep( 0.5, 1.1, px2 ) );
      float under = exp( - sq( max( d + 0.12, 0.0 ) / 0.42 ) );
      float behind = q.x - uScanAt.x;
      float here = exp( - sq( behind / 0.34 ) ) + 0.32 * ( 1.0 - smoothstep( -0.5, 0.1, behind ) ) * exp( min( behind, 0.0 ) / 1.3 );
      col += uDots * uScanAt.y * under * here * ( 0.12 + dot1 );
    }

    // the turntable's one line; when the case is done it closes in green from the far side to the viewer's feet
    float wide = fwidth( r );
    float line = 1.0 - smoothstep( 0.004, 0.006 + wide * 1.4, abs( r - uR ) );
    vec2 round1 = r > 0.5 ? vAt.xz : vec2( 0.0, 1.0 );
    float turn = abs( atan( round1.x, round1.y ) ) / 3.14159265;
    float green = uSweep > 0.001 ? 1.0 - smoothstep( uSweep - 0.12, uSweep, turn ) : 0.0;
    col += mix( uRing, uDone, green ) * line;
    // and the green lies softly on the floor on both sides of its line
    col += uDone * green * ( 0.16 * exp( - sq( ( r - uR ) / 0.13 ) ) + 0.05 * exp( - sq( ( r - uR ) / 0.42 ) ) );

    // far out the floor is the wall
    col = mix( col, backdrop( ray ), smoothstep( uEnds.x, uEnds.y, r ) );
    gl_FragColor = capped( vec4( col, 1.0 ) );
  }`;

export type Room = {
  group: THREE.Group;
  /** the floor's mirror, when there is one */
  reflector: Reflector | null;
  /** heading of the turntable in radians; how far the car's parts stand out from it, 0..1; how much of the light it has */
  turn(rad: number, apart: number, lit: number): void;
  /** the scan over the floor: where along the car, and how far its light is up */
  scan(at: number, on: number): void;
  /** the green line, 0..1 of the way round */
  done(k: number): void;
  /** where the light on the floor is centred, how far it reaches across and away from the viewer, how strong it is, and how dark it is under something that floats there */
  pool(x: number, z: number, across: number, away: number, strength: number, under: number): void;
  /** how much of the light on the wall there is, and which way it is: the `x` of the direction the viewer looks in to see its middle */
  wall(strength: number, x: number): void;
  /** no mirror from here on: the same floor without it */
  plain(): void;
  dispose(): void;
};

/** Where the car stands: half its footprint, and its wheels (their middle, half the wheelbase, half the track). */
export type Stand = { foot: [number, number]; wheels: [number, number, number] };

/** `mirror`: whether the floor mirrors the car. A phone does without: it draws the whole room a second time. */
export function buildRoom(look: Look, stand: Stand, narrow: boolean, mirror: boolean): Room {
  const group = new THREE.Group();
  const w = look.wall, f = look.floor;
  const wall = { uWall: { value: light(w.color) }, uGlow: { value: light(w.glow) }, uGlowAt: { value: new THREE.Vector4(w.wide, w.high, 0, w.up) } };
  const shared = {
    ...wall,
    uFloor: { value: light(f.color) }, uPool: { value: light(f.pool) }, uPoolAt: { value: new THREE.Vector4(0, 0, f.poolWide, f.poolWide) }, uUnder: { value: new THREE.Vector2(0, 0.62) },
    uMirror: { value: new THREE.Vector4(f.mirror[0], f.mirror[1], f.mirrorFades, f.mirrorSoftens) }, uDot: { value: new THREE.Vector2(1 / MIRROR[0], 1 / MIRROR[1]) }, uShade: { value: f.shade },
    uTurn: { value: new THREE.Vector2(1, 0) }, uFoot: { value: new THREE.Vector3(stand.foot[0], stand.foot[1], 0.16) }, uWheels: { value: new THREE.Vector3(...stand.wheels) },
    uEnds: { value: new THREE.Vector2(...f.ends) }, uRing: { value: light(f.ring) }, uDone: { value: light(f.done) }, uSweep: { value: 0 },
    uDots: { value: light(f.dots) }, uScanAt: { value: new THREE.Vector3() }, uR: { value: narrow ? TABLE_R.narrow : TABLE_R.wide },
  };

  const poolLight = light(f.pool), wallLight = light(w.glow), ringLight = light(f.ring);

  const dome = new THREE.Mesh(new THREE.SphereGeometry(45, 32, 24), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, uniforms: wall,
    vertexShader: "varying vec3 vAt; void main() { vec4 w = modelMatrix * vec4( position, 1.0 ); vAt = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }",
    fragmentShader: `varying vec3 vAt; ${BACKDROP} ${CAPPED} void main() { vec3 d = vAt - cameraPosition; gl_FragColor = capped( vec4( backdrop( d / max( length( d ), 1e-4 ) ), 1.0 ) ); }`,
  }));
  dome.renderOrder = -10;
  group.add(dome);

  const plate = new THREE.PlaneGeometry(80, 80);
  const lay = (m: THREE.Mesh) => { m.rotation.x = -Math.PI / 2; m.renderOrder = -5; group.add(m); return m; };
  const empty = { color: { value: null }, tDiffuse: { value: null }, textureMatrix: { value: null } };
  const bare = lay(new THREE.Mesh(plate, new THREE.ShaderMaterial({ uniforms: { ...shared, textureMatrix: { value: new THREE.Matrix4() } }, vertexShader: FLOOR_VERTEX, fragmentShader: floorShader(false).replace("uniform vec3 color; uniform sampler2D tDiffuse;", "") })));
  let reflector: Reflector | null = null;
  if (mirror) {
    reflector = new Reflector(plate, { textureWidth: MIRROR[0], textureHeight: MIRROR[1], clipBias: 0.002, multisample: 4, shader: { name: "Floor", uniforms: empty, vertexShader: FLOOR_VERTEX, fragmentShader: floorShader(true) } });
    Object.assign((reflector.material as THREE.ShaderMaterial).uniforms, shared);
    // the softer copies of the mirror picture are made by the graphics card
    const seen = reflector.getRenderTarget().texture;
    seen.generateMipmaps = true;
    seen.minFilter = THREE.LinearMipmapLinearFilter;
    lay(reflector);
    bare.visible = false;
  }

  return {
    group, reflector,
    turn(rad, apart, lit) {
      shared.uTurn.value.set(Math.cos(rad), Math.sin(rad));
      shared.uRing.value.copy(ringLight).multiplyScalar(lit);
      // floating parts throw a wider, thinner shade
      shared.uFoot.value.set(stand.foot[0] + 0.3 * apart, stand.foot[1] + 0.35 * apart, 0.16 + 0.1 * apart);
      shared.uWheels.value.z = stand.wheels[2] + 0.34 * apart;
      shared.uShade.value = f.shade * (1 - 0.25 * apart);
    },
    scan(at, on) { shared.uScanAt.value.set(at, on, 0); },
    done(k) { shared.uSweep.value = k * 1.14; },
    pool(x, z, across, away, strength, under) {
      shared.uPoolAt.value.set(x, z, f.poolWide * across, f.poolWide * away);
      shared.uPool.value.copy(poolLight).multiplyScalar(strength);
      shared.uUnder.value.x = under;
    },
    wall(strength, x) { wall.uGlow.value.copy(wallLight).multiplyScalar(strength); wall.uGlowAt.value.z = x; },
    plain() { if (reflector) { reflector.visible = false; bare.visible = true; } },
    dispose() {
      plate.dispose(); dome.geometry.dispose();
      (dome.material as THREE.Material).dispose(); (bare.material as THREE.Material).dispose();
      reflector?.dispose();
    },
  };
}
