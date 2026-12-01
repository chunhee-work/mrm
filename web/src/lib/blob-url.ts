// One check for every route that is handed the URL of an uploaded file (new case, added files, zip split).
// The server later downloads these URLs, so only our own file store and only the caller's own folder may pass.
// No imports: also safe in the browser.

const STORE_HOST = ".blob.vercel-storage.com";

/**
 * The stand-in store of the local hard test (scripts/fake-blob.mjs): the origin the blob client was pointed at, and only when
 * that is this machine. Never on a real deployment.
 */
function localStore(): string | null {
  if (process.env.VERCEL === "1") return null;
  const raw = process.env.VERCEL_BLOB_API_URL || process.env.NEXT_PUBLIC_VERCEL_BLOB_API_URL;
  if (!raw) return null;
  try {
    const u = new URL(raw);
    return ["127.0.0.1", "localhost", "[::1]"].includes(u.hostname) ? u.origin : null;
  } catch {
    return null;
  }
}

/**
 * The hosts of our own store, `<store id>.private…` (what this app uses) and `<store id>.public…`, so a file kept in somebody
 * else's store on the same service never passes. The store id is the fourth part of the store's token
 * (`vercel_blob_rw_<store id>_<secret>`); only that part is read, and nothing of the token is ever logged.
 * null when there is no token (the browser has none) or it has another shape: then any host of the service passes, as it did
 * before, rather than every upload being refused.
 */
function ownHosts(): string[] | null {
  const id = /^vercel_blob_rw_([a-z0-9]+)_\S+$/i.exec((process.env.BLOB_READ_WRITE_TOKEN ?? "").trim())?.[1]
    || /^[a-z0-9]+$/i.exec((process.env.VERCEL_BLOB_STORE_ID ?? "").trim().replace(/^store_/i, ""))?.[0];
  if (id) return ["private", "public"].map((access) => `${id.toLowerCase()}.${access}${STORE_HOST}`);
  // no known Vercel store (also with R2): any host of the service passes, as before. Safe: the path is still checked against the
  // organisation's folder, and the file is read by that path with our own keys (R2, or our own Vercel store), never from that host
  return null;
}

/**
 * The host of our Cloudflare R2 bucket (`<bucket>.<account id>.r2.cloudflarestorage.com`, store/r2.ts) when R2_ACCOUNT_ID and
 * R2_BUCKET are set on the server; null in the browser and when R2 is not set up.
 */
function r2Host(): string | null {
  const account = (process.env.R2_ACCOUNT_ID ?? "").trim().toLowerCase(), bucket = (process.env.R2_BUCKET ?? "").trim();
  if (!process.env.R2_ACCESS_KEY_ID?.trim() || !process.env.R2_SECRET_ACCESS_KEY?.trim()) return null; // as store/r2.ts: all four or none
  return /^[a-f0-9]{32}$/.test(account) && /^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$/.test(bucket) ? `${bucket}.${account}.r2.cloudflarestorage.com` : null;
}

/**
 * Does a decoded path step out of its folder? True for a part that is `.` or `..` (also when it was written with %2e or %2f,
 * or hidden under a second layer of encoding) and for a backslash. Dots inside a file name ("report..final.pdf") are fine.
 */
export function climbs(path: string): boolean {
  if (path.includes("\\")) return true;
  let p = path;
  for (let layer = 0; layer < 3; layer++) {
    if (p.split(/[\\/]/).some((part) => part === "." || part === "..")) return true;
    // One escape at a time, and only plain characters (the dot, the slashes and % are among them). Decoding the whole path at once
    // stopped at the first "%" that is no escape ("100%" in a name) and so let a `..` hidden behind it through.
    const next = p.replace(/%([0-7][0-9a-f])/gi, (_, hex: string) => String.fromCharCode(parseInt(hex, 16)));
    if (next === p) return false;
    p = next;
  }
  return false;
}

/**
 * The decoded path of an uploaded file when the URL is https, on our own file store, and under the organisation's own folder
 * (`/<orgId>/…`) without stepping out of it. Anything else gives null and must be refused.
 */
export function ownBlobPath(url: string, orgId: string): string | null {
  let u: URL;
  let path: string;
  try { u = new URL(url); path = decodeURIComponent(u.pathname); } catch { return null; }
  const hosts = ownHosts();
  const r2 = r2Host();
  // a URL's host is always lower case. Old Vercel Blob URLs stay valid: they are read by pathname from R2 once the files are copied
  const ours = (r2 !== null && u.hostname === r2) || (hosts ? hosts.includes(u.hostname) : u.hostname.endsWith(STORE_HOST));
  const onStore = (u.protocol === "https:" && ours && u.port === "") || u.origin === localStore();
  if (!onStore || u.username || u.password) return null;
  if (!orgId || !path.startsWith(`/${orgId}/`) || climbs(path)) return null;
  return path;
}
