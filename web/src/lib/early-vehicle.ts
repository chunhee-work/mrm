import { z } from "zod";
import { trackedParse, zodOutputFormat, type CallCtx } from "./claude";

// Speed (owner 2026-12-11, audit #5): the photo model needs the car model (VEHICLE: Perodua and lorry part rules, boot lid vs tailgate,
// model bans), and the case only had it after the full read (~45-70 s), so the model (~30 s) ran after it, on the way to Phase A.
// This reads ONLY the registration card's make / model text with a small, fast call beside the full read, so the photo model can
// start at once. The full read stays the source of truth: when its car model is another make, family or body, the photo model is run
// again (sameVehicleClass). EARLY_VEHICLE=on turns it on (off by default until it is tested on real cases).

export const earlyVehicleOn = (env: Record<string, string | undefined> = process.env) => (env.EARLY_VEHICLE ?? "off").toLowerCase() === "on";
/** Small and fast: the card's model line only. Taken from the models this site already prices (pricing.ts). */
export const EARLY_MODEL = process.env.EARLY_VEHICLE_MODEL || "claude-sonnet-5-5";

const Answer = z.object({
  found: z.boolean().describe("true only when a vehicle registration card / certificate of OUR client's car is in the files"),
  model: z.string().describe("The make and model exactly as that card prints them, e.g. \"PERODUA / MYVI - 1.3 EZI (AUTO)\"; \"\" when not found"),
});

const ASK = [
  "These files are one Malaysian motor-claim case. Find the vehicle registration card of the claimant's car (JPJ registration",
  "certificate / VOC / geran: the card with the owner's name, chassis and engine numbers and 'Buatan / Nama Model'). Not an",
  "insurance schedule, not a JPJ search printout of another vehicle, not a police report. Copy its make and model text exactly as",
  "printed (make, ' / ', model, as on the card). If there is no such card, found=false and model \"\".",
].join(" ");

type Doc = { name: string; base64: string };
type Deps = { parse?: typeof trackedParse; deadlineMs?: number };

/** The card's make / model text, or null (no card, no answer, any failure: the photo model then waits for the full read, as before). */
export async function readEarlyVehicle(docs: Doc[], ctx: Omit<CallCtx, "purpose">, deps: Deps = {}): Promise<string | null> {
  if (!docs.length) return null;
  const content: unknown[] = [];
  for (const d of docs) content.push({ type: "text", text: `File: ${d.name}` }, { type: "document", source: { type: "base64", media_type: "application/pdf", data: d.base64 } });
  content.push({ type: "text", text: ASK });
  const left = Math.max(1000, deps.deadlineMs ?? 60_000);
  try {
    const res = await (deps.parse ?? trackedParse)({ ...ctx, purpose: "read_docs", playbook: "early_vehicle" }, {
      model: EARLY_MODEL, max_tokens: 300,
      output_config: { format: zodOutputFormat(Answer) },
      messages: [{ role: "user", content: content as never }],
    } as never, { request: { signal: AbortSignal.timeout(left), timeout: left } } as never);
    const out = (res as { parsed_output?: z.infer<typeof Answer> | null }).parsed_output;
    const model = out?.found ? String(out.model || "").trim() : "";
    return model && /[A-Z]/i.test(model) ? model.slice(0, 120) : null;
  } catch {
    return null;
  }
}

/** The parts of a car-model text the photo model's rules look at (typesafe/photo_train/predict_case.py VEHICLE): make, model family,
 * body (boot lid vs tailgate words) and lorry. Same class = the photo names come out the same, so the early run stands. */
export function vehicleClass(text: string): string {
  const t = String(text || "").toUpperCase().replace(/\s+\/\s+/g, " ").replace(/[^A-Z0-9.() -]/g, " ").replace(/\s+/g, " ").trim();
  const words = t.split(" ").filter(Boolean);
  const make = words[0] ?? "";
  const family = (words[1] ?? "").replace(/^-+|-+$/g, "");
  const body = /\bPICK ?-?UP\b|\bDBL\.? ?CAB\b|\bDOUBLE CAB\b/.test(t) ? "tail"
    : /\b4 ?D(R|OOR)?\b|\bSAL(OON)?\b|\bSEDAN\b/.test(t) ? "boot"
      : /\b[35] ?D(R|OOR)?\b|\bHATCH|\bMPV\b|\bSUV\b|\bWAGON\b/.test(t) ? "tail" : "";
  const lorry = /LORRY|TRUCK/.test(t) ? "lorry" : "";
  return [make, family, body, lorry].join("|");
}

export function sameVehicleClass(a: string, b: string): boolean {
  return !!a && !!b && vehicleClass(a) === vehicleClass(b);
}
