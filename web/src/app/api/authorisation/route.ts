import { NextResponse } from "next/server";
import { getUserOrNull } from "@/lib/session";
import { activeAuthorisation, signAuthorisation } from "@/lib/authorisation/store";
import { cleanSigning } from "@/lib/authorisation/wording";

export async function GET() {
  const me = await getUserOrNull();
  if (!me) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  return NextResponse.json({ authorisation: await activeAuthorisation(me.orgId), email: me.user.email });
}

// The firm agrees. The person's email is taken from the signed-in account, never from the form.
export async function POST(req: Request) {
  const me = await getUserOrNull();
  if (!me) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const c = cleanSigning(await req.json().catch(() => null));
  if (!c.ok) return NextResponse.json({ error: "invalid", field: c.field }, { status: 400 });
  const authorisation = await signAuthorisation({ orgId: me.orgId, userId: me.user.id, accountEmail: me.user.email, firmName: c.firmName, ssmNo: c.ssmNo, signerName: c.signerName, signerPosition: c.signerPosition, userAgent: req.headers.get("user-agent") });
  return NextResponse.json({ authorisation });
}
