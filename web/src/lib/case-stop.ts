// A case the worker stopped on (owner 2026-11-30: "all that will affect the AI can't done case on Merimen must let user know with
// UI", "by clicking it will lead them to the page that they need to edit", "easy and simple"). One sentence and one button per kind.
// Pure: the page and the server share it. The sentences the worker writes are matched here and pinned in case-stop.test.ts.

/** The worker lines that end a phase for a person (case_events.message). SQL (POSIX) and JS read the same pattern. */
export const STOP_LINE = "^(Phase [AB] (stopped|blocked|not saved)|Stopped after [0-9]+ tries|Stopped: |Merimen logged out [0-9]+ times|Worker error$|Phase [AB]: .*Not submitted, [0-9]+ to fix)";

export type StopKind =
  | "names" // Manager / Adjuster saved on the Details page is not in Merimen's list -> Details, then it runs again by itself
  | "workshop" // the workshop name is not in Merimen (or has no name) -> Details, then it runs again by itself
  | "login" // Merimen kept logging out -> Try again (a login that needs the user shows its own red line on the first page)
  | "merimen" // a step in Merimen did not go through -> Try again
  | "hand" // something to mend in Merimen by hand first (the worker's own sentence says what: also what the final checks found) -> then Try again
  | "check" // only we can sort it out (a possible second case, no Chrome set up for this account, the rules copy or the planner on
  //    the worker host, the account out of credit): nothing for the user to press, or (retry: true, review r22) Try again once fixed
  | "ours"; // our side broke -> Try again
export type Stop = { kind: StopKind; step: "phase_a" | "phase_b" | "checks"; field?: "manager" | "adjuster" | "workshop"; slot?: number; note?: string; retry: boolean };

export function classifyStop(message: string | null | undefined, step: Stop["step"]): Stop {
  const m = message ?? "";
  let x: RegExpMatchArray | null;
  if ((x = m.match(/Merimen's list has no (Manager or Adjuster|Manager|Adjuster)\b/))) return { kind: "names", step, field: x[1] === "Adjuster" ? "adjuster" : "manager", retry: false };
  if (/profile_incomplete/.test(m)) return { kind: "names", step, field: "manager", retry: false };
  if (/workshop not matched|workshop_missing/.test(m)) return { kind: "workshop", step, field: "workshop", retry: false };
  if (/not created again|a case may exist|insurer_lonpac|insurer_unknown|liberty_branch|client_insurance|missing_data|no Merimen model option|not in Merimen yet|not created: another website case|new open cases of this plate|case_mismatch|another Merimen case|change the logged-in Merimen tab|is an old copy|are old copies|plate_unusable|other than letters and digits/i.test(m)) return { kind: "check", step, retry: false };
  // review r22: fixed on the worker host or the account (a Chrome set up, a tool installed, credit topped up): the same "check"
  // sentence, with Try again, else the fixed case could never run again (and kept holding the same car's other cases)
  if (/no worker Chrome|not mapped to a Merimen account|NO head-start catalogue|planning agent .*not installed|is not installed on the worker host|credit balance is too low|insufficient credit|out of credits|usage limit reached/i.test(m)) return { kind: "check", step, retry: true };
  if (/^Merimen logged out \d+ times|session_lost/.test(m)) return { kind: "login", step, retry: true };
  // a sentence that says what the user does (press 完成 again, check the estimate first): shown as it is, ahead of the generic kinds
  if (/press 完成 twice|not confirmed twice|press 完成 again without changing|press Try again without changing|check the estimate|in Merimen, then press 完成 again/.test(m)) return { kind: "hand", step, note: m.replace(/^Phase [AB](:| (stopped|blocked|not saved)\.)\s*/, "").slice(0, 600), retry: true };
  // review r21: a rules-checkout stop is the worker host's (one git status timeout, a failed sync, a local edit): Try again once it is fixed
  if (!m || /^Worker error$|^Stopped after \d+ tries|rules checkout|could not be brought to the rules commit|model list of .* did not load| crashed: | ended with code | ran over \d+ s|could not be read|Step 2 plan not written|Step 2 catalogue not written|wrote no final photo names/.test(m)) return { kind: "ours", step, retry: true };
  if (/by hand|hand fix|car colour was not found in the photos|look at the case's photos|Not submitted, \d+ to fix|final check: |ADD\?|fields still pink/.test(m)) return { kind: "hand", step, note: m.replace(/^Phase [AB](:| (stopped|blocked|not saved)\.)\s*/, "").slice(0, 400), retry: true };
  return { kind: "merimen", step, retry: true };
}

/** Where the button of a stop leads (null: it is a "Try again" press, or nothing to press). */
export const stopHref = (s: Stop): string | null => (s.field ? `/details?fix=${s.field}${s.field === "workshop" && s.slot ? `&slot=${s.slot}` : ""}` : null);

/** One short sentence key for a stopped case: what stopped it, in the words of its button (the first page and the case table). */
export const stopSay = (s: Stop) => `stop.${s.kind === "names" ? s.field ?? "manager" : s.kind === "check" && s.retry ? "checkRetry" : s.kind}`; // review r23: a check with Try again never says "nothing to press"
