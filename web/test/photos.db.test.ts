// Database tests of the photo naming desk (plan #9, section H). They need a LOCAL Postgres with the migrations applied:
//   DATABASE_URL=postgres://…@localhost:5432/… PHOTO_STORE_DIR=/tmp/… npm test
// Without a localhost DATABASE_URL every test here is skipped (CI has no database).
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync, existsSync } from "node:fs";
for (const k of ["R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"]) delete process.env[k]; // the stubbed Vercel store only
import { tmpdir } from "node:os";
import path from "node:path";

const local = /@(localhost|127\.0\.0\.1)[:/]/.test(process.env.DATABASE_URL ?? "");
if (local && !process.env.PHOTO_STORE_DIR) process.env.PHOTO_STORE_DIR = mkdtempSync(path.join(tmpdir(), "photos-"));
const opts = { skip: local ? false : "needs a local Postgres (DATABASE_URL on localhost)" };
const store = () => process.env.PHOTO_STORE_DIR!;
const fileOf = (p: string) => path.join(store(), p.replace(/[\\/]/g, "__"));

async function kit() {
  const { db, schema } = await import("../src/db");
  const { sql, eq } = await import("drizzle-orm");
  const s = await import("../src/lib/photos/server");
  return { db, schema, sql, eq, s };
}
let seq = 0;
async function newCase(status = "naming", photos = 0, org?: string) {
  const { db, schema } = await kit();
  const orgId = org ?? `org_${Date.now()}_${++seq}`;
  const id = `case_${Date.now()}_${++seq}`;
  if (!org) await db.insert(schema.organizations).values({ id: orgId, name: "Test" });
  await db.insert(schema.cases).values({ id, orgId, plate: "TST1234", status, carModel: "TEST CAR 1.5" });
  if (photos) {
    await db.insert(schema.casePhotos).values(Array.from({ length: photos }, (_, i) => ({
      caseId: id, position: i, origN: i + 1, srcName: `IMG_${i + 1}.jpg`,
      blobPath: `${orgId}/${id}/photos/h${i}-f-IMG_${i + 1}.jpg`, thumbPath: `${orgId}/${id}/photos/h${i}-s-IMG_${i + 1}.jpg`,
    })));
  }
  const c = (await (await kit()).s.caseInOrg(orgId, id))!;
  return { orgId, id, c };
}
const rows = async (caseId: string) => {
  const { db, schema, eq } = await kit();
  return (await db.select().from(schema.casePhotos).where(eq(schema.casePhotos.caseId, caseId))).sort((a, b) => a.position - b.position);
};
const caseNow = async (orgId: string, id: string) => (await (await kit()).s.caseInOrg(orgId, id))!;
const named = { modelName: "Bonnet", confidence: 0.95, alts: ["Front Bumper"], how: "model" };

test("claim: two callers at the same moment get different photos, in display order", opts, async () => {
  const { s } = await kit();
  const { id } = await newCase("naming", 12);
  const [a, b] = await Promise.all([s.claimSlice(id), s.claimSlice(id)]);
  const ids = [...a, ...b].map((x) => x.id);
  assert.equal(new Set(ids).size, ids.length, "no photo was taken twice");
  assert.equal(ids.length, 12);
  assert.deepEqual(await s.claimSlice(id), []);
  assert.equal(await s.pendingCount(id), 12); // running still counts as not finished
});

test("claim: a photo stuck in 'running' for over 6 minutes is taken again, and the late first answer is ignored", opts, async () => {
  const { s, db, sql } = await kit();
  const { id } = await newCase("naming", 2);
  const first = await s.claimSlice(id);
  await db.execute(sql`UPDATE case_photos SET claimed_at = now() - interval '5 minutes' WHERE case_id = ${id}`);
  assert.deepEqual(await s.claimSlice(id), [], "5 minutes: not yet");
  await db.execute(sql`UPDATE case_photos SET claimed_at = now() - interval '7 minutes' WHERE case_id = ${id}`);
  const second = await s.claimSlice(id);
  assert.equal(second.length, 2);
  assert.equal(await s.writeName(first[0], { ...named, modelName: "Front Bumper" }), false, "the late answer must not land");
  const again = second.find((x) => x.id === first[0].id)!;
  assert.equal(await s.writeName(again, named), true);
  assert.equal(await s.writeName(again, { ...named, modelName: "Grille Front" }), false, "an answered photo is not written twice");
  const r = (await rows(id)).find((x) => x.id === first[0].id)!;
  assert.equal(r.modelName, "Bonnet");
  assert.equal(r.nameState, "named");
  await s.writeFailed(second.filter((x) => x.id !== first[0].id), "name-photos: 529");
  assert.equal((await rows(id)).find((x) => x.id !== first[0].id)!.nameState, "failed");
});

test("reorder between two slices: the next slice follows the new order and named photos are not touched", opts, async () => {
  const { s } = await kit();
  const { id, c } = await newCase("naming", 12);
  const first = await s.claimSlice(id);
  for (const x of first) await s.writeName(x, named);
  const before = await rows(id);
  const ids = before.map((r) => r.id);
  const lastFour = ids.slice(8).reverse();
  const r = await s.reorderPhotos(c, [...ids.slice(0, 8), ...lastFour], 0);
  assert.equal(r.status, 200);
  const next = await s.claimSlice(id, 2);
  assert.deepEqual(next.map((x) => x.id).sort(), lastFour.slice(0, 2).sort());
  const after = await rows(id);
  assert.equal(after.filter((x) => x.nameState === "named" && x.modelName === "Bonnet").length, 8);
});

test("rename: a stale version gets 409 with the current row; same as the suggestion means restore", opts, async () => {
  const { s } = await kit();
  const { id, c } = await newCase("naming", 1);
  const [cl] = await s.claimSlice(id);
  await s.writeName(cl, named);
  const p = (await rows(id))[0];
  const a = await s.renamePhoto(c, p.id, "  grille   front ", 0);
  assert.equal(a.status, 200);
  assert.equal((a.body.photo as { finalName: string }).finalName, "Grille Front");
  const b = await s.renamePhoto(c, p.id, "Front Bumper", 0); // the other tab still has version 0
  assert.equal(b.status, 409);
  assert.equal((b.body.photo as { finalName: string; version: number }).finalName, "Grille Front");
  assert.equal((b.body.photo as { version: number }).version, 1);
  const r = await s.renamePhoto(c, p.id, "bonnet", 1);
  assert.equal((r.body.photo as { finalName: string | null }).finalName, null);
  assert.equal((await s.renamePhoto(c, p.id, "x".repeat(121), 2)).status, 400);
  assert.equal((await s.renamePhoto(c, 999_999_999, "Bonnet", 0)).status, 404);
});

test("done: sets the tick and moves waiting_user/naming to phase_b; any edit takes it away again", opts, async () => {
  const { s } = await kit();
  const { orgId, id, c } = await newCase("waiting_user", 2);
  assert.equal((await s.setDone(c, true)).body.reason, "naming");
  for (const x of await s.claimSlice(id)) await s.writeName(x, named);
  const d = await s.setDone(c, true);
  assert.deepEqual([d.status, d.body.status], [200, "phase_b"]);
  let now = await caseNow(orgId, id);
  assert.ok(now.photosDoneAt);
  assert.ok((await rows(id)).every((r) => r.confirmed));
  const p = (await rows(id))[0];
  await s.renamePhoto(now, p.id, "Front Bumper", p.version);
  now = await caseNow(orgId, id);
  assert.equal(now.photosDoneAt, null);
  assert.equal(now.status, "waiting_user");
  assert.ok((await rows(id)).every((r) => !r.confirmed));
});

test("rename: a name confirmed as it stood counts as a save, and never takes Done back", opts, async () => {
  const { s } = await kit();
  const { orgId, id, c } = await newCase("waiting_user", 1);
  for (const x of await s.claimSlice(id)) await s.writeName(x, named);
  const p = (await rows(id))[0];
  const a = await s.renamePhoto(c, p.id, null, 0); // Enter on the model's own name: stored as no name of the user's, counted
  assert.deepEqual([a.status, (a.body.photo as { finalName: string | null }).finalName, (a.body.photo as { version: number }).version, a.body.done], [200, null, 1, false]);
  await s.setDone(await caseNow(orgId, id), true);
  const b = await s.renamePhoto(await caseNow(orgId, id), p.id, "bonnet", 1); // another tab, Done pressed meanwhile
  assert.deepEqual([b.status, b.body.done], [200, true]);
  const now = await caseNow(orgId, id);
  assert.ok(now.photosDoneAt, "nothing changed: Done stays");
  assert.equal(now.status, "phase_b");
  assert.equal((await s.renamePhoto(now, p.id, "Front Bumper", 2)).body.done, false, "a new name takes it back");
  assert.equal((await caseNow(orgId, id)).photosDoneAt, null);
});

test("done: a case past Phase B ('checking', 'done', or paused for a Merimen login after it) refuses every edit, so its 完成 is never taken away for good", opts, async () => {
  const { s, db, schema, eq } = await kit();
  for (const status of ["checking", "done", "waiting_user"]) {
    const { orgId, id } = await newCase("naming", 1);
    for (const x of await s.claimSlice(id)) await s.writeName(x, named);
    await s.setDone(await caseNow(orgId, id), true);
    await db.update(schema.cases).set({ status }).where(eq(schema.cases.id, id));
    // the worker queues `checks` as Phase B ends; a login problem then moves the case back to waiting_user
    if (status === "waiting_user") await db.insert(schema.jobs).values({ caseId: id, step: "checks", state: "paused" });
    const extra = await s.addExtra(await caseNow(orgId, id), "Bumper Clips");
    assert.deepEqual([extra.status, extra.body.error], [409, "status"]);
    const p = (await rows(id))[0];
    const c = await caseNow(orgId, id);
    const blobPath = `${orgId}/${id}/photos/late-f-IMG.jpg`, thumbPath = `${orgId}/${id}/photos/late-s-IMG.jpg`;
    for (const r of [
      await s.renamePhoto(c, p.id, "Front Bumper", p.version),
      await s.reorderPhotos(c, [p.id], c.photosRev),
      await s.removeExtra(c, 1),
      await s.registerPhotos(c, orgId, [{ blobPath, thumbPath, name: "late.jpg", size: 4, hash: null }]),
      await s.setDone(c, false),
      await s.setDone(c, true),
    ]) assert.deepEqual([r.status, r.body.error], [409, "status"]);
    assert.deepEqual(await s.noteUpload(c, orgId, blobPath, null), { ok: false, reason: "status" });
    const now = await caseNow(orgId, id);
    assert.equal(now.status, status);
    assert.notEqual(now.photosDoneAt, null, "the tick stays");
    assert.equal((await rows(id))[0].finalName, null);
    assert.ok((await rows(id)).every((r) => r.confirmed));
  }
});

test("done: a checks job that failed for good leaves the desk open again, so 完成 can be pressed again", opts, async () => {
  const { s, db, schema, eq } = await kit();
  const { orgId, id } = await newCase("naming", 1);
  for (const x of await s.claimSlice(id)) await s.writeName(x, named);
  await db.update(schema.cases).set({ status: "waiting_user" }).where(eq(schema.cases.id, id));
  await db.insert(schema.jobs).values({ caseId: id, step: "checks", state: "failed" });
  assert.equal((await s.setDone(await caseNow(orgId, id), true)).status, 200);
  const p = (await rows(id))[0];
  assert.equal((await s.renamePhoto(await caseNow(orgId, id), p.id, "Fender LH", p.version)).status, 200);
});

test("done: 完成 cannot be pressed while a document is read or after a failed read; those cases stay editable", opts, async () => {
  const { s, db, schema, eq } = await kit();
  for (const status of ["reading", "failed"]) {
    const { orgId, id } = await newCase("naming", 1);
    for (const x of await s.claimSlice(id)) await s.writeName(x, named);
    await db.update(schema.cases).set({ status }).where(eq(schema.cases.id, id));
    const c = await caseNow(orgId, id);
    const r = await s.setDone(c, true);
    assert.deepEqual([r.status, r.body.error], [409, "status"], status);
    const p = (await rows(id))[0];
    assert.equal((await s.renamePhoto(c, p.id, "Front Bumper", p.version)).status, 200, status);
  }
});

test("done: other statuses are left alone; a failed photo blocks until it is named by hand", opts, async () => {
  const { s } = await kit();
  const { orgId, id, c } = await newCase("pending_doc", 2);
  const cl = await s.claimSlice(id);
  await s.writeName(cl[0], named);
  await s.writeFailed([cl[1]], "name-photos: 500");
  const blocked = await s.setDone(c, true);
  assert.deepEqual([blocked.status, blocked.body.reason, blocked.body.count], [409, "unnamed", 1]);
  const failed = (await rows(id)).find((r) => r.nameState === "failed")!;
  await s.renamePhoto(c, failed.id, "Front Bumper", failed.version);
  const ok = await s.setDone(await caseNow(orgId, id), true);
  assert.deepEqual([ok.status, ok.body.status], [200, "pending_doc"]);
  assert.equal((await rows(id)).find((r) => r.id === failed.id)!.nameState, "failed", "kept for the record");
  assert.equal((await s.setDone(await newCase("naming", 0).then((x) => x.c), true)).body.reason, "empty");
});

test("reorder: must be a permutation; the second writer on an old order gets 409; renames are independent", opts, async () => {
  const { s } = await kit();
  const { orgId, id, c } = await newCase("naming", 3);
  const ids = (await rows(id)).map((r) => r.id);
  assert.equal((await s.reorderPhotos(c, [ids[0], ids[1]], 0)).status, 409);
  assert.equal((await s.reorderPhotos(c, [ids[0], ids[1], 5], 0)).status, 409);
  const a = await s.reorderPhotos(c, [ids[2], ids[0], ids[1]], 0);
  assert.deepEqual([a.status, a.body.rev], [200, 1]);
  assert.equal((await s.reorderPhotos(c, [ids[1], ids[0], ids[2]], 0)).status, 409, "tab B still had rev 0");
  assert.deepEqual((await rows(id)).map((r) => r.id), [ids[2], ids[0], ids[1]]);
  const r = await s.renamePhoto(await caseNow(orgId, id), ids[0], "Bonnet", 0); // version of a photo is not touched by a reorder
  assert.equal(r.status, 200);
  assert.deepEqual((await rows(id)).map((x) => x.origN), [3, 1, 2], "upload numbers never change");
});

test("extras: the same name twice is one chip; deleting twice is fine; names are cleaned", opts, async () => {
  const { s, db, schema, eq } = await kit();
  const { id, c } = await newCase("naming", 0);
  const [a, b] = await Promise.all([s.addExtra(c, "bumper clips"), s.addExtra(c, "  Bumper   Clips ")]);
  assert.equal(a.status, 200);
  assert.equal((a.body.extra as { id: number }).id, (b.body.extra as { id: number }).id);
  assert.equal((await s.addExtra(c, "")).status, 400);
  const list = await db.select().from(schema.caseExtras).where(eq(schema.caseExtras.caseId, id));
  assert.equal(list.length, 1);
  assert.equal((await s.removeExtra(c, list[0].id)).status, 200);
  assert.equal((await s.removeExtra(c, list[0].id)).status, 200);
  const other = await newCase("naming", 0);
  const x = await s.addExtra(other.c, "Bonnet");
  await s.removeExtra(c, (x.body.extra as { id: number }).id); // another case's chip is not ours to remove
  assert.equal((await db.select().from(schema.caseExtras).where(eq(schema.caseExtras.caseId, other.id))).length, 1);
});

test("extras: a part that changes nothing leaves 完成 alone; a real change takes it back; a case holds at most MAX_EXTRAS", opts, async () => {
  const { s, db, schema, eq } = await kit();
  const { MAX_EXTRAS } = await import("../src/lib/photos/rules");
  const { orgId, id, c } = await newCase("waiting_user", 1);
  await nameAll(id, ["Bonnet"]);
  const first = await s.addExtra(c, "Bumper Clips");
  assert.equal(first.body.changed, true);
  const extraId = (first.body.extra as { id: number }).id;
  assert.equal((await s.setDone(c, true)).status, 200);
  const same = await s.addExtra(await caseNow(orgId, id), "bumper clips"); // already there
  assert.deepEqual([same.status, same.body.changed, (same.body.extra as { id: number }).id], [200, false, extraId]);
  assert.equal((await s.removeExtra(await caseNow(orgId, id), 999_999_999)).body.changed, false); // not there
  let now = await caseNow(orgId, id);
  assert.ok(now.photosDoneAt && now.photosSnapshot, "nothing changed: still done, with its fingerprint");
  assert.equal((await s.removeExtra(now, extraId)).body.changed, true);
  now = await caseNow(orgId, id);
  assert.deepEqual([now.photosDoneAt, now.photosSnapshot], [null, null], "a part removed: 完成 is taken back");
  assert.equal((await s.addExtra(now, "x".repeat(121))).status, 400);

  await db.insert(schema.caseExtras).values(Array.from({ length: MAX_EXTRAS }, (_, i) => ({ caseId: id, name: `Part ${i}` })));
  const over = await s.addExtra(now, "One Too Many");
  assert.deepEqual([over.status, over.body.error], [400, "limit"]);
  assert.equal((await s.addExtra(now, "part 3")).status, 200, "a part that is already there is still fine when the case is full");
  assert.equal((await db.select().from(schema.caseExtras).where(eq(schema.caseExtras.caseId, id))).length, MAX_EXTRAS);
});

test("done: 完成 and its fingerprint are written together, and the fingerprint is of the names as they are at that moment", opts, async () => {
  const { s, db, schema, eq } = await kit();
  const { snapshotOf } = await import("../src/lib/photos/snapshot");
  const { orgId, id, c } = await newCase("waiting_user", 2);
  await nameAll(id, ["Bonnet", "Grille"]);
  await s.addExtra(c, "Bumper Clips");
  const d = await s.setDone(c, true);
  assert.deepEqual([d.status, d.body.status], [200, "phase_b"]);
  const now = await caseNow(orgId, id);
  const rs = await rows(id);
  assert.equal(now.photosSnapshot, snapshotOf(rs.map((r) => ({ id: r.id, name: r.finalName ?? r.modelName })), ["Bumper Clips"]));
  assert.ok(rs.every((r) => r.confirmed));
  // renames racing with 完成: whatever the order, a case that is done always carries the fingerprint of its current names
  for (let i = 0; i < 8; i++) {
    const x = await newCase("waiting_user", 3);
    await nameAll(x.id, ["Bonnet", "Grille", "Fender LH"]);
    const before = await rows(x.id);
    await Promise.all([s.setDone(x.c, true), s.renamePhoto(x.c, before[0].id, `Cowl Panel`, before[0].version), s.addExtra(x.c, `Clip ${i}`)]);
    const after = await caseNow(x.orgId, x.id);
    if (!after.photosDoneAt) { assert.equal(after.photosSnapshot, null); continue; }
    const ph = await rows(x.id);
    const ex = (await db.select().from(schema.caseExtras).where(eq(schema.caseExtras.caseId, x.id))).map((e) => e.name);
    assert.equal(after.photosSnapshot, snapshotOf(ph.map((r) => ({ id: r.id, name: r.finalName ?? r.modelName })), ex), "done with a fingerprint of other names");
  }
});

test("access: a case of another organisation does not exist for you, and neither do its photos", opts, async () => {
  const { s, db, schema, eq } = await kit();
  const mine = await newCase("naming", 1);
  const theirs = await newCase("naming", 1);
  assert.equal(await s.caseInOrg(mine.orgId, theirs.id), null);
  const theirPhoto = (await rows(theirs.id))[0];
  assert.equal(await s.photoPathOf(mine.c, theirPhoto.id, "s"), null);
  assert.equal((await s.renamePhoto(mine.c, theirPhoto.id, "Bonnet", 0)).status, 404);
  const myPhoto = (await rows(mine.id))[0];
  assert.ok((await s.photoPathOf(mine.c, myPhoto.id, "s"))!.includes("-s-"));
  assert.ok((await s.photoPathOf(mine.c, myPhoto.id, "full"))!.includes("-f-"));
  // membership is read from the database on every request (session.ts): a removed member has no organisation left
  await db.insert(schema.user).values({ id: `u_${mine.id}`, name: "T", email: `${mine.id}@test.invalid` });
  await db.insert(schema.memberships).values({ orgId: mine.orgId, userId: `u_${mine.id}` });
  await db.delete(schema.memberships).where(eq(schema.memberships.userId, `u_${mine.id}`));
  assert.equal((await db.select().from(schema.memberships).where(eq(schema.memberships.userId, `u_${mine.id}`))).length, 0);
});

test("upload: only noted, existing files are registered; identical files are skipped; strays can be discarded", opts, async () => {
  const { s, db, schema, eq } = await kit();
  const { orgId, id, c } = await newCase("uploaded", 0);
  const hash = (ch: string) => ch.repeat(64);
  const mk = async (tag: string, h: string | null, note = true, file = true) => {
    const blobPath = `${orgId}/${id}/photos/${tag}-f-IMG.jpg`, thumbPath = `${orgId}/${id}/photos/${tag}-s-IMG.jpg`;
    for (const p of [blobPath, thumbPath]) {
      if (note) assert.deepEqual(await s.noteUpload(c, orgId, p, h), { ok: true });
      if (file) writeFileSync(fileOf(p), "jpeg");
    }
    return { blobPath, thumbPath, name: `${tag}.jpg`, size: 4, hash: h };
  };
  const a = await mk("aaa", hash("a")), b = await mk("bbb", hash("b"));
  const noNote = await mk("ccc", hash("c"), false), noFile = await mk("ddd", hash("d"), true, false);
  const r = await s.registerPhotos(c, orgId, [a, b, noNote, noFile, { blobPath: "other/x/photos/1", thumbPath: "y", name: "evil.jpg", size: 1 }]);
  assert.equal(r.status, 200);
  assert.deepEqual((r.body.added as { srcName: string; origN: number }[]).map((p) => [p.srcName, p.origN]), [["aaa.jpg", 1], ["bbb.jpg", 2]]);
  assert.deepEqual((r.body.rejected as string[]).sort(), ["ccc.jpg", "ddd.jpg", "evil.jpg"]);
  assert.equal((await caseNow(orgId, id)).status, "uploaded", "adding photos never moves the case");
  assert.equal((await db.select().from(schema.caseFiles).where(eq(schema.caseFiles.caseId, id))).length, 2);

  // the same bytes again under another file name: refused before upload, and skipped at registration
  assert.deepEqual(await s.noteUpload(c, orgId, `${orgId}/${id}/photos/zzz-f-COPY.jpg`, hash("a")), { ok: false, reason: "duplicate" });
  assert.deepEqual(await s.noteUpload(c, orgId, a.blobPath, null), { ok: false, reason: "taken" }, "a stored photo is never replaced");
  assert.deepEqual(await s.noteUpload(c, orgId, `other/${id}/photos/x`, null), { ok: false, reason: "path" });
  // the same entry twice in one request: one photo, and its files stay
  const twice = await mk("fff", hash("f"));
  const rt = await s.registerPhotos(await caseNow(orgId, id), orgId, [twice, twice]);
  assert.deepEqual([(rt.body.added as unknown[]).length, rt.body.duplicates], [1, ["fff.jpg"]]);
  assert.ok(existsSync(fileOf(twice.blobPath)) && existsSync(fileOf(twice.thumbPath)), "the kept photo's files are not cleaned up");

  const e = await mk("eee", null);
  const dup = { ...e, hash: hash("b") };
  const r2 = await s.registerPhotos(await caseNow(orgId, id), orgId, [dup]);
  assert.deepEqual([(r2.body.added as unknown[]).length, r2.body.duplicates], [0, ["eee.jpg"]]);
  assert.ok(!existsSync(fileOf(e.blobPath)), "the identical file's blob is not kept");
  assert.equal((await rows(id)).length, 3);

  // discard
  const stray = `${orgId}/${id}/photos/stray-s-IMG.jpg`;
  await s.noteUpload(c, orgId, stray, null);
  writeFileSync(fileOf(stray), "jpeg");
  const otherCase = await newCase("naming", 0, orgId);
  const d = await s.discardPaths(c, orgId, [stray, a.blobPath, `${orgId}/${otherCase.id}/photos/x-f-IMG.jpg`, `${orgId}/${id}/photos/../x`]);
  assert.deepEqual(d.body.deleted, [stray]);
  assert.equal((d.body.rejected as string[]).length, 3);
  assert.ok(existsSync(fileOf(a.blobPath)), "a registered photo cannot be discarded");
  assert.deepEqual((await s.discardPaths(c, orgId, [stray])).body.deleted, [stray], "discarding again is a success");
  assert.equal((await s.registerPhotos(c, orgId, [])).status, 400);
  assert.equal((await s.registerPhotos(c, orgId, Array(41).fill(a))).status, 400);
});

test("upload near the cap: the photos that still fit go in, the rest are named as over the limit and not kept (review r27)", opts, async () => {
  const { s } = await kit();
  const { MAX_PHOTOS } = await import("../src/lib/photos/rules");
  const { orgId, id, c } = await newCase("uploaded", MAX_PHOTOS - 2);
  const mk = async (tag: string) => {
    const blobPath = `${orgId}/${id}/photos/${tag}-f-IMG.jpg`, thumbPath = `${orgId}/${id}/photos/${tag}-s-IMG.jpg`;
    for (const p of [blobPath, thumbPath]) { await s.noteUpload(c, orgId, p, null); writeFileSync(fileOf(p), "jpeg"); }
    return { blobPath, thumbPath, name: `${tag}.jpg`, size: 4, hash: null };
  };
  const items = [await mk("cap1"), await mk("cap2"), await mk("cap3"), await mk("cap4")];
  const r = await s.registerPhotos(c, orgId, items);
  assert.equal(r.status, 200);
  assert.deepEqual((r.body.added as { srcName: string }[]).map((p) => p.srcName), ["cap1.jpg", "cap2.jpg"], "the first ones, in file order");
  assert.deepEqual(r.body.limited, ["cap3.jpg", "cap4.jpg"]);
  assert.ok(!existsSync(fileOf(items[2].blobPath)) && existsSync(fileOf(items[0].blobPath)), "only the refused photos' files go");
  const full = await s.registerPhotos(await caseNow(orgId, id), orgId, [await mk("cap5")]);
  assert.deepEqual([full.status, full.body.limited], [200, ["cap5.jpg"]], "a full case refuses every new photo by name");
});

test("cleanup: an upload never registered is removed after a day; a fresh one stays", opts, async () => {
  const { s, db, schema, sql, eq } = await kit();
  const { orgId, id, c } = await newCase("naming", 0);
  const old = `${orgId}/${id}/photos/old-f-IMG.jpg`, fresh = `${orgId}/${id}/photos/new-f-IMG.jpg`;
  for (const p of [old, fresh]) { await s.noteUpload(c, orgId, p, null); writeFileSync(fileOf(p), "jpeg"); }
  await db.execute(sql`UPDATE photo_uploads SET created_at = now() - interval '25 hours' WHERE path = ${old}`);
  assert.deepEqual(await s.sweepUploads(id), { removed: 1, failed: 0 });
  assert.ok(!existsSync(fileOf(old)));
  assert.ok(existsSync(fileOf(fresh)));
  assert.deepEqual((await db.select().from(schema.photoUploads).where(eq(schema.photoUploads.caseId, id))).map((r) => r.path), [fresh]);
});

test("cost cap: when the case has used its budget no photo is sent, the rest are marked and can be named by hand", opts, async () => {
  const { db, schema } = await kit();
  const { runSlice } = await import("../src/lib/photos/name-photos");
  const { orgId, id, c } = await newCase("naming", 3);
  await db.insert(schema.llmCalls).values({ requestId: `req_${id}`, caseId: id, purpose: "name_photos", model: "claude-opus-5-5", costUsd: "3.00000000" });
  const out = await runSlice(c);
  assert.deepEqual(out, { claimed: 0, named: 0, failed: 3, remaining: 0, capped: true });
  const r = await rows(id);
  assert.ok(r.every((x) => x.nameState === "failed" && x.nameError === "cost limit reached"));
  const { s } = await kit();
  for (const x of r) await s.renamePhoto(c, x.id, "Bonnet", x.version);
  assert.equal((await s.setDone(await caseNow(orgId, id), true)).status, 200);
});

test("cost cap: only naming calls count, not the document read of the case", opts, async () => {
  const { s, db, schema } = await kit();
  const { id } = await newCase("naming", 1);
  await db.insert(schema.usage).values({ caseId: id, costUsd: "5.0000" }); // the document read, in the old ledger
  await db.insert(schema.llmCalls).values([
    { requestId: `rd_${id}`, caseId: id, purpose: "read_docs", model: "claude-opus-5-5", costUsd: "5.00000000" },
    { requestId: `np_${id}`, caseId: id, purpose: "name_photos", model: "claude-opus-5-5", costUsd: "0.25000000" },
  ]);
  assert.equal(await s.spentUsd(id), 0.25);
});

test("PHOTO_WORKER: only photos the on-site model failed on are sent to Claude again, not Claude's own failures", opts, async () => {
  const { s } = await kit();
  const { id } = await newCase("naming", 2);
  const [a, b] = await s.claimSlice(id);
  await s.writeFailed([a], "worker: timeout");
  await s.writeFailed([b], "name-photos: 529");
  await s.retryWorkerFailed(id);
  const r = await rows(id);
  assert.deepEqual(r.map((x) => [x.id, x.nameState]), [[a.id, "pending"], [b.id, "failed"]]);
});

test("register: a retry of the same photo is a success: it comes back as added, once, and nothing is stored twice", opts, async () => {
  const { s, db, schema, eq } = await kit();
  const { orgId, id, c } = await newCase("naming", 0);
  const blobPath = `${orgId}/${id}/photos/rt1-f-IMG.jpg`, thumbPath = `${orgId}/${id}/photos/rt1-s-IMG.jpg`;
  for (const p of [blobPath, thumbPath]) { await s.noteUpload(c, orgId, p, null); writeFileSync(fileOf(p), "jpeg"); }
  const item = { blobPath, thumbPath, name: "rt1.jpg", size: 4, hash: null };
  const first = await s.registerPhotos(c, orgId, [item]);
  assert.equal((first.body.added as unknown[]).length, 1);
  const again = await s.registerPhotos(await caseNow(orgId, id), orgId, [item]);
  assert.equal(again.status, 200);
  assert.deepEqual([again.body.duplicates, again.body.rejected], [[], []]);
  assert.deepEqual((again.body.added as { id: number }[]).map((p) => p.id), (first.body.added as { id: number }[]).map((p) => p.id), "the same photo, not a second one");
  assert.ok(existsSync(fileOf(blobPath)) && existsSync(fileOf(thumbPath)), "the stored photo's files are kept");
  assert.equal((await rows(id)).length, 1);
  const files = () => db.select().from(schema.caseFiles).where(eq(schema.caseFiles.caseId, id));
  assert.equal((await files()).length, 1, "one file row, not one per try");

  // the first try stopped right after the photo row was written (no file row yet, 完成 not taken back): the retry finishes the job
  await db.delete(schema.caseFiles).where(eq(schema.caseFiles.caseId, id));
  await db.update(schema.cases).set({ photosDoneAt: new Date(), photosSnapshot: "x".repeat(64), status: "phase_b" }).where(eq(schema.cases.id, id));
  const third = await s.registerPhotos(await caseNow(orgId, id), orgId, [item]);
  assert.equal((third.body.added as unknown[]).length, 1);
  assert.equal((await files()).length, 1, "the missing file row is written");
  const now = await caseNow(orgId, id);
  assert.deepEqual([now.photosDoneAt, now.photosSnapshot, now.status], [null, null, "waiting_user"], "new photos take 完成 back, also when the first try could not");
  // a retry of a registration that went through all the way leaves a 完成 pressed since then alone
  await db.update(schema.cases).set({ photosDoneAt: new Date() }).where(eq(schema.cases.id, id));
  await s.registerPhotos(await caseNow(orgId, id), orgId, [item]);
  assert.ok((await caseNow(orgId, id)).photosDoneAt, "nothing new: 完成 stays");
});

test("register: a retry that overlaps the first try (or a second tab with the same file) is still one photo, added, listed once", opts, async () => {
  const { s, db, schema, eq } = await kit();
  for (const hash of [null, "e".repeat(64)]) {
    const { orgId, id, c } = await newCase("waiting_user", 0);
    const blobPath = `${orgId}/${id}/photos/ov1-f-IMG.jpg`, thumbPath = `${orgId}/${id}/photos/ov1-s-IMG.jpg`;
    for (const p of [blobPath, thumbPath]) { await s.noteUpload(c, orgId, p, hash); writeFileSync(fileOf(p), "jpeg"); }
    const item = { blobPath, thumbPath, name: "ov1.jpg", size: 4, hash };
    // both look before either has written: the slower one finds the path stored when it comes to write
    const [a, b] = await Promise.all([s.registerPhotos(c, orgId, [item]), s.registerPhotos(c, orgId, [item])]);
    for (const r of [a, b]) {
      assert.equal(r.status, 200);
      assert.deepEqual([(r.body.added as unknown[]).length, r.body.duplicates, r.body.rejected], [1, [], []], "added, not 'already in the case'");
    }
    assert.equal((a.body.added as { id: number }[])[0].id, (b.body.added as { id: number }[])[0].id, "the same photo");
    assert.equal((await rows(id)).length, 1);
    assert.equal((await db.select().from(schema.caseFiles).where(eq(schema.caseFiles.caseId, id))).length, 1, "one file row, the photo is not listed twice");
    assert.ok(existsSync(fileOf(blobPath)) && existsSync(fileOf(thumbPath)), "the stored photo's files are kept");
  }
  // the file row is written by a statement that skips a photo that has one: a try that still thinks the row is missing adds none
  const { orgId, id, c } = await newCase("waiting_user", 0);
  const blobPath = `${orgId}/${id}/photos/ov2-f-IMG.jpg`, thumbPath = `${orgId}/${id}/photos/ov2-s-IMG.jpg`;
  for (const p of [blobPath, thumbPath]) { await s.noteUpload(c, orgId, p, null); writeFileSync(fileOf(p), "jpeg"); }
  const item = { blobPath, thumbPath, name: "ov2.jpg", size: 4, hash: null };
  await s.registerPhotos(c, orgId, [item]);
  await Promise.all([1, 2, 3].map(async () => {
    await db.delete(schema.caseFiles).where(eq(schema.caseFiles.caseId, id)); // as if the first try had not written it yet
    return s.registerPhotos(c, orgId, [item]);
  }));
  assert.equal((await db.select().from(schema.caseFiles).where(eq(schema.caseFiles.caseId, id))).length, 1);
});

test("register: adding photos on the desk leaves the case status alone (a case moved to 'naming' was never picked up again)", opts, async () => {
  const { s } = await kit();
  for (const status of ["phase_a", "uploaded", "pending_doc", "waiting_user"]) {
    const { orgId, id, c } = await newCase(status, 0);
    const blobPath = `${orgId}/${id}/photos/st1-f-IMG.jpg`, thumbPath = `${orgId}/${id}/photos/st1-s-IMG.jpg`;
    for (const p of [blobPath, thumbPath]) { await s.noteUpload(c, orgId, p, null); writeFileSync(fileOf(p), "jpeg"); }
    const r = await s.registerPhotos(c, orgId, [{ blobPath, thumbPath, name: "st1.jpg", size: 4, hash: null }]);
    assert.equal((r.body.added as unknown[]).length, 1);
    assert.equal((await caseNow(orgId, id)).status, status);
  }
});

test("import: photos that come in with the case after 完成 take the tick away and the opening order is looked at again", opts, async () => {
  const { s, db, schema } = await kit();
  const { orgId, id } = await newCase("naming", 1);
  await nameAll(id, ["Bonnet"]);
  await s.photoState(await caseNow(orgId, id)); // the opening order is applied once
  assert.equal((await s.setDone(await caseNow(orgId, id), true)).status, 200);
  assert.notEqual((await caseNow(orgId, id)).photosArrangedAt, null);
  // the blob store is a map for this test: import-files reads the uploaded case files with get() of @/lib/store
  const sharp = (await import("sharp")).default;
  const jpeg = await sharp({ create: { width: 40, height: 30, channels: 3, background: { r: 200, g: 20, b: 20 } } }).jpeg().toBuffer();
  const url = `https://blob.test/${orgId}/batch/${id}/late.jpg`;
  await db.insert(schema.caseFiles).values({ caseId: id, kind: "photo", blobUrl: url, originalName: "late.jpg", size: jpeg.length });
  const Module = (await import("node:module")).default as unknown as { _load: (r: string, ...a: unknown[]) => unknown };
  const real = Module._load;
  const blob = require("../src/lib/store") as Record<string, unknown>;
  const stub = { ...blob, get: async (u: string) => (u === url ? { statusCode: 200, stream: new Response(jpeg).body, blob: { contentType: "image/jpeg" } } : null) };
  Module._load = function (r: string, ...a: unknown[]) { return r === "@/lib/store" ? stub : real.call(this, r, ...a); };
  try {
    const { importCasePhotos } = await import("../src/lib/photos/import-files");
    assert.equal((await importCasePhotos(id, orgId)).added, 1);
  } finally { Module._load = real; }
  const now = await caseNow(orgId, id);
  assert.equal(now.photosDoneAt, null, "a case with a photo still to name is not done");
  assert.equal(now.photosArrangedAt, null);
  assert.equal((await rows(id)).filter((r) => r.nameState === "pending").length, 1);
  assert.ok((await rows(id)).every((r) => !r.confirmed));
});

test("state: photos in display order, extras in the order added, no blob paths", opts, async () => {
  const { s } = await kit();
  const { id, c } = await newCase("naming", 3);
  await s.addExtra(c, "Bumper Clips");
  await s.addExtra(c, "Bonnet");
  const st = await s.photoState(c);
  const body = st.body as { photos: Record<string, unknown>[]; extras: { name: string }[]; done: boolean; rev: number };
  assert.deepEqual(body.photos.map((p) => p.origN), [1, 2, 3]);
  assert.deepEqual(body.extras.map((e) => e.name), ["Bumper Clips", "Bonnet"]);
  assert.ok(!JSON.stringify(body).includes(`${id}/photos/`), "pathnames never leave the server");
});

test.after(async () => {
  if (!local) return;
  const { db } = await kit();
  await (db as unknown as { $client?: { end?: () => Promise<void> } }).$client?.end?.();
});

test("done then new photos: the tick goes away; two registrations at the same moment get their own numbers", opts, async () => {
  const { s } = await kit();
  const { orgId, id, c } = await newCase("waiting_user", 2);
  for (const x of await s.claimSlice(id)) assert.equal(await s.writeName(x, named), true, "a normal answer lands");
  assert.equal((await s.setDone(c, true)).body.status, "phase_b");
  const mk = async (tag: string) => {
    const blobPath = `${orgId}/${id}/photos/${tag}-f-IMG.jpg`, thumbPath = `${orgId}/${id}/photos/${tag}-s-IMG.jpg`;
    for (const p of [blobPath, thumbPath]) { await s.noteUpload(c, orgId, p, null); writeFileSync(fileOf(p), "jpeg"); }
    return { blobPath, thumbPath, name: `${tag}.jpg`, size: 4, hash: null };
  };
  const [a, b] = [await mk("new1"), await mk("new2")];
  const now = await caseNow(orgId, id);
  const [ra, rb] = await Promise.all([s.registerPhotos(now, orgId, [a]), s.registerPhotos(now, orgId, [b])]);
  assert.deepEqual([ra.status, rb.status], [200, 200]);
  const all = await rows(id);
  assert.deepEqual(all.map((r) => r.origN).sort(), [1, 2, 3, 4]);
  assert.deepEqual(all.map((r) => r.position), [0, 1, 2, 3]);
  const after = await caseNow(orgId, id);
  assert.equal(after.photosDoneAt, null);
  assert.equal(after.status, "waiting_user");
});

test("done and new photos at the same moment: the tick never sits on a case that has photos still to name", opts, async () => {
  const { s, db, schema, eq } = await kit();
  for (let round = 0; round < 6; round++) {
    const { orgId, id, c } = await newCase("naming", 2);
    for (const cl of await s.claimSlice(id)) await s.writeName(cl, named);
    const blobPath = `${orgId}/${id}/photos/abc${round}-f-NEW.jpg`, thumbPath = `${orgId}/${id}/photos/abc${round}-s-NEW.jpg`;
    for (const p of [blobPath, thumbPath]) { await s.noteUpload(c, orgId, p, null); writeFileSync(fileOf(p), "jpeg"); }
    const now = await caseNow(orgId, id);
    await Promise.all([s.setDone(now, true), s.registerPhotos(now, orgId, [{ blobPath, thumbPath, name: "NEW.jpg", size: 4, hash: null }])]);
    const [after] = await db.select().from(schema.cases).where(eq(schema.cases.id, id));
    const waiting = (await rows(id)).filter((r) => r.nameState === "pending").length;
    assert.equal(waiting, 1);
    assert.equal(after.photosDoneAt, null, "a case with a photo still to name is not done");
  }
});

// ───────── photo sync (owner 2026-11-22): snapshot, cancel, opening order, case rules, import ─────────
async function nameAll(id: string, names: (string | null)[], conf = 0.95) {
  const { s } = await kit();
  const cl = await s.claimSlice(id, 40);
  for (let i = 0; i < cl.length; i++) {
    if (names[i] == null) { await s.writeFailed([cl[i]], "x"); continue; }
    await s.writeName(cl[i], { modelName: names[i], confidence: conf, alts: [], how: "model" });
  }
}

test("done takes a snapshot; any edit afterwards clears done AND the snapshot and cancels a queued Phase B", opts, async () => {
  const { s, db, sql, schema, eq } = await kit();
  const { id, orgId, c } = await newCase("naming", 3);
  await nameAll(id, ["Bonnet", "Front Bumper", "Fender LH"]);
  assert.equal((await s.setDone(c, true)).status, 200);
  let now = await caseNow(orgId, id);
  assert.match(now.photosSnapshot ?? "", /^[0-9a-f]{64}$/);
  const { snapshotOf } = await import("../src/lib/photos/snapshot");
  const rs = await rows(id);
  assert.equal(now.photosSnapshot, snapshotOf(rs.map((r) => ({ id: r.id, name: r.finalName ?? r.modelName })), []));
  await db.insert(schema.jobs).values({ caseId: id, step: "phase_b", state: "queued" });
  const r = await s.renamePhoto(now, rs[0].id, "Cowl Panel", rs[0].version);
  assert.equal(r.status, 200);
  now = await caseNow(orgId, id);
  assert.equal(now.photosDoneAt, null);
  assert.equal(now.photosSnapshot, null);
  const jobs = await db.select().from(schema.jobs).where(eq(schema.jobs.caseId, id));
  assert.deepEqual(jobs.map((j) => j.state), ["cancelled"]);
  // pressing done again takes a NEW snapshot that includes the edit
  assert.equal((await s.setDone(now, true)).status, 200);
  const again = await caseNow(orgId, id);
  assert.notEqual(again.photosSnapshot, null);
  assert.notEqual(again.photosSnapshot, snapshotOf(rs.map((x) => ({ id: x.id, name: x.finalName ?? x.modelName })), []));
});

test("a running Phase B is left to the worker, which checks the case before each write (only queued/paused jobs are cancelled)", opts, async () => {
  const { s, db, schema, eq } = await kit();
  const { id, c } = await newCase("naming", 1);
  await nameAll(id, ["Bonnet"]);
  await s.setDone(c, true);
  await db.insert(schema.jobs).values([{ caseId: id, step: "phase_b", state: "running" }, { caseId: id, step: "phase_b", state: "paused" }]);
  await s.clearDone(id);
  const jobs = await db.select().from(schema.jobs).where(eq(schema.jobs.caseId, id));
  assert.deepEqual(jobs.map((j) => j.state).sort(), ["cancelled", "running"]);
});

test("after naming, the case rules and the opening order are applied once; a name the adjuster set is never touched", opts, async () => {
  const { s, db, schema, eq } = await kit();
  const { id, orgId, c } = await newCase("naming", 6);
  await db.update(schema.cases).set({ carModel: "PERODUA MYVI 1.3 5 Dr Hatch" }).where(eq(schema.cases.id, id));
  await nameAll(id, ["Bonnet", "Tailgate Badge (LOGO)", "Rear View Right", "Front View Right", "Rear Lamp Inner LH", "Rear Lamp RH"]);
  const first = await rows(id);
  await s.renamePhoto(c, first[0].id, "Front Bumper", first[0].version); // the adjuster named photo 1 himself
  const st = await s.photoState(await caseNow(orgId, id));
  assert.equal(st.status, 200);
  const after = await rows(id);
  const shown = after.map((r) => r.finalName ?? r.modelName);
  assert.deepEqual(shown.slice(0, 2), ["Front View Right", "Rear View Right"]); // corners first, in the corner order
  assert.ok(shown.includes("Tailgate Badge (PERODUA)"), "LOGO badge became the brand");
  assert.ok(shown.includes("Rear Lamp Outer RH"), "plain Rear Lamp became the missing half of the pair");
  assert.equal(after.find((r) => r.id === first[0].id)!.finalName, "Front Bumper");
  assert.equal((await caseNow(orgId, id)).photosRev, 1);
  assert.notEqual((await caseNow(orgId, id)).photosArrangedAt, null);
  // second look: nothing moves again
  await s.photoState(await caseNow(orgId, id));
  assert.deepEqual((await rows(id)).map((r) => r.id), after.map((r) => r.id));
});

test("opening order is not applied over an order the adjuster already set, and not while photos are still being named", opts, async () => {
  const { s, db, sql } = await kit();
  const a = await newCase("naming", 3);
  await nameAll(a.id, ["Bonnet", "Front View Right", "Fender LH"]);
  await db.execute(sql`UPDATE cases SET photos_rev = 2 WHERE id = ${a.id}`);
  await s.photoState(await caseNow(a.orgId, a.id));
  assert.equal((await rows(a.id))[0].modelName, "Bonnet", "the adjuster's order wins");
  const b = await newCase("naming", 2);
  await s.photoState(await caseNow(b.orgId, b.id)); // still pending
  assert.equal((await caseNow(b.orgId, b.id)).photosArrangedAt, null);
});

test("learning: Done records every final name, flags the adjuster's changes, and a rename + Done again re-queues the changed row", opts, async () => {
  const { s, db, sql } = await kit();
  const { orgId, id } = await newCase("naming", 2);
  for (const x of await s.claimSlice(id)) await s.writeName(x, named);
  await s.setDone(await caseNow(orgId, id), true);
  const get = async () => (await db.execute(sql`SELECT photo_id, label, changed, model_name, exported_at FROM photo_learning WHERE case_id = ${id} ORDER BY photo_id`)).rows as any[];
  let l = await get();
  assert.equal(l.length, 2);
  assert.ok(l.every((r) => r.changed === false && r.label === r.model_name && r.exported_at === null));
  await db.execute(sql`UPDATE photo_learning SET exported_at = now() WHERE case_id = ${id}`); // a training build took them
  const p = (await rows(id))[0];
  await s.renamePhoto(await caseNow(orgId, id), p.id, "Door Mirror RH", p.version);
  await s.setDone(await caseNow(orgId, id), true);
  l = await get();
  const changed = l.find((r) => r.photo_id === p.id), same = l.find((r) => r.photo_id !== p.id);
  assert.deepEqual([changed.label, changed.changed, changed.exported_at], ["Door Mirror RH", true, null]);
  assert.notEqual(same.exported_at, null, "an unchanged name is not taken twice");
  await s.setDone(await caseNow(orgId, id), true);
  assert.equal((await get()).length, 2, "still one row per photo");
});

test("check-schema: a database with migration 0010 reports nothing missing", opts, async () => {
  const { missing } = await import("../scripts/check-schema");
  assert.deepEqual(await missing(), []);
});

test("R3-B01: after Done nothing is left to check (case page, dashboard); an edit after Done brings the count back; R3-B02 pending_doc keeps its status", opts, async () => {
  const { s, db, schema, eq } = await kit();
  const { CONFIRM_COUNT } = await import("../src/lib/photos/confirm-sql");
  const { orgId, id, c } = await newCase("pending_doc", 3);
  const count = async () => Number((await db.select({ n: CONFIRM_COUNT }).from(schema.casePhotos).where(eq(schema.casePhotos.caseId, id)))[0].n);
  const slice = await s.claimSlice(id);
  await s.writeName(slice[0], { ...named, confidence: 0.55 }); // low: must be checked
  await s.writeName(slice[1], { ...named, confidence: 0.97 });
  await s.writeName(slice[2], { ...named, confidence: 0.6 });
  assert.equal(await count(), 2, "two photos are under 90 %");
  const d = await s.setDone(c, true);
  assert.deepEqual([d.status, d.body.status], [200, "pending_doc"], "a case waiting for documents is not moved to phase_b, and the answer says so");
  assert.equal(await count(), 0, "after Done: 0 to check");
  assert.equal((await caseNow(orgId, id)).status, "pending_doc");
  const p = (await rows(id))[0];
  await s.renamePhoto(await caseNow(orgId, id), p.id, "Front Bumper", p.version);
  assert.equal(await count(), 1, "the renamed photo has a name of the adjuster; the other low one counts again (Done was taken back)");
});

test("R4-B02: photos that have no name yet count as 'to check' before the desk has run, and 完成 clears them", opts, async () => {
  const { s, db, schema, eq } = await kit();
  const { CONFIRM_COUNT } = await import("../src/lib/photos/confirm-sql");
  const { id, c } = await newCase("naming", 2); // two photos, nothing suggested yet (name_state is still pending)
  const count = async () => Number((await db.select({ n: CONFIRM_COUNT }).from(schema.casePhotos).where(eq(schema.casePhotos.caseId, id)))[0].n);
  assert.equal(await count(), 2, "unnamed photos must be counted from the stored data, without the desk running");
  const slice = await s.claimSlice(id);
  await s.writeName(slice[0], { ...named, confidence: 0.97 });
  assert.equal(await count(), 1, "one is named with high confidence, one is still unnamed");
  void c;
});

test("R4-0012: the worker role gets the case_photos sequence; running it twice is fine; without the role it does nothing", opts, async () => {
  const { db, sql } = await kit();
  const { readFileSync } = await import("node:fs");
  const file = path.join(process.cwd(), "drizzle", "0012_worker_photo_seq.sql");
  const body = readFileSync(file, "utf8").split("--> statement-breakpoint").map((x) => x.trim()).filter(Boolean);
  const run = async (tx: { execute: (q: unknown) => Promise<unknown> }) => { for (const stmt of body) await tx.execute(sql.raw(stmt)); };
  const marker = new Error("rollback");
  // without the role: no error
  await db.transaction(async (tx) => { await run(tx as never); throw marker; }).catch((e) => { if (e !== marker) throw e; });
  // with the role (created inside the transaction, rolled back afterwards)
  await db.transaction(async (tx) => {
    const has = await tx.execute(sql`select 1 from pg_roles where rolname = 'autopilot_worker'`);
    if (!((has as unknown as { rows?: unknown[] }).rows ?? (has as unknown as unknown[])).length) await tx.execute(sql.raw(`create role autopilot_worker nologin`));
    await run(tx as never); await run(tx as never);
    const r = await tx.execute(sql`select has_sequence_privilege('autopilot_worker', 'case_photos_id_seq', 'USAGE') as ok`);
    assert.equal(((r as unknown as { rows?: { ok: boolean }[] }).rows ?? (r as unknown as { ok: boolean }[]))[0].ok, true);
    throw marker;
  }).catch((e) => { if (e !== marker) throw e; });
});

// ---- owner 2026-12-01: the on-site DINOv2 model names every case's photos; Claude never by itself ----
async function beat(db: Awaited<ReturnType<typeof kit>>["db"], sql: Awaited<ReturnType<typeof kit>>["sql"]) {
  await db.execute(sql`INSERT INTO worker_runtimes (id, seen_at, photo_model) VALUES ('test-photo', now(), 'repo')
    ON CONFLICT (id) DO UPDATE SET seen_at = now(), photo_model = 'repo'`);
}
async function withWorker<T>(fn: () => Promise<T>): Promise<T> {
  const old = process.env.PHOTO_WORKER;
  process.env.PHOTO_WORKER = "on";
  const { db, sql } = await kit();
  await beat(db, sql); // a photo worker is alive (its heartbeat), unless a test says otherwise
  try { return await fn(); } finally { if (old === undefined) delete process.env.PHOTO_WORKER; else process.env.PHOTO_WORKER = old; }
}
const modelJobs = async (caseId: string) => {
  const { db, sql } = await kit();
  const r = await db.execute(sql`SELECT id, state FROM jobs WHERE case_id = ${caseId} AND step = 'photo_model' ORDER BY id`);
  return ((r as unknown as { rows?: { id: number; state: string }[] }).rows ?? []);
};

test("photo model: queued once per case while one waits; nothing when PHOTO_WORKER is off or every photo has a name", opts, async () => {
  const pm = await import("../src/lib/photos/photo-model");
  const { id } = await newCase("phase_a", 3);
  assert.equal(await pm.queuePhotoModel(id), false, "PHOTO_WORKER off: never queued");
  await withWorker(async () => {
    // one after the other (two callers in the same instant can both queue: harmless, the second run names nothing, see store.py)
    assert.equal(await pm.queuePhotoModel(id), true);
    assert.equal(await pm.queuePhotoModel(id), false);
    const { db, sql } = await kit();
    await db.execute(sql`UPDATE jobs SET state = 'running' WHERE case_id = ${id} AND step = 'photo_model'`);
    assert.equal(await pm.queuePhotoModel(id), true, "one running + photos added meanwhile: one more queued, it runs right after");
    assert.deepEqual((await modelJobs(id)).map((j) => j.state), ["running", "queued"]);
    const { id: named } = await newCase("phase_a", 2);
    await db.execute(sql`UPDATE case_photos SET name_state = 'named', model_name = 'Bonnet' WHERE case_id = ${named}`);
    assert.equal(await pm.queuePhotoModel(named), false, "nothing to name");
    const { id: noCar } = await newCase("failed", 2);
    await db.execute(sql`UPDATE cases SET car_model = NULL WHERE id = ${noCar}`);
    assert.equal(await pm.queuePhotoModel(noCar), false, "no car model yet (a failed read): the model waits for Read again");
  });
});

test("photo model: a missing heartbeat or a failed job never hands the photos to Claude; the case says so once and Retry queues again", opts, async () => {
  const pm = await import("../src/lib/photos/photo-model");
  const { db, sql } = await kit();
  await withWorker(async () => {
    const { id, c } = await newCase("phase_a", 2);
    // a case read before this change (no job yet): the status call queues one
    let s = await pm.photoModelStatus(c);
    assert.equal(s?.state, "naming");
    assert.equal(s?.fallback, "off");
    assert.equal((await modelJobs(id)).length, 1);
    // still reading: nothing is queued yet, and that is no failure
    const { id: reading, c: rc } = await newCase("reading", 2);
    assert.equal((await pm.photoModelStatus(rc))?.state, "naming");
    assert.equal((await modelJobs(reading)).length, 0);
    // no photo worker beat for 15 minutes: not available
    await db.execute(sql`UPDATE jobs SET created_at = now() - interval '16 minutes' WHERE case_id = ${id}`);
    await db.execute(sql`DELETE FROM worker_runtimes`);
    s = await pm.photoModelStatus(c);
    assert.equal(s?.state, "unavailable");
    await pm.photoModelStatus(c); // asked again: the line is written once
    const lines = await db.execute(sql`SELECT message FROM case_events WHERE case_id = ${id} AND message = ${pm.NOT_AVAILABLE}`);
    assert.equal(((lines as { rows?: unknown[] }).rows ?? []).length, 1);
    // the job failed and gave the photos up: still not Claude's; Retry puts them back and queues again
    await db.execute(sql`UPDATE jobs SET state = 'failed' WHERE case_id = ${id}`);
    await db.execute(sql`UPDATE case_photos SET name_state = 'failed', name_error = 'worker: predict failed' WHERE case_id = ${id}`);
    assert.equal((await pm.photoModelStatus(c))?.state, "unavailable");
    await beat(db, sql); // the worker is back
    assert.equal(await pm.retryPhotoModel(id), true);
    assert.deepEqual((await rows(id)).map((r) => r.nameState), ["pending", "pending"]);
    assert.equal((await pm.photoModelStatus(c))?.state, "naming");
    assert.equal(((await db.execute(sql`SELECT 1 FROM case_events WHERE case_id = ${id} AND message = ${pm.NOT_AVAILABLE}`)) as { rows?: unknown[] }).rows?.length, 1);
    // a failed read that found no car model: Retry can queue nothing, so the desk says "Read again" and no line is written
    const { id: noCar, c: nc } = await newCase("failed", 2);
    await db.execute(sql`UPDATE cases SET car_model = NULL, error = 'timeout' WHERE id = ${noCar}`);
    const ns = await pm.photoModelStatus(nc);
    assert.equal(ns?.state, "unavailable");
    assert.equal(ns?.needsRead, true);
    assert.equal(((await db.execute(sql`SELECT 1 FROM case_events WHERE case_id = ${noCar} AND message = ${pm.NOT_AVAILABLE}`)) as { rows?: unknown[] }).rows?.length, 0);
    // the same with a car model: the model is queued as before, no "Read again"
    await db.execute(sql`UPDATE cases SET car_model = 'TEST CAR 1.5' WHERE id = ${noCar}`);
    assert.equal((await pm.photoModelStatus(nc))?.needsRead, undefined);
  });
});

test("photo model: another car model in the full read: the model's own names are asked for again as if there had been none, the adjuster's stay", opts, async () => {
  const pm = await import("../src/lib/photos/photo-model");
  const { db, sql } = await kit();
  await withWorker(async () => {
    const { id } = await newCase("naming", 3);
    await db.execute(sql`UPDATE case_photos SET name_state = 'named', model_name = 'Rear Bumper', named_by = 'dinov2' WHERE case_id = ${id}`);
    await db.execute(sql`UPDATE case_photos SET final_name = 'Tail Gate' WHERE case_id = ${id} AND orig_n = 1`);
    await db.execute(sql`UPDATE case_photos SET model_name = 'Front View Right', named_by = 'claude' WHERE case_id = ${id} AND orig_n = 2`);
    assert.equal(await pm.renameAfterVehicleChange(id), true);
    assert.deepEqual((await rows(id)).map((r) => [r.nameState, r.namedBy, r.modelName, r.finalName]).sort(),
      [["named", "claude", "Front View Right", null], ["named", "dinov2", "Rear Bumper", "Tail Gate"], ["pending", null, null, null]]);
    // the worker's own question (store.py load): only a photo whose name is not the model's own yet is given to the model
    const need = await db.execute(sql`SELECT count(*)::int AS n FROM case_photos p JOIN cases c ON c.id = p.case_id WHERE p.case_id = ${id} AND p.orig_n = 3
      AND p.named_by IS DISTINCT FROM 'dinov2' AND (p.final_name IS NOT NULL OR c.photos_done_at IS NULL)`);
    assert.deepEqual((need as { rows?: unknown[] }).rows, [{ n: 1 }]);
  });
});

test("photo model: Claude's answers are marked as Claude's; the state tells the page where the model stands", opts, async () => {
  const { s, db, sql } = await kit();
  await withWorker(async () => {
    const { id, c } = await newCase("phase_a", 1);
    const [cl] = await s.claimSlice(id);
    assert.equal(await s.writeName(cl, named), true);
    assert.equal((await rows(id))[0].namedBy, "claude");
    const st = await s.photoState(c);
    const body = st.body as { photos: { namedBy: string | null }[]; model: { state: string; fallback: string } | null };
    assert.equal(body.photos[0].namedBy, "claude");
    assert.deepEqual(body.model, { state: "idle", fallback: "off", claude: false });
    await db.execute(sql`UPDATE organizations SET photo_fallback = 'ask' WHERE id = ${c.orgId}`);
    assert.equal(((await s.photoState(c)).body as { model: { fallback: string } }).model.fallback, "ask");
  });
});

test("photo model: photos added after the model finished get a new job; after the user chose Claude the model's queued job is cancelled", opts, async () => {
  const pm = await import("../src/lib/photos/photo-model");
  const { db, sql } = await kit();
  await withWorker(async () => {
    const { id, c } = await newCase("phase_a", 2);
    await pm.photoModelStatus(c); // queues the first job
    await db.execute(sql`UPDATE jobs SET state = 'done' WHERE case_id = ${id}`);
    // the queue call for the photos added later failed: the next status call queues the model again
    assert.equal((await pm.photoModelStatus(c))?.state, "naming");
    assert.deepEqual((await modelJobs(id)).map((j) => j.state), ["done", "queued"]);
    // the user chose Claude (allowed: photo_fallback = ask): the queued job goes, the choice stays on the case (once), and nothing
    // queues the model again by itself
    await db.execute(sql`UPDATE organizations SET photo_fallback = 'ask' WHERE id = ${c.orgId}`);
    await pm.chooseClaude(id);
    await pm.chooseClaude(id);
    await db.execute(sql`UPDATE case_photos SET name_state = 'pending' WHERE case_id = ${id}`);
    const s = await pm.photoModelStatus(c);
    assert.equal(s?.claude, true);
    assert.deepEqual((await modelJobs(id)).map((j) => j.state), ["done", "cancelled"]);
    assert.equal(((await db.execute(sql`SELECT 1 FROM case_events WHERE case_id = ${id} AND message = ${pm.NOT_AVAILABLE}`)) as { rows?: unknown[] }).rows?.length, 0);
    // the organisation no longer allows Claude: the choice does not count, and the model is queued again by itself
    await db.execute(sql`UPDATE organizations SET photo_fallback = 'off' WHERE id = ${c.orgId}`);
    const off = await pm.photoModelStatus(c);
    assert.equal(off?.claude, false);
    assert.equal(off?.state, "naming");
    assert.deepEqual((await modelJobs(id)).map((j) => j.state), ["done", "cancelled", "queued"]);
    await db.execute(sql`UPDATE organizations SET photo_fallback = 'ask' WHERE id = ${c.orgId}`);
    // Retry: the model is queued again and the choice ends
    await pm.retryPhotoModel(id);
    assert.equal((await pm.photoModelStatus(c))?.claude, false);
  });
});

test("photo model: a case Claude named before the model was on gets one model job, and only once", opts, async () => {
  const pm = await import("../src/lib/photos/photo-model");
  const { db, sql } = await kit();
  await withWorker(async () => {
    const { id, c } = await newCase("phase_a", 2);
    await db.execute(sql`UPDATE case_photos SET name_state = 'named', model_name = 'Front View Right', named_by = 'claude' WHERE case_id = ${id}`);
    const s = await pm.photoModelStatus(c);
    assert.equal(s?.waiting, 0);
    assert.deepEqual((await modelJobs(id)).map((j) => j.state), ["queued"]);
    // the run ended (its names kept or replaced): no second job for the same Claude names
    await db.execute(sql`UPDATE jobs SET state = 'done' WHERE case_id = ${id}`);
    await pm.photoModelStatus(c);
    assert.deepEqual((await modelJobs(id)).map((j) => j.state), ["done"]);
  });
});

test("photo model: 完成 waits while a live model replaces Claude's names, then goes through", opts, async () => {
  const { s, db, sql } = await kit();
  await withWorker(async () => {
    const { id, c } = await newCase("waiting_user", 2);
    await db.execute(sql`UPDATE case_photos SET name_state = 'named', model_name = 'Bonnet', confidence = 0.99, named_by = 'claude' WHERE case_id = ${id}`);
    await db.execute(sql`INSERT INTO jobs (case_id, step, state) VALUES (${id}, 'photo_model', 'running')`);
    const r = await s.setDone(c, true);
    assert.deepEqual([r.status, r.body.reason], [409, "naming"]);
    await db.execute(sql`UPDATE jobs SET state = 'done' WHERE case_id = ${id}`);
    assert.equal((await s.setDone(c, true)).status, 200);
  });
});
