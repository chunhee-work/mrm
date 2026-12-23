// Pure rules of the naming desk page (no React, no DOM), so they are unit-tested.
import { canonName, inList, LOW_CONFIDENCE, MAX_NAME } from "./rules";

export type Photo = {
  id: number; origN: number; position: number; srcName: string;
  state: string; how: string | null; modelName: string | null; confidence: number | null;
  alts: string[]; finalName: string | null; error: string | null; version: number;
  /** who gave modelName: dinov2 (the on-site model) | claude; null on old rows */
  namedBy?: string | null;
};
export type Extra = { id: number; name: string };
export type ModelInfo = { state: "idle" | "naming" | "unavailable"; fallback: "off" | "ask"; claude?: boolean; needsRead?: boolean };
export type CaseState = { caseId: string; plate: string; carModel: string | null; status: string; done: boolean; rev: number; photos: Photo[]; extras: Extra[]; model?: ModelInfo | null };
export type Filter = "all" | "confirm" | "edited";

export const shownName = (p: Photo) => p.finalName ?? p.modelName;
export const isEdited = (p: Photo) => p.finalName != null;
export const isNaming = (p: Photo) => (p.state === "pending" || p.state === "running") && !p.finalName;
export const isFixed = (p: Photo) => p.how === "rule" && !isEdited(p);
/** No name to show: a failed photo, or one the model could not name. Blocks "done" until the adjuster names it. */
export const needsName = (p: Photo) => !shownName(p) && !isNaming(p);
/**
 * A name the adjuster confirms as it stands (Enter in the name box, the same name picked or pasted) is still saved once: a name equal to
 * the model's is stored as no name of their own, and the count of saves is then the only sign that a person chose it. The worker moves a lone
 * "RH" between "LH" photos to the other side, but never a name the adjuster chose (playbook 03). Not while 完成 is set.
 */
export const confirmsName = (p: Photo, done: boolean) => !done && p.version === 0 && shownName(p) != null;
/** The on-site model's scores run lower than Claude's: like the Mac's 照片命名台, a DINOv2 name is "sure" from 0.60 (predict_case.py). */
export const DINOV2_SURE = 0.6;
export const isLow = (p: Photo) => !isEdited(p) && !isFixed(p) && p.state === "named" && p.modelName != null
  && (p.confidence ?? 0) < (p.namedBy === "dinov2" ? DINOV2_SURE : LOW_CONFIDENCE);
export const toConfirm = (p: Photo) => needsName(p) || isLow(p);

export function counts(photos: Photo[]) {
  return {
    total: photos.length,
    confirm: photos.filter(toConfirm).length,
    edited: photos.filter(isEdited).length,
    naming: photos.filter(isNaming).length,
    unnamed: photos.filter(needsName).length,
    failed: photos.filter((p) => p.state === "failed").length,
  };
}
/**
 * How far the AI is with naming a case (owner 2026-12-01): `busy` while any photo still waits for its name and 完成 was not
 * pressed: Done waits until then. While any photo waits (`running`, also after 完成) the head of the desk shows `named` of `total`,
 * with a bar `pct` wide. Only photos with a name count as named: one the model could not name is not.
 */
export function aiProgress(photos: Photo[], done: boolean) {
  const total = photos.length;
  const waiting = photos.filter(isNaming).length;
  const named = photos.filter((p) => !!shownName(p)).length;
  return { running: waiting > 0, busy: waiting > 0 && !done, named, total, pct: total ? Math.round((named / total) * 100) : 0 };
}
/**
 * The photo a click on 完成 walks to while photos are unnamed: the first unnamed one, and on the next click the next one
 * (wrapping round). `last` is the photo the previous click went to; one that has been named since is not in the list, so the walk starts again at the top.
 */
export function nextUnnamed(photos: Photo[], last: number | null): Photo | null {
  const un = photos.filter(needsName);
  if (!un.length) return null;
  const at = un.findIndex((p) => p.id === last);
  return un[(at + 1) % un.length];
}
/** Enter, Enter within this many ms = 完成 the case and go on to the next. */
export const ENTER_PAIR_MS = 700;
export const isEnterPair = (prev: number, now: number) => prev > 0 && now - prev < ENTER_PAIR_MS;

/** The cards to show. "To confirm" puts the ones without any name first. */
export function visible(photos: Photo[], f: Filter): Photo[] {
  if (f === "edited") return photos.filter(isEdited);
  if (f === "confirm") return [...photos.filter(needsName), ...photos.filter((p) => isLow(p))];
  return photos;
}
/** Other names to offer, on every photo that has them, sure ones too (owner 2026-11-28: "this should not be removed").
 *  An edited photo also offers the model's own name, so the suggestion is one press away. */
export function altsOf(p: Photo): string[] {
  if (isNaming(p)) return [];
  const cur = shownName(p);
  const out: string[] = [];
  for (const n of [p.modelName, ...p.alts]) if (n && n !== cur && !out.includes(n)) out.push(n);
  return out.slice(0, 3);
}

export function moved<T>(list: T[], from: number, to: number): T[] {
  if (from === to || from < 0 || to < 0 || from >= list.length || to >= list.length) return list;
  const next = list.slice();
  const [x] = next.splice(from, 1);
  next.splice(to, 0, x);
  return next;
}

// ---- paste (plan AQ / U) ----
export type PasteAction =
  | { kind: "empty" }
  | { kind: "noop" }
  | { kind: "restore" }
  | { kind: "save"; name: string }
  | { kind: "confirm"; text: string }; // not a list name: the user has to confirm it in the name box
export function classifyPaste(raw: string | null | undefined, p: Photo): PasteAction {
  if (!raw || !raw.trim()) return { kind: "empty" };
  const multi = /[\r\n]/.test(raw.trim());
  // eslint-disable-next-line no-control-regex
  const cleaned = raw.replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim();
  if (multi || cleaned.length > MAX_NAME || !inList(cleaned)) return { kind: "confirm", text: cleaned.slice(0, MAX_NAME) };
  const name = canonName(cleaned)!;
  if (name === shownName(p)) return { kind: "noop" };
  if (name === p.modelName) return { kind: "restore" };
  return { kind: "save", name };
}

// ---- undo: name changes only (plan K / AE) ----
export type UndoEntry = { caseId: string; photoId: number; prev: string | null; after: number; session?: string };
export class UndoStack {
  private list: UndoEntry[] = [];
  get size() { return this.list.length; }
  /**
   * Recorded only after the server confirmed the write. Saves of one typing session collapse into one step. `now` is the name after
   * this save: a session that ends on the name it started from (Escape after an autosave) leaves no step at all.
   */
  push(e: UndoEntry, now?: string | null) {
    const top = this.list[this.list.length - 1];
    if (e.session && top && top.session === e.session && top.photoId === e.photoId && top.caseId === e.caseId) {
      if (now !== undefined && now === top.prev) this.done(top, e.after);
      else top.after = e.after;
      return;
    }
    this.list.push(e);
    if (this.list.length > 200) this.list.shift();
  }
  /** The newest step, of `caseId` only when one is given: Ctrl+Z on one case never takes back a change made on another. */
  peek(caseId?: string): UndoEntry | undefined {
    for (let i = this.list.length - 1; i >= 0; i--) if (caseId === undefined || this.list[i].caseId === caseId) return this.list[i];
    return undefined;
  }
  /** The undo went through as version `newVersion`: the entry leaves, and the step before it on that photo now follows the new version. */
  done(e: UndoEntry, newVersion: number) {
    this.list = this.list.filter((x) => x !== e);
    for (let i = this.list.length - 1; i >= 0; i--) {
      const x = this.list[i];
      if (x.caseId === e.caseId && x.photoId === e.photoId) { x.after = newVersion; break; }
    }
  }
  dropPhoto(caseId: string, photoId: number) { this.list = this.list.filter((x) => !(x.caseId === caseId && x.photoId === photoId)); }
  /**
   * After a refresh: a photo someone else changed (its version moved on) or that is gone loses its undo steps.
   * A photo with a save of our own on its way (saving) is left alone: its version is about to move because of us.
   */
  sync(caseId: string, photos: { id: number; version: number }[], saving?: (photoId: number) => boolean) {
    const ver = new Map(photos.map((p) => [p.id, p.version]));
    const newest = new Map<number, UndoEntry>();
    for (const x of this.list) if (x.caseId === caseId) newest.set(x.photoId, x);
    for (const [id, x] of newest) if (!saving?.(id) && ver.get(id) !== x.after) this.dropPhoto(caseId, id);
  }
}

// ---- upload ids (plan P / X) ----
const hex = (b: ArrayBuffer) => Array.from(new Uint8Array(b)).map((x) => x.toString(16).padStart(2, "0")).join("");
type Digest = (algo: string, data: ArrayBuffer) => Promise<ArrayBuffer>;
/** SHA-256 of the original file. When hashing is not possible the file still uploads, under a random id, without a duplicate check. */
export async function fileIdentity(read: () => Promise<ArrayBuffer>, digest: Digest | null | undefined, random: () => string): Promise<{ id: string; hash: string | null }> {
  try {
    if (!digest) throw new Error("no digest");
    const h = hex(await digest("SHA-256", await read()));
    return { id: h.slice(0, 12), hash: h };
  } catch {
    return { id: `r${random().replace(/[^a-z0-9]/gi, "").slice(0, 11)}`, hash: null };
  }
}

/** A file the desk can take, or the reason it cannot. */
export function fileProblem(f: { name: string; type: string; size: number }, maxBytes: number): "heic" | "type" | "size" | null {
  if (/heic|heif/i.test(f.type) || /\.(heic|heif)$/i.test(f.name)) return "heic";
  if (!/^image\/(jpeg|png|webp)$/.test(f.type)) return "type";
  if (f.size > maxBytes) return "size";
  return null;
}

/**
 * What an answer of the upload token route means for one file: null = no refusal (allowed, or a fault on the server, so the upload is
 * worth another try); otherwise the reason, and the file is not tried again. "duplicate" = this very photo is already in the case.
 */
export function uploadRefusal(status: number, error: unknown): "duplicate" | "limit" | "status" | "upload" | null {
  if (status < 400 || status >= 500) return null;
  if (error === "duplicate" || error === "taken") return "duplicate";
  return error === "limit" || error === "status" ? error : "upload";
}

// ---- 完成 once the saves it waited for are over (naming-desk pressDone) ----
export type DonePress =
  | { do: "nothing" }
  | { do: "undo" }
  | { do: "block"; reason: "empty" | "naming" | "unnamed"; n: number }
  | { do: "send" };
/**
 * What a press on 完成 does after it waited for the saves of its case.
 * `saveFailed`: one of those saves did not go through. Its message is on screen and stays there; nothing is sent, or the case would go
 * on with the old name under a "Finished" line.
 * `here`: the case is still the one on screen. If the user has opened another case meanwhile the press still counts: 完成 is sent for
 * the case it was pressed on and the server checks the names. Only what happens on the screen (saying what blocks, the walk to an
 * unnamed photo) is left out.
 */
export function donePress(x: { done: boolean; saveFailed: boolean; here: boolean; photos: Photo[] }): DonePress {
  // Taking "Finished" back is always safe, also after a failed save: the case just stays open.
  if (x.done) return { do: "undo" };
  if (x.saveFailed) return { do: "nothing" };
  const n = counts(x.photos);
  const block: DonePress | null = !n.total ? { do: "block", reason: "empty", n: 0 }
    : n.naming ? { do: "block", reason: "naming", n: n.naming }
    : n.unnamed ? { do: "block", reason: "unnamed", n: n.unnamed } : null;
  // Another case is in front: what blocks this one is not said on that case's page, and a Done the server would refuse is not sent.
  if (block) return x.here ? block : { do: "nothing" };
  return { do: "send" };
}

/**
 * Escape in the name box: may the name from before the edit be saved back? Only over a name this edit stored itself: its save is
 * still on its way (`flying` = the edits of the saves of this photo that are out or queued), or its last save went through and is
 * still what the server holds (`stored`). A name another tab stored meanwhile is never written over.
 * `orig` = the photo's own name before this edit, `shown` = its own name on the page now.
 */
export function escapeRestores(x: {
  orig: string | null; shown: string | null; stored: string | null | undefined; session: string;
  flying: (string | undefined)[]; saved: { session: string; name: string | null } | null;
}): boolean {
  if (x.shown === x.orig) return false;
  if (x.flying.includes(x.session)) return true;
  return x.saved?.session === x.session && x.stored === x.saved.name;
}
