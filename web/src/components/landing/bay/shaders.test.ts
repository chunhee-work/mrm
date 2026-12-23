import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import * as THREE from "three";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { capSurfaces, ditherOutput, guardMirror, guardOutput } from "./hdr";
import { LOOKS } from "./looks";
import { floorShader } from "./room";
import { buildSurface } from "./surface";

// What the scene writes into the library's shaders, and its own. A black flash on a real graphics card starts with one
// number that is not a number, so everything that is drawn goes through the cap and everything read back through the guard.

const night = LOOKS.night;

function compiled(material: THREE.MeshStandardMaterial) {
  const lib = material instanceof THREE.MeshPhysicalMaterial ? THREE.ShaderLib.physical : THREE.ShaderLib.standard;
  const shader = { uniforms: {} as Record<string, THREE.IUniform>, vertexShader: lib.vertexShader, fragmentShader: lib.fragmentShader };
  material.onBeforeCompile(shader as unknown as THREE.WebGLProgramParametersWithUniforms, null as unknown as THREE.WebGLRenderer);
  return shader;
}

test("the car's surface: the scan and the amber find their places in the library's shader, before the cap", () => {
  capSurfaces();
  const surface = buildSurface(night);
  for (const m of [new THREE.MeshStandardMaterial(), new THREE.MeshPhysicalMaterial({ clearcoat: 1 })]) {
    surface.dress(m, "paint", null, false);
    const s = compiled(m); // it throws when a place is gone
    const f = s.fragmentShader;
    assert.ok(f.indexOf("float warm =") < f.indexOf("mix( roughnessFactor, uAmberIs.x, warm )"));
    assert.ok(f.indexOf("mix( roughnessFactor, uAmberIs.x, warm )") < f.indexOf("mix( totalEmissiveRadiance"));
    assert.ok(f.indexOf("uScanColor * k") < f.indexOf("#include <opaque_fragment>"), "the light of the scan is capped with the rest");
    assert.ok(s.vertexShader.includes("vCarAt = ( uToCar * modelMatrix"));
    assert.ok(s.vertexShader.indexOf("#include <color_vertex>") < s.vertexShader.indexOf("mix( color.g, color.r, uApart )"), "the shade of the shut car and of the open one");
    assert.ok(s.vertexShader.includes("centroid varying vec3 vFacing;") && s.vertexShader.indexOf("#include <normal_vertex>") < s.vertexShader.indexOf("vFacing = vNormal;"));
    assert.ok(f.indexOf("#define vNormal vFacing") > f.indexOf("#include <normal_pars_fragment>") && f.indexOf("#define vNormal vFacing") < f.indexOf("#include <normal_fragment_begin>"), "no white specks along the edges");
    assert.ok(f.indexOf("float back =") < f.indexOf("material.specularF90 *= back;") && /clearcoat \*= [^;]*\* back;/.test(f), "the back of a sheet is dark while the car is shut");
    for (const name of [...f.matchAll(/uniform \w+ (u[A-Z]\w*);/g)].map((x) => x[1])) assert.ok(name in s.uniforms, `${name} has a value`);
  }
});

test("a damaged part has an amber of its own, everything else is one shared set of numbers", () => {
  const surface = buildSurface(night);
  const a = new THREE.MeshPhysicalMaterial(), b = new THREE.MeshPhysicalMaterial(), c = new THREE.MeshPhysicalMaterial();
  surface.dress(a, "paint", "bonnet", false); surface.dress(b, "paint", "grille", false); surface.dress(c, "paint", null, false);
  assert.equal(a.customProgramCacheKey(), c.customProgramCacheKey(), "one program for the whole car");
  const [ua, ub, uc] = [a, b, c].map((m) => compiled(m).uniforms);
  surface.amber("bonnet", 0.7);
  assert.deepEqual([ua.uAmber.value, ub.uAmber.value, uc.uAmber.value], [0.7, 0, 0]);
  assert.equal(uc.uShare.value, 0, "a sound part never takes the colour");
  assert.equal(ua.uScan, uc.uScan);
  surface.scan(1.2, 1);
  assert.deepEqual([ub.uScan.value.x, ub.uScan.value.y], [1.2, 1]);
  surface.apart(0.4);
  assert.deepEqual([ua.uApart.value, uc.uApart.value], [0.4, 0.4]);
});

test("a panel that is only a sheet is drawn from both sides, a closed shell from one", () => {
  const surface = buildSurface(night);
  const m = new THREE.MeshPhysicalMaterial();
  surface.dress(m, "paint", null, true);
  assert.equal(m.side, THREE.DoubleSide);
  surface.dress(m, "paint", null, false);
  assert.equal(m.side, THREE.FrontSide);
});

test("the floor reads its mirror only through the guard, and the floor without a mirror reads none", () => {
  const floor = new THREE.ShaderMaterial({ fragmentShader: floorShader(true) });
  assert.equal(guardMirror({ material: floor }), true);
  const f = floor.fragmentShader;
  assert.ok(f.indexOf("vec3 sane(") < f.indexOf("void main()"));
  const reads = f.match(/textureLod\(/g)!.length;
  assert.equal(f.match(/sane\( textureLod\(/g)!.length, reads, "every softer copy too");
  assert.ok(f.includes("base.rgb = sane( base.rgb );"));
  assert.ok(!/texture/.test(floorShader(false)));
});

test("the last pass gets its noise after everything else, once", () => {
  const out = new OutputPass();
  assert.equal(guardOutput(out), true);
  assert.equal(ditherOutput(out), true);
  const src = out.material.fragmentShader;
  assert.ok(src.lastIndexOf("52.9829189") > src.lastIndexOf("sRGBTransferOETF"), "in the steps of the screen, not of the light");
  assert.equal(ditherOutput(out), false);
  assert.equal(out.material.fragmentShader, src);
  out.dispose();
});

test("every shader of the scene's own writes through the cap", () => {
  const here = new URL(".", import.meta.url);
  for (const file of readdirSync(here).filter((n) => n.endsWith(".ts") && !n.endsWith(".test.ts") && n !== "hdr.ts")) {
    const src = readFileSync(new URL(file, here), "utf8");
    const bare = src.split("\n").filter((l) => /gl_FragColor\s*=/.test(l) && !/gl_FragColor = capped\(/.test(l));
    assert.deepEqual(bare, [], file);
  }
});
