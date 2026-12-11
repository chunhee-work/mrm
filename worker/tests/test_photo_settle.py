"""2026-12-11 (web WUH1984 speed, Mac 2026-12-06 port): tools/batch/photos.py upload waits 10 s twice per check (two agreeing chkorder
reads). With SETTLE_POLL a quick read may end a wait at once, but ONLY when the whole plan is there in order; anything else waits as
before. A fake Merimen (chkorder answers) and a fake clock: no Chrome, no sleeping."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(monkeypatch, tmp_path, reads, poll="3"):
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
    calls = {"chk": 0, "up": []}

    def safe(script, *a, **k):
        calls["chk"] += 1
        return reads.pop(0) if reads else reads_last[0]
    reads_last = [reads[-1]]

    def run(script, *a, **k):
        calls["up"].append(a[3:5])
        return "uploaded"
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
