import { isPlate, normPlate } from "@/lib/peek-files";

/**
 * Several folders dropped together are several cases: group the files by the folder each one came from.
 * `pathOf` gives a file's folder path (["Parent","CFE4197","sub"]); a file with no folder has an empty path.
 * A parent folder is looked through only when at least two of its child folders hold a document (PDF or zip) and no document sits loose in it;
 * a single wrapper folder is looked through too. So "All cars/" with a folder per car gives one case per car, while one case folder with
 * "Documents/" and "Photos/" inside stays ONE case.
 */
export type CaseGroup = { name: string; files: File[] };

export function groupsOf(files: File[], pathOf: (f: File) => string[], isDoc: (f: File) => boolean = (f) => /\.(pdf|zip)$/i.test(f.name)): CaseGroup[] {
  const paths = files.map((f) => pathOf(f));
  let cut = 0;
  let settled = 0; // the last level where the files really split into cases
  for (;;) {
    // the parent at `cut` must hold every file and sit above everything
    // r15: files left loose on a wrapper level above stay behind (the "" group); everything below must share this folder
    const deep = paths.filter((p) => p.length > cut);
    if (!deep.length || (cut === 0 && deep.length < paths.length) || !deep.every((p) => p[cut] === deep[0][cut])) break;
    const loose = files.filter((_, i) => paths[i].length === cut + 1); // files directly in this folder
    const kids = new Map<string, boolean>(); // child folder -> holds a document
    files.forEach((f, i) => { if (paths[i].length <= cut + 1) return; const k = paths[i][cut + 1]; kids.set(k, (kids.get(k) ?? false) || isDoc(f)); });
    // two or more folders holding a document: split. Anything loose here (even a PDF: one car with police/ and rc/ sub-folders
    // and two cars with a list beside them look the same, review r15) ends in the "" group, which the form refuses: never a guess
    if ([...kids.values()].filter((d) => d).length >= 2) { cut++; settled = cut; continue; }
    if (loose.some(isDoc)) break; // a document right here and at most one document folder below: this folder is the case
    if (kids.size === 1) { cut++; continue; } // a wrapper folder (X/X/CAR1): look inside, kept only if a split follows; r15: loose photos beside it end in the "" group
    break;
  }
  cut = settled;
  const by = new Map<string, File[]>();
  files.forEach((f, i) => {
    const seg = paths[i][cut] ?? ""; // "" = a loose file
    const list = by.get(seg) ?? [];
    list.push(f);
    by.set(seg, list);
  });
  return [...by].map(([name, fs]) => ({ name, files: fs }));
}

/** review r16/r17: a drop the form refuses with new.groupMixed. Two or more car folders beside loose files: which car the loose
 *  files belong to is unknown. One car folder that holds a document beside a loose document: two cars' papers would be read as one
 *  charged case. One folder of photos (or no document) with a loose PDF stays one case. */
export function mixedRefused(gs: CaseGroup[], isDoc: (f: File) => boolean, pathOf: (f: File) => string[]): boolean {
  const named = gs.filter((g) => g.name), loose = gs.filter((g) => !g.name);
  // review r20: folders found by looking inside ONE dropped folder are cars only when the ones with documents are named by plate:
  // CAR/police + CAR/rc (one car's papers) and All/A + All/B (two cars) look the same otherwise. Folders dropped side by side
  // are the user's own split and stay as they are.
  if (oneCarFolder(gs, isDoc, pathOf)) return false; // review r21: CFE4197/Police + CFE4197/Claim is that one car
  const docs = named.filter((g) => g.files.some(isDoc));
  const tops = new Set(gs.flatMap((g) => g.files.map((f) => pathOf(f)[0] ?? "")));
  if (docs.length >= 2 && tops.size === 1 && !tops.has("") && !docs.every((g) => isPlate(g.name))) return true;
  // review r19: a named group whose own files split into cars (CFE4197/ beside Batch2/{JMS1491,ABC1234}/) would go up as one
  // charged case of two cars: refused, loose files or not (zips have the same refusal, zip_layout)
  if (named.some((g) => groupsOf(g.files, pathOf, isDoc).filter((x) => x.name).length >= 2)) return true;
  if (!loose.length) return false;
  if (named.length >= 2) return true;
  // review r18: a wrapper folder of several cars beside a loose file (All/CAR1 + All/CAR2 + x.jpg) is one named group here, but
  // its own files split into cars: refused too, never one case of two cars
  if (named.length === 1 && groupsOf(named[0].files, pathOf, isDoc).filter((g) => g.name).length >= 2) return true;
  return named.length === 1 && named[0].files.some(isDoc) && loose.some((g) => g.files.some(isDoc));
}

/** review r20: what the form's Upload does with a drop, in this order: refused (mixedRefused, asked first, so a named group of two
 *  cars never goes out as one case), one case per folder when every group is a named folder, else one case. */
export function sendPlan(gs: CaseGroup[], isDoc: (f: File) => boolean, pathOf: (f: File) => string[]): "refuse" | "groups" | "one" {
  if (oneCarFolder(gs, isDoc, pathOf)) return "one";
  if (mixedRefused(gs, isDoc, pathOf)) return "refuse";
  return gs.length >= 2 && gs.every((g) => g.name) ? "groups" : "one";
}

/** review r21: one dropped folder named by plate whose document sub-folders are not plates (CFE4197/Police + CFE4197/Claim +
 *  CFE4197/Photos) is that one car: one case, never refused and never split. */
export function oneCarFolder(gs: CaseGroup[], isDoc: (f: File) => boolean, pathOf: (f: File) => string[]): boolean {
  const tops = new Set(gs.flatMap((g) => g.files.map((f) => pathOf(f)[0] ?? "")));
  if (tops.size !== 1 || tops.has("")) return false;
  const top = [...tops][0];
  const docs = gs.filter((g) => g.name && g.files.some(isDoc));
  // review r22: files loose in the plate folder itself (the camera dump beside Police/ and Claim/) are that car's too; and inside a
  // plate folder a sub-folder is another car only when it is plate-like with 3+ digits (the zip rule, review r24): KP1/, P2/ are papers
  const ownLoose = (g: CaseGroup) => g.files.every((f) => pathOf(f).length === 1 && pathOf(f)[0] === top);
  const innerCar = (n: string) => isPlate(n) && /\d{3}/.test(n); // review r24: the zip rule (peek-files vehicleLayout), so a drop and a zip agree
  // review r25: exactly the zip rule (vehicleLayout): files loose in the plate folder make it that car whatever it holds; otherwise
  // it is another car only with two or more DIFFERENT real inner plates (one third-party plate folder stays this car's papers)
  const inner = new Set(docs.filter((g) => innerCar(g.name)).map((g) => normPlate(g.name)));
  return gs.every((g) => g.name || ownLoose(g)) && isPlate(top) && docs.length >= 2 && (gs.some(ownLoose) || inner.size < 2);
}
