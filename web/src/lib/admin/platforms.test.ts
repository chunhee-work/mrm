import test from "node:test";
import assert from "node:assert/strict";
import { factsAgeDays, fmtAmount, pctOf, platforms, projectMonth, statusOf, totals, type Readings } from "./platforms";

const GB = 1024 ** 3;
const base = (over: Partial<Readings> = {}): Readings => ({
  now: new Date("2026-12-08T06:00:00Z"),
  neon: { dbBytes: 13_615_104, cuHours: 10, periodStart: "2026-12-01T00:00:00Z", periodEnd: "2027-01-01T00:00:00Z" },
  r2: { bytes: 53_452_452, objects: 486 },
  anthropic: { monthUsd: 0.75, source: "ours", credit: null },
  jev: { monthCalls: 0, monthUsd: 0 },
  resend: { month: 2, today: 0 },
  payments: { lsSales: 0, lsUsd: 0, toyyibSales: 0, mode: "test" },
  github: { minutes: 1346, runs: 798, isPrivate: false },
  mac: { online: true, cpu: 2, memUsedGb: 8, memTotalGb: 16, diskUsedGb: 100, diskTotalGb: 228, busy: 0, slots: 20 },
  ...over,
});
const get = (r: Readings, id: string) => platforms(r).find((p) => p.id === id)!;

test("percent needs both sides and a limit", () => {
  assert.equal(pctOf({ used: 25, limit: 100 }), 25);
  assert.equal(pctOf({ used: null, limit: 100 }), null);
  assert.equal(pctOf({ used: 5, limit: null }), null);
});
test("month projection is linear and waits for the first hour", () => {
  const s = new Date("2026-12-01T00:00:00Z"), e = new Date("2027-01-01T00:00:00Z");
  assert.equal(projectMonth(10, s, e, new Date("2026-12-01T00:30:00Z")), null);
  assert.equal(Math.round(projectMonth(31, s, e, new Date("2026-12-11T00:00:00Z"))!), 96);
});
test("status: OK under 70, Watch from 70, Act now from 90 (used now only; the pace is not a colour)", () => {
  assert.equal(statusOf([{ label: "x", used: 69, limit: 100, unit: "count", source: "live" }]), "ok");
  assert.equal(statusOf([{ label: "x", used: 70, limit: 100, unit: "count", source: "live" }]), "watch");
  assert.equal(statusOf([{ label: "x", used: 10, limit: 100, unit: "count", source: "live", projected: 95 }]), "ok");
  assert.equal(statusOf([{ label: "x", used: 99, limit: null, unit: "count", source: "live" }]), "ok");
});
test("Neon on pace to run out still says the day in the (i), but its glow follows the bar", () => {
  const n = get(base({ neon: { dbBytes: 1, cuHours: 42.7, periodStart: "2026-12-01T00:00:00Z", periodEnd: "2027-01-01T00:00:00Z" } }), "neon");
  assert.equal(n.status, "ok");
  assert.match(n.warn ?? "", /around 18 Dec/);
  const calm = get(base(), "neon");
  assert.equal(calm.warn, undefined);
  assert.equal(calm.status, "ok");
});
test("Neon without a key shows the reason, never a zero", () => {
  const n = get(base({ neon: { dbBytes: 5, cuHours: null, periodStart: null, periodEnd: null, missing: "Needs NEON_API_KEY and NEON_PROJECT_ID" } }), "neon");
  const c = n.meters.find((m) => m.label.startsWith("Compute"))!;
  assert.equal(c.used, null); assert.match(c.missing!, /NEON_API_KEY/);
});
test("Mac mini: always green (owner); offline or a disk over 90% still explains in the (i)", () => {
  const off = get(base({ mac: { ...base().mac, online: false } }), "mac");
  assert.equal(off.status, "ok"); assert.match(off.warn ?? "", /offline/);
  const full = get(base({ mac: { ...base().mac, diskUsedGb: 213, diskTotalGb: 228 } }), "mac");
  assert.equal(full.status, "ok"); assert.match(full.warn ?? "", /93% full/);
  assert.equal(get(base(), "mac").warn, undefined);
});
test("Anthropic: free up to the US$200 monthly credit, then only the part above it", () => {
  const under = get(base({ anthropic: { monthUsd: 60.76, source: "live", credit: null } }), "anthropic");
  assert.equal(under.monthlyUsd, 0); assert.equal(under.plan, "API");
  assert.equal(under.meters[0].limit, 200); assert.equal(under.meters[0].used, 60.76);
  assert.equal(+get(base({ anthropic: { monthUsd: 250, source: "live", credit: null } }), "anthropic").monthlyUsd!.toFixed(2), 50);
});
test("Jev is free; no plan subtitle says Free", () => {
  assert.equal(get(base(), "jev").monthlyUsd, 0);
  for (const p of platforms(base())) assert.doesNotMatch(p.plan, /free/i, p.id);
  assert.equal(get(base(), "vercel").meters.length, 0);
});
test("R2 costs nothing until 10 GB", () => {
  assert.equal(get(base(), "r2").monthlyUsd, 0);
  assert.equal(+get(base({ r2: { bytes: 12 * GB, objects: 1 } }), "r2").monthlyUsd!.toFixed(3), 0.03);
});
test("payment fees follow each provider's price", () => {
  const r = base({ payments: { lsSales: 2, lsUsd: 50, toyyibSales: 4, mode: "live" } });
  assert.equal(get(r, "lemonsqueezy").monthlyUsd, 3.5);
  assert.equal(+get(r, "toyyibpay").monthlyUsd!.toFixed(2), 0.96);
});
test("GitHub: no limit while public, 2,000 when private", () => {
  assert.equal(get(base(), "github").meters[0].limit, null);
  assert.equal(get(base({ github: { minutes: 10, runs: 1, isPrivate: true } }), "github").meters[0].limit, 2000);
});
test("totals count unknown costs apart", () => {
  const t = totals(platforms(base()));
  assert.equal(t.unknown, 0); // owner 2026-12-08: xAI and OpenAI rows removed, every row has a number
  assert.ok(t.usd > 0.5 && t.usd < 3); // the Mac mini is our own machine: Free (owner 2026-12-08)
});
test("every platform has a sentence and a link", () => {
  for (const p of platforms(base())) { assert.ok(p.does.length > 20, p.id); assert.ok(p.link, p.id); }
});
test("formats", () => {
  assert.equal(fmtAmount(13_615_104, "bytes"), "13 MB");
  assert.equal(fmtAmount(10 * GB, "bytes"), "10 GB");
  assert.equal(fmtAmount(42.7, "hours"), "43 h");
  assert.equal(fmtAmount(8.5, "count"), "9");
  assert.equal(fmtAmount(213.2, "gb"), "213 GB");
  assert.equal(fmtAmount(null, "count"), "–");
  assert.equal(factsAgeDays(new Date("2027-03-10T00:00:00Z"), "2026-12-08"), 92);
});
test("Neon compute without a key is tagged Estimate and says why", () => {
  const n = get(base({ neon: { dbBytes: 1, cuHours: 40, periodStart: "2026-12-01T00:00:00Z", periodEnd: "2027-01-01T00:00:00Z", estimated: true } }), "neon");
  assert.equal(n.meters[1].source, "estimate"); assert.match(n.costNote, /never sleeps/);
});
test("cycles restart on their own day; countdown is in Malaysia days", async () => {
  const { cycleOf, countdown, inDays } = await import("./platforms");
  assert.deepEqual(cycleOf(new Date("2026-12-08T00:00:00Z"), 14).end.toISOString(), "2026-12-14T00:00:00.000Z");
  assert.deepEqual(cycleOf(new Date("2026-12-20T00:00:00Z"), 14).start.toISOString(), "2026-12-14T00:00:00.000Z");
  const c = countdown("2027-01-01T00:00:00Z", new Date("2026-12-08T07:00:00Z"));
  assert.equal(c.day, "1 Jan"); assert.equal(c.days, 24);
  assert.equal(inDays(0), "today"); assert.equal(inDays(1), "tomorrow"); assert.equal(inDays(5), "in 5 days");
});
test("every monthly quota says when it resets", () => {
  const list = platforms(base());
  for (const id of ["neon", "resend", "github"]) assert.ok(get(base(), id).meters.some((m) => m.resetsAt), id);
  assert.match(get(base({ neon: { dbBytes: 1, cuHours: 42.7, periodStart: "2026-12-01T00:00:00Z", periodEnd: "2027-01-01T00:00:00Z" } }), "neon").warn ?? "", /in 10 days.*resets on 1 Jan/);
  assert.ok(list.length >= 12);
});
test("no projection in the first 3 days, so early events never cry Act now", async () => {
  const { cycleOf, RESEND_CYCLE_DAY, RESEND_CYCLE_MINUTE } = await import("./platforms");
  const r = base({ now: new Date("2026-12-14T16:00:00Z"), resend: { month: 10, today: 10 } });
  const m = get(r, "resend").meters[0];
  assert.equal(m.projected, null); assert.equal(get(r, "resend").status, "ok");
  assert.equal(cycleOf(new Date("2026-12-14T10:00:00Z"), RESEND_CYCLE_DAY, RESEND_CYCLE_MINUTE).start.toISOString(), "2026-11-14T13:58:00.000Z");
});
test("our database down: counts are unknown, not zero, and the Mac mini is not called offline", () => {
  const r = base({ dbDown: true, mac: { online: false, cpu: null, memUsedGb: null, memTotalGb: null, diskUsedGb: null, diskTotalGb: null, busy: 0, slots: null } });
  const resend = get(r, "resend"), mac = get(r, "mac");
  assert.equal(resend.meters[0].used, null);
  assert.match(resend.meters[0].missing ?? "", /database/);
  assert.equal(get(r, "lemonsqueezy").monthlyUsd, null);
  assert.equal(mac.status, "ok");
  assert.doesNotMatch(mac.warn ?? "", /offline/);
});
test("Neon warning says when it rests on our estimate", () => {
  const p = get(base({ neon: { dbBytes: 1, cuHours: 40, periodStart: "2026-12-01T00:00:00Z", periodEnd: "2027-01-01T00:00:00Z", estimated: true } }), "neon");
  assert.match(p.warn ?? "", /^By our estimate/);
});
test("Anthropic glow follows its bar (used now), not the month-end pace", () => {
  const r = base({ now: new Date("2026-12-08T09:00:00Z"), anthropic: { monthUsd: 60.76, source: "live", credit: null } });
  assert.equal(get(r, "anthropic").status, "ok");
  assert.equal(get(base({ anthropic: { monthUsd: 150, source: "live", credit: null } }), "anthropic").status, "watch");
  assert.equal(get(base({ anthropic: { monthUsd: 190, source: "live", credit: null } }), "anthropic").status, "act");
});

test("anthropic credit is a one-off grant that ends on its expiry date, with the bought balance in the note", () => {
  const r = base({ now: new Date("2026-12-10T05:00:00Z"), anthropic: { monthUsd: 90, source: "live", credit: { used: 128.37, total: 200, expires: "2026-12-23", purchasedLeft: 17.73, purchasedAsOf: "2026-12-10" } } });
  const a = get(r, "anthropic");
  assert.equal(a.monthlyUsd, 0);
  assert.equal(a.meters[0].used, 128.37); assert.equal(a.meters[0].expires, true);
  assert.match(a.costNote, /17\.73/);
  assert.match(a.meters[0].resetsAt ?? "", /^2026-12-23/);
});

test("review r12: bought credit under US$5 marks the Anthropic tile itself, not only its cost note", () => {
  const low = get(base({ now: new Date("2026-12-10T05:00:00Z"), anthropic: { monthUsd: 90, source: "live", credit: { used: 10, total: 200, expires: "2026-12-23", purchasedLeft: 3.2, purchasedAsOf: "2026-12-10" } } }), "anthropic");
  assert.equal(low.status, "act"); assert.match(low.warn ?? "", /almost used up/);
  const fine = get(base({ now: new Date("2026-12-10T05:00:00Z"), anthropic: { monthUsd: 90, source: "live", credit: { used: 10, total: 200, expires: "2026-12-23", purchasedLeft: 17.73, purchasedAsOf: "2026-12-10" } } }), "anthropic");
  assert.equal(fine.warn, undefined); assert.equal(fine.status, "ok");
});

test("review r13: with no credit reading after the grant ended, the whole month is paid and the tile asks to check the balance", () => {
  const a = get(base({ now: new Date("2026-12-24T05:00:00Z"), anthropic: { monthUsd: 90, source: "ours", credit: null } }), "anthropic");
  assert.equal(a.monthlyUsd, 90); assert.equal(a.status, "watch"); assert.match(a.warn ?? "", /could not be read/);
  assert.equal(a.meters.length, 0); assert.doesNotMatch(a.costNote, /we pay only above it/);
  const before = get(base({ now: new Date("2026-12-10T05:00:00Z"), anthropic: { monthUsd: 90, source: "ours", credit: null } }), "anthropic");
  assert.equal(before.monthlyUsd, 0); assert.equal(before.meters.length, 1);
});
