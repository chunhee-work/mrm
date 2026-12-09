// Fixes the code makes AFTER the model has read a case (owner 2026-12-09: never by the model). Pure, no imports of server code.
// The formats are the ones Merimen and the Mac flow's data/<PLATE>.json really hold (batch 13 compared with what was used).
import { merimenInsurer } from "./insurers";

/** Merimen's state name: "Terengganu", never "Terengganu Darul Iman". Wilayah Persekutuan and Pulau Pinang (Island/Mainland) keep their forms. */
export function stateName(raw: string): string {
  const t = (raw || "").replace(/\s+/g, " ").trim();
  if (!t) return "";
  if (/pinang|penang/i.test(t)) return /\(/.test(t) ? t.replace(/\s*\(\s*(island|mainland)\s*\)/i, (_m, w: string) => ` (${w[0].toUpperCase()}${w.slice(1).toLowerCase()})`) : "Pulau Pinang (Island)";
  if (/^(?:wilayah\s+persekutuan|w\.?\s?p\.?)\s+/i.test(t) || /^(?:kuala\s+lumpur|putrajaya|labuan)$/i.test(t)) {
    // formats.json: Merimen's state is "Kuala Lumpur" (the "Wilayah Persekutuan ..." spelling was only an older reading)
    if (/kuala\s+lumpur|\bkl\b/i.test(t)) return "Kuala Lumpur";
    const city = /putrajaya/i.test(t) ? "Putrajaya" : /labuan/i.test(t) ? "Labuan" : "";
    return city ? `Wilayah Persekutuan ${city}` : t;
  }
  const cut = t.replace(/\s+(?:dar(?:ul|ol|-ul)?\b.*|d\.[a-z]\.?|indera\s+kayangan)$/i, "").trim();
  return cut.toLowerCase().replace(/^malacca$/, "melaka").replace(/\b\w/g, (c) => c.toUpperCase());
}

/** The RC's body type as Merimen words it: "Hatchback" -> "Hatch". Anything else is kept as read. */
export function bodyName(raw: string): string {
  const t = (raw || "").replace(/\s+/g, " ").trim();
  return t.replace(/\bhatch\s*back\b/gi, (m) => (m[0] === "H" ? "Hatch" : "hatch"));
}

/** Full years of age on the accident date, minus 18 (playbook 04); the Mac flow's number. Dates as YYYY-MM-DD; "" when either is missing. */
export function drivingExperience(dob: string, accident: string): number | null {
  const b = /^(\d{4})-(\d{2})-(\d{2})/.exec(dob || ""), a = /^(\d{4})-(\d{2})-(\d{2})/.exec(accident || "");
  if (!b || !a) return null;
  const age = Number(a[1]) - Number(b[1]) - (Number(a[2]) * 100 + Number(a[3]) < Number(b[2]) * 100 + Number(b[3]) ? 1 : 0);
  return Math.max(1, Math.min(age - 18, 60));
}

type Loose = Record<string, unknown>;
const isObj = (v: unknown): v is Loose => !!v && typeof v === "object" && !Array.isArray(v);

/** Runs every fix on a read case (a copy is returned). `changes` names what was changed, for the case's activity. */
export function fixCaseData<T>(data: T): { data: T; changes: string[] } {
  const d = structuredClone(data) as unknown as Loose;
  const changes: string[] = [];
  const person = (p: unknown) => { if (isObj(p) && typeof p.state === "string") { const s = stateName(p.state); if (s !== p.state) { p.state = s; } } };
  const cv = d.client_vehicle as Loose | undefined;
  if (isObj(cv)) {
    person(cv.owner);
    if (typeof cv.body_type === "string") cv.body_type = bodyName(cv.body_type);
  }
  person(d.client_driver);
  const af = d.at_fault as Loose | undefined;
  if (isObj(af)) { person(af.owner); person(af.driver); }
  const police = d.police as Loose | undefined;
  if (isObj(police) && typeof police.loss_state === "string") police.loss_state = stateName(police.loss_state);
  // insurer names as Merimen's dropdown writes them ("... Berhad"); a name we do not know stays as read
  const insurer = (pol: unknown, who: string) => {
    if (!isObj(pol) || typeof pol.insurer !== "string" || !pol.insurer) return;
    const m = merimenInsurer(pol.insurer);
    if (m && m.text !== pol.insurer) { pol.insurer = m.text; changes.push(`${who} insurer written as Merimen names it`); }
  };
  insurer(d.client_policy, "claimant"); insurer(isObj(af) ? af.policy : null, "at-fault");
  return { data: d as unknown as T, changes };
}
