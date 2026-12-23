import test from "node:test";
import assert from "node:assert/strict";
import * as THREE from "three";
import { keepReflections } from "./reflections";

test("when the graphics card comes back empty, everything that mirrors the studio gets the new picture of it", () => {
  const canvas = new EventTarget() as HTMLCanvasElement;
  const scene = new THREE.Scene();
  const made: THREE.Texture[] = [];
  let drawn = 0, gone = 0;
  const kept = keepReflections(canvas, scene, () => { const t = new THREE.Texture(); t.addEventListener("dispose", () => gone++); made.push(t); return t; }, () => drawn++);
  assert.equal(scene.environment, made[0]);
  const other = new THREE.Texture();
  const paint = new THREE.MeshStandardMaterial({ envMap: kept.texture }), its = new THREE.MeshStandardMaterial({ envMap: other }), flat = new THREE.MeshBasicMaterial();
  scene.add(new THREE.Mesh(new THREE.BufferGeometry(), [paint, its]), new THREE.Mesh(new THREE.BufferGeometry(), flat));

  canvas.dispatchEvent(new Event("webglcontextrestored"));
  assert.equal(made.length, 2);
  assert.equal(scene.environment, made[1]);
  assert.equal(paint.envMap, made[1]);
  assert.equal(its.envMap, other, "a thing with reflections of its own keeps them");
  assert.deepEqual([drawn, gone], [1, 1], "the picture is drawn once more, the old one is given up");

  kept.dispose();
  canvas.dispatchEvent(new Event("webglcontextrestored"));
  assert.deepEqual([made.length, drawn, gone], [2, 1, 2], "after the page has gone, nothing is made any more");
});
