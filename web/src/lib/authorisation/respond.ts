import "server-only";
import { authorisationPdf } from "./pdf";
import type { AuthRow } from "./store";

export async function pdfResponse(row: AuthRow): Promise<Response> {
  const bytes = await authorisationPdf(row.wordingText);
  const slug = row.firmName.replace(/[^A-Za-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "firm";
  return new Response(Buffer.from(bytes), { headers: { "content-type": "application/pdf", "content-disposition": `attachment; filename="authorisation-${slug}.pdf"`, "cache-control": "private, no-store" } });
}
