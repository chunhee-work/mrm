import test from "node:test";
import assert from "node:assert/strict";
import { _resetPlatformCache, githubMinutes, neonCompute, withFixture } from "./platforms-live";
import type { Readings } from "./platforms";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

test("Neon: no key gives the reason, no call", async () => {
  let called = false;
  const r = await neonCompute({} as NodeJS.ProcessEnv, (async () => { called = true; return json({}); }) as typeof fetch);
  assert.equal(r.cuHours, null); assert.match(r.missing!, /Not connected/); assert.equal(called, false);
});
test("Neon: a null compute number is a reason, never 0 hours", async () => {
  _resetPlatformCache();
  const r = await neonCompute({ NEON_API_KEY: "k", NEON_PROJECT_ID: "p-1" } as unknown as NodeJS.ProcessEnv, (async () => json({ project: { compute_time_seconds: null } })) as typeof fetch);
  assert.equal(r.cuHours, null); assert.ok(r.missing);
});
test("Neon: a refused key is a reason, not a throw", async () => {
  _resetPlatformCache();
  const r = await neonCompute({ NEON_API_KEY: "k", NEON_PROJECT_ID: "p-1" } as unknown as NodeJS.ProcessEnv, (async () => json({}, 401)) as typeof fetch);
  assert.equal(r.cuHours, null); assert.equal(r.missing, "Neon answered 401");
});
test("Neon: compute seconds become hours, key only in the header", async () => {
  _resetPlatformCache();
  let url = "", auth = "";
  const r = await neonCompute({ NEON_API_KEY: "secret-k", NEON_PROJECT_ID: "falling-mode-1" } as unknown as NodeJS.ProcessEnv, (async (u: string, init: RequestInit) => {
    url = String(u); auth = (init.headers as Record<string, string>).authorization;
    return json({ project: { compute_time_seconds: 153669, consumption_period_start: "2026-12-01T00:00:00Z", consumption_period_end: "2027-01-01T00:00:00Z" } });
  }) as unknown as typeof fetch);
  assert.equal(+r.cuHours!.toFixed(1), 42.7); assert.equal(r.periodStart, "2026-12-01T00:00:00Z"); assert.ok(r.readAt);
  assert.ok(!url.includes("secret-k")); assert.equal(auth, "Bearer secret-k");
});
test("Neon: a project id that is not an id is refused before any call", async () => {
  const r = await neonCompute({ NEON_API_KEY: "k", NEON_PROJECT_ID: "../x" } as unknown as NodeJS.ProcessEnv, (async () => { throw new Error("no"); }) as typeof fetch);
  assert.equal(r.cuHours, null);
});
test("GitHub: pages through runs, caps one run at 6 h, reads private", async () => {
  _resetPlatformCache();
  const run = (mins: number) => ({ status: "completed", run_started_at: "2026-12-02T00:00:00Z", updated_at: new Date(Date.parse("2026-12-02T00:00:00Z") + mins * 60_000).toISOString() });
  const pages: Record<string, unknown> = {
    "1": { total_count: 102, workflow_runs: Array.from({ length: 100 }, () => run(2)) },
    "2": { workflow_runs: [run(1000), { status: "in_progress", run_started_at: "2026-12-02T00:00:00Z", updated_at: "2026-12-02T01:00:00Z" }] },
  };
  const r = await githubMinutes(new Date("2026-12-08T00:00:00Z"), {} as NodeJS.ProcessEnv, (async (u: string) => {
    const s = String(u);
    if (s.endsWith("/repos/chunhee-work/mrm")) return json({ private: false });
    return json(pages[new URL(s).searchParams.get("page")!]);
  }) as unknown as typeof fetch);
  assert.equal(r.minutes, 200 + 360); assert.equal(r.runs, 102); assert.equal(r.isPrivate, false);
});
test("GitHub: an error is a dash with a reason", async () => {
  _resetPlatformCache();
  const r = await githubMinutes(new Date(), {} as NodeJS.ProcessEnv, (async () => { throw new Error("down"); }) as typeof fetch);
  assert.equal(r.minutes, null); assert.ok(r.missing);
});
test("the screenshot fixture is ignored in production and on Vercel", () => {
  const r = { now: new Date(), r2: { bytes: 1, objects: 1 } } as unknown as Readings;
  assert.equal(withFixture(r, { PLATFORMS_FIXTURE: "/nope.json", NODE_ENV: "production" } as unknown as NodeJS.ProcessEnv), r);
  assert.equal(withFixture(r, { PLATFORMS_FIXTURE: "/nope.json", VERCEL: "1" } as unknown as NodeJS.ProcessEnv), r);
});
test("GitHub: a refusal is kept for a while, not asked again on the next refresh", async () => {
  _resetPlatformCache();
  let calls = 0;
  const f = (async () => { calls++; return json({}, 403); }) as unknown as typeof fetch;
  const now = new Date("2026-12-08T00:00:00Z");
  await githubMinutes(now, {} as NodeJS.ProcessEnv, f);
  await githubMinutes(now, {} as NodeJS.ProcessEnv, f);
  assert.equal(calls, 2); // the first try asks for the repo and page 1 together; the second refresh asks nothing
});
test("GitHub: a refused token shows GitHub's answer code", async () => {
  _resetPlatformCache();
  const r = await githubMinutes(new Date("2026-12-08T00:00:00Z"), { GITHUB_TOKEN: "x" } as unknown as NodeJS.ProcessEnv, (async () => json({}, 401)) as unknown as typeof fetch);
  assert.match(r.missing ?? "", /^GitHub answered 401/);
});
