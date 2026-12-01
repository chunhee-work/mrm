import { createHash, createHmac } from "node:crypto";

// AWS Signature V4 query signing (a "presigned URL"), the way Cloudflare R2's S3 API checks a request. No library: these
// ~60 lines are all the app needs, and every request (server reads and writes, and the browser's upload) goes through it.

export type Creds = { accessKeyId: string; secretAccessKey: string; region: string };

/** RFC 3986 escaping as S3 wants it: only A-Z a-z 0-9 - . _ ~ stay; `/` stays too in a path. */
export function s3Escape(s: string, keepSlash = false): string {
  let out = "";
  for (const byte of Buffer.from(s, "utf8")) {
    const c = String.fromCharCode(byte);
    if (/[A-Za-z0-9\-._~]/.test(c) || (keepSlash && c === "/")) out += c;
    else out += "%" + byte.toString(16).toUpperCase().padStart(2, "0");
  }
  return out;
}

const sha256 = (s: string) => createHash("sha256").update(s, "utf8").digest("hex");
const hmac = (key: Buffer | string, s: string) => createHmac("sha256", key).update(s, "utf8").digest();

export type Presign = {
  method: string;
  host: string;
  /** The object path, not escaped (`/` for the bucket itself). */
  path: string;
  query?: Record<string, string>;
  /** Headers the request must send exactly (e.g. content-type, content-length); host is always signed. */
  headers?: Record<string, string>;
  expiresSec: number;
  now?: Date;
};

/** The full https URL that carries its own signature. Only the access key id appears in it, never the secret. */
export function presignUrl(c: Creds, p: Presign): string {
  const now = p.now ?? new Date();
  const amzDate = now.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, ""); // 20130524T000000Z
  const day = amzDate.slice(0, 8);
  const scope = `${day}/${c.region}/s3/aws4_request`;
  const headers: Record<string, string> = { host: p.host };
  for (const [k, v] of Object.entries(p.headers ?? {})) headers[k.toLowerCase()] = String(v).trim();
  const names = Object.keys(headers).sort();
  const signedHeaders = names.join(";");
  const query: Record<string, string> = {
    ...(p.query ?? {}),
    "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
    "X-Amz-Credential": `${c.accessKeyId}/${scope}`,
    "X-Amz-Date": amzDate,
    "X-Amz-Expires": String(Math.max(1, Math.min(604800, Math.floor(p.expiresSec)))),
    "X-Amz-SignedHeaders": signedHeaders,
  };
  const qs = Object.keys(query).sort().map((k) => `${s3Escape(k)}=${s3Escape(query[k])}`).join("&");
  const uri = s3Escape(p.path.startsWith("/") ? p.path : `/${p.path}`, true);
  const canonical = [p.method.toUpperCase(), uri, qs, names.map((n) => `${n}:${headers[n]}\n`).join(""), signedHeaders, "UNSIGNED-PAYLOAD"].join("\n");
  const toSign = ["AWS4-HMAC-SHA256", amzDate, scope, sha256(canonical)].join("\n");
  const key = hmac(hmac(hmac(hmac(`AWS4${c.secretAccessKey}`, day), c.region), "s3"), "aws4_request");
  const sig = createHmac("sha256", key).update(toSign, "utf8").digest("hex");
  return `https://${p.host}${uri}?${qs}&X-Amz-Signature=${sig}`;
}
