import { NextResponse } from "next/server";
import { handleUpload, type UploadBody as HandleUploadBody } from "@/lib/store/handle-upload";
import { R2Error, r2Config } from "@/lib/store/r2";
import { UPLOAD_TYPES, MAX_FILE_BYTES } from "@/lib/case-body";
import { getUserOrNull } from "@/lib/session";
import { climbs } from "@/lib/blob-url";
import { takeUploadToken } from "@/lib/upload-cap";

// Client-side upload ticket. Files go straight to the private file store (Cloudflare R2, or Vercel Blob; see lib/store) under the org's prefix.
export async function POST(req: Request) {
  const me = await getUserOrNull();
  if (!me) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const body = (await req.json().catch(() => null)) as HandleUploadBody | null;
  if (!body) return NextResponse.json({ error: "invalid" }, { status: 400 });
  let tooMany = false;
  const guard = (pathname: string) => {
    // under the organisation's own folder, and never a path that steps out of it again (`<org>/../<other org>/…`)
    if (!pathname.startsWith(`${me.orgId}/`) || climbs(pathname)) throw new Error("bad path");
  };
  const limits = { allowedContentTypes: UPLOAD_TYPES, maximumSizeInBytes: MAX_FILE_BYTES };
  const opts = { allowedContentTypes: UPLOAD_TYPES, maximumSizeInBytes: MAX_FILE_BYTES, addRandomSuffix: true };
  // Many tickets in one request (the browser's New case box): one token count for all, so 80 files cost one round trip, not 80.
  const batch = body as unknown as { type?: string; items?: HandleUploadBody["payload"][] };
  if (batch.type === "r2.batch") {
    const items = Array.isArray(batch.items) ? batch.items : [];
    if (!r2Config() || !items.length || items.length > 300) return NextResponse.json({ error: "invalid" }, { status: 400 });
    try {
      if (!(await takeUploadToken(me.orgId, "case", Date.now(), items.length))) return NextResponse.json({ error: "refused" }, { status: 429 });
      const tickets = await Promise.all(items.map(async (payload) => {
        try { return await handleUpload({ body: { type: "blob.generate-client-token", payload: { ...payload, multipart: false } } as HandleUploadBody, request: req, limits, onBeforeGenerateToken: async (pathname) => { guard(pathname); return opts; } }); }
        catch { return null; } // that file asks for its own ticket and gets the real reason
      }));
      return NextResponse.json({ tickets });
    } catch (e) {
      console.error("upload batch refused:", (e as Error)?.name);
      return NextResponse.json({ error: e instanceof R2Error ? "store" : "refused" }, { status: e instanceof R2Error ? 502 : 400 });
    }
  }
  try {
    const res = await handleUpload({
      body, request: req, limits: { allowedContentTypes: UPLOAD_TYPES, maximumSizeInBytes: MAX_FILE_BYTES },
      onBeforeGenerateToken: async (pathname) => {
        // under the organisation's own folder, and never a path that steps out of it again (`<org>/../<other org>/…`)
        if (!pathname.startsWith(`${me.orgId}/`) || climbs(pathname)) throw new Error("bad path");
        // S-U9: so many tokens per organisation and hour (upload-cap.ts)
        if (!(await takeUploadToken(me.orgId, "case"))) { tooMany = true; throw new Error("too many upload tokens this hour"); }
        return {
          allowedContentTypes: UPLOAD_TYPES,
          maximumSizeInBytes: MAX_FILE_BYTES,
          addRandomSuffix: true,
        };
      },
      // No onUploadCompleted on purpose: with it, the file store calls this route back after every upload. That call carries no
      // sign-in, so it was answered 401 and filled the logs with errors. Nothing here needs to know that an upload finished
      // (the browser sends the stored URLs with the case), and without it the token asks for no call back.
    });
    return NextResponse.json(res);
  } catch (e) {
    // the reason stays in the server log; the browser only shows "upload failed" for any refusal here
    console.error("upload token refused:", (e as Error)?.name, String((e as Error)?.message ?? "").slice(0, 200));
    if (e instanceof R2Error) return NextResponse.json({ error: "store" }, { status: 502 }); // the file store failed: not a refusal
    return NextResponse.json({ error: "refused" }, { status: tooMany ? 429 : 400 });
  }
}
