"""Case files on Cloudflare R2: presigned URLs (same signing as the website, web/src/lib/store/sigv4.ts)."""

import datetime as dt

import pytest

from autopilot_worker.blobstore import R2, blob_delete, blob_put, blob_request, key_of, presign, r2_from_env
from autopilot_worker.config import Config

ACC = "0123456789abcdef0123456789abcdef"
ENV = {"R2_ACCOUNT_ID": ACC, "R2_ACCESS_KEY_ID": "AKID", "R2_SECRET_ACCESS_KEY": "SECRET-x", "R2_BUCKET": "cases"}


def test_matches_the_aws_documentation_example():
    r = R2(account="x", key_id="AKIAIOSFODNN7EXAMPLE", bucket="examplebucket", secret="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY")
    url = presign(r, "GET", "test.txt", expires=86400, now=dt.datetime(2013, 5, 24, tzinfo=dt.timezone.utc), region="us-east-1",
                  host="examplebucket.s3.amazonaws.com")
    assert url.endswith("X-Amz-Signature=aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404")
    assert "wJalr" not in url


def test_env_needs_all_four():
    r = r2_from_env(ENV)
    assert r and r.host == f"cases.{ACC}.r2.cloudflarestorage.com"
    assert "SECRET" not in repr(r)
    assert r2_from_env({**ENV, "R2_BUCKET": ""}) is None
    assert r2_from_env({**ENV, "R2_ACCOUNT_ID": "nope"}) is None
    assert Config.from_env(ENV).store == r
    assert Config.from_env({"BLOB_READ_WRITE_TOKEN": "vercel_blob_rw_a_b"}).store == "vercel_blob_rw_a_b"


def test_reads_by_pathname_from_r2_also_for_old_vercel_urls():
    r = r2_from_env(ENV)
    url, headers = blob_request("https://abc.private.blob.vercel-storage.com/org1/c1/a%20b.pdf", r)
    assert headers == {} and url.startswith(f"https://{r.host}/org1/c1/a%20b.pdf?") and "SECRET" not in url
    url2, _ = blob_request(f"https://{r.host}/org1/c1/x.jpg", r)
    assert url2.startswith(f"https://{r.host}/org1/c1/x.jpg?")
    assert key_of("org1/p/1.jpg", r) == "org1/p/1.jpg"
    assert key_of("/org1/p/1.jpg", r) == "org1/p/1.jpg"  # as the website reads it
    for bad in ("https://evil.example/org1/a.pdf", f"https://{r.host}/org1/%E0%A4.pdf", "org1/../org2/a", "https://abc.private.blob.vercel-storage.com/org1/%2e%2e/x", ""):
        with pytest.raises(ValueError):
            key_of(bad, r)


class Resp:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return b""


def test_put_and_delete_are_signed_requests():
    r = r2_from_env(ENV)
    seen = []

    def op(req, timeout):
        seen.append((req.get_method(), req.full_url, dict(req.header_items())))
        return Resp()

    blob_put(r, "org1/c1/shots/a.jpg", b"jpg", opener=op)
    blob_delete(r, "org1/c1/shots/a.jpg", opener=op)
    assert seen[0][0] == "PUT" and "X-Amz-SignedHeaders=content-type%3Bhost" in seen[0][1]
    assert seen[0][2].get("Content-type") == "image/jpeg"
    assert seen[1][0] == "DELETE" and seen[1][1].startswith(f"https://{r.host}/org1/c1/shots/a.jpg?")


def test_a_windows_zip_name_with_a_backslash_is_read_escaped():
    r = r2_from_env(ENV)
    url, _ = blob_request(f"https://{r.host}/org1/c1/CAR1%5Ca.pdf", r)
    assert url.startswith(f"https://{r.host}/org1/c1/CAR1%5Ca.pdf?")


def test_host_case_does_not_matter():
    r = r2_from_env(ENV)
    url, _ = blob_request(f"HTTPS://{r.host.upper()}/org1/b/a.jpg", r)
    assert url.startswith(f"https://{r.host}/org1/b/a.jpg?")


def test_a_file_not_in_r2_yet_is_read_from_vercel(tmp_path):
    import io
    import urllib.error

    from autopilot_worker.blobstore import blob_requests, fetch_first

    r = r2_from_env(ENV)
    reqs = blob_requests("org1/c1/p/1.jpg", r, "vercel_blob_rw_store1_secret")
    assert len(reqs) == 2 and reqs[0][0].startswith(f"https://{r.host}/") and reqs[1][0].startswith("https://store1.private.blob.vercel-storage.com/")
    assert len(blob_requests(f"https://{r.host}/org1/a.jpg", r, "vercel_blob_rw_store1_secret")) == 1  # an R2 file is only in R2
    assert len(blob_requests("org1/a.jpg", r, "")) == 1

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    calls = []

    def op(req, timeout):
        calls.append(req.full_url)
        if req.full_url.startswith(f"https://{r.host}/"):
            raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, None)
        return Resp(b"jpg")

    target = str(tmp_path / "c" / "j" / "1-a.jpg")
    assert fetch_first(target, reqs, opener=op, sleep=lambda s: None) == target
    assert len(calls) == 2  # the 404 is not tried again


def test_delete_also_removes_the_old_vercel_copy_and_a_locked_store_is_fine():
    import urllib.error

    r = r2_from_env(ENV)
    seen = []

    def op(req, timeout):
        seen.append(req.full_url)
        if "vercel.com" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 403, "suspended", {}, None)
        return Resp()

    blob_delete(r, "org1/c1/shots/a.jpg", opener=op, vercel_token="vercel_blob_rw_store1_secret")
    assert seen[0].startswith(f"https://{r.host}/") and "vercel.com/api/blob/delete" in seen[1]


def test_a_vercel_fault_on_the_old_copy_fails_the_delete():
    import urllib.error

    r = r2_from_env(ENV)

    def op(req, timeout):
        if "vercel.com" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 502, "bad gateway", {}, None)
        return Resp()

    with pytest.raises(urllib.error.HTTPError):  # as the website: kept and tried again, or a read would bring it back
        blob_delete(r, "org1/c1/shots/a.jpg", opener=op, vercel_token="vercel_blob_rw_store1_secret")


def test_a_semicolon_in_the_name_stays_in_the_key_as_on_the_website():
    r = r2_from_env(ENV)
    assert key_of("https://abc.private.blob.vercel-storage.com/org1/c1/IMG;1.jpg", r) == "org1/c1/IMG;1.jpg"


def test_plain_http_and_broken_escapes_are_refused_as_on_the_website():
    r = r2_from_env(ENV)
    for bad in ("http://abc.private.blob.vercel-storage.com/org1/a.jpg", f"https://{r.host}/org1/a%zz.pdf"):
        with pytest.raises(ValueError):
            key_of(bad, r)
