import { OPEN_STATUSES } from "@/lib/ext/workshop-rules";
import { NextResponse } from "next/server";
import { and, eq, inArray, sql } from "drizzle-orm";
import { db, schema } from "@/db";
import { getUserOrNull } from "@/lib/session";
import { missingRelation } from "@/lib/ext/worker-gate";
import { credView } from "@/lib/ext/worker-store";
import { cleanPassword, masterKey, seal } from "@/lib/crypto/merimen-cred";
import { cleanProfile } from "@/lib/ext/profile";
import { retryAfterDetails } from "@/lib/case-stop-server";
import { grantWorkerConsent, revokeWorkerConsent } from "@/lib/ext/consent-grant";
import { loginSaveAllowed } from "@/lib/authorisation/gate";
import { activeAuthorisation, revokeAuthorisation } from "@/lib/authorisation/store";

export const maxDuration = 60; // a save also puts the cases stopped on a name back in the queue

// The user types their own Merimen login here; it is sealed (AES-GCM) and the worker checks it with Merimen.
// Always reachable for a signed-in user (owner 2026-11-27: the form must be there). The old org gate is replaced by the
// user's own tick box, which the server requires on every save and records in the audit table.
export async function GET() {
  const me = await getUserOrNull();
  if (!me) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  return NextResponse.json(await credView(me.orgId));
}

export async function POST(req: Request) {
  const me = await getUserOrNull();
  if (!me) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const key = masterKey(process.env.MERIMEN_CRED_KEY);
  if (!key) return NextResponse.json({ error: "not_configured" }, { status: 503 });
  const body = await req.json().catch(() => null);
  const profile = cleanProfile(body);
  if (!profile) return NextResponse.json({ error: "invalid" }, { status: 400 });
  const wantsLogin = !!(body?.username || body?.password);
  const rawUser = typeof body?.username === "string" ? body.username.trim() : body?.username;
  const username = wantsLogin ? cleanPassword(rawUser, 80) : null; // refuses control characters instead of silently changing the name
  const password = wantsLogin ? cleanPassword(body?.password, 200) : null;
  if (wantsLogin && (!username || !password)) return NextResponse.json({ error: "invalid" }, { status: 400 });
  // plan #330: saving a login needs the firm's signed authorisation (the form replaces the old tick box). Names-only saves do not.
  if (wantsLogin && !loginSaveAllowed(wantsLogin, !!(await activeAuthorisation(me.orgId).catch(() => null)))) return NextResponse.json({ error: "authorisation_required" }, { status: 403 });
  // each new login queues a check by the worker, so a loop of saves must not become a loop of Merimen log-ins:
  // at most 3 login saves (a wrong password retried must not lock the Merimen account) per organisation in 10 minutes. The audit row is written FIRST and then counted, so parallel
  // requests cannot all pass the count; refused attempts count too (a sliding limit). An error here is not allowed to pass.
  if (wantsLogin) {
    try {
      await db.insert(schema.merimenCredAudit).values({ orgId: me.orgId, userId: me.user.id, action: "save_consent" });
      const r = await db.execute(sql`SELECT count(*)::int AS n FROM merimen_cred_audit WHERE org_id = ${me.orgId} AND action = 'save_consent' AND at > now() - interval '10 minutes'`);
      const n = Number(((r as unknown as { rows?: { n: number }[] }).rows ?? [])[0]?.n ?? 99);
      if (n > 3) return NextResponse.json({ error: "too_many" }, { status: 429 });
    } catch (e) { if (missingRelation(e)) return NextResponse.json({ error: "not_configured" }, { status: 503 }); throw e; }
  }
  // from a database sequence: atomic, and still rising after a delete and a new first save (the worker compares versions)
  const nextVersion = sql<number>`nextval('merimen_profile_seq')::int`;
  try {
    const [row] = await db.select({ id: schema.merimenCredentials.orgId, manager: schema.merimenCredentials.managerName, adjuster: schema.merimenCredentials.adjusterName }).from(schema.merimenCredentials).where(eq(schema.merimenCredentials.orgId, me.orgId)).limit(1);
    // first time: the login is needed. Later: the three names alone may be changed, the stored login stays as it is.
    if (!row && !wantsLogin) return NextResponse.json({ error: "invalid" }, { status: 400 });
    const names = { workshopName: profile.workshop, managerName: profile.manager, adjusterName: profile.adjuster };
    // workshops: the saved list replaces the old one. A workshop that open cases still use cannot be removed or renamed (409): move those
    // cases first. Cases the worker already made in Merimen (locked) do not count: their workshop is settled and they cannot be moved.
    // Confirmed cases (migration 0019) cannot be moved either: they do not block, and after the removal they ask for a new pick +
    // Confirm on their line (the worker waits for it), instead of leaving a workshop nobody can remove.
    const keep = profile.workshops.map((w) => w.slot);
    const have = await db.select({ slot: schema.merimenWorkshops.slot, name: schema.merimenWorkshops.name }).from(schema.merimenWorkshops).where(eq(schema.merimenWorkshops.orgId, me.orgId));
    const gone = [1, 2, 3].filter((n) => !keep.includes(n));
    const changed = [...gone, ...profile.workshops.filter((w) => have.some((h) => h.slot === w.slot && h.name !== w.name)).map((w) => w.slot)];
    const open = sql`c.deleted_at IS NULL AND c.merimen_caseid IS NULL AND c.status IN (${sql.join(OPEN_STATUSES.map((x) => sql`${x}`), sql`, `)})`;
    const inUse = async (slots: number[]) => {
      // a case with no row is workshop 1; locked or confirmed cases do not count (see above)
      const r = await db.execute(sql`SELECT 1 FROM cases c LEFT JOIN merimen_case_workshop cw ON cw.case_id = c.id
        WHERE c.org_id = ${me.orgId} AND cw.locked_at IS NULL AND cw.confirmed_at IS NULL AND ${open} AND COALESCE(cw.slot, 1) IN (${sql.join(slots.map((n) => sql`${n}`), sql`, `)}) LIMIT 1`);
      return ((r as unknown as { rows?: unknown[] }).rows ?? []).length > 0;
    };
    // renaming only matters when there is a choice: with one workshop an open case simply takes the corrected name
    const mustCheck = [...gone, ...(have.length >= 2 ? changed.filter((n) => !gone.includes(n)) : [])];
    if (mustCheck.length && (await inUse(mustCheck))) return NextResponse.json({ error: "workshop_in_use" }, { status: 409 });
    if (gone.length) {
      // the delete itself refuses a workshop an open case picked a moment ago; it runs before anything is saved
      await db.execute(sql`DELETE FROM merimen_workshops w WHERE w.org_id = ${me.orgId} AND w.slot IN (${sql.join(gone.map((n) => sql`${n}`), sql`, `)})
        AND NOT EXISTS (SELECT 1 FROM merimen_case_workshop cw JOIN cases c ON c.id = cw.case_id
          WHERE c.org_id = w.org_id AND cw.slot = w.slot AND cw.locked_at IS NULL AND cw.confirmed_at IS NULL AND ${open})`);
      const left = await db.select({ slot: schema.merimenWorkshops.slot }).from(schema.merimenWorkshops).where(and(eq(schema.merimenWorkshops.orgId, me.orgId), inArray(schema.merimenWorkshops.slot, gone)));
      if (left.length) return NextResponse.json({ error: "workshop_in_use" }, { status: 409 });
    }
    // the Confirm changes run before the new names are saved: a stale Confirm is never valid on a re-added slot, even for a
    // moment, and a save cut off after the upsert cannot skip the backfill (the next save already sees two workshops)
    // owner 2026-11-29 (migration 0019): a removed workshop takes back the Confirm of the cases on it that are not in Merimen yet,
    // so they ask again (and a slot added back later does not bring old Confirms back). A rename keeps them: it is the same
    // workshop with its name corrected, and cases already confirmed must not stall.
    // A slot that is new in this save takes back any Confirm left on it too (one written by a Confirm that raced an earlier
    // removal of that slot): a Confirm is never carried over to a different workshop under a reused number.
    const added = profile.workshops.map((w) => w.slot).filter((n) => !have.some((h) => h.slot === n));
    const retake = [...gone, ...added];
    if (retake.length) {
      await db.execute(sql`UPDATE merimen_case_workshop cw SET confirmed_at = NULL, updated_at = now() FROM cases c
        WHERE c.id = cw.case_id AND c.org_id = ${me.orgId} AND c.merimen_caseid IS NULL AND cw.locked_at IS NULL AND cw.confirmed_at IS NOT NULL
          AND cw.slot IN (${sql.join(retake.map((n) => sql`${n}`), sql`, `)})`);
    }
    // a second workshop is added (every not-done case, not only OPEN_STATUSES: a case already queued for the worker must not stop): the cases already on their way were made when there was nothing to choose (workshop 1), so they
    // count as confirmed and are not stopped (only on workshop 1: a case left on a removed slot still asks); only cases started from now on ask
    if (have.length < 2 && profile.workshops.length >= 2) {
      await db.execute(sql`INSERT INTO merimen_case_workshop (case_id, slot, confirmed_at)
        SELECT c.id, 1, now() FROM cases c WHERE c.org_id = ${me.orgId} AND c.deleted_at IS NULL AND c.merimen_caseid IS NULL AND c.status <> 'done'
        ON CONFLICT (case_id) DO UPDATE SET confirmed_at = now(), updated_at = now()
        WHERE merimen_case_workshop.confirmed_at IS NULL AND merimen_case_workshop.locked_at IS NULL AND merimen_case_workshop.slot = 1`);
    }
    for (const w of profile.workshops) {
      await db.insert(schema.merimenWorkshops).values({ orgId: me.orgId, slot: w.slot, name: w.name })
        .onConflictDoUpdate({ target: [schema.merimenWorkshops.orgId, schema.merimenWorkshops.slot], set: { name: w.name, updatedAt: new Date() } });
    }
    if (!row || (wantsLogin && username && password)) {
      const sealed = seal(key, me.orgId, username!, password!);
      const login = {
        usernameHint: sealed.usernameHint, wrappedDek: sealed.wrappedDek, dekNonce: sealed.dekNonce,
        usernameCt: sealed.usernameCt, usernameNonce: sealed.usernameNonce, passwordCt: sealed.passwordCt, passwordNonce: sealed.passwordNonce,
        // `blocked` is left as it is; the worker's check of this login (queued, 0 tries so far) decides
        verifyState: "queued", loginAttempts: 0,
      };
      await db.insert(schema.merimenCredentials).values({ orgId: me.orgId, ...login, ...names, profileVersion: nextVersion, updatedBy: me.user.id })
        .onConflictDoUpdate({ target: schema.merimenCredentials.orgId, set: { ...login, ...names, profileVersion: nextVersion, updatedAt: new Date(), updatedBy: me.user.id } });
    } else {
      await db.update(schema.merimenCredentials).set({ ...names, profileVersion: nextVersion, updatedAt: new Date(), updatedBy: me.user.id })
        .where(eq(schema.merimenCredentials.orgId, me.orgId));
    }
    if (!wantsLogin) await db.insert(schema.merimenCredAudit).values({ orgId: me.orgId, userId: me.user.id, action: "save_names" });
    // the signed authorisation (required above for a login) is the consent the worker's Phase A gate needs
    await grantWorkerConsent(me.orgId, me.user.id, wantsLogin);
  } catch (e) { if (missingRelation(e)) return NextResponse.json({ error: "not_configured" }, { status: 503 }); throw e; }
  // owner 2026-11-30: "the worker need to know user will edit and ... try again". The save itself is done: a failure here only
  // leaves the stopped lines as they are (each still has its button).
  // every save, not only one that changed a name: the name may have been right all along (Merimen's list got it since), and a
  // press of Save must never leave a case stopped with nothing else to press (each case runs again at most 4 times an hour)
  const { ran: reran, held } = await retryAfterDetails(me.orgId, me.user.id).catch((e) => { console.error("retry after details failed", e); return { ran: 0, held: 0 }; });
  return NextResponse.json({ ...(await credView(me.orgId)), reran, held });
}

export async function DELETE() {
  const me = await getUserOrNull();
  if (!me) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  try {
    // the authorisation ends first: if this fails the request fails and the login stays, so a login never outlives its ended authorisation
    // (before migration 0024 there is no table to end)
    await revokeAuthorisation(me.orgId, me.user.id).catch((e) => { if (!missingRelation(e)) throw e; });
    await db.delete(schema.merimenCredentials).where(eq(schema.merimenCredentials.orgId, me.orgId));
    await db.insert(schema.merimenCredAudit).values({ orgId: me.orgId, userId: me.user.id, action: "delete" });
    await revokeWorkerConsent(me.orgId);
  } catch (e) { if (missingRelation(e)) return NextResponse.json({ error: "not_configured" }, { status: 503 }); throw e; }
  return NextResponse.json({ saved: false });
}
