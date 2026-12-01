import { after } from "next/server";
import { bodyOf, photoRoute } from "@/lib/photos/route";
import { photoState, registerPhotos, sweepUploads } from "@/lib/photos/server";
import { photosAdded } from "@/lib/photos/photo-model";

export const GET = photoRoute("photos.state", async ({ c }) => {
  after(async () => {
    try {
      const r = await sweepUploads(c.id);
      if (r.failed) console.error(`cleanup failed: ${r.failed}`);
    } catch { console.error("cleanup failed: 1"); }
  });
  return photoState(c);
});

export const POST = photoRoute("photos.register", async ({ req, c, me }) => {
  const r = await registerPhotos(c, me.orgId, (await bodyOf(req)).photos);
  // owner 2026-12-01: the on-site model names the new photos (a no-op while PHOTO_WORKER is off or a job already waits)
  // only when photos really came in (duplicates of photos already there change nothing)
  if (r.status === 200 && ((r.body.added as unknown[] | undefined)?.length ?? 0) > 0) await photosAdded(c.id).catch((e) => console.error("photos.register: queue photo model failed", c.id, (e as Error)?.name));
  return r;
});
