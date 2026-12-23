import * as THREE from "three";

/**
 * What shiny things mirror: one picture of a studio, which the graphics card draws once at the start and keeps.
 * A card that was taken away for a while (a laptop asleep, a phone's tab put aside) comes back empty. The library sends
 * it the models and the photos again by itself, but not a picture the card once drew: the car would come back black.
 * So here that picture is drawn again.
 */

/** Draws a studio the way a rough or a smooth surface mirrors it. Dispose of the texture and everything goes. */
export function bake(renderer: THREE.WebGLRenderer, studio: THREE.Scene, blur: number): THREE.Texture {
  const pm = new THREE.PMREMGenerator(renderer);
  const target = pm.fromScene(studio, blur);
  pm.dispose();
  target.texture.addEventListener("dispose", () => target.dispose());
  return target.texture;
}

export type Reflections = { texture: THREE.Texture; dispose(): void };

/** Gives the scene its reflections and looks after them. `then` is called when they had to be made anew. */
export function keepReflections(canvas: HTMLCanvasElement, scene: THREE.Scene, make: () => THREE.Texture, then: () => void): Reflections {
  let now = make();
  scene.environment = now;
  const again = () => {
    const was = now;
    now = make();
    scene.environment = now;
    scene.traverse((o) => {
      const m = (o as THREE.Mesh).material as THREE.MeshStandardMaterial | THREE.MeshStandardMaterial[] | undefined;
      for (const x of Array.isArray(m) ? m : m ? [m] : []) if (x.envMap === was) x.envMap = now;
    });
    was.dispose();
    then();
  };
  canvas.addEventListener("webglcontextrestored", again);
  return { get texture() { return now; }, dispose() { canvas.removeEventListener("webglcontextrestored", again); now.dispose(); } };
}
