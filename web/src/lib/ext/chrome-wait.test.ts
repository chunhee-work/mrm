import { test } from "node:test";
import assert from "node:assert/strict";
import { checkWaitOf, chromeWaitOf, FILED_AFTER_MS, FRESH_MS } from "./chrome-wait";
import { DICTS, LANGS } from "../i18n";

const now = Date.parse("2026-12-05T12:00:00Z");
const fresh = new Date(now - 30_000);

test("only the live worker's own words say a case waits for its Chrome", () => {
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "chrome_full", lastSeenAt: fresh }, now), "full");
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "chrome_start_failed", lastSeenAt: fresh }, now), "broken");
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "chrome_scripts_old", lastSeenAt: fresh }, now), "broken");
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "no_account", lastSeenAt: fresh }, now), "broken"); // no Chrome is set up for the firm
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "shared_chrome", lastSeenAt: fresh }, now), "broken"); // another firm's login is in that Chrome
  assert.equal(chromeWaitOf({ status: "waiting_chrome", detail: "login_fails", lastSeenAt: fresh }, now), "broken"); // the worker has not been able to log in for ten minutes
  assert.equal(chromeWaitOf({ status: "waiting_login", detail: "not_logged_in", lastSeenAt: fresh }, now), null); // logged out, and the worker logs in again by itself
  assert.equal(chromeWaitOf({ status: "idle", detail: "no_account", lastSeenAt: fresh }, now), null); // its first ten minutes
  assert.equal(chromeWaitOf({ status: "waiting_login", detail: "shared_chrome", lastSeenAt: fresh }, now), null); // the same
  for (const s of [null, undefined, { status: "waiting_login", detail: "chrome_starting", lastSeenAt: fresh }, { status: "idle", detail: "no_work", lastSeenAt: fresh },
    { status: "connected", detail: null, lastSeenAt: fresh }, { status: "waiting_chrome", detail: "chrome_not_known", lastSeenAt: fresh }]) assert.equal(chromeWaitOf(s, now), null, JSON.stringify(s));
});

test("an old row counts while its worker is alive (a worker that nothing rings looks again only after hours), a row left by a stopped worker says nothing", () => {
  const old = { status: "waiting_chrome", detail: "chrome_full", lastSeenAt: new Date(now - FRESH_MS - 1) };
  assert.equal(chromeWaitOf(old, now), null);
  assert.equal(chromeWaitOf(old, now, false), null);
  assert.equal(chromeWaitOf(old, now, true), "full");
  assert.equal(chromeWaitOf({ ...old, status: "connected", detail: null }, now, true), null);
  assert.equal(chromeWaitOf({ ...old, lastSeenAt: null }, now, true), null);
});

test("a login check that is put back for ten minutes says that we are at work on it, whatever the reason and however often that changes", () => {
  const at = (action: string, minutes: number) => ({ action, at: new Date(now - minutes * 60_000) });
  assert.equal(FILED_AFTER_MS, 600_000);
  assert.equal(checkWaitOf([], now), null);
  assert.equal(checkWaitOf([at("save_consent", 60)], now), null); // the worker has not looked yet
  assert.equal(checkWaitOf([at("login_released_offline", 9), at("save_consent", 10)], now), null);
  assert.equal(checkWaitOf([at("login_released_offline", 10), at("save_consent", 11)], now), "broken");
  // counted from the first put-back, also when the newest reason is a new one
  assert.equal(checkWaitOf([at("login_released_not_login_page", 1), at("login_released_offline", 12), at("save_consent", 13)], now), "broken");
  // an answer of Merimen or a new save ends it: only what came after counts
  assert.equal(checkWaitOf([at("login_released_offline", 2), at("login_unclear", 3), at("login_released_offline", 40), at("save_consent", 41)], now), null);
  assert.equal(checkWaitOf([at("save_consent", 1), at("login_released_no_account", 90)], now), null);
  assert.equal(checkWaitOf([at("login_unclear", 15), at("login_released_offline", 40)], now), null);
  // it ends by itself, or its place is taken by other accounts for now
  for (const why of ["chrome_starting", "steps_running"]) assert.equal(checkWaitOf([at(`login_released_${why}`, 30), at("login_released_offline", 60)], now), null, why);
  assert.equal(checkWaitOf([at("login_released_chrome_full", 0)], now), "full");
  assert.equal(checkWaitOf([at("login_released_chrome_start_failed", 1), at("login_released_chrome_starting", 12)], now), "broken");
});

test("both lines are written in every language", () => {
  for (const lang of LANGS) for (const k of ["list.s.chromeFull", "list.s.chromeBroken", "list.s.chromeCar"]) assert.ok((DICTS[lang] as Record<string, string>)[k], `${lang} ${k}`);
});
