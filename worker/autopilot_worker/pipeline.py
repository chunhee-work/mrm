"""One job in, one outcome out. Merimen steps dry-run first. Save runs only when writes are on."""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field

from . import learning, photo_sync, step2_run
from .jobs import PHOTO_TRIES
from .photos import ModelError
from .case_lines import EVENT_MAX, completion_line, took
from .plan import plan_case, steps_for


@dataclass
class DriveResult:
    ok: bool
    fatal: bool = False
    error: str | None = None
    case_id: str | None = None
    ext_id: str | None = None
    total_rm: str | None = None
    minutes: str = "0"
    line: str | None = None  # one English line for the case's timeline: why it stopped, or what the dry run checked
    partial: bool = False  # saved, but only the first step of the phase is automated (the case was created; the rest is not ported yet)
    pending_doc: str | None = None  # the bundle lacks a document the step needs: the case waits for the user to upload it (owner 2026-11-29)
    created_line: str | None = None  # the create's own line (car model, guesses) of the run that made the case, kept on every outcome
    done: dict = field(default_factory=dict)  # what Phase A finished, for the playbook 09 completion line: {"report": bool, "docs": int}


class _NoMerimenPhotos:
    """The default: Merimen's photo list cannot be read and nothing can be written. A dry run still records what it would do."""

    def labels(self, case):
        return None

    def upload(self, case, plan, chunks):
        raise photo_sync.NotPorted("upload")

    def relabel(self, case, mapping):
        raise photo_sync.NotPorted("relabel")

    def reorder(self, case, mapping):
        raise photo_sync.NotPorted("reorder")

    def verify(self, case, plan):
        raise photo_sync.NotPorted("verify")


class _NoMerimenStep2:
    """The default: the catalogue cannot be read and nothing can be ticked. A dry run records no plan; a live run stops with "unreadable"."""

    def catalogue(self, case):
        return None

    def apply(self, case, plan):
        raise photo_sync.NotPorted("step2")

    def selected(self, case):
        return None


class Driver:
    jev = None  # Jev (jev.py): may only clear a false alarm in the Step 2 two-way check; None = code rules alone
    step2_reviewer = None  # the AI that reviews the Step 2 plan with the playbook's "step2" files; None = the rule plan stands
    case = None  # set by run_phase: the case being worked (the Merimen create step reads its data)
    progress = None  # set per job: a driver that ports a Merimen step calls progress("create_case") after it
    guard = staticmethod(lambda: True)  # set per job: False once Done was undone or the names changed, asked before every photo write
    # set per job (loop.puts_back): a step that met the login form is a retry, put back after a re-login; off = the old stops
    relogin_ready = False

    def merimen_photos(self, case: dict):
        return _NoMerimenPhotos()

    def merimen_step2(self, case: dict):
        return _NoMerimenStep2()

    def dry_run(self, phase: str, steps: tuple) -> DriveResult:
        return DriveResult(ok=True)

    def save(self, phase: str, steps: tuple) -> DriveResult:
        return DriveResult(ok=False, fatal=True, error="writes_off")


@dataclass
class Outcome:
    job_state: str
    case_status: str | None = None
    event: str | None = None
    error: str | None = None
    enqueue: list[str] = field(default_factory=list)
    merimen_caseid: str | None = None
    merimen_extid: str | None = None
    total_rm: str | None = None
    done: bool = False
    pending_doc: str | None = None
    photo_rows: list[dict] | None = None
    photo_fail: str | None = None
    browser_minutes: str | None = None
    invalidate: bool = False
    partial: bool = False  # the case was made in Merimen but only its first step is automated: claims no later milestone
    verify_state: str | None = None
    photo_log: dict | None = None  # one photo_upload_log row: what the photo step did, or in a dry run would do
    step2_log: dict | None = None  # one step2_log row: the parts + labour plan from the final names, the two-way check, the AI review
    learning: list[dict] | None = None  # the adjuster's final names for the photo model (photo_learning rows)
    # set: the case update and the queued jobs are written only if 完成 is still pressed with this fingerprint (checked in the
    # same transaction as the write, so a name changed after the last check cannot be carried on to checks)
    require_snapshot: str | None = None
    extra_events: list[str] | None = None  # Jev page-check lines (step jev_check); each written once per case, never makes a job fail
    summary: str | None = None  # the playbook 09 completion line, written as its own timeline row after `event`
    created: str | None = None  # the create line of the run that made the case (car model, guesses): its own row, before `event`
    script_lines: list[str] | None = None  # WORKER_MAC_SCRIPTS: what the Mac batch scripts printed for the case, one timeline row each, before `event`
    create_pressed: bool = False  # Create was pressed in Merimen and no case id is known: the store leaves the mark `create_submitted`, once, before `event`
    stale_event: str | None = None  # with require_snapshot: written instead of `event` when 完成 or the names changed meanwhile
    # Merimen logged the worker out during the job (owner 2026-11-28): put back WITHOUT using a try, the session marked for a re-login;
    # the job then goes on from where it stopped (every step skips what Merimen already has). Set only by loop.session_lost_outcome
    session_lost: bool = False
    lost_count: int = 0  # with session_lost: how many logouts of this case so far (the wait before the next claim grows with it)
    # a retry that ends the job (tries used up, or the logout cap) leaves this as the case's error: "photos" for a photo list that
    # could not be read, so Phase B still follows the Done press (a photo-only stop)
    stop_error: str | None = None


def run_phase(phase: str, case: dict, *, writes: bool, driver: Driver) -> Outcome:
    plan = plan_case(
        case_data=case.get("case_data"),
        files=int(case.get("file_count") or 0),
        photos=int(case.get("photo_count") or 0),
        photos_done=bool(case.get("photos_done_at")),
    )
    steps = steps_for(phase, plan)
    driver.case = case
    blocked = [s for s in steps if not s.ok]
    if blocked:
        if any("documents" in s.missing for s in blocked):
            return Outcome("failed", case_status="pending_doc", pending_doc="documents", event="Phase stopped: document missing", error="documents")
        from .create_spec import PLAN_FIELD, pending_doc

        fields = [m for s in blocked for m in s.missing]
        doc = pending_doc("missing_data", ", ".join(PLAN_FIELD[m] for m in fields), case.get("case_data")) if all(m in PLAN_FIELD for m in fields) else None
        if doc:  # plan #178 §3: a field the bundle lacks waits for the document that holds it, never for a person
            plate = str(case.get("plate") or "").upper().replace(" ", "")
            return Outcome("failed", case_status="pending_doc", pending_doc=doc, error="documents", event=f"{plate} pending {doc}".strip())
        miss = ", ".join(blocked[0].missing)[:180]
        return Outcome("failed", case_status="failed", error=f"missing {miss}", event=f"Phase {phase} blocked: {miss}")
    # the photo step: B before the parts (they are chosen from the names Merimen holds), A after the case exists
    desk = case.get("desk")
    merimen = driver.merimen_photos(case)

    def photo_b():
        return photo_sync.phase_b(
            case, desk, case.get("extras") or [], stored_snapshot=case.get("photos_snapshot"),
            phase_a_photos=case.get("phase_a_photos") or [], writes=writes, merimen=merimen, guard=driver.guard,
        )

    def photo_a(c):
        return photo_sync.phase_a(c, desk, writes=writes, merimen=merimen, guard=driver.guard)

    rep = None
    s2 = None
    secs: dict = {}  # id(report) -> seconds its step took: each step line ends with them (speed doc §4)

    def timed(fn, *a, **k):
        t0 = time.monotonic()
        out = fn(*a, **k)
        if out is not None:
            secs[id(out)] = time.monotonic() - t0
        return out

    def ln(x):
        return x.line() + (took(secs[id(x)]) if id(x) in secs else "")

    side: dict = {}  # what Phase B adds to every outcome from here on: the Step 2 log and the learning rows

    def _o(*a, **k):
        return Outcome(*a, **{**side, **k})

    if desk is not None and phase == "B":
        try:
            rep = timed(photo_b)
        except photo_sync.NotPorted:
            return Outcome("done", event=f"Phase {phase} checked. Merimen was not changed.")
        except Exception as e:  # noqa: BLE001
            return Outcome("failed", case_status="waiting_user", error="photos", event=_photo_error(phase, e))
        stop = _photo_stop(phase, rep)
        if stop:
            return stop
        if rep.snapshot:  # the names went through at Done: they are the photo model's learning data (our own database, no Merimen)
            side["learning"] = learning.rows_for(case, desk)
            if rep.mode == "live":  # Merimen now holds these names: log it on every outcome, so a Phase B run again compares with them
                side["photo_log"] = _log(rep)
        try:
            s2 = timed(step2_run.run, case, desk, case.get("extras") or [], writes=writes, merimen=driver.merimen_step2(case), reviewer=driver.step2_reviewer, guard=driver.guard, jev=driver.jev)
        except photo_sync.NotPorted:
            s2 = None
        except Exception as e:  # noqa: BLE001  (the real Select Parts page broke: ticking only adds ticks, a person looks before it runs again)
            code = getattr(e, "code", None) or type(e).__name__
            from . import login_seen

            if code == "unreadable" and login_seen.seen() and driver.relogin_ready:  # a Select Parts page met the login form
                return _o("requeue", error="step2", event=f"Phase {phase} stopped. Merimen logged out on the Select Parts page")
            _step2_print(e)
            if _transient(e):  # the browser or network broke (NCH5773 2026-11-28: the box lost its network): ticking only adds ticks, so try again later
                return _o("requeue", error="step2", stop_error="step2",
                          event=f"Phase {phase} paused. The Select Parts page did not answer ({code}); trying again in a few minutes.")
            return _o("failed", case_status="waiting_user", error="step2",
                      event=f"Phase {phase} stopped. Parts and labour could not be ticked ({code}). Check the Select Parts page in Merimen."[:400])
        if s2 is not None and (s2.plan or not s2.ok):
            side["step2_log"] = s2.row()
        if s2 is not None and not s2.ok:
            ev = f"Phase {phase} stopped. {ln(s2)}"
            if s2.code == "undone":
                return _o("cancelled", event=ev)
            from . import login_seen

            if s2.code == "unreadable" and login_seen.seen() and driver.relogin_ready:  # the Select Parts page showed the login form: try again after a re-login (ticking only adds ticks)
                return _o("requeue", error="step2", event=ev)
            return _o("failed", case_status="waiting_user", error="step2", event=ev)
    dry = driver.dry_run(phase, steps)
    if not dry.ok and dry.pending_doc:  # a dry run that meets a missing document waits for it like a live run
        return _o("failed", case_status="pending_doc", pending_doc=dry.pending_doc, error="documents",
                  event=(dry.line or dry.pending_doc)[:400])  # playbook 00's copy line: "<PLATE> pending <doc>"
    if not dry.ok:
        if dry.fatal and dry.line:  # a case that cannot be entered as it is: say why on the case, wait for the user, never retry by itself
            return _o("failed", case_status="waiting_user", error=dry.error or "dry_run", event=f"Phase {phase} stopped. {dry.line}"[:EVENT_MAX])
        return _o("failed" if dry.fatal else "requeue", error=dry.error or "dry_run", event=f"Phase {phase} dry-run failed. {dry.line or ''}".strip()[:EVENT_MAX])
    if not writes:
        if desk is not None and phase == "A":
            rep = timed(photo_a, case)
        note = (f" {ln(rep)}" if rep and (rep.photos or not rep.ok) else "") + (f" {ln(s2)}" if s2 and s2.plan else "") + (f" {dry.line}" if dry.line else "")
        return _o("done", event=f"Phase {phase} dry-run only. Merimen was not changed.{note}"[:EVENT_MAX], photo_log=_log(rep))
    saved = driver.save(phase, steps)
    if saved.created_line:  # the case was made in this run: its car-model line and guesses reach the timeline whatever stops later
        side["created"] = saved.created_line
    if not saved.ok:
        if saved.error == "step_not_ported":
            # a live photo step already wrote to Merimen: its list stays logged (side), only a dry one is logged here
            live = bool(rep and rep.mode == "live")
            ticked = bool(s2 is not None and s2.mode == "live" and s2.action == "applied")
            if ticked:
                ev = f"Phase {phase}: {ln(s2)}. {saved.line or 'Estimate details are not automated yet.'}"
            elif saved.line:  # the estimate details were saved (nothing new to tick): say so, never "not saved"
                ev = f"Phase {phase}: {saved.line}"
            else:
                ev = f"Phase {phase} checked. Merimen was not saved" + (" (photos were relabelled)." if live and side.get("photo_log") else ".")
            return _o("done", event=ev[:EVENT_MAX],
                      **({} if live else {"photo_log": _log(rep)}))
        if saved.pending_doc:  # not a question for a person: the case waits for this document, then intake runs again
            return _o("failed", case_status="pending_doc", pending_doc=saved.pending_doc, error="documents",
                      event=(saved.line or saved.pending_doc)[:EVENT_MAX], browser_minutes=saved.minutes if saved.case_id else None,
                      summary=completion_line(saved.case_id, saved.done, None) if saved.case_id else None,
                      **({"merimen_caseid": saved.case_id, "merimen_extid": saved.ext_id} if saved.case_id else {}))
        if saved.fatal and saved.line:
            # "checks": Merimen was saved, but a check the owner set before submitting failed: the list waits for a person
            lead = f"Phase {phase}:" if saved.error == "checks" else f"Phase {phase} not saved."
            return _o("failed", case_status="waiting_user", error=saved.error or "save", event=f"{lead} {saved.line}"[:EVENT_MAX])
        if saved.error == "create_busy":  # another case's create held the one-at-a-time lock: nothing was done, try again soon
            return _o("requeue", error="create_busy", event="Waiting for another case to be created in Merimen first")
        why = f". {saved.line}" if saved.line and saved.error in ("docs", "estimate") else ""  # the case exists: say what is left
        return _o("failed" if saved.fatal else "requeue", error=saved.error or "save", event=f"Phase {phase} not saved{why}"[:EVENT_MAX])
    if phase == "A" and saved.partial:
        # the case exists in Merimen (made now, or by an earlier run: nothing is made twice). Its number is stored so no second case is made.
        # After the create come the Adjuster Report and the documents (done by the driver, in `saved.line`) and the photos here.
        existed = bool(case.get("merimen_caseid"))
        done_case = {**case, "merimen_caseid": saved.case_id or case.get("merimen_caseid"), "merimen_extid": saved.ext_id or case.get("merimen_extid")}
        if desk is not None:
            try:
                rep = timed(photo_a, done_case)
            except photo_sync.NotPorted:
                rep = None
            except Exception as e:  # noqa: BLE001
                return _o("failed", case_status="waiting_user", error="photos", event=_photo_error(phase, e), merimen_caseid=saved.case_id, merimen_extid=saved.ext_id)
            stop = _photo_stop(phase, rep) if rep else None
            if stop:
                stop.merimen_caseid, stop.merimen_extid = saved.case_id, saved.ext_id
                stop.created = side.get("created")
                return stop
        photo_note = f" {ln(rep)}" if rep and (rep.photos or not rep.ok) else ""
        tail = ""
        summary = completion_line(saved.case_id or case.get("merimen_caseid"), saved.done, rep)
        if existed:
            # a case still in Phase A (the run that made it was cut off, e.g. Merimen logged out after the create): it moves on as
            # after a first create; a case already further along keeps its status
            moves = case.get("status") == "phase_a"
            nxt = ("phase_b" if case.get("photos_done_at") else "waiting_user") if moves else None
            return _o("done", event=f"The case already exists in Merimen, nothing was made again. {saved.line or ''}{photo_note}{tail}".strip()[:EVENT_MAX],
                      partial=True, photo_log=_log(rep), case_status=nxt, enqueue=(["phase_b"] if nxt == "phase_b" else []), summary=summary)
        return _o(
            "done", case_status=("phase_b" if case.get("photos_done_at") else "waiting_user"), partial=True,
            enqueue=(["phase_b"] if case.get("photos_done_at") else []),  # 完成 was already pressed: Phase B still gets its turn
            event=("Case created in Merimen. " + (f"{saved.line}. " if saved.line else "") + photo_note.strip() + tail)[:EVENT_MAX], created=None,
            merimen_caseid=saved.case_id, merimen_extid=saved.ext_id, browser_minutes=saved.minutes, photo_log=_log(rep), summary=summary,
        )
    if phase == "A":
        if desk is not None:
            try:
                rep = timed(photo_a, {**case, "merimen_caseid": saved.case_id or case.get("merimen_caseid"), "merimen_extid": saved.ext_id or case.get("merimen_extid")})
            except photo_sync.NotPorted:
                rep = None
            except Exception as e:  # noqa: BLE001
                return _o("failed", case_status="waiting_user", error="photos", event=_photo_error(phase, e), merimen_caseid=saved.case_id, merimen_extid=saved.ext_id)
            stop = _photo_stop(phase, rep) if rep else None
            if stop:
                return stop
        nxt = "phase_b" if case.get("photos_done_at") else "waiting_user"
        extra = ["phase_b"] if case.get("photos_done_at") else []
        suffix = f". {ln(rep)}" if rep and (rep.photos or not rep.ok) else ""
        return _o(
            "done", case_status=nxt, enqueue=extra, event="Phase A saved" + suffix,
            merimen_caseid=saved.case_id, merimen_extid=saved.ext_id, browser_minutes=saved.minutes, photo_log=_log(rep),
            summary=completion_line(saved.case_id or case.get("merimen_caseid"), saved.done, rep),
        )
    suffix = (f". {ln(rep)}" if rep and (rep.photos or not rep.ok) else "") + (f". {ln(s2)}" if s2 and s2.plan else "")
    # The web app's naming desk locks a case once its `checks` job is queued, running, paused or done (web/src/lib/photos/server.ts,
    # CHECKS_QUEUED), and while the case is checking or done: queue `checks` only here, after the final names are saved.
    return _o(
        "done", case_status="checking", event="Checking" + suffix, enqueue=["checks"],
        total_rm=saved.total_rm, browser_minutes=saved.minutes, photo_log=_log(rep),
        # the adjuster may change a name (or undo 完成) while Step 2 and the save run: the move to checks is written only if 完成 is
        # still pressed on the same names, checked by the database in the same write; otherwise Merimen holds the old names and
        # the case waits for 完成, which queues a new Phase B with the new names (at once if it was already pressed again)
        require_snapshot=case.get("photos_snapshot") if desk is not None else None,
        stale_event="Phase B saved, but the names changed meanwhile. A new Phase B runs once 完成 is pressed on the new names" + suffix,
    )


def _transient(e: Exception) -> bool:
    """A broken browser call or network, not a page that said no: Playwright's own Error / TimeoutError (Step2Error is ours and has a code)
    or an OSError (timeout, refused, reset). These are tried again with the job's normal tries; after the last one the case waits."""
    if getattr(e, "code", None) or isinstance(e, (FileNotFoundError, PermissionError, IsADirectoryError, NotADirectoryError)):
        return False  # a missing or locked file of ours is no network break: stop at once
    if isinstance(e, (OSError, TimeoutError, ConnectionError)):
        return True
    if not type(e).__module__.startswith("playwright"):
        return False
    if type(e).__name__ in ("TimeoutError", "TargetClosedError"):
        return True
    # the base Error is also a script error inside the page (a changed layout): only a closed browser or a lost connection counts
    return type(e).__name__ == "Error" and bool(_BROKE.search(str(e)))


_BROKE = re.compile(r"has been closed|Target closed|Timeout \d+ms exceeded|net::ERR_|Execution context was destroyed|Connection closed|Browser closed", re.I)


def _step2_print(e: Exception) -> None:
    """One scrubbed stderr line, so the next stop on the Select Parts page shows why (it used to show only the class name)."""
    try:
        import os
        import sys
        import traceback

        from .loop import _scrub

        frames = traceback.extract_tb(e.__traceback__)[-3:]
        where = " < ".join(f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in reversed(frames))
        print(f"step2 {type(e).__name__} msg={_scrub(str(e))} at {where}"[:600], file=sys.stderr, flush=True)
    except Exception:  # noqa: BLE001  (the log line never changes the outcome)
        pass


def _photo_error(phase: str, e: Exception) -> str:
    """A photo write that broke half way is never retried by itself (a retry could store a photo twice): a person looks at Merimen's list."""
    code = getattr(e, "code", None) or type(e).__name__
    return f"Phase {phase} stopped. The photo step failed ({code}). Check the photo list in Merimen by hand before anything is run again."[:400]


def _log(rep):
    return rep.row() if rep is not None and (rep.photos or not rep.ok) else None


def _photo_stop(phase: str, rep) -> "Outcome | None":
    """A photo step that must not go on: the names are no longer final (job cancelled, a new Phase B follows the next Done), Merimen cannot be
    read (try again later), or Merimen does not match the plan (stop for a hand fix, say so on the case)."""
    if rep is None or rep.ok:
        return None
    event = f"Phase {phase} stopped. {rep.line()}"
    row = rep.row()
    if rep.code in ("edited", "undone"):
        return Outcome("cancelled", event=event, photo_log=row)
    if rep.code == "unreadable":
        return Outcome("requeue", event=event, stop_error="photos")
    return Outcome("failed", case_status="waiting_user", error="photos", event=event, photo_log=row)


def handle_job(job: dict, case: dict, photos: list[dict], *, gate: str, session: str, photo_worker: bool, writes: bool, namer, driver: Driver, login_result: str = "connected", cred_blocked: bool = False) -> Outcome:
    step = job["step"]
    from . import mac_phase as _mp

    # on the Mac-script path a checks job needs no login: a blocked login or an OTP never parks it (egm-mac r20-r23)
    login_steps = ("phase_a", "phase_b") if _mp.enabled() else ("phase_a", "phase_b", "checks")
    if step in login_steps and (cred_blocked or login_result in ("bad_credentials", "locked", "unknown")):
        from .login_page import finish_verify
        kind = login_result if login_result in ("bad_credentials", "locked") else "bad_credentials"
        decided = finish_verify(kind)
        return Outcome("paused", case_status="waiting_user", event=decided["event"], invalidate=True, verify_state=decided["verify_state"])
    if step in login_steps and login_result == "otp":
        from .login_page import EVENT_OTP
        return Outcome("hold", case_status="waiting_user", event=EVENT_OTP)
    if step == "checks":
        from . import mac_phase

        # MAC mode: the scripts did the checks in Phase B; this job only marks the case finished, so it needs no Merimen login
        # (owner 2026-11-30: log in only when a job needs Merimen).
        if not mac_phase.enabled() and (gate != "ready" or session != "connected"):
            return Outcome("requeue")
        # owner 2026-12-05: the case's customer files leave the Mac mini as soon as it is finished; also after a rollback of the
        # switch (a case the scripts started keeps its batch folder until done), so not only when the switch is on (egm-mac r6)
        try:
            mac_phase.purge(case)
        except Exception:  # noqa: BLE001  (never keeps the case from being marked done)
            pass
        return Outcome("done", case_status="done", done=True, event="Case finished")
    if step in ("phase_a", "phase_b"):
        if gate != "ready":
            return Outcome("requeue")
        if session != "connected":
            # the worker logs in again by itself (owner: automatic re-login): a wait, not a try, and nothing asks the user (egm-mac r13)
            from .store import SESSION_WAIT

            return Outcome("requeue", error=SESSION_WAIT, event="Waiting for Merimen to be logged in again on the worker")
        if step == "phase_b" and not case.get("photos_done_at"):
            return Outcome("requeue")
        from . import mac_phase

        if mac_phase.enabled():  # owner 2026-11-29: the worker runs the Mac batch scripts; off = the worker's own steps
            return mac_phase.run("A" if step == "phase_a" else "B", case, writes=writes, driver=driver)
        return run_phase("A" if step == "phase_a" else "B", case, writes=writes, driver=driver)
    if step == "intake":
        if case.get("status") == "pending_doc":
            return Outcome("done", event="Intake stopped: documents still missing")
        if case.get("status") != "phase_a":
            return Outcome("requeue")
        extra = ["photo_model"] if case.get("photo_count") and photo_worker else []
        extra.append("phase_a")
        return Outcome("done", event="Files ready for Phase A", enqueue=extra)
    if step == "photo_model":
        if not photo_worker:
            # the website queued it, so the website has PHOTO_WORKER=on and this worker does not: say so (Retry, owner email)
            return Outcome("failed", photo_fail="worker: photo model off on this worker", event="Photo model failed")
        # a run that gave no name at all is tried again by itself (owner 2026-12-22): the photos stay waiting and the desk goes on saying
        # that they are being named; only the last try marks them failed, with the desk's Retry
        again = int(job.get("attempts") or PHOTO_TRIES) < PHOTO_TRIES
        try:
            rows = namer(photos, case_vehicle(case))
        except ModelError as e:
            if again:
                return Outcome("requeue")
            waits = any(p.get("waiting", True) and not p.get("by_hand") for p in photos) or not photos
            return Outcome("failed", photo_fail=f"worker: {str(e)[:160]}", event="Photo model failed" if waits else "Photo model failed, names kept")
        rev = next((str(r.get("model_rev")) for r in rows if r.get("model_rev")), "unknown")
        if not rows:  # every photo already has this model's name
            return Outcome("done", photo_rows=rows, event="")
        # judged on the photos whose shown name is the model's (not the adjuster's: those only get the model's name as "Was")
        by_hand = {p.get("id") for p in photos if p.get("by_hand")}
        had_name = {p.get("id") for p in photos if not p.get("waiting", True)}  # Claude's name already (or the adjuster's)
        mine = [r for r in rows if r.get("id") not in by_hand]
        if not mine:  # only photos the adjuster named by hand: nothing to report
            return Outcome("done", photo_rows=rows, event="")
        waiting = [r for r in mine if r.get("id") not in had_name]
        if not any(not r.get("failed") for r in mine):
            # nothing came back: with photos waiting the model did not run (Retry, email); else every photo already had a name (Claude's),
            # the model could not replace them, and those names stay (no Retry to press)
            if again:
                return Outcome("requeue")
            return Outcome("failed", photo_rows=rows, event="Photo model failed" if waiting else "Photo model failed, names kept")
        # the model ran (some names came back): the photos it could not name are marked failed on their own (Retry for those, no email)
        return Outcome("done", photo_rows=rows, event=f"Photos named by the on-site model (rev {rev[:12]})")
    return Outcome("failed", error="unknown step", event="Unknown job")


def case_vehicle(case: dict) -> str:
    """The car model the photo model and the naming rules use: the case's car_model (the read copies the registration card's model
    there, and a correction wins, as on the website), else the card's model (case_data.client_vehicle.model), written the way the
    Mac passes it (owner 2026-12-01): "PERODUA / MYVI 1.5 SE (MANUAL)" becomes "PERODUA MYVI 1.5 SE (MANUAL)" (the " / " goes)."""
    cv = (case.get("case_data") or {}).get("client_vehicle") or {}
    own = str(case.get("car_model") or "").strip()
    if own.upper() == "OTHER":
        own = ""
    v = (own or str((cv.get("model") if isinstance(cv, dict) else "") or "")).strip()
    return " ".join(re.sub(r"\s+/\s+", " ", v).split())[:120]


def followup_steps(case: dict, jobs: list[dict], *, writes: bool, photo_worker: bool = False) -> list[str]:
    """photo_model for photos still without a name; phase_b after the desk is done; the first phase_a for a case the web read (its
    intake job closed by the web); a second phase_a only once writes are allowed and the first pass did not save."""
    open_steps = {j["step"] for j in jobs if j["state"] in ("queued", "running")}
    out = []
    # owner 2026-12-01: the on-site model names every case's photos. The web queues it after its read; this repairs a case that never
    # had one (read before the change, or the web's queue call failed). Not after a failed or finished run: the case's Retry does that,
    # so a model that keeps failing is not started again every pass. Not after 完成 (the names are final then).
    if (
        photo_worker and int(case.get("waiting_photos") or 0) > 0 and not case.get("photos_done_at")
        and not any(j["step"] == "photo_model" for j in jobs)
    ):
        out.append("photo_model")
    # one Phase B per Done press: due when the newest Done is later than the newest phase_b job, whatever state that job ended in.
    # Undo + Done again (also after a hand fix in Merimen) is a new press and queues a new one; a finished, failed or cancelled job is not
    # re-queued by itself. The snapshot is only the guard inside the step (photo_sync.phase_b), never what decides "due".
    b_jobs = [j for j in jobs if j["step"] == "phase_b"]
    newest = max((j.get("created_epoch") for j in b_jobs if j.get("created_epoch") is not None), default=None)
    done_at = case.get("done_epoch")
    due = not b_jobs or (newest is not None and done_at is not None and done_at > newest)
    # Phase A must have got past its documents and report: a Phase A that stopped for a person there (a document set cut off, a case
    # logged out too often, a report that did not save) also leaves the case waiting_user, and Phase B on top of it could end "ready
    # to submit" with documents missing. A Phase A that stopped only on its PHOTOS (error "photos...") still lets Phase B upload or
    # fix them with the final names, as before. To go on after a hand fix: put that same phase_a job back (worker/README.md, 放行)
    a_jobs = sorted((j for j in jobs if j["step"] == "phase_a"), key=lambda j: j.get("created_epoch") or 0.0)
    last_a = a_jobs[-1]["state"] if a_jobs else "done"
    # a Phase B already made after that Phase A was let through then (its own stop has since overwritten cases.error): Undo +
    # Done again still gets a new Phase B
    b_after_a = bool(a_jobs) and any((j.get("created_epoch") or 0.0) > (a_jobs[-1].get("created_epoch") or 0.0) for j in b_jobs)
    a_done = last_a == "done" or (last_a not in ("queued", "running")
                                  and (b_after_a or str(case.get("error") or "").startswith("photos")))
    if (
        a_done
        and case.get("status") in ("waiting_user", "phase_b")
        and case.get("photos_done_at")
        and case.get("photos_snapshot") is not None  # Done and its snapshot are two writes: never start in the gap (nor before migration 0010)
        and "phase_b" not in open_steps
        and due
    ):
        out.append("phase_b")
    # The web read the documents itself and closed the intake job (web scan-case.ts `closeIntakeJobs`, B15), so the worker's intake
    # step, which used to queue Phase A, never runs. A read case (status phase_a) that has never had a Phase A job gets one here.
    # Not while an intake job is still open: the web sets phase_a before it closes the intake job, and a worker intake queues its own
    # Phase A, so both paths together would make two.
    if (
        case.get("status") == "phase_a" and not case.get("merimen_caseid")
        and not any(j["step"] == "phase_a" for j in jobs) and "intake" not in open_steps
    ):
        out.append("phase_a")
        return out
    # A Phase A that stopped for a document (pending_doc): the upload sets the case back to `uploaded`, the web reads it again and closes
    # the new intake job, so a Phase A job is already there and the rule above does not fire. New files after the last Phase A (an
    # intake job newer than it) queue Phase A again, also when the Merimen case already exists (it then goes on from the report).
    last_intake = max((j.get("created_epoch") or 0.0 for j in jobs if j["step"] == "intake"), default=None)
    if (
        case.get("status") == "phase_a" and a_jobs and last_intake is not None
        and last_intake > (a_jobs[-1].get("created_epoch") or 0.0)
        and not open_steps & {"phase_a", "intake"}
    ):
        out.append("phase_a")
        return out
    dry_done = any(j["step"] == "phase_a" and j["state"] == "done" for j in jobs)
    only = os.environ.get("MERIMEN_CREATE_ONLY_CASE") or ""  # the supervised first live case: the others stay tested, not re-run for ever
    if writes and case.get("status") == "phase_a" and not case.get("merimen_caseid") and dry_done and "phase_a" not in open_steps \
            and (not only or str(case.get("id")) == only):
        out.append("phase_a")
    return out
