import { requireAdmin } from "@/lib/admin/auth";
import { flowNow } from "@/lib/admin/flow";
import { FlowView } from "@/components/admin/flow/flow-view";
import type { Layout } from "@/components/admin/flow/scene";
import { Shell, readSp, type Sp } from "../_ui";

/** The live factory line: every open case as a box on the belt, standing at the station it has reached. */
export default async function Flow({ searchParams }: { searchParams: Sp }) {
  await requireAdmin();
  const sp = await searchParams;
  const { scope } = await readSp(searchParams);
  const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
  const v = one(sp.v);
  const layout: Layout = v === "loop" || v === "stacks" ? v : "line";
  const data = await flowNow(scope);
  return (
    <Shell current="flow" scope={scope} title="Workflow">
      <FlowView initial={data} layout={layout} internal={scope.includeInternal} demoFirst={one(sp.demo) === "1"} still={one(sp.still) === "1"} />
    </Shell>
  );
}
