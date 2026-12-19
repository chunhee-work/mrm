"""A Blob download survives a passing network blip (2026-11-29: one URLError failed a whole Phase A of 54 files)."""

import io
import os
import urllib.error

import pytest

from autopilot_worker.blobstore import fetch_private


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener_failing(times, calls):
    def op(req, timeout):
        calls.append(timeout)
        if len(calls) <= times:
            raise urllib.error.URLError("timed out")
        return Resp(b"%PDF data")
    return op


def test_a_blip_is_tried_again(tmp_path):
    calls, slept = [], []
    target = str(tmp_path / "c" / "j" / "f1-a.pdf")
    got = fetch_private(target, "https://x", {}, opener=opener_failing(2, calls), sleep=slept.append)
    assert got == target and open(target, "rb").read() == b"%PDF data"
    assert len(calls) == 3 and slept == [3, 10] and not os.path.exists(target + ".part")
    assert oct(os.stat(target).st_mode & 0o777) == "0o600"


def test_three_failures_raise(tmp_path):
    calls = []
    with pytest.raises(urllib.error.URLError):
        fetch_private(str(tmp_path / "c" / "j" / "f1-a.pdf"), "https://x", {}, opener=opener_failing(9, calls), sleep=lambda s: None)
    assert len(calls) == 3


def test_a_file_a_former_try_got_is_reused(tmp_path):
    target = tmp_path / "c" / "j" / "f1-a.pdf"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"done")
    calls = []
    assert fetch_private(str(target), "https://x", {}, opener=opener_failing(0, calls)) == str(target)
    assert calls == []


def test_a_hung_read_is_cut_off_and_tried_again(tmp_path):
    import threading
    hold = threading.Event()
    calls, slept = [], []

    def op(req, timeout):
        calls.append(timeout)
        if len(calls) == 1:
            hold.wait(5)  # a TLS handshake that never finishes
        return Resp(b"%PDF data")

    target = str(tmp_path / "c" / "j" / "f1-a.pdf")
    assert fetch_private(target, "https://x", {}, opener=op, sleep=slept.append, deadline=0.2) == target
    hold.set()
    assert len(calls) == 2 and slept == [3] and open(target, "rb").read() == b"%PDF data"


def test_within_cuts_off_a_hung_call_and_passes_results_and_errors():
    import threading
    from autopilot_worker.deadline import within
    hold = threading.Event()
    with pytest.raises(TimeoutError):
        within(lambda: hold.wait(5), 0.2)
    hold.set()
    assert within(lambda: 7, 1) == 7
    with pytest.raises(ValueError):
        within(lambda: (_ for _ in ()).throw(ValueError("x")), 1)


def test_review_r27_a_body_cut_off_part_way_is_tried_again(tmp_path):
    """review r27/r28: IncompleteRead (an HTTPException, not an OSError) is a passing blip like the others."""
    import http.client
    calls, slept = [], []

    class Cut(Resp):
        def read(self, *a):
            raise http.client.IncompleteRead(b"x")

    def op(req, timeout):
        calls.append(timeout)
        return Cut(b"") if len(calls) <= 2 else Resp(b"%PDF data")

    target = str(tmp_path / "c" / "j" / "f1-a.pdf")
    assert fetch_private(target, "https://x", {}, opener=op, sleep=slept.append) == target
    assert open(target, "rb").read() == b"%PDF data" and slept == [3, 10]
