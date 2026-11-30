import test from "node:test";
import assert from "node:assert/strict";
import { langCookies } from "./lang-cookie";

test("on the real domain the language is kept for both hosts, and the one-host copy is removed first", () => {
  for (const host of ["autopilotclaim.com", "app.autopilotclaim.com", "www.autopilotclaim.com"]) {
    const [drop, keep] = langCookies("zh", host);
    assert.match(drop, /^lang=; .*max-age=0/); assert.doesNotMatch(drop, /domain=/);
    assert.match(keep, /^lang=zh; .*domain=\.autopilotclaim\.com$/);
  }
});

test("anywhere else (localhost, a preview address, a look-alike domain) it stays a plain one-host cookie", () => {
  for (const host of ["localhost", "mrm-abc.vercel.app", "notautopilotclaim.com"]) assert.deepEqual(langCookies("ms", host), ["lang=ms; path=/; max-age=31536000; samesite=lax"]);
});
