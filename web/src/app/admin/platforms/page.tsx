import { requireAdmin } from "@/lib/admin/auth";
import { readPlatforms } from "@/lib/admin/platforms-live";
import { factsAgeDays, platforms, PLAN_FACTS_CHECKED, PLAN_FACTS_STALE_DAYS } from "@/lib/admin/platforms";
import { PlatformsView, type Density, type StatusLook } from "@/components/admin/platforms/platforms-view";
import { IconErrors } from "../_icons";
import { Shell, readSp, type Sp } from "../_ui";
import { AutoRefresh } from "../cost/auto-refresh";

/** Every outside service the product runs on: what it does, how much of its plan is used, what it costs a month. Read-only. */
export default async function Platforms({ searchParams }: { searchParams: Sp }) {
  await requireAdmin();
  const { scope } = await readSp(searchParams);
  const dv = (await searchParams).d;
  const d: Density = dv === "b" || dv === "c" ? dv : "a";
  const svv = (await searchParams).s;
  const sv: StatusLook = svv === "2" || svv === "3" ? svv : "1";
  const readings = await readPlatforms();
  const list = platforms(readings), now = readings.now;
  const age = factsAgeDays(new Date());
  return (
    <Shell current="platforms" scope={scope} title={<>Platforms <span className="ml-2 align-middle font-sans"><AutoRefresh every={60} /></span></>}>
      {age > PLAN_FACTS_STALE_DAYS ? (
        <p className="mb-4 flex items-center gap-2.5 rounded-[18px] bg-ambertint px-5 py-3 text-[14px] font-medium text-fg"><IconErrors className="text-amber" />Plan limits and prices were last checked on {PLAN_FACTS_CHECKED}. A developer re-checks them on each platform&apos;s price page.</p>
      ) : null}
      <PlatformsView list={list} now={now} d={d} sv={sv} />
    </Shell>
  );
}
