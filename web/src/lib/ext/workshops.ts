import "server-only";
import { eq } from "drizzle-orm";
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
 * The workshop row a new case starts with (owner 2026-12-01: "when they first upload they need to confirm the workshop, no
 * auto proceed"). `confirm`: the user picked the workshop in the upload box and pressed "Confirm workshop & upload", so the
 * row is written confirmed and the case never asks again (the worker may make it in Merimen as soon as it is read).
 * With fewer than two workshops nothing is asked, as before. null = no row (workshop 1, nothing confirmed); "unknown" = refused.
 */
export async function newCaseWorkshop(orgId: string, asked: number | undefined, confirm: boolean | undefined):
  Promise<{ slot: number; confirmedAt: Date | null; name: string } | null | "unknown"> {
  if (confirm) {
    const ws = await orgWorkshops(orgId);
    if (ws.length >= 2) {
      const w = ws.find((x) => x.slot === (asked ?? 1));
      return w ? { slot: w.slot, confirmedAt: new Date(), name: w.name } : "unknown";
    }
  }
  const slot = await slotToStore(orgId, asked);
  return slot === "unknown" ? "unknown" : slot ? { slot, confirmedAt: null, name: "" } : null;
}
