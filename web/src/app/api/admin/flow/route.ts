import type { NextRequest } from "next/server";
import { isAdminRequestFresh } from "@/lib/admin/auth";
import { flowNow } from "@/lib/admin/flow";
import { flowReply } from "@/lib/admin/flow-route";

export const dynamic = "force-dynamic";

/** The live line for /admin/flow (polled every few seconds). Anyone without the admin key session gets the same 404 as a missing page. */
export const GET = (req: NextRequest) => flowReply(req.nextUrl, isAdminRequestFresh, (includeInternal) => flowNow({ includeInternal }));
