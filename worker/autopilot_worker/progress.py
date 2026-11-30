"""When each running job last showed a sign of life on this worker (owner brief 2026-11-30 step 6: "stuck-job alert after 15 min").

The lease is renewed every few seconds while the process lives, so the jobs table cannot tell a working job from a hung one. A job
counts as alive when a batch script it started printed a line, an agent run started or ended, or the job itself started. alerts.py
mails once for a job that has shown nothing for STUCK_MIN minutes. In this process only: a crash ends the jobs too (lease reclaim)."""

from __future__ import annotations

import threading
import time

_LOCK = threading.Lock()
_JOBS: dict[int, dict] = {}  # job id -> {"org_id", "plate", "step", "last"}
_here = threading.local()   # the job this thread runs


def start(job_id: int, *, org_id: str = "", plate: str = "", step: str = "", clock=time.monotonic) -> None:
    with _LOCK:
        _JOBS[job_id] = {"org_id": org_id, "plate": plate, "step": step, "last": clock()}
    _here.job = job_id


def end(job_id: int) -> None:
    with _LOCK:
        _JOBS.pop(job_id, None)
    if getattr(_here, "job", None) == job_id:
        _here.job = None


def current() -> int | None:
    return getattr(_here, "job", None)


def tick(job_id: int | None = None, *, clock=time.monotonic) -> None:
    j = job_id if job_id is not None else current()
    if j is None:
        return
    with _LOCK:
        if j in _JOBS:
            _JOBS[j]["last"] = clock()


def quiet(seconds: float, *, clock=time.monotonic) -> list[dict]:
    """Running jobs that showed nothing for `seconds`."""
    now = clock()
    with _LOCK:
        return [{"id": k, **v} for k, v in _JOBS.items() if now - v["last"] >= seconds]


def clear() -> None:
    with _LOCK:
        _JOBS.clear()
    _here.job = None
