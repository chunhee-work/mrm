import test from "node:test";
import assert from "node:assert/strict";
import { internalEmails, missingConfig, parseEmailList, REQUIRED_CONFIG, REQUIRED_ON } from "./config";

test("parseEmailList trims, lowercases, dedupes and drops empties", () => {
  assert.deepEqual(parseEmailList("  A@x.com, a@X.com ,, b@y.com ").emails, ["a@x.com", "b@y.com"]);
  assert.equal(parseEmailList("a@x.com").valid, true);
  assert.equal(parseEmailList("a@x.com, nope").valid, false);
});
test("internalEmails always holds the smoke account plus admins and extras", () => {
  const l = internalEmails("Owner@x.com", "tester@x.com");
  assert.ok(l.includes("smoke-tester@autoclaim.invalid") && l.includes("owner@x.com") && l.includes("tester@x.com"));
  assert.deepEqual(internalEmails(undefined, undefined), ["smoke-tester@autoclaim.invalid"]);
});
test("health only ever names the fixed setting list", () => {
  assert.deepEqual(missingConfig({}), [...REQUIRED_CONFIG, ...REQUIRED_ON.map((k) => `${k} (must be "on")`)]);
  // a switch that is set but is not the exact word "on" counts as off, so it is named too
  assert.deepEqual(missingConfig({ ...Object.fromEntries([...REQUIRED_CONFIG, "VERCEL_BLOB_STORE_ID"].map((k) => [k, "x"])), PHOTO_WORKER: "On", WORKER_UI: "on " }), ['PHOTO_WORKER (must be "on")', 'WORKER_UI (must be "on")']);
  assert.deepEqual(missingConfig({ DATABASE_URL: "x", SOMETHING_ELSE: "y" }).includes("SOMETHING_ELSE" as never), false);
});
test("the website's EXT_CONNECT (old in-page Merimen window) is meant to be off, so Health never asks for it", () => {
  for (const v of [undefined, "off", "on"]) assert.equal(missingConfig({ EXT_CONNECT: v }).some((k) => k.startsWith("EXT_CONNECT")), false, String(v));
});

test("the file store is R2 (all four names) or Vercel Blob; a half-set R2 names what is missing", () => {
  const base = { ...Object.fromEntries(REQUIRED_CONFIG.filter((k) => k !== "BLOB_READ_WRITE_TOKEN").map((k) => [k, "x"])), ...Object.fromEntries(REQUIRED_ON.map((k) => [k, "on"])) };
  assert.deepEqual(missingConfig({ ...base, R2_ACCOUNT_ID: "0123456789abcdef0123456789abcdef", R2_ACCESS_KEY_ID: "b", R2_SECRET_ACCESS_KEY: "c", R2_BUCKET: "case-files", VERCEL_BLOB_STORE_ID: "s" }), []);
  assert.deepEqual(missingConfig({ ...base, R2_ACCOUNT_ID: "0123456789abcdef0123456789abcdef", R2_ACCESS_KEY_ID: "b", R2_SECRET_ACCESS_KEY: "c", R2_BUCKET: "case-files" }), ["VERCEL_BLOB_STORE_ID"]);
  // a mistyped account id is named, and the store is then missing too (nothing else is set up)
  assert.deepEqual(missingConfig({ ...base, R2_ACCOUNT_ID: "https://dash", R2_ACCESS_KEY_ID: "b", R2_SECRET_ACCESS_KEY: "c", R2_BUCKET: "case-files" }), ["BLOB_READ_WRITE_TOKEN", "R2_ACCOUNT_ID"]);
  assert.deepEqual(missingConfig({ ...base, R2_ACCOUNT_ID: "0123456789abcdef0123456789abcdef", R2_ACCESS_KEY_ID: "b", R2_SECRET_ACCESS_KEY: "c", R2_BUCKET: "Case_Files" }), ["BLOB_READ_WRITE_TOKEN", "R2_BUCKET"]);
  assert.deepEqual(missingConfig({ ...base, BLOB_READ_WRITE_TOKEN: "t" }), []);
  assert.deepEqual(missingConfig({ ...base, BLOB_READ_WRITE_TOKEN: "t", R2_BUCKET: "d" }), ["R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"]);
});
