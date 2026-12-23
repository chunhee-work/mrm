// A case the worker stopped on (owner 2026-11-30: "all that will affect the AI can't done case on Merimen must let user know with
// UI", "by clicking it will lead them to the page that they need to edit", "easy and simple"). One sentence and one button per kind.
// Owner 2026-12-22 ("It all should be automatic should never stop and ask user"): the user is asked to mend two things only, a Manager /
// Adjuster name and a workshop name that Merimen does not have. Any other stop is ours, and its sentence asks for nothing.
// Pure: the page and the server share it. The sentences the worker writes are matched here and pinned in case-stop.test.ts.

/** The worker lines that end a phase for a person (case_events.message). SQL (POSIX) and JS read the same pattern. */
export const STOP_LINE = "^(Phase [AB] (stopped|blocked|not saved)|Stopped after [0-9]+ tries|Stopped: |Merimen logged out [0-9]+ times|Worker error$|Phase [AB]: .*Not submitted, [0-9]+ to fix)";

export type StopKind =
  | "names" // the Manager / Adjuster saved on the Details page is not in Merimen's list -> Details, then it runs again by itself
  | "workshop" // the workshop name is not in Merimen (or has no name) -> Details, then it runs again by itself
  | "check" // Merimen may already hold a case of this car: running it again could make a second one, so we look first and there is nothing to press
  | "ours"; // everything else. The worker tried for hours by itself before it wrote this; Try again is there, and nobody has to press it
export type Stop = { kind: StopKind; step: "phase_a" | "phase_b" | "checks"; field?: "manager" | "adjuster" | "workshop"; slot?: number; note?: string; retry: boolean };

/** A stop the worker itself calls ours (mac_phase.py: "Phase A stopped on our side after 9 tries over about 12 hours. <why>"), or a step it put
 * back until its tries ran out (store.py: "Stopped after 9 tries over about 12 hours."). SQL and JS read it: case-delete.ts offers Delete on such a case. */
export const OUR_STOP = "^(Phase [AB] stopped on our side|Stopped after [0-9]+ tries over )";

/** The first of the two rows of a stop over 400 characters (the worker's case_lines.event_rows): only its lead, the reason is in the row after it.
 * SQL and JS read it, and the worker's stop mail (jobs.py STOP_HEAD). */
export const STOP_HEAD = "^Phase [AB] stopped( on our side[^.]*)?[.]$";

/** A case's rows, oldest first, with such a stop put together again. The rows of one run are one write and share `at`: nothing else is joined. */
export function joinStops<T extends { at: Date; step: string; message: string }>(rows: T[]): T[] {
  const head = new RegExp(STOP_HEAD), out: T[] = [];
  for (const r of rows) {
    const last = out.at(-1);
    if (last && head.test(last.message) && last.step === r.step && last.at.getTime() === r.at.getTime()) out[out.length - 1] = { ...last, message: `${last.message} ${r.message}` };
    else out.push(r);
  }
  return out;
}

/** The phase, "on our side" and the count of tries in front of the worker's own reason. */
const LEAD = /^Phase [AB](?::| (?:stopped|blocked|not saved)(?: on our side)?(?: after [^.]*)?\.)\s*/;

export function classifyStop(message: string | null | undefined, step: Stop["step"]): Stop {
  const m = message ?? "";
  // `note`: the worker's reason, for us (the admin Workflow page); the user never sees it (dashboard/page.tsx takes it out)
  const ours: Stop = { kind: "ours", step, retry: true, ...(m ? { note: m.replace(LEAD, "").slice(0, 600) } : {}) };
  // first: the reason behind these words may quote anything (a message of Merimen, the last line of a script)
  if (new RegExp(OUR_STOP).test(m)) return ours;
  let x: RegExpMatchArray | null;
  if ((x = m.match(/Merimen's list has no (Manager or Adjuster|Manager|Adjuster)\b/))) return { kind: "names", step, field: x[1] === "Adjuster" ? "adjuster" : "manager", retry: false };
  if (/profile_incomplete/.test(m)) return { kind: "names", step, field: "manager", retry: false };
  if (/workshop not matched|workshop_missing/.test(m)) return { kind: "workshop", step, field: "workshop", retry: false };
  if (/not created again|a case may exist|not created: another website case|new open cases of this plate|another Merimen case|case_mismatch/i.test(m)) return { ...ours, kind: "check", retry: false };
  return ours;
}

/** Where the button of a stop leads (null: it is a "Try again" press, or nothing to press). */
export const stopHref = (s: Stop): string | null => (s.field ? `/details?fix=${s.field}${s.field === "workshop" && s.slot ? `&slot=${s.slot}` : ""}` : null);

/** One short sentence key for a stopped case: what stopped it (the first page, the case table and the timeline). `<key>.why` = the full sentence. */
export const stopSay = (s: Stop) => `stop.${s.field ?? s.kind}`;
