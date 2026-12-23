import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { eventTr, eventKind, isWorkerStop, docKey, failTr, READ_AGAIN, scriptLine, userFixable, ZIP_WHY, badFileName, zipRefunded } from "./case-text";
import { DICTS } from "./i18n";
import { CHECK_FIELDS } from "./second-check";

test("B09 events: every stored sentence maps to a key that exists in EN, 中文 and BM", () => {
  const msgs = ["Received 62 file(s)", "Received 2 more file(s)", "Queued again", "Reading documents", "Documents read", "Scan failed", READ_AGAIN, "Opened a.zip: 3 file(s)", "Pending: x; y"];
  for (const m of msgs) {
    const { key } = eventTr(m);
    assert.ok(key, m);
    for (const l of ["en", "zh", "ms"] as const) assert.ok((DICTS[l] as Record<string, string>)[key], `${l} ${key}`);
  }
  assert.deepEqual(eventTr("Received 62 file(s)").vars, { n: "62" });
  assert.equal(eventTr("something new").key, "");
});

test("B09 missing docs: long AI sentences collapse to the fixed list", () => {
  assert.equal(docKey("police investigation result (Keputusan Penyiasatan Kes) naming the disalahkan plate"), "police_result");
  assert.equal(docKey("at-fault party police report"), "atfault_report");
  assert.equal(docKey("at-fault I-SEARCH page"), "isearch");
  assert.equal(docKey("TAY6075 JPJ SEARCH"), "isearch"); // the worker's name for it: never the RC
  assert.equal(docKey("client insurance schedule (policy no., period, cover type)"), "insurance");
  assert.equal(docKey("full JPJ RC (Sijil Pemilikan Kenderaan) with chassis/engine, registration date, owner NRIC and address"), "jpj_rc");
  assert.equal(docKey("something odd"), "other");
  // whose police report: playbook 01 calls the at-fault party's one "other party police report"
  assert.equal(docKey("other party police report"), "atfault_report");
  assert.equal(docKey("police report of the third party"), "atfault_report");
  assert.equal(docKey("our client's police report (third party claim)"), "client_report");
  assert.equal(docKey("police report"), "client_report");
  // what stands in brackets explains, and never names another document
  assert.equal(docKey("our client's police report (only the at-fault driver's report is in the bundle)"), "client_report");
  assert.equal(docKey("at-fault driver's police report (NRIC, address, policy holder)"), "atfault_report");
  assert.equal(docKey("third party's police report (the car that hit our client)"), "atfault_report");
  for (const s of ["third-party police report", "at fault driver's police report", "other driver's police report", "police report of the opposing vehicle"]) assert.equal(docKey(s), "atfault_report", s);
  for (const l of ["en", "zh", "ms"] as const) for (const k of ["police_result", "atfault_report", "isearch", "insurance", "jpj_rc", "client_report", "other"]) assert.ok((DICTS[l] as Record<string, string>)[`doc.${k}`], `${l} doc.${k}`);
});

test("a document our own code asks for gets its own name: every field of the worker's table, every locked field of the second check", () => {
  const table = readFileSync(new URL("../../../worker/autopilot_worker/create_spec.py", import.meta.url), "utf8").match(/DOC_OF_FIELD = \{([\s\S]*?)\n\}/)![1];
  const want: Record<string, string> = { "RC": "jpj_rc", "police report": "client_report", "JPJ SEARCH": "isearch", "at-fault police report": "atfault_report" };
  const fields = [...table.replace(/#.*$/gm, "").matchAll(/"([^"]+)": "([^"]+)"/g)];
  assert.ok(fields.length >= 25, String(fields.length));
  for (const [, field, doc] of fields) {
    assert.ok(want[doc], `${field}: ${doc}`);
    assert.equal(docKey(doc), want[doc], field);
    if (/^at-fault (driver|state|city)/.test(field)) assert.equal(docKey(doc), "atfault_report", field);
  }
  for (const f of CHECK_FIELDS.filter((x) => x.locked)) {
    assert.equal(docKey(`${f.label} (unclear in the ${f.doc}, send a clearer copy)`), f.doc === "I-SEARCH" ? "isearch" : "police_result", f.key);
  }
});

test("each zip refusal gets its own plain reason (not the generic 'could not be opened'), in every language", () => {
  assert.equal(failTr("SINAR.zip: the zip holds more than one vehicle").key, "case.err.zipMulti");
  assert.equal(failTr("big.zip: too many files in the zip").key, "case.err.zip_too_many");
  assert.equal(failTr("x.zip: the zip cannot be opened").key, "case.err.zip");
  for (const why of Object.values(ZIP_WHY)) for (const l of ["en", "zh", "ms"] as const) assert.ok((DICTS[l] as Record<string, string>)[failTr(`a.zip: ${why}`).key], `${l} ${why}`);
  assert.equal(userFixable("SINAR.zip: the zip holds more than one vehicle"), true);
});

test("B06/U6 failures: bad files and zip problems are fixable by the user; our own timeouts are not", () => {
  assert.equal(failTr("bad_file:rc.pdf|empty").key, "case.err.empty");
  assert.equal(failTr("bad_file:rc.pdf|empty").vars?.name, "rc.pdf");
  assert.equal(failTr("no PDF in this case").key, "case.err.noPdf");
  assert.equal(failTr("a.zip: the zip cannot be opened").key, "case.err.zip");
  assert.equal(failTr("Reading timed out").key, "case.err.timeout");
  assert.ok(userFixable("bad_file:x.pdf|corrupt") && userFixable("no PDF in this case"));
  assert.ok(!userFixable("Reading timed out") && !userFixable("Connection error"));
  for (const l of ["en", "zh", "ms"] as const) for (const k of ["empty", "corrupt", "too_big", "noPdf", "zip", "timeout", "other"]) assert.ok((DICTS[l] as Record<string, string>)[`case.err.${k}`], `${l} ${k}`);
});

import { badFileNames } from "./case-text";
test("R2-B02 badFileNames reads one or several names out of a bad_file error", () => {
  assert.deepEqual(badFileNames("bad_file:fake.pdf|corrupt"), ["fake.pdf"]);
  assert.deepEqual(badFileNames("bad_file:a.pdf; b.pdf|corrupt"), ["a.pdf", "b.pdf"]);
  assert.deepEqual(badFileNames("Reading timed out"), []);
  assert.deepEqual(badFileNames(null), []);
});

test("R2-B12 an old failed case with a size error now says the file is too large, and the user can replace it", () => {
  assert.equal(failTr("request_too_large: Request exceeds the maximum size").key, "case.err.tooBigAny");
  assert.equal(userFixable("request_too_large: Request exceeds the maximum size"), true);
  assert.equal(failTr("Something odd").key, "case.err.other");
  assert.equal(userFixable("Reading timed out"), false);
});

test("only the zip's own refusals are the customer's; our download or storage errors about a zip are ours (refunded)", () => {
  for (const why of Object.values(ZIP_WHY)) {
    assert.equal(userFixable(`b.zip: ${why}`), true, why);
    assert.match(failTr(`b.zip: ${why}`).key, /^case\.err\.zip/, why);
  }
  for (const ours of ["cannot download claim.zip", "blob not found: https://x.blob.vercel-storage.com/o/c/unzipped-5/a.pdf", "fetch failed for bundle.zip"]) {
    assert.equal(userFixable(ours), false, ours);
    assert.doesNotMatch(failTr(ours).key, /^case\.err\.zip/, ours);
  }
});

test("a PDF the model refused among several: the customer's to fix, no file named, the message exists in every language", () => {
  assert.equal(userFixable("bad_file:|corrupt"), true);
  assert.equal(failTr("bad_file:|corrupt").key, "case.err.corruptSome");
  assert.deepEqual(badFileNames("bad_file:|corrupt"), []);
  for (const l of ["en", "zh", "ms"] as const) assert.ok((DICTS[l] as Record<string, string>)["case.err.corruptSome"], l);
  // a PDF that cannot be named because two files share its name
  assert.equal(failTr("bad_file:|empty").key, "case.err.corruptSome");
  // a file name is never read as the reason ("timed out" is ours, but here it is only the name)
  assert.equal(userFixable("bad_file:scan timed out.pdf|corrupt"), true);
  // too many pages: the customer's to fix in the same case (Replace files takes the PDFs out), with its own message
  assert.equal(userFixable("bad_file:|too_long"), true);
  assert.equal(failTr("bad_file:|too_long").key, "case.err.tooManyPages");
  for (const l of ["en", "zh", "ms"] as const) assert.ok((DICTS[l] as Record<string, string>)["case.err.tooManyPages"], l);
  // an escaped name is shown as the user wrote it
  assert.equal(failTr(`bad_file:${badFileName("a|b;c.pdf")}|empty`).vars?.name, "a|b;c.pdf");
});

test("activity status: every line gets one of five marks, and each mark has its word in EN, 中文 and BM", () => {
  assert.equal(eventKind("Received 3 file(s)"), "ok");
  assert.equal(eventKind("Opened a.zip: 3 file(s)"), "ok");
  assert.equal(eventKind("Documents read"), "ok");
  assert.equal(eventKind("Reading documents"), "ok"); // an older line: that step is over
  assert.equal(eventKind("Reading documents", true), "work"); // the newest line of a case still being read
  assert.equal(eventKind("Queued again", true), "work");
  assert.equal(eventKind("Pending: JPJ RC"), "wait");
  assert.equal(eventKind("Scan failed"), "fail");
  assert.equal(eventKind("Scan failed", true), "fail");
  assert.equal(eventKind("something new"), "note");
  for (const l of ["en", "zh", "ms"] as const) for (const k of ["ok", "work", "wait", "fail", "note"]) assert.ok((DICTS[l] as Record<string, string>)[`ev.s.${k}`], `${l} ev.s.${k}`);
});

test("zipRefunded: several cars or cars at different levels, only on a case never read before", () => {
  assert.equal(zipRefunded(`x.zip: ${ZIP_WHY.multi}`, false), true);
  assert.equal(zipRefunded(`x.zip: ${ZIP_WHY.layout}`, false), true);
  assert.equal(zipRefunded(`x.zip: ${ZIP_WHY.multi}`, true), false);
  assert.equal(zipRefunded(`x.zip: ${ZIP_WHY.corrupt}`, false), false);
  assert.equal(zipRefunded(null, false), false);
});

test("D14 the workshop line is translated like the other activity lines; a text nobody knows is shown as it is", () => {
  const tr = eventTr("Workshop 2: Kedai Ah Seng: Cheras");
  assert.equal(tr.key, "ev.workshop");
  assert.deepEqual(tr.vars, { n: "2", name: "Kedai Ah Seng: Cheras" });
  for (const l of ["en", "zh", "ms"] as const) {
    const text = (DICTS[l] as Record<string, string>)["ev.workshop"];
    assert.ok(text?.includes("{n}") && text.includes("{name}"), `${l} ev.workshop`);
  }
  assert.equal(eventKind("Workshop 2: Kedai Ah Seng"), "note"); // a note, as before: not a step that is done or failed
  // the Confirm press (owner 2026-11-29) has its own line
  assert.deepEqual(eventTr("Workshop confirmed 2: Kedai Ah Seng: Cheras"), { key: "ev.workshopOk", vars: { n: "2", name: "Kedai Ah Seng: Cheras" } });
  assert.equal(eventKind("Workshop confirmed 2: Kedai Ah Seng"), "ok"); // a step done: green tick
  for (const l of ["en", "zh", "ms"] as const) assert.ok((DICTS[l] as Record<string, string>)["ev.workshopOk"]?.includes("{name}"), `${l} ev.workshopOk`);
  // an event this file has no rule for (for example photos left out of a case) is never dropped: the log shows `raw`
  assert.deepEqual(eventTr("3 photos left out: too large"), { key: "", raw: "3 photos left out: too large" });
});

test("photos left out of a case are said in the page language, one line per reason", () => {
  assert.deepEqual(eventTr("Photos left out: 3 (HEIC)"), { key: "ev.photosHeic", vars: { n: "3" } });
  assert.deepEqual(eventTr("Photos left out: 2 (over 25 MB)"), { key: "ev.photosBig", vars: { n: "2", mb: "25" } });
  assert.deepEqual(eventTr("Photos left out: 1 (more than 300 photos)"), { key: "ev.photosLimit", vars: { n: "1", max: "300" } });
  assert.deepEqual(eventTr("Photos left out: 4 (cannot be opened)"), { key: "ev.photosBad", vars: { n: "4" } });
  assert.equal(eventKind("Photos left out: 3 (HEIC)"), "note"); // a note: the case itself went on
});

// real worker sentences from production (2026-11-28), and what the case page shows for each
const W = {
  dry: "Phase A dry-run only. Merimen was not changed. Photos, dry run (Merimen not changed): would upload 78 · relabel 0 · reorder 0 Create form filled and checked, not saved (ddlbInsurer=Allianz General Insurance Company (Malaysia) Berhad; ddlbINSCOID=HQ; ddlbPOLCOVER=Comprehensive; ddlb3INSCOID=Zurich Ge",
  rejected: "Phase A not saved. check by hand: the manager and adjuster, and the claimant insurer and policy; Adjuster Report not saved: report_rejected empty required boxes: sleAPcode Merimen says:  | Please note the treads unit is in mm. | INFORMATION FOR CALCULATING ESTIMATES | Terms of Use & Contact Information. check by hand: PIAM IPD code (Browse); labour type 5 DR HATCH (from the model)",
  exists: "The case already exists in Merimen, nothing was made again. check by hand: the manager and adjuster, and the claimant insurer and policy; Adjuster Report saved: check by hand: PIAM IPD code (Browse); accident postcode 23000 (main postcode of Dungun); labour type 5 DR HATCH (from the model); Documents uploaded: 1 Photos: upload 0 · relabel 0 · reorder 0",
  bodyType: "Phase A not saved. check by hand: the manager and adjuster, and the claimant insurer and policy; Adjuster Report not filled: labour_type_unknown (the RC body type does not say hatchback, saloon or MPV: MOTOKAR)",
  missing: "Phase A not saved. check by hand: the claimant insurer and policy stored on the case, and the manager and adjuster; Adjuster Report not filled: missing_data (at-fault city)",
  mismatch: "Phase B stopped. Photos not touched: after the upload Merimen has 85 photos and 33 mismatches (plan 78)",
  login: "Merimen 拒绝了登录（用户名或密码不对）。请在「连接」页重新填写。 / Merimen rejected the login (wrong user name or password). Enter it again on the Connection page.",
};
const show = (m: string, l: "en" | "zh" | "ms" = "en") => {
  const tr = eventTr(m);
  const d = DICTS[l] as Record<string, string>;
  const fill = (k: string, v?: Record<string, string>) => (d[k] ?? "").replace(/\{(\w+)\?([^|}]*)\|([^}]*)\}/g, (_, n, a, b) => (v?.[n] === "1" ? a : b)).replace(/\{(\w+)\}/g, (_, n) => v?.[n] ?? "");
  return { head: tr.key ? fill(tr.key, tr.vars) : tr.raw ?? m, sub: (tr.sub ?? []).map((f) => fill(f.key, f.vars)).join(" · "), key: tr.key };
};

test("worker lines: a short title and at most three short grey facts, never field names or codes (owner 2026-11-28)", () => {
  assert.deepEqual(show(W.dry), { key: "ev.w.dryA", head: "Practice run done, nothing saved", sub: "Form checked · 78 photos ready" });
  assert.deepEqual(show(W.rejected), { key: "ev.w.notSaved", head: "Stopped, not saved in Merimen", sub: "Adjuster Report: a box is empty · Some fields to check" });
  assert.deepEqual(show(W.exists), { key: "ev.w.exists", head: "Case already in Merimen, not made again", sub: "Adjuster Report saved · 1 document uploaded · Some fields to check" });
  assert.deepEqual(show(W.bodyType), { key: "ev.w.notSaved", head: "Stopped, not saved in Merimen", sub: "Adjuster Report: body type not clear on the RC · Some fields to check" });
  assert.equal(show(W.missing).sub, "Adjuster Report: at-fault city missing · Some fields to check");
  assert.deepEqual(show(W.mismatch), { key: "stop.ours", head: "Stopped on our side", sub: "Photos: 33 of 85 in Merimen do not match" });
  assert.deepEqual(show(W.login), { key: "ev.w.bi", head: "Merimen rejected the login (wrong user name or password).", sub: "Enter it again on the Connection page." });
  assert.deepEqual(show(W.login, "zh"), { key: "ev.w.bi", head: "Merimen 拒绝了登录（用户名或密码不对）。", sub: "请在「连接」页重新填写。" });
  for (const m of Object.values(W)) for (const l of ["en", "zh", "ms"] as const) {
    const { head, sub } = show(m, l);
    assert.ok(head && head.length <= 70, `${l} title too long: ${head}`);
    assert.ok(sub.length <= 110, `${l} facts too long: ${sub}`);
    assert.ok(!/ddlb|sleAP|_unknown|report_rejected|missing_data|\{|\}/.test(head + sub), `${l} ${head} / ${sub}`);
  }
  // a waiting line gets the question mark, a finished one the tick
  assert.equal(eventKind(W.rejected), "wait");
  assert.ok(isWorkerStop(W.rejected) && !isWorkerStop(W.exists) && !isWorkerStop("Pending: x"));
  assert.equal(eventKind(W.exists), "ok");
  assert.equal(eventKind(W.dry), "ok");
});

test("worker lines: the other sentences the worker writes get a short title too", () => {
  const cases: [string, string][] = [
    ["Case created in Merimen. Adjuster Report saved; Documents uploaded: 3. Photos: upload 78 · relabel 0 · reorder 0", "ev.w.created"],
    ["Phase A saved. Photos: upload 2 · relabel 1 · reorder 0", "ev.w.saved"],
    ["Phase B: Parts and labour: 12 parts · 1 manual · labour N 3 R 2. Estimate details set: conditions on 12 part rows, misc 2.", "ev.w.saved"],
    ["Checking. Parts and labour: 9 parts · 0 manual · labour N 2 R 1", "ev.w.checking"],
    ["Phase B stopped. Parts and labour could not be ticked (Timeout). Check the Select Parts page in Merimen.", "stop.ours"],
    ["Phase A dry-run failed. no case data", "ev.w.dryFailed"],
    ["Phase A blocked: insurer, plate", "ev.w.blocked"],
    ["Phase B checked. Merimen was not changed.", "ev.w.checked"],
    ["Merimen logged out during Phase A. Logging in again, then it goes on from where it stopped. (Phase A stopped)", "ev.w.relogin"],
    ["Merimen logged out 3 times in 30 minutes: Phase A is not tried again by itself. Phase A not saved", "ev.w.logoutStop"],
    ["Phase B saved, but the names changed meanwhile. A new Phase B runs once 完成 is pressed on the new names", "ev.w.namesChanged"],
  ];
  for (const [m, key] of cases) {
    assert.equal(eventTr(m).key, key, m);
    for (const l of ["en", "zh", "ms"] as const) assert.ok((DICTS[l] as Record<string, string>)[key], `${l} ${key}`);
    for (const f of eventTr(m).sub ?? []) for (const l of ["en", "zh", "ms"] as const) assert.ok((DICTS[l] as Record<string, string>)[f.key], `${l} ${f.key}`);
  }
  assert.equal(show(cases[0][0]).sub, "Adjuster Report saved · 3 documents uploaded · 78 photos uploaded");
  assert.equal(show(cases[2][0]).sub, "12 parts ticked · Estimate details set");
  assert.equal(show(cases[4][0]).sub, "Parts and labour not ticked · Some fields to check");
  // a failed practice run, a short worker line and the web's own lines are as before
  assert.equal(eventTr("Worker error").key, "ev.w.error");
  assert.equal(eventTr("Reading documents").key, "ev.reading");
});

test("worker lines: what the batch-script worker writes now (2026-12-22), with a title in every language", () => {
  const T = "9 tries over about 12 hours";
  const cases: [string, string, string, string, string][] = [ // line, key, title, facts, mark
    ["Phase A done by the batch scripts. 照片命名台 ready.", "ev.w.saved", "Saved in Merimen", "", "ok"],
    ["Phase A done by the batch scripts. 照片命名台 ready. 1 to check in Merimen before submitting, one line each.", "ev.w.saved", "Saved in Merimen", "", "ok"],
    ["Phase A done by the batch scripts. 照片命名台 ready. Not complete in Merimen yet: documents, photos. 1 to check in Merimen before submitting, one line each.", "ev.w.saved", "Saved in Merimen", "", "ok"],
    // owner 2026-12-23: "when done then it's done": how many findings the case's record holds is for us, the user reads "Done" only
    ["Ready to submit in Merimen by hand (Phase B done by the batch scripts).", "dash.done", "Done", "", "ok"],
    ["Ready to submit in Merimen by hand (Phase B done by the batch scripts). 12 to check in Merimen before submitting, one line each.", "dash.done", "Done", "", "ok"],
    ["Ready to submit in Merimen by hand (Phase B done by the batch scripts). The worker tried these once and went on, check them in Merimen before submitting (2): XX1: a; XX1: b", "dash.done", "Done", "", "ok"],
    ["Phase A test run (TEST=1): Merimen was not changed.", "ev.w.dryA", "Practice run done, nothing saved", "", "ok"],
    ["Phase B test run (TEST=1): the plan was made, Merimen was not changed.", "ev.w.dryB", "Practice run done, nothing saved", "", "ok"],
    ["Phase A paused. Merimen logged out during the batch scripts", "ev.w.relogin", "Merimen logged out, logging in again", "", "note"],
    ["Waiting for Merimen to be logged in again on the worker", "ev.w.relogin", "Merimen logged out, logging in again", "", "note"],
    ["Phase B waits for this account's Chrome on the worker computer", "list.s.chromeFull", "Queued", "", "note"],
    ["Waiting: another case of plate XX1 is being worked on. This case starts by itself once that one is finished", "list.s.chromeCar", "Queued", "", "note"],
    ["Files ready for Phase A", "ev.w.filesReady", "Files ready", "", "ok"],
    ["Case finished", "dash.done", "Done", "", "ok"],
    ["Phase A interrupted (XX1: createpar2 crashed: boom). It runs again by itself from where it stopped.", "ev.w.cutOff", "Interrupted. It runs again by itself", "", "note"],
    ["Phase B interrupted (something broke on our side). It runs again by itself.", "ev.w.cutOff", "Interrupted. It runs again by itself", "", "note"],
    ["Phase B not continued: 完成 was taken back or a photo name changed during the run. ", "ev.w.undone", "", "", "note"],
    [`Phase A stopped on our side after ${T}. STOP: XX1 not created: Merimen did not accept the form: ["Branch is required"]`, "stop.ours", "Stopped on our side", "Tried 9 times", "note"],
    ["Phase A stopped on our side. STOP: XX1 not created: the car make ACME is not in Merimen's list of makes", "stop.ours", "Stopped on our side", "", "note"],
    [`Stopped after ${T}. It will not be tried again by itself.`, "stop.ours", "Stopped on our side", "Tried 9 times", "note"],
    ["Phase A stopped. STOP: XX1 not created: 2 new open cases of this plate since this batch's submit (1, 2) (playbook 02)", "stop.check", "Stopped for a check by us", "", "note"],
    ["Phase A stopped. XX1: Merimen's list has no Adjuster with the name saved on the Details page: correct the name there, then run the case again", "stop.adjuster", "", "", "wait"],
    ["Phase A stopped. STOP: workshop not matched -> ['XX1 FILL ws=no rep=']", "stop.workshop", "Workshop not found in Merimen", "", "wait"],
    ["XX1 pending RC; TAY6075 JPJ SEARCH", "ev.pending", "Waiting for: RC; TAY6075 JPJ SEARCH", "", "wait"],
    ["XX1 pending RC + TAY6075 JPJ SEARCH", "ev.pending", "Waiting for: RC; TAY6075 JPJ SEARCH", "", "wait"], // a row from before
    ["PUTRAJAYA1234 pending RC", "ev.pending", "Waiting for: RC", "", "wait"], // a plate may have 20 letters and digits
    ["Intake stopped: documents still missing", "dash.d.missingAny", "A document is missing.", "", "wait"],
  ];
  for (const [m, key, head, sub, kind] of cases) {
    const got = show(m);
    assert.equal(got.key, key, m);
    if (head) assert.equal(got.head, head, m);
    assert.equal(got.sub, sub, m);
    assert.equal(eventKind(m), kind, m);
    for (const l of ["en", "zh", "ms"] as const) { assert.ok(show(m, l).head, `${l} ${m}`); assert.equal(!!show(m, l).sub, !!sub, `${l} ${m}`); }
  }
  // any stop ends the mark of an older one, also a stop of ours (which asks for nothing and has no question mark itself)
  assert.ok(isWorkerStop(`Phase A stopped on our side after ${T}. x`) && isWorkerStop("Phase A stopped. profile_incomplete (manager)") && !isWorkerStop("Phase A interrupted (x). It runs again by itself from where it stopped."));
});

test("every sentence mac_phase.py and loop.py can put on a case has a title: a new one is never raw English on a Chinese page", () => {
  const src = (f: string) => readFileSync(new URL(`../../../worker/autopilot_worker/${f}`, import.meta.url), "utf8");
  const found = ["mac_phase.py", "loop.py"].flatMap((f) => [...src(f).matchAll(/\bevent=\(?\s*f?"([^"]+)"/g)].map((m) => m[1]))
    .concat([...src("loop.py").matchAll(/^WAIT_[A-Z_]+ = \(?\s*"([^"]+)"/gm)].map((m) => m[1]), [...src("store.py").matchAll(/f"(Stopped after [^"]+)"/g)].map((m) => m[1]))
    .map((s) => s.replace("{LOST_EVENT}", "Merimen logged out during Phase").replace(/\{tried\([^}]*\}/, "9 tries over about 12 hours").replace(/^\{[^}]*\}/, "NCH5773").replaceAll("{phase}", "A").replace(/\{(side|_[^}]*)\}/g, "").replace(/\{[^}]*\}/g, "x"));
  assert.ok(found.length >= 20, `found ${found.length}`);
  for (const line of found) assert.ok(eventTr(line).key, line);
});

test("every sentence the website's own read puts on a case has a title: never raw English on a Chinese page", () => {
  const src = (f: string) => readFileSync(new URL(`./${f}`, import.meta.url), "utf8");
  const SC = "second-check.ts", RD = "read-docs.ts", CF = "case-fixes.ts", SN = "scan-case.ts";
  const ASK = "Please check ${f.label}: first read ${JSON.stringify(a)}, check read ${JSON.stringify(b)} (${where})";
  const rows: [string, string, string, string][] = [ // the file, its words there, the line on the case, what the user reads
    [SC, ASK, `Please check at-fault plate: first read "DCD4004", check read "DCD4O04" (police result)`, `At-fault plate: we used "DCD4004", a second look reads "DCD4O04" (police result)`],
    [SC, ASK, String.raw`Please check claim type (collType): first read "KFK", check read "\"OD\", KFK" (our policy)`, `Claim type: we used "KFK", a second look reads ""OD", KFK" (our policy)`],
    [SC, ASK, `Please check claimant phone: first read "", check read "0123456789" (police report)`, `Claimant phone: not found at first, a second look reads "0123456789" (police report)`],
    [SC, ", the check read was unsure of it: please look", "JPJ log book no. was empty in the first read; filled from the check read (RC), the check read was unsure of it: please look", "JPJ log book no.: hard to read (RC)"],
    [SC, "was empty in the first read; filled from the check read (${f.doc})", "claimant phone was empty in the first read; filled from the check read (police report)", "Claimant phone: taken from police report"],
    [SC, "the first read left the owner empty; the check read of the ${f.doc} says ", `at-fault owner NRIC / company no.: the first read left the owner empty; the check read of the I-SEARCH says "900101115555", used (the same number as the driver's)`, "At-fault owner NRIC / company no.: taken from I-SEARCH"],
    [SC, " is the driver's number or empty; the check read of the ${f.doc} says ", `at-fault owner NRIC / company no.: first read "900101115555" is the driver's number or empty; the check read of the I-SEARCH says "1234567-X", used`, "At-fault owner NRIC / company no.: taken from I-SEARCH"],
    [SC, "Chain collision: claim against ", "Chain collision: claim against TAX9985, police blamed DCD4004 (playbook 01)", "Chain collision: the claim is against TAX9985, the car that hit ours. The police blamed DCD4004"],
    [SC, "Second check: the deciding call did not finish for ", "Second check: the deciding call did not finish for 2 field(s); the first read is kept, please look at them", "The documents were read once: the second look did not finish"],
    [SC, " cannot be changed after the case is saved and the first read fails the code check, so the case waits for a clearer ", "at-fault plate cannot be changed after the case is saved and the first read fails the code check, so the case waits for a clearer police result", "At-fault plate: too unclear to go on, a clearer police result is needed"],
    [SC, "At-fault plate set to ${page}, the plate on the JPJ SEARCH page (first read ", `At-fault plate set to TAX9985, the plate on the JPJ SEARCH page (first read ""); no Keputusan in the bundle (playbook 01)`, "At-fault plate TAX9985, taken from the JPJ SEARCH page"],
    [SC, "No police result (Keputusan) but a JPJ SEARCH page: at-fault = ", "No police result (Keputusan) but a JPJ SEARCH page: at-fault = TAX9985, not pending; police report no., date, time and place from our client's own police report (playbook 01, owner 2026-12-10)", "No Keputusan in the files: the car on the JPJ SEARCH page is the one at fault (TAX9985)"],
    [SC, `"the JPJ SEARCH plate"}, not pending; `, "No police result (Keputusan) but a JPJ SEARCH page: at-fault = the JPJ SEARCH plate, not pending; police report no., date, time and place from our client's own police report (playbook 01, owner 2026-12-10)", "No Keputusan in the files: the car on the JPJ SEARCH page is the one at fault (?)"],
    [RD, "Second check skipped: the reader named no pages to look at", "Second check skipped: the reader named no pages to look at", "The documents were read once: the second look did not finish"],
    [RD, "Second check skipped: it could not run", "Second check skipped: it could not run", "The documents were read once: the second look did not finish"],
    [CF, "${who} insurer written as Merimen names it", "at-fault insurer written as Merimen names it", "At-fault insurer written the way Merimen names it"],
    [SN, "Photo names made again: the documents name another car model", "Photo names made again: the documents name another car model", "Photo names made again: the documents name another car model"],
    [SN, "Photo model started while the documents are read", "Photo model started while the documents are read", "Naming the photos started while the documents are read"],
  ];
  for (const [file, words, line, want] of rows) {
    assert.ok(src(file).includes(words), `${file} no longer says: ${words}`);
    const got = show(line);
    assert.deepEqual([got.head, got.sub, eventKind(line)], [want, "", "note"], line);
    for (const l of ["en", "zh", "ms"] as const) assert.ok(show(line, l).head && !/[{}]/.test(show(line, l).head), `${l} ${line}`);
    for (const l of ["en", "zh", "ms"] as const) assert.doesNotMatch(show(line, l).head, /请|check it|please|sila/i, "it is said, nobody is asked to look"); // owner 2026-12-22
  }
  // a new sentence in the read needs a line above
  assert.deepEqual([SC, RD, CF].map((f) => src(f).match(/\b(?:notes|changes)\.push\(/g)?.length), [8, 3, 1]);
});

test("the batch scripts' own lines and notes stay out of the case's log (English, for us); what has a title and every other step stay in it", () => {
  const own = ["== 5 Adjuster Report", "Rules: 5d314a4", "Prepared: files 2 s (3 fetched, 0 already here), case folder 1 s", "Step 2 plan: head-start plan used (no names changed after Phase A)",
    "Odometer photo read a second time (agent cost US$0.01)", "BNN6055: OK  TOTAL RM9,120.50", `BNN6055 kept the N/R already ticked: ["R Door"]`, "BNN6055: closest match (name) Vios 2019; also close: Vios 2014",
    // what the worker could not settle is kept in the case's record for us and never shown to the user (owner 2026-12-23: "never this, when done then it's done")
    "NOTE BNN6055: final check: NO PRICE Bonnet", "NOTE BNN6055: a sentence nobody mapped yet", "Guessed: colour White (from the photo, Jev 83% sure)", "Step 2 plan to check: price Grille Clips 3 rows",
    `BNN6055 LABOUR NOT TICKED (Merimen took it off, check): ["N Bonnet"]`];
  for (const m of own) for (const step of ["phase_a", "phase_b", "checks"]) assert.ok(scriptLine(step, m), `${step} ${m}`);
  for (const m of ["Trying again", "Trying again: the details were corrected", "Worker error", "Phase A done by the batch scripts. 照片命名台 ready.", "Phase B stopped on our side after 9 tries over about 12 hours. x",
    "Waiting: another case of plate XX1 is being worked on. This case starts by itself once that one is finished", "Ready to submit in Merimen by hand (Phase B done by the batch scripts)."]) assert.ok(!scriptLine("phase_b", m), m);
  for (const step of ["second_check", "read_docs", "photo_model", "upload", "intake"]) assert.ok(!scriptLine(step, "something new"), step);
  // the marks of a pressed Create (the worker's store.py, or the operator by hand) are read by programs only
  assert.ok(scriptLine("create_submitted", "Create pressed in Merimen") && scriptLine("create_cleared", "checked in Merimen: no case"));
});

test("any other long line shows its first sentence only", () => {
  const long = "Something new happened in Merimen today. " + "x".repeat(200);
  assert.deepEqual(eventTr(long), { key: "", raw: "Something new happened in Merimen today." });
  const noStop = "y".repeat(300);
  assert.equal((eventTr(noStop).raw ?? "").length, 100);
});

test("worker lines: review findings (a stop is never shown as done, a practice run never as ticked)", () => {
  const toFix = "Phase B: Estimate details saved. Not submitted, 1 to fix: total RM4,500.00 is below RM6,000";
  assert.deepEqual(show(toFix), { key: "ev.w.toFix", head: "Saved, not submitted: some items to fix", sub: "1 to fix before submit" });
  assert.equal(eventKind(toFix), "wait");
  const dryB = "Phase B dry-run only. Merimen was not changed. Parts and labour, dry run (Merimen not changed): would 12 parts · 0 manual · labour N 2 R 1 Estimate details would set: conditions on 12 part rows, misc 1.";
  assert.deepEqual(show(dryB), { key: "ev.w.dryB", head: "Practice run done, nothing saved", sub: "12 parts planned" });
  const relabel = "Phase B checked. Merimen was not saved (photos were relabelled).";
  assert.deepEqual(show(relabel), { key: "ev.w.checkedPhotos", head: "Checked, photos renamed in Merimen", sub: "" });
  const gaveUp = "Stopped after 3 tries (it waited 30 s, 2 min and 10 min in between). It will not be tried again by itself.";
  assert.deepEqual(show(gaveUp), { key: "stop.ours", head: "Stopped on our side", sub: "Tried 3 times" });
  assert.equal(eventKind("Phase A blocked: insurer"), "fail");
  const locked = "Merimen 已锁定此账号。请先等 Merimen 解锁（或请 Merimen 解锁），确认能登录后再到「连接」页更新登录信息；我们不会再自动尝试。 / Merimen locked this account. Wait until Merimen unlocks it (or ask Merimen to), check that the login works, then update it on the Connection page. We will not try again automatically.";
  for (const l of ["en", "zh", "ms"] as const) assert.ok(show(locked, l).sub.length <= 100, show(locked, l).sub);
});
