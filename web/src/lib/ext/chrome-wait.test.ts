import { test } from "node:test";
import assert from "node:assert/strict";
import { chromeFull } from "./chrome-wait";
import { DICTS, LANGS } from "../i18n";

test("only the worker's own words mean every Chrome is busy", () => {
  assert.equal(chromeFull({ status: "waiting_chrome", detail: "chrome_full" }), true);
  for (const s of [null, undefined, { status: "waiting_chrome", detail: "chrome_start_failed" }, { status: "waiting_login", detail: "chrome_starting" },
    { status: "idle", detail: "no_work" }, { status: "connected", detail: null }]) assert.equal(chromeFull(s), false, JSON.stringify(s));
});

test("the line is written in every language", () => {
  for (const lang of LANGS) assert.ok((DICTS[lang] as Record<string, string>)["list.s.chromeFull"], lang);
});
