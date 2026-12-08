import { requireAdmin } from "@/lib/admin/auth";
import { readPlatforms } from "@/lib/admin/platforms-live";
import { factsAgeDays, platforms, PLAN_FACTS_CHECKED, PLAN_FACTS_STALE_DAYS } from "@/lib/admin/platforms";
import { CardsView, JobsView, ListView } from "@/components/admin/platforms/platforms-view";
import { IconErrors } from "../_icons";
import { Shell, readSp, type Sp } from "../_ui";

/** Every outside service the product runs on: what it does, how much of its plan is used, what it costs a month. Read-only. */
export default async function Platforms({ searchParams }: { searchParams: Sp }) {
  await requireAdmin();
  const sp = await searchParams;
  const { scope } = await readSp(searchParams);
  const v = (Array.isArray(sp.v) ? sp.v[0] : sp.v) ?? "c";
  const list = platforms(await readPlatforms());
  const age = factsAgeDays(new Date());
  return (
    <Shell current="platforms" scope={scope} title="Platforms">
      {age > PLAN_FACTS_STALE_DAYS ? (
        <p className="mb-4 flex items-center gap-2.5 rounded-[18px] bg-ambertint px-5 py-3 text-[14px] font-medium text-fg"><IconErrors className="text-amber" />Plan limits and prices were last checked on {PLAN_FACTS_CHECKED}. A developer re-checks them on each platform&apos;s price page.</p>
      ) : null}
      {v === "a" ? <CardsView list={list} /> : v === "b" ? <ListView list={list} /> : <JobsView list={list} />}
    </Shell>
  );
}
