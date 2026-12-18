// Credit packs. 1000 credits = 1 case (owner, 2026-11-15).
//
// Prices approved by the owner for go-live (2026-11-27); option B picked 2026-12-08: 1 = RM25, 10 = RM200 (RM20 each), 50 = RM750 (RM15 each).
// USD = MYR / 4.16 rounded. Lemon Squeezy variant prices must match the USD price, or the pack is greyed out for that provider. While `approved` is false a pack is only sold in test mode.
// Changing a price or title: bump `version`.
export type Currency = "MYR" | "USD";

export type Pack = {
  id: string;
  title: string;
  version: number;
  credits: number;
  /** minor units: sen for MYR, cents for USD */
  price: Record<Currency, number>;
  approved: boolean;
};

export const PACKS: readonly Pack[] = [
  { id: "pack_1", title: "1 case", version: 2, credits: 1000, price: { MYR: 2500, USD: 600 }, approved: true },
  { id: "pack_10", title: "10 cases", version: 2, credits: 10000, price: { MYR: 20000, USD: 4800 }, approved: true },
  { id: "pack_50", title: "50 cases", version: 1, credits: 50000, price: { MYR: 75000, USD: 18000 }, approved: true },
];

export function getPack(id: string): Pack | undefined {
  return PACKS.find((p) => p.id === id);
}

export type PaymentsMode = "test" | "live";
export function paymentsMode(): PaymentsMode {
  return (process.env.PAYMENTS_MODE ?? "").trim().toLowerCase() === "live" ? "live" : "test"; // review r16: "Live" / "live " are live too
}
/** In live mode only approved packs can be sold. */
export function packSellable(p: Pack, mode: PaymentsMode = paymentsMode()): boolean {
  return mode === "test" || p.approved;
}
