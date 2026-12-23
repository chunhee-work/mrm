import { r2Config } from "@/lib/store/r2";
// Parsing of the comma-separated env lists that shape /admin numbers (access itself is the secret key, see key.ts). Pure: tests can import it.
export type EmailList = { emails: string[]; valid: boolean };

/** Trim, lowercase, drop empties, dedupe. `valid` is false when any entry is not a plain address. */
export function parseEmailList(raw: string | undefined | null): EmailList {
  const emails = [...new Set((raw ?? "").split(",").map((s) => s.trim().toLowerCase()).filter(Boolean))];
  const valid = emails.every((e) => /^[^\s@,]+@[^\s@,]+$/.test(e));
  return { emails, valid };
}

export const SMOKE_EMAIL = "smoke-tester@autoclaim.invalid";

/** Accounts left out of every admin number unless ?internal=1: the smoke account, ADMIN_EMAILS, ADMIN_EXCLUDE_EMAILS. */
export function internalEmails(adminRaw = process.env.ADMIN_EMAILS, excludeRaw = process.env.ADMIN_EXCLUDE_EMAILS): string[] {
  const a = parseEmailList(adminRaw);
  const x = parseEmailList(excludeRaw);
  return [...new Set([SMOKE_EMAIL, ...(a.valid ? a.emails : []), ...(x.valid ? x.emails : [])])];
}

/** The only env names /admin Health may mention. Presence only, never values. */
export const REQUIRED_CONFIG = [
  "DATABASE_URL", "BETTER_AUTH_SECRET", "ANTHROPIC_API_KEY_APP", "ANTHROPIC_ADMIN_KEY",
  "RESEND_API_KEY", "EMAIL_FROM", "BLOB_READ_WRITE_TOKEN", "ADMIN_SECRET_KEY",
  "CRON_SECRET", // without it every scheduled run (file keeper, purge, payment recheck) answers 401 and nothing shows it
  "MERIMEN_CRED_KEY",
] as const;

/** Switches that must be the exact word "on" in production; a missing or mistyped one sends work the way the owner ruled out
 * (photos to the other model, the old remote browser window). Health shows them like a missing name.
 * EXT_CONNECT is NOT here: on the website it only opens the old in-page Merimen window, which stays off (the worker has its own EXT_CONNECT). */
export const REQUIRED_ON = ["PHOTO_WORKER", "WORKER_UI"] as const;
const R2_KEYS = ["R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"] as const;
export function missingConfig(env: Record<string, string | undefined> = process.env): string[] {
  // the file store is either Cloudflare R2 (all four R2_* names) or Vercel Blob; a half-set R2 is reported by its missing names
  const r2Set = R2_KEYS.filter((k) => env[k]?.trim()); // trimmed, as the store reads them
  const r2Missing: string[] = r2Set.length ? R2_KEYS.filter((k) => !env[k]?.trim()) : [];
  // the same test the store itself makes (store/r2.ts): a mistyped account id or bucket name does not count as set up
  const r2Ok = r2Config(env as NodeJS.ProcessEnv) !== null;
  if (r2Set.length === R2_KEYS.length && !r2Ok) {
    if (!/^[a-f0-9]{32}$/i.test((env.R2_ACCOUNT_ID ?? "").trim())) r2Missing.push("R2_ACCOUNT_ID");
    if (!/^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$/.test((env.R2_BUCKET ?? "").trim())) r2Missing.push("R2_BUCKET");
  }
  const vercelTok = /^vercel_blob_rw_[a-z0-9]+_/i.test((env.BLOB_READ_WRITE_TOKEN ?? "").trim());
  const storeOk = r2Ok || !!env.BLOB_READ_WRITE_TOKEN?.trim();
  // R2 without the Vercel token: the old files' URLs are only ours with the Vercel store id (blob-url.ts)
  if (r2Ok && !vercelTok && !/^[a-z0-9]+$/i.test((env.VERCEL_BLOB_STORE_ID ?? "").trim().replace(/^store_/i, ""))) r2Missing.push("VERCEL_BLOB_STORE_ID");
  return [...REQUIRED_CONFIG.filter((k) => !env[k]?.trim() && !(k === "BLOB_READ_WRITE_TOKEN" && storeOk)), ...r2Missing,
    ...REQUIRED_ON.filter((k) => env[k] !== "on").map((k) => `${k} (must be "on")`)];
}
