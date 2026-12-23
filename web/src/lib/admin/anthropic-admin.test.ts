import test from "node:test";
import assert from "node:assert/strict";
import { orgSpend, hintMatches, _resetCache } from "./anthropic-admin";

const T = Date.parse("2026-11-27T10:00:00Z");
const row = (day: string, key: string | null, cents: string) => ({ starting_at: `${day}T00:00:00Z`, ending_at: `${day}T23:59:59Z`, group: { api_key_id: key, model: "m" }, cost: { currency: "USD", amount: cents } });
const analytics = (rows: unknown[], extra: object = {}) => new Response(JSON.stringify({ data: rows, has_more: false, data_refreshed_at: "2026-11-27T08:00:00Z", ...extra }), { status: 200 });
const keysOk = () => new Response(JSON.stringify({ data: [{ id: "apikey_app", name: "autopilot app", partial_key_hint: "sk-ant-api03-Abc...WXYZ" }, { id: "apikey_other", name: "dev", partial_key_hint: "sk-ant-api03-Zzz...1234" }] }), { status: 200 });
type Handler = (url: string) => Response | Promise<Response>;
// like the real endpoint: a range longer than 31 days is refused, and only rows inside [starting_at, ending_at) come back
const f = (h: Handler) => (async (u: string) => {
  const res = await h(String(u)), q = new URL(String(u)).searchParams;
  if (!String(u).includes("/analytics/cost") || res.status !== 200) return res;
  const from = Date.parse(q.get("starting_at")!), to = Date.parse(q.get("ending_at")!);
  if (to - from > 31 * 86400_000) return new Response("{}", { status: 400 });
  const body = await res.json();
  if (body.data) body.data = body.data.filter((x: { starting_at: string }) => Date.parse(x.starting_at) >= from && Date.parse(x.starting_at) < to);
  return new Response(JSON.stringify(body), { status: 200 });
}) as unknown as typeof fetch;
const APP = "sk-ant-api03-Abc-middle-part-WXYZ";

test("no key: not connected, no request", async () => {
  _resetCache();
  let called = false;
  const r = await orgSpend({ key: "", fetchImpl: f(() => { called = true; return analytics([]); }) });
  assert.equal(r.state, "not_connected"); assert.equal(called, false);
});

test("splits spend per API key, converts cents, finds the app's own key, today's share, refresh time", async () => {
  _resetCache();
  const r = await orgSpend({ key: "k", appKey: APP, now: T, fetchImpl: f((u) => u.includes("/analytics/cost") ? analytics([
    row("2026-11-26", "apikey_app", "1000"), row("2026-11-27", "apikey_app", "250"), row("2026-11-27", "apikey_other", "50"), row("2026-11-26", null, "10"),
  ]) : keysOk()) });
  assert.equal(r.state, "ok");
  if (r.state !== "ok") return;
  assert.equal(r.split, true);
  assert.equal(r.refreshedAt, "2026-11-27T08:00:00.000Z");
  assert.deepEqual(r.days.map((d) => [d.date, +d.usd.toFixed(2)]), [["2026-11-26", 10.1], ["2026-11-27", 3]]);
  const app = r.keys.find((k) => k.isApp);
  assert.equal(app?.id, "apikey_app"); assert.equal(app?.name, "autopilot app");
  assert.equal(+app!.usd.toFixed(2), 12.5); assert.equal(+app!.today.toFixed(2), 2.5);
  assert.equal(r.keys.filter((k) => k.isApp).length, 1);
  assert.equal(r.keys.find((k) => k.id === null)?.usd, 0.1);
});

test("key names failing only costs the names", async () => {
  _resetCache();
  const r = await orgSpend({ key: "k", appKey: APP, now: T, fetchImpl: f((u) => u.includes("/analytics/cost") ? analytics([row("2026-11-27", "apikey_app", "100")]) : new Response("no", { status: 500 })) });
  assert.ok(r.state === "ok" && r.keys[0].name === null && !r.keys[0].isApp);
});

test("cached for 60 s", async () => {
  _resetCache();
  let n = 0;
  const impl = f((u) => { if (u.includes("time_bucket_width=1h")) n++; return u.includes("/analytics/cost") ? analytics([row("2026-11-27", "a", "100")]) : keysOk(); });
  await orgSpend({ key: "k", fetchImpl: impl, now: T });
  await orgSpend({ key: "k", fetchImpl: impl, now: T + 30_000 });
  assert.equal(n, 1);
  await orgSpend({ key: "k", fetchImpl: impl, now: T + 61_000 });
  assert.equal(n, 2);
});

test("follows next_page", async () => {
  _resetCache();
  const pages: string[] = [];
  const r = await orgSpend({ key: "k", now: T, fetchImpl: f((u) => {
    if (!u.includes("/analytics/cost")) return keysOk();
    if (u.includes("time_bucket_width=1h")) pages.push(u);
    return u.includes("page=p2") ? analytics([row("2026-11-26", "b", "200")]) : analytics([row("2026-11-27", "a", "100")], { has_more: true, next_page: "p2" });
  }) });
  assert.equal(pages.length, 2);
  assert.ok(r.state === "ok" && r.keys.length === 2);
});

test("new endpoint not offered (404): falls back to the daily report without a key split", async () => {
  _resetCache();
  const r = await orgSpend({ key: "k", now: T, fetchImpl: f((u) => u.includes("/analytics/") ? new Response("{}", { status: 404 }) : new Response(JSON.stringify({ data: [{ starting_at: "2026-11-26T00:00:00Z", results: [{ amount: "1250" }] }], has_more: false }), { status: 200 })) });
  assert.ok(r.state === "ok" && r.split === false && r.days[0].usd === 12.5 && r.keys.length === 0);
});

for (const [status, text] of [[401, "Admin key rejected"], [403, "Admin key rejected"], [429, "retry later"], [500, "retry later"]] as const) {
  test(`${status}: unavailable, never throws`, async () => {
    _resetCache();
    const r = await orgSpend({ key: "k", fetchImpl: f(() => new Response("{}", { status })), now: T });
    assert.equal(r.state, "unavailable"); assert.ok(r.state === "unavailable" && r.reason.includes(text)); assert.equal(r.state === "unavailable" && r.staleAt, null);
  });
}

test("timeout and bad shape are unavailable", async () => {
  _resetCache();
  const t = await orgSpend({ key: "k", fetchImpl: f(() => { throw new Error("timeout"); }), now: T });
  assert.equal(t.state, "unavailable");
  const s = await orgSpend({ key: "k", fetchImpl: f(() => new Response(JSON.stringify({ nope: 1 }), { status: 200 })), now: T });
  assert.ok(s.state === "unavailable" && s.reason.includes("Unexpected"));
});

test("after a good answer, a failure shows the last good one (up to 1 h)", async () => {
  _resetCache();
  await orgSpend({ key: "k", fetchImpl: f((u) => u.includes("/analytics/cost") ? analytics([row("2026-11-27", "a", "100")]) : keysOk()), now: T });
  const r = await orgSpend({ key: "k", fetchImpl: f(() => new Response("", { status: 500 })), now: T + 120_000 });
  assert.ok(r.state === "unavailable" && r.staleAt === T && r.days?.length === 1);
  const old = await orgSpend({ key: "k", fetchImpl: f(() => new Response("", { status: 500 })), now: T + 2 * 3600_000 });
  assert.ok(old.state === "unavailable" && old.staleAt === null);
});

test("hintMatches compares only head and tail of the key", () => {
  assert.equal(hintMatches("sk-ant-api03-Abc...WXYZ", APP), true);
  assert.equal(hintMatches("sk-ant-api03-Abc...0000", APP), false);
  assert.equal(hintMatches(null, APP), false);
  assert.equal(hintMatches("sk-ant-api03-Abc...WXYZ", undefined), false);
});

test("a failure on a later page is an error, not a silent fallback", async () => {
  _resetCache();
  const r = await orgSpend({ key: "k", now: T, fetchImpl: f((u) => !u.includes("/analytics/cost") ? keysOk() : u.includes("page=p2") ? new Response("{}", { status: 400 }) : analytics([row("2026-11-27", "a", "100")], { has_more: true, next_page: "p2" })) });
  assert.ok(r.state === "unavailable" && r.reason.includes("400"));
});

test("ranges stay within 31 days, the last two days come in hour buckets, nothing counts twice", async () => {
  _resetCache();
  const now = Date.parse("2027-03-05T06:48:00Z"), urls: string[] = [];
  const rows = [row("2026-12-24", "a", "100"), row("2027-03-01", "a", "200"), row("2027-03-04", "a", "300"),
    { starting_at: "2027-03-05T03:00:00Z", group: { api_key_id: "a" }, cost: { amount: "400" } }, { starting_at: "2027-03-05T05:00:00Z", group: { api_key_id: "a" }, cost: { amount: "999" } }];
  const impl = f((u) => { if (!u.includes("/analytics/cost")) return keysOk(); urls.push(u); return analytics(rows, { data_refreshed_at: "2027-03-05T05:20:00Z" }); });
  const r = await orgSpend({ key: "k", now, fetchImpl: impl });
  assert.ok(r.state === "ok" && r.split);
  assert.equal(urls.length, 4); assert.match(urls[0], /starting_at=2026-12-23/); assert.match(urls[3], /2027-03-04T00.*2027-03-05T06.*1h/);
  assert.equal(r.refreshedAt, "2027-03-05T05:00:00.000Z"); // whole hours only; our own count takes over from there, so the 05:00 row is left out
  assert.deepEqual(r.creditDays?.map((d) => [d.date, d.usd]), [["2026-12-24", 1], ["2027-03-01", 2], ["2027-03-04", 3], ["2027-03-05", 4]]);
  assert.equal(r.days[0].date, "2027-03-01"); // the page's own 30 days
  await orgSpend({ key: "k", now: now + 61_000, fetchImpl: impl });
  assert.equal(urls.length, 6); // the ranges that ended long ago are kept
});
test("the old report cannot give the credit once the Console reading is more than 30 days back", async () => {
  const old = f((u) => u.includes("/analytics/") ? new Response("{}", { status: 404 }) : new Response(JSON.stringify({ data: [{ starting_at: "2027-03-04T00:00:00Z", results: [{ amount: "1250" }] }] }), { status: 200 }));
  _resetCache();
  const late = await orgSpend({ key: "k", now: Date.parse("2027-03-05T06:00:00Z"), fetchImpl: old });
  assert.ok(late.state === "ok" && late.creditDays === null && late.days.length === 1);
});
