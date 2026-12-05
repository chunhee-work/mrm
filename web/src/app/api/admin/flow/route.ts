import { NextResponse, type NextRequest } from "next/server";
import { isAdminRequest } from "@/lib/admin/auth";
import { flowNow } from "@/lib/admin/flow";

export const dynamic = "force-dynamic";

/** The live line for /admin/flow (polled every few seconds). Anyone without the admin key session gets the same 404 as a missing page. */
export async function GET(req: NextRequest) {
  if (!(await isAdminRequest())) return new NextResponse(null, { status: 404 });
  const data = await flowNow({ includeInternal: req.nextUrl.searchParams.get("internal") === "1" });
  return NextResponse.json(data, { headers: { "cache-control": "no-store" } });
}
