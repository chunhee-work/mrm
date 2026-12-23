"""One pass: heartbeat, Chrome session the user asked for, follow-up jobs, one claimed job."""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import traceback
from dataclasses import replace

from . import case_guard, login_seen, progress
from . import relogin as _relogin_mod
from .cdp_client import page_block
from .chrome import chrome_argv, chrome_running, clear_login_notice, login_notice, next_status, profile_dir
from .config import Config, account_for  # noqa: F401  (kept for callers that import it from here)
from .db import DbError
from .jobs import WORKER_ERROR, max_tries
from .login_page import RESULT_BAD, RESULT_LOCKED, RESULT_OTP
from .pipeline import Driver, Outcome, followup_steps, handle_job
from .screens import CODE_TO_STEP, Screenshotter, cleanup, milestones_after
from . import host_stats
from .store import LOST_EVENT, LOST_WINDOW, PLATE_BUSY, PgRepo


class LeaseKeeper:
    """Renews a running job's lease, so a long job is not taken over while it still runs, and keeps the worker's heartbeat fresh:
    the website calls the worker gone after 90 s without one and would then name the photos with Claude while the photo model
    still runs (one main thread: tick's own heartbeat waits for the job)."""

    def __init__(self, repo: PgRepo, job_id: int, worker_id: str, lease_seconds: int, model: str | None = None,
                 step: str = "", warn_after: float | None = None, every: float | None = None):
        self.repo, self.job_id, self.worker_id, self.model = repo, job_id, worker_id, model
        self.every = every if every is not None else min(30.0, max(5.0, lease_seconds / 3))
        # egm r24: the late-job line comes from this thread too, so it shows at every slot count (the one-job loop has no pool)
        # and also while the main loop is stuck (the pool's own line is printed only by the main loop)
        self.step, self.warn_after, self._t0 = step, warn_after, time.monotonic()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        if self.model is not None:  # one beat at once: the tick's own heartbeat may already be a while ago
            self._beat()
        while not self._stop.wait(self.every):
            if self.warn_after is not None and time.monotonic() - self._t0 > self.warn_after:
                print(f"job {self.job_id} {self.step} still running after {int(self.warn_after)} s (lease thread)", file=sys.stderr, flush=True)
                self.warn_after = None  # once per run
            try:
                self.repo.touch_job(self.job_id, self.worker_id)
            except Exception as e:  # one missed renewal is fine; the lease is three times longer
                self._miss("lease renewal", e)
            if self.model is not None:
                self._beat()

    def _beat(self) -> None:
        try:
            self.repo.heartbeat(self.worker_id, self.model, chrome_ok=True)  # same values as tick's own heartbeat
            host_stats.report(self.repo, self.worker_id)
        except Exception as e:  # one missed heartbeat is fine: three fit in the website's 90 s
            self._miss("heartbeat", e)

    def _miss(self, what: str, e: Exception) -> None:
        # 2026-11-30 NCH5773: lease and heartbeat stopped for 50 min with no trace; say why, at most once a minute
        now = time.monotonic()
        if now - getattr(self, "_last_miss", -1e9) >= 60:
            self._last_miss = now
            print(f"job {self.job_id}: {what} failed: {type(e).__name__}: {str(e)[:200]}", file=sys.stderr, flush=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        return False


_last_cleanup = [0.0]

# org -> {"until", "n", "reason", "streak", "since", "mailed"}: a login check that was put back without a try (nothing was typed) is not asked
# for again at once. Kept in this process only; the wait doubles from 2 s and is never longer than a minute.
_verify_wait: dict[str, dict] = {}
VERIFY_WAIT_MAX = 60
CHECK_MAIL_AFTER = 600.0  # s a check has been put back for reasons on our side only (alerts.CHECK_WAITS): one mail to the operator


# Which part of tick() was running, for the one log line when a tick fails (2026-11-27: the box only logged "tick DbError").
class _Step(threading.local):
    """Per thread: with WORKER_SLOTS > 1 each job thread logs its own place, the main thread its own."""

    def __init__(self):
        self.name = "start"
        self.since = time.monotonic()

    def __getitem__(self, key):
        return getattr(self, key)

    def __setitem__(self, key, value):
        setattr(self, key, value)


STEP = _Step()

# FORCE_RELOGIN, ORG_PUTBACKS, RELOGIN_OK are read and changed by the main thread (sync_sessions) and,
# with WORKER_SLOTS > 1, by job threads (check_session_after). Each read-change-write of them holds this lock; no Chrome look, login or database call is ever made while holding it (plan #150).
SESSION_LOCK = threading.RLock()
# org -> when the main thread first wanted to re-login it while a job of that org still ran in this process. The re-login waits for
# those jobs (a step cut off half way by a new login is worse than a short wait), at most RELOGIN_BUSY_WAIT seconds.
# Owner 2026-12-01 10:47 MYT: after a kick, log in again at once. A logged-out script ends by itself (exit 75, put back), so the
# default is no wait; RELOGIN_BUSY_WAIT=<seconds> brings a wait back on a host that needs one.
_busy_since: dict[str, float] = {}
RELOGIN_BUSY_WAIT = float(os.environ.get("RELOGIN_BUSY_WAIT") or 0)


SLOW_STEP_S = 15.0  # a main-loop step (not a job) slower than this prints one line with the clock time (owner 2026-12-02: Mac speed)


def _at(name: str, *, clock=time.monotonic) -> None:
    t = clock()
    took = t - getattr(STEP, "since", t)
    if took > SLOW_STEP_S and STEP["name"] not in ("job", "start"):
        # worker.log has no times of its own: the wall clock says when a queued case waited on login, cleanup or sync
        print(f"{time.strftime('%H:%M:%S')} slow step {STEP['name']} {took:.0f} s", file=sys.stderr, flush=True)
    STEP["name"] = name
    STEP.since = t


_QUOTED_SINGLE = re.compile(r"'[^']*'")
_QUOTED_DOUBLE = re.compile(r'"([^"]*)"')
_SECRETISH = re.compile(r"(postgres(?:ql)?://\S+|https?://\S+|\b[A-Za-z0-9_\-]{24,}\b)")


def _scrub(message: str) -> str:
    """Postgres can quote a value it was given ('invalid input syntax for type uuid: "abc"'). Keep names of tables and
    constraints, drop anything that could be a parameter, a link or a token."""
    m = _QUOTED_SINGLE.sub("'…'", message)
    m = _QUOTED_DOUBLE.sub(lambda q: q.group(0) if re.fullmatch(r"[a-z_][a-z0-9_.]*", q.group(1)) else '"…"', m)
    m = _SECRETISH.sub("…", m)
    return " ".join(m.split())[:200]


def tick_error_line(e: BaseException, step: str | None = None) -> str:
    """`tick DbError step=heartbeat code=08006 msg=...`. Only the error's own short message and SQLSTATE, never SQL
    parameters, connection strings or tokens. Other errors keep the old one-word form plus the step."""
    where = f" step={step or STEP['name']}"
    if isinstance(e, DbError):
        code = getattr(e, "code", None) or "-"
        return f"tick DbError{where} code={code} msg={_scrub(str(e))}"
    return f"tick {type(e).__name__}{where}"


def job_error_line(job: dict, e: BaseException) -> str:
    """`job 67 phase_b attempt 3 KeyError msg=... at pipeline.py:150 run_phase < loop.py:290 tick`. The message is scrubbed like
    tick_error_line (no parameters, links or tokens) and the place is file:line + function only, never local values."""
    frames = traceback.extract_tb(e.__traceback__)[-4:]
    where = " < ".join(f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in reversed(frames))
    code = f" code={getattr(e, 'code', None)}" if getattr(e, "code", None) else ""
    return f"job {job.get('id')} {job.get('step')} attempt {job.get('attempts')} {type(e).__name__}{code} msg={_scrub(str(e))} at {where}"[:600]


def _print_error(job: dict, e: BaseException) -> None:
    try:
        slot = threading.current_thread().name
        print((f"[{slot}] " if slot.startswith("slot-") else "") + job_error_line(job, e), file=sys.stderr, flush=True)
    except Exception:  # noqa: BLE001  (the log line never changes the outcome)
        pass


# ---- Merimen logged out during a job (owner 2026-11-28: "will the worker notice, log in and go on?") ----
PHASE_STEPS = ("phase_a", "phase_b")  # the jobs that drive Merimen (Phase B runs its own checks); the `checks` job only waits
_PHASE_NAME = {"phase_a": "Phase A", "phase_b": "Phase B", "checks": "the checks"}
# org -> when a job found its session logged out: the next sync_sessions books a re-login even if a tab address still carries the
# session marks (a page that shows a password box at an old address). Cleared ONLY when a re-login is ok or finds the session live:
# there is no timeout and no hold (owner 2026-12-15: "when the worker gets kicked out, log in again at once, no limit, until it
# logs in successfully"). The one stop left is a password Merimen rejected (relogin.py), which waits for the user to save it again.
FORCE_RELOGIN: dict[str, float] = {}
# orgs whose saved login cannot be used (the last booking answered `cred`: rejected / locked / code prompt / deleted). Nothing can log
# in for them until the user saves the login again, so a logout found in their jobs is NOT put back (the job keeps its own outcome and
# the user is told on the site), instead of cycling put-back -> mark -> `cred` -> mark gone. Cleared when a re-login or a save-time
# check works, or when a later booking is no longer refused for `cred`.
NO_LOGIN: set[str] = set()
# org -> times of its logouts found in jobs (for the log and for SAME_LOGOUT only: there is no cap and no hold, owner 2026-12-15)
ORG_PUTBACKS: dict[str, list[float]] = {}
ORG_WINDOW = 3 * 3600.0
SAME_LOGOUT = 720.0  # 12 min: a step that meets the same logout late (a long script) counts as the same one; RELOGIN_BUSY_WAIT is 0 by default (owner: re-login at once)
RELOGIN_OK: dict[str, float] = {}  # org -> when its last re-login worked (ok / session_live): a logout after it is a new one


def paused_orgs(now=time.monotonic) -> list[str]:
    """Orgs whose Merimen steps are not claimed right now (WORKER_SLOTS > 1): a job found their session logged out and a re-login is
    on its way (it ends only when a re-login works, no timeout). Without this, free slots would take more of their cases into the same
    logout before the next session sync marks them not connected."""
    with SESSION_LOCK:
        return sorted(FORCE_RELOGIN)


_noted: dict[tuple[str, str], float] = {}


def note(org_id: str, word: str, now=time.monotonic) -> None:
    """One fixed-word stderr line (never values) when an org is marked, held or put back, at most once an hour per org and word, so
    an operator can see why a logout was or was not put back."""
    key, t = (str(org_id), word), now()
    if key in _noted and t - _noted[key] < 3600.0:
        return
    _noted[key] = t
    import hashlib

    org = hashlib.sha256(str(org_id).encode()).hexdigest()[:6]  # which org, without its id
    print(f"session_lost: {word} org={org}", file=sys.stderr, flush=True)


_shared_since: dict[str, float] = {}  # org -> when sync_sessions first held it for want of a working Chrome or login, while it stays held
SHARED_MAIL_AFTER = 600.0
_shared_last: dict[str, float] = {}  # org -> when it was last held (sessions are synced about once a minute)
_held_for: dict[str, str] = {}  # org -> what it is held for: the 10 minutes start again when that changes
SHARED_BREAK = 1900.0  # review r23: above the doorbell's idle full-pass gap (IDLE_FULL 1800 s), so idle passes are not a break


def _shared_break() -> float:
    """review r24: the gap is settable (WORKER_IDLE_FULL_SECONDS): stay above the one in use."""
    from . import doorbell
    g = getattr(doorbell, "GATE", None)
    return max(SHARED_BREAK, float(getattr(g, "idle_full", 0) or 0) + 100.0)


def _held_shared(org_id: str, now=time.monotonic, why: str = "shared_chrome") -> bool:
    """review r21: an org whose login is already ok is held by sync_sessions (verify_once never sees it): held for 10 minutes without a
    break, it is filed for the operator's mail about its Chrome like a login check is. why: shared_chrome, no_account (no Chrome is set up
    for it), no_answer (its Chrome does not answer) or login (the worker's own login after a logout does not work). True once it is filed."""
    org = str(org_id)
    note(org, why, now)
    t = now()
    if t - _shared_last.get(org, t) > _shared_break() or _held_for.get(org, why) != why:
        _shared_since.pop(org, None)  # review r22: a break in the hold, or another reason, starts the 10 minutes again
    _shared_last[org], _held_for[org] = t, why
    if t - _shared_since.setdefault(org, t) < SHARED_MAIL_AFTER:
        return False
    from . import alerts

    alerts.NO_CHROME[org] = why
    alerts.CHROME_OK.discard(alerts.chrome_mark(org, why))
    return True


def _set_shared(repo, org: str, account, port, now) -> None:
    """The row of an org whose Chrome holds another org's login: after ten minutes it says so, and the website tells it on the org's
    cases (web/src/lib/ext/chrome-wait.ts), as for a Chrome that is missing or silent."""
    filed = _held_shared(org, now)
    repo.set_session(org, status="waiting_chrome" if filed else "waiting_login", wanted="start", account=account, port=port, detail="shared_chrome")


def _hold_over(org_id: str, why: str) -> None:
    """What an org was held for is over, and a later time is mailed again: its Chrome answers (no_answer), or its saved login was rejected, so
    its user is asked (login). A hold for another reason goes on."""
    from . import alerts

    org = str(org_id)
    if _held_for.get(org) == why:
        for d in (_shared_last, _shared_since, _held_for):
            d.pop(org, None)
    if alerts.NO_CHROME.get(org) == why:
        alerts.NO_CHROME.pop(org, None)
    alerts.CHROME_OK.add(alerts.chrome_mark(org, why))


def _shared_live(org_id: str) -> None:
    """review r21/r22: an org seen logged in has its Chrome now: its no-Chrome filing is cleared (left in NO_CHROME it was mailed
    again every minute, since CHROME_OK drops it from the mailed list)."""
    for d in (_shared_last, _shared_since, _held_for):
        d.pop(str(org_id), None)
    from . import alerts

    # review r23: always, not only after a hold this process saw: the "mailed" mark outlives a restart, and seen live is the proof
    alerts.NO_CHROME.pop(str(org_id), None)
    alerts.CHROME_OK.update({str(org_id), alerts.chrome_mark(org_id, "login")})


def _forced(org_id: str, now) -> bool:
    with SESSION_LOCK:
        return _forced_locked(org_id, now)


def _forced_locked(org_id: str, now) -> bool:
    return org_id in FORCE_RELOGIN


def session_alive(cfg: Config, inspect, page_for, org_id: str) -> bool:
    """A fresh look after a job that did not finish: a tab whose address is a logged-in claims page, and (when the page provider can
    look inside, `page_for.session_tabs`) at least one such tab shows no password box. Chrome not answering is unknown: the job's
    own outcome stands. Two logged-in tabs are NOT logged out."""
    from . import chrome_ports

    port = chrome_ports.current(cfg).port(org_id)
    if not port:
        return True  # no Chrome for this org: nothing to say about a login
    try:
        info = inspect(port)
    except Exception:  # noqa: BLE001
        info = None
    if not info:
        return True  # Chrome did not answer this once (busy, a slow /json/list): unknown, the job's own outcome stands
    if page_block(info) is not None:
        return False
    look = getattr(page_for, "session_tabs", None)
    if look:
        try:
            tabs = look(org_id)  # one bool per tab with session marks: True = that page shows a password box
        except Exception:  # noqa: BLE001  (the look itself failed: the address check above decides)
            tabs = None
        if tabs and all(tabs):  # an empty look says nothing: the address check above decides
            return False
    return True


def _case_mismatch() -> Outcome:
    return Outcome("failed", case_status="waiting_user", error="case_mismatch",
                   event="Stopped: a step tab reached another Merimen case. A person checks this case and that one in Merimen")


def _not_merimen(outcome: Outcome) -> bool:
    """Stops that do not depend on the session (a missing document or field, a setting): never turned into a put-back."""
    err = outcome.error or ""
    if outcome.job_state == "requeue" and not err and (not outcome.event or outcome.event.startswith("Waiting for you to log in")):
        return True  # a wait before the step ran (gate, session, Done not pressed): Merimen was not driven, nothing was cut off
    return bool(outcome.pending_doc) or err in ("documents", "concurrency_unsafe", "writes_off", "session_wait") or err.startswith("missing ")


def _may_come_from_logout(job: dict, outcome: Outcome, seen_login: bool) -> bool:
    """Which outcomes a logout can explain. Every retry the job does by itself (photos unreadable, no logged-in tab, the form did
    not open, a dry run that failed, a worker error) and a worker error that ran out of tries. A stop meant for a person (Step 2,
    the checks before submit, a case that cannot be entered, a Phase B photo write, a photo list to fix by hand) stays one, with a
    single exception: Phase A's photo step that itself found the login form (an upload cut off by the logout)."""
    if outcome.job_state not in ("failed", "requeue") or _not_merimen(outcome):
        return False
    if outcome.error in ("create_busy", "chrome_wait", "chrome_restarted", "worker_restart"):  # no Merimen page, or the Chrome itself went away (plan #254): no logout
        return False
    if outcome.job_state == "requeue" or outcome.error == "worker error":
        return True
    return job["step"] == "phase_a" and outcome.error == "photos" and seen_login and "(not_logged_in)" in (outcome.event or "")


def _where(event: str) -> str:
    """Where the job stopped, without its "check by hand" advice (the worker goes on by itself)."""
    return re.split(r"\.?\s*Check (?:the|them)\b", event, maxsplit=1)[0].strip()


def session_lost_outcome(job: dict, outcome: Outcome, *, count: int) -> Outcome:
    """The outcome of a job that Merimen logged out half way: put back without using a try, nothing it found is taken as the case's
    state (no status, error or follow-up job), what it did write (the case number, the photo and Step 2 logs) is kept. There is no cap
    (owner 2026-12-11: the login "should always auto login until success, should never ask from user"): the job waits longer after each
    logout (store.lost_wait_seconds, from `lost_count`) and tries again, the case never stops for this."""
    phase = _PHASE_NAME.get(job["step"], job["step"])
    return replace(
        outcome, job_state="requeue", session_lost=True, lost_count=count + 1, case_status=None, error=None, enqueue=[], done=False, pending_doc=None,
        require_snapshot=None, stale_event=None, invalidate=False, verify_state=None,
        event=(f"{LOST_EVENT} {phase}. Logging in again, then it goes on from where it stopped."
               + (f" ({_where(outcome.event)})" if outcome.event else ""))[:2000],
    )


def puts_back(cfg: Config, relogin_ready: bool = True) -> bool:
    """A logout half way is put back only when the worker can really log in again: EXT_CONNECT, MERIMEN_RELOGIN and the re-login
    itself built (MERIMEN_LOGIN, the key, the login page). Without it nobody logs in, the job keeps its own outcome and the usual
    login notice asks the user."""
    return bool(cfg.ext_connect and cfg.merimen_relogin and relogin_ready)


def check_session_after(cfg: Config, repo, job: dict, outcome: Outcome, *, inspect, page_for, now=time.monotonic, relogin_ready: bool = True,
                        seen_login: bool = False) -> Outcome:
    """After a Merimen job that did not finish: was the session logged out meanwhile (a step found the login form in a page it
    opened, `seen_login`, or a fresh look at Chrome)? Then the put-back outcome, and the org is marked so the next tick books a
    re-login. A check that fails itself leaves the outcome as it was."""
    from . import alerts

    if job["step"] not in PHASE_STEPS or not puts_back(cfg, relogin_ready) or not _may_come_from_logout(job, outcome, seen_login):
        return outcome
    org = job["org_id"]
    with SESSION_LOCK:
        if org in NO_LOGIN:
            return outcome
    try:
        if not seen_login and session_alive(cfg, inspect, page_for, org):
            return outcome
        got = session_lost_outcome(job, outcome, count=repo.session_lost_count(job["case_id"]))
    except Exception:  # noqa: BLE001
        return outcome
    if got.lost_count >= alerts.LOST_MAIL:  # the login works, it does not last: no try is counted, so no stop would ever tell it
        alerts.LOST_OFTEN.add(str(job["case_id"]))
    with SESSION_LOCK:
        times = [t for t in ORG_PUTBACKS.get(org, []) if now() - t < ORG_WINDOW]
        # Several jobs that find the SAME logout (WORKER_SLOTS > 1, they run side by side) count once: a logout found within
        # SAME_LOGOUT of the last one, with no re-login that worked since, is that one
        same = bool(getattr(cfg, "slots", 1) > 1 and times and now() - times[-1] < SAME_LOGOUT
                    and RELOGIN_OK.get(org, float("-inf")) < times[-1])
        # every logout counts here (only for the log); no cap: the next logout is put back again (owner 2026-12-11)
        ORG_PUTBACKS[org] = times if same else times + [now()]
        FORCE_RELOGIN[job["org_id"]] = now()  # logged out: book a re-login
    note(job["org_id"], "put_back", now)
    return got


_last_batch_sweep = [float("-inf")]


def maybe_sweep_batches(cfg: Config, repo, *, every: float = 3600.0, now=time.monotonic) -> int:
    """Hourly, on the Mac-script path: the customer files of deleted and finished cases leave the host (mac_phase.sweep_batches)."""
    from . import mac_phase

    if getattr(cfg, "login_only", False) or not mac_phase.enabled() or not hasattr(repo, "case_ends") or now() - _last_batch_sweep[0] < every:
        return 0
    _last_batch_sweep[0] = now()
    try:
        n = mac_phase.sweep_batches(repo)
        if n:
            print(f"left case folders purged: {n}", flush=True)
        return n
    except Exception as e:  # noqa: BLE001  (never stops housekeeping; asked again next hour)
        print("case folder sweep skipped:", type(e).__name__, file=sys.stderr, flush=True)
        return 0


def maybe_cleanup(cfg: Config, repo: PgRepo, delete, *, every: float = 3600.0, now=time.monotonic) -> int:
    if not (cfg.worker_ui and delete) or now() - _last_cleanup[0] < every:
        return 0
    _last_cleanup[0] = now()
    try:
        return cleanup(repo, delete, cfg.retention_days)
    except Exception:
        return 0


def verify_wait_seconds(n: int) -> int:
    """How long a login check that was put back waits before it is taken again: 2 s, doubling, never longer than a minute."""
    return min(VERIFY_WAIT_MAX, 2 ** max(n, 1))


# org -> a put-back (nothing typed) whose write failed three times. Written first on the next pass.
_unwritten_release: dict[str, dict] = {}


def _close_stale_checks(cfg: Config, repo) -> None:
    """A check left at `checking` long ago has no result and never will. It counts as an answer that could not be read: the check runs again,
    or, after the last try, the firm gets the "no clear answer" stop."""
    from . import login_page

    stale = getattr(repo, "stale_checks", None)
    if stale is None:
        return
    import inspect

    never = stale(typed=False) if "typed" in inspect.signature(stale).parameters else []  # a repo without the split
    for org in never:
        # the check never reached Merimen (the claim's answer was lost, or its put-back could not be written): nothing was typed,
        # so it is simply asked again. No stop, no mail (review 2026-12-18)
        repo.finish_verify(org, login_page.release_verify("offline"), email_to=None, poster=None)
        print("login check never started: put back, no try counted", file=sys.stderr, flush=True)
    for org in stale():
        tries = getattr(repo, "verify_tries", lambda _o: login_page.VERIFY_TRIES)(org)
        decision = login_page.finish_verify(login_page.RESULT_UNKNOWN, tries)
        if decision.get("again"):
            repo.finish_verify(org, decision, email_to=None, poster=None)
            print(f"login check had no result: it runs again (try {tries} of {login_page.VERIFY_TRIES})", file=sys.stderr, flush=True)
            continue
        try:
            email = repo.owner_email(org)
        except DbError:
            email = None
        repo.finish_verify(org, decision, email_to=email, poster=cfg.mailer)
        print("login check had no result: stopped, the login must be saved again", file=sys.stderr, flush=True)


def _ask_merimen(cfg, repo, org: str, port: int, user: str, password: str, *, fetch_page, own_fetch, master: bytes, busy_orgs, put_back: list,
                 answers=lambda: False) -> dict:
    """The saved login typed at most once, and what the page answered. `put_back` gets the reason when nothing was typed and the check must wait.
    The tab that is open is looked at first, and nothing navigates it. The worker's own fresh tab (own_fetch: cdp.mjs login --relogin) is used when
    that tab shows no login form, or gives no answer while its Chrome does (answers()), and at once when the saved user name is another one
    than the worker last logged in with: the open tab may still hold that account's session."""
    from .login_flow import page_result
    from .login_page import RESULT_NOT_LOGIN_PAGE

    nothing = {"offline": True, "submitted": False}
    mark = _relogin_mod.user_mark(master, org, user)
    other = bool(own_fetch) and _relogin_mod.other_user(org, mark)

    def steps_running() -> bool:
        # a new login ends the session that a running Merimen step of this firm works with. No new step of it is taken while a check waits
        if not busy_orgs or org not in set(busy_orgs()):
            return False
        put_back.append("steps_running")
        return True

    if other and steps_running():
        return nothing
    try:
        # the mark must land before anything may be typed: without it a check left at `checking` counts as never typed. It is written at the
        # last moment (the login is already decrypted), so a check that never reaches the page (key_mismatch) carries no mark; a mark
        # that cannot be written means nothing is typed (review r4)
        getattr(repo, "mark_typing", lambda _o: None)(org)
    except DbError:
        put_back.append("offline")
        return nothing
    page = None if other else fetch_page(user, password, port)
    # "offline" = nothing was typed. A page that hangs, or a question box of the browser, blocks only its own tab
    if own_fetch and (other or page_result(page) == RESULT_NOT_LOGIN_PAGE or (page_result(page) == "offline" and answers())):
        if steps_running():
            return nothing
        page = _relogin_mod.own_tab_login(cfg, org, port, user, password, own_fetch, other=other)
        if other and _relogin_mod.outcome_of(page) == "session_live":
            put_back.append("other_account_live")
    if _relogin_mod.outcome_of(page) == "ok":
        _relogin_mod.remember_user(cfg, org, mark)
    return page


def verify_once(cfg: Config, repo: PgRepo, fetch_page, master: bytes, *, now=time.monotonic, launch=None, inspect=None, running=chrome_running,
                own_fetch=None, busy_orgs=None) -> None:
    """At most one login check per tick, against the Chrome of the org's own account (fetch_page(user, password, port)).
    A check that is put back (login_page.release_verify) waits before it is taken again, and its reason goes to stderr and to the audit
    table once, not every tick. Other orgs are not held up by it. launch + inspect: a fixed account's Chrome that does not answer is started
    here. own_fetch: the re-login's fetch, which types in a tab of its own (None = re-login off: only the open tab is looked at)."""
    from . import alerts, doorbell
    from .login_flow import run_verify
    from .login_page import release_verify

    try:
        for o, d in list(_unwritten_release.items()):  # a put-back that could not be written: before anything is called stale
            if getattr(repo, "verify_state", lambda _o: "checking")(o) == "checking":
                repo.finish_verify(o, d, email_to=None, poster=None)
            _unwritten_release.pop(o, None)
        _close_stale_checks(cfg, repo)
    except DbError:
        pass  # the next pass asks again
    t = now()
    skip = sorted({org for org, w in _verify_wait.items() if t < w["until"]})
    claimed = repo.claim_verify(skip=skip) if skip else repo.claim_verify()
    if not claimed:
        return
    org = claimed["org_id"]
    from . import chrome_ports

    pm = chrome_ports.current(cfg)
    account = pm.account(org)
    if pm.is_auto(org) and account not in pm.accounts:
        # an auto org whose own Chrome is not up yet (plan #254): it starts for this check, or the word chrome_ports has for it says what it
        # waits for (a mail of its own: _chrome_mail)
        status, why = chrome_ports.STATE.status.get(org, ("", ""))
        decision = release_verify(why if status == "waiting_chrome" else "chrome_starting")
    elif pm.is_auto(org) and (account in chrome_ports.STATE.scripts or account in (live := chrome_ports.live_script_keys())
                              or "*" in live):  # a batch script of this org runs in that Chrome (read now): no login under it
        decision = release_verify("steps_running")
    elif not account:  # several Chrome profiles and no mapping for this org: never guess whose Chrome to type into
        decision = release_verify("no_account")
    else:
        port = pm.accounts[account]
        taken = unknown = False
        if getattr(cfg, "slots", 1) > 1 and hasattr(repo, "chrome_taken_by_other"):
            try:  # another org is already on this Chrome (one Merimen login per Chrome, plan #150): a new login is never checked
                # here, owner or not. The check would meet the other org's live session and pass without testing this password (egm r7)
                used = getattr(repo, "chrome_used_by_other", None)
                taken = bool(used(org, port) if used else repo.chrome_taken_by_other(org, port))
                load_holders(cfg)
                taken = taken or holder_other(port, org)  # that Chrome still holds another org's session (egm r17)
                if not taken and port not in SESSION_HOLDER:  # no record, and another org's login may sit there (egm r20)
                    others = others_on_port(cfg, repo, org, port)
                    if others is None:  # review r20: not known this pass (a DB error): its own reason, never "no Chrome"
                        taken = unknown = True
                    else:
                        taken = others
            except Exception:  # noqa: BLE001  (not known: nothing is typed now, the check comes back later)
                taken = unknown = True
        if taken:  # r19: a failed holder check (a DB blip) is its own reason, so it never mails "no Chrome of its own"
            decision = release_verify("holder_unknown" if unknown else "shared_chrome")
        else:
            if chrome_ports.same_browser(port):
                put_back: list[str] = []
                decision = run_verify(claimed, master, lambda user, password: _ask_merimen(
                    cfg, repo, org, port, user, password, fetch_page=fetch_page, own_fetch=own_fetch, master=master, busy_orgs=busy_orgs, put_back=put_back,
                    answers=lambda: inspect is not None and inspect(port) is not None))
                if put_back:
                    decision = release_verify(put_back[0])
                if launch and decision.get("reason") == "offline" and not pm.is_auto(org) and inspect(port) is None:
                    # sync_sessions starts Chrome only for a firm whose login was accepted once, so the first check of a new firm starts it
                    _start_chrome(cfg, account, port, launch=launch, running=running, now=now)
            else:  # another Chrome answers on this auto port now: the login is never typed into it
                decision = release_verify("offline")
    if decision.get("release"):
        reason = str(decision.get("reason") or "offline")
        before = _verify_wait.get(org) or {"n": 0, "reason": None}
        n = before["n"] + 1
        streak = (before.get("streak") or 0) + 1 if before["reason"] == reason else 1  # review r20: put-backs of THIS reason in a row
        since, mailed = None, bool(before.get("mailed"))
        if reason in alerts.CHECK_WAITS:
            since = t if before.get("since") is None else before["since"]
            if not mailed and t - since >= CHECK_MAIL_AFTER:
                mailed = alerts.login_check_waits(cfg, org, reason)
        _verify_wait[org] = {"until": t + verify_wait_seconds(n), "n": n, "reason": reason, "streak": streak, "since": since, "mailed": mailed}
        if reason in ("shared_chrome", "no_account") and streak >= 3:  # r17-r20: put back 3 times in a row for this same reason (not one blip): the operator is mailed
            alerts.NO_CHROME[str(org)] = reason
            alerts.CHROME_OK.discard(str(org))
        if before["reason"] != reason:
            decision = {**decision, "audit": reason}
            print(f"login check put back, no try counted: reason={reason}", file=sys.stderr, flush=True)
    else:
        _verify_wait.pop(org, None)
        if decision.get("again"):
            print(f"login check: no clear answer from Merimen, it runs again (try {claimed.get('tries')})", file=sys.stderr, flush=True)
        if decision.get("verify_state") == "ok":
            _shared_live(org)  # review r18: its Chrome works now: a later loss may be mailed again
            doorbell.logged_in()
            if not decision.get("session_live"):
                RELOGIN_OK[org] = t  # a check that logged in is a worker login too (a logout right after it is a new one)
            with SESSION_LOCK:  # the saved login is accepted, a typed login or a session already live: the old logout is over
                FORCE_RELOGIN.pop(org, None)
                NO_LOGIN.discard(org)
    try:
        email = repo.owner_email(org) if decision.get("email") else None
    except DbError:
        email = None  # the result must still be written: a mail is not worth a check left at `checking`
    for i in range(3):
        try:
            repo.finish_verify(org, decision, email_to=email, poster=cfg.mailer)
            _unwritten_release.pop(org, None)
            break
        except DbError:
            if decision.get("release") or decision.get("session_live"):
                # nothing was typed, and the row may carry a typing mark: this result is written first on the next pass, so the
                # check never becomes the "no clear answer" stop. Kept from the first failure on: the read below can fail too (r5)
                _unwritten_release[org] = decision
            if i == 2:
                raise  # a typed check left at `checking` counts as "no clear answer" 15 minutes later (_close_stale_checks)
            time.sleep(2.0 * (i + 1))
            state = getattr(repo, "verify_state", lambda _o: "checking")(org)
            if state != "checking":
                _unwritten_release.pop(org, None)
                break  # the result landed; only its answer was lost (sending it again would repeat the timeline lines)


# port -> when this process last started Chrome on it. Chrome needs a few seconds before its debugging port answers; starting it a
# second time on the same profile only opens one more tab in the Chrome that is already there.
_launched: dict[int, float] = {}
LAUNCH_WAIT = 30.0


def _start_chrome(cfg, account: str, port: int, *, launch, running, now) -> None:
    """Start a fixed account's Chrome whose port does not answer. Not while a Chrome holds that profile (it is only slow), and at most once in
    LAUNCH_WAIT. An auto Chrome is started by chrome_ports only. A start that fails is only said: the login check or the session of that
    firm waits, and the rest of the pass goes on (raised, it left the check at `checking`, which counts as a typed login)."""
    t = now()
    if port in _launched and t - _launched[port] < LAUNCH_WAIT:
        return
    try:
        profile = profile_dir(cfg.state_dir, account)
        if running(profile):
            return
        _launched[port] = t
        launch(chrome_argv(cfg.chrome_bin, port, profile))
    except (OSError, ValueError) as e:  # CHROME_BIN is wrong, no process or file handle is left, or the account name is no folder name
        _launched[port] = t
        said = _noted.get((account, "chrome_start"))
        if said is None or t - said >= 3600.0:
            _noted[(account, "chrome_start")] = t
            print(f"the Chrome of account {account} could not be started ({type(e).__name__}): look at CHROME_BIN", file=sys.stderr, flush=True)


# port -> the org whose Merimen session that Chrome holds (WORKER_SLOTS > 1, egm r17). Written when an org is found logged in there
# with no holder yet, and only when no other org's login can have been typed into that Chrome (no other org with a session row or
# a saved login maps to that port, egm r20). Never dropped by the worker: a Chrome's tab addresses do not prove that no account is
# live there (a step tab left open, a page without the session marks), so the way to move a Chrome to another org is giving that org
# its own Chrome profile. While it names another org, an org on that port is never counted connected, logged in or login-checked
# there. With no record and another org that can have been logged in, nobody is recorded and every org on that port waits
# (`shared_chrome`): fail-closed. Kept in <state>/chrome_holder.json across restarts.
SESSION_HOLDER: dict[int, str] = {}
_holder_file: list = [""]
_holder_warned: list = [0.0]


def _holder_path(cfg) -> str:
    return os.path.join(cfg.state_dir, "chrome_holder.json")


def load_holders(cfg) -> None:
    path = _holder_path(cfg)
    if _holder_file[0] == path:
        return
    _holder_file[0] = path
    SESSION_HOLDER.clear()
    try:
        import json

        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        SESSION_HOLDER.update({int(k): str(v) for k, v in dict(data).items() if v})
    except FileNotFoundError:
        pass
    except Exception as e:  # noqa: BLE001  (unreadable: no holder is known, so the first org found logged in is recorded again)
        print(f"chrome holder file unreadable ({type(e).__name__}): starting empty", file=sys.stderr, flush=True)


def _save_holders() -> None:
    path = _holder_file[0]
    if not path:
        return
    try:
        import json

        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({str(k): v for k, v in SESSION_HOLDER.items()}, fh)
        os.replace(tmp, path)
    except Exception as e:  # noqa: BLE001
        print(f"chrome holder file not saved ({type(e).__name__})", file=sys.stderr, flush=True)


def forget_holders(cfg) -> None:
    """WORKER_SLOTS=1: the record is not kept up to date there (I6 is off), so it is removed: a later start with slots > 1 records
    the first org found logged in again, as on a first start (egm r18)."""
    path = _holder_path(cfg)
    if _holder_file[0] == "1slot:" + path:
        return
    SESSION_HOLDER.clear()
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except Exception as e:  # noqa: BLE001  (tried again next pass: a stale record must never be trusted later, egm r21)
        # printed again at most once an hour while it keeps failing, so every hourly log check sees it (egm r22)
        t = time.monotonic()
        if _holder_file[0] != "1slot-failed:" + path or t - _holder_warned[0] >= 3600:
            print(f"chrome holder file not removed ({type(e).__name__})", file=sys.stderr, flush=True)
            _holder_warned[0] = t
        _holder_file[0] = "1slot-failed:" + path
        return
    _holder_file[0] = "1slot:" + path


def holder_other(port, org) -> bool:
    """True when the Chrome on this port holds another org's Merimen session (as far as this worker knows)."""
    h = SESSION_HOLDER.get(port)
    return bool(h) and h != org


def _set_holder(port, org) -> None:
    if SESSION_HOLDER.get(port) != org:
        SESSION_HOLDER[port] = org
        _save_holders()


def others_on_port(cfg, repo, org, port) -> bool | None:
    """True when another org's login can have been typed into the Chrome on this port (any session row or saved login of an org
    that maps to it); None when not known this pass (a DB error)."""
    from . import chrome_ports

    pm = chrome_ports.current(cfg)
    get = getattr(repo, "login_orgs", None)
    if get is None:
        return False
    try:
        rows = get()
    except Exception:  # noqa: BLE001
        return None
    static = {int(p) for p in (cfg.accounts or {}).values()}
    own_auto = pm.on and int(port) not in static  # an auto Chrome is its own org's profile: no other org's login was ever typed there
    for row in rows:
        o, row_port = (row[0], row[1]) if isinstance(row, (tuple, list)) else (row, None)
        if o == org:
            continue
        if own_auto:
            continue
        if row_port is not None and int(row_port) == int(port):
            return True  # its row still names this port (e.g. a mapping changed since): it may have been logged in here
        if pm.port(o) == port:
            return True
    return False


def _not_known(repo, org, account, port, now) -> None:
    """Whether this org may use that Chrome is not known this pass (a DB error): its row is set to not connected, so an earlier
    `connected` can never let the claim take a Merimen step into a Chrome that may hold another org's session (egm r21)."""
    try:
        repo.set_session(org, status="waiting_login", wanted="start", account=account, port=port, detail="chrome_not_known")
    except Exception:  # noqa: BLE001  (the DB is down: the claim fails too)
        pass
    note(org, "chrome_not_known", now)


# what relogin(org, port) returns when it really ran a try (anything else: refused, throttled, pending, nothing typed or opened)
TRIED = ("ok", "session_live", "put_back", "unclear", "bad_credentials", "locked", "otp", "pending")


# owner 2026-11-30 (login rules, step 6): the worker logs in only when a job needs Merimen. (The "I am using Merimen" switch that
# also kept it out while the owner worked was removed 2026-12-01.) One Merimen account CAN be logged in at several places at once
# (owner 2026-12-01), so a logout soon after our own login is never a reason to wait: the old 30 min .. 8 h push-out hold
# (WORKER_KICK_HOLD) and its mail are gone (owner 2026-12-15).


def _relogin_wanted(cfg, repo, want: list, now) -> list:
    """The logged-out orgs a re-login may go ahead for now: a Merimen job (phase_a / phase_b, queued, running or paused; checks
    too when owner-scripts mode is off, see PgRepo.merimen_work_orgs) waits for it. Nothing else holds a re-login back here."""
    try:
        need = repo.merimen_work_orgs() if hasattr(repo, "merimen_work_orgs") else None
    except Exception:  # noqa: BLE001  (not known this pass: the booking itself still decides)
        need = None
    if getattr(cfg, "login_only", False):  # WORKER_LOGIN_ONLY=on (2026-12-02): no job ever waits, so "no job" would hold every re-login forever
        need = None
    kept = []
    for org, port in want:
        if need is not None and org not in need:
            note(org, "relogin_no_job", now)
            continue
        kept.append((org, port))
    return kept


def _chrome_mail(cfg, repo, org: str, kind: str = "start") -> None:
    """Plan #254: a host problem only the people who run the worker computer can fix, so it goes to them (WORKER_ALERT_EMAIL, as
    the other host-wide mails), never to a website user: without that address nothing is sent. No org name in it."""
    import os

    from . import alerts

    to = (os.environ.get("WORKER_ALERT_EMAIL") or "").strip()
    if not to:
        return

    if kind == "blind":
        subject = "工作电脑读不到进程列表或数据库 / The worker computer cannot read its process list or the database"
        body = ("worker 已经超过 5 分钟读不到本机的进程列表或数据库，这段时间自动 Chrome 不会打开也不会关闭，账号的案件可能在等。"
                "请看一下工作电脑和 worker 日志。 / For over 5 minutes the worker could not read the process list or the database, so "
                "no auto Chrome is started or closed and accounts' cases may wait. Please check the worker computer and its log.")
    elif kind == "scripts":
        subject = "工作电脑上的脚本太旧 / The batch scripts on the worker computer are too old"
        body = ("自动 Chrome 已打开，但工作电脑上的 tools/batch/mrm.py 还没有 AUTO_ACCOUNTS = 1，所以不会为任何账号开 Chrome，这些账号的案件在等。"
                "请更新规则仓库。 / Auto Chrome is on, but tools/batch/mrm.py on the worker computer has no AUTO_ACCOUNTS = 1, so no account's "
                "Chrome is started and their cases wait. Please update the rules checkout.")
    else:
        subject = "工作电脑上的 Chrome 打不开 / The Chrome on the worker computer will not start"
        body = ("worker 连续 3 次没能为一个账号打开它自己的 Chrome，那个账号的案件在等。worker 会每 15 分钟再试一次。请看一下工作电脑。"
                " / The worker could not start one account's own Chrome 3 times in a row, so that account's cases wait. It tries again "
                "every 15 minutes. Please check the worker computer.")
    alerts._send(cfg, to, subject, body)


def _auto_tick(cfg, repo, rows, *, auto_launch, now, step_tabs, mail, busy_orgs=None):
    """Plan #254 (WORKER_CHROME_AUTO=on): one refresh of the auto Chromes; None when the switch is off."""
    from . import chrome_ports

    if not chrome_ports.auto_on():
        return None
    t = now()
    try:
        running = set(busy_orgs() if busy_orgs else ())  # orgs with a step running in this worker now
    except Exception:  # noqa: BLE001  (not known: every org counts as stepping, so nothing is stopped on a guess)
        running = None

    def stepping(o):
        # read again at each decision: a step claimed after the tick began still keeps its Chrome (plan #254 r15)
        if running is None or o in _busy_since or o in running:
            return True
        try:
            return o in set(busy_orgs() if busy_orgs else ())
        except Exception:  # noqa: BLE001  (not known: counts as stepping)
            return True

    paused = set(paused_orgs(now))

    def held_for_chrome(o):
        # an org's jobs cannot be claimed while a re-login is on its way (paused) or a step waits for it (plan #254 r38)
        return o in paused or o in _busy_since

    tick = chrome_ports.refresh(cfg, repo, rows, launch=auto_launch or chrome_ports.spawn_logged, now=now,
                                step_tabs=set(step_tabs() if callable(step_tabs) else (step_tabs or ())),
                                held=held_for_chrome,
                                mail=mail, stepping=stepping)
    if hasattr(repo, "set_ports"):  # the claim's Chrome rule sees the same map (one snapshot) this tick
        repo.set_ports(dict(tick.pm.accounts), dict(tick.pm.org_accounts), True)
    # an auto port is the OS's to give again: a holder record is kept only while that port is the holder org's own proven Chrome
    static = {int(p) for p in (cfg.accounts or {}).values()}
    changed = False
    for p, o in list(SESSION_HOLDER.items()):
        try:
            pi = int(p)
        except (TypeError, ValueError):
            continue
        if pi not in static and tick.pm.port(o) != pi:
            SESSION_HOLDER.pop(p, None)
            changed = True
    if changed:
        _save_holders()
    return tick


KEEP_BUDGET = 10.0  # seconds of keepalive per tick, all Chromes together (plan #254 r41: slow Chromes must not stall the heartbeat)
KEEP_LAST: dict[int, float] = {}  # port -> wall time its keepalive last ran


def _keep_within_budget(ports, keep, clock=time.monotonic) -> list[int]:
    """Runs the keepalive for each port, the one kept longest ago first, until KEEP_BUDGET seconds are spent; the rest wait for the
    next tick (the session timeout is many minutes, so one skipped tick costs nothing). Returns the ports kept. Each keep is itself
    time-limited, so a tick spends at most KEEP_BUDGET plus one keep's limit here, however many Chromes are slow."""
    done: list[int] = []
    start = clock()
    for port in sorted(dict.fromkeys(ports), key=lambda p: KEEP_LAST.get(p, float("-inf"))):
        if clock() - start >= KEEP_BUDGET:
            print(f"keepalive: budget spent, {len(ports) - len(done)} left for the next tick", file=sys.stderr, flush=True)
            break
        try:
            keep(port)
        finally:
            KEEP_LAST[port] = clock()
        done.append(port)
    return done


def sync_sessions(cfg: Config, repo: PgRepo, *, launch, inspect, keep=lambda _port: None, now=time.monotonic, running=chrome_running, relogin=None, busy_orgs=None, auto_launch=None, step_tabs=None, auto_mail=None) -> None:
    """relogin(org, port) -> outcome word: MERIMEN_RELOGIN. At most ONE real try per tick, only when that org's Chrome answers, no
    tab of it is logged in, and its gate (settings + consent) is "ready". Whether the saved login is ok and not blocked is checked
    inside the booking (the `cred` refusal), never here. Orgs tried longest ago go first.
    WORKER_CHROME_AUTO=on (plan #254): an org without a static Chrome gets its own (chrome_ports.refresh); until it is proven the
    row shows why (waiting_chrome / chrome_starting / no_work) and nothing is launched, inspected or logged in here."""
    from . import alerts, chrome_ports

    want_relogin: list[tuple[str, int]] = []
    seen_live: set[str] = set()  # orgs found logged in this pass
    to_keep: list[int] = []  # ports whose logged-in Chrome gets the keepalive this pass
    if getattr(cfg, "slots", 1) <= 1:
        forget_holders(cfg)
    if cfg.ext_connect:
        repo.ensure_sessions()  # a ready org (login ok + consent) gets its row; with EXT_CONNECT off nothing is asked for
    rows = list(repo.wanted())
    if getattr(cfg, "slots", 1) > 1:
        load_holders(cfg)
    tick = _auto_tick(cfg, repo, rows, auto_launch=auto_launch, now=now, step_tabs=step_tabs, mail=auto_mail, busy_orgs=busy_orgs)
    pm = tick.pm if tick else chrome_ports.current(cfg)
    for row in rows:
        org = row["org_id"]
        if row["wanted"] == "stop":
            repo.set_session(org, status="stopped", wanted="none", account=row["account_key"], port=row["port"], detail=None)
            continue
        gate = repo.gate(org, env_on=cfg.ext_connect)
        account = pm.account(org)
        if tick and pm.is_auto(org) and (gate != "ready" or account not in pm.accounts):
            st, why = ("idle", "gate") if gate != "ready" else tick.waiting.get(org, ("idle", "no_work"))
            repo.set_session(org, status=st, wanted="start", account=account, port=None, detail=why)
            continue
        if gate != "ready":
            repo.set_session(org, status="idle", wanted="start", account=account, port=None, detail="gate")
            continue
        if not account:  # no Chrome is set up for this org (WORKER_ORG_ACCOUNTS): its cases wait until somebody does that
            filed = _held_shared(org, now, "no_account")
            repo.set_session(org, status="waiting_chrome" if filed else "idle", wanted="start", account=account, port=None, detail="no_account")
            continue
        port = pm.accounts[account]
        auto_org = bool(tick) and pm.is_auto(org)
        if getattr(cfg, "slots", 1) > 1 and hasattr(repo, "chrome_taken_by_other"):
            try:
                taken = repo.chrome_taken_by_other(org, port)
            except Exception:  # noqa: BLE001  (not known: no login, and the row is set to not connected)
                _not_known(repo, org, account, port, now)
                continue
            if taken:  # one Chrome holds one Merimen login: never log it in as this org, never count it connected (plan #150)
                _set_shared(repo, org, account, port, now)
                continue
        info = inspect(port)  # ask the debugging port first: a Chrome that answers is never started again
        if getattr(cfg, "slots", 1) > 1:
            load_holders(cfg)
            if holder_other(port, org):
                # that Chrome holds the other org's session: never this org's, whatever its tab addresses say (egm r20)
                _set_shared(repo, org, account, port, now)
                continue
            if port not in SESSION_HOLDER:
                others = others_on_port(cfg, repo, org, port)
                if others is None:
                    _not_known(repo, org, account, port, now)  # not known this pass: no login, and the row is set to not connected
                    continue
                if others:
                    # no record, and another org's login may sit in that Chrome (e.g. typed in at 1 slot): whose session it is
                    # cannot be read, so nobody is counted connected or logged in there until each org has its own Chrome
                    _set_shared(repo, org, account, port, now)
                    continue
        filed = False
        if info is not None:
            _hold_over(org, "no_answer")
        elif not auto_org:
            _start_chrome(cfg, account, port, launch=launch, running=running, now=now)
            filed = _held_shared(org, now, "no_answer")
        if not info:
            # after 10 minutes without an answer the row says so: the website tells it on the org's cases (chrome-wait.ts), a mail the operator.
            # The worker never closes a Chrome that hangs
            repo.set_session(org, status="waiting_chrome" if filed else "waiting_login", wanted="start", account=account, port=port,
                             detail="chrome_start_failed" if filed else "not_logged_in")
            if not relogin:  # with re-login active nobody is asked to log in by hand (owner 2026-11-28)
                login_notice(cfg.state_dir)
            else:
                clear_login_notice(cfg.state_dir)  # an old notice from before the switch would mislead
            continue
        reason = page_block(info)
        if _forced(org, now):
            if relogin and reason is None:
                reason = "not_logged_in"  # a job found this session logged out: book a re-login whatever the tab address says
            elif not relogin:
                with SESSION_LOCK:
                    FORCE_RELOGIN.pop(org, None)  # without re-login nobody acts on the mark: the address decides, as before
        status = next_status(row["status"] or "idle", reason is None)
        if reason is None:
            seen_live.add(org)
            _shared_live(org)
            if getattr(cfg, "slots", 1) > 1 and port not in SESSION_HOLDER:
                _set_holder(port, org)  # the first org found logged in on this Chrome holds its session from now on
            # review r26: kept whether or not a step runs: the keep-alive clicks only a visible "Continue Session" button, so a
            # click in a running step's tab is harmless, and a busy org left out was logged out mid-run
            to_keep.append(port)  # run after this loop, within the tick's keepalive budget (plan #254 r41); review r26: busy orgs too
            if relogin and row.get("status") != "connected":
                # ends an open put-back streak, however Chrome was fixed
                repo.seen_connected(org)
        else:
            if not relogin:  # with re-login active nobody is asked to log in by hand (owner 2026-11-28)
                login_notice(cfg.state_dir)
            else:
                clear_login_notice(cfg.state_dir)  # an old notice from before the switch would mislead
            if relogin and reason == "not_logged_in" and not (auto_org and org in tick.scripts):
                # (an auto org with a live batch script is never logged in under it, plan #254)
                want_relogin.append((org, port))
            if alerts.NO_CHROME.get(org) == "login":  # it has not worked for ten minutes: told on the org's cases as a Chrome that hangs is
                status, reason = "waiting_chrome", "login_fails"
        repo.set_session(org, status=status, wanted="start", account=account, port=port, detail=reason)
    _keep_within_budget(to_keep, keep)
    # a wait ends when its org was seen logged in this pass, or has no Merimen step running any more: a later logout starts a new
    # re-login wait (RELOGIN_BUSY_WAIT, 0 by default). An org this pass did not reach (its Chrome did not answer in time, its gate was not ready for a moment, a read
    # failed) keeps its wait, so a busy Chrome that misses one answer never pushes the re-login back again (egm r12)
    busy_now = set(busy_orgs() if busy_orgs else ())
    for org in list(_busy_since):
        if org in seen_live or org not in busy_now:
            _busy_since.pop(org, None)
    if relogin and want_relogin and getattr(cfg, "slots", 1) > 1 and hasattr(repo, "chrome_taken_by_other"):
        # asked again now that this pass wrote every org's port: an org that came first in the loop saw a sharer whose row had no
        # port yet, and must not be logged into the Chrome its sharer owns (plan #150 I6)
        kept = []
        for org, port in want_relogin:
            try:
                if repo.chrome_taken_by_other(org, port):
                    _set_shared(repo, org, pm.account(org), port, now)
                    continue
            except Exception:  # noqa: BLE001  (not known: no login for it this pass)
                continue
            kept.append((org, port))
        want_relogin = kept
    if relogin and want_relogin:
        want_relogin = _relogin_wanted(cfg, repo, want_relogin, now)
    if relogin and want_relogin:
        # orgs tried longest ago first; a refused or throttled org hands the turn to the next one, so one stopped org never starves
        # the others. Still at most ONE real try per tick.
        ports = dict(want_relogin)
        try:
            order = repo.relogin_order([o for o, _ in want_relogin])
        except Exception:  # noqa: BLE001  (a DB error here must not abort the tick; the booking itself still decides)
            order = [o for o, _ in want_relogin]
        busy = busy_now
        for org in order:  # every logged-out org with a running step starts its re-login wait now (0 s by default), also one not reached below (egm r6)
            if org in busy:
                _busy_since.setdefault(org, now())
        for org in order:
            if org in busy:
                first = _busy_since.setdefault(org, now())
                if now() - first < RELOGIN_BUSY_WAIT:
                    note(org, "relogin_waits_for_jobs", now)
                    continue  # its running jobs end first (a logged-out step ends quickly); no try is used
            if not chrome_ports.same_browser(ports[org]):  # another Chrome answers on that port now: nothing typed this tick
                note(org, "relogin_chrome_changed", now)
                continue
            pm_now = chrome_ports.current(cfg)
            if pm_now.is_auto(org):  # read again just before typing: a script of the org may have started since the tick began (#254)
                live = chrome_ports.live_script_keys()
                if pm_now.account(org) in live or "*" in live:
                    note(org, "relogin_waits_for_script", now)
                    continue
            got = relogin(org, ports[org])  # no wait after a try that did not log in: the next tick tries again (owner 2026-12-15)
            if got == "cred":
                with SESSION_LOCK:
                    FORCE_RELOGIN.pop(org, None)  # the saved login cannot be used (rejected, deleted): nothing acts on the mark until the user saves it again
                    NO_LOGIN.add(org)
            elif got is not None:
                with SESSION_LOCK:
                    NO_LOGIN.discard(org)
            if _relogin_mod.why_not(org):  # nothing its user can mend: ten minutes of it are told (alerts.py, and the row above)
                _held_shared(org, now, "login")
            elif got in ("cred", RESULT_BAD, RESULT_LOCKED, RESULT_OTP):  # its user is asked now
                _hold_over(org, "login")
            if got in ("ok", "session_live"):
                from . import doorbell

                doorbell.logged_in()
                _busy_since.pop(org, None)
                with SESSION_LOCK:
                    RELOGIN_OK[org] = now()
                    FORCE_RELOGIN.pop(org, None)  # logged in again: the mark goes. Any other answer keeps it, so a stale tab
                    # never counts as connected before a re-login really worked
            if got in TRIED:
                break


_STARTED = time.monotonic()
ORPHAN_WINDOW = 300.0


def housekeeping(cfg: Config, repo: PgRepo, *, launch, inspect, keep=lambda _port: None, fetch_page=None, master: bytes = b"", delete_blob=None, now=time.monotonic, relogin_fetch=None, busy_orgs=None, running_ids=None, step_tabs=None):
    """Everything of one pass except the job: heartbeat, login check, reclaim, cleanup, session sync (and re-login), follow-up jobs.
    Main thread only. Returns the re-login function (None when re-login is off). `busy_orgs()` -> orgs with a job running in this
    process (WORKER_SLOTS > 1): their re-login waits a while (plan #150)."""
    _at("heartbeat")
    repo.heartbeat(cfg.worker_id, cfg.hf_repo, chrome_ok=True)
    host_stats.report(repo, cfg.worker_id, getattr(cfg, "slots", 1))
    if cfg.merimen_login and fetch_page and master:
        _at("claim_verify")
        _relogin_mod.in_flight(verify_once, cfg, repo, fetch_page, master, now=now, launch=launch, inspect=inspect,  # a stop waits for the check (egm r15)
                               own_fetch=relogin_fetch if cfg.merimen_relogin else None, busy_orgs=busy_orgs)
    _at("reclaim_stale")
    repo.reclaim_stale(cfg.lease_seconds, **({"running": running_ids()} if running_ids else {}))
    # only in the first minutes of this process: that is "the worker was restarted under a job". Later a row without a slot means
    # a slot failed under it, and that keeps its try and waits for the lease (reclaim_stale), so it cannot loop for ever
    if running_ids and hasattr(repo, "reclaim_orphans") and time.monotonic() - _STARTED < ORPHAN_WINDOW:
        try:
            if repo.reclaim_orphans(cfg.worker_id, running_ids()):
                print("took back jobs left running by the last worker process", file=sys.stderr, flush=True)
        except DbError:
            pass  # the next pass asks again
    _at("cleanup")
    maybe_cleanup(cfg, repo, delete_blob)
    maybe_sweep_batches(cfg, repo)
    _at("session_sync")
    relogin = None
    if cfg.merimen_relogin and cfg.merimen_login and relogin_fetch and master:
        from .relogin import try_once

        def relogin(org: str, port: int):
            return try_once(cfg, repo, org, port, fetch_page=relogin_fetch, master=master, now=now)

        from .relogin import retry_pending

        retry_pending(cfg, repo)  # a try whose outcome write failed is written before anything else

    sync_sessions(cfg, repo, launch=launch, inspect=inspect, keep=keep, now=now, relogin=relogin, busy_orgs=busy_orgs, step_tabs=step_tabs,
                  auto_mail=lambda org, kind="start": _chrome_mail(cfg, repo, org, kind))
    _at("alerts")
    try:
        from . import alerts

        alerts.ensure_thread(cfg, repo)  # its own thread: it must also run while a job holds the main thread
    except Exception:  # noqa: BLE001  (an alert must never stop the pass)
        pass
    _at("followup_cases")
    if not cfg.login_only:  # WORKER_LOGIN_ONLY=on: never touch a real case's jobs, only verify login (see Config.login_only)
        for case, jobs in repo.followup_cases():
            steps = followup_steps(case, jobs, writes=cfg.live_writes, photo_worker=cfg.photo_worker)
            # the photo model needs no Merimen: it is repaired whatever the org's Merimen gate says; the Merimen steps wait for the gate
            if "photo_model" in steps:
                repo.enqueue(case["id"], "photo_model")
            rest = [s for s in steps if s != "photo_model"]
            if not rest or repo.gate(case["org_id"], env_on=cfg.ext_connect) != "ready":
                continue
            for step in rest:
                repo.enqueue(case["id"], step)
    return relogin


SLOW_CLAIM_S = 2.0  # a claim slower than this prints `slow claim S s` at every slot count (hourly grep)


def tick(cfg: Config, repo: PgRepo, *, launch, inspect, namer, driver: Driver, download, keep=lambda _port: None, fetch_page=None, master: bytes = b"", page_for=None, put_blob=None, delete_blob=None, side_check=None, now=time.monotonic, forget_files=None, relogin_fetch=None) -> str | None:
    """One pass with one job at a time (WORKER_SLOTS=1, the default): housekeeping, then claim one job and run it here."""
    relogin = housekeeping(cfg, repo, launch=launch, inspect=inspect, keep=keep, fetch_page=fetch_page, master=master, delete_blob=delete_blob,
                           now=now, relogin_fetch=relogin_fetch)
    _at("claim")
    # the fuse (a case_mismatch at any slot count) stops every later Merimen claim here too, until a restart (egm r17)
    t0 = time.monotonic()
    job = repo.claim(ext_connect=cfg.ext_connect and not case_guard.FUSE.is_set(), worker_id=cfg.worker_id, org_limit=cfg.org_limit)
    took = time.monotonic() - t0
    if took > SLOW_CLAIM_S:  # the new claim runs from the 1-slot deploy on, before step 3 measures it (egm r29)
        print(f"slow claim {took:.1f} s", file=sys.stderr, flush=True)
    if not job:
        return None
    CURRENT_JOB[0] = job  # a stop signal (restart) gives it back at once (__main__._give_back_on_stop)
    # speed test 2026-12-02: the jobs table keeps no start time, so the wait between 完成 and the start of Phase B could not be told
    # apart from the job itself. One line at start and end (the slots loop prints its own `slot-N job … start/end`).
    t_job = time.monotonic()
    print(f"{time.strftime('%H:%M:%S')} job {job['id']} {job['step']} start", file=sys.stderr, flush=True)
    try:
        return run_job(cfg, repo, job, inspect=inspect, namer=namer, driver=driver, download=download, page_for=page_for, put_blob=put_blob,
                       side_check=side_check, now=now, forget_files=forget_files, relogin_ready=relogin is not None)
    finally:
        CURRENT_JOB[0] = None
        print(f"{time.strftime('%H:%M:%S')} job {job['id']} {job['step']} end after {time.monotonic() - t_job:.0f} s", file=sys.stderr, flush=True)


FETCH_THREADS = 8  # downloads at once per job: 78 photos one by one took minutes through the box's proxy (owner 2026-12-02)


def fetch_all(items: list, download, job: dict, *, quiet: bool = False) -> None:
    """items = [(row, url, name, item id)]: each file to <state>/files/<case>/<job>/, several at once; row["local"] = its path.
    quiet (the photo model): a photo that cannot be fetched is only left without "local"; else the first failure is raised once
    all have finished, as the one-by-one loop did."""
    if not items:
        return
    from concurrent.futures import ThreadPoolExecutor

    def one(it):
        row, url, name, item_id = it
        try:
            return row, download(url, name, job["case_id"], job["id"], item_id), None
        except Exception as e:  # noqa: BLE001
            return row, None, e

    with ThreadPoolExecutor(max_workers=min(FETCH_THREADS, len(items)), thread_name_prefix="fetch") as ex:
        done = list(ex.map(one, items))
    first = None
    for row, local, err in done:
        if err is not None:
            if quiet:
                print(f"photo {row.get('id')} download failed: {type(err).__name__}", file=sys.stderr)
            first = first or err
        elif local:
            row["local"] = local
    if first is not None and not quiet:
        raise first


def _kept_photo(case: dict, d: dict):
    try:
        from .mac_phase import kept_photo

        return kept_photo(case, d)
    except Exception:  # noqa: BLE001  (not known: fetched as before)
        return None


# the job tick() is running now (one slot), for the stop signal
CURRENT_JOB: list = [None]


WAIT_PLATE = ("Waiting: another case of plate {p} is still open in this account's work. This case starts by itself once that "
              "case is finished. To start it sooner, finish that case (press 完成 or fix what stopped it)")
# another firm's case, or a job of the plate running now: nothing this user can do, and nothing about the other case is told
WAIT_PLATE_BUSY = "Waiting: another case of plate {p} is being worked on. This case starts by itself once that one is finished"


def _plate_lock(plate: str):
    """A host lock per plate, held for the whole Phase job (the worker's slots and processes on the host share it): two Phase jobs
    of one plate never run at once, whatever the database order says (egm-mac r4). None when another job of the plate holds it."""
    import fcntl
    import hashlib
    import tempfile

    d = os.environ.get("WORKER_LOCK_DIR") or tempfile.gettempdir()
    os.makedirs(d, mode=0o700, exist_ok=True)
    key = hashlib.sha1(plate.encode()).hexdigest()[:16]  # no plate in a file name on the host
    f = open(os.path.join(d, f"mrm-plate-{os.getuid()}-{key}.lock"), "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def _plate_wait(repo, job: dict, case: dict | None = None):
    """(wait line, lock) for a Mac-scripts Phase A / B job (their files in ~/mrm-bot are keyed by plate, for every account on the
    host). A wait line = this job waits: another job of the plate runs on this host now, or another open case of it goes first
    (store.plate_ahead). A failed look waits too (fails closed: never two cases of one plate at once). lock = the held plate
    lock, to release when the job ends."""
    from . import mac_phase

    if job.get("step") not in PHASE_STEPS or not mac_phase.enabled():
        return None, None
    plate = str((case or {}).get("plate") or "").upper().replace(" ", "")
    if not plate:
        return None, None
    try:
        lock = _plate_lock(plate)
    except OSError:
        lock = None
    if lock is None:
        return WAIT_PLATE_BUSY.format(p=plate), None
    try:
        ahead = repo.plate_ahead(job["id"], job["case_id"]) if hasattr(repo, "plate_ahead") else None
    except Exception:  # noqa: BLE001
        ahead = (plate, False)
    if ahead:
        lock.close()
        return (WAIT_PLATE if ahead[1] else WAIT_PLATE_BUSY).format(p=plate), None
    return None, lock


def run_job(cfg: Config, repo: PgRepo, job: dict, **kw) -> str:
    """One claimed job (below). A Phase job of a plate that is busy is put back first, not counted as a try (owner 2026-12-05)."""
    case = repo.load(job["case_id"])
    wait, lock = _plate_wait(repo, job, case if isinstance(case, dict) else None)
    if wait:
        apply_outcome(repo, job, Outcome("requeue", error=PLATE_BUSY, event=wait), cfg.worker_id)  # review r14: guarded and resent like every outcome
        return job["step"]
    try:
        return _run_job(cfg, repo, job, case=case, **kw)
    finally:
        if lock is not None:
            lock.close()


def _run_job(cfg: Config, repo: PgRepo, job: dict, *, case, inspect, namer, driver: Driver, download, page_for=None, put_blob=None, side_check=None, now=time.monotonic, forget_files=None, relogin_ready: bool = False) -> str:
    """Run one claimed job to its end and write its outcome. With WORKER_SLOTS > 1 this runs in the job's own thread, with its own
    driver copy and Playwright connection (pool.py; no Playwright object crosses threads) and the one shared repo; the module state it shares with the main thread is changed under SESSION_LOCK."""
    relogin = True if relogin_ready else None
    _at("job")
    if isinstance(case, dict) and job["step"] in PHASE_STEPS and hasattr(repo, "was_put_back"):
        # asked whatever the re-login state (also while the org is held or re-login is off): this only makes the checks stricter
        try:  # put back after a logout, or simply not the first run of this job (a worker killed half way, e.g. by a restart, leaves
            # no put-back event): a photo list that does not line up is never "already has photos"
            case["resumed_after_logout"] = int(job.get("attempts") or 1) > 1 or bool(repo.was_put_back(job))
        except Exception:  # noqa: BLE001  (not known: the stricter way, a partial list stops for a person)
            case["resumed_after_logout"] = True
    login_seen.reset()
    case_guard.start(case.get("merimen_caseid"), job["id"])
    shot_page = page_for or (lambda _o: None)
    if getattr(cfg, "slots", 1) > 1 and page_for:  # never the home tab or another job's tab: only this job's own step tab
        shot_page = lambda o: page_for(o, own_only=True)  # noqa: E731
    shooter = Screenshotter(repo, enabled=bool(cfg.worker_ui and page_for and put_blob), page_for=shot_page, put=put_blob or (lambda *_: None))
    emitted: set[str] = set()

    def shoot(step: str) -> None:
        if step not in emitted and shooter.shoot(job, case, step):
            emitted.add(step)

    keeper = LeaseKeeper(repo, job["id"], cfg.worker_id, cfg.lease_seconds, cfg.hf_repo, step=job["step"],
                         warn_after=getattr(cfg, "job_max_seconds", None))  # from here: the downloads take time too
    keeper.__enter__()
    progress.start(job["id"], org_id=str((case or {}).get("org_id") or ""), plate=str((case or {}).get("plate") or ""), step=job["step"])
    try:
        try:
            # Only the photo model reads files from this machine. (Intake used to download every case PDF here and nothing read them:
            # the Jev page check reads its PDFs in memory, straight from the Blob.)
            # downloads go to <state>/files/<case id>/<job id>/<photo id>-<name>; the name comes from the database and is made safe by the downloader
            # nothing to download when every photo already has this model's name (the namer then returns nothing)
            if job["step"] == "photo_model" and any(p.get("needs", True) for p in case["photos"]):
                # one photo that cannot be fetched: only that photo gets no prediction (failed, Retry on the desk)
                fetch_all([(p, p.get("blob_path") or "", p.get("src_name") or "photo.jpg", p["id"]) for p in case["photos"]],
                          download, job, quiet=True)
            if job["step"] in ("phase_a", "phase_b") and cfg.live_writes and os.environ.get("MERIMEN_DRYRUN") != "on":
                # the originals go to Merimen (documents and photos); only when writes are really on, never in a dry run.
                # Into this job's own folder like the photo model's files; "f"/"p" in front of the id keeps a file and a photo with the same id apart.
                # A desk photo an earlier run of this case already put in its batch folder is used from there (owner 2026-12-02: Mac speed).
                t0 = time.monotonic()
                todo, kept = [], 0
                for f in case["files"]:
                    if (f.get("name") or "").lower().endswith(".pdf"):  # only the documents; zips and photos are not uploaded as documents
                        todo.append((f, f["url"], f["name"], f"f{f['id']}"))
                for d in case.get("desk") or []:
                    have = _kept_photo(case, d)
                    if have:
                        d["local"] = have
                        kept += 1
                    else:
                        todo.append((d, d.get("blob_path") or "", d.get("src_name") or "photo.jpg", f"p{d['id']}"))
                fetch_all(todo, download, job)
                case["prep_files"] = {"seconds": time.monotonic() - t0, "fetched": len(todo), "kept": kept}
            gate = repo.gate(job["org_id"], env_on=cfg.ext_connect)
            session = repo.session_status(job["org_id"])
            if job["step"] == "phase_a" and gate == "ready" and session == "connected":
                shoot("login_verified")
            driver.progress = lambda code: shoot(CODE_TO_STEP.get(code, ""))
            # the create-case step (Phase A) reads these: the user's manager/adjuster, and the case's workshop (True locks it, False only looks)
            driver.profile = lambda: repo.profile_for(job["org_id"])
            driver.attempts = job.get("attempts") or 0  # mac_phase: a run cut off or crashed is put back while tries are left
            driver.marks = lambda: repo.create_marks(job["case_id"])
            def _record(cid, eid):
                case_guard.add(cid)  # from now on this job's step tabs may open only this new case
                return repo.record_merimen_id(job["case_id"], cid, eid)

            driver.record = _record
            driver.remember_place = lambda text: repo.remember_workshop_place(job["case_id"], text)
            driver.workshop_place = lambda: repo.workshop_place(job["case_id"])
            driver.workshop = lambda lock: repo.claim_workshop_for_case(job["case_id"]) if lock else repo.peek_workshop_for_case(job["case_id"])
            # asked before every photo write in Merimen: Done must still be pressed on the same version of the names
            driver.guard = lambda: repo.still_final(job["case_id"], case.get("photos_snapshot")) if job["step"] == "phase_b" else True
            driver.relogin_ready = puts_back(cfg, relogin is not None)
            outcome = handle_job(
                job, case, case["photos"], gate=gate, session=session,
                photo_worker=cfg.photo_worker, writes=cfg.live_writes, namer=namer, driver=driver,
            )
            if side_check and job["step"] == "phase_a" and outcome.job_state == "done":
                try:  # Jev page check (plan #103): after Phase A, warn only, never changes the outcome; the lease is kept alive meanwhile
                    outcome.extra_events = list(side_check(case))[:4]
                except Exception:  # noqa: BLE001
                    pass
            if case_guard.mismatched():  # a click, redirect or popup of this job landed on another case (GPR-150-4 G3)
                raise case_guard.CaseMismatch("case_mismatch")
            for step in milestones_after(job["step"], outcome, saved=cfg.live_writes):
                shoot(step)
        except case_guard.CaseMismatch:
            # a step tab went (or was about to go) to ANOTHER Merimen case. Never retried by itself
            case_guard.trip("case_mismatch")
            outcome = _case_mismatch()
            shoot("failed")
        except case_guard.HomeTabWrite as e:
            print(f"{threading.current_thread().name} job {job.get('id')} home_tab_write: {e}", file=sys.stderr, flush=True)
            case_guard.trip("home_tab_write")
            outcome = Outcome("failed", case_status="waiting_user", error="home_tab_write",
                              event="Stopped: a step tried to change the logged-in Merimen tab. Nothing was done on it; a person checks this case")
        except Exception as e:  # noqa: BLE001
            _print_error(job, e)
            if case_guard.mismatched():  # the step failed AFTER a click or redirect took its tab to another case: that case decides
                case_guard.trip("case_mismatch")
                outcome = _case_mismatch()
            else:
                # review r7: the crash line only when the job is given up, as RECLAIM_SQL: on a requeue the SAME job row runs again,
                # and a later stop of that row would make the website read the mended crash as ours (delete + refund of a worked case)
                last = job["attempts"] >= max_tries(job["step"])
                again = f"Phase {job['step'][-1].upper()} interrupted (something broke on our side). It runs again by itself." if job["step"] in ("phase_a", "phase_b") else None
                outcome = Outcome("failed" if last else "requeue", error="worker error", event=WORKER_ERROR if last else again)
            if job["step"] in ("phase_a", "phase_b", "checks"):
                shoot("failed")
    finally:
        case_guard.stop()
        keeper.__exit__(None, None, None)
        progress.end(job["id"])
        if forget_files:  # the job is over, done or failed: its own downloaded files leave this machine
            try:
                forget_files(job["case_id"], job["id"])
            except Exception:  # noqa: BLE001  (the hourly sweep takes what is left)
                pass
    _at("session_check")
    outcome = check_session_after(cfg, repo, job, outcome, inspect=inspect, page_for=page_for or getattr(driver, "page_for", None), now=now,
                                  relogin_ready=relogin is not None, seen_login=login_seen.seen())
    _at("apply")
    apply_outcome(repo, job, outcome, cfg.worker_id)
    return job["step"]


def apply_outcome(repo, job: dict, outcome, worker_id: str, *, tries: int = 4, sleep=time.sleep) -> None:
    """repo.apply, sent again when the database call dropped and the job row shows the batch did not land (one transaction: the row
    is still running under this worker). Without this, one lost answer left a finished phase `running` for the whole lease and then
    ran it again in Merimen (review 2026-12-18)."""
    for i in range(tries):
        try:
            # every send carries the "still ours" guard (review r5): a first send given up by its deadline can still reach the
            # database after the second one landed, and without the guard its inserts (timeline, the next phase's job) ran twice
            repo.apply(job, outcome, guard=worker_id)
            return
        except DbError:
            still = getattr(repo, "still_mine", None)
            if still is None or i == tries - 1:
                raise
            sleep(2.0 * (i + 1))
            # never send the batch again without a clear "the row is still ours": its inserts (the next phase's job, the timeline
            # lines) have no guard of their own. A lost answer here raises, and the lease takes the row back.
            if not still(job["id"], worker_id):
                return  # the batch landed; only its answer was lost
