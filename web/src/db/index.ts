import { neon } from "@neondatabase/serverless";
import { drizzle } from "drizzle-orm/neon-http";
import * as schema from "./schema";
import { isWrite, ringDoorbell } from "@/lib/doorbell-ring";

/**
 * Plan #273: every change the website writes may be work for the Mac mini worker, which looks at Neon only when the doorbell (an R2 object)
 * rings. So the Neon client rings it right AFTER a write went through (the worker then sees the row). Reads never ring. Best effort.
 */
export function withDoorbell<T extends (...a: any[]) => any>(raw: T, ring: () => Promise<void> = ringDoorbell): T {
  const wrapped = (async (query: unknown, ...rest: unknown[]) => {
    const out = await raw(query, ...rest);
    if (isWrite(query)) await ring();
    return out;
  }) as unknown as T;
  // the helpers of the client (transaction, unsafe, ...) stay as they are, a batch of writes rings once after it went through
  Object.assign(wrapped, raw);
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
