// Cloudflare Turnstile, server half (plan #222): on/off, the production build guard, the answer Cloudflare gives, and the gate's
// order. The parts that count in the database (log-in while Cloudflare is down, alerts) are in auth.test.ts, on a real database.
import { beforeEach, test } from "node:test";
import assert from "node:assert/strict";
import { turnstileBuildProblem, turnstileState } from "../../turnstile-guard.mjs";
import { TURNSTILE_ACTIONS, isSmokeAddress, isTurnstilePath, widgetFailure } from "./turnstile-actions";
import { SMOKE_EMAIL } from "./admin/config";
import { VERIFY_URL, forgetOutage, internalAuthCall, isInternalAuthCall, siteverify, turnstileGate, turnstileSiteKey } from "./turnstile";

const REAL = { TURNSTILE_SECRET_KEY: "0x4AAAAAAArealsecret", NEXT_PUBLIC_TURNSTILE_SITE_KEY: "0x4AAAAAAArealsite", TURNSTILE_HOSTNAMES: "app.example.com, Example.com" };
const TEST = { TURNSTILE_SECRET_KEY: "1x0000000000000000000000000000000AA", NEXT_PUBLIC_TURNSTILE_SITE_KEY: "1x00000000000000000000AA" };
type Call = { url: string; body: URLSearchParams };
function cf(answer: unknown, opts: { status?: number; throws?: boolean; text?: boolean } = {}) {
  const calls: Call[] = [];
  const f = (async (url: string, init: RequestInit) => {
    calls.push({ url, body: init.body as URLSearchParams });
    if (opts.throws) throw new TypeError("fetch failed");
    return new Response(opts.text ? "<html>oops</html>" : JSON.stringify(answer), { status: opts.status ?? 200, headers: { "content-type": "application/json" } });
  }) as unknown as typeof fetch;
  return { f, calls };
}
const ok = (action: string, hostname = "app.example.com") => ({ success: true, action, hostname, "error-codes": [] });
const headers = (token?: string) => new Headers(token === undefined ? {} : { "x-captcha-response": token });
const noBackground = () => { throw new Error("no background work expected"); };

beforeEach(() => forgetOutage());

test("on exactly when both keys are set and TURNSTILE_ENFORCE is not off; off on both sides otherwise", () => {
  assert.equal(turnstileState(REAL).on, true);
  assert.equal(turnstileSiteKey(REAL), REAL.NEXT_PUBLIC_TURNSTILE_SITE_KEY);
  for (const env of [{}, { TURNSTILE_SECRET_KEY: "x" }, { NEXT_PUBLIC_TURNSTILE_SITE_KEY: "y" }, { ...REAL, TURNSTILE_ENFORCE: "off" }, { ...REAL, TURNSTILE_ENFORCE: " OFF " }]) {
    const s = turnstileState(env);
    assert.equal(s.on, false, JSON.stringify(env));
    assert.equal(s.siteKey, null, "the page gets no key, so it shows no widget");
    assert.equal(turnstileSiteKey(env), null);
  }
  assert.equal(turnstileState(TEST).test, true);
  assert.equal(turnstileState(REAL).test, false);
});

test("the page's key and the server's decision agree for every combination", async () => {
  const combos = [{}, { TURNSTILE_SECRET_KEY: REAL.TURNSTILE_SECRET_KEY }, { NEXT_PUBLIC_TURNSTILE_SITE_KEY: REAL.NEXT_PUBLIC_TURNSTILE_SITE_KEY }, REAL, { ...REAL, TURNSTILE_ENFORCE: "off" }];
  for (const env of combos) {
    const page = turnstileSiteKey(env) !== null;
    const refused = await turnstileGate({ path: "/sign-up/email", body: {}, headers: headers() }, { env, background: noBackground });
    assert.equal(refused !== null, page, JSON.stringify(env));
  }
});

test("a production build stops on a half-set, test-key, missing or local-only setup; other builds are never stopped", () => {
  const prod = (e: Record<string, string>) => turnstileBuildProblem({ VERCEL_ENV: "production", ...e });
  assert.equal(prod(REAL), null);
  assert.match(prod({ TURNSTILE_SECRET_KEY: "a" }) ?? "", /both/);
  assert.match(prod({ NEXT_PUBLIC_TURNSTILE_SITE_KEY: "a" }) ?? "", /both/);
  assert.match(prod({ ...REAL, TURNSTILE_SECRET_KEY: TEST.TURNSTILE_SECRET_KEY }) ?? "", /test key/);
  assert.match(prod({ ...REAL, NEXT_PUBLIC_TURNSTILE_SITE_KEY: "3x00000000000000000000FF" }) ?? "", /test key/);
  assert.match(prod({}) ?? "", /missing/);
  assert.equal(prod({ TURNSTILE_ENFORCE: "off" }), null, "off on purpose");
  assert.match(prod({ ...REAL, TURNSTILE_HOSTNAMES: "" }) ?? "", /TURNSTILE_HOSTNAMES/);
  assert.match(prod({ ...REAL, TURNSTILE_HOSTNAMES: "https://app.example.com" }) ?? "", /plain host names/);
  assert.match(prod({ ...REAL, TURNSTILE_HOSTNAMES: "app.example.com:443" }) ?? "", /plain host names/);
  assert.equal(prod({ ...REAL, BETTER_AUTH_URL: "https://app.example.com" }), null, "the app host is listed");
  assert.match(prod({ ...REAL, BETTER_AUTH_URL: "https://app.other.com" }) ?? "", /app host app\.other\.com/);
  assert.match(prod({ ...REAL, TURNSTILE_VERIFY_URL: "http://10.255.255.1/" }) ?? "", /local runs only/);
  for (const v of [undefined, "preview", "development"]) assert.equal(turnstileBuildProblem({ VERCEL_ENV: v, TURNSTILE_SECRET_KEY: "a" }), null, String(v));
});

test("the three checked paths, one action each, shared with the pages", () => {
  assert.deepEqual(TURNSTILE_ACTIONS, { "/sign-up/email": "signup", "/sign-in/email": "login", "/request-password-reset": "reset" });
  for (const p of ["/sign-up/email", "/sign-in/email", "/request-password-reset"]) assert.ok(isTurnstilePath(p));
  for (const p of ["/send-verification-email", "/reset-password", "/change-password", "/forget-password", "/sign-out", undefined, "toString"]) assert.equal(isTurnstilePath(p), false, String(p));
});

test("Cloudflare's answer: success, the right action and a listed host pass; anything else fails", async () => {
  const run = (answer: unknown, env: Record<string, string> = REAL) => siteverify("tok", "signup", env.TURNSTILE_SECRET_KEY, turnstileState(env).test, env, cf(answer).f);
  assert.equal(await run(ok("signup")), "pass");
  assert.equal(await run(ok("signup", "EXAMPLE.com")), "pass", "host compared without case");
  assert.equal(await run(ok("login")), "fail", "wrong action");
  assert.equal(await run({ success: true, hostname: "app.example.com" }), "fail", "no action at all");
  assert.equal(await run(ok("signup", "evil.example.net")), "fail", "unlisted host");
  assert.equal(await run({ success: false, "error-codes": ["invalid-input-response"] }), "fail");
  assert.equal(await run({ success: false, "error-codes": ["timeout-or-duplicate"] }), "fail");
  // a test secret: only success counts (test keys answer a made-up host and no real action)
  assert.equal(await run({ success: true, hostname: "example.com", action: "" }, TEST), "pass");
  assert.equal(await run({ success: false, "error-codes": ["invalid-input-response"] }, TEST), "fail");
});

test("a wrong or missing secret is a configuration error, never a user failure", async () => {
  for (const code of ["missing-input-secret", "invalid-input-secret"])
    assert.equal(await siteverify("tok", "login", "s", false, REAL, cf({ success: false, "error-codes": [code] }).f), "config");
});

test("network error, 5xx, a body that is not JSON: Cloudflare cannot be reached", async () => {
  assert.equal(await siteverify("t", "login", "s", false, REAL, cf(null, { throws: true }).f), "down");
  forgetOutage();
  assert.equal(await siteverify("t", "login", "s", false, REAL, cf({}, { status: 503 }).f), "down");
  forgetOutage();
  assert.equal(await siteverify("t", "login", "s", false, REAL, cf(null, { text: true }).f), "down");
});

test("a 4xx never opens log-in: a token's fault fails the check, anything else is a configuration error; 408 is not reaching it; 429 is 'limited'", async () => {
  forgetOutage();
  assert.equal(await siteverify("t", "login", "s", false, REAL, cf({ success: false, "error-codes": ["invalid-input-secret"] }, { status: 401 }).f), "config");
  assert.equal(await siteverify("t", "login", "s", false, REAL, cf({ success: false, "error-codes": ["bad-request"] }, { status: 400 }).f), "config", "a refused call is ours to fix");
  assert.equal(await siteverify("t", "login", "s", false, REAL, cf({ success: false, "error-codes": ["invalid-input-secret"] }, { status: 400 }).f), "config", "Cloudflare's real answer to a bad secret (400)");
  assert.equal(await siteverify("unavailable", "login", "s", false, REAL, cf({ success: false, "error-codes": ["invalid-input-response"] }, { status: 400 }).f), "fail", "a junk token is the token's fault, never a config alert");
  assert.equal(await siteverify("t", "login", "s", false, REAL, cf({ success: false, "error-codes": ["invalid-input-response"] }).f), "fail", "a bad token (200) is a failed check");
  assert.equal(await siteverify("t", "login", "s", false, REAL, cf({ success: false, "error-codes": ["bad-request"] }).f), "config", "a 200 with a code that is not the token's fault reaches the owner");
  assert.equal(await siteverify("t", "login", "s", false, REAL, cf({ success: false }).f), "config", "a refusal with no code at all is not the visitor's fault either");
  forgetOutage();
  assert.equal(await siteverify("t", "login", "s", false, REAL, cf(null, { status: 403, text: true }).f), "config", "an edge's error page never opens log-in");
  forgetOutage();
  assert.equal(await siteverify("t", "login", "s", false, REAL, cf({ success: false }, { status: 429 }).f), "limited", "rate-limited by Cloudflare");
  forgetOutage();
});

test("Cloudflare's own internal-error is treated as not reaching it (log-in may go on within its budgets)", async () => {
  forgetOutage();
  assert.equal(await siteverify("t", "login", "s", false, REAL, cf({ success: false, "error-codes": ["internal-error"] }).f), "down");
  forgetOutage();
});

test("what is sent: the secret and the token only (no visitor address), once, to Cloudflare", async () => {
  const { f, calls } = cf(ok("signup"));
  await siteverify("the-token", "signup", "the-secret", false, REAL, f);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, VERIFY_URL);
  assert.deepEqual([...calls[0].body.keys()].sort(), ["response", "secret"]);
  assert.equal(calls[0].body.get("response"), "the-token");
});

test("the stand-in Cloudflare address is used only off Vercel (local runs and CI)", async () => {
  for (const [VERCEL_ENV, want] of [[undefined, "http://127.0.0.1:9/x"], ["preview", VERIFY_URL], ["production", VERIFY_URL]] as const) {
    const { f, calls } = cf(ok("signup"));
    await siteverify("t", "signup", "s", false, { ...REAL, VERCEL_ENV, TURNSTILE_VERIFY_URL: "http://127.0.0.1:9/x" }, f);
    assert.equal(calls[0].url, want, String(VERCEL_ENV));
  }
});

test("one blip never stops the check; two in a row are remembered 30 s, then Cloudflare is asked again", async () => {
  let t = 1_000_000;
  const now = () => t;
  const down = cf(null, { throws: true });
  const up = cf(ok("signup"));
  assert.equal(await siteverify("t", "signup", "s", false, REAL, down.f, now), "down");
  assert.equal(await siteverify("t", "signup", "s", false, REAL, up.f, now), "pass", "one failure, then a success: checked as usual");
  assert.equal(await siteverify("t", "signup", "s", false, REAL, down.f, now), "down");
  assert.equal(await siteverify("t", "signup", "s", false, REAL, down.f, now), "down");
  const asked = down.calls.length;
  assert.equal(await siteverify("t", "signup", "s", false, REAL, up.f, now), "down", "remembered: not asked");
  assert.equal(down.calls.length + up.calls.length, asked + 1);
  t += 30_001;
  assert.equal(await siteverify("t", "signup", "s", false, REAL, up.f, now), "pass", "after 30 s it asks again, and a success clears it");
});

test("any answer from Cloudflare (a 429, a 4xx) breaks a run of misses: miss, 429, miss is not an outage", async () => {
  forgetOutage();
  const down = cf(null, { throws: true });
  const up = cf(ok("signup"));
  assert.equal(await siteverify("t", "signup", "s", false, REAL, down.f), "down");
  assert.equal(await siteverify("t", "signup", "s", false, REAL, cf({}, { status: 429 }).f), "limited");
  assert.equal(await siteverify("t", "signup", "s", false, REAL, down.f), "down");
  assert.equal(await siteverify("t", "signup", "s", false, REAL, up.f), "pass", "not remembered as an outage");
  forgetOutage();
});

test("the gate's order: off → nothing; smoke log-in → before any token check; then the token's form; then Cloudflare", async () => {
  const gate = (path: string, body: unknown, h: Headers, f = cf(ok(TURNSTILE_ACTIONS[path as keyof typeof TURNSTILE_ACTIONS] ?? "")).f, env: Record<string, string | undefined> = REAL) =>
    turnstileGate({ path, body, headers: h }, { env, fetchImpl: f, background: noBackground });
  // off: no parsing, no call, no answer of its own
  const none = cf(ok("login"));
  assert.equal(await gate("/sign-in/email", { email: "a@b.c" }, headers(), none.f, { ...REAL, TURNSTILE_ENFORCE: "off" }), null);
  assert.equal(none.calls.length, 0);
  // the smoke account's tokenless API log-in goes on, in any case and with spaces around it, without asking Cloudflare
  for (const email of ["smoke-tester@autoclaim.invalid", "  SMOKE-tester@AUTOCLAIM.invalid "]) assert.equal(await gate("/sign-in/email", { email }, headers(), none.f), null);
  assert.equal(none.calls.length, 0);
  // ... but only that exact address, and only on log-in
  for (const email of ["smoke-tester@autoclaim.invalid.x", "xsmoke-tester@autoclaim.invalid", "other@autoclaim.invalid"])
    assert.equal((await gate("/sign-in/email", { email }, headers()))?.code, "CAPTCHA_FAILED", email);
  assert.equal((await gate("/sign-up/email", { email: "smoke-tester@autoclaim.invalid" }, headers()))?.code, "CAPTCHA_FAILED");
  assert.equal((await gate("/request-password-reset", { email: "smoke-tester@autoclaim.invalid" }, headers()))?.code, "CAPTCHA_FAILED");
  // the token's form, before any call
  const never = cf(ok("signup"));
  for (const tok of ["", "x".repeat(2049)]) assert.equal((await gate("/sign-up/email", {}, headers(tok), never.f))?.code, "CAPTCHA_FAILED");
  assert.equal(never.calls.length, 0);
  // then Cloudflare
  assert.equal(await gate("/sign-up/email", {}, headers("x".repeat(2048))), null);
  assert.equal((await gate("/sign-up/email", {}, headers("tok"), cf(ok("login")).f))?.code, "CAPTCHA_FAILED");
  // other paths are never checked
  assert.equal(await gate("/send-verification-email", {}, headers()), null);
  assert.equal(await gate("/reset-password", {}, headers()), null);
});

test("sign-up and reset wait for Cloudflare: 403 CAPTCHA_UNAVAILABLE when it cannot be reached, and the owner is told", async () => {
  for (const path of ["/sign-up/email", "/request-password-reset"]) {
    forgetOutage();
    let alerts = 0;
    const r = await turnstileGate({ path, body: {}, headers: headers("tok") }, { env: REAL, fetchImpl: cf(null, { throws: true }).f, background: () => { alerts++; } });
    assert.deepEqual([r?.status, r?.code], ["FORBIDDEN", "CAPTCHA_UNAVAILABLE"]);
    assert.equal(alerts, 1, "the owner is told (the alert itself sends at most one per hour)");
  }
});

test("the marker for a call to ourselves covers only that call", async () => {
  assert.equal(isInternalAuthCall(), false);
  const inside = await internalAuthCall(async () => {
    await new Promise((r) => setTimeout(r, 5));
    return isInternalAuthCall();
  });
  assert.equal(inside, true);
  assert.equal(isInternalAuthCall(), false, "a later request in the same process does not see it");
  const later = await new Promise<boolean>((r) => setTimeout(() => r(isInternalAuthCall()), 5));
  assert.equal(later, false);
  // and with the marker the gate lets the nested call through without a token
  assert.equal(await internalAuthCall(() => turnstileGate({ path: "/request-password-reset", body: {}, headers: headers() }, { env: REAL, background: noBackground })), null);
});

test("the pages' policy lets Turnstile's script, frame and calls in, and nothing else from Cloudflare", async () => {
  // @ts-expect-error next.config.mjs has no type file
  const cfg = (await import("../../next.config.mjs")).default as { headers: () => Promise<{ headers: { key: string; value: string }[] }[]> };
  const csp = (await cfg.headers()).flatMap((h) => h.headers).find((h) => h.key === "Content-Security-Policy")?.value ?? "";
  const dir = (name: string) => csp.split(";").map((d) => d.trim()).find((d) => d.startsWith(`${name} `)) ?? "";
  for (const d of ["script-src", "frame-src", "connect-src"]) assert.ok(dir(d).split(" ").includes("https://challenges.cloudflare.com"), d);
  assert.equal(csp.match(/cloudflare/g)?.length, 3);
  assert.ok(!/nonce-|strict-dynamic/.test(csp), "no nonces: the host list is what lets the script in");
});

test("a widget error that a retry can fix asks for a retry; one it cannot fix says the check could not load", () => {
  assert.equal(widgetFailure(undefined), "load");
  for (const c of ["200500", undefined]) assert.equal(widgetFailure(c), "load", String(c));
  for (const c of ["110500", "110510"]) assert.equal(widgetFailure(c), "browser", c);
  for (const c of ["110601", "110622"]) assert.equal(widgetFailure(c), "timeout", c);
  assert.equal(widgetFailure("100001"), "timeout", "a start-up hiccup can pass on a retry");
  for (const c of ["110100", "110110", "110200", "110420", "400020", "105001"]) assert.equal(widgetFailure(c), "setup", c);
  assert.equal(widgetFailure("200100"), "clock");
  for (const c of ["300010", "300030", "600010", "102001", "104001", "106010", "110600", "110620", "200010"]) assert.equal(widgetFailure(c), "timeout", c);
});

test("the log-in page recognises the smoke account by its hash only (any case, spaces), and nobody else", async () => {
  assert.equal(await isSmokeAddress(SMOKE_EMAIL), true);
  assert.equal(await isSmokeAddress(`  ${SMOKE_EMAIL.toUpperCase()} `), true);
  assert.equal(await isSmokeAddress("smoke-tester@autoclaim.invalid.evil"), false);
  assert.equal(await isSmokeAddress("someone@example.com"), false);
});

test("Cloudflare limiting us (429): log-in is refused too, never let through on the outage budgets", async () => {
  forgetOutage();
  let alerts = 0;
  const r = await turnstileGate({ path: "/sign-in/email", body: { email: "a@b.c" }, headers: headers("junk") }, { env: REAL, fetchImpl: cf({}, { status: 429 }).f, background: () => { alerts++; } });
  assert.deepEqual([r?.status, r?.code], ["FORBIDDEN", "CAPTCHA_UNAVAILABLE"]);
  assert.equal(alerts, 1);
});
