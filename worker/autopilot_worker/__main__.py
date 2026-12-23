"""Process entry. A missing Chrome or a refused save is a status, not a crash loop that prints secrets."""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import replace
import sys
import threading
import time

from . import alerts as _alerts
from . import chrome_ports
from . import host_stats
from .config import Config, account_for, older_way_lines  # noqa: F401  (tests import it from here)
from .case_lines import took
from .pipeline import Driver
from .loop import _at, housekeeping, run_job, tick, tick_error_line
from .photos import (ModelError, apply_name_rules, ensure_weights, model_revision, names_for_photos, parse_predict_stdout, predict_command,
                     load_rules, predict_env, predict_slot, predict_timeout)
from .store import PgRepo
from .db import DbError


# Making a NEW case in Merimen (duplicate warnings, the workshop popup, the "Next pressed" mark) runs one at a time in this process,
# also with WORKER_SLOTS > 1. Every later step works on its own case by its Merimen case id, in its own tab.
_CREATE_LOCK = __import__("threading").Lock()
CREATE_WAIT = 600.0  # a create that finds another still running after this long goes back to the queue (nothing done in Merimen yet)


def _live_create(case) -> bool:
    """save("A") would really create in Merimen (the same switches save() reads). Off: no create runs, so `no_create` may end now."""
    if os.environ.get("MERIMEN_WRITES") != "on" or os.environ.get("WORKER_SUBMIT") != "on" or os.environ.get("MERIMEN_DRYRUN") == "on":
        return False
    only = os.environ.get("MERIMEN_CREATE_ONLY_CASE") or ""
    return not (only and str((case or {}).get("id")) != only)


class _CdpDriver(Driver):
    """Phase A step 1 (create the case) is real: a dry run fills the create form without saving it (MERIMEN_DRYRUN=on), a live save needs
    MERIMEN_WRITES=on and WORKER_SUBMIT=on. Every other save step is still "not ported" and changes nothing in Merimen."""

    def __init__(self, script: str, page_for=None):
        self.script = script
        self.page_for = page_for or (lambda _org: None)
        self.profile = lambda: None  # set per job (loop.tick): the user's manager and adjuster
        self.workshop = lambda _lock: None  # set per job: the case's workshop; True locks it (claim), False only looks (peek)
        self.record = None  # set per job: writes the Merimen case number the moment the case exists
        self.marks = None  # set per job: returns the "Next was pressed" marks (PgRepo.create_marks); only asked for a live save

    def _create(self, live: bool):
        from .create_step import run_create_step

        return run_create_step(self.case or {}, profile=self.profile, workshop=self.workshop, page_for=(lambda org: self.page_for(org, strict=True)) if getattr(self, 'strict_tabs', True) and live is not None else self.page_for, live=live, progress=self.progress, record=self.record, marks=self.marks() if live and self.marks else None,
                               remember_place=getattr(self, "remember_place", None))

    def _workshop_with_place(self):
        """The case's workshop plus the "<name>, <town>" the create step read from Merimen's Lookup row (Inspected At, owner 2026-11-29)."""
        w = self.workshop(False)
        place = getattr(self, "workshop_place", None)
        if w and place:
            try:
                got = place()
            except Exception:  # noqa: BLE001
                got = None
            from .create_step import FOR_WS
            from .merimen_create import norm

            place_text, _, made_for = (got or "").partition(FOR_WS)
            if place_text and made_for and norm(made_for) == norm(str(w.get("name") or "")):  # still the workshop the case was made with
                w = {**w, "place": place_text}
        return w

    def merimen_photos(self, case: dict):
        """The real photo step (merimen_photos.py) when a logged-in tab exists; the "not ported" default otherwise. Reads are always safe;
        photo_sync only writes with writes on."""
        page = self.page_for(case.get("org_id") or "", strict=True) if case.get("org_id") else None
        if page is None:
            return super().merimen_photos(case)
        from .merimen_photos import RealPhotos

        local = {d["id"]: d.get("local") for d in (case.get("desk") or [])}
        return RealPhotos(page, lambda pid: local.get(pid))

    def merimen_step2(self, case: dict):
        """The real Select Parts adapter (merimen_step2.py) for a case that exists in Merimen; the default (reads nothing) otherwise."""
        if not (case.get("org_id") and case.get("merimen_caseid") and case.get("merimen_extid")):
            return super().merimen_step2(case)
        only = os.environ.get("MERIMEN_CREATE_ONLY_CASE") or ""
        if only and str(case.get("id")) != only:  # the supervised first live case: every other case is left alone in Phase B too
            return super().merimen_step2(case)
        if self.page_for(case["org_id"], strict=True) is None:
            return super().merimen_step2(case)
        from .merimen_step2 import RealStep2

        return RealStep2(lambda: self.page_for(case["org_id"], strict=True))

    def _docs(self, writes: bool, case_id, ext_id):
        """Documents of Phase A (merimen_docs.py): the plan in a dry run (read-only when the case already exists), the upload when writes are on."""
        from .merimen_docs import run_docs

        case = self.case or {}
        cid, ext = case_id or case.get("merimen_caseid"), ext_id or case.get("merimen_extid")
        page = self.page_for(case.get("org_id") or "", strict=True) if (cid and ext) else None
        if cid and not ext and writes:
            from .merimen_docs import DocReport

            return DocReport(ok=False, code="no_ext", note="the Merimen ext id is not stored")
        if cid and ext and page is None:
            from .merimen_docs import DocReport

            return DocReport(ok=False, code="no_tab", planned=0)
        return run_docs(page, case, str(cid or ""), str(ext or ""), writes=writes)

    def _report(self, live: bool, case_id, ext_id):
        """Phase A step 2, the Adjuster Report (merimen_report.py): filled and read back in a dry run, saved when writes are on.
        Returns (ok, retry, line). Only for a case that exists in Merimen (its case id AND ext id are stored)."""
        from .create_spec import SpecError
        from .merimen_report import MerimenReport
        from .report_spec import build_report

        case = self.case or {}
        self.report_pending = None
        cid, ext = case_id or case.get("merimen_caseid"), ext_id or case.get("merimen_extid")
        if not cid:
            return True, False, "Adjuster Report: after the case is made"
        try:
            names = [d.get("final_name") or d.get("model_name") or "" for d in (case.get("desk") or [])]
            veh = (case.get("case_data") or {}).get("client_vehicle") or {}
            want = tuple(k for k in ("colour", "odometer") if not veh.get(k))
            if want and getattr(self, "fetch_bytes", None):
                from . import jev_colour  # owner 2026-11-27: Jev reads the colour from one overview photo; 2026-11-29: the odometer from the dashboard photo

                veh = {**veh, **jev_colour.read(getattr(self, "jev", None), case, self.fetch_bytes, want=want)}
            D = build_report(case.get("case_data"), case_id=str(cid), ext_id=str(ext or ""), workshop=self._workshop_with_place(), photo_names=names,
                             extras={"colour": veh.get("colour") or "", "colour_conf": veh.get("colour_conf"), "odometer": veh.get("odometer") or ""})
            prof = self.profile() or {}
            D["manager"], D["adjuster"] = prof.get("manager") or "", prof.get("adjuster") or ""
        except SpecError as e:
            from .create_spec import pending_doc

            doc = pending_doc(e.code, e.detail, case.get("case_data")) if e.code == "missing_data" else None
            if doc:  # plan #178 §3: a field the bundle lacks waits for its document (playbook 00 copy line), never for a person
                self.report_pending = doc
                return False, False, f"{str(case.get('plate') or '').upper().replace(' ', '')} pending {doc}".strip()
            # colour_unknown with no Jev answer at all (Jev down): tried again like any passing failure (plan #178 §3)
            retry = e.code == "colour_unknown" and not veh.get("colour_final")
            return False, retry, f"Adjuster Report not filled: {e.code}" + (f" ({e.detail})" if e.detail else "")
        page = self.page_for(case.get("org_id") or "", strict=True)
        if page is None:
            return False, True, "Adjuster Report: no logged-in Merimen tab"
        run = MerimenReport(page)
        try:
            res = run.save(D) if live else run.fill(D)
        finally:
            run.close()
        retry = res.code in ("not_logged_in", "report_not_open", "report_error")
        if live:
            return res.saved, retry, ("Adjuster Report saved" if res.saved else "Adjuster Report not saved") + (f": {res.line()}" if res.line() else "")
        return (res.ok or res.code == "report_not_ready"), retry, "Adjuster Report filled, not saved" + (f": {res.line()}" if res.line() else "")

    def dry_run(self, phase: str, steps: tuple):
        from .pipeline import DriveResult

        # MERIMEN_DRYRUN=on fills Merimen's create form without saving it. While it is on nothing is ever saved (see save).
        if phase == "A" and os.environ.get("MERIMEN_DRYRUN") == "on":
            res = self._create(False)
            from .pool import create_done

            create_done()  # the form was only filled, never saved: the next create may be claimed beside the rest of this one
            if res.ok:
                if (self.case or {}).get("merimen_caseid"):  # the case exists: its report can be filled and read back (never saved here)
                    t0 = time.monotonic()
                    ok, retry, line = self._report(False, None, None)
                    line += took(time.monotonic() - t0)
                    res.line = ((res.line + "; ") if res.line else "") + line
                    if not ok and getattr(self, "report_pending", None):
                        return DriveResult(ok=False, fatal=True, error="documents", pending_doc=self.report_pending, line=line.rsplit(" (", 1)[0])
                    if not ok:
                        res.ok, res.fatal, res.error = False, not retry, "report"
                        return res
                t0 = time.monotonic()
                d = self._docs(False, None, None)
                res.line = ((res.line + "; ") if res.line else "") + d.line() + took(time.monotonic() - t0)
            return res
        if phase == "B" and os.environ.get("MERIMEN_DRYRUN") == "on":
            est = self._estimate()
            if est is not None:  # read-only: what the estimate details step would set (the parts are not ticked in a dry run)
                return DriveResult(ok=True, line=est.read(self.case or {}).line())
        if phase == "A" and not _live_create(self.case):
            from .pool import create_done

            create_done()  # save() creates nothing (writes off, or another case is the supervised one): the next create may be claimed
        return DriveResult(ok=True)

    def _estimate(self):
        """The estimate details adapter (merimen_estimate.py) for a case that exists in Merimen and has a strict logged-in tab; None otherwise."""
        case = self.case or {}
        if not (case.get("org_id") and case.get("merimen_caseid") and case.get("merimen_extid")):
            return None
        only = os.environ.get("MERIMEN_CREATE_ONLY_CASE") or ""
        if only and str(case.get("id")) != only:
            return None
        if self.page_for(case["org_id"], strict=True) is None:
            return None
        from .merimen_estimate import MerimenEstimate

        return MerimenEstimate(lambda: self.page_for(case["org_id"], strict=True))

    def save(self, phase: str, steps: tuple):
        """`_save`, with the create line of a case made in this run carried on whatever comes back (plan #178 §1: the car-model line
        and the create's guesses are said on the case even when the report, documents or photos stop after it)."""
        self._created = None
        out = self._save(phase, steps)
        if self._created and out is not None and not out.created_line:
            out.created_line = self._created
        return out

    def _save(self, phase: str, steps: tuple):
        from .pipeline import DriveResult

        if os.environ.get("MERIMEN_WRITES") != "on" or os.environ.get("WORKER_SUBMIT") != "on" or os.environ.get("MERIMEN_DRYRUN") == "on":
            return DriveResult(ok=False, error="step_not_ported")
        if phase == "A":
            only = os.environ.get("MERIMEN_CREATE_ONLY_CASE") or ""
            if only and str((self.case or {}).get("id")) != only:  # the supervised first live create: every other case is left alone
                return DriveResult(ok=False, error="step_not_ported")
            if int(os.environ.get("ORG_CONCURRENCY") or "1") > 1 and int(os.environ.get("WORKER_SLOTS") or "1") <= 1:
                # several worker PROCESSES may each create for one org: refused as before (the lock below only holds inside one process)
                return DriveResult(ok=False, fatal=True, error="concurrency_unsafe", line="Creating cases in Merimen needs ORG_CONCURRENCY=1 without WORKER_SLOTS; set it and restart the worker")
            # one live create at a time (plan #150, Grok G1); the report, documents and photos after it run side by side. The claim
            # takes no second create while one runs; one that still meets it waits at most CREATE_WAIT, then tries again later
            # a Phase A that already has its Merimen case (a re-run from the report on) never waits for the lock
            new = not (self.case or {}).get("merimen_caseid")
            if new and not _CREATE_LOCK.acquire(timeout=CREATE_WAIT):
                return DriveResult(ok=False, error="create_busy", line="Another case is still being created in Merimen; this one tries again shortly")
            try:
                res = self._create(True)  # step 1 of Phase A
            finally:
                if new:
                    _CREATE_LOCK.release()
                from .pool import create_done

                create_done()  # the claim may take the next create now; this job's report, documents and photos run beside it
            if new and res.ok and res.case_id:
                self._created = res.line or None
            if res.ok and (res.case_id or (self.case or {}).get("merimen_caseid")):
                t0 = time.monotonic()
                ok, retry, line = self._report(True, res.case_id, res.ext_id)  # step 2: the Adjuster Report (playbook order: before documents)
                line += took(time.monotonic() - t0)  # the seconds of this step only (speed doc §4)
                res.line = ((res.line + "; ") if res.line else "") + line
                res.done["report"] = bool(ok)
                if not ok and getattr(self, "report_pending", None):  # the case exists; it waits for the document, then goes on
                    return DriveResult(ok=False, fatal=True, error="documents", pending_doc=self.report_pending, line=line.rsplit(" (", 1)[0],
                                       case_id=res.case_id, ext_id=res.ext_id, done=res.done, minutes=res.minutes)
                if not ok:  # the case number is already stored: the next run skips the create and starts at the report
                    return DriveResult(ok=False, fatal=not retry, error="report", line=res.line, case_id=res.case_id, ext_id=res.ext_id)
                t0 = time.monotonic()
                d = self._docs(True, res.case_id, res.ext_id)  # step 2: the documents (skips what Merimen already has)
                res.line = ((res.line + "; ") if res.line else "") + d.line() + took(time.monotonic() - t0)
                res.done["docs"] = (d.uploaded + d.skipped) if d.ok else False
                if not d.ok and d.uploaded > 0:
                    # stopped after some documents went up (a logout too, whatever code it shows): never guess which are missing and
                    # never go on to the photos as if the set were complete, a person looks (playbook 06). Checked first: a re-login
                    # would only lead to the same stop
                    return DriveResult(ok=False, fatal=True, error="docs", case_id=res.case_id, ext_id=res.ext_id,
                                       line=(res.line + ". Only some of the documents are in Merimen (the upload stopped half way): check them in Merimen by hand"))
                if d.code == "not_logged_in" and self.relogin_ready:  # logged out during the documents: again after a re-login (owner 2026-11-28)
                    return DriveResult(ok=False, error="docs", line=res.line, case_id=res.case_id, ext_id=res.ext_id)
                if d.code == "docs_partial":  # any run, any re-login state: a set found half there is never passed on
                    # an upload cut off by the logout left some of the documents: never guess which, a person looks (playbook 06)
                    return DriveResult(ok=False, fatal=True, error="docs", case_id=res.case_id, ext_id=res.ext_id,
                                       line=(res.line + ". Only some of the documents are in Merimen (an upload cut off, e.g. by a logout): check them in Merimen by hand"))
            return res
        if phase == "B":
            est = self._estimate()
            if est is None:
                c = self.case or {}
                only = os.environ.get("MERIMEN_CREATE_ONLY_CASE") or ""
                if c.get("org_id") and c.get("merimen_caseid") and c.get("merimen_extid") and not (only and str(c.get("id")) != only):
                    # the case is in Merimen but no logged-in tab (e.g. every tab shows the login form): try again, never "done"
                    return DriveResult(ok=False, error="no_tab", line="no logged-in Merimen tab for the estimate details")
                return DriveResult(ok=False, error="step_not_ported")
            from .photo_rules import plan_rows

            names = [x["name"] for x in plan_rows((self.case or {}).get("desk") or [])] + [str(x) for x in (self.case or {}).get("extras") or []]
            t0 = time.monotonic()
            r = est.fill(self.case or {}, names)
            spent = took(time.monotonic() - t0)
            if not r.ok:  # unreadable = try again later (setting the same values again is safe); anything else waits for a person
                return DriveResult(ok=False, fatal=r.code != "unreadable", error="estimate", line=r.line() + spent)
            from .merimen_estimate import gate, read_total

            case = self.case or {}
            total = read_total(lambda: self.page_for(case.get("org_id") or "", strict=True), case)
            from . import login_seen

            if total is None and login_seen.seen() and self.relogin_ready:
                # the total page showed the login form: try again after a re-login (setting the same values again is safe)
                return DriveResult(ok=False, error="estimate", line="the case total could not be read: Merimen logged out")
            left = gate(r, total)
            if left:  # the owner's rule: submit only when EVERY check passed; otherwise the case waits for a person with the list
                return DriveResult(ok=False, fatal=True, error="checks", total_rm=f"{total:.2f}" if total else None,
                                   line=(f"Estimate details saved{spent}. Not submitted, {len(left)} to fix: " + "; ".join(left[:5]))[:380])
            # all checks passed. Submitting to the insurer is deferred (owner 2026-11-28): a person submits in Merimen
            return DriveResult(ok=False, error="step_not_ported", total_rm=f"{total:.2f}",
                               line=f"{r.line()}{spent} All checks passed (total RM{total:,.2f}). Ready to submit in Merimen by hand.")
        return DriveResult(ok=False, error="step_not_ported")


_SLOTS_LOCK: list = []  # the open lock file, held for the life of the process


def _one_slots_process(cfg: Config, *, hold: bool = True) -> bool:
    """ONE worker process per state folder AND per Chrome port, in every mode (GPR-150-4 G7, egm round 3): a second one would
    close the first one's step tabs at its start, and its own create lock and tab rules would not see the first one's jobs.
    The lock files: `<state>/worker_slots.lock`, and `<WORKER_LOCK_DIR or the temp folder>/autopilot-worker-chrome-<port>.lock` for
    each Chrome port this worker uses (so two workers with different WORKER_STATE on one Chrome are refused too).
    hold: the locks are kept for the life of the process and a second worker refuses to start; they end with the process, also on
    a kill. Not hold: only asks (False while another worker holds one); nothing is kept."""
    import fcntl
    import tempfile

    os.makedirs(cfg.state_dir or ".", exist_ok=True)
    lock_dir = os.environ.get("WORKER_LOCK_DIR") or tempfile.gettempdir()
    try:
        os.makedirs(lock_dir, mode=0o700, exist_ok=True)  # egm r4: a new WORKER_LOCK_DIR is made, not a restart loop
    except OSError:
        pass  # the open below names the folder
    paths = [os.path.join(cfg.state_dir or ".", "worker_slots.lock")]
    paths += [os.path.join(lock_dir, f"autopilot-worker-chrome-{int(p)}.lock") for p in sorted(set((cfg.accounts or {}).values()))]
    if chrome_ports.auto_on():  # one auto worker per machine (plan #254): it counts and closes every auto Chrome of the host
        paths.append(os.path.join(lock_dir, "autopilot-worker-chrome-auto.lock"))
    got = []
    for path in paths:
        try:
            f = open(path, "a+")
        except OSError as e:  # e.g. a lock file another user made in a shared temp folder: not "another worker"
            for g in got:
                g.close()
            raise SystemExit(f"cannot open the worker lock file {path} ({type(e).__name__}): set WORKER_LOCK_DIR to a folder "
                             "this user owns, or remove that file") from None
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            for g in got:
                g.close()
            if not hold:
                return False
            raise SystemExit(f"another worker is running on this machine with the same WORKER_STATE or the same Chrome port (it holds "
                             f"{path}): only one is supported; stop it first")
        got.append(f)
    if hold:
        _SLOTS_LOCK.extend(got)
    else:
        for g in got:
            g.close()  # closing the files lets the locks go
    return True


def _all_ports(cfg: Config) -> list[int]:
    """The static Chromes, plus (WORKER_CHROME_AUTO) every auto Chrome of this state folder that runs and proves itself now."""
    ports = set((cfg.accounts or {}).values())
    if chrome_ports.auto_on():
        try:
            ports |= set(chrome_ports.running_ports(cfg.state_dir))
        except Exception:  # noqa: BLE001
            pass
    return sorted(ports)


def _close_left_step_tabs(cfg: Config) -> None:
    """At start (every mode): the step tabs a killed job of the last run left open are closed by their recorded ids. Only those
    ids; a tab the worker did not open itself is never closed here."""
    from .login_flow import close_target

    ids = load_step_tabs(cfg.state_dir)
    for port in _all_ports(cfg):
        for tid in ids:
            close_target(port, tid)  # a tab that is gone (or on another Chrome) is a no-op; never the last tab of a window
    # ids Chrome no longer has are forgotten; one close_target would not close (the window's last tab) stays, so it never counts as
    # the home tab
    _forget_gone_step_tabs(cfg)


def _forget_gone_step_tabs(cfg: Config, opener=None) -> None:
    from urllib.request import urlopen

    alive: set[str] = set()
    for port in _all_ports(cfg):
        try:
            with (opener or urlopen)(f"http://127.0.0.1:{int(port)}/json/list", timeout=5) as r:
                alive |= {str(t.get("id")) for t in json.loads(r.read() or b"[]") if isinstance(t, dict)}
        except Exception:  # noqa: BLE001  (Chrome did not answer: keep every id, nothing is lost)
            return
    with _STEP_TABS_LOCK:
        STEP_TABS.intersection_update(alive)
    _save_step_tabs()


def _namer_factory(cfg: Config):
    bundled = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "typesafe", "photo_train", "predict_case.py"))

    def namer(photos, vehicle):
        if not photos or not any(p.get("needs", True) for p in photos):  # every photo already has this model's name: no predict run
            return []
        try:
            return _name(photos, vehicle)
        except ModelError:
            raise
        except Exception as e:  # noqa: BLE001  any other failure (a full disk, a launch error): a ModelError, so the photos are marked failed and the desk offers Retry
            raise ModelError("predict failed") from e

    def _name(photos, vehicle):
        load_rules()  # a broken deploy fails here, before minutes of CPU on the model
        prod = ensure_weights(cfg.model_dir, cfg.hf_repo, cfg.hf_token, cfg.hf_revision)  # downloads production/ once; paths point at model_dir
        # only photos this machine has: one that could not be downloaded gets no prediction (stored failed, Retry on the desk),
        # instead of a bare file name that makes predict_case fail the whole case
        images = [p["local"] for p in photos if p.get("local")]
        if not images:
            return names_for_photos(photos, [])
        cmd, extra = predict_command(sys.executable, bundled, images, vehicle=vehicle, prod_file=prod, batch=cfg.pred_bs)
        env = predict_env(os.environ, extra)  # a short list: never the worker's keys (DATABASE_URL, HF_TOKEN, Merimen, API keys)
        try:
            with predict_slot(cfg.model_dir):  # one predict_case at a time: two ViT-L + ViT-B processes would share the CPU and double the memory
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=predict_timeout(len(images)), env=env)
        except subprocess.TimeoutExpired as e:  # a ModelError: the photos are marked failed (Retry), never left waiting
            raise ModelError("predict timed out") from e
        if proc.returncode != 0:
            raise ModelError("predict failed")
        try:
            preds = parse_predict_stdout(proc.stdout)
        except ValueError as e:  # a garbled line: fail now (Retry), not three more full runs
            raise ModelError("predict failed") from e
        return names_for_photos(photos, apply_name_rules(preds, vehicle), model_revision(cfg.model_dir))

    return namer


def _step_tab_ids() -> set[str]:
    with _STEP_TABS_LOCK:
        return set(STEP_TABS)


def refuse_auto_start(cfg: Config, repo) -> None:
    """WORKER_CHROME_AUTO=on (plan #254): refused at start when the batch scripts' static table and the config do not fit auto mode."""
    if not chrome_ports.auto_on():
        return
    if int(getattr(cfg, "slots", 1) or 1) <= 1:
        # the one-slot loop keeps every port it ever saw alive by port number (keepalive), also after the port went to another org
        raise SystemExit("WORKER_CHROME_AUTO=on needs WORKER_SLOTS of 2 or more")
    ports = list((cfg.accounts or {}).values())
    if len(ports) != len(set(ports)):
        raise SystemExit("WORKER_CHROME_AUTO=on: two WORKER_ACCOUNTS entries use the same port")
    bad = [k for k in (cfg.accounts or {}) if chrome_ports.KEY_RE.match(k)]
    if bad:
        raise SystemExit("WORKER_CHROME_AUTO=on: a WORKER_ACCOUNTS name has the auto form a<32 hex>; rename it")
    why = chrome_ports.start_check(cfg, repo)
    if why:
        raise SystemExit(why)


def _launch(argv: list[str]) -> None:
    # The debugging port is bound to 127.0.0.1 by chrome_argv. The profile keeps the human's login.
    # Chrome gets a short list of environment variables (chrome.chrome_env), never the worker's keys.
    from .chrome import chrome_env

    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                     env=chrome_env(os.environ))


def _inspect(port: int):
    import json
    from urllib.request import urlopen

    try:
        with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=3) as r:
            tabs = json.load(r)
    except Exception:
        return None
    with _STEP_TABS_LOCK:  # a job's step tab that loaded before a logout must not make the session look alive (plan #150)
        mine = set(STEP_TABS)
    urls = [t.get("url") or "" for t in tabs if t.get("type") == "page" and str(t.get("id") or "") not in mine]
    return {"urls": urls, "has_password": False}


_mail_said: list = [None]  # when a refused mail was last said (at most once an hour)


def _mail(to: str, subject: str, html: str) -> bool:
    """True only when Resend accepted the mail (a 2xx answer). False when the mail settings are missing or the send failed, so
    alerts._send does not mark it sent and the next pass tries again (egm r10)."""
    key = os.environ.get("RESEND_API_KEY")
    sender = os.environ.get("EMAIL_FROM")
    if not key or not sender:
        return False
    import urllib.request
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps({"from": sender, "to": [to], "subject": subject, "html": html}).encode(),
        headers={"Authorization": f"Bearer {key}", "content-type": "application/json"},
    )
    try:
        urllib.request.urlopen(req, timeout=10).read()  # a non-2xx answer raises HTTPError
    except Exception as e:  # noqa: BLE001
        t = time.monotonic()
        if _mail_said[0] is None or t - _mail_said[0] >= 3600.0:
            _mail_said[0] = t
            print(f"mail not sent ({getattr(e, 'code', None) or type(e).__name__}): look at RESEND_API_KEY, EMAIL_FROM and the mail service's daily limit",
                  file=sys.stderr, flush=True)
        return False
    return True


def pick_merimen_page(pages):
    """The page used for screenshots (non-strict): a logged-in Merimen tab first, because after a re-login (plan #133) an old
    login-page tab may still be open beside it; else the first Merimen tab; else None."""
    from .chrome import is_logged_in_url

    merimen = [pg for pg in pages if "merimen.com.my" in (pg.url or "")]
    return next((pg for pg in merimen if is_logged_in_url(pg.url or "")), merimen[0] if merimen else None)


# Chrome target ids of the tabs the worker's own steps opened (base.context.new_page()). With WORKER_SLOTS > 1 several jobs have a
# step tab open at once, all with the session marks in their address: the strict pick leaves them (and popups) out, so the home tab
# is still "exactly one" (plan #150). Shared by all job threads.
STEP_TABS: set[str] = set()
_STEP_TABS_LOCK = __import__("threading").Lock()


def _target_info(pg) -> dict:
    """Chrome's own info for a page (targetId, openerId). {} when it cannot be asked."""
    try:
        s = pg.context.new_cdp_session(pg)
        try:
            return dict(s.send("Target.getTargetInfo").get("targetInfo") or {})
        finally:
            s.detach()
    except Exception:  # noqa: BLE001
        return {}


STEP_TABS_FILE = "step_tabs.json"
_step_tabs_dir: list[str] = [""]  # the state folder: the ids survive a restart of the worker (Chrome keeps its tabs and their ids)
_job_tabs = __import__("threading").local()  # per job thread: the step tabs this job opened, closed when the job ends


def _save_step_tabs() -> None:
    d = _step_tabs_dir[0]
    if not d:
        return
    try:
        path = os.path.join(d, STEP_TABS_FILE)
        with _STEP_TABS_LOCK:  # one writer at a time: the copy, the temporary file and the rename
            tmp = path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(sorted(STEP_TABS), f)
            os.replace(tmp, path)
    except OSError as e:  # a lost id counts as a logged-in tab after a restart (several_tabs): say why
        print(f"step tabs file not saved ({type(e).__name__}): check the state folder", file=sys.stderr, flush=True)


def load_step_tabs(state_dir: str) -> list[str]:
    """At start: the step tab ids the last run recorded. Kept in STEP_TABS (the strict pick still leaves them out) and returned, so
    the ones Chrome still has open can be closed (a job killed by a restart leaves its tab behind)."""
    _step_tabs_dir[0] = state_dir or ""
    try:
        with open(os.path.join(state_dir, STEP_TABS_FILE)) as f:
            got = [str(x) for x in json.load(f) if isinstance(x, (str, int))]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, TypeError):
        print("step tabs file unreadable: started without it", file=sys.stderr, flush=True)
        return []
    with _STEP_TABS_LOCK:
        STEP_TABS.update(got)
    return got


from .loop import SLOW_CLAIM_S  # noqa: E402  (one threshold for both loops)


def _creates_one_at_a_time() -> bool:
    """The worker's own create step makes new cases one at a time (plan #150 G1). The owner's Mac scripts do not: createpar2 makes
    every plate of a batch at once (Promise.all) and phase_a.py finds each case by its own plate's new worklist row, so on the Mac
    path new cases are created side by side, as the owner runs them (owner 2026-12-05: "every case at the same time")."""
    from . import mac_phase

    return not mac_phase.enabled()


def _say_merimen_path(cfg, env=None, out=None) -> list[str]:
    """One start line that says which code will touch Merimen, and a loud line for the two host mistakes that send work the wrong
    way with no other trace (review 2026-12-18): the Mac-scripts switch off while writes are on (every case would run the old
    in-worker steps), and a worker Chrome whose port no account is mapped to (no case of that account can run; on the owner's own
    ports 9222-9225 the scripts would use the owner's hand-run window). It only prints: the host's switches stay the owner's."""
    from . import mac_phase

    e = env if env is not None else os.environ
    say = out or (lambda m: print(m, file=sys.stderr, flush=True))
    lines = []
    mac = mac_phase.enabled(e)
    lines.append("Merimen steps: " + ("the Mac batch scripts (WORKER_MAC_SCRIPTS on)" if mac else "the worker's OWN old steps (WORKER_MAC_SCRIPTS is not on)"))
    if not mac and getattr(cfg, "live_writes", False):
        lines.append("WARNING: Merimen writes are ON and WORKER_MAC_SCRIPTS is not on: every case will run the old in-worker steps, "
                     "which do not read the batch scripts' marks. Set WORKER_MAC_SCRIPTS=on unless this rollback is meant.")
    if mac:
        mapped = {p.split(":")[0].strip() for p in str(e.get("MRM_PORT_ACCOUNTS") or "").split(",") if ":" in p}
        for name, port in sorted((getattr(cfg, "accounts", None) or {}).items()):
            if 9222 <= int(port) <= 9225 and str(port) not in mapped:
                lines.append(f"WARNING: worker Chrome '{name}' is on port {port}, the owner's own hand-run port range, and MRM_PORT_ACCOUNTS "
                             "does not map it: the scripts would use the owner's window. Give the worker its own port (9322) in "
                             "WORKER_ACCOUNTS and map it in MRM_PORT_ACCOUNTS.")
            elif str(port) not in mapped:
                lines.append(f"WARNING: worker Chrome '{name}' is on port {port} and MRM_PORT_ACCOUNTS does not map it: no case of that "
                             f"account can run. Add {port}:<Merimen account> to MRM_PORT_ACCOUNTS.")
    # the plain switches count only as the exact word "on": say what each one came out as, and shout at a value that is set but
    # is not "on" (On, 1, true, yes): it silently means off
    names = ("EXT_CONNECT", "PHOTO_WORKER", "MERIMEN_LOGIN", "MERIMEN_RELOGIN", "MERIMEN_WRITES", "WORKER_SUBMIT", "WORKER_UI",
             "MERIMEN_DRYRUN", "WORKER_LOGIN_ONLY", "WORKER_CHROME_AUTO", "STEP2_AI")
    from . import chrome_ports as _cp

    # WORKER_CHROME_AUTO has its own, looser reader (On, " on "): the line says what that reader says (review r4)
    is_on = lambda n: _cp.auto_on(e) if n == "WORKER_CHROME_AUTO" else e.get(n, "") == "on"  # noqa: E731
    lines.append("switches: " + " ".join(f"{n}={'on' if is_on(n) else 'off'}" for n in names))
    from . import mac_headstart as _hs

    hs = _hs.enabled(e)  # review r25/r26: the same reader as the planner
    lines.append(f"head-start planner: WORKER_HEADSTART={'on' if hs else 'off'}")
    lines += older_way_lines(e)
    for n in names:
        v = str(e.get(n) or "")
        if n == "WORKER_CHROME_AUTO" and is_on(n):
            continue
        if v and v != "on" and v.strip().lower() not in ("off", "0", "false", "no"):
            lines.append(f"WARNING: {n} is set to a value that is not exactly \"on\", so it counts as OFF. Write {n}=on.")
    if str(e.get("MERIMEN_CREATE_ONLY_CASE") or "").strip():  # review r30: a leftover from the first live case runs every OTHER case as TEST
        lines.append("WARNING: MERIMEN_CREATE_ONLY_CASE is set: every case except that one runs as a TEST (Merimen is not changed) and Phase A "
                     "is not queued again after its dry run. Delete it unless the supervised first case is still meant.")
    if e.get("MERIMEN_RELOGIN", "") == "on" and e.get("MERIMEN_LOGIN", "") != "on":
        lines.append("WARNING: MERIMEN_RELOGIN is on but MERIMEN_LOGIN is not on: no re-login will run.")
    if e.get("MERIMEN_LOGIN", "") == "on" and not str(e.get("MERIMEN_CRED_KEY") or "").strip():
        lines.append("WARNING: MERIMEN_LOGIN is on and MERIMEN_CRED_KEY is not set: no saved login can be opened, so no login or re-login will run.")
    elif e.get("MERIMEN_LOGIN", "") == "on":
        from .crypto import master_key

        try:
            master_key(str(e.get("MERIMEN_CRED_KEY") or ""))
        except ValueError:
            lines.append("WARNING: MERIMEN_LOGIN is on and MERIMEN_CRED_KEY is not a 32 byte key: no saved login can be opened, so no login or re-login will "
                         "run. It must be the same value as on the website.")
    r2 = [n for n in ("R2_ACCOUNT_ID", "R2_BUCKET", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY") if not str(e.get(n) or "").strip()]
    if len(r2) == 4:
        lines.append("WARNING: no R2_* name is set: case files would be read from Vercel Blob, which production no longer uses.")
    if r2 and str(e.get("WORKER_DOORBELL") or "").strip().lower() in ("on", "1", "true"):
        lines.append("WARNING: WORKER_DOORBELL is on but " + ", ".join(r2) + " is missing: the doorbell stays off and the worker asks the database all the time.")
    if not str(e.get("WORKER_ALERT_EMAIL") or "").strip():  # review r18: the operator mails (a stop, no Chrome for an org, same car) need it
        lines.append("WARNING: WORKER_ALERT_EMAIL is not set: nobody is mailed when a case stops and waits for us, a firm has no Chrome of its own "
                     "or a case waits for the same car.")
    missing = [n for n in ("RESEND_API_KEY", "EMAIL_FROM") if not str(e.get(n) or "").strip()]
    if missing:  # review r19: without these every mail (operator alerts, stuck jobs, no Chrome, same car) fails quietly
        lines.append("WARNING: " + " and ".join(missing) + " not set: the worker sends no email at all.")
    for ln in lines:
        say(ln)
    return lines


def refuse_mistyped_safety(env=None) -> None:
    """MERIMEN_DRYRUN and WORKER_LOGIN_ONLY are the two switches somebody sets to hold the worker back. A value that is set but is
    not exactly "on" (On, 1, true) silently means off, so the worker would write to Merimen or take real jobs: refuse to start."""
    e = os.environ if env is None else env
    for n in ("MERIMEN_DRYRUN", "WORKER_LOGIN_ONLY"):
        v = str(e.get(n) or "")  # the raw value, as every reader compares it: "on " (a trailing space or a CR) is not "on" either
        if v and v != "on" and v.strip().lower() not in ("off", "0", "false", "no", ""):
            raise SystemExit(f'{n} is set to {v!r}, which is not exactly "on" and would count as OFF. Write {n}=on (or {n}=off) and start again.')


def fill_slots(cfg, repo, pool, stopping, *, relogin_ready: bool, skip_orgs) -> None:
    """One pass of the slots main loop: claim a job for every free slot, the case uploaded first in front (the claim order)."""
    while pool.free() > 0 and not stopping.is_set():
        # a create already claimed (not only one holding the lock: two creates of one batch would otherwise both be claimed in this
        # one pass) means no second create now
        _at("claim")  # a failed claim logs `tick … step=claim`, not the last housekeeping step
        t0 = time.monotonic()
        # after a case_mismatch or home_tab_write the fuse is set: no Merimen step is claimed again until a restart (egm r16)
        try:
            job = repo.claim(ext_connect=cfg.ext_connect and not case_guard.FUSE.is_set(), worker_id=cfg.worker_id, org_limit=cfg.org_limit, skip_orgs=skip_orgs(),
                             one_chrome=True, no_create=_creates_one_at_a_time() and (pool.create_running() or _CREATE_LOCK.locked()),
                             no_photo=any(j.get("step") == "photo_model" for j in pool.running()))
        except DbError:
            # the claim may have landed with its answer lost: that row is running under this worker with no slot. Only a row locked
            # during this very claim is that one (a restart orphan, or a job whose outcome could not be written, is older and
            # keeps its try): back at once, try given back
            try:
                repo.reclaim_orphans(cfg.worker_id, pool.running_ids(), older_than=0, give_back=True,
                                     fresh_within=int(time.monotonic() - t0) + 5)
            except (DbError, AttributeError):
                pass
            raise
        took = time.monotonic() - t0
        if took > SLOW_CLAIM_S:  # the claim's cost grows with the queue: a slow one shows here long before a DB timeout (egm r15)
            print(f"slow claim {took:.1f} s", file=sys.stderr, flush=True)
        if not job:
            return
        if pool.has(job["id"]) or stopping.is_set():
            # its slot already wrote its outcome (back to the queue) and is still closing its tabs: never started a second time here.
            # Or the stop signal came while the claim ran: nothing new starts after it (egm r6). The claim is undone with its try
            # given back, and it is taken again in a later pass
            repo.give_back(job["id"], cfg.worker_id)
            return
        pool.submit(job, relogin_ready=relogin_ready)


def _register_step_tab(pg) -> None:
    if not hasattr(_job_tabs, "pages"):
        _job_tabs.pages = []
    mine = _job_tabs.pages
    mine.append(["", pg])
    _follow_popups(pg, mine)
    record_job_tabs()


def record_job_tabs() -> None:
    """Record the Chrome ids of this job's tabs that have none yet (its popups, a tab whose id could not be read when it opened),
    in STEP_TABS and the file, so a kill of the worker never leaves one behind that counts as a second home tab (several_tabs).
    Runs in the job's own thread: at each new step tab and before each use of a step tab (case_guard.on_use)."""
    added = False
    for entry in getattr(_job_tabs, "pages", []):
        if entry[0]:
            continue
        try:
            if entry[1].is_closed():
                continue
        except AttributeError:
            pass
        except Exception:  # noqa: BLE001
            continue
        tid = str(_target_info(entry[1]).get("targetId") or "")
        if tid:
            entry[0] = tid
            with _STEP_TABS_LOCK:  # dropped again when the job ends (end_job_tabs) or at the next start (_close_left_step_tabs)
                STEP_TABS.add(tid)
            added = True
    if added:
        _save_step_tabs()


def _follow_popups(pg, mine: list) -> None:
    """Every popup the step tab opens (and their popups) joins this job's own tabs, so the job end closes it even when the step
    already closed the tab that opened it. Only a list append in the event handler: no Chrome call there."""
    on = getattr(pg, "on", None)
    if on is None:
        return

    def popup(p):
        mine.append(["", p])  # its id is read later in the job's thread (record_job_tabs)
        _follow_popups(p, mine)

    try:
        on("popup", popup)
    except Exception:  # noqa: BLE001
        pass


def own_open_step_tab():
    """The newest step tab this job thread opened that is still open, or None."""
    for _tid, pg in reversed(getattr(_job_tabs, "pages", [])):
        try:
            if not pg.is_closed():
                return pg
        except Exception:  # noqa: BLE001
            continue
    return None


def end_job_tabs() -> int:
    """After a job (its thread): close the step tabs it opened that are still open (a step that raised half way), and forget them.
    Only this job's own tabs; never the home tab, another job's tab or a tab opened by hand. Returns how many were closed."""
    pages = getattr(_job_tabs, "pages", [])
    _job_tabs.pages = []
    closed = 0
    for tid, pg in pages:
        try:
            if not pg.is_closed():
                others = getattr(getattr(pg, "context", None), "pages", None)
                if isinstance(others, list) and len(others) <= 1:
                    continue  # never Chrome's last tab (closing it closes the window, CLAUDE.md): it stays recorded, closed at a later start
                pg.close()
                closed += 1
        except Exception:  # noqa: BLE001
            pass
        if tid:
            with _STEP_TABS_LOCK:
                STEP_TABS.discard(tid)
    if pages:
        _save_step_tabs()
    return closed


def _descendants(pairs, roots: set) -> set:
    """Target ids whose opener chain leads to one of roots (a popup a step tab opened, a popup of that popup...)."""
    out = set(roots)
    grew = True
    while grew:
        grew = False
        for tid, opener in pairs:
            if tid and tid not in out and opener and opener in out:
                out.add(tid)
                grew = True
    return out


def not_step_tabs(pages, info=_target_info, *, chain: bool = True) -> list:
    """The session tabs that are not a step tab of this worker (a recorded id). chain (WORKER_SLOTS > 1): nor a tab whose opener
    chain leads to a step tab (its popups). Any other tab counts, also one a person opened from the home tab or from a link
    (GPR-150-4 G5): two of them stop the strict pick with several_tabs, as #147 does. Off (WORKER_SLOTS=1): popups count, as before."""
    infos = [(pg, str((t := info(pg)).get("targetId") or ""), str(t.get("openerId") or "")) for pg in pages]
    with _STEP_TABS_LOCK:
        mine = set(STEP_TABS)
    if chain:
        mine = _descendants([(tid, op) for _pg, tid, op in infos], mine)
    return [pg for pg, tid, _op in infos if not (tid and tid in mine)]


class _StepContext:
    """The home tab's browser context as a step sees it: every tab it opens is recorded as a step tab."""

    def __init__(self, ctx):
        self._ctx = ctx

    def new_page(self, *a, **k):
        from .case_guard import guard_page

        pg = self._ctx.new_page(*a, **k)
        _register_step_tab(pg)
        return guard_page(pg, context=self)  # it may only open this job's own Merimen case; its context is this one

    def __getattr__(self, name):
        # only new_page: another tab of the context (context.pages[i]) or context.close() would reach the home tab or every tab
        raise HomeTabWrite(f"the home tab's context only opens new tabs ({name})")


from . import case_guard  # noqa: E402
from .case_guard import HomeTabWrite  # noqa: E402  (a BaseException: a step's `except Exception` never swallows it)


class HomeTab:
    """The logged-in home tab handed to a step (WORKER_SLOTS > 1): the same page, but tabs opened from its context are recorded,
    and it is read only. Every step reads only its address (`url`, the session marks) and opens its own tab from `context`; a
    call that would move or change the home tab (another job's steps depend on it) raises instead."""

    _READS = frozenset({"url", "is_closed"})  # an allowlist: everything else (goto, click, locator, keyboard, frames...) raises

    def __init__(self, page):
        self._page = page
        self.context = _StepContext(page.context)

    def __getattr__(self, name):
        if name not in HomeTab._READS:
            raise HomeTabWrite(f"the home tab is read only ({name})")
        return getattr(self._page, name)


def _page_provider(cfg: Config):
    """The Merimen tab of the worker Chrome for an org, through Playwright over the local debugging port.
    Playwright is only imported when screenshots are on. A connection that breaks is dropped and made again next time.
    Playwright's sync objects belong to the thread that made them: each thread (the main loop, each job slot) keeps its own connection."""
    import threading

    local = threading.local()
    slots = max(1, int(getattr(cfg, "slots", 1) or 1))

    class _State:
        def _d(self) -> dict:
            if not hasattr(local, "d"):
                local.d = {}
            return local.d

        def __contains__(self, k):
            return k in self._d()

        def __getitem__(self, k):
            return self._d()[k]

        def __setitem__(self, k, v):
            self._d()[k] = v

        def pop(self, k, default=None):
            return self._d().pop(k, default)

        def keys(self) -> list:
            return list(self._d())

    state = _State()

    def _forget_stale(pm) -> None:
        """Auto mode (plan #254): this thread's connections to a Chrome that is no longer in the map, or not the one proven on its
        port now, are stopped (each holds a Playwright driver process; an auto port is rarely asked for again)."""
        if not pm.on:
            return
        live = {int(p) for p in pm.accounts.values()}
        for p in state.keys():
            old = state[p]
            want = pm.browsers.get(str(p))
            if p not in live or (want is not None and len(old) > 2 and old[2] != want):
                state.pop(p, None)
                try:
                    old[0].stop()
                except Exception:  # noqa: BLE001
                    pass

    def _browser(org_id: str):
        pm = chrome_ports.current(cfg)
        _forget_stale(pm)
        port = pm.port(org_id)
        if not port:
            return None, None
        if port in state and pm.on:
            # an auto Chrome's port is the OS's to give again (plan #254): a connection to a Chrome that went away, or to an earlier
            # Chrome on this port, is dropped and its driver stopped, never reused
            old = state[port]
            want = pm.browsers.get(str(port))
            try:
                dead = not old[1].is_connected()
            except Exception:  # noqa: BLE001
                dead = True
            if dead or (want is not None and len(old) > 2 and old[2] != want):
                state.pop(port, None)
                try:
                    old[0].stop()
                except Exception:  # noqa: BLE001
                    pass
        if port not in state:
            from playwright.sync_api import sync_playwright

            pw = sync_playwright().start()
            try:
                want = pm.browsers.get(str(port)) if pm.on else None
                # an auto Chrome is attached by its proven browser id: another Chrome that got the port refuses the connect
                url = f"ws://127.0.0.1:{port}{want}" if want else f"http://127.0.0.1:{port}"
                state[port] = (pw, pw.chromium.connect_over_cdp(url), want)
            except Exception:
                pw.stop()  # a connect that fails leaves no driver process behind
                raise
        return port, state[port][1]

    def _drop(org_id: str) -> None:
        port = chrome_ports.current(cfg).port(org_id)
        old = state.pop(port, None) if port else None
        if old:
            try:
                old[0].stop()
            except Exception:
                pass

    def _login_box(pg) -> bool:
        """The page shows a password box (Merimen's login form): a tab whose address still has the session marks of a session that
        is gone. A page that cannot be asked counts as no box (the address decides)."""
        try:  # answers at once (no waiting for the box to appear); a visible box only, as the login form shows it
            return pg.locator("input[type=password]").first.is_visible()
        except Exception:
            return False

    def _relogin_tab(org_id: str, pages: list) -> list:
        """Of several logged-in tabs, the one the worker's last successful re-login opened (relogin._own_tab, by Chrome target id);
        all of them when it is not among them (the case then waits, as before)."""
        from . import relogin

        own = relogin._own_tab.get(org_id)
        if not own:
            return pages
        mine = []
        for pg in pages:
            try:
                s = pg.context.new_cdp_session(pg)
                try:
                    info = s.send("Target.getTargetInfo")
                finally:
                    s.detach()
                if str((info.get("targetInfo") or {}).get("targetId")) == str(own):
                    mine.append(pg)
            except Exception:
                pass
        return mine if len(mine) == 1 else pages

    def _session_pages(browser) -> list:
        from .merimen_create import session_query

        return [pg for ctx in browser.contexts for pg in ctx.pages if session_query(pg.url or "")]

    def page_for(org_id: str, strict: bool = False, own_only: bool = False):
        """strict (the create step): exactly ONE tab that is a logged-in claims page (https, www.merimen.com.my, /claims/, session marks in the address,
        no password box on the page); none or several = None, so the case waits instead of opening the form with a guessed session."""
        if own_only:  # a milestone screenshot with slots: only this job's own open step tab shows its case (GPR-150-4 G4)
            from . import case_guard

            if case_guard.mismatched():  # that tab went to another case: it no longer shows this one, so no shot (egm r5)
                print(f"{threading.current_thread().name} screenshot skipped: a tab of this job went to another case", file=sys.stderr, flush=True)
                return None
            own = own_open_step_tab()
            if own is None:
                print(f"{threading.current_thread().name} screenshot skipped: no step tab of this job is open", file=sys.stderr, flush=True)
            return own
        try:
            _port, browser = _browser(org_id)
            if browser is None:
                return None
            if strict:
                found = _session_pages(browser)
                if not found and any("merimen.com.my" in (pg.url or "") for ctx in browser.contexts for pg in ctx.pages):
                    from . import login_seen

                    login_seen.mark()  # Merimen is open but no tab has the session marks: logged out (as merimen_docs does)
                if slots > 1 and found:
                    # another job's step tab (or a popup it opened) is never the home tab, even when it is the only one left; any
                    # other tab still counts, also a popup a person opened (GPR-150-4 G5)
                    found = not_step_tabs(found)
                elif len(found) > 1:
                    # WORKER_SLOTS=1: only a step tab id the last slots run left is left out; popups count as before #150
                    found = not_step_tabs(found, chain=False)
                if len(found) > 1:  # only then is a page asked (a stale login-form tab beside the new one); one tab is used as before
                    found = [pg for pg in found if not _login_box(pg)]
                    if not found:  # every tab with the session marks shows the login form: logged out
                        from . import login_seen

                        login_seen.mark()
                if len(found) > 1:  # a forced re-login logs in from its own tab while the old one still has its address: that one
                    found = _relogin_tab(org_id, found)
                if len(found) > 1:  # several logged-in tabs, none the worker's own: nothing is guessed; close the extra tabs (playbook 06)
                    from .loop import note

                    note(org_id, "several_tabs")
                if len(found) != 1:
                    return None
                return HomeTab(found[0]) if slots > 1 else found[0]
            pages = [pg for ctx in browser.contexts for pg in ctx.pages]
            if slots > 1:  # another job's step tab may show ANOTHER case: a screenshot comes from this job's own open step tab
                own = own_open_step_tab()  # (it shows this case), else from the home tab, never from another job's tab (plan #150)
                if own is not None:
                    return own
                pages = not_step_tabs([pg for pg in pages if "merimen.com.my" in (pg.url or "")])
            return pick_merimen_page(pages)
        except Exception:
            _drop(org_id)
        return None

    def session_tabs(org_id: str):
        """One bool per tab with session marks in its address: True = that page shows a password box. None when Chrome cannot be asked.
        WORKER_SLOTS > 1: the home tab decides (a step tab that loaded before a logout can still show a form); step tabs only
        when no other session tab is left."""
        try:
            _port, browser = _browser(org_id)
            if browser is None:
                return None
            pages = _session_pages(browser)
            if slots > 1 and pages:
                home = not_step_tabs(pages)
                if not home:  # only step tabs still have the session marks: the home tab lost them, so the session is gone
                    return [True]
                pages = home
            return [_login_box(pg) for pg in pages]
        except Exception:
            _drop(org_id)
            return None

    page_for.session_tabs = session_tabs
    return page_for


def refuse_unsafe_start(cfg: Config) -> None:
    """Live writes with ORG_CONCURRENCY above 1 and no slots: several worker processes could create for one org at once (the
    in-process create lock does not reach them). Refused at start (plan #150, difference 6)."""
    if cfg.live_writes and cfg.slots <= 1 and cfg.org_limit > 1:
        raise SystemExit("MERIMEN_WRITES and WORKER_SUBMIT are on but ORG_CONCURRENCY is above 1 without WORKER_SLOTS: set ORG_CONCURRENCY=1 (or use WORKER_SLOTS) and start again")


def refuse_owner_home(env=None, *, platform: str | None = None, login_home: str | None = None) -> None:
    """The batch scripts keep their files, marks and session links in HOME (~/mrm-bot). On a Mac that has the worker's own HOME
    (~/apc-worker/home) no other HOME starts (owner 2026-12-15, plan N1.1b), as mac_host/setup.sh does. The login user's own is the owner's
    hand-run set-up: a worker started there would write into the owner's files and leave its own marks (a case that was already made)
    unread. HOME not set is the same: every "~" is then the login user's folder. In any other folder the scripts are missing, so every
    case would fail for 12 hours before anybody hears of it (launchd takes a "~" in the plist as a letter)."""
    from . import mac_phase

    e = os.environ if env is None else env
    if (platform or sys.platform) != "darwin" or not mac_phase.enabled(e):
        return
    if login_home is None:
        import pwd

        login_home = pwd.getpwuid(os.getuid()).pw_dir
    own, home = os.path.join(login_home, "apc-worker", "home"), e.get("HOME") or login_home
    if not os.path.isdir(own):
        return
    try:
        same = os.path.samefile(home, own)
    except OSError:  # there is no such folder
        same = False
    if not same:
        raise SystemExit(f"HOME is {home}, not the worker's own folder: the scripts would use another ~/mrm-bot. Set HOME={own} (the whole path) for the worker and start again")


def main() -> None:
    cfg = replace(Config.from_env(), mailer=_mail)
    refuse_unsafe_start(cfg)
    refuse_owner_home()
    repo = PgRepo(cfg.database_url, cfg.db_transport)
    refuse_auto_start(cfg, repo)
    repo.set_ports(cfg.accounts, cfg.org_accounts, chrome_ports.auto_on())  # a portless session row counts only on the Chrome the config gives it
    from . import relogin as relogin_mod

    relogin_mod.load_own_tabs(cfg.state_dir)  # which logged-in tab the last re-login opened survives a restart
    relogin_mod.load_session_users(cfg.state_dir)  # and which user name each firm was last logged in with (a keyed hash)
    script = os.path.join(os.path.dirname(__file__), "..", "cdp.mjs")
    page_for = _page_provider(cfg)
    driver = _CdpDriver(script, page_for=page_for)
    # WORKER_MAC_SCRIPTS: the batch scripts pick their Chrome by account name (tools/batch/mrm.py ACCOUNTS): the org's own port
    driver.cdp_port_for = lambda org_id: chrome_ports.current(cfg).port(org_id)  # one snapshot per call (plan #254)
    from . import step2_ai

    driver.step2_reviewer = step2_ai.from_env(dict(os.environ))  # None unless STEP2_AI=on and ANTHROPIC_API_KEY is set
    from . import jev as jev_mod
    from . import jev_pages

    import threading

    _rec_lock = threading.Lock()  # page calls run in a small pool; one ledger write at a time from this pool

    def _record_jev(row: dict) -> None:
        try:
            with _rec_lock:
                repo.record_llm_call(row)
        except Exception as e:  # noqa: BLE001  (before migration 0016 the insert is refused: skip it, never stop a case)
            print("jev ledger skipped:", type(e).__name__, flush=True)

    driver.jev = jev_mod.from_env(dict(os.environ), _record_jev)  # None with JEV=0 or without TYPESAFE_API_KEY: the code rules alone
    namer = _namer_factory(cfg)
    if cfg.slots > 1:
        _photo_lock = threading.Lock()
        _one_namer = namer

        def namer(photos, vehicle):  # noqa: F811  one photo model at a time: each run loads DINOv2 on the CPU (the box's RAM)
            with _photo_lock:
                return _one_namer(photos, vehicle)

    files_root = os.path.join(cfg.state_dir, "files")  # downloads live here only while their job runs

    def download(url: str, name: str, case_id, job_id, item_id):
        """One photo to <state>/files/<case id>/<job id>/<photo id>-<name> (private). `name` is the uploaded file name: untrusted."""
        if not cfg.store or not url:
            return None
        from .blobstore import blob_requests, fetch_first, local_file

        target = local_file(files_root, case_id, job_id, item_id, name)
        return fetch_first(target, blob_requests(url, cfg.store, cfg.blob_token))  # tried 3 times; a file a former try of this job got is reused

    def forget_files(case_id, job_id) -> None:
        from .blobstore import remove_job_files

        remove_job_files(files_root, case_id, job_id)

    last_sweep = [None]

    def sweep_files() -> None:
        """At start and then hourly: what a killed job left behind, and the flat files from before there was a folder per case."""
        if last_sweep[0] is not None and time.monotonic() - last_sweep[0] < 3600:
            return
        last_sweep[0] = time.monotonic()
        try:
            from .blobstore import sweep_old_files

            if os.path.isdir(files_root):
                os.chmod(files_root, 0o700)
            gone = sweep_old_files(files_root)
            if gone:
                print(f"old downloaded files removed: {gone}", flush=True)
        except Exception as e:  # noqa: BLE001
            print("file sweep skipped:", type(e).__name__, flush=True)

    def fetch_bytes(url: str):
        """A case PDF as bytes, in memory only (the Jev page check never writes a page or a PDF to disk)."""
        if not cfg.store or not url:
            return None
        from .blobstore import blob_requests
        import urllib.error
        import urllib.request

        tries = blob_requests(url, cfg.store, cfg.blob_token)  # R2, then Vercel for a file not copied yet
        for i, (req_url, headers) in enumerate(tries):
            try:
                with urllib.request.urlopen(urllib.request.Request(req_url, headers=headers), timeout=60) as r:  # noqa: S310
                    return r.read(jev_pages.MAX_PDF_BYTES + 1)
            except urllib.error.HTTPError as e:
                if e.code != 404 or i == len(tries) - 1:
                    raise
        return None

    driver.fetch_bytes = fetch_bytes  # the report's colour read fetches one photo the same way (in memory only)
    side_check = None
    if driver.jev is not None and jev_pages.enabled(dict(os.environ)):
        if jev_pages.pymupdf_ok():
            side_check = lambda case: jev_pages.run(driver.jev, case, fetch_bytes, env=dict(os.environ))  # noqa: E731
        else:
            print("jev page check off: PyMuPDF is not installed", flush=True)

    from .mac_run import script_env as _script_env

    def _keep(port: int) -> None:
        try:
            subprocess.run(
                ["node", script, "continue"],
                env={**_script_env(), "CDP_PORT": str(port)},  # review r16: never the worker's own keys
                timeout=10, capture_output=True, text=True,
            )
        except (subprocess.TimeoutExpired, OSError) as ex:  # review r14: node missing too; a slow tab: try again next tick, never stop the tick (claims and the lease reclaim follow)
            print(f"keepalive: {type(ex).__name__}", file=sys.stderr, flush=True)

    # plan #273: the doorbell. Quiet passes never reach housekeeping, so the Merimen "Continue Session" click runs from its own thread
    # over the Chromes the last full pass kept (the same thread as with one slot)
    from . import doorbell as _doorbell
    from .keepalive import KeepAlive as _KeepAlive

    alive_box: list = [None]

    def _chromes_out() -> bool:
        # a quiet pass, no Neon: a Chrome the last full pass kept has lost its Merimen login (or is gone) -> the full pass logs it in again
        from .cdp_client import page_block as _pb

        out = False
        for port in (alive_box[0].ports() if alive_box[0] else []):
            info = _inspect(port)
            if info is None or _pb(info) is not None:
                alive_box[0].discard(port)  # asked once per loss: the full pass it wakes adds the port again only if it is logged in
                out = True
        return out

    gate = _doorbell.start(cfg, repo, health=_chromes_out)
    # review r26: the keep-alive thread runs with or without the doorbell (20 slots with WORKER_DOORBELL unset had none, so a busy
    # org's session was logged out mid-run)
    alive = _KeepAlive(_keep)
    alive_box[0] = alive
    alive.start()

    def keep_fn(port: int) -> None:
        alive.add(port)
        _keep(port)

    master = b""
    if os.environ.get("MERIMEN_CRED_KEY"):
        try:
            from .crypto import master_key
            master = master_key(os.environ["MERIMEN_CRED_KEY"])
        except ValueError:
            master = b""

    from .login_flow import relogin_fetch as _relogin_fetch, script_fetch

    fetch_page = script_fetch(script)  # fetch_page(user, password, port): one run of `cdp.mjs login` per check, on the org's own Chrome
    relogin_fetch = _relogin_fetch(script) if cfg.merimen_relogin else None  # MERIMEN_RELOGIN: `cdp.mjs login --relogin`, own fresh tab

    def put_blob(path: str, data: bytes) -> None:
        from .blobstore import blob_put

        blob_put(cfg.store, path, data)

    def delete_blob(path: str) -> None:
        from .blobstore import blob_delete

        blob_delete(cfg.store, path, vercel_token=cfg.blob_token)

    shots = bool(cfg.worker_ui and cfg.store)
    port = int(os.environ.get("WORKER_HEALTH_PORT") or "8080")
    if port > 0:
        try:
            from .health import serve
            serve(port, {"id": cfg.worker_id, "model": cfg.hf_repo, "chrome": True})
        except OSError:
            pass

    # one worker per state folder, in every mode (GPR-150-4 G7): the lock is taken first (a second worker stops here), then the
    # step tabs a killed run left open are closed by their ids (also after a roll back to WORKER_SLOTS=1)
    _one_slots_process(cfg)
    try:  # egm r9: a crashed worker's batch scripts and planner runs (own process groups, KillMode=process) end before any claim
        from .mac_run import reap_leftovers

        n = reap_leftovers()
        if n:
            print(f"ended {n} script or agent run(s) a stopped worker left running", file=sys.stderr, flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"leftover check failed: {type(e).__name__}", file=sys.stderr, flush=True)
    _close_left_step_tabs(cfg)
    refuse_mistyped_safety()
    from . import rules as rules_mod

    print(f"Worker code: {rules_mod.mark_start() or 'commit not known'}", file=sys.stderr, flush=True)
    _say_merimen_path(cfg)
    if cfg.login_only:
        # WORKER_LOGIN_ONLY=on (2026-12-02, Mac migration login test): run only housekeeping (heartbeat, Merimen login/re-login,
        # reclaim, cleanup) forever, never repo.claim() / fill_slots() / tick()'s job run, so testing login never takes a real case
        print("worker login-only mode: no job will be claimed", flush=True)
        while True:
            sweep_files()
            try:
                housekeeping(cfg, repo, launch=_launch, inspect=_inspect, keep=keep_fn, fetch_page=fetch_page, master=master, step_tabs=_step_tab_ids,
                             delete_blob=delete_blob if shots else None, relogin_fetch=relogin_fetch)
            except Exception as e:
                print(tick_error_line(e), file=sys.stderr)
            time.sleep(cfg.poll_seconds)
    if cfg.slots > 1:
        from . import case_guard
        from .pool import JobPool, slot_driver

        case_guard.on_use(record_job_tabs)  # a popup's tab id is recorded at the step's next use of its tab

        import signal

        from .loop import paused_orgs

        def _run(job, slot_drv, extra):
            try:
                run_job(cfg, repo, job, inspect=_inspect, namer=namer, driver=slot_drv, download=download, page_for=page_for if shots else None,
                        put_blob=put_blob if shots else None, side_check=side_check, forget_files=forget_files, relogin_ready=extra.get("relogin_ready", False))
            finally:
                end_job_tabs()  # a step that raised half way leaves no tab behind

        pool = JobPool(cfg.slots, _run, make_driver=lambda: slot_driver(driver), warn_seconds=cfg.job_max_seconds)
        stopping = threading.Event()

        stop_at: list[float] = []

        def _stop(_sig, _frm):
            if not stop_at:
                stop_at.append(time.monotonic())  # the stop time counts from the signal, not from the end of the current pass
                # the batch scripts run in their own sessions: without this they went on driving Merimen after the worker was gone,
                # and the job taken again at its lease could run beside them. Stopped, each job sees "killed" and puts itself back
                # (mac_phase._failed) inside the stop time. In a thread: a signal handler must not wait.
                from . import mac_run as _mr

                threading.Thread(target=_mr.stop_scripts, name="stop-scripts", daemon=True).start()
            stopping.set()

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)
        print(f"worker slots: {cfg.slots}, jobs per org: {cfg.org_limit}", flush=True)
        while not stopping.is_set():
            sweep_files()
            try:
                if gate and gate.mode(busy=bool(pool.running_ids())) == "quiet":
                    # nothing rang and nothing runs: no Neon. Only the heartbeat file in R2 (store.heartbeat skips the row)
                    repo.heartbeat(cfg.worker_id, cfg.hf_repo, chrome_ok=True)
                    host_stats.report(repo, cfg.worker_id, cfg.slots)
                    stopping.wait(cfg.poll_seconds)
                    continue
                relogin = housekeeping(cfg, repo, launch=_launch, inspect=_inspect, keep=keep_fn, fetch_page=fetch_page, master=master, step_tabs=_step_tab_ids,
                                       delete_blob=delete_blob if shots else None, relogin_fetch=relogin_fetch, busy_orgs=pool.busy_orgs,
                                       running_ids=pool.running_ids)
                fill_slots(cfg, repo, pool, stopping, relogin_ready=relogin is not None, skip_orgs=paused_orgs)
                if gate and gate.swept:
                    _alerts.check(cfg, repo)  # the safety-net sweep also runs the alert look (its own thread sleeps while quiet)
            except Exception as e:
                print(tick_error_line(e), file=sys.stderr)
            stopping.wait(cfg.poll_seconds)
        # stop: nothing new is claimed; the running jobs get WORKER_STOP_SECONDS to end (each closes its own tab and writes its outcome).
        # One still running after that is cut off with the process: its lease gives it back to the queue, as after any restart
        left = pool.wait_idle(max(0.0, cfg.stop_seconds - (time.monotonic() - (stop_at[0] if stop_at else time.monotonic()))))
        if not left:  # a job still running is cut off with the process: its scripts (own sessions) end with it
            from . import mac_run as _mr

            _mr.stop_scripts()
            # review r9: a job cut off by a stop is given back with its try not counted (as the one-slot stop does); otherwise three
            # deploys in a row would fail it with the crash line (the restart take-back gives up a row on its third counted try)
            _give_back_cut_off(repo, pool.running_ids(), cfg.worker_id)
        print(f"worker stopped: {'all jobs ended' if left else 'jobs still running were cut off'}", flush=True)
        return

    _give_back_on_stop(cfg, repo)

    while True:
        sweep_files()
        try:
            if gate and gate.mode() == "quiet":
                repo.heartbeat(cfg.worker_id, cfg.hf_repo, chrome_ok=True)
                host_stats.report(repo, cfg.worker_id, cfg.slots)
                time.sleep(cfg.poll_seconds)
                continue
            ran = True  # a tick that raised counts as activity too (a job may have run long before it)
            try:
                ran = tick(cfg, repo, launch=_launch, inspect=_inspect, namer=namer, driver=driver, download=download, keep=keep_fn, fetch_page=fetch_page, master=master,
                           page_for=page_for if shots else None, put_blob=put_blob if shots else None, delete_blob=delete_blob if shots else None, side_check=side_check,
                           forget_files=forget_files, relogin_fetch=relogin_fetch)
            finally:
                if gate and ran:
                    gate.activity_now()  # a job just ended: the follow-up passes stay full for the grace
            if gate:
                if not ran and gate.swept:
                    _alerts.check(cfg, repo)
        except Exception as e:
            print(tick_error_line(e), file=sys.stderr)
        time.sleep(cfg.poll_seconds)


def _give_back_cut_off(repo, ids, worker_id, *, budget=20.0, clock=time.monotonic) -> list:
    """Review r9/r10: the jobs a slots stop cut off go back to the queue, try not counted. One failure never stops the rest, and the
    loop ends within `budget` seconds (the supervisor kills the process soon after: what is left, the restart take-back returns)."""
    end, given = clock() + budget, []
    for jid in ids:
        if clock() > end - 5.0:   # r11: a call that cannot end in time is not started
            print(f"worker stop: no time left to give back job {jid} (the restart take-back returns it)", file=sys.stderr, flush=True)
            continue
        try:
            repo.give_back(jid, worker_id)
            given.append(jid)
            print(f"worker stop: job {jid} given back to the queue", flush=True)
        except Exception as e:  # noqa: BLE001  (not given back: the restart take-back returns it, try counted)
            print(f"worker stop: job {jid} not given back ({e})", file=sys.stderr, flush=True)
    return given


def _give_back_on_stop(cfg, repo, *, exit_=os._exit) -> None:
    """One slot (owner 2026-11-30, NCH5773: a restart left job 85 'running' for its 15-min lease). On SIGTERM / SIGINT the job
    running now is given back to the queue at once (its try not counted, runs again in 30 s), its batch scripts are stopped, and the
    process ends. The scripts go on from where they stopped (as after a logout)."""
    import signal

    from . import loop, mac_run, relogin

    def _stop(sig, _frm):
        if relogin.IN_FLIGHT[0]:  # a re-login try is between its booking and its outcome: stop once the outcome is written
            if relogin.STOP_PENDING[0] is None:
                relogin.STOP_PENDING[0] = lambda: _stop(sig, None)
                print("worker stop: a re-login is in progress; stopping when its outcome is written", flush=True)
            return
        job = loop.CURRENT_JOB[0]
        n = mac_run.stop_scripts()
        if job:
            try:
                repo.give_back(job["id"], cfg.worker_id)
                print(f"worker stop: job {job['id']} ({job.get('step')}) given back to the queue, {n} script(s) stopped", flush=True)
            except Exception as e:  # noqa: BLE001  (not given back: its lease gives it back, as before)
                print(f"worker stop: job {job['id']} not given back ({e}); its lease returns it", file=sys.stderr, flush=True)
        else:
            print("worker stop: no job running", flush=True)
        exit_(0)

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)


if __name__ == "__main__":
    main()
