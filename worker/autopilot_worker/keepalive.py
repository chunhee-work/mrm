"""Click "Continue Session" while a job runs (NCH5773 2026-11-29).

Merimen's pages carry an inactivity timer that counts only real mouse and key input. The worker drives pages from code, so the
timer counts a busy session as idle and logs it out about 30 minutes after each login: the re-login log showed one re-login every
~30 minutes all day, two of them in the middle of one Phase B run (05:45 and 06:17 UTC). The housekeeping pass clicks
"Continue Session" only between jobs, and with one slot a job blocks that pass for its whole length. This thread (always
started, every slot count, with or without the doorbell, busy orgs too: review r26/r27) clicks it
every EVERY seconds on every Chrome the housekeeping pass has kept alive, whether a job is running or not.
"""
from __future__ import annotations

import threading
from typing import Callable

EVERY = 60.0  # the warning shows for a few minutes before the logout: once a minute never misses it


class KeepAlive:
    def __init__(self, keep: Callable[[int], None], every: float = EVERY) -> None:
        self._keep = keep
        self._every = every
        self._ports: set[int] = set()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def add(self, port: int) -> None:
        """A Chrome the housekeeping pass found logged in: keep its session alive from now on."""
        with self._lock:
            self._ports.add(int(port))

    def discard(self, port: int) -> None:
        """A Chrome that is gone or logged out: the next full pass adds it again if it is logged in."""
        with self._lock:
            self._ports.discard(int(port))

    def ports(self) -> list[int]:
        with self._lock:
            return sorted(self._ports)

    def run_once(self) -> None:
        for port in self.ports():
            try:
                self._keep(port)
            except Exception:  # noqa: BLE001  (one slow or broken Chrome never stops the others or the thread)
                pass

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="keepalive", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self._every):
            self.run_once()
