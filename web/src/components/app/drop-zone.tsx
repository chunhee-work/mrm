"use client";
import { useEffect, useRef, useState } from "react";
import { Plus, UploadArt } from "./marks";
import { UPLOAD_EXT } from "@/lib/upload-rules";

/** What the file pickers offer; keep in step with accepted(). */
export const ACCEPT = ".zip,.pdf,image/*";
export function accepted(f: File) {
  return UPLOAD_EXT.test(f.name); // the same list the server enforces (a .gif would be refused there anyway)
}
/**
 * A dropped folder arrives as one entry, not as files: walk it (every level) and hand back the files inside, like a zip's content.
 * Mac junk (.DS_Store, ._x) is dropped silently. The entries must be taken during the drop event itself, before any await.
 */
type Entry = { isFile: boolean; isDirectory: boolean; name: string; file?: (ok: (f: File) => void, err: () => void) => void; createReader?: () => { readEntries: (ok: (e: Entry[]) => void, err: () => void) => void } };
/** The folder path a dropped or picked file came from (no entry for a loose file). */
export const pathOfFile = new WeakMap<File, string[]>();
const JUNK = /^(\.ds_store|\._.*|__macosx|thumbs\.db|desktop\.ini)$/i;
const junk = (n: string) => JUNK.test(n);
/** `lost` counts what could not be read (a failed read, a folder nested deeper than 8 levels): the form tells the user, never silent. */
async function walk(en: Entry, out: File[], lost: { n: number }, depth = 0, dir: string[] = []): Promise<void> {
  if (junk(en.name)) return;
  if (depth > 8) { lost.n++; return; }
  if (en.isFile && en.file) { const f = await new Promise<File | null>((r) => en.file!(r, () => r(null))); if (f) { if (dir.length) pathOfFile.set(f, dir); out.push(f); } else lost.n++; return; }
  if (en.isDirectory && en.createReader) {
    const rd = en.createReader();
    for (;;) { // readEntries returns at most ~100 at a time
      let failed = false;
      const batch = await new Promise<Entry[]>((r) => rd.readEntries(r, () => { failed = true; r([]); }));
      if (failed) lost.n++;
      if (!batch.length) break;
      for (const c of batch) await walk(c, out, lost, depth + 1, [...dir, en.name]);
    }
  }
}
export async function filesOfDrop(dt: DataTransfer | null): Promise<{ files: File[]; lost: number }> {
  if (!dt) return { files: [], lost: 0 };
  const entries = Array.from(dt.items ?? []).map((i) => (i.kind === "file" ? ((i as unknown as { webkitGetAsEntry?: () => Entry | null }).webkitGetAsEntry?.() ?? null) : null));
  const plain = Array.from(dt.files ?? []);
  if (!entries.length || entries.some((e) => !e) || !entries.some((e) => e?.isDirectory)) return { files: plain.filter((f) => !junk(f.name)), lost: 0 };
  const out: File[] = [];
  const lost = { n: 0 };
  for (const e of entries) await walk(e as Entry, out, lost);
  return { files: out, lost: lost.n };
}
/** Files chosen with a folder picker: everything inside it, minus Mac junk. */
export const filesOfFolderPick = (list: FileList | null) => Array.from(list ?? []).filter((f) => {
  const parts = (f.webkitRelativePath ?? "").split("/");
  if (junk(f.name) || parts.some(junk)) return false;
  if (parts.length > 1) pathOfFile.set(f, parts.slice(0, -1));
  return true;
});
const hasFiles = (e: DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes("Files");
// a part of the page that takes files itself (the photo desk inside a first-page line)
const inEmbedded = (e: DragEvent) => !!(e.target as Element | null)?.closest?.("[data-embedded]");

/**
 * Files dragged anywhere over the window: `over` is true while they hover, `onFiles` gets them on drop.
 * Shared by the new-case drop zone and the first page. Some browsers miss a dragleave (Esc, leaving fast,
 * a node replaced mid-drag), so `over` also resets when no dragover has come for 1 s (browsers repeat it every 350 ± 200 ms).
 */
/** `enabled` "off": no listeners at all, because another drop target on the page (the embedded new-case form) takes the window's drops. */
export function useFileDrag(enabled: boolean | "off", onFiles: (files: File[], lost?: number) => void) {
  const [over, setOver] = useState(false);
  const cb = useRef(onFiles);
  cb.current = onFiles;
  useEffect(() => {
    if (enabled === "off") { setOver(false); return; }
    if (!enabled) {
      // still catch a file dropped while busy (uploading), or the browser would open it and leave the page
      setOver(false);
      // a part of the page that takes files itself (the photo desk inside a first-page line) is left alone
      const block = (e: DragEvent) => { if (!hasFiles(e) || inEmbedded(e)) return; e.preventDefault(); if (e.dataTransfer) e.dataTransfer.dropEffect = "none"; };
      window.addEventListener("dragover", block);
      window.addEventListener("drop", block);
      return () => { window.removeEventListener("dragover", block); window.removeEventListener("drop", block); };
    }
    let depth = 0;
    let idle: number | undefined;
    const reset = () => { depth = 0; setOver(false); window.clearTimeout(idle); };
    const ping = () => { window.clearTimeout(idle); idle = window.setTimeout(reset, 1000); };
    const enter = (e: DragEvent) => { if (!hasFiles(e) || inEmbedded(e)) return; e.preventDefault(); depth++; setOver(true); ping(); };
    const move = (e: DragEvent) => { if (!hasFiles(e) || inEmbedded(e)) return; e.preventDefault(); if (e.dataTransfer) e.dataTransfer.dropEffect = "copy"; setOver(true); ping(); };
    const leave = (e: DragEvent) => { if (!hasFiles(e)) return; depth = Math.max(0, depth - 1); if (depth === 0) reset(); };
    const drop = (e: DragEvent) => {
      if (!hasFiles(e) || inEmbedded(e)) return;
      e.preventDefault();
      reset();
      void filesOfDrop(e.dataTransfer).then(({ files, lost }) => cb.current(files, lost)); // an empty folder still answers: the user is told
    };
    window.addEventListener("dragenter", enter);
    window.addEventListener("dragover", move);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    return () => {
      window.clearTimeout(idle);
      window.removeEventListener("dragenter", enter);
      window.removeEventListener("dragover", move);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
    };
  }, [enabled]);
  return over;
}

/**
 * The case-file drop zone. Files can be dropped anywhere on the page (the zone lights up),
 * or picked with the button. Shrinks to a strip once files are chosen.
 */
export default function DropZone({
  inputId, compact, disabled, dragOff = false, onFiles, title, hint, browse, addMore, folderLabel,
}: {
  inputId: string;
  compact: boolean;
  disabled: boolean;
  dragOff?: boolean; // the page drop is refused (a photo desk open on the first page takes its own drops), the button still picks
  onFiles: (files: File[], lost?: number) => void;
  title: string;
  hint: string;
  browse: string;
  addMore: string;
  folderLabel?: string; // when set, a second button picks a whole folder
}) {
  const input = useRef<HTMLInputElement>(null);
  const folder = useRef<HTMLInputElement>(null);
  const over = useFileDrag(!disabled && !dragOff, onFiles);

  const pick = () => { if (!disabled) input.current?.click(); };

  return (
    <div
      onClick={(e) => { if (!(e.target as HTMLElement).closest("button, input")) pick(); }}
      data-over={over}
      className={`relative rounded-[28px] border border-ice transition-colors duration-150 ${over ? "border-solid bg-icetint ring-1 ring-inset ring-ice" : "border-dashed bg-panel"} ${
        disabled ? "opacity-55" : "cursor-pointer hover:bg-icetint/60"
      } ${compact ? "flex min-h-[76px] flex-wrap items-center justify-center gap-3 px-5 py-3" : "flex min-h-[236px] flex-col items-center justify-center px-5 py-8 text-center"}`}
    >
      <input
        ref={input}
        id={inputId}
        type="file"
        multiple
        accept={ACCEPT}
        tabIndex={-1}
        disabled={disabled}
        className="sr-only"
        onChange={(e) => { onFiles(Array.from(e.target.files ?? [])); e.target.value = ""; }}
      />
      {folderLabel && (
        <input
          ref={folder} type="file" multiple tabIndex={-1} disabled={disabled} className="sr-only" data-testid="new-folder-input"
          {...({ webkitdirectory: "" } as Record<string, string>)}
          onChange={(e) => { onFiles(filesOfFolderPick(e.target.files)); e.target.value = ""; }}
        />
      )}
      {compact ? (
        <>
        <button type="button" onClick={pick} disabled={disabled} className="btn-line relative !h-10 gap-2 bg-panel !px-4 disabled:cursor-not-allowed">
          <Plus />
          {addMore}
        </button>
        {folderLabel && <button type="button" onClick={() => !disabled && folder.current?.click()} disabled={disabled} className="btn-line relative !h-10 bg-panel !px-4 disabled:cursor-not-allowed [@media(pointer:coarse)]:hidden">{folderLabel}</button>}
        </>
      ) : (
        <>
          <span className="relative text-ice"><UploadArt lift={over} /></span>
          <p className="display-3 relative mt-4 text-[19px] tracking-tight text-fg [@media(pointer:coarse)]:hidden">{title}</p>
          <p className="relative mt-1.5 text-[15px] text-mute [@media(pointer:coarse)]:mt-4">{hint}</p>
          <button type="button" onClick={pick} disabled={disabled} className="btn-line relative mt-5 !h-11 bg-panel !px-5">
            {browse}
          </button>
          {folderLabel && <button type="button" onClick={() => !disabled && folder.current?.click()} disabled={disabled} className="btn-line relative mt-3 !h-11 bg-panel !px-5 disabled:cursor-not-allowed [@media(pointer:coarse)]:hidden" data-testid="new-folder-btn">{folderLabel}</button>}
        </>
      )}
    </div>
  );
}
