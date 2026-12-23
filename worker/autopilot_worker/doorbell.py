"""The doorbell (plan #273, owner 2026-12-08): the worker asks Cloudflare R2 whether there is work, and touches Neon only when there is.

Before this the worker asked Neon something every POLL_SECONDS (heartbeat, sessions, follow-ups, claim), so Neon's free compute never
went to sleep and its CU-hours ran out. Now (WORKER_DOORBELL=on, R2 set up):

* The website writes the object `doorbell/ring` whenever it gives the worker work (an upload, 完成, Retry, a stop fixed, a Merimen
  login saved, a Chrome asked for). The worker does one HEAD on it every poll: a changed ETag = the bell rang.
* A FULL pass (today's housekeeping + claim, touches Neon) runs when the bell rang, a job runs, less than GRACE s ago something
  happened, a queued job still waits (EXTEND, up to MAX_EXTEND after the last activity), work that was put back for later comes due
  (that counts as something that happened), or every IDLE_FULL s as a safety net.
* Work that nobody could take by then (its firm is logged out, its Chrome does not answer) is not forgotten: after each of the WAITING gaps the
  worker looks again and, while it still waits, tries for GRACE s: Chrome start, login and claim fit in that. Neon sleeps in between.
* A QUIET pass touches no Neon: only the HEAD, the R2 heartbeat and (their own thread) the Chrome keepalive.
* The heartbeat is also written to R2 (`heartbeat/<worker id>.json`); the website takes the fresher of R2 and Neon, so Neon may sleep
  and the admin pages still say online.
* Any R2 error = fail open: a full pass, exactly as before.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

from .blobstore import R2, presign

BELL_KEY = "doorbell/ring"
BEAT_PREFIX = "heartbeat/"
GRACE = 180.0  # s of full passes after a ring / a job / the start. Must stay far above the website's ring throttle (doorbell-ring.ts EVERY_MS, 3 s): a ring it skipped is caught by this
EXTEND = 120.0  # s a full mode lasts past the grace while a queued job waits (checked once per EXTEND)
MAX_EXTEND = 1800.0  # s after the last activity: no more extending (a job that waits for days must not hold Neon awake)
WAITING = (1800.0, 3600.0, 7200.0)  # s without a pass between two looks at work that waits longer than that; the last one repeats
IDLE_FULL = 1800.0  # s between two safety-net full passes with nothing ringing
BEAT_EVERY = 20.0  # s between two heartbeat files (the website calls a worker gone after 90 s)
TIMEOUT = 4.0
HEALTH_EVERY = 60.0  # s between two local looks at the Chromes in a quiet pass (no Neon)
HEALTH_WAKE_MIN = 600.0  # s between two wake-ups the Chrome look may ask for (a login that cannot be fixed must not hold Neon awake)


def _call(r2: R2, method: str, key: str, data: bytes | None = None, *, opener=None, timeout: float = TIMEOUT):
    """One presigned R2 call -> (status, headers); a 404 is (404, {}), any other failure is raised."""
    req = urllib.request.Request(presign(r2, method, key, expires=120), data=data, method=method)
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return 404, {}
        raise


def ring(r2: R2) -> None:
    """The website's own ring (web/src/lib/doorbell-ring.ts): a new body is a new ETag. For a command that wrote work into the database itself."""
    _call(r2, "PUT", BELL_KEY, f"{time.time_ns()}".encode())


class Gate:
    """Decides, once per poll, between a full and a quiet pass. Not thread safe: the main loop only."""

    def __init__(self, r2: R2, *, next_work=None, health=None, clock=time.monotonic, opener=None, grace=GRACE, extend=EXTEND, max_extend=MAX_EXTEND,
                 idle_full=IDLE_FULL):
        # next_work() -> (seconds until the earliest work a worker can take: 0 = now, a stale lease counts as 0; seconds until the earliest one that
        # comes due later than EXTEND); None = no such work (one Neon query)
        # health() -> True when a Chrome the last full pass kept is logged out or gone (local look, no Neon)
        self.r2, self.next_work, self.health, self.clock, self.opener = r2, next_work, health, clock, opener
        self.health_at = 0.0
        self.health_wake = -1e9
        self.wake_at = 0.0
        self.settled = False  # the last look found nothing to take before wake_at: no more looks until then, or until something happens
        self.again_at = 0.0  # past MAX_EXTEND: when to look again at work that still waits
        self.waited = 0  # looks past MAX_EXTEND since something happened
        self.grace, self.extend, self.max_extend, self.idle_full = grace, extend, max_extend, idle_full
        self.etag: str | None = None  # None = never looked (the first look only remembers it, but the start itself is activity)
        self.looked = False
        t = clock()
        self.activity = t  # the start counts: the first pass is a full one
        self.last_full = t
        self.extended_until = 0.0
        self.checked_at = 0.0
        self.quiet = False
        self.rings = 0
        self.swept = False  # this full pass is only the safety-net sweep (nothing rang, nothing runs)

    def rung(self) -> bool:
        """True when the bell changed since the last look; an R2 error counts as rung (fail open)."""
        try:
            status, h = _call(self.r2, "HEAD", BELL_KEY, opener=self.opener)
        except Exception as e:  # noqa: BLE001
            self._miss("doorbell", e)
            return True
        tag = h.get("etag") if status != 404 else None
        first = not self.looked
        self.looked = True
        changed = tag != self.etag
        self.etag = tag
        # the very first look has nothing to compare with: a bell rung before the start is answered by the start's full pass
        return changed and not first

    def mode(self, busy: bool = False) -> str:
        """'full' or 'quiet' for this poll. busy = a job runs in this process."""
        now = self.clock()
        if self.rung():
            self.rings += 1
            self._touch(now)
        if busy:
            self._touch(now)
        sweep = now - self.last_full >= self.idle_full
        full = now - self.activity < self.grace or sweep or now < self.extended_until
        if self.wake_at and now >= self.wake_at:  # work put back for later came due: a login may be needed first, so it gets the whole grace
            self._touch(now)
            full = True
        if sweep and self.settled:  # work that nobody rang for (the website could not ring): one pass may not be enough for it, so it is looked for after the sweep
            self.settled, self.again_at = False, now + self.extend
        if not full and not self.settled and self.next_work:
            if now - self.activity < self.max_extend:
                full = now - self.checked_at >= self.extend and self._look(now, self.extend)
            elif now >= self.again_at:
                self.waited += 1
                full = self._look(now, self.grace)
        if not full and self.health and now - self.health_at >= HEALTH_EVERY:
            self.health_at = now
            try:
                if self.health() and now - self.health_wake >= HEALTH_WAKE_MIN:
                    self.health_wake = now  # a session fell out while idle: the full pass logs it in again, as before
                    self._touch(now)
                    full = True
            except Exception as e:  # noqa: BLE001
                self._miss("chrome look", e)
        self.swept = full and now - self.activity >= self.grace and now >= self.extended_until
        if full:
            self.last_full = now
        self.quiet = not full
        return "quiet" if self.quiet else "full"

    def _look(self, now: float, stay: float) -> bool:
        """One look (one Neon query) at the work that waits. True = full passes: for `stay` s when a worker can take something now, or once when
        the look failed."""
        self.checked_at, self.again_at = now, now + WAITING[0]
        try:
            soonest, later = self.next_work()
        except Exception as e:  # noqa: BLE001  (not known: stay awake one more round, as before)
            self._miss("queued look", e)
            return True
        # noted beside work that waits now: when that one cannot be taken, the later one still wakes the worker
        self.wake_at = now + later if later is not None else 0.0
        if soonest is None or soonest > self.extend:
            self.settled, self.waited = True, 0  # quiet until wake_at, or for good
            return False
        self.extended_until = now + stay
        self.again_at = self.extended_until + WAITING[min(self.waited, len(WAITING) - 1)]
        return True

    def _touch(self, now: float) -> None:
        """Something happened (a ring, a job, a wake): the waiting-work look starts over."""
        self.activity = now
        self.wake_at = self.checked_at = self.again_at = 0.0
        self.settled, self.waited = False, 0

    def activity_now(self) -> None:
        """A job was claimed or ended, or a login worked (its firm's cases can be taken now): stay in full mode for the grace."""
        self._touch(self.clock())

    _last_miss = -1e9

    def _miss(self, what: str, e: Exception) -> None:
        t = time.monotonic()
        if t - Gate._last_miss >= 60:
            Gate._last_miss = t
            print(f"{what} failed (full pass instead): {type(e).__name__}: {str(e)[:160]}", file=sys.stderr, flush=True)


# ---- the one gate of this process, set by __main__ (None = doorbell off: nothing here changes any behaviour) ----
GATE: Gate | None = None
_beat = {"t": -1e9, "host": None, "miss": -1e9}
_lock = threading.Lock()


def is_quiet() -> bool:
    """True while the main loop runs quiet passes: threads that ask Neon on their own (alerts) wait for the next full pass."""
    g = GATE
    return bool(g and g.quiet)


def logged_in() -> None:
    """A Merimen login worked (main thread): the next passes are full, so the firm is seen connected and its waiting case is taken. Without this
    the pass that logged in could be the last full one of the night, and the case waited for the next ring."""
    if GATE is not None:
        GATE.activity_now()


def beat(worker_id: str, model: str, chrome_ok: bool, *, now=time.monotonic, opener=None) -> None:
    """The heartbeat file in R2, at most every BEAT_EVERY s. Never raises (a missed file only means the Neon row is the proof)."""
    g = GATE
    if g is None:
        return
    with _lock:
        if now() - _beat["t"] < BEAT_EVERY:
            return
        _beat["t"] = now()
        body = {"id": worker_id, "photo_model": model if os.environ.get("PHOTO_WORKER", "") == "on" else "", "chrome_ok": bool(chrome_ok),
                "host_stats": _beat["host"]}
    try:
        _call(g.r2, "PUT", f"{BEAT_PREFIX}{worker_id}.json", json.dumps(body).encode(), opener=opener or g.opener)
    except Exception as e:  # noqa: BLE001
        if now() - _beat["miss"] >= 60:
            _beat["miss"] = now()
            print(f"heartbeat file failed: {type(e).__name__}: {str(e)[:160]}", file=sys.stderr, flush=True)


def host(stats_json: str) -> None:
    """The latest host numbers ride along in the next heartbeat file."""
    try:
        v = json.loads(stats_json)
    except ValueError:
        return
    with _lock:
        _beat["host"] = v
        _beat["t"] = -1e9  # the next beat is written at once: the page shows fresh numbers


def start(cfg, repo, health=None) -> Gate | None:
    """WORKER_DOORBELL=on and R2 set up -> the gate, else None (today's loop)."""
    global GATE
    if (os.environ.get("WORKER_DOORBELL", "").strip().lower() not in ("on", "1", "true")) or not isinstance(cfg.r2, R2):
        GATE = None
        return None
    idle = float(os.environ.get("WORKER_IDLE_FULL_SECONDS") or IDLE_FULL)
    nw = getattr(repo, "next_work", None)
    GATE = Gate(cfg.r2, next_work=(lambda: nw(cfg.lease_seconds)) if nw else None, health=health, idle_full=max(60.0, idle))
    print(f"worker doorbell on: Neon is asked only when the bell rings, a job runs, work waits, or every {int(GATE.idle_full)} s", flush=True)
    return GATE
