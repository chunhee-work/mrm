"""2026-12-11 (Mac 2026-12-06 two lanes, ported: web WUH1984 Phase A 215 s one step after the other). phase_a.run_lanes with fake
steps: the order rules hold, every line comes out whole with no lane tag under the worker (mac_run's checks anchor on "^PLATE: ..."),
and a logout (exit 75) or a crash in one lane ends the run with that code after the other lane finished."""
import importlib.util
import io
import os
import sys
import threading
import time

import pytest

TB = os.path.join(os.path.dirname(__file__), "..", "..", "tools", "batch")


@pytest.fixture()
def pa(monkeypatch):
    monkeypatch.setenv("MRM_WORKER", "1")
    monkeypatch.setenv("MRM_ACCOUNT", "TC0607")
    monkeypatch.syspath_prepend(TB)
    spec = importlib.util.spec_from_file_location("phase_a_lanes", os.path.join(TB, "phase_a.py"))
    try:
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as e:  # noqa: BLE001  (needs the scripts' own imports)
        if os.environ.get("CI"):  # review r12: in CI a broken phase_a.py fails, never a silent skip
            raise
        pytest.skip(f"phase_a.py does not import here: {e}")
    return mod


def _steps(pa, log, fail=None, delay=None):
    lock = threading.Lock()

    def mk(name):
        @pa.step(name)
        def f():
            time.sleep((delay or {}).get(name, 0.01))
            with lock:
                log.append(name)
            print(f"TST1234: line of {name} that is long enough to be cut if two lanes wrote at once " * 3)
            if fail and fail[0] == name:
                raise fail[1]
        return f
    return [mk(n) for n in ("5 Adjuster Report", "6 rates + betterment", "9 naming page", "12 Step 2 head start", "hs",
                             "7 narratives", "8 DOC upload", "10 photo upload", "11 car-model report")]


def _run(pa, monkeypatch, *steps):
    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    code = None
    try:
        pa.run_lanes(*steps)
    except SystemExit as e:
        code = e.code
    monkeypatch.setattr(sys, "stdout", sys.__stdout__)
    return code, buf.getvalue()


def test_order_rules_and_whole_untagged_lines(pa, monkeypatch):
    log = []
    # lane 2's naming page is slow: the catalogue (12) must still wait for it, and for the rates (6)
    code, out = _run(pa, monkeypatch, *_steps(pa, log, delay={"9 naming page": 0.3}))
    assert code is None
    i = log.index
    assert i("6 rates + betterment") < i("12 Step 2 head start") and i("9 naming page") < i("12 Step 2 head start")
    assert i("12 Step 2 head start") < i("hs") < i("7 narratives") and i("5 Adjuster Report") < i("6 rates + betterment")
    assert i("8 DOC upload") < i("10 photo upload") < i("11 car-model report")
    assert set(log) == {"5 Adjuster Report", "6 rates + betterment", "9 naming page", "12 Step 2 head start", "hs", "7 narratives",
                        "8 DOC upload", "10 photo upload", "11 car-model report"}
    for line in out.splitlines():
        assert not line.startswith(("L1| ", "L2| "))  # worker: no lane tag
        if "line of" in line:
            assert line.startswith("TST1234: line of ") and line.count("TST1234") == 3  # never two lanes inside one line
    assert "== 7 narratives" in out and pa.T["lane 1"] >= 0 and pa.T["lane 2"] >= 0


def test_a_logout_in_one_lane_ends_the_run_with_75_after_the_other_lane(pa, monkeypatch):
    log = []
    code, out = _run(pa, monkeypatch, *_steps(pa, log, fail=("8 DOC upload", SystemExit(75))))
    assert code == 75 and "LANE L2 STOPPED in step '8 DOC upload' (exit 75)" in out
    assert "7 narratives" in log  # lane 1 finished its steps
    assert "10 photo upload" not in log


def test_a_failed_naming_page_skips_the_catalogue_and_ends_non_zero(pa, monkeypatch):
    log = []
    code, out = _run(pa, monkeypatch, *_steps(pa, log, fail=("9 naming page", RuntimeError("boom"))))
    assert code == 1 and "LANE L2 FAILED in step '9 naming page'" in out
    assert "12 Step 2 head start" not in log and "hs" not in log and "head start skipped" in out
    assert "7 narratives" in log  # lane 1 still finished the report pages
