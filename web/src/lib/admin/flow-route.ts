// The answer of GET /api/admin/flow, apart from Next itself, so the guard can be tested: nothing is read before the admin check passes.
import type { FlowData } from "./flow-place";

export async function flowReply(url: URL, isAdmin: () => Promise<boolean>, load: (includeInternal: boolean) => Promise<FlowData>): Promise<Response> {
  if (!(await isAdmin())) return new Response(null, { status: 404 }); // the same 404 as a page that does not exist
  const data = await load(url.searchParams.get("internal") === "1");
  return Response.json(data, { headers: { "cache-control": "no-store" } });
}
