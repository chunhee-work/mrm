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
    if (!paths.length || !paths.every((p) => p.length > cut && p[cut] === paths[0][cut])) break;
    const loose = files.filter((_, i) => paths[i].length === cut + 1); // files directly in this folder
    if (loose.some(isDoc)) break; // review r14: a document right here makes this folder the case
    const kids = new Map<string, boolean>(); // child folder -> holds a document
    files.forEach((f, i) => { if (paths[i].length <= cut + 1) return; const k = paths[i][cut + 1]; kids.set(k, (kids.get(k) ?? false) || isDoc(f)); });
    if ([...kids.values()].filter((d) => d).length >= 2) { cut++; settled = cut; continue; } // two or more case folders; loose photos here end up in the "" group, which the form refuses
    if (kids.size === 1 && !loose.length) { cut++; continue; } // a wrapper folder (X/X/CAR1): look inside, kept only if a split follows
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
