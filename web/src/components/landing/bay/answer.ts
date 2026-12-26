import * as THREE from "three";
import type { LineMaterial } from "three/addons/lines/LineMaterial.js";
import type { Part } from "./car";
import { lerp } from "./math";

/**
 * How a damaged part answers when its row on the claim form is ticked. Its outline turns from amber to the green of the tick,
 * lights up once and settles to a quiet line; and the amber of its metal grows deeper and calmer: the part is dealt with, the
 * eye can go on to the next one.
 */

/** the green of the tick, as light */
const GREEN = new THREE.Color().setRGB(0.05, 0.72, 0.31);
/** how much brighter the outline is at the height of its answer, and how strong it is once it has settled (0..1) */
const FLASH = 1.6, QUIET = 0.42;
/** once it is settled: how much of the metal is still amber, and how bright that amber is */
const STAYS = 0.86, DEEP = 0.7;

export type Answer = {
  /** put between the car and the surface: takes note of what makes a damaged part's metal amber */
  dress(material: THREE.MeshStandardMaterial, finish: string, part: string | null, sheet: boolean): void;
  /** once the outlines hang on their parts: every damaged part's own gets a colour of its own */
  hang(parts: Part[], amber: THREE.Color): void;
  /** `settled` 0..1: its row is ticked; `flash` 0..1: the moment of the tick. To be called after the outlines have had their own strength set */
  set(part: string, settled: number, flash: number): void;
};

export function buildAnswer(dress: Answer["dress"]): Answer {
  /** by part: how much of each of its finishes turns amber (the surface's own number), and how much that is at its fullest */
  const metal = new Map<string, { value: { value: number }; full: number }[]>();
  /** and the colour it turns: every damaged part gets one of its own */
  const tones = new Map<string, { value: THREE.Color; full: THREE.Color }>();
  const lines = new Map<string, { material: LineMaterial; color: THREE.Color }>();
  const warm = new THREE.Color();
  return {
    dress(material, finish, part, sheet) {
      dress(material, finish, part, sheet);
      if (!part) return;
      const own = material.onBeforeCompile;
      material.onBeforeCompile = (shader, renderer) => {
        own.call(material, shader, renderer);
        const value = shader.uniforms.uShare as { value: number } | undefined, all = metal.get(part) ?? [];
        // a shader can be made twice (into the picture, into the mirror): the number is the same one both times
        if (value && !all.some((x) => x.value === value)) metal.set(part, [...all, { value, full: value.value }]);
        const color = shader.uniforms.uAmberColor as { value: THREE.Color } | undefined;
        if (!color) return;
        const tone = tones.get(part) ?? { value: color.value.clone(), full: color.value.clone() };
        tones.set(part, tone);
        shader.uniforms.uAmberColor = tone;
      };
    },
    hang(parts, amber) {
      warm.copy(amber);
      for (const p of parts) {
        const line = p.mesh.children.find((o) => (o as THREE.Mesh & { isLineSegments2?: boolean }).isLineSegments2) as THREE.Mesh | undefined;
        const material = line?.material as LineMaterial | undefined;
        if (!material?.uniforms.uWarmColor) continue;
        const color = amber.clone();
        material.uniforms.uWarmColor = { value: color };
        lines.set(p.name, { material, color });
      }
    },
    set(part, settled, flash) {
      for (const m of metal.get(part) ?? []) m.value.value = m.full * lerp(1, STAYS, settled);
      const tone = tones.get(part);
      tone?.value.copy(tone.full).multiplyScalar(lerp(1, DEEP, settled));
      const l = lines.get(part);
      if (!l) return;
      const green = Math.max(settled, Math.min(1, flash * 1.5));
      l.color.copy(warm).lerp(GREEN, green).multiplyScalar(1 + FLASH * flash);
      l.material.opacity *= lerp(1, Math.max(QUIET, flash), green);
    },
  };
}
