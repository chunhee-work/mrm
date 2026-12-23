// Needs a LOCAL Postgres with the migrations applied (as CI). Skipped otherwise.
// What the closed case page asks a person to look at in Merimen, and which lines of the closed list say so.
import test from "node:test";
import assert from "node:assert/strict";

const local = /@(localhost|127\.0\.0\.1)[:/]/.test(process.env.DATABASE_URL ?? "");
const opts = { skip: local ? false : "needs a local Postgres" };
const READY = "Ready to submit in Merimen by hand (Phase B done by the batch scripts).";
let seq = 0;

/** one finished case; each run is one write, so its rows share their time. A row is the worker's (phase_b), or [step, message] of the website's read */
async function mk(...runs: (string | [string, string])[][]) {
  const { db, schema } = await import("../src/db");
  const tag = `${Date.now()}_${++seq}`, orgId = `org_cn_${tag}`, id = `cn_${tag}`;
  await db.insert(schema.organizations).values({ id: orgId, name: "T" });
  await db.insert(schema.cases).values({ id, orgId, plate: "BNN6055", status: "done" } as never);
  for (const [i, rows] of runs.entries()) {
    const at = new Date(Date.now() - 60_000 * (runs.length - i)); // taken once: the rows of one run share it to the millisecond
    await db.insert(schema.caseEvents).values(rows.map((r) => ({ caseId: id, step: typeof r === "string" ? "phase_b" : r[0], message: typeof r === "string" ? r : r[1], at })) as never);
  }
  return id;
}

test("the closed case page lists the notes of the last finished run, then what Phase A worked out", opts, async () => {
  const { checksOf, toCheck } = await import("../src/lib/case-notes-server");
  const guess = "Guessed: claimant city Kajang (from the postcode)";
  const id = await mk(
    ["Guessed: odometer 0 (no reading from the dashboard photo: check it)", "Phase A interrupted (something broke on our side). It runs again by itself."], // a run that did not finish
    ["== 5 report", guess, "NOTE BNN6055: the narratives (500-540) were not confirmed: check this in Merimen before submitting", "Phase A done by the batch scripts. 照片命名台 ready. 1 to check in Merimen before submitting, one line each."],
    ["NOTE BNN6055: final check: NO PRICE Bonnet", `${READY} 1 to check in Merimen before submitting, one line each.`], // 完成 was pressed again after this one
    ["== 9 finish", "Step 2 plan to check: price Grille Clips 3 rows", "NOTE BNN6055: final check: NO PRICE Fender LH", "NOTE BNN6055: final check: NO PRICE Grille", `${READY} 2 to check in Merimen before submitting, one line each.`],
    ["The case's files were removed from this computer"],
  );
  assert.deepEqual(await checksOf(id), [
    { key: "note.doubt", vars: { text: "price Grille Clips 3 rows" } },
    { key: "note.price", vars: { parts: "Fender LH, Grille" } },
    { key: "note.guess", vars: { parts: "claimant city Kajang (from the postcode)" } },
  ]);
  assert.deepEqual([...(await toCheck([id]))], [id]);
});

test("a clean last run asks for nothing and is not marked in the list, also with doubts and guesses only", opts, async () => {
  const { checksOf, toCheck } = await import("../src/lib/case-notes-server");
  const clean = await mk(["NOTE BNN6055: final check: NO PRICE Bonnet", `${READY} 1 to check in Merimen before submitting, one line each.`], ["== 9 finish", READY]);
  const doubts = await mk(["Guessed: labour type 4 DR|SALOON (from the model)", "Phase A done by the batch scripts. 照片命名台 ready."], ["Step 2 plan to check: price Grille Clips 3 rows", READY]);
  const none = await mk(["Phase A stopped. x"]);
  assert.deepEqual(await checksOf(clean), []);
  assert.deepEqual((await checksOf(doubts)).map((x) => x.key), ["note.doubt", "note.guess"]);
  assert.deepEqual(await checksOf(none), []);
  assert.equal((await toCheck([clean, doubts, none])).size, 0);
  assert.equal((await toCheck([])).size, 0);
});

test("what a second look at the documents reads another way is listed on the finished case and marks it in the list, also when the worker's run was clean", opts, async () => {
  const { checksOf, toCheck } = await import("../src/lib/case-notes-server");
  const read: [string, string] = ["read_docs", "Reading documents"];
  const plate = (b: string): [string, string] => ["second_check", `Please check at-fault plate: first read "DCD4004", check read "${b}" (police result)`];
  const jev = (says: string): [string, string] => ["jev_check", `Jev check: at-fault insurer "LONPAC INS": Jev says ${says}, our rules say Lonpac Insurance Bhd`];
  const guess = "Guessed: labour type 4 DR|SALOON (from the model)";
  const id = await mk(
    [read], [plate("DCD4O0A")], [jev("AIG Malaysia")],      // the first read: what it doubted was read again
    [read], [plate("DCD4O04"), ["second_check", "claimant phone was empty in the first read; filled from the check read (police report)"]], [jev("Liberty General Insurance")],
    [guess, "Phase A done by the batch scripts. 照片命名台 ready."],
    [["jev_check", "Jev check: no RC page found in the files"]],
    ["NOTE BNN6055: final check: NO PRICE Bonnet", `${READY} 1 to check in Merimen before submitting, one line each.`],
  );
  assert.deepEqual(await checksOf(id), [
    { key: "note.price", vars: { parts: "Bonnet" } },
    { key: "ev.jevNoRc" },
    { key: "ev.jevAt", vars: { text: "LONPAC INS", jev: "Liberty General Insurance", mine: "Lonpac Insurance Bhd" } }, // one line for one insurer: the newest answer
    { key: "note.read", vars: { what: "At-fault plate", a: "DCD4004", b: "DCD4O04", doc: "police result" } },
    { key: "note.guess", vars: { parts: "labour type 4 DR|SALOON (from the model)" } },
  ]);
  const clean = await mk([read], [plate("DCD4O04")], [READY]);
  const settled = await mk([read], [plate("DCD4O04")], [read], [["second_check", "At-fault plate set to TAX9985, the plate on the JPJ SEARCH page (first read \"\"); no Keputusan in the bundle (playbook 01)"]], [READY]);
  assert.deepEqual((await checksOf(clean)).map((x) => x.key), ["note.read"]);
  assert.deepEqual(await checksOf(settled), []);
  assert.deepEqual([...(await toCheck([id, clean, settled]))].sort(), [id, clean].sort());
});
