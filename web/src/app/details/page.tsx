import { requireUser } from "@/lib/session";
import { credView } from "@/lib/ext/worker-store";
import { pageMeta } from "@/lib/meta";
import DetailsForm from "./details-form";

export const generateMetadata = () => pageMeta("pf.title", { index: false });
export const dynamic = "force-dynamic";

// The user's details and workshop for APC bot, typed and changed right here (owner 2026-11-27: the side bar has one link to it).
export default async function DetailsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const { orgId } = await requireUser();
  const { fix, slot } = await searchParams; // a stopped case's button leads here, to the box to correct (case-stop.ts)
  return <DetailsForm cred={await credView(orgId)} fix={fix === "manager" || fix === "adjuster" || fix === "workshop" ? fix : undefined} fixSlot={slot === "2" || slot === "3" ? Number(slot) : 1} />;
}
