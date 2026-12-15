import { requireUser } from "@/lib/session";
import { activeAuthorisation } from "@/lib/authorisation/store";
import AuthorisationPage from "./view";

export const dynamic = "force-dynamic";

// The authorisation on a page of its own (plan #330). Signing returns to Details; a signed firm sees its copy.
export default async function Page() {
  const { orgId } = await requireUser();
  return <AuthorisationPage auth={await activeAuthorisation(orgId).catch(() => null)} />;
}
