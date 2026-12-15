// Plan #330. Needs the local test database (DATABASE_URL, migrations applied), like tests/payments.test.ts.
import { test, after } from "node:test";
import assert from "node:assert/strict";
import { createHash, randomUUID } from "node:crypto";
import { eq, sql } from "drizzle-orm";
import { db, schema } from "@/db";
import { activeAuthorisation, authorisationRow, orgAuthorisations, revokeAuthorisation, signAuthorisation } from "./store";
import { authorisationList } from "./admin";
import { authorisationPdf } from "./pdf";
import { loginSaveAllowed, loginSaveNeedsAuthorisation } from "./gate";
import { cleanSigning, snapshotText, wordingBlocks, WORDING_VERSION } from "./wording";

const made: string[] = [];
async function mkOrg() {
  const id = randomUUID().replace(/-/g, "");
  await db.insert(schema.organizations).values({ id, name: "t" } as never);
  await db.insert(schema.user).values({ id, name: "Tester", email: `${id}@t.test`, emailVerified: true } as never);
  made.push(id);
  return { orgId: id, userId: id, accountEmail: `${id}@t.test` };
}
const form = { firmName: "Maju Sdn Bhd", ssmNo: null, signerName: "Aisyah", signerPosition: "Manager", userAgent: "t" };
after(async () => { for (const id of made) { await db.delete(schema.organizations).where(eq(schema.organizations.id, id)); await db.delete(schema.user).where(eq(schema.user.id, id)); } });

test("the form is checked: names needed, tick needed", () => {
  assert.deepEqual(cleanSigning({ firmName: "X", signerName: "Aisyah", signerPosition: "Mgr", agree: true }), { ok: false, field: "firmName" });
  assert.deepEqual(cleanSigning({ firmName: "Maju", signerName: "Aisyah", signerPosition: "Mgr" }), { ok: false, field: "agree" });
  const ok = cleanSigning({ firmName: " Maju  Sdn\n", ssmNo: "", signerName: "Aisyah", signerPosition: "Mgr", agree: true });
  assert.ok(ok.ok && ok.firmName === "Maju Sdn" && ok.ssmNo === null);
});

test("the signed text is the English wording with the firm and the signer", () => {
  const t = snapshotText("en", { firmName: "Maju Sdn Bhd", signerName: "Aisyah", signerPosition: "Manager", accountEmail: "a@b.c" }, new Date("2026-12-15T04:00:00Z"));
  assert.match(t, /We, Maju Sdn Bhd, authorise Autopilotclaim to:/);
  assert.match(t, /never submit a claim to the insurer/);
  assert.match(t, /I have read|Agreed by: Aisyah, Manager/);
  assert.match(t, new RegExp(WORDING_VERSION));
  assert.match(wordingBlocks("zh", "公司").lead, /公司/);
});

test("signing once; a second signing returns the same row; email is a snapshot", async () => {
  const o = await mkOrg();
  const a = await signAuthorisation({ ...o, ...form });
  const b = await signAuthorisation({ ...o, ...form, firmName: "Other" });
  assert.equal(a.id, b.id);
  await db.update(schema.user).set({ email: `new-${o.accountEmail}` }).where(eq(schema.user.id, o.userId));
  const row = await authorisationRow(a.id);
  assert.equal(row?.accountEmail, o.accountEmail);
  assert.equal(row?.locale, "en");
  assert.match(row!.wordingText, /We, Maju Sdn Bhd/);
});

test("parallel signings leave exactly one active row", async () => {
  const o = await mkOrg();
  const all = await Promise.all(Array.from({ length: 6 }, () => signAuthorisation({ ...o, ...form })));
  assert.equal(new Set(all.map((x) => x.id)).size, 1);
  const n = (await db.execute(sql`SELECT count(*)::int n FROM login_authorisations WHERE org_id = ${o.orgId} AND revoked_at IS NULL`)) as unknown as { rows: { n: number }[] };
  assert.equal(n.rows[0].n, 1);
});

test("revoke ends it for good; signing again makes a new row; history stays", async () => {
  const o = await mkOrg();
  const a = await signAuthorisation({ ...o, ...form });
  await revokeAuthorisation(o.orgId, o.userId);
  assert.equal(await activeAuthorisation(o.orgId), null);
  const b = await signAuthorisation({ ...o, ...form });
  assert.notEqual(a.id, b.id);
  const rows = await orgAuthorisations(o.orgId);
  assert.equal(rows.length, 2);
  assert.ok(rows.find((r) => r.id === a.id)?.revokedAt);
  const old = await authorisationRow(a.id);
  assert.equal(old?.revokedBy, o.userId);
});

test("admin list: search and status filter together; the PDF is a real PDF with the signed text", async () => {
  const o = await mkOrg();
  const a = await signAuthorisation({ ...o, ...form, firmName: "Zebra Workshop Unique" });
  const r = await authorisationList("zebra workshop", "active", 0);
  assert.ok(r.rows.some((x: { id: string }) => x.id === a.id));
  assert.equal((await authorisationList("zebra workshop", "revoked", 0)).rows.length, 0);
  const pdf = await authorisationPdf((await authorisationRow(a.id))!.wordingText);
  assert.equal(Buffer.from(pdf.slice(0, 4)).toString(), "%PDF");
});

test("the PDF copes with a very long unbroken name, a Chinese name and a long text", async () => {
  const pdf = await authorisationPdf(["Title", "Agreed by: " + "A".repeat(400) + " 陈大文", ...Array.from({ length: 120 }, (_, i) => `line ${i} ` + "word ".repeat(30))].join("\n"));
  assert.equal(Buffer.from(pdf.slice(0, 4)).toString(), "%PDF");
  assert.ok(pdf.length > 3000);
});

test("gate: only a save that carries a login needs the signature", () => {
  assert.equal(loginSaveNeedsAuthorisation({ username: "u", password: "p" }), true);
  assert.equal(loginSaveNeedsAuthorisation({ username: "", password: "" }), false); // empty strings are not a login
  assert.equal(loginSaveNeedsAuthorisation({}), false); // names only, unchanged login
  assert.equal(loginSaveNeedsAuthorisation(null), false);
  assert.equal(loginSaveAllowed(true, false), false); // new / replaced / retyped login, nothing signed
  assert.equal(loginSaveAllowed(true, true), true);
  assert.equal(loginSaveAllowed(false, false), true); // names-only save with no signature still works
});

test("wording and version change together: the English text has a fixed fingerprint tied to the version", () => {
  const b = wordingBlocks("en", "X");
  const fp = createHash("sha256").update(JSON.stringify([b.title, b.lead, b.items, b.paras])).digest("hex").slice(0, 12);
  // Changing a sentence changes this fingerprint: bump WORDING_VERSION (auth-<n+1>) and put the new fingerprint here in the same commit.
  assert.deepEqual([WORDING_VERSION, fp], ["auth-1", "6bfb129027da"]);
});

test("a firm name with $ characters is kept word for word; a non-UUID id is not looked up", async () => {
  const t = snapshotText("en", { firmName: "Ah Seng $& $$ Sdn Bhd", signerName: "A", signerPosition: "B", accountEmail: "a@b.c" }, new Date());
  assert.match(t, /We, Ah Seng \$& \$\$ Sdn Bhd, authorise/);
  assert.equal(await authorisationRow("-".repeat(36)), null);
});
