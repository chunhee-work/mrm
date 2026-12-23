import { notFound, redirect } from "next/navigation";
import ClosedPhotos from "@/components/photos/closed-photos";
import { photoDto } from "@/lib/photos/server";
import { splitRunning } from "@/lib/split-marks";
import { after } from "next/server";
import { and, asc, desc, eq, sql } from "drizzle-orm";
import { db, schema } from "@/db";
import { requireUser } from "@/lib/session";
import CaseView, { type CaseDetail } from "./view";
import { normalizeCaseData } from "@/lib/read-docs";
import { leaseTime, readWaits, scanCase, STALE_MS } from "@/lib/scan-case";

import { sidesForCases } from "@/lib/case-sides";
import { CONFIRM_COUNT } from "@/lib/photos/confirm-sql";
import type { Metadata } from "next";
import { getT } from "@/lib/i18n-server";
import { pageMeta } from "@/lib/meta";
import { SITE } from "@/lib/site";
import { workerUiOn } from "@/lib/ext/worker-gate";
import { credView } from "@/lib/ext/worker-store";
import { orgWorkshops, caseSlot } from "@/lib/ext/workshops";
import { workshopState } from "@/lib/ext/workshop-rules";
import { credKeyReady } from "@/lib/crypto/merimen-cred";
import { timelineFor } from "@/lib/screenshots/server";
import { missingRelation } from "@/lib/ext/worker-gate";
import { notDeleted } from "@/lib/case-delete";
import { stopsOf, tryingAgain } from "@/lib/case-stop-server";
import { chromeWaitIds } from "@/lib/ext/chrome-wait";
import { WAIT_SAY } from "@/lib/case-steps";
import { scriptLine } from "@/lib/case-text";
import { checksOf } from "@/lib/case-notes-server";

/** R4-B04: the tab says which case it is ("WXY9999 · Case · Autopilotclaim"), so several open cases can be told apart.
 * `absolute`: the layout above sets a plain title, which drops the root "%s · brand" template for everything below it. */
export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  const base = await pageMeta("case.title", { index: false });
  const { t } = await getT();
  const { orgId } = await requireUser();
  const [c] = await db.select({ plate: schema.cases.plate }).from(schema.cases).where(and(eq(schema.cases.id, id), eq(schema.cases.orgId, orgId), notDeleted)).limit(1);
  const name = c ? `${c.plate || t("photos.noPlate")} · ${t("case.title")}` : t("case.title");
  return { ...base, title: { absolute: `${name} · ${SITE.brand}` } };
}
export const dynamic = "force-dynamic";
export const maxDuration = 300; // a recovery read runs after the page is sent

export default async function CasePage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { orgId, user } = await requireUser();
  const { id } = await params;
  const [c] = await db.select().from(schema.cases).where(and(eq(schema.cases.id, id), eq(schema.cases.orgId, orgId), notDeleted)).limit(1);
  if (!c) notFound();
  if (c.status === "done") {
    // a closed case (owner 2026-11-30): it belongs to Closed cases (the side bar keeps that one lit, and there is no New case),
    // and the page only shows the photo names as the user left them, with nothing to change, and what to look at in Merimen before submitting
    const sp = await searchParams;
    if (sp.view !== "closed") redirect(`/cases/${id}?view=closed`);
    const [photos, extras, ws, wsList, checks] = await Promise.all([
      db.select().from(schema.casePhotos).where(eq(schema.casePhotos.caseId, id)).orderBy(asc(schema.casePhotos.position), asc(schema.casePhotos.id)),
      db.select({ id: schema.caseExtras.id, name: schema.caseExtras.name }).from(schema.caseExtras).where(eq(schema.caseExtras.caseId, id)).orderBy(asc(schema.caseExtras.createdAt), asc(schema.caseExtras.id)),
      caseSlot(id),
      orgWorkshops(orgId),
      checksOf(id),
    ]);
    // only the one the case went to: the name it was locked with, else the account's workshop in that slot
    const [lockedRow] = await db.select({ name: schema.merimenCaseWorkshop.lockedName }).from(schema.merimenCaseWorkshop).where(eq(schema.merimenCaseWorkshop.caseId, id)).limit(1)
      .catch((e) => { if (missingRelation(e)) return []; throw e; });
    const workshop = lockedRow?.name || wsList.find((w) => w.slot === ws.slot)?.name || null;
    return <ClosedPhotos caseId={c.id} plate={c.plate} carModel={c.carModel} workshop={workshop} photos={photos.map(photoDto)} extras={extras} checks={checks} />;
  }
  // an open case is never shown as a closed one (the side bar and the New case button follow ?view=closed)
  if ((await searchParams).view === "closed") redirect(`/cases/${id}`);
  // review r8: a case the worker stopped has its sentence and its fix button only on the first page (StopCard); this page would
  // show "Nothing for you to do now" with a spinner. The same rule as the first page.
  if (c.status !== "failed") {
    const stop = (await stopsOf([id]).catch((e) => { console.error("stop flag failed", id, e); return new Map(); })).get(id);
    if (stop) redirect(`/dashboard?open=${encodeURIComponent(id)}`); // r9: the case's own window opens there
  }

  // oldest first; rows written in one transaction share `at`, so the id keeps their order. A run of the worker writes up to some 75 rows, most of them
  // the scripts' own, which the page leaves out (scriptLine): enough rows are read that the log still reaches back to the upload
  const events = (await db.select().from(schema.caseEvents).where(and(eq(schema.caseEvents.caseId, id), sql`${schema.caseEvents.step} IS DISTINCT FROM 'workshop_place'`)).orderBy(desc(schema.caseEvents.at), desc(schema.caseEvents.id)).limit(500)).reverse();
  const files = await db.select({ id: schema.caseFiles.id, name: schema.caseFiles.originalName, kind: schema.caseFiles.kind, size: schema.caseFiles.size }).from(schema.caseFiles).where(eq(schema.caseFiles.caseId, id)).orderBy(asc(schema.caseFiles.id)).limit(400);
  const [ph] = await db.select({ n: sql<number>`count(*)::int` }).from(schema.casePhotos).where(eq(schema.casePhotos.caseId, id));
  // Self-heal, so no case waits forever: a dead read, or one that failed on our side and has waited, is started again, and a case that never
  // got its first read (the after-upload trigger did not run) is claimed here.
  const lastEvent = events.length ? events[events.length - 1].at.getTime() : c.createdAt.getTime();
  const since = leaseTime(c.error) ?? lastEvent;
  const stale = c.status === "reading" && Date.now() - since > STALE_MS;
  if (stale) after(() => scanCase(id, "recover", c.error));
  else if (c.status === "uploaded" && Date.now() - c.createdAt.getTime() > 60_000 && !(await splitRunning(orgId))) after(() => scanCase(id, "auto")); // a running split may still roll this case back
  const d = normalizeCaseData(c.caseData);
  const [dk] = await db.select({
    total: sql<number>`count(*)::int`,
    confirm: CONFIRM_COUNT,
    edited: sql<number>`(count(*) filter (where final_name is not null))::int`,
  }).from(schema.casePhotos).where(eq(schema.casePhotos.caseId, id));
  const [plan] = await db.select().from(schema.photoUploadLog).where(eq(schema.photoUploadLog.caseId, id)).orderBy(desc(schema.photoUploadLog.createdAt), desc(schema.photoUploadLog.id)).limit(1)
    .catch((e) => { if (missingRelation(e)) return []; throw e; }); // the table comes with migration 0010
  const [same] = c.plate ? await db.select({ n: sql<number>`count(*)::int` }).from(schema.cases).where(and(eq(schema.cases.orgId, orgId), eq(schema.cases.plate, c.plate), sql`${schema.cases.id} <> ${id}`, notDeleted)) : [];
  const ws = await caseSlot(id);
  const wsList = await orgWorkshops(orgId);
  // why nothing runs just now although it is the system's turn, as on the first page: another case of the car or a Chrome comes first, or the next try does
  const wait = (await chromeWaitIds(orgId, [id])).get(id);
  const again = await tryingAgain([id]).catch((e) => { console.error("try again flag failed", id, e); return new Set<string>(); });
  const detail: CaseDetail = {
    hold: wait === "plate" ? "ev.w.samePlate" : wait ? WAIT_SAY[wait] : again.has(id) ? "list.s.again" : null,
    sameCount: Number(same?.n ?? 0),
    createdAt: c.createdAt.toISOString(),
    id: c.id,
    plate: c.plate,
    status: c.status,
    insurer: c.insurer,
    carModel: c.carModel,
    totalRm: c.totalRm,
    sides: c.status === "done" ? await sidesForCases([c.id]).then((m) => m.get(c.id) ?? []).catch(() => undefined) : undefined,
    // the read's own list (its sentences may hold a "; "); empty when the worker found out later: then the case row names the document
    missing: d?.missing?.length ? d.missing : (c.pendingDoc ?? "").split("; ").filter(Boolean),
    fileCount: files.length,
    files: files.map((f) => ({ id: f.id, name: f.name, kind: f.kind, size: Number(f.size) })),
    orgId,
    error: c.status === "failed" ? c.error : null,
    photos: Number(ph?.n ?? 0),
    facts: d && {
      owner: d.client_vehicle.owner.name,
      policyNo: d.client_policy?.policy_no || null,
      policeReport: d.police.report_no || null,
      accidentAt: d.police.accident_datetime || null,
      atFaultPlate: d.at_fault.plate || d.police.blamed_plate || null,
      atFaultInsurer: d.at_fault.policy?.insurer || null,
    },
    desk: dk ? { total: Number(dk.total), confirm: Number(dk.confirm), edited: Number(dk.edited), doneAt: c.photosDoneAt ? c.photosDoneAt.toISOString() : null } : null,
    photoPlan: plan ? { mode: plan.mode, action: plan.action, upload: plan.would.upload ?? 0, relabel: plan.would.relabel ?? 0, reorder: plan.would.reorder ?? 0 } : null,
    events: events.filter((e) => !scriptLine(e.step, e.message)).slice(-100).map((e) => ({ at: e.at.toISOString(), message: e.message })),
    stale: stale || (c.status === "reading" && readWaits(c.error)),
    cred: await credView(orgId),
    credConfigured: credKeyReady(),
    workshops: wsList,
    workshop: workshopState(ws, wsList, c.merimenCaseId, c.status),
    // only the user who submitted the case gets this list; anyone else in the organisation gets none
    shots: workerUiOn() ? await timelineFor(id, user.id, c.createdBy).catch((e) => { if (missingRelation(e)) return null; throw e; }) : null,
  };
  return <CaseView c={detail} />;
}
