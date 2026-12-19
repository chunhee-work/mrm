import { NextResponse, after } from "next/server";
import { eq } from "drizzle-orm";
import { db, schema } from "@/db";
import { getUserOrNull } from "@/lib/session";
import { profileBlocks } from "@/lib/ext/worker-store";
import { CaseBody, bodyProblem, MAX_FILE_BYTES } from "@/lib/case-body";
import { withStoredSizes } from "@/lib/stored-size";
import { newCaseWorkshop } from "@/lib/ext/workshops";
import { scanCase } from "@/lib/scan-case";
import { debitCase, hasCredit, refundCase } from "@/lib/payments/case-credit";
import { errLine, writeTogether, type Batch } from "@/lib/db-batch";

export const maxDuration = 300; // the automatic read runs after the response, inside this limit

/**
 * Order (the same as one car of a zip split): the case and all its rows are written together, then its credit is taken.
 * A failure never costs a credit without a case:
 * - the rows cannot be written: nothing is made, nothing is charged, 500;
 * - no credit left: the case is removed again, 402;
 * - taking the credit fails halfway: the credit goes back and the case is removed, 500.
 * And a case nobody paid for is never read: when such a case cannot be removed (the database fails twice more), it stays in the
 * list unread. Its read is not started here, and the reads that start by themselves refuse it (scanCase: it shows as failed,
 * and "Read again" takes the credit). Only when the credit could be neither taken for sure nor given back is the case read:
 * scanCase reads it if the ledger shows it paid for.
 */
export async function POST(req: Request) {
  const me = await getUserOrNull();
  if (!me) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  if (await profileBlocks(me.orgId)) return NextResponse.json({ error: "profile_incomplete" }, { status: 403 }); // details not filled in on the front page
  const parsed = CaseBody.safeParse(await req.json().catch(() => null));
  if (!parsed.success) return NextResponse.json({ error: "invalid" }, { status: 400 });
  const problem = bodyProblem(parsed.data, me.orgId);
  if (problem) return NextResponse.json({ error: problem }, { status: 400 });
  const slot = await newCaseWorkshop(me.orgId, parsed.data.workshop, parsed.data.workshopConfirmed);
  if (slot === "unknown") return NextResponse.json({ error: "workshop_unknown" }, { status: 400 });
  const { plate = "" } = parsed.data; // "" until the documents are read (the column is NOT NULL)
  if (!(await hasCredit(me.orgId))) return NextResponse.json({ error: "no_credits" }, { status: 402 });
  // S-U4: the sizes in the request are only what the browser says. The file store is asked for the real ones (the URLs are
  // known to be our own by now), the limits are checked again on those, and those are what the case keeps. A file that is
  // not there is refused like any bad body; one that is larger than it claimed gets the answer a file too large gets.
  const files = await withStoredSizes(parsed.data.files).catch((e) => { console.error("case create: asking the file store failed", errLine(e)); return "down" as const; });
  if (files === "down") return NextResponse.json({ error: "store" }, { status: 502 }); // our own 502, with this body: nothing was written (the form tells it from a platform 502 by the body)
  if (!files || files.some((f) => f.size > MAX_FILE_BYTES)) return NextResponse.json({ error: "invalid" }, { status: 400 });
  const real = bodyProblem({ files }, me.orgId);
  if (real) return NextResponse.json({ error: real }, { status: 400 });
  const id = crypto.randomUUID();
  // Removing the case takes its files, job, event and workshop row with it. True when the case is gone.
  const remove = async () => {
    for (let k = 0; k < 2; k++) {
      const gone = await db.delete(schema.cases).where(eq(schema.cases.id, id)).then(() => true, (x) => { console.error("case create: removing the case failed", id, errLine(x)); return false; });
      if (gone) return true;
    }
    return false;
  };
  try {
    await writeTogether([
      db.insert(schema.cases).values({ id, orgId: me.orgId, createdBy: me.user.id, plate, status: "uploaded" }),
      db.insert(schema.caseFiles).values(files.map((f) => ({ caseId: id, kind: f.kind, blobUrl: f.url, originalName: f.name, size: f.size }))),
      db.insert(schema.jobs).values({ caseId: id, step: "intake", state: "queued" }),
      db.insert(schema.caseEvents).values({ caseId: id, step: "upload", message: `Received ${files.length} file(s)` }),
      db.insert(schema.auditLog).values({ orgId: me.orgId, userId: me.user.id, action: "case.create", detail: id }),
      ...(slot ? [db.insert(schema.merimenCaseWorkshop).values({ caseId: id, slot: slot.slot, confirmedAt: slot.confirmedAt })] : []),
      ...(slot?.confirmedAt ? [db.insert(schema.caseEvents).values({ caseId: id, step: "workshop", message: `Workshop confirmed ${slot.slot}: ${slot.name}` }),
        db.insert(schema.auditLog).values({ orgId: me.orgId, userId: me.user.id, action: "case.workshop_confirm", detail: `${id}|${slot.slot}` })] : []),
    ] as Batch);
  } catch (e) {
    // No credit was taken yet. A half-made case (the local database writes row by row) or one whose answer was lost is removed.
    console.error("case create: writing the case failed", id, errLine(e));
    await remove();
    return NextResponse.json({ error: "failed" }, { status: 500 });
  }
  let paid: boolean;
  let read = true; // false: the case stays although its credit went back, so its read is not started
  try {
    paid = await debitCase(me.orgId, id);
  } catch (e) {
    // The credit may or may not have been taken. Give it back if it was (a refund without a debit does nothing), then remove the case.
    console.error("case create: taking the credit failed", id, errLine(e));
    const back = await refundCase(me.orgId, id).then(() => true, () => false);
    if (back && (await remove())) return NextResponse.json({ error: "failed" }, { status: 500 });
    paid = true; // the case could not be removed: it stays and is answered as made, never an error with a case in the list
    read = !back; // given back: not paid for, so not read. Not known: scanCase looks at the ledger and reads only a paid case
  }
  if (!paid) {
    // if it cannot be removed it stays unread: nothing here starts its read, and scanCase refuses a case that is not paid for
    await remove();
    return NextResponse.json({ error: "no_credits" }, { status: 402 });
  }
  // Step 1 starts by itself: Claude reads the documents after the response is sent.
  if (read) after(() => scanCase(id, "auto"));
  return NextResponse.json({ id });
}
