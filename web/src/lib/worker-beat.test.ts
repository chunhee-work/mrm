import { test } from "node:test";
import assert from "node:assert/strict";
import { mergeBeats, photoAgo, r2Beats, forgetBeatCache, type R2Beat } from "./worker-beat";
import { ringDoorbell, forgetRing, isWrite } from "./doorbell-ring";
import { withDoorbell } from "../db";

const beat = (o: Partial<R2Beat>): R2Beat => ({ id: "macmini", chromeOk: true, photoModel: "", host: null, ago: 5, ...o });

test("mergeBeats: the fresher reading wins, per worker", () => {
  const neon = [{ id: "macmini", chrome: false, ago: 300, host: { cpu: 1 } }];
  const out = mergeBeats(neon, [beat({ ago: 4, host: { cpu: 2, at: 9 } })]);
  assert.equal(out.length, 1);
  assert.equal(out[0].ago, 4);
  assert.deepEqual(out[0].host, { cpu: 2, at: 9 });
  assert.equal(out[0].chrome, true);
});

test("mergeBeats: Neon wins when it is fresher, a worker in one source only is kept, none = Neon alone", () => {
  const neon = [{ id: "a", chrome: true, ago: 1, host: null }];
  assert.equal(mergeBeats(neon, [beat({ id: "a", ago: 50 })])[0].ago, 1);
  assert.deepEqual(mergeBeats(neon, [beat({ id: "b", ago: 7 })]).map((r) => r.id), ["a", "b"]);
  assert.deepEqual(mergeBeats(neon, null), neon);
  assert.deepEqual(mergeBeats([], null), []);
});

test("photoAgo: only photo-model beats count, the fresher of R2 and Neon", () => {
  assert.equal(photoAgo([beat({ photoModel: "", ago: 1 })], null), null);
  assert.equal(photoAgo([beat({ photoModel: "repo", ago: 30 })], 100), 30);
  assert.equal(photoAgo([beat({ photoModel: "repo", ago: 300 })], 100), 100);
  assert.equal(photoAgo(null, null), null);
});

test("r2Beats: null when R2 is not set up (callers use Neon alone)", async () => {
  forgetBeatCache();
  assert.equal(await r2Beats({} as NodeJS.ProcessEnv), null);
});

const ENV = { R2_ACCOUNT_ID: "a".repeat(32), R2_ACCESS_KEY_ID: "k", R2_SECRET_ACCESS_KEY: "s", R2_BUCKET: "bkt" } as unknown as NodeJS.ProcessEnv;

test("ringDoorbell: never throws, needs R2, rings at most once per 3 s", async () => {
  forgetRing();
  await ringDoorbell({} as NodeJS.ProcessEnv); // no R2: nothing
  const urls: string[] = [];
  const real = globalThis.fetch;
  globalThis.fetch = (async (u: string) => { urls.push(String(u)); return new Response("", { status: 200 }); }) as typeof fetch;
  try {
    forgetRing();
    let t = 1000;
    await ringDoorbell(ENV, () => t);
    await ringDoorbell(ENV, () => t + 1000); // inside 3 s: no second call
    t += 4000;
    await ringDoorbell(ENV, () => t);
    assert.equal(urls.length, 2);
    assert.ok(urls[0].includes("/doorbell/ring?"));
    globalThis.fetch = (async () => { throw new Error("down"); }) as typeof fetch;
    t += 4000;
    await ringDoorbell(ENV, () => t); // fails quietly
  } finally {
    globalThis.fetch = real;
  }
});

test("isWrite: only changes ring", () => {
  for (const q of ["INSERT INTO jobs", "  update cases set", "delete from x", "WITH q AS (UPDATE jobs ...) SELECT 1"]) assert.equal(isWrite(q), true, q);
  for (const q of ["SELECT 1", " select * from jobs", "", undefined]) assert.equal(isWrite(q), false, String(q));
});

test("withDoorbell: rings after a write, not after a read, and once after a transaction", async () => {
  const rang: string[] = [];
  const raw = Object.assign(async (q: string) => ({ q }), { transaction: async () => ["ok"], extra: 1 });
  const db = withDoorbell(raw, async () => { rang.push("ring"); }) as typeof raw;
  assert.deepEqual(await db("SELECT 1"), { q: "SELECT 1" });
  assert.equal(rang.length, 0);
  await db("UPDATE jobs SET state = 'queued'");
  assert.equal(rang.length, 1);
  assert.deepEqual(await db.transaction(), ["ok"]);
  assert.equal(rang.length, 2);
  assert.equal(db.extra, 1);
  // a failed write does not ring
  const bad = withDoorbell(async (_q: string) => { throw new Error("x"); }, async () => { rang.push("bad"); });
  await assert.rejects(() => bad("INSERT INTO t"));
  assert.equal(rang.includes("bad"), false);
});
