"""2026-12-11 (web WUH1984 speed, Mac 2026-12-06 port): tools/batch/photos.py upload waits 10 s twice per check (two agreeing chkorder
reads). With SETTLE_POLL a quick read may end a wait at once, but ONLY when the whole plan is there in order; anything else waits as
before. A fake Merimen (chkorder answers) and a fake clock: no Chrome, no sleeping."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(monkeypatch, tmp_path, reads, poll="3", outs=None):
    monkeypatch.setenv("SETTLE_POLL", poll)
    monkeypatch.syspath_prepend(str(ROOT / "tools" / "batch"))
    spec = importlib.util.spec_from_file_location("photos_settle_test", ROOT / "tools" / "batch" / "photos.py")
    ph = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ph)
    clock = {"t": 0.0, "slept": 0.0}
    monkeypatch.setattr(ph.time, "time", lambda: clock["t"])

    def sleep(s):
        clock["t"] += s
        clock["slept"] += s
    monkeypatch.setattr(ph.time, "sleep", sleep)
    calls = {"chk": 0, "up": [], "win": []}

    def safe(script, *a, **k):
        calls["chk"] += 1
        return reads.pop(0) if reads else reads_last[0]
    reads_last = [reads[-1]]

    def run(script, *a, **k):
        calls["up"].append(a[3:5])
        calls["win"].append(a[5:])
        return outs.pop(0) if outs else "uploaded\ndocs now 5"
    monkeypatch.setattr(ph, "safe", safe)
    monkeypatch.setattr(ph, "run", run)
    monkeypatch.setattr(ph, "wait_login", lambda *a, **k: None)
    monkeypatch.setattr(ph, "close_tabs_if_alone", lambda *a, **k: None)
    monkeypatch.setattr(ph, "par", lambda f, xs: [f(x) for x in xs])
    monkeypatch.setattr(ph, "H", str(tmp_path))
    (tmp_path / "photoplan.json").write_text(json.dumps({"ABC1": [[f"/x/{i}.jpg", "", f"Part {i}"] for i in range(5)]}))
    b = tmp_path / "b"
    b.mkdir()
    (b / "ids.txt").write_text("ABC1 111 222\n")
    return ph, str(b), clock, calls


FULL = "ABC1 photos 5 plan 5 mismatch 0"
EMPTY = "ABC1 photos 0 plan 5 mismatch 5"


def test_the_whole_plan_in_order_ends_the_waits_early(monkeypatch, tmp_path, capsys):
    # first read 0, two agreeing 0 reads (the plain rule for a 0), upload, then every read shows the whole plan
    ph, b, clock, calls = _load(monkeypatch, tmp_path, [EMPTY, EMPTY, EMPTY, FULL])
    ph.upload(b, ["ABC1"])
    assert calls["up"] == [("0", "999")]
    assert "photos 5 plan 5 mismatch 0" in capsys.readouterr().out
    assert clock["slept"] <= 20 + 3 + 0.01  # 0-reads: 2 x 10 s (unchanged); after the upload: one quick 3 s read, no final re-read


def test_switched_off_waits_as_before(monkeypatch, tmp_path):
    ph, b, clock, calls = _load(monkeypatch, tmp_path, [EMPTY, EMPTY, EMPTY, FULL], poll="0")
    ph.upload(b, ["ABC1"])
    assert clock["slept"] >= 20 + 20 + 20  # 0-reads, after the upload, the final check: two 10 s reads each


def test_a_short_list_is_never_taken_early(monkeypatch, tmp_path, capsys):
    short = "ABC1 photos 4 plan 5 mismatch 1\nABC1 MISSING 3"
    ph, b, clock, calls = _load(monkeypatch, tmp_path, [EMPTY, EMPTY, EMPTY, short])
    ph.upload(b, ["ABC1"])
    # the short list still needs two agreeing reads 10 s apart; the dropped photo is re-sent once, then the list is read again
    assert ("3", "4") in calls["up"]
    assert clock["slept"] >= 20 + 20 + 20


def _plan(tmp_path, n):
    (tmp_path / "photoplan.json").write_text(json.dumps({"ABC1": [[f"/x/{i}.jpg", "", f"Part {i}"] for i in range(n)]}))


def test_b18_a_long_plan_goes_up_in_windows_of_30(monkeypatch, tmp_path):
    # Mac b18 2026-12-15: 10 cases each sending its whole plan in one window stalled. 2026-12-22: still windows of 30, one after the other,
    # but in ONE uploadphotos.mjs run (its last argument), no longer one run per 30 photos
    e70, f70 = "ABC1 photos 0 plan 70 mismatch 70", "ABC1 photos 70 plan 70 mismatch 0"
    ph, b, clock, calls = _load(monkeypatch, tmp_path, [e70, e70, e70, f70])
    _plan(tmp_path, 70)
    ph.upload(b, ["ABC1"])
    assert calls["up"] == [("0", "999")] and calls["win"] == [("30",)]


def test_b18_upload_chunk_0_is_one_window_as_before(monkeypatch, tmp_path):
    monkeypatch.setenv("UPLOAD_CHUNK", "0")
    e70, f70 = "ABC1 photos 0 plan 70 mismatch 70", "ABC1 photos 70 plan 70 mismatch 0"
    ph, b, clock, calls = _load(monkeypatch, tmp_path, [e70, e70, e70, f70])
    _plan(tmp_path, 70)
    ph.upload(b, ["ABC1"])
    assert calls["up"] == [("0", "999")]


# ---- review r12: which cut chunk may be uploaded again from 0 (a duplicate photo in Merimen otherwise, DCD4004) ----
def test_r12_a_first_chunk_that_sent_nothing_is_resumed_from_0(monkeypatch, tmp_path):
    ph, b, clock, calls = _load(monkeypatch, tmp_path, [EMPTY, EMPTY, EMPTY, EMPTY, EMPTY, FULL],
                                outs=["ABORT batch (nothing sent)\ndocs now 0"])
    ph.upload(b, ["ABC1"])
    assert calls["up"] == [("0", "999"), ("0", "999")]


def test_r12_a_first_chunk_that_crashed_after_start_upload_is_never_sent_again_from_0(monkeypatch, tmp_path, capsys):
    for n, cut in enumerate(("ABORT batch (crashed)", "ABORT batch (upload state not read)\ndocs now 0", "ABORT batch (form short)\ndocs now 0")):
        (tmp_path / str(n)).mkdir()
        ph, b, clock, calls = _load(monkeypatch, tmp_path / str(n), [EMPTY, EMPTY, EMPTY, EMPTY, EMPTY, EMPTY], outs=[cut])
        ph.upload(b, ["ABC1"])
        assert calls["up"] == [("0", "999")], cut
        assert "NOT re-sent" in capsys.readouterr().out


def test_r12_a_chunk_with_no_closing_line_is_a_cut_upload_not_a_done_one(monkeypatch, tmp_path):
    # a crash before the script's handler (or a kill) prints no ABORT: without "docs now" nothing is ever sent after it
    e70 = "ABC1 photos 0 plan 70 mismatch 70"
    ph, b, clock, calls = _load(monkeypatch, tmp_path, [e70] * 8, outs=["Error: connect ECONNREFUSED"])
    _plan(tmp_path, 70)
    ph.upload(b, ["ABC1"])
    assert calls["up"] == [("0", "999")]
