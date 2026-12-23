// What nobody could settle about a case, in plain words for the person who submits it in Merimen (owner 2026-12-22: "It all should be
// automatic should never stop and ask user"; 2026-11-30: "never fail or skip silently"). None of these stops the case. Two kinds of rows:
// - what the worker tried and could not do: one row per note beside the finished step, `NOTE <plate>: <what>` (mac_phase.py _note_rows);
// - what a second look at the documents reads another way (the website's second-check.ts and jev-checks.ts, the worker's jev_pages.py).
// They are stored in the English of the code that said them. Each sentence gets a short line in the reader's language here; case-notes.test.ts
// holds every sentence and checks that the code still says those words. No server code: the closed case page and the timeline share it.
import type { Tr } from "./case-text";

/** One thing to look at: `parts` are the names it is about, so two rows that say the same are shown as one line. */
type Note = Tr & { parts?: string[] };

const NOTE = /^NOTE (?:(?=[A-Z]*\d)[A-Z0-9]{2,12}\b:? +)?(?:final check: )?/; // the tag and this case's plate
const DOUBT = /^Step 2 plan to check: /; // what the planner was not sure of (mac_run.py _plan_doubts)
const LABOUR = /^[A-Z0-9]{2,12} (?:LABOUR NOT TICKED \(|planned but not on the page: )/; // planned labour Merimen took off or does not list (apply_plan.py)
const GUESS = /^Guessed: /; // a value the documents do not give, worked out by the worker (mac_phase.py _guesses)

function unquote(s: string) {
  const x = s.slice(1, -1);
  if (s[0] === '"') { try { return JSON.parse(s) as string; } catch { return x; } } // json.dumps
  return x.replace(/\\(['"\\])/g, "$1"); // a Python list
}
const QUOTED = /"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'/g;
/** The names of the list a line ends with (after the last "->" when there is one), without the scripts' codes. The worker cuts a row at 400 characters: such a list ends with "…". */
function listed(s: string): string[] {
  const tail = s.slice(s.includes(" -> ") ? s.lastIndexOf(" -> ") : 0);
  const list = tail.slice(Math.max(0, tail.indexOf("[")));
  const names = (list.match(QUOTED) ?? []).map((x) => unquote(x).replace(/^(?:CP|CM) (?:\S*@\S+ )?/, "").trim())
    .filter((x) => x && x !== "(rows unreadable after the delete)"); // side_guard.delete_left: no name
  return /\]\s*$/.test(list) ? names : [...names, "…"];
}

type Rule = [RegExp, string, ((m: RegExpMatchArray, s: string) => Pick<Note, "vars" | "parts">)?];
const list: Rule[2] = (_, s) => ({ parts: listed(s) });
const part: Rule[2] = (m) => ({ parts: [m[1].trim()] });
const one = (name: string): Rule[2] => () => ({ parts: [name] });

/** Rows of a second look at the documents: they carry no NOTE tag. */
const STR = String.raw`"(?:[^"\\]|\\.)*"`; // JSON.stringify
/** A field's label as the second reading writes it (second-check.ts CHECK_FIELDS), without its name in the scripts. */
export const fieldName = (s: string) => s.replace(" (collType)", "").replace(/^./, (x) => x.toUpperCase());
const READ: Rule[] = [
  [new RegExp(`^Please check (.+?): first read "", check read (${STR}) \\((.+)\\)$`), "note.readEmpty", (m) => ({ vars: { what: fieldName(m[1]), b: unquote(m[2]), doc: m[3] } })],
  [new RegExp(`^Please check (.+?): first read (${STR}), check read (${STR}) \\((.+)\\)$`), "note.read", (m) => ({ vars: { what: fieldName(m[1]), a: unquote(m[2]), b: unquote(m[3]), doc: m[4] } })],
  [/^(.+?) was empty in the first read; filled from the check read \((.+?)\), the check read was unsure of it: please look$/, "note.readFilled", (m) => ({ vars: { what: fieldName(m[1]), doc: m[2] } })],
  [/^Jev check: at-fault insurer "(.*)": Jev says (.*), our rules say (.*)$/, "ev.jevAt", (m) => ({ vars: { text: m[1], jev: m[2], mine: m[3] } })],
  [/^Jev check: client insurer "(.*)": Jev says (.*), our rules say (.*)$/, "ev.jevCli", (m) => ({ vars: { text: m[1], jev: m[2], mine: m[3] } })],
  [/^Jev check: Liberty branch for "(.*)": Jev says (.*), our rules say (.*)$/, "ev.jevBranch", (m) => ({ vars: { place: m[1], jev: m[2], mine: m[3] } })],
  [/^Jev check: no RC page found in the files$/, "ev.jevNoRc"],
  [/^Jev check: no our insurance page found in the files$/, "ev.jevNoIns"],
  [/^Jev check: no I-SEARCH page found in the files$/, "ev.jevNoIsearch"],
  [/^Jev check: no our police report page found in the files$/, "ev.jevNoReport"],
  [/^Jev check: no Keputusan page found in the files$/, "ev.jevNoKep"],
  [/^Jev check: RC model "(.*)" not seen on the RC card by Jev$/, "ev.jevRcModel", (m) => ({ vars: { v: m[1] } })],
  [/^Jev check: RC cc "(.*)" not seen on the RC card by Jev$/, "ev.jevRcCc", (m) => ({ vars: { v: m[1] } })],
  [/^Jev check: RC registration date "(.*)" not seen on the RC card by Jev$/, "ev.jevRcDate", (m) => ({ vars: { v: m[1] } })],
];

/** Rows with the NOTE tag. The first rule that fits says it. */
const RULES: Rule[] = [
  [/^(\d+) more to check: look over the whole estimate/, "note.more", (m) => ({ vars: { n: m[1] } })],
  // the photos in Merimen (mac_run.py _photos_off, naming.py)
  [/^the photos in Merimen could not be finished/, "note.photosNot"],
  [/^the photo list in Merimen could not be checked/, "note.photosUnread"],
  [/^only (\d+) of (\d+) photos are in Merimen/, "note.photosShort", (m) => ({ vars: { n: m[1], m: m[2] } })],
  [/^(\d+) photos in Merimen for (\d+) files/, "note.photosTwice", (m) => ({ vars: { n: m[1], m: m[2] } })],
  [/^(\d+) of (\d+) photos in Merimen differ from the naming page/, "note.photosDiffer", (m) => ({ vars: { k: m[1], n: m[2] } })],
  // the documents in Merimen (mac_run.py _checks_a)
  [/^(?:only \d+ of \d+|\d+) PDF documents are in Merimen(?:, this case has \d+: one may be there twice)? \(missing (.+?)\)/, "note.docsMissing", (m) => ({ vars: { list: m[1] } })],
  [/^only (\d+) of (\d+) PDF documents are in Merimen/, "note.docsShort", (m) => ({ vars: { n: m[1], m: m[2] } })],
  [/^(\d+) PDF documents are in Merimen, this case has (\d+)/, "note.docsTwice", (m) => ({ vars: { n: m[1], m: m[2] } })],
  [/^Merimen's list of documents could not be read/, "note.docsUnread"],
  [/NEEDS A NAME \(banned\): (.+)$/, "note.nameBanned", (m) => ({ vars: { list: m[1] } })],
  // the Adjuster Report and the car (mac_run.py _checks_a, reportpar.mjs, mac_phase.py, phase_a.py)
  [/^the Adjuster Report was not saved \(Merimen said: (.+?)\): check this/, "note.reportSaid", (m) => ({ vars: { said: m[1] } })],
  [/^the Adjuster Report was not saved/, "note.report"],
  [/^the Adjuster Report was saved without its Manager and Adjuster/, "note.reportPeople"],
  [/^the check for empty Adjuster Report fields did not run/, "note.reportUnchecked"],
  [/^Adjuster Report fields are still empty \((.+?)\)(?:: check this|$)/, "note.reportEmpty", (m) => ({ vars: { what: m[1] } })],
  [/^REPORT FIELD GUESSED: (.+?)(?: \(left empty.*)?$/, "note.reportGuessed", (m) => ({ vars: { what: m[1] } })],
  [/^the car's colour could not be read from the photos/, "note.colour"],
  [/^MODEL NOT IN MERIMEN'S LIST: the RC says "(.*?)", the closest .+? was used \((.+)\): check the model/, "note.model", (m) => ({ vars: { rc: m[1], used: m[2] } })],
  [/^the car model is not certain: the RC says "(.*?)", the closest was used \((.+)\): check the model/, "note.modelClose", (m) => ({ vars: { rc: m[1], used: m[2] } })],
  // the second look at the insurers and the Liberty branch as they went into Merimen: the same words as for the website's own look (READ)
  [/^the at-fault insurer '(.+?)' was entered as (.+?), a second check reads (.+?): check it/, "ev.jevAt", (m) => ({ vars: { text: m[1], mine: m[2], jev: m[3] } })],
  [/^the client insurer '(.+?)' was entered as (.+?), a second check reads (.+?): check it/, "ev.jevCli", (m) => ({ vars: { text: m[1], mine: m[2], jev: m[3] } })],
  [/^the Liberty branch for '(.+?)' was entered as (.+?), a second check reads (.+?): check it/, "ev.jevBranch", (m) => ({ vars: { place: m[1], mine: m[2], jev: m[3] } })],
  [/^the discount and labour rates were not confirmed/, "note.rates"],
  [/^the narratives \(500-540\) were not/, "note.narratives"],
  // Select Parts, manual rows, estimate details (mac_run.py, apply_plan.py, tick_check.py, estfill.mjs)
  [/^a save on Select Parts was not confirmed twice|^Step 2 did not fully land in Merimen|^Select Parts ticking printed nothing|^the manual rows printed nothing|^parts only the earlier photo names needed/, "note.parts"],
  [/^the estimate details \(conditions, misc, paint\) printed nothing|^ESTIMATE DETAILS NOT SET/, "note.details"],
  [/^NOT TAKEN OFF \(|^NOT DELETED after /, "note.off", list],
  [/^EMPTY PLAN: /, "note.emptyPlan"],
  [/^AUTO MANUAL ROW NOT ADDED \(/, "note.missing", list],
  [/^AUTO MANUAL ROWS \(/, "note.asManual", list],
  [/^THATCHAM LABOUR STILL TICKED \(/, "note.labourExtra", list],
  [/^MISC NOT TICKED \(/, "note.misc", list],
  [/^no row for: qty (.+)$/, "note.qty", part],
  [/^no row for: cmt (.+)$/, "note.comment", part],
  [/^no row for: (.+)$/, "note.missing", part],
  [/PAINT NOT SET \(/, "note.paint"],
  // prices (apply_plan.py, manual_prices.py, finish.py)
  [/^(?:MISC|MANUAL) PRICE NOT SET: |^CATALOGUE PRICES STILL OFF: /, "note.price", list],
  [/^PRICES NOT WRITTEN |^CATALOGUE PRICES NOT CHECKED: /, "note.prices"],
  [/^(.+?): the manual row is not on the estimate: add it/, "note.missing", part],
  [/^(.+?): [^:]+, ([\d.,]+) on the estimate: (?:type its price|check it)/, "note.price", (m) => ({ parts: [`${m[1]} ${m[2]}`] })],
  [/^(.+?): no price from the plan \(MANUAL_PRICES is off\)/, "note.price", part],
  // quantities and comments (apply_plan.py, finish.py, hinge_cmt.py)
  [/^(?:QTY|quantity) NOT SET (.+?)(?: \([^()]*\))?$/, "note.qty", part],
  [/^comment not checked \(the page did not load twice\)/, "note.comments"],
  [/^(?:APPLY )?comment (?:NOT SET|not checked) (.+?)(?: \((?:setcmt did not run|the page did not load after Save|not on the page after Save|side comment not taken off|it says '.*)\))?$/, "note.comment", part],
  [/^(.+?): the door's side is unclear/, "note.hinge", part],
  // the last check of the estimate (mac_run.py _checks_b_finish: one finding of checkall.py or sync_check.py a row)
  [/^the final checks did not run|^the photo-vs-estimate check did not run|^the final checks were switched off/, "note.finalNotRun"],
  [/^(?:ROWS|SELECT PARTS) NOT READ|^EMPTY COND (?!\[)|^TOTAL RM\?/, "note.finalNotRun"],
  [/^COMMENTS NOT READ/, "note.comments"],
  [/^EMPTY COND \[/, "note.cond", list],
  [/^NO PRICE (.+)$/, "note.price", (m) => ({ parts: m[1].split(", ") })],
  [/^(?:QTY2|COPY) NO CMT (.+?)(?: x\d+ comments .*)?$/, "note.comment", part],
  [/^CMT NOT NEEDED (.+?)(?: \(\[.*)?$/, "note.comment", part],
  [/^HINGE NO CMT (.+?)(?: \(needs .*)?$/, "note.hinge", part],
  [/^NO FRONT BUMPER BRACKET/, "note.missing", one("Front Bumper Bracket")],
  [/^NO REAR BUMPER BRACKET/, "note.missing", one("Rear Bumper Bracket")],
  [/^COWL CLIPS missing/, "note.missing", one("Cowl Grille Clips")],
  [/^CHASSIS SET missing /, "note.missing", list],
  [/^DUP ROW (.+?)(?: x\d+ at .*)?$/, "note.twice", part],
  [/^(?:CLIPS QTY|HINGE) (.+) qty \S+ \(must be (\d+)/, "note.qty", (m) => ({ parts: [`${m[1]} = ${m[2]}`] })],
  [/^AIRCON MISC without Radiator\/Condenser: /, "note.off", list],
  [/^(?:WINDSCREEN|LAMP|DOOR)\? (.+?)(?: has no photo.*)?$/, "note.noPhoto", part],
  [/^ADD\?\s+(["'].+["']) has a photo but no estimate row/, "note.missing", (m) => ({ parts: [unquote(m[1])] })],
  [/^REMOVE\?\s+["'].+?["'] no photo any more, still selected: (.*)$/, "note.noPhoto", (m) => ({ parts: listed(m[1]) })],
  [/^TOTAL RM(\S+)\s+< 6000 !/, "note.total", (m) => ({ vars: { rm: m[1] } })],
];

function note(message: string): Note | null {
  if (DOUBT.test(message)) {
    const text = message.replace(DOUBT, ""), more = text.match(/^(\d+) more doubts$/);
    return more ? { key: "note.more", vars: { n: more[1] } } : { key: "note.doubt", vars: { text } };
  }
  if (LABOUR.test(message)) return { key: "note.labourNot", parts: listed(message) };
  if (GUESS.test(message)) {
    const text = message.replace(GUESS, "").replace(/\bJev /, "").replace(/: check it(?=\)?$)/, "");
    return { key: "note.guess", parts: [/^\d+ more, in the case data$/.test(text) ? "…" : text] };
  }
  const tagged = NOTE.test(message), s = tagged ? message.replace(NOTE, "").trim() : message;
  for (const [re, key, more] of tagged ? RULES : READ) {
    const m = s.match(re);
    if (m) return { key, ...more?.(m, s) };
  }
  return !tagged ? null : { key: "note.other", vars: { text: s.length > 200 ? `${s.slice(0, 199).trimEnd()}…` : s } }; // a sentence nobody mapped yet
}

/**
 * The rows of a case as short lines: the same thing said about several parts is one line with all their names, and rows that are no note are
 * left out. A case has one at-fault insurer, one Liberty branch, one RC: what a second look (`ev.jev…`) says about it is shown once, the first row wins.
 */
export function notesTr(messages: string[]): Tr[] {
  const out = new Map<string, Note>();
  for (const n of messages.map(note)) {
    if (!n) continue;
    const id = n.parts || n.key.startsWith("ev.jev") ? n.key : JSON.stringify([n.key, n.vars]);
    const have = out.get(id);
    if (have?.parts) have.parts.push(...n.parts!);
    else if (!have) out.set(id, n);
  }
  return [...out.values()].map(({ key, vars, parts }) => {
    if (!parts) return vars ? { key, vars } : { key };
    const names = [...new Set(parts.filter((x) => x !== "…"))];
    return { key, vars: { parts: [...names, ...(parts.includes("…") ? ["…"] : [])].join(", ") } };
  });
}
