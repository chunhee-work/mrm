import { NextResponse } from "next/server";
import { getUserOrNull } from "@/lib/session";
import { authorisationRow } from "@/lib/authorisation/store";
import { pdfResponse } from "@/lib/authorisation/respond";

// Any member of the organisation can download its own signed copies. Someone else's id and an unknown id both answer 404.
export async function GET(_req: Request, ctx: { params: Promise<{ id: string }> }) {
  const me = await getUserOrNull();
  if (!me) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const row = await authorisationRow((await ctx.params).id);
  if (!row || row.orgId !== me.orgId) return NextResponse.json({ error: "not_found" }, { status: 404 });
  return pdfResponse(row);
}
