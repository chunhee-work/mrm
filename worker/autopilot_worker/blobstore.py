"""The private case-file store: Cloudflare R2 (S3 API, presigned URLs) when R2_* is set, else Vercel Blob. Neither the R2
secret nor the Vercel token is ever put in a URL or logged."""

from __future__ import annotations

import datetime as _dt
import hashlib
import http.client
import hmac
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from urllib.parse import quote, unquote, urlsplit


# ---- Cloudflare R2 (same scheme as web/src/lib/store/sigv4.ts) ----

@dataclass(frozen=True)
class R2:
    account: str
    key_id: str
    bucket: str
    secret: str = field(repr=False)

    @property
    def host(self) -> str:
        return f"{self.bucket}.{self.account}.r2.cloudflarestorage.com"


_ACCOUNT = re.compile(r"^[a-f0-9]{32}$")
_BUCKET = re.compile(r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")


def r2_from_env(e: dict) -> R2 | None:
    """All four of R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET, or None (then Vercel Blob is used)."""
    a = (e.get("R2_ACCOUNT_ID") or "").strip().lower()
    k = (e.get("R2_ACCESS_KEY_ID") or "").strip()
    s = (e.get("R2_SECRET_ACCESS_KEY") or "").strip()
    b = (e.get("R2_BUCKET") or "").strip()
    if not (a and k and s and b) or not _ACCOUNT.match(a) or not _BUCKET.match(b):
        return None
    return R2(account=a, key_id=k, bucket=b, secret=s)


def _esc(s: str, keep_slash: bool = False) -> str:
    return quote(s, safe="-._~/" if keep_slash else "-._~")


def presign(r2: R2, method: str, key: str, *, expires: int = 300, query: dict | None = None, headers: dict | None = None,
            now: _dt.datetime | None = None, region: str = "auto", host: str | None = None) -> str:
    """AWS SigV4 query signing (UNSIGNED-PAYLOAD). `key` is the object key, not escaped."""
    now = now or _dt.datetime.now(_dt.timezone.utc)
    amz = now.strftime("%Y%m%dT%H%M%SZ")
    day = amz[:8]
    scope = f"{day}/{region}/s3/aws4_request"
    host = host or r2.host
    hs = {"host": host, **{k.lower(): str(v).strip() for k, v in (headers or {}).items()}}
    names = sorted(hs)
    signed_headers = ";".join(names)
    q = {**(query or {}), "X-Amz-Algorithm": "AWS4-HMAC-SHA256", "X-Amz-Credential": f"{r2.key_id}/{scope}", "X-Amz-Date": amz,
         "X-Amz-Expires": str(max(1, min(604800, int(expires)))), "X-Amz-SignedHeaders": signed_headers}
    qs = "&".join(f"{_esc(k)}={_esc(q[k])}" for k in sorted(q))
    uri = _esc("/" + key.lstrip("/") if key else "/", keep_slash=True)
    canonical = "\n".join([method.upper(), uri, qs, "".join(f"{n}:{hs[n]}\n" for n in names), signed_headers, "UNSIGNED-PAYLOAD"])
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    k = ("AWS4" + r2.secret).encode()
    for part in (day, region, "s3", "aws4_request"):
        k = hmac.new(k, part.encode(), hashlib.sha256).digest()
    sig = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    return f"https://{host}{uri}?{qs}&X-Amz-Signature={sig}"


def key_of(url_or_path: str, r2: R2) -> str:
    """The object key of a stored file: a pathname, our R2 URL, or an old Vercel Blob URL (copied to R2 under the same pathname)."""
    if not url_or_path:
        raise ValueError("blob")
    if url_or_path[:7].lower() == "http://":
        raise ValueError("blob host")  # the website refuses it too (no store of ours is plain http)
    if url_or_path[:8].lower() == "https://":
        parts = urlsplit(url_or_path)
        if re.search(r"%(?![0-9a-fA-F]{2})", parts.path):
            raise ValueError("blob path")  # a broken escape: the website refuses it as a bad path
        host = (parts.hostname or "").lower()  # the website keeps the URL as sent; its check lowercases the host too
        if parts.port or (host != r2.host and not host.endswith(".blob.vercel-storage.com")):
            raise ValueError("blob host")
        try:
            key = unquote(parts.path, errors="strict").lstrip("/")
        except UnicodeDecodeError:
            raise ValueError("blob path") from None
    else:
        key = url_or_path.lstrip("/")  # as the website reads a pathname
    # a backslash (zip entries made on Windows) is fine: presign sends it escaped as %5C, as the website does
    if not key or any(p in ("..", ".") for p in key.split("/")):
        raise ValueError("blob path")
    return key


def private_url(url_or_path: str, token: str) -> str:
    """Full private URL, or a pathname plus the store id inside a Vercel blob token. The token secret is not part of the URL."""
    if not url_or_path or not token:
        raise ValueError("blob")
    if url_or_path[:8].lower() == "https://":
        parts = urlsplit(url_or_path)
        if parts.netloc.endswith(".r2.cloudflarestorage.com"):
            raise ValueError("an R2 file, but R2_ACCOUNT_ID/R2_ACCESS_KEY_ID/R2_SECRET_ACCESS_KEY/R2_BUCKET are not all set on this worker")
        if not parts.netloc.endswith(".blob.vercel-storage.com"):
            raise ValueError("blob host")
        return url_or_path
    if ".." in url_or_path or url_or_path.startswith("/"):
        raise ValueError("blob path")
    bits = token.split("_")
    # vercel_blob_rw_<storeId>_<secret>
    if len(bits) < 5 or bits[0] != "vercel" or bits[1] != "blob" or bits[2] != "rw" or not bits[3] or not bits[4]:
        raise ValueError("blob token")
    return f"https://{bits[3]}.private.blob.vercel-storage.com/{url_or_path}"


def blob_requests(url_or_path: str, store, vercel_token: str = "") -> list[tuple[str, dict[str, str]]]:
    """Where to read one file, in order: R2, then (while the Vercel token is still set and the file is an old Vercel one or a
    bare pathname) Vercel Blob, for files not copied to R2 yet. The website reads the same way (web/src/lib/store/index.ts)."""
    out = [blob_request(url_or_path, store)]
    if isinstance(store, R2) and vercel_token and (url_or_path[:8].lower() != "https://" or (urlsplit(url_or_path).hostname or "").endswith(".blob.vercel-storage.com")):
        try:
            out.append(blob_request(url_or_path, vercel_token))
        except ValueError:
            pass
    return out


def fetch_first(target: str, requests: list, **kw) -> str:
    """fetch_private over `requests` in order: a 404 (not there) moves on to the next place; anything else is raised."""
    import urllib.error

    for i, (req_url, headers) in enumerate(requests):
        try:
            return fetch_private(target, req_url, headers, not_there_final=i < len(requests) - 1, **kw)
        except urllib.error.HTTPError as e:
            if e.code != 404 or i == len(requests) - 1:
                raise
    raise ValueError("blob")


def blob_request(url_or_path: str, token) -> tuple[str, dict[str, str]]:
    """`token` is the store: an R2 (presigned URL, no header) or the Vercel Blob token (Authorization header)."""
    if isinstance(token, R2):
        # an hour: fetch_private tries one URL up to 3 times with 180 s each and waits between, far past 5 minutes
        return presign(token, "GET", key_of(url_or_path, token), expires=3600), {}
    return private_url(url_or_path, token), {"Authorization": f"Bearer {token}"}


# ---- downloaded case files on this machine: <state>/files/<case id>/<job id>/<item id>-<name>, removed when that job ends ----

_ID_BAD = re.compile(r"[^A-Za-z0-9_-]")
NAME_MAX_BYTES = 150


def _safe_id(value) -> str:
    """A case or photo id as one folder-safe word. Ids are ours, but nothing that came out of the database is used as a path as it is."""
    s = _ID_BAD.sub("_", "" if value is None else str(value))[:80]
    if not s:
        raise ValueError("id")
    return s


def _safe_name(name) -> str:
    """The file name a user uploaded, as stored in the database: untrusted. Directory parts (/ and \\) and control characters are
    dropped, so it can only ever be a plain name; a long name is cut and keeps its ending."""
    base = str(name or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = "".join(ch for ch in base if ch >= " " and ch != "\x7f").encode("utf-8", "ignore").decode("utf-8")
    if base in ("", ".", ".."):
        return "file"
    if len(base.encode("utf-8")) > NAME_MAX_BYTES:
        stem, ext = os.path.splitext(base)
        ext = ext[:16]
        base = stem.encode("utf-8")[: NAME_MAX_BYTES - len(ext.encode("utf-8"))].decode("utf-8", "ignore") + ext
    return base


def local_file(store_dir: str, case_id, job_id, item_id, name) -> str:
    """Where one downloaded file goes. Each job has its own folder under the case, so two jobs of one case never share (or remove)
    each other's files; the item id in front keeps two photos with the same name apart."""
    return os.path.join(store_dir, _safe_id(case_id), _safe_id(job_id), f"{_safe_id(item_id)}-{_safe_name(name)}")


def write_private(path: str, data: bytes) -> None:
    """Folders 0700, file 0600: case photos and PDFs are customers' data."""
    job_dir = os.path.dirname(path)
    case_dir = os.path.dirname(job_dir)
    for d in (os.path.dirname(case_dir), case_dir, job_dir):
        os.makedirs(d, mode=0o700, exist_ok=True)
    part = path + ".part"  # written whole, then renamed: a file that is there is always complete (a later try reuses it)
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(part, path)


RETRY_WAITS = (3, 10)  # a passing network blip on the worker box (seen 2026-11-28: one URLError failed a whole Phase A)


from .deadline import within  # noqa: E402


def fetch_private(target: str, req_url: str, headers: dict, *, opener=None, timeout: float = 60, waits=RETRY_WAITS, sleep=time.sleep,
                  not_there_final: bool = False,
                  deadline: float | None = None) -> str:
    """One Blob file to `target`. A file already there (a former try of the same job) is used as it is. A failed read is tried
    again after each wait in `waits`; the last failure is raised."""
    if os.path.isfile(target) and os.path.getsize(target) > 0:
        return target
    import urllib.request

    open_url = opener or urllib.request.urlopen

    def once():
        with open_url(urllib.request.Request(req_url, headers=headers), timeout=timeout) as r:
            return r.read()

    for wait in (*waits, None):
        try:
            write_private(target, within(once, deadline if deadline is not None else timeout * 3))
            return target
        except (OSError, http.client.HTTPException) as e:  # URLError, a time-out, a reset connection, a hung read (TimeoutError) and a
            # body cut off part-way (IncompleteRead, an HTTPException: review r27) are all passing blips
            if not_there_final and getattr(e, "code", None) == 404:
                raise  # another place is tried next (fetch_first): no point waiting for this one
            if wait is None:
                raise
            sleep(wait)
    return target


def remove_job_files(store_dir: str, case_id, job_id) -> None:
    """The job is over (done or failed): ITS downloads go, nothing of another job of the same case. The case folder goes too once
    it is empty. Missing folder = nothing to do. Never raises."""
    try:
        case_dir = os.path.join(store_dir, _safe_id(case_id))
        shutil.rmtree(os.path.join(case_dir, _safe_id(job_id)), ignore_errors=True)
    except ValueError:
        return
    try:
        os.rmdir(case_dir)  # only succeeds when nothing else is in it
    except OSError:
        pass


def sweep_old_files(store_dir: str, max_age: float = 6 * 3600, now=time.time) -> int:
    """Left-overs: a job that was killed never reached its clean-up, and files from before folders per case lie flat in store_dir.
    Everything directly under store_dir that has not changed for max_age seconds is removed (far longer than any job runs).
    A link is removed, never followed. Returns how many entries went."""
    gone = 0
    try:
        entries = list(os.scandir(store_dir))
    except OSError:
        return 0
    t = now()
    for e in entries:
        try:
            if t - e.stat(follow_symlinks=False).st_mtime < max_age:
                continue
            if e.is_dir(follow_symlinks=False):
                shutil.rmtree(e.path)
            else:
                os.unlink(e.path)
            gone += 1
        except OSError:
            continue
    return gone


API = "https://vercel.com/api/blob"
API_VERSION = "13"


def store_id(token: str) -> str:
    bits = token.split("_")
    if len(bits) < 5 or bits[0] != "vercel" or bits[1] != "blob" or bits[2] != "rw" or not bits[3]:
        raise ValueError("blob token")
    return bits[3]


def put_request(pathname: str, token: str, content_type: str = "image/jpeg") -> tuple[str, dict[str, str]]:
    """Same wire format as @vercel/blob put() with access private. The token goes only into the header."""
    if not pathname or ".." in pathname or pathname.startswith("/"):
        raise ValueError("blob path")
    from urllib.parse import quote

    return f"{API}/?pathname={quote(pathname, safe='/')}", {
        "authorization": f"Bearer {token}",
        "x-api-version": API_VERSION,
        "x-vercel-blob-store-id": store_id(token),
        "x-vercel-blob-access": "private",
        "x-add-random-suffix": "0",
        "x-allow-overwrite": "1",
        "x-content-type": content_type,
    }


def delete_request(pathname: str, token: str) -> tuple[str, dict[str, str], bytes]:
    import json

    if not pathname or ".." in pathname or pathname.startswith("/"):
        raise ValueError("blob path")
    return f"{API}/delete", {
        "authorization": f"Bearer {token}",
        "x-api-version": API_VERSION,
        "x-vercel-blob-store-id": store_id(token),
        "content-type": "application/json",
    }, json.dumps({"urls": [pathname]}).encode()


def blob_put(token, pathname: str, data: bytes, *, opener=None, content_type: str = "image/jpeg") -> None:
    import urllib.request

    if isinstance(token, R2):
        key = key_of(pathname, token)
        h = {"content-type": content_type}
        req = urllib.request.Request(presign(token, "PUT", key, headers=h), data=data, method="PUT", headers=h)
        with (opener or urllib.request.urlopen)(req, timeout=60) as r:
            r.read()
        return
    url, headers = put_request(pathname, token, content_type)
    req = urllib.request.Request(url, data=data, method="PUT", headers=headers)
    with (opener or urllib.request.urlopen)(req, timeout=60) as r:
        r.read()


def blob_delete(token, pathname: str, *, opener=None, vercel_token: str = "") -> None:
    import urllib.request

    if isinstance(token, R2):
        req = urllib.request.Request(presign(token, "DELETE", key_of(pathname, token)), method="DELETE")
        with (opener or urllib.request.urlopen)(req, timeout=30) as r:
            r.read()
        if vercel_token and (pathname[:8].lower() != "https://" or (urlsplit(pathname).hostname or "").endswith(".blob.vercel-storage.com")):  # the old copy from before R2 goes too (as the website does)
            import urllib.error

            # as the website: a copy left there would be read again (a miss in R2 still looks there), so any failure but a locked
            # store, nothing there or no Vercel token of that shape is raised and the caller keeps its row and tries again
            try:
                blob_delete(vercel_token, pathname, opener=opener)
            except urllib.error.HTTPError as e:
                if e.code not in (403, 404):
                    raise
            except ValueError:
                pass
        return

    url, headers, body = delete_request(pathname, token)
    req = urllib.request.Request(url, data=body, method="POST", headers=headers)
    with (opener or urllib.request.urlopen)(req, timeout=30) as r:
        r.read()
