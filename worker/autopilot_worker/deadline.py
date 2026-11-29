"""A hard wall-clock limit for one blocking network call."""

from __future__ import annotations

import threading


def within(fn, seconds: float):
    """fn() with a hard wall-clock limit (an HTTP call: Blob download, Neon HTTP SQL). The socket time-out only bounds each single read: 2026-11-29 the worker hung 30+ min
    inside one TLS handshake (a proxy that kept the connection open), so the whole job loop stopped. Past the limit this raises
    TimeoutError and leaves the stuck call behind in a daemon thread."""
    box: dict = {}

    def run():
        try:
            box["v"] = fn()
        except BaseException as e:  # noqa: BLE001  (handed back to the caller)
            box["e"] = e

    t = threading.Thread(target=run, daemon=True, name="deadline-call")
    t.start()
    t.join(seconds)
    if t.is_alive():
        raise TimeoutError(f"call took over {seconds:.0f} s")
    if "e" in box:
        raise box["e"]
    return box["v"]
