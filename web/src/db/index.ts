import { neon } from "@neondatabase/serverless";
import { drizzle } from "drizzle-orm/neon-http";
import * as schema from "./schema";
import { isWrite, ringDoorbell, ringOwed } from "@/lib/doorbell-ring";

/**
 * Plan #273: every change the website writes may be work for the Mac mini worker, which looks at Neon only when the doorbell (an R2 object)
 * rings. So the Neon client rings it right AFTER a write went through (the worker then sees the row). A read rings only for an earlier
 * write whose ring did not go through. Best effort.
 */
export function withDoorbell<T extends (...a: any[]) => any>(raw: T, ring: () => Promise<void> = ringDoorbell, isOwed: () => boolean = ringOwed): T {
  // The neon client returns a lazy promise (it runs on .then and carries the query for a batch): that promise is kept, only its
  // then() is extended, so a batch of queries still reads queryData. A write rings after it went through, a failed one does not.
  const guard = (fn: (...a: any[]) => any, writes: (...a: any[]) => boolean) => (...a: any[]) => {
    const p = fn(...a);
    if (!writes(...a) || !p || typeof p.then !== "function") return p;
    const orig = p.then.bind(p);
    p.then = (ok?: any, bad?: any) => orig(async (v: unknown) => { await ring(); return v; }).then(ok, bad);
    return p;
  };
  const wrapped = guard(raw, (q) => isWrite(q) || isOwed()) as unknown as T;
  Object.assign(wrapped, raw); // the helpers of the client (unsafe, ...) stay as they are
  const q = (raw as any).query;
  // drizzle calls `client.query ?? client`: the same guard on it, or its queries would never ring
  if (typeof q === "function") (wrapped as any).query = guard(q.bind(raw), (s) => isWrite(s) || isOwed());
  const tx = (raw as any).transaction;
  if (typeof tx === "function") (wrapped as any).transaction = async (...a: unknown[]) => { const out = await tx.apply(raw, a); await ring(); return out; };
  return wrapped;
}

type Db = ReturnType<typeof drizzle<typeof schema>>;
let _db: Db | null = null;
function get(): Db {
  if (!_db) {
    const url = process.env.DATABASE_URL;
    if (!url) throw new Error("DATABASE_URL is not set");
    if (/@(localhost|127\.0\.0\.1)[:/]/.test(url)) {
      // Local test database only (CI / sandbox). Production always uses Neon over HTTP.
      // eslint-disable-next-line @typescript-eslint/no-require-imports
      const { Pool } = require("pg");
      const { drizzle: pgDrizzle } = require("drizzle-orm/node-postgres");
      _db = pgDrizzle(new Pool({ connectionString: url }), { schema }) as unknown as Db;
    } else {
      _db = drizzle(withDoorbell(neon(url)), { schema });
    }
  }
  return _db;
}
// Lazy so `next build` works without secrets.
export const db = new Proxy({} as Db, { get: (_t, p) => (get() as any)[p] });
export { schema };
