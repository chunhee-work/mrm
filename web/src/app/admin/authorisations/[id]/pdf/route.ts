import { NextResponse } from "next/server";
import { isAdminRequestFresh } from "@/lib/admin/auth";
import { authorisationRow } from "@/lib/authorisation/store";
import { pdfResponse } from "@/lib/authorisation/respond";

export const dynamic = "force-dynamic";

export async function GET(_req: Request, ctx: { params: Promise<{ id: string }> }) {
  if (!(await isAdminRequestFresh())) return new NextResponse(null, { status: 404 });
  const row = await authorisationRow((await ctx.params).id);
  if (!row) return new NextResponse(null, { status: 404 });
  return pdfResponse(row);
}
