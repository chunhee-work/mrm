/**
 * Several folders dropped together are several cases: group the files by the folder each one came from.
 * `pathOf` gives a file's folder path (["Parent","CFE4197","sub"]); a file with no folder has an empty path.
 * A single parent folder holding only sub-folders is looked through, so dropping "All cars/" gives one case per car.
 */
export type CaseGroup = { name: string; files: File[] };

export function groupsOf(files: File[], pathOf: (f: File) => string[]): CaseGroup[] {
  const paths = files.map((f) => pathOf(f));
  let cut = 0;
  // strip a shared first folder while every file sits inside it and something is nested deeper
  while (paths.length && paths.every((p) => p.length > cut + 1 && p[cut] === paths[0][cut])) cut++;
  const by = new Map<string, File[]>();
  files.forEach((f, i) => {
    const seg = paths[i][cut] ?? ""; // "" = a loose file
    const list = by.get(seg) ?? [];
    list.push(f);
    by.set(seg, list);
  });
  return [...by].map(([name, fs]) => ({ name, files: fs }));
}
