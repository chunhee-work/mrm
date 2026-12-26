import * as THREE from "three";
import type { Look } from "./looks";
import { light } from "./looks";

/**
 * What the scene adds to the car's own surface, inside the surface's shader: the line of the scan and its slices, the
 * amber of a damaged part, a dim back for a panel that is only a sheet, and the shade that was worked out with the model.
 * That is one of two: how much light gets to a point on the shut car (dark in the seams and under the sills), and how much
 * once its part hangs in the air on its own. One program for the whole car, one set of shared numbers; a damaged part only
 * has an amber number of its own.
 */

export type Surface = {
  /** the way from the room into the car's own space (it stands on a turntable) */
  toCar: THREE.Matrix4;
  /** where the sheet of light cuts the car, in metres along it, and how far its light is up */
  scan(at: number, on: number): void;
  /** the ball, in the car's own space: only what faces it is lit */
  ball: THREE.Vector3;
  /** how far a damaged part has turned amber, 0..1: the colour runs along it, the way the scan went */
  amber(part: string, k: number): void;
  /** where a damaged part begins and ends, in metres along the car */
  reach(part: string, from: number, to: number): void;
  /** how clear the windows are, 0..1: black while the car is closed, see-through once it is open */
  clear(k: number): void;
  /** how far the car is apart, 0..1: the shade in its seams goes as they open */
  apart(k: number): void;
  /** hooks a material of the car up to all this; `sheet`: its back can be seen */
  dress(material: THREE.MeshStandardMaterial, finish: string, part: string | null, sheet: boolean): void;
};

/** how much of the scan's light a finish throws back: rubber and black plastic nearly nothing. What is inside the car gets none, or it would twinkle through the seams of the closed car */
const TAKES: Record<string, number> = { tyre: 0.25, rubber: 0.25, mesh: 0.25, satin: 0.6, plastic: 0.5, inner: 0, steel: 0, cast: 0, trim: 0, seat: 0, leather: 0 };

/** strips that shine by themselves are half round: brightest where they look at you, going dark to their sides. Lit evenly, a strip three times as bright as white breaks into steps along its rims */
const ROUND = new Set(["drl", "headGlow", "grilleLed", "tailGlow"]);

const put = (src: string, chunk: string, add: string) => {
  if (!src.includes(chunk)) throw new Error("the surface shader has changed: " + chunk);
  return src.replace(chunk, `${chunk}\n${add}`);
};

export function buildSurface(look: Look): Surface {
  const s = look.scan, a = look.amber;
  const shared = {
    uToCar: { value: new THREE.Matrix4() },
    uBall: { value: new THREE.Vector3(0, 2, -2) },
    uScan: { value: new THREE.Vector2(-9, 0) },
    uScanColor: { value: light(s.color) },
    uScanLine: { value: new THREE.Vector4(s.line, s.lineWide, s.soft, s.softWide) },
    uScanSlice: { value: new THREE.Vector3(s.slices, s.slicesEvery, s.slicesReach) },
    uCover: { value: look.picture.blend === "cover" ? 1 : 0 },
    uClear: { value: 0 },
    uApart: { value: 0 },
    uAmberColor: { value: light(a.color) },
    uAmberIs: { value: new THREE.Vector4(a.roughness, a.metalness, a.coat, a.lift) },
    uAmberEdge: { value: a.edge },
  };
  const ambers = new Map<string, { k: { value: number }; reach: { value: THREE.Vector2 } }>();

  function dress(material: THREE.MeshStandardMaterial, finish: string, part: string | null, sheet: boolean) {
    material.side = sheet ? THREE.DoubleSide : THREE.FrontSide;
    const amber = (part && ambers.get(part)) || { k: { value: 0 }, reach: { value: new THREE.Vector2(0, 1) } };
    if (part) ambers.set(part, amber);
    const own = { uAmber: amber.k, uReach: amber.reach, uShare: { value: part ? a.share[finish] ?? 0.8 : 0 }, uBack: { value: sheet ? look.backs : 1 }, uTakes: { value: TAKES[finish] ?? 1 }, uPane: { value: finish === "glass" ? 1 : 0 }, uRound: { value: ROUND.has(finish) ? 1 : 0 } };
    if (finish === "glass") { material.transparent = true; material.forceSinglePass = true; }
    material.customProgramCacheKey = () => "bay-car";
    material.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, shared, own);
      let v = put(shader.vertexShader, "#include <project_vertex>", "vCarAt = ( uToCar * modelMatrix * vec4( transformed, 1.0 ) ).xyz;");
      v = put(v, "#include <color_vertex>", `
        #ifdef USE_COLOR
          vColor.rgb = vec3( mix( color.g, color.r, uApart ) ); // red: the shade of the open car, green: of the shut one
        #endif`);
      v = put(v, "#include <normal_vertex>", "vFacing = vNormal;");
      shader.vertexShader = "uniform mat4 uToCar; uniform float uApart; varying vec3 vCarAt; centroid varying vec3 vFacing;\n" + v;
      let f = shader.fragmentShader;
      // a pixel that a face covers only in part is asked for in its middle, which may lie outside the face: the direction there
      // was never on the car, and it mirrored a lamp as a row of white specks along the edges. `centroid` keeps it inside
      f = put(f, "#include <normal_pars_fragment>", "centroid varying vec3 vFacing;\n#define vNormal vFacing");
      f = `
        uniform mat4 uToCar; uniform vec3 uBall; uniform vec2 uScan; uniform vec3 uScanColor; uniform vec4 uScanLine; uniform vec3 uScanSlice; uniform float uCover;
        uniform vec3 uAmberColor; uniform vec4 uAmberIs; uniform float uAmberEdge; uniform float uRound; uniform float uAmber; uniform vec2 uReach; uniform float uShare; uniform float uBack; uniform float uTakes; uniform float uPane; uniform float uClear; uniform float uApart;
        varying vec3 vCarAt;
        float sq( float x ) { return x * x; }
        ${f}`;
      f = put(f, "#include <color_fragment>", `
        // the amber runs along the part with a soft front, from its tail end to its nose end
        float run = clamp( ( vCarAt.x - uReach.x ) / max( uReach.y - uReach.x, 0.01 ), 0.0, 1.0 );
        float warm = uShare * ( 1.0 - smoothstep( uAmber * 1.3 - 0.3, uAmber * 1.3, run ) );
        // the back of a sheet; on the shut car, seen past a window or in the floor, it looks into the dark
        float back = gl_FrontFacing ? 1.0 : mix( mix( 0.05, 1.0, uPane ), 1.0, uApart );
        if ( ! gl_FrontFacing ) diffuseColor.rgb *= uBack * back;
        diffuseColor.rgb = mix( diffuseColor.rgb, uAmberColor * ( gl_FrontFacing ? 1.0 : 0.5 ), warm );`);
      f = put(f, "#include <roughnessmap_fragment>", "roughnessFactor = mix( roughnessFactor, uAmberIs.x, warm );");
      f = put(f, "#include <metalnessmap_fragment>", "metalnessFactor = mix( metalnessFactor, uAmberIs.y, warm );");
      f = put(f, "#include <emissivemap_fragment>", `
        totalEmissiveRadiance *= mix( 1.0, smoothstep( 0.02, 0.8, abs( dot( normal, normalize( vViewPosition ) ) ) ), uRound );
        totalEmissiveRadiance = mix( totalEmissiveRadiance, uAmberColor * uAmberIs.w, warm );`);
      f = put(f, "#include <lights_physical_fragment>", `
        #ifdef USE_COLOR
          // where little light gets to, there is little to mirror either: a metal has that in its colour already
          material.specularColor *= mix( vColor.r, 1.0, metalnessFactor );
          material.specularF90 *= vColor.r;
        #endif
        material.specularF90 *= back;
        material.specularF90 *= mix( 1.0, uAmberEdge, warm );
        #ifdef USE_CLEARCOAT
          material.clearcoat *= mix( 1.0, uAmberIs.z, warm ) * back;
          #ifdef USE_COLOR
            material.clearcoat *= vColor.r;
          #endif
        #endif`);
      // the scan is light on top of the finished surface, so it comes last, just before the cap
      f = f.replace("#include <opaque_fragment>", `
        // metres of car length under one pixel; where a surface is seen edge-on that grows without end, and the light would run along the roof's far rim in white specks
        float along = clamp( fwidth( vCarAt.x ), 1e-5, 0.02 );
        if ( uScan.y > 0.001 ) {
          vec3 nCar = mat3( uToCar ) * inverseTransformDirection( normal, viewMatrix );
          // measured along the skin, not along the car: the line is as thin on the nose as it is on a door
          float slope = sqrt( clamp( 1.0 - sq( nCar.x ), 0.004, 1.0 ) );
          float d = vCarAt.x - uScan.x;
          vec3 toBall = uBall - vCarAt;
          float faces = smoothstep( -0.04, 0.3, dot( nCar, toBall ) / max( length( toBall ), 1e-3 ) );
          // low on the far side the car itself stands in the way: without this its inner faces show lit under the near sill, and
          // the ledge of its windows in specks through the seams of the near ones. Beside the cabin that reaches up to the glass
          float top = mix( 0.75, 0.95, smoothstep( -1.7, -1.45, vCarAt.x ) * ( 1.0 - smoothstep( 0.0, 0.2, vCarAt.x ) ) );
          faces *= 1.0 - smoothstep( 0.1, 0.3, vCarAt.z ) * smoothstep( 0.0, 0.2, max( - nCar.z, nCar.y ) ) * ( 1.0 - smoothstep( top, top + 0.15, vCarAt.y ) );
          float wide = max( uScanLine.y * slope, 1.0 * along );
          float line = exp( - sq( d / wide ) );
          float beside = exp( - abs( d ) / ( uScanLine.w * slope * ( d > 0.0 ? 0.6 : 1.4 ) + along ) );
          // the slices stay where the light has been, each a hair wide, and die away behind it
          float cut = abs( fract( vCarAt.x / uScanSlice.y - 0.5 ) - 0.5 ) * uScanSlice.y;
          float thin = max( 0.0011 * slope, 0.7 * along );
          float slice = exp( - sq( cut / thin ) ) * ( 1.0 - smoothstep( 0.14, 0.34, along / uScanSlice.y ) );
          float wake = smoothstep( 0.0, 0.05, - d ) * exp( min( d, 0.0 ) / uScanSlice.z );
          float lit = uScan.y * uTakes * faces * ( gl_FrontFacing ? 1.0 : 0.25 );
          #ifdef USE_COLOR
            lit *= vColor.r;
          #endif
          float k = lit * ( uScanLine.x * line + uScanLine.z * beside + uScanSlice.x * slice * wake );
          outgoingLight = mix( outgoingLight + uScanColor * k, mix( outgoingLight, uScanColor, min( k, 1.0 ) ), uCover );
        }
        #include <opaque_fragment>
        // a window lets through what stands behind it, except where it mirrors a light. After the cap, so the cover is always a number
        gl_FragColor.a = mix( gl_FragColor.a, clamp( 0.3 + 1.5 * max( outgoingLight.r, max( outgoingLight.g, outgoingLight.b ) ), 0.0, 1.0 ), uPane * uClear );`);
      shader.fragmentShader = f;
    };
  }

  return {
    toCar: shared.uToCar.value,
    ball: shared.uBall.value,
    scan(at, on) { shared.uScan.value.set(at, on); },
    amber(part, k) { const u = ambers.get(part); if (u) u.k.value = k; },
    clear(k) { shared.uClear.value = k; },
    apart(k) { shared.uApart.value = k; },
    reach(part, from, to) { ambers.get(part)?.reach.value.set(from, to); },
    dress,
  };
}
