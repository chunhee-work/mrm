// The details every account types once on the front page: Merimen login + workshop, manager, adjuster.
// Pure helpers, shared by the server (what is complete, what is clean) and the page (what to show).

export type Workshop = { slot: number; name: string };
export type Profile = { workshops: Workshop[]; workshop: string; manager: string; adjuster: string };
export const PROFILE_MAX = 120;
export const MAX_WORKSHOPS = 3;

/** One free-text field: control characters removed, trimmed, 1..120 characters. */
export function cleanText(v: unknown, max = PROFILE_MAX): string | null {
  if (typeof v !== "string") return null;
  const s = v.replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim();
  return s && s.length <= max ? s : null;
}

/**
 * The workshops of a save: the complete list, as `workshops: [{slot, name}]` (or the older single `workshop` = workshop 1).
 * Workshop 1 is required; 2 and 3 are optional (an empty name means "none"); a slot may appear once; names must differ.
 * Returns null when anything is wrong, so a half-understood list is never saved.
 */
export function cleanWorkshops(b: { workshops?: unknown; workshop?: unknown } | null | undefined): Workshop[] | null {
  const raw: unknown[] = Array.isArray(b?.workshops) ? b!.workshops as unknown[] : b?.workshop !== undefined ? [{ slot: 1, name: b.workshop }] : [];
  if (raw.length > MAX_WORKSHOPS) return null;
  const out: Workshop[] = [];
  for (const w of raw) {
    const rawSlot = (w as { slot?: unknown })?.slot, rawName = (w as { name?: unknown })?.name;
    if (typeof rawSlot !== "number" || (rawName !== null && rawName !== undefined && typeof rawName !== "string")) return null;
    const slot = rawSlot;
    if (!Number.isInteger(slot) || slot < 1 || slot > MAX_WORKSHOPS || out.some((x) => x.slot === slot)) return null;
    const name = cleanText((w as { name?: unknown })?.name);
    if (!name) { if (slot === 1) return null; if (typeof (w as { name?: unknown })?.name === "string" && ((w as { name: string }).name.trim() !== "")) return null; continue; }
    out.push({ slot, name });
  }
  if (!out.some((w) => w.slot === 1)) return null;
  if (new Set(out.map((w) => w.name.toLowerCase())).size !== out.length) return null;
  return out.sort((x, y) => x.slot - y.slot);
}

/**
 * Manager and Adjuster are picked in Merimen's lists by their plain name (owner 2026-11-30: no brackets, no dots). The form does
 * not let them be typed, and a request that carries one is refused: "(HQ)" belongs to Merimen's list, not to the person's name.
 */
export const PERSON_BAD = /[()[\]{}<>.]/g;
export const personName = (s: string) => s.replace(PERSON_BAD, "");
const cleanPerson = (v: unknown) => { const t = cleanText(v); return t && !t.match(PERSON_BAD) ? t : null; };

export function cleanProfile(b: { workshops?: unknown; workshop?: unknown; manager?: unknown; adjuster?: unknown } | null | undefined): Profile | null {
  const workshops = cleanWorkshops(b), manager = cleanPerson(b?.manager), adjuster = cleanPerson(b?.adjuster);
  return workshops && manager && adjuster ? { workshops, workshop: workshops[0].name, manager, adjuster } : null;
}

type View = { saved: boolean; workshop?: string | null; workshops?: Workshop[]; manager?: string | null; adjuster?: string | null };

/** A case may be started only when the login is saved, workshop 1 and the two names are filled. */
export function profileComplete(v: View): boolean {
  const w1 = v.workshops ? v.workshops.some((w) => w.slot === 1 && !!w.name.trim()) : !!v.workshop?.trim();
  return v.saved && w1 && !!v.manager?.trim() && !!v.adjuster?.trim();
}
