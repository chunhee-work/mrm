import { test } from "node:test";
import assert from "node:assert/strict";
import { chromeWaitOf, FRESH_MS } from "./chrome-wait";
import { DICTS, LANGS } from "../i18n";

const now = Date.parse("2026-12-05T12:00:00Z");
const fresh = new Date(now - 30_000);

test("only the live worker's own words say a case waits for its Chrome", () => {
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "chrome_full", lastSeenAt: fresh }, now), "full");
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "chrome_start_failed", lastSeenAt: fresh }, now), "broken");
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "chrome_scripts_old", lastSeenAt: fresh }, now), "broken");
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "no_account", lastSeenAt: fresh }, now), "broken"); // no Chrome is set up for the firm
  assert.equal(chromeWaitOf({ status: "idle", detail: "no_account", lastSeenAt: fresh }, now), null); // its first ten minutes
  for (const s of [null, undefined, { status: "waiting_login", detail: "chrome_starting", lastSeenAt: fresh }, { status: "idle", detail: "no_work", lastSeenAt: fresh },
    { status: "connected", detail: null, lastSeenAt: fresh }, { status: "waiting_chrome", detail: "chrome_not_known", lastSeenAt: fresh }]) assert.equal(chromeWaitOf(s, now), null, JSON.stringify(s));
});

test("the wait is still said between two looks of a worker that nothing rings (every 30 minutes)", () => {
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "chrome_full", lastSeenAt: new Date(now - 31 * 60_000) }, now), "full");
});

test("a row left by a stopped worker says nothing", () => {
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "chrome_full", lastSeenAt: new Date(now - FRESH_MS - 1) }, now), null);
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "chrome_full", lastSeenAt: null }, now), null);
});

test("both lines are written in every language", () => {
  for (const lang of LANGS) for (const k of ["list.s.chromeFull", "list.s.chromeBroken", "list.s.chromeCar"]) assert.ok((DICTS[lang] as Record<string, string>)[k], `${lang} ${k}`);
});
