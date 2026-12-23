import * as THREE from "three";

/**
 * What the car is made of. Every piece of the model carries the name of its finish ("paint", "glass", "steel" ...)
 * instead of a texture; a look (looks.ts) says in plain numbers what each of those is, and this module turns the
 * numbers into materials.
 */

export type RGB = [number, number, number];

export type Finish = {
  /** the colour, as a page colour or as linear red, green and blue */
  color?: number; rgb?: RGB;
  metalness: number; roughness: number;
  /** a smooth clear layer on top, 0..1, and how rough that layer is */
  clearcoat?: number; clearcoatRoughness?: number;
  specularIntensity?: number;
  /** its own light: colour, and how strong at rest */
  emissive?: number; emissiveIntensity?: number;
  /** less than 1: a see-through cover */
  opacity?: number;
};

export type Finishes = Record<string, Finish>;

/** pieces that share another finish: the door handles are painted */
const SAME: Record<string, string> = { handle: "paint" };

export const finishName = (piece: string, finishes: Finishes) => (SAME[piece] ?? piece) in finishes ? SAME[piece] ?? piece : "satin";

export function makeFinish(f: Finish): THREE.MeshStandardMaterial {
  const color = f.rgb ? new THREE.Color().setRGB(...f.rgb) : new THREE.Color(f.color ?? 0xffffff);
  const coated = f.clearcoat !== undefined || f.specularIntensity !== undefined;
  const m = coated
    ? new THREE.MeshPhysicalMaterial({ color, metalness: f.metalness, roughness: f.roughness, clearcoat: f.clearcoat ?? 0, clearcoatRoughness: f.clearcoatRoughness ?? 0, specularIntensity: f.specularIntensity ?? 1 })
    : new THREE.MeshStandardMaterial({ color, metalness: f.metalness, roughness: f.roughness });
  if (f.emissive !== undefined) { m.emissive.set(f.emissive); m.emissiveIntensity = f.emissiveIntensity ?? 1; }
  if (f.opacity !== undefined && f.opacity < 1) { m.transparent = true; m.opacity = f.opacity; m.depthWrite = false; }
  return m;
}

/** Dims the inside of a panel: when the car is apart you see the backs of doors and wings, and they should not shine like paint. */
export function darkBacks(mat: THREE.MeshStandardMaterial) {
  mat.side = THREE.DoubleSide;
  mat.onBeforeCompile = (shader) => {
    shader.fragmentShader = shader.fragmentShader.replace("#include <color_fragment>", "#include <color_fragment>\n  if (!gl_FrontFacing) diffuseColor.rgb *= 0.22;");
  };
}
