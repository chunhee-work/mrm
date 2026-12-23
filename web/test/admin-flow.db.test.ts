// Needs a LOCAL Postgres with the migrations applied (as CI). Skipped otherwise.
// The clock of the admin Workflow page: what counts as movement of a case.
import test from "node:test";
import assert from "node:assert/strict";

const local = /@(localhost|127\.0\.0\.1)[:/]/.test(process.env.DATABASE_URL ?? "");
const opts = { skip: local ? false : "needs a local Postgres" };

test("a try that was put back is no movement, with every line it wrote; a try that went through is", opts, async () => {
  const { db, schema } = await import("../src/db");
  const { flowNow } = await import("../src/lib/admin/flow");
  const tag = `${Date.now()}`, orgId = `org_fl_${tag}`, ago = (min: number) => new Date(Date.now() - min * 60_000);
  await db.insert(schema.organizations).values({ id: orgId, name: "T" });
  const BACK = "Phase A interrupted (XX1: createpar2 crashed: boom). It runs again by itself from where it stopped.";
  // each case: what its worker wrote, [minutes ago, the lines of one write]
  const cases: Record<string, [number, string[]][]> = {
    tries: [[70, ["Documents read"]], [40, ["Prepared: files 2 s", "== 3 create", BACK]], [3, ["Prepared: files 1 s", "Rules: abc1234", BACK]]],
    through: [[70, ["Documents read"]], [40, ["Prepared: files 2 s", BACK]], [3, ["Prepared: files 1 s", "Phase A done by the batch scripts. 照片命名台 ready."]]],
  };
  for (const [k, runs] of Object.entries(cases)) {
    const id = `fl_${tag}_${k}`;
    await db.insert(schema.cases).values({ id, orgId, plate: "WFL1", status: "phase_a", createdAt: ago(90) } as never);
    await db.insert(schema.jobs).values({ caseId: id, step: "phase_a", state: "running", createdAt: ago(69) } as never);
    for (const [min, lines] of runs) { const at = ago(min); for (const message of lines) await db.insert(schema.caseEvents).values({ caseId: id, step: "phase_a", message, at }); }
  }
  const at = new Map((await flowNow({ includeInternal: true })).cases.map((c) => [c.id, c.idleMin]));
  assert.ok(Math.abs((at.get(`fl_${tag}_tries`) ?? 0) - 69) <= 1, `${at.get(`fl_${tag}_tries`)}`); // since its job was made
  assert.ok((at.get(`fl_${tag}_through`) ?? 99) <= 4, `${at.get(`fl_${tag}_through`)}`);
  const { eq } = await import("drizzle-orm");
  await db.delete(schema.organizations).where(eq(schema.organizations.id, orgId));
});
