import { test } from "node:test";
import assert from "node:assert/strict";
import { mergeBeats, photoAgo, r2Beats, forgetBeatCache, type R2Beat } from "./worker-beat";
import { ringDoorbell, ringOwed, forgetRing, isWrite } from "./doorbell-ring";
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
    assert.equal(ringOwed(), false); // also the write inside the 3 s: the worker is awake for it
    globalThis.fetch = (async () => { throw new Error("down"); }) as typeof fetch;
    t += 4000;
    let n = 0;
    globalThis.fetch = (async () => { n++; throw new Error("down"); }) as typeof fetch;
    await ringDoorbell(ENV, () => t); // fails quietly: two tries
    assert.equal(n, 2);
    await ringDoorbell(ENV, () => t + 5000); // inside the 10 s pause: no call at all
    assert.equal(n, 2);
    assert.equal(ringOwed(), true); // both writes still wait for a ring
    t += 11000;
    // a failed ring does not silence the next one
    let calls = 0;
    globalThis.fetch = (async () => { calls++; return calls === 1 ? new Response("", { status: 500 }) : new Response("", { status: 200 }); }) as typeof fetch;
    t += 4000;
    await ringDoorbell(ENV, () => t); // first try 500, retry 200
    assert.equal(calls, 2);
    assert.equal(ringOwed(), false);
    await ringDoorbell(ENV, () => t + 100); // rang: throttled now
    assert.equal(calls, 2);
  } finally {
    globalThis.fetch = real;
  }
});

test("isWrite: only changes ring", () => {
  for (const q of ["INSERT INTO jobs", "  update cases set", "delete from x", "WITH q AS (UPDATE jobs ...) SELECT 1", "(UPDATE x SET a=1)", "TRUNCATE t", "CALL f()"]) assert.equal(isWrite(q), true, q);
  for (const q of ["SELECT 1", " select * from jobs", "WITH a AS (SELECT 1) SELECT * FROM a", "", undefined]) assert.equal(isWrite(q), false, String(q));
});

class Lazy extends Promise<unknown> { queryData?: string } // like neon's NeonQueryPromise: a Promise subclass that carries its query
const lazy = (q: string) => {
  const p = new Lazy((res, rej) => setTimeout(() => (q.includes("FAIL") ? rej(new Error("x")) : res({ q })), 0));
  p.queryData = q;
  return p;
};

test("withDoorbell: rings after a write (also through client.query), not after a read or a failed write", async () => {
  const rang: string[] = [];
  const raw = Object.assign((q: string) => lazy(q), { query: (q: string) => lazy(q), transaction: async () => ["ok"], extra: 1 });
  const db = withDoorbell(raw, async () => { rang.push("ring"); }) as typeof raw;
  assert.deepEqual(await db("SELECT 1"), { q: "SELECT 1" });
  assert.equal(rang.length, 0);
  assert.deepEqual(await db("UPDATE jobs SET state = 'queued'"), { q: "UPDATE jobs SET state = 'queued'" });
  assert.equal(rang.length, 1);
  await db.query("INSERT INTO t");
  assert.equal(rang.length, 2);
  await db.query("SELECT 2");
  assert.equal(rang.length, 2);
  const lz = db.query("DELETE FROM t") as unknown as { queryData?: string };
  assert.equal(lz.queryData, "DELETE FROM t"); // a batch still finds the query on the lazy promise
  await lz;
  assert.equal(rang.length, 3);
  assert.deepEqual(await db.transaction(), ["ok"]);
  assert.equal(rang.length, 4);
  assert.equal(db.extra, 1);
  await assert.rejects(() => db("UPDATE FAIL") as Promise<unknown>);
  assert.equal(rang.length, 4);
});

test("withDoorbell: a ring that did not go through is made up for by the next query, a read too", async () => {
  let owed = false, rang = 0;
  const raw = Object.assign((q: string) => lazy(q), { query: (q: string) => lazy(q) });
  const db = withDoorbell(raw, async () => { rang++; owed = false; }, () => owed) as typeof raw;
  await db("SELECT 1");
  await db.query("SELECT 1");
  assert.equal(rang, 0);
  owed = true;
  assert.deepEqual(await db.query("SELECT 2"), { q: "SELECT 2" });
  assert.equal(rang, 1);
  owed = true;
  assert.deepEqual(await db("SELECT 3"), { q: "SELECT 3" });
  await db("SELECT 4");
  assert.equal(rang, 2);
});
