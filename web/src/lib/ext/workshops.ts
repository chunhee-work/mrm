import "server-only";
import { and, eq, sql } from "drizzle-orm";
import { db, schema } from "@/db";
import { missingRelation } from "./worker-gate";
import type { Workshop } from "./profile";

/** The workshops of an organisation, by slot. Empty while migration 0014 is not applied (nothing then offers a choice). */
export async function orgWorkshops(orgId: string): Promise<Workshop[]> {
  try {
    return (await db.select({ slot: schema.merimenWorkshops.slot, name: schema.merimenWorkshops.name }).from(schema.merimenWorkshops)
      .where(eq(schema.merimenWorkshops.orgId, orgId)).orderBy(schema.merimenWorkshops.slot)) as Workshop[];
  } catch (e) { if (missingRelation(e)) return []; throw e; }
}

type CaseWsRow = { slot: number; lockedAt: Date | null; lockedName: string | null; confirmedAt: Date | null };
/** A merimen_case_workshop row (or none: workshop 1) as the input of workshopState; the one mapping the pages share. */
export const slotState = (r: CaseWsRow | undefined | null) =>
  ({ slot: r?.slot ?? 1, locked: !!r?.lockedAt, fixed: !!r?.lockedAt && !!r?.lockedName, confirmed: !!r?.confirmedAt });

/** The workshop a case belongs to (1 when nothing was chosen) and whether the worker already fixed it. */
export async function caseSlot(caseId: string): Promise<{ slot: number; locked: boolean; fixed: boolean; confirmed: boolean }> {
  try {
    const [r] = await db.select({ slot: schema.merimenCaseWorkshop.slot, lockedAt: schema.merimenCaseWorkshop.lockedAt, lockedName: schema.merimenCaseWorkshop.lockedName, confirmedAt: schema.merimenCaseWorkshop.confirmedAt }).from(schema.merimenCaseWorkshop).where(eq(schema.merimenCaseWorkshop.caseId, caseId)).limit(1);
    return slotState(r);
  } catch (e) { if (missingRelation(e)) return { slot: 1, locked: false, fixed: false, confirmed: false }; throw e; }
}

/**
 * What a request asked for: nothing or workshop 1 means "the default" (no row is written: a case without a row is workshop 1);
 * workshop 2 or 3 must be one this organisation has. Returns the slot to store, null for the default, or "unknown".
 */
export async function slotToStore(orgId: string, asked: number | undefined): Promise<number | null | "unknown"> {
  if (asked === undefined || asked === 1) return null;
  const ws = await orgWorkshops(orgId);
  return ws.some((w) => w.slot === asked) ? asked : "unknown";
}

/**
 * 完成 on the photo names is also the workshop's Confirm (owner 2026-12-01: "no confirm at step 1, confirm before the last step").
 * The worker makes the case in Merimen only after this (jobs.py WS_GATE), so the workshop stays open to change until 完成.
 * Writes only while nothing fixed the workshop yet: not made in Merimen, not locked by the worker, not confirmed, and the chosen
 * workshop still exists (a removed one is never confirmed: the line then asks for a new pick). No row = workshop 1.
 * Returns the confirmed workshop's name, or null when nothing was written.
 */
export async function confirmOnDone(caseId: string): Promise<string | null> {
  try {
    const r = await db.execute(sql`
      INSERT INTO merimen_case_workshop AS cw (case_id, slot, confirmed_at)
      SELECT c.id, 1, now() FROM cases c
      WHERE c.id = ${caseId} AND c.merimen_caseid IS NULL AND EXISTS (SELECT 1 FROM merimen_workshops w WHERE w.org_id = c.org_id AND w.slot = 1)
      ON CONFLICT (case_id) DO UPDATE SET confirmed_at = now(), updated_at = now()
      WHERE cw.confirmed_at IS NULL AND cw.locked_at IS NULL
        AND EXISTS (SELECT 1 FROM cases c2 JOIN merimen_workshops w2 ON w2.org_id = c2.org_id
                    WHERE c2.id = cw.case_id AND c2.merimen_caseid IS NULL AND w2.slot = cw.slot)
      RETURNING slot`);
    const slot = ((r as unknown as { rows?: { slot: number }[] }).rows ?? [])[0]?.slot;
    if (slot === undefined) return null;
    const [w] = await db.select({ name: schema.merimenWorkshops.name }).from(schema.merimenWorkshops)
      .innerJoin(schema.cases, eq(schema.cases.orgId, schema.merimenWorkshops.orgId))
      .where(and(eq(schema.cases.id, caseId), eq(schema.merimenWorkshops.slot, slot))).limit(1);
    const name = w?.name ?? "";
    await db.insert(schema.caseEvents).values({ caseId, step: "workshop", message: `Workshop confirmed ${slot}: ${name} (with 完成)` });
    return name;
  } catch (e) { if (missingRelation(e)) return null; throw e; }
}
