import { requireAdmin } from "@/lib/admin/auth";
import { flowNow } from "@/lib/admin/flow";
import { FlowView } from "@/components/admin/flow/flow-view";
import { Shell, readSp, type Sp } from "../_ui";

/** The live factory line: every open case as a car on the belt, standing at the station it has reached. */
export default async function Flow({ searchParams }: { searchParams: Sp }) {
  await requireAdmin();
  const sp = await searchParams;
  const { scope } = await readSp(searchParams);
  const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
  const data = await flowNow(scope);
  return (
    <Shell current="flow" scope={scope} title={<span className="flex flex-wrap items-center gap-x-3 gap-y-1">Workflow<span id="flow-status" className="flex font-sans tracking-normal" /></span>}>
      <FlowView initial={data} internal={scope.includeInternal} demoFirst={one(sp.demo) === "1"} still={one(sp.still) === "1"} />
    </Shell>
  );
}
