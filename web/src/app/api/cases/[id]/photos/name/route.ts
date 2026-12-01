import { NextResponse } from "next/server";
import { bodyOf, photoRoute } from "@/lib/photos/route";
import { runSlice } from "@/lib/photos/name-photos";
import { namingOwner, photoWorkerOn } from "@/lib/photos/worker";
import { chooseClaude, photoModelStatus, retryPhotoModel } from "@/lib/photos/photo-model";
import { retryWorkerFailed } from "@/lib/photos/server";

export const maxDuration = 300;

// Names one slice of photos. The page keeps calling this while photos are waiting.
// PHOTO_WORKER=on (owner 2026-12-01): the on-site DINOv2 model names every photo. Claude names them only when the organisation allows it
// (photo_fallback = ask), the model is not available for this case, and the user pressed "Name with Claude instead" (body.claude).
// body.retryModel = the Retry button: the photos the model gave up on wait again and the model is queued again.
export const POST = photoRoute("photos.name", async ({ req, c, me }) => {
  const b = await bodyOf(req);
  if (!photoWorkerOn()) return NextResponse.json(await runSlice(c, { retryFailed: b.retryFailed === true, userId: me.user.id }));
  const queued = b.retryModel === true ? await retryPhotoModel(c.id) : undefined; // the Retry button: did a job go in?
  const s = await photoModelStatus(c, { quiet: b.claude === true }).catch((e) => { console.error("photos.name: model status failed", c.id, (e as Error)?.name); return null; });
  const owner = namingOwner({ photoWorker: true, fallback: s?.fallback ?? "off", state: s?.state ?? "naming", askedClaude: b.claude === true || s?.claude === true });
  // body.claude = the button itself; the page's loop sends nothing and follows the choice kept on the case (s.claude)
  if (owner === "worker") {
    return NextResponse.json({ claimed: 0, named: 0, failed: 0, remaining: s?.waiting ?? 0, capped: false, by: "worker", model: s?.state ?? null, fallback: s?.fallback ?? "off", queued });
  }
  // the user asked for Claude on a case the model could not name: the photos the model gave up on go to Claude too, and the model's
  // waiting job is cancelled so it does not replace Claude's names when the worker comes back
  if (b.claude === true && s?.state === "unavailable" && s.fallback === "ask") await chooseClaude(c.id); // the button, on a case the model could not name
  await retryWorkerFailed(c.id);
  return NextResponse.json({ ...(await runSlice(c, { retryFailed: b.retryFailed === true, userId: me.user.id })), by: "claude", model: s?.state ?? null, fallback: s?.fallback ?? "off", queued });
});
