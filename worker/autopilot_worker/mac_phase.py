"""A phase_a / phase_b job done by the owner's Mac scripts (plan egm-mac §3, owner 2026-11-29), switched on per worker host with
WORKER_MAC_SCRIPTS=on. Off = the worker's own steps (pipeline.run_phase), so a rollback is one env change and a restart.

Phase A: the case laid out as a batch folder (mac_batch) -> tools/batch/phase_a.py. Phase B (on 「完成」): the desk written again ->
phase_b.py -> the Step 2 planner (mac_plan) -> apply_plan.py. The folder of a case stays at <WORKER_BATCH_ROOT>/<case id>/ between the
two phases (its ids.txt keeps a made case from being made twice). Nothing submits to the insurer (owner 2026-11-28).

A run that does not end clean (owner 2026-12-22, "it all should be automatic, should never stop and ask user"): a field the bundle lacks
-> pending_doc naming the document; what only the firm's user can answer -> the case waits with that line; everything else is our side:
the job runs again by itself (jobs.BACKOFF) and says so only after its last try. The scripts' lines for the case go on its timeline."""

from __future__ import annotations

import json
import re
import sys
import os
import subprocess
import threading
import time

from . import mac_batch, mac_headstart, mac_plan, mac_run, rules
from .case_lines import EVENT_MAX
from .create_spec import SpecError, pending_doc
from .jobs import MAX_TRIES, tried

# Rows a run may add to the case timeline: header rows (prep, rules, one odometer cost row; 4 kept as room) + TIMELINE_LINES script lines,
# all inside store.SCRIPT_ROWS so the newest lines are never cut (egm-mac r9). The script lines keep every step header
# ("== <n> ...") and the Step 2 planner line first, then fill with the newest lines.
TIMELINE_HEADERS = 4
TIMELINE_LINES = 36
AGAIN_LINES = 8  # of a later try that failed too: the case page shows the newest 100 rows; the whole output stays in <batch>/logs/
_KEEP_LINE = re.compile(r"^(== \d|.*Step 2 plan|.*closest match \()")


def enabled(env=None) -> bool:
    # "On", "1", "true" count too (review 2026-12-18): a mistyped value silently sent every case to the old in-worker Merimen
    # steps, which do not read the scripts' own marks
    return str((env if env is not None else os.environ).get("WORKER_MAC_SCRIPTS") or "").strip().lower() in ("on", "1", "true")


def root(env=None) -> str:
    e = env if env is not None else os.environ
    # one root per HOST (not per worker process): phase_a.py looks at its sibling batch folders for another case of the plate
    return e.get("WORKER_BATCH_ROOT") or os.path.join(mac_plan.MRM_BOT, "worker_batches")


# no customer details, only plate, Merimen case ids, the account name and the Step 2 plan (parts): the duplicate guard
# (ids.txt, create_*) and the "same estimate on a re-run" / ticked-names guards (plan_* marks, final_plan_ copy), egm-mac r5
KEEP_AFTER_DONE = re.compile(r"^(ids\.txt|create_submitted_.+|create_next_.+|plan_(made|applied|done|unloaded|notconfirmed|cpcat)_.+|plan_notes_.+\.json|phase_a_notes_.+\.json|final_plan_.+\.json)$")


def _stop_other_head_starts(batch: str, case: dict) -> None:
    """A head start of this plate left by another case (deleted or failed while it planned) must not plan beside this one."""
    try:
        mac_headstart.stop_others(os.path.dirname(os.path.abspath(batch)), _plate(case), batch)
    except Exception:  # noqa: BLE001  (best effort: never stops this case)
        pass


def purge(case: dict, env=None) -> list[str]:
    """Owner 2026-12-05: once a case is finished its customer files leave the Mac mini at once: the case's batch folder (PDFs,
    photos, up/ copies, data/<PLATE>.json, logs, head-start files) and ~/mrm-bot/{cases,report,uploads}_<case id>.json. Kept: the
    folder's ids.txt and create_submitted_/create_next_ marks (KEEP_AFTER_DONE: no customer details), which phase_a.py's
    duplicate guard reads so the same claim uploaded again stops as a duplicate instead of making a second Merimen case, and the
    Step 2 plan marks and plan copy that keep a re-run from ticking a second plan; and the
    plate-keyed files in ~/mrm-bot (s2/, photoplan.json, extmap_b4.json, state/) shared with the owner's own runs and rewritten by
    the next case of the plate. A still running head start of the case is ended first. Returns what was removed; what would not go
    is printed to the worker log."""
    import shutil

    from . import mac_headstart

    cid = str(case.get("id") or "")
    if not cid or "/" in cid or cid in (".", ".."):
        return []
    gone, left = [], []
    b = os.path.join(root(env), cid)
    if os.path.isdir(b) and not os.path.islink(b):
        plate = _plate(case)
        if plate:
            mac_headstart.stop(b, plate)
        for name in os.listdir(b):
            if KEEP_AFTER_DONE.match(name):
                continue
            f = os.path.join(b, name)
            try:
                if os.path.isdir(f) and not os.path.islink(f):
                    shutil.rmtree(f)
                else:
                    os.remove(f)
                gone.append(f)
            except OSError:
                left.append(f)
    # review r7: the full-page shots reportpar / createpar2_sinar keep after a failed save (names, NRIC, addresses, phones)
    plate = _plate(case)
    shots = [os.path.join(mac_plan.MRM_BOT, f"{x}_{plate}.png") for x in ("rep", "creg")] if plate and "/" not in plate else []
    for f in shots:
        try:
            os.remove(f)
            gone.append(f)
        except FileNotFoundError:
            pass
        except OSError:
            left.append(f)
    for x in ("cases", "report", "uploads"):
        f = os.path.join(mac_plan.MRM_BOT, f"{x}_{cid}.json")
        try:
            os.remove(f)
            gone.append(f)
        except FileNotFoundError:
            pass
        except OSError:
            left.append(f)
    if left:
        print(f"case {cid}: {len(left)} customer files not deleted after done: {', '.join(os.path.basename(x) for x in left[:5])}",
              file=sys.stderr, flush=True)
    return gone


_CASE_ID = re.compile(r"^[A-Za-z0-9_-]{6,80}$")


def left_batches(env=None, *, older_than: float = 3600.0, now=None) -> list[str]:
    """Case folders under the batch root that still hold customer files (anything but the KEEP_AFTER_DONE marks) and were not
    touched for an hour: the ones a finished or deleted case may have left behind."""
    import time as _t

    r, out = root(env), []
    t = _t.time() if now is None else now
    try:
        names = sorted(os.listdir(r))
    except OSError:
        return out
    for cid in names:
        b = os.path.join(r, cid)
        try:
            if not _CASE_ID.match(cid) or os.path.islink(b) or not os.path.isdir(b) or t - os.path.getmtime(b) < older_than:
                continue
            if any(not KEEP_AFTER_DONE.match(n) for n in os.listdir(b)):
                out.append(cid)
        except OSError:
            continue
    return out


def sweep_batches(repo, env=None, **kw) -> int:
    """Review 2026-12-18: purge() ran only in the checks step, so a case the user deleted (or one whose purge failed) kept its
    documents and photos on the Mac mini for ever. Hourly: every left folder whose case is deleted, done, or no longer in the
    database (and has no running job) is purged the same way. A case that is only waiting keeps its files. -> folders purged."""
    ids = left_batches(env, **kw)
    if not ids:
        return 0
    known = repo.case_ends(ids)  # {id: (plate, ended)}
    n = 0
    for cid in ids:
        if cid in known:
            plate, ended = known[cid]
        else:
            # not in the database: purged only when the database knows at least one of the other folders (a worker pointed at
            # another database must not empty every waiting case's folder) and the folder was untouched for a week
            plate, ended = "", bool(known) and cid in left_batches(env, older_than=7 * 86400.0, now=kw.get("now"))
        if ended and purge({"id": cid, "plate": plate}, env):
            n += 1
    return n


def _plate(case: dict) -> str:
    # the same cleaning as mac_batch, loop._plate_wait and PLATE_AHEAD_SQL (one plate key per case: review r6); build() refuses
    # anything that is not letters and digits, so no path is ever made from it
    return str(case.get("plate") or "").upper().replace(" ", "")


def kept_photo(case: dict, item: dict, base: str | None = None) -> str | None:
    """The desk photo an earlier Phase A/B of this case already wrote into its batch folder (<batch>/<PLATE>/<id>_<name>), so a
    put-back run and Phase B do not fetch all its photos again (owner 2026-12-02: as fast as the Mac). A desk id's photo never
    changes; write_batch writes each file whole (temp file + rename), so a file there is complete. None: not there."""
    if not (item.get("id") is not None and item.get("src_name") and case.get("id") is not None):
        return None
    path = os.path.join(base or root(), str(case["id"]), _plate(case), os.path.basename(mac_batch.photo_file(item)))
    try:
        return path if os.path.isfile(path) and not os.path.islink(path) and os.path.getsize(path) > 0 else None
    except OSError:
        return None


def _secs(t0: float, t1: float) -> str:
    return f"{max(t1 - t0, 0):.0f} s"


def _prep_line(case: dict, build_s: tuple[float, float], wait_s: tuple[float, float]) -> str:
    """One timeline row: where the time before the scripts went (files, case folder with the colour/odometer reads, another run)."""
    parts = []
    fetch = case.get("prep_files")
    if isinstance(fetch, dict):
        parts.append(f"files {fetch.get('seconds', 0):.0f} s ({fetch.get('fetched', 0)} fetched, {fetch.get('kept', 0)} already here)")
    parts.append(f"case folder {_secs(*build_s)}")
    if wait_s[1] - wait_s[0] >= 1:
        parts.append(f"waited for another case or the rules update {_secs(*wait_s)}")  # the span holds rules.refresh() too (egm-mac r9)
    return "Prepared: " + ", ".join(parts)


def _bytes(item: dict, url_key: str, fetch) -> bytes | None:
    """A file the loop already downloaded (`local`), else the Blob read in memory."""
    local = item.get("local")
    if local and os.path.exists(local):
        with open(local, "rb") as f:
            return f.read()
    url = item.get(url_key)
    if not (url and fetch):
        return None
    try:
        raw = fetch(url)
    except Exception:  # noqa: BLE001  (a file that cannot be read now: the script's own check names what is missing)
        return None
    from .jev_pages import MAX_PDF_BYTES

    return raw if raw and len(raw) <= MAX_PDF_BYTES else None  # fetch_bytes stops at the cap: a longer file would be cut


def _workshop(driver, lock: bool):
    if hasattr(driver, "_workshop_with_place") and not lock:
        return driver._workshop_with_place()
    w = driver.workshop(lock) if getattr(driver, "workshop", None) else None
    return w


_colour_final: set[str] = set()  # case ids whose colour Jev answered as final with none (plan #178 addendum)


EXTRAS_FILE = "colour_odometer.json"  # in the case's batch folder (2026-12-11, see _extras)


def _extras_key(case: dict) -> str:
    """The photos the colour and odometer are read from (pick_photos: by the desk names); another photo = another reading."""
    from . import jev_colour

    over, dash = jev_colour.pick_photos(case.get("desk") or [])
    return json.dumps([(over or {}).get("blob_path") or "", (dash or {}).get("blob_path") or ""])


def _extras(driver, case: dict, batch: str | None = None) -> dict:
    """Colour and odometer the documents lack, read from the photos by Jev (owner 2026-11-27 / 2026-11-29), as the report step does.
    2026-12-11 (web WUH1984: Phase B and every put-back read them again, the odometer with a second paid agent call, ~10-30 s): the
    answer is kept in the case's batch folder for the same two photos (same overview + same "Odometer Reading" photo) and reused by
    every later run of the case, also after a worker restart. A new photo or another name picks other photos and reads again;
    only a whole answer (colour AND odometer) is kept, so a missing one (Jev down, odometer unreadable or timed out) is read again
    exactly as before."""
    cache = os.path.join(batch, EXTRAS_FILE) if batch else ""
    key = _extras_key(case)
    if cache:
        try:
            with open(cache, encoding="utf-8") as f:
                kept = json.load(f)
            if kept.get("key") == key and isinstance(kept.get("got"), dict):
                # review r21: what the documents say now always wins over a kept photo reading (an RC uploaded after a
                # pending_doc stop brings the real colour)
                veh = (case.get("case_data") or {}).get("client_vehicle") or {}
                return {**kept["got"], **{k: veh[k] for k in ("colour", "odometer") if veh.get(k)}}
        except (OSError, ValueError):
            pass
    got = _extras_read(driver, case)
    if cache and got.get("colour") and got.get("odometer"):   # only a whole answer is kept: a missing colour / odometer is read again
        try:
            os.makedirs(batch, exist_ok=True)
            tmp = f"{cache}.{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"key": key, "got": got}, f, ensure_ascii=False)
            os.replace(tmp, cache)
        except OSError:
            pass
    return got


def _extras_read(driver, case: dict) -> dict:
    veh = (case.get("case_data") or {}).get("client_vehicle") or {}
    want = tuple(k for k in ("colour", "odometer") if not veh.get(k))
    fetch = getattr(driver, "fetch_bytes", None)
    if want and fetch:
        from . import jev_colour

        try:
            got = jev_colour.read(getattr(driver, "jev", None), case, fetch, want=want)
            veh = {**veh, **got}
            if got.get("colour_final") and not got.get("colour"):  # Jev answered, no colour on the list / no photo: a retry cannot help
                _colour_final.add(str(case.get("id") or ""))
        except Exception:  # noqa: BLE001  (Jev down: build_report says which field is missing)
            pass
    if "odometer" in want and not veh.get("odometer") and fetch:
        veh["odometer"] = _odo_by_claude(case, fetch) or ""
    return {"colour": veh.get("colour") or "", "colour_conf": veh.get("colour_conf"), "odometer": veh.get("odometer") or ""}


_odo_seen: dict[str, str] = {}
_odo_cost: dict[str, str] = {}  # case id -> its odometer read's cost line, put on the Phase A timeline (egm r3: every agent cost shown)


def _odo_by_claude(case: dict, fetch, *, runner=None) -> str:
    """Owner 2026-11-30 (NCH5773 left at 0, photo #6 read 234,326 km; DCD4004 the same): when Jev's digit reading is not sure, the
    "Odometer Reading" photo is read once more by Claude (the planner's `claude -p`, Read tool only, this one photo). Playbook 04:
    0 only when the number really cannot be read. '' when there is no such photo or no clear reading (the report then says 0 + check)."""
    from . import jev_colour
    from .report_spec import odo_number

    _, dash = jev_colour.pick_photos(case.get("desk") or [])
    key = (dash or {}).get("blob_path")
    if not key:
        return ""
    if key in _odo_seen:
        return _odo_seen[key]
    try:
        raw = fetch(key)
    except Exception:  # noqa: BLE001
        raw = None
    if not raw:
        return ""
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "odometer.jpg")
        with open(path, "wb") as f:
            f.write(raw)
        ask = (f"Read the image {path}. It is a car's instrument cluster. Reply with ONLY the TOTAL odometer reading (ODO) in whole km, "
               "digits only, no separators (not the trip meter, speed, rpm, fuel or clock; leave out a tenths digit). "
               "If the total odometer number cannot be read for sure, reply 0.")
        from . import agent

        r = agent.run(ask, tools="Read", add_dirs=(d,), cwd=d, timeout=180, runner=runner)
        if r.cost_usd is not None:
            _odo_cost[str(case.get("id") or "")] = "Odometer photo read a second time" + agent.cost_note(r)  # no "Claude" on the case page (owner 2026-12-01)
        if r.code in (124, 127):
            return ""
    lines = r.text.strip().splitlines()
    got = odo_number(lines[-1]) if r.code == 0 and lines else ""
    got = got if got and len(got) <= 7 else ""
    if r.code == 0:
        _odo_seen[key] = got  # a real answer (a number or "cannot read") is not asked again in this process
    return got


def _account_port(driver, case: dict) -> tuple[str | None, int | None]:
    """The scripts' account name for the org's own Chrome (tools/batch/mrm.py ACCOUNTS, or an auto account `a…` of plan #254) and
    that Chrome's port, from ONE snapshot. (None, None): the config gives the org no Chrome, or one the scripts do not know: never
    guessed (another account's window would make the case in the wrong account)."""
    from . import chrome_ports

    f = getattr(driver, "cdp_port_for", None)
    if not f:
        return "TC0607", None  # a driver without a port map (one Chrome on 9222)
    if chrome_ports.auto_on():  # port and account from the SAME snapshot (a tick may publish a new map in between)
        pm = chrome_ports.current()
        if pm.is_auto(case.get("org_id") or "") and not chrome_ports.scripts_support_auto():
            return None, None  # the batch scripts in use (checked now, after any pull) would send an auto account to TC0607's file
        port = pm.port(case.get("org_id") or "")
        acc = (pm.script_account(port) or mac_run.ACCOUNT_OF_PORT.get(str(port))) if port else None
        return (acc, int(port)) if acc else (None, None)
    try:
        port = f(case.get("org_id") or "")
    except Exception:  # noqa: BLE001
        port = None
    if not port:
        return None, None
    acc = mac_run.ACCOUNT_OF_PORT.get(str(port))
    # switch off: no port is handed to the scripts (mac_run._env picks it by account name, exactly as before plan #254)
    return (acc, None) if acc else (None, None)


def _scripts_old_now(case: dict) -> bool:
    from . import chrome_ports

    return chrome_ports.auto_on() and chrome_ports.current().is_auto(case.get("org_id") or "") and not chrome_ports.scripts_support_auto()


def _account(driver, case: dict) -> str | None:
    return _account_port(driver, case)[0]


def _chrome_gone(driver, case: dict, port_at_start: int | None, run, phase: str, common: dict):
    """Plan #254: a run that did not finish cleanly while the org's own Chrome went away or was started again on another port (an
    auto Chrome after a crash) is put back with its own error, so it is not looked at as a logout. It uses one of the job's tries
    (review r2): a run that keeps losing its Chrome ends after the last one like any other, never in an endless loop. None = not such
    a run (a normal failure)."""
    from .pipeline import Outcome

    from . import chrome_ports

    if run.photo_stage and run.code != 0:
        # playbook 06: a Phase B photo write that broke half way is never put back, a person looks. The Chrome usually goes away
        # while a photo script is writing; the next script then sees it (exit 76), so a 76 here is such a break too (plan #254 r7)
        if getattr(run, "chrome_changed", False):
            run.stops.insert(0, f"{run.plate}: the photo work in Merimen broke half way (the account's Chrome was restarted): look at the case's photos in Merimen, then press Try again (playbook 06)")
        return None
    if getattr(run, "chrome_changed", False):  # the script itself saw another Chrome (or none) on the port: never a stop
        return Outcome("requeue", error="chrome_restarted", stop_error="chrome_restarted",
                       event=f"Phase {phase} interrupted (the account's Chrome was restarted). It runs again by itself from where it stopped."[:EVENT_MAX],
                       **common)
    if not port_at_start or run.code == 0:
        return None
    # only positive evidence: the org's Chrome is proven on ANOTHER port now. No port in this tick's map is "not known" (a slow
    # DevTools answer), never taken as a restart: the run's own stop or put-back stands
    now_port = chrome_ports.current().port(case.get("org_id") or "")
    if now_port is None or now_port == port_at_start:
        return None
    return Outcome("requeue", error="chrome_restarted", stop_error="chrome_restarted",  # the last try waits for a person (r7)
                   event=f"Phase {phase} interrupted (the account's Chrome was restarted). It runs again by itself from where it stopped."[:EVENT_MAX],
                   **common)


# Several cases' scripts run side by side on one host (WORKER_SLOTS > 1, owner 2026-12-02 "a & B": as many cases at once as on the
# Mac, up to ~6), as the owner's own runs do: phase_a.py runs a batch's plates in parallel, and mrm.py registers every run in
# ~/mrm-bot/state/run/ and closes tabs only when it is the last one. The files they all rewrite (photoplan.json, extmap_b4.json) are
# written under their own file lock by the scripts (naming.py, apply_plan.py); everything else they write is per plate.
# The rules pull is the one thing that never runs beside a script: it changes the checkout and ~/mrm-bot under it.
PULL_DUE = 7200.0  # RULES_DIR set: a pull older than this waits for the running scripts (and holds new ones back); fresher = skipped
PULL_WAIT_MAX = 600.0  # review r7: a due pull waits this long for the running scripts at most, then runs on the current commit
WANT_MAX = 3 * 3600.0  # a pull-wanted mark not touched for this long is a leftover (its waiter touches it; scripts stop at 2 h)
_PULL_TRY = {"at": 0.0}  # when this process last ran rules.refresh() (worked or not: a failing pull must not hold every run back)


def _state(*parts: str) -> str:
    d = os.path.join(mac_plan.MRM_BOT, "state")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, *parts)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:  # EPERM: it exists
        return True


def _want_holder() -> str:
    """The pull that is waiting for the running scripts ("" when none): runs that start now wait for it."""
    f = _state("worker_pull.want")
    try:
        tok = open(f, encoding="utf-8").read().strip()
        age = time.time() - os.path.getmtime(f)
    except OSError:
        return ""
    try:
        pid = int(tok.split(":", 1)[0])
    except ValueError:
        pid = 0
    if age > WANT_MAX or not pid or (pid != os.getpid() and not _alive(pid)):
        try:
            os.remove(f)
        except OSError:
            pass
        return ""
    return tok


class _HostLock:
    """A script run on this host: a SHARED lock on state/worker_run.lock (other cases' scripts run beside it). The rules pull
    (refresh) takes it EXCLUSIVELY first, so the checkout and ~/mrm-bot never change under a running script and a job never mixes
    two commits. A pull that would have to wait for other cases' scripts is skipped (the job runs on the commit the checkout is on,
    and its line says so), unless this process has not pulled for PULL_DUE: then it waits, and runs that start meanwhile wait behind
    it (state/worker_pull.want), so a busy host still gets the owner's rule changes. __enter__ -> the rules line for the timeline;
    RulesMissing from refresh() leaves nothing locked."""

    def __init__(self, refresh=None):
        self.refresh = refresh or rules.refresh
        self.f = None
        self.line = None

    def _take(self, how: int, *, wait: bool, until=None) -> bool:
        import fcntl

        from . import progress

        while True:
            try:
                fcntl.flock(self.f, how | fcntl.LOCK_NB)
                return True
            except BlockingIOError:
                if not wait or (until and until()):
                    return False
                if mac_run.STOPPING:  # a deploy restart: this wait must not outlive the stop (review r4)
                    raise WorkerStopping()
                progress.tick()  # waiting for another case's script is not "stuck" (egm r5)
                time.sleep(2)

    def __enter__(self) -> str:
        if self.line is None:  # entered once: the call sites take the line (and a RulesMissing) before their `with`
            self.line = self._enter()
        return self.line

    def _enter(self) -> str:
        import fcntl

        from . import progress

        self.f = open(_state("worker_run.lock"), "a")
        try:
            if self._take(fcntl.LOCK_EX, wait=False) or (self._due() and self._wait_pull()):
                try:
                    _PULL_TRY["at"] = time.time()
                    try:
                        line = self.refresh()
                    except rules.RulesMissing as e:
                        if e.transient:  # review r22/r23: a passing failure makes the next job due again (redoes the sync); a lasting one does not stall the host
                            _PULL_TRY["at"] = 0.0
                        raise
                finally:
                    self._drop_want()
                    self._take(fcntl.LOCK_SH, wait=True)  # not atomic: another pull may slip in between, so the commit is read again
                return self._same(line)
            while _want_holder():  # a due pull waits for the running scripts: no new one starts before it
                if mac_run.STOPPING:
                    raise WorkerStopping()
                progress.tick()
                time.sleep(2)
            self._take(fcntl.LOCK_SH, wait=True)
            return f"Rules: {rules.sha() or '?'} (not pulled: another case's script was running)"
        except BaseException:
            self.f.close()
            raise

    def _due(self) -> bool:
        """Only a real rules checkout (RULES_DIR) is worth holding the host for: without it refresh() pulls nothing."""
        return bool(os.environ.get("RULES_DIR")) and time.time() - _PULL_TRY["at"] >= PULL_DUE

    def _wait_pull(self) -> bool:
        """Mark the pull as wanted and wait for the running scripts; False when another pull of this process ran meanwhile."""
        import fcntl
        import threading as _t

        self.tok = f"{os.getpid()}:{_t.get_ident()}"
        if not _want_holder():
            with open(_state("worker_pull.want"), "w", encoding="utf-8") as w:
                w.write(self.tok)
        t0 = time.time()
        def stop() -> bool:
            try:
                os.utime(_state("worker_pull.want"))  # still waiting: never taken for a leftover
            except OSError:
                pass
            if time.time() - t0 >= PULL_WAIT_MAX:
                # review r7: one long or hung script must not hold every other case of the host back: give up, run on the current
                # commit, and try the pull again only after another PULL_DUE (the mark is dropped by the caller)
                _PULL_TRY["at"] = time.time()
                return True
            return not self._due()

        got = False
        try:
            got = self._take(fcntl.LOCK_EX, wait=True, until=stop)
        finally:
            if not got:
                self._drop_want()
        return got

    def _drop_want(self) -> None:
        if _want_holder() == getattr(self, "tok", None):
            try:
                os.remove(_state("worker_pull.want"))
            except OSError:
                pass

    @staticmethod
    def _same(line: str) -> str:
        """The refresh line, or the commit the checkout is on now when another pull moved it before this run's shared lock."""
        if not os.environ.get("RULES_DIR") or not line.startswith("Rules: "):
            return line
        now = rules.sha()
        was = line[len("Rules: "):].split(" ", 1)[0]
        return line if not now or now == was else f"Rules: {now} (pulled again by another case just before this one started)"

    def __exit__(self, *exc):
        import fcntl

        try:
            fcntl.flock(self.f, fcntl.LOCK_UN)
        finally:
            self.f.close()


def _lock(_account: str, refresh=None) -> _HostLock:
    return _HostLock(refresh)


class PhotoUnreadable(Exception):
    """A desk photo or a case PDF could not be read from the Blob: the scripts would skip it without a word, so the job is tried again
    later. Its error code is NOT "photos": a Phase A that gave up on it never ran, and followup_steps lets Phase B start on top of a
    Phase A whose error starts with "photos"."""

    def __init__(self, what: str, names: str):
        super().__init__(names)
        self.what = what


class NoDocuments(Exception):
    """The case has no PDF: Phase A would end clean with no documents in Merimen (the worker's own run_docs stops: no_documents)."""


# What a run printed that waits for the firm's user: only they can answer it, so it shows at once and first (owner 2026-11-29,
# 2026-11-30, 2026-12-18). The Manager / Adjuster / workshop name saved on the website is not in Merimen, a photo has no name, or
# Merimen may already hold this claim.
_USER = re.compile(r"Merimen's list has no |workshop not matched|NEEDS A NAME|another website case already made|new open cases of this plate|set the case's Adjuster")
# Create was pressed and Merimen's answer is not known: the case is looked for again a few times and never made a second time; then a
# person looks in Merimen, because a second case there cannot be undone
_UNCLEAR = re.compile(r"not created again|no case in the worklist after the submit|pressed Create for this plate and its result is not known")
UNCLEAR_TRIES = 4  # 30 s, 2 min and 10 min apart
WHY_MAX = 200


def _again(phase: str, why: str, driver, common: dict | None = None, *, tries: int = MAX_TRIES):
    """The put-back of a job that failed on our side or at a step in Merimen: it runs again by itself after a growing wait
    (jobs.BACKOFF); every script skips what Merimen already has. None = this was the last try (or a driver that does not know its
    try: a test, a tool)."""
    from .pipeline import Outcome

    n = getattr(driver, "attempts", None)
    if n is None or n >= tries:
        return None
    why = re.sub(r"^STOP: ", "", why).rstrip(". ")
    why = why if len(why) <= WHY_MAX else why[: WHY_MAX - 1].rstrip() + "…"
    return Outcome("requeue", event=f"Phase {phase} interrupted ({why}). It runs again by itself from where it stopped.", **(common or {}))


def _ours(phase: str, why: str, driver, error: str, common: dict | None = None):
    """_again until the last try; then the case says that our side stopped, with the reason, and asks the user for nothing."""
    from .pipeline import Outcome

    n = getattr(driver, "attempts", None)
    return _again(phase, why, driver, common) or Outcome(
        "failed", case_status="waiting_user", error=error,
        event=(f"Phase {phase} stopped" + (f" on our side after {tried(n)}" if n else "") + f". {why}")[:EVENT_MAX], **(common or {}))


def _unreadable(e: PhotoUnreadable, phase: str, driver):
    return _ours(phase, f"a {e.what} could not be read: {e}", driver, "mac_file_read")


def _no_account(case: dict, phase: str, driver=None):
    from . import chrome_ports
    from .pipeline import Outcome

    pm = chrome_ports.current()
    org = case.get("org_id") or ""
    if pm.is_auto(org) or (pm.on and org not in pm.org_accounts):  # an auto org, or one this tick has not listed yet
        # plan #254: the org's own Chrome is not up (yet) or the worker computer is full: the job waits, it is not a stop
        return Outcome("requeue", error="chrome_wait", event=f"Phase {phase} waits for this account's Chrome on the worker computer")
    return _ours(phase, "This account has no worker Chrome yet: on the worker host map its Chrome port to a Merimen account in MRM_PORT_ACCOUNTS "
                        "(for example 9322:TC0607), or list the org in WORKER_ORG_ACCOUNTS, and restart the worker", driver, "no_account")


def _keep_model(batch: str, plate: str, data: dict) -> dict:
    """phase_a writes the model it picked (modelValue / modelText) into ~/mrm-bot/cases_<case id>.json and meta.json, not into
    data/<PLATE>.json; phase_b and the Step 2 draft read data/<PLATE>.json. Carry it over (an earlier data file, then cases_*.json)."""
    veh = data["case"]["veh"]
    for path in (os.path.join(batch, "data", f"{plate}.json"),
                 os.path.join(mac_plan.MRM_BOT, f"cases_{os.path.basename(os.path.normpath(batch))}.json")):
        try:
            got = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        old = (got.get("case") or got.get(plate) or {}).get("veh") or {} if isinstance(got, dict) else {}
        for k in ("modelValue", "modelText"):
            if old.get(k) and not veh.get(k):
                veh[k] = old[k]
    return data


def _ids_file(path: str) -> set[str]:
    """The plates ids.txt holds a case for (an empty file, written by a run whose create made nothing, holds none)."""
    try:
        return {ln.split()[0] for ln in open(path, encoding="utf-8") if len(ln.split()) == 3}
    except OSError:
        return set()


def build(case: dict, *, driver, lock: bool, base: str | None = None, need_docs: bool = False) -> str:
    """Write the case's batch folder; returns its path. Raises SpecError like the worker's own create step, PhotoUnreadable for a
    photo or PDF that did not read, NoDocuments (need_docs: Phase A uploads them) for a case with no PDF."""
    plate = _plate(case)
    # owner 2026-11-30 (NCH5773): a lone RH name in a run of LH photos is a naming mistake -> the other side, written to
    # report/side_fixes_<PLATE>.json for the report (playbook 03)
    desk, flips = mac_batch.fix_lone_sides(case.get("desk") or [])
    names = [d.get("final_name") or d.get("model_name") or "" for d in desk]
    if not re.fullmatch(r"[A-Z0-9]{1,20}", _plate(case)):
        # review r5: the plate becomes a folder and file name on this Mac ("../.." or "N/A" would leave the case folder or crash):
        # only letters and digits ever reach a path
        raise SpecError("missing_data", "plate") if not _plate(case) else SpecError("plate_unusable", _plate(case)[:30])
    prof = (driver.profile() if getattr(driver, "profile", None) else None) or {}
    ws = _workshop(driver, lock)
    b = os.path.join(base or root(), str(case["id"]))
    data = mac_batch.data_json(case, profile=prof, workshop=ws or {}, photo_names=names, extras=_extras(driver, case, b))
    if case.get("merimen_caseid") or plate in _ids_file(os.path.join(b, "ids.txt")):  # after the create only: before it, s1 picks the model again (the RC may have been replaced)
        data = _keep_model(b, plate, data)
    fetch = getattr(driver, "fetch_bytes", None)
    files = [(f.get("name") or "", _bytes(f, "url", fetch)) for f in case.get("files") or [] if str(f.get("name") or "").lower().endswith(".pdf")]
    photos = {mac_batch.photo_file(d): _bytes(d, "blob_path", fetch) for d in desk if d.get("src_name")}
    if need_docs and not files:
        raise NoDocuments()
    bad = [n for n, r in files if not r]
    if bad:
        raise PhotoUnreadable("document", ", ".join(bad)[:120])
    gone = [k.split("_", 1)[-1] for k, v in photos.items() if not v]
    if gone:
        raise PhotoUnreadable("photo", ", ".join(gone)[:120])
    ids = (str(case["merimen_caseid"]), str(case["merimen_extid"])) if case.get("merimen_caseid") and case.get("merimen_extid") else None
    out = mac_batch.write_batch(base or root(), case, data, desk=desk, files=[(n, r) for n, r in files if r],
                                 photos={k: v for k, v in photos.items() if v}, extras=case.get("extras") or [], ids=ids,
                                 model_text=data["case"]["veh"].get("modelText", ""))
    with open(os.path.join(out, "report", f"side_fixes_{plate}.json"), "w", encoding="utf-8") as f:
        json.dump([{"old": o, "new": n} for o, n in flips], f, ensure_ascii=False)
    return out


GUESS_LINES = 6  # inside SCRIPT_ROWS with the 4 header rows and TIMELINE_LINES
_FIRST_GUESS = re.compile(r"colou?r|impact|model|Liberty|branch|odometer|Inspected", re.I)


def _guesses(batch: str, plate: str) -> list[str]:
    """Every guess the worker took when it built the case data (plan #178 Risks: "the guess is in the report line"; owner
    2026-11-30 never skip silently): Liberty branch from the postcode, model from the schedule, impact tie, colour confidence,
    odometer, city / postcode guesses. They are in data/<PLATE>.json "notes"; one timeline line each (egm-178 r1)."""
    try:
        with open(os.path.join(batch, "data", f"{plate}.json"), encoding="utf-8") as f:
            notes = json.load(f).get("notes") or []
    except (OSError, ValueError):
        return []
    notes = [str(n) for n in notes if str(n).strip()]
    # the plan's Risks guesses first (colour confidence, impact, model, Liberty branch), then addresses: a long list loses the
    # least important ones, and the last line says how many were left out (egm-178 r2)
    first = lambda n: 0 if _FIRST_GUESS.search(n) else 1  # noqa: E731
    notes = sorted(notes, key=first)
    out = [mac_run.no_vendor(f"Guessed: {n}")[:EVENT_MAX] for n in notes[:GUESS_LINES]]
    if len(notes) > GUESS_LINES:
        out[-1] = f"Guessed: {len(notes) - GUESS_LINES + 1} more, in the case data"
    return out


def _spec_stop(e: SpecError, case: dict, phase: str, driver=None):
    """A create / report field the documents lack (plan #178 §3): every code pending_doc names a document for (missing_data,
    insurer_unknown, client_insurance, liberty_branch) waits for that document; Jev giving no colour at all (colour_unknown, Jev
    down) is put back like any failure on our side; the rest stop with their code (egm-178 r1)."""
    from .pipeline import Outcome

    final = str(case.get("id") or "") in _colour_final
    _colour_final.discard(str(case.get("id") or ""))
    if e.code == "colour_unknown" and not final:  # Jev never answered: ours to look at, not the photo's fault
        return _ours(phase, "The car colour could not be read: the photo reader gave no answer", driver, e.code)
    if e.code in ("colour_unknown", "colour_final"):  # the reason and the fix in words (owner 2026-11-30), shown as a hand note
        return Outcome("failed", case_status="waiting_user", error=e.code,
                       event=f"Phase {phase} stopped. The car colour was not found in the photos: add a clear photo of the whole car, then press Try again")
    if e.code == "plate_unusable":  # review r6: a plate is there but is not letters and digits: not a missing RC
        return Outcome("failed", case_status="waiting_user", error=e.code,
                       event=f"Phase {phase} stopped. The plate {e.detail!r} has characters other than letters and digits, so it cannot be used "
                             "for this case's files. Our side: we fix the plate and run it again"[:EVENT_MAX])
    doc = pending_doc(e.code, e.detail, case.get("case_data"))
    if doc:
        return Outcome("failed", case_status="pending_doc", pending_doc=doc, error="documents", event=f"{_plate(case)} pending {doc}".strip())
    return Outcome("failed", case_status="waiting_user", error=e.code,
                   event=(f"Phase {phase} stopped. {e.code}" + (f" ({e.detail})" if e.detail else ""))[:EVENT_MAX])


def _logged_out(run: mac_run.MacRun, phase: str, common: dict):
    """Merimen logged out during the run: put back (the loop sees the mark, logs in again and puts the job back without using a
    try); every script skips what Merimen already has, and ids.txt keeps a made case from being made again."""
    from . import login_seen
    from .pipeline import Outcome

    login_seen.mark()
    return Outcome("requeue", stop_error="session", event=f"Phase {phase} paused. Merimen logged out during the batch scripts", **common)


class WorkerStopping(Exception):
    """The worker is stopping (a deploy restart) while this job waited for the host lock: no script was started."""


def _restart_outcome(phase: str):
    """A job that only waited when the worker stopped: given back like a script the stop cut off, its try not counted."""
    from .pipeline import Outcome

    return Outcome("requeue", error="worker_restart",
                   event=f"Phase {phase} interrupted (the worker was restarted). It runs again by itself from where it stopped."[:EVENT_MAX])


def _failed(run: mac_run.MacRun, phase: str, driver, common: dict):
    """A run that did not end clean (owner 2026-12-22: "it all should be automatic, should never stop and ask user"). Only what the
    firm's user alone can answer stops the case at once (_USER); a script that was killed, crashed, ran out of time or met a step that
    did not go through runs again by itself. Every script skips what Merimen already has and a made case is never made again (ids.txt,
    create_submitted / create_next), as after a logout."""
    from .pipeline import Outcome

    error, killed = f"mac_phase_{phase.lower()}", run.code < 0
    if killed and mac_run.STOPPING:
        # the worker itself stopped the script (a deploy restart): not a try of the job, whatever its count, as in the one-slot
        # worker (GIVE_BACK_SQL). store.WAITS gives the try back and leaves the case's error alone (review 2026-12-18)
        return Outcome("requeue", error="worker_restart",
                       event=f"Phase {phase} interrupted (the worker was restarted). It runs again by itself from where it stopped."[:EVENT_MAX], **common)

    def stop(why: str):
        return Outcome("failed", case_status="waiting_user", error=error, event=f"Phase {phase} stopped. {why}"[:EVENT_MAX], **common)

    if (user := next((s for s in run.stops if _USER.search(s)), None)):
        return stop(user)
    if (unclear := next((s for s in run.stops if _UNCLEAR.search(s)), None)):
        return _again(phase, unclear, driver, common, tries=UNCLEAR_TRIES) or stop(unclear)
    if run.photo_stage and any(" crashed: " in s for s in run.stops) and not killed:
        # playbook 06: "A Phase B photo write (upload, relabel, reorder) that broke half way is never put back: a person looks".
        # A worker restart is not such a break: the job is given back as in the one-slot worker, and phase_b.py goes on from its
        # own marks (oldplan_<PLATE>, phase_b_upload_<PLATE>), as after a logout.
        return stop(f"{run.plate}: the photo work in Merimen broke half way: look at the case's photos in Merimen, then press Try again (playbook 06)")
    why = "a script was stopped from outside" if killed else run.stops[0] if run.stops else f"phase_{phase.lower()}.py ended with code {run.code}"
    return _ours(phase, why, driver, error, common)


def _fresh_catalogue(batch: str, plate: str) -> bool:
    """phase_a.py's step 12 wrote this run's Step 2 catalogue: s2/cat_<PLATE>.json exists and is not older than this Phase A's
    final names (report/final_<PLATE>.json). Step 12 prints no STOP when it fails, and an older catalogue (an earlier case of the
    plate, the owner's own run) would otherwise feed Phase B's draft and full plan (egm-mac r20)."""
    cat = os.path.join(mac_plan.MRM_BOT, "s2", f"cat_{plate}.json")
    try:
        return os.path.getmtime(cat) >= os.path.getmtime(os.path.join(batch, "report", f"final_{plate}.json"))
    except OSError:
        return False


def _no_catalogue(batch: str, plate: str, driver, common: dict):
    """A live Phase A (SPEC on) that left no fresh catalogue runs again (the scripts skip what Merimen has). None = the catalogue is
    there, or SPEC is not 1."""
    if os.environ.get("SPEC", "1") != "1" or _fresh_catalogue(batch, plate):  # as phase_a.py: any value but 1 skips step 12
        return None
    why = ("Step 2 catalogue not written by phase_a.py (step 12)" if os.path.exists(os.path.join(batch, "report", f"final_{plate}.json"))
           else "phase_a.py wrote no final photo names (step 9)")
    return _ours("A", f"{plate}: {why}", driver, "mac_phase_a", common)


def _lines(run: mac_run.MacRun, limit: int = TIMELINE_LINES, driver=None) -> list[str]:
    # owner 2026-12-01: users never see "Claude"; the scripts' own lines can name it (phase_a.py's car-model row), egm-mac r8
    lines = list(run.lines)
    if not run.ok and (getattr(driver, "attempts", None) or 1) > 1:
        return [mac_run.no_vendor(x)[:EVENT_MAX] for x in lines[-AGAIN_LINES:]]
    keep = [i for i, l in enumerate(lines) if _KEEP_LINE.match(l)][-limit:]
    room = limit - len(keep)
    rest = [i for i in range(len(lines)) if i not in set(keep)]
    pick = sorted(set(keep) | set(rest[-room:] if room > 0 else []))
    return [mac_run.no_vendor(lines[i])[:EVENT_MAX] for i in pick]


def _minutes(run: mac_run.MacRun) -> str | None:
    t = (run.timing or {}).get("TOTAL")
    return f"{float(t) / 60:.1f}" if isinstance(t, (int, float)) else None


def _with_odo(case: dict, o):
    """An odometer read made while building the batch shows its cost on this phase's outcome, whatever the outcome (egm r6).
    Every event line is also scrubbed of vendor wording here: a script STOP or crash line becomes the case's own line and the
    stopped-case popup (owner 2026-12-01: users never see "Claude", egm-mac r9)."""
    from dataclasses import replace

    odo = _odo_cost.pop(str(case.get("id") or ""), "")
    o = replace(o, script_lines=[odo] + list(o.script_lines or [])) if odo else o
    scrub = {k: mac_run.no_vendor(v)[:EVENT_MAX] for k in ("event", "stale_event") if isinstance(v := getattr(o, k, None), str) and v}
    return replace(o, **scrub) if scrub else o


def phase_a(case: dict, **k):
    return _with_odo(case, _phase_a(case, **k))


def phase_b(case: dict, **k):
    return _with_odo(case, _phase_b(case, **k))


PRESSED_LINE = "Create was pressed in Merimen and no case id came back: a Merimen case may exist"


def _phase_a(case: dict, *, writes: bool, driver, base: str | None = None, runner=mac_run.phase_a):
    from .pipeline import Outcome

    only = os.environ.get("MERIMEN_CREATE_ONLY_CASE") or ""
    if writes and only and str(case.get("id")) != only:
        writes = False  # the supervised first live case: every other case is only tested (as the worker's own steps leave it alone)
    t_build = time.monotonic()
    try:
        batch = build(case, driver=driver, lock=writes, base=base, need_docs=True)
    except SpecError as e:
        return _spec_stop(e, case, "A", driver)
    except NoDocuments:
        return Outcome("failed", case_status="pending_doc", pending_doc="documents", error="documents", event=f"{_plate(case)} pending documents".strip())
    except PhotoUnreadable as e:
        return _unreadable(e, "A", driver)
    acc, port = _account_port(driver, case)
    if not acc:
        return _no_account(case, "A", driver)
    prof = (driver.profile() if getattr(driver, "profile", None) else None) or {}
    t_wait = time.monotonic()
    try:
        lock = _lock(acc, rules.refresh)
        rules_line = lock.__enter__()  # the rules are pulled before any script of this host runs again (or the pull is skipped)
    except WorkerStopping:
        return _restart_outcome("A")
    except rules.RulesMissing as e:
        return _ours("A", str(e), driver, "rules_missing")
    with lock:
        _stop_other_head_starts(batch, case)
        if _scripts_old_now(case):  # checked again after the pull above: an old mrm.py would use TC0607's session file
            return _no_account(case, "A", driver)
        prep = _prep_line(case, (t_build, t_wait), (t_wait, time.monotonic()))
        run = runner(batch, _plate(case), account=acc, port=port, test=not writes, done=bool(case.get("photos_done_at")),
                     manager=prof.get("manager") or "", adjuster=prof.get("adjuster") or "")
    # a test run makes no case: an id it read (the worklist, an old ids.txt) is never stored as this case's
    new_ids = writes and run.case_id and not case.get("merimen_caseid")
    ids = {"merimen_caseid": run.case_id, "merimen_extid": run.ext_id} if new_ids else {}
    if new_ids and getattr(driver, "record", None):
        try:
            driver.record(run.case_id, run.ext_id)
        except Exception:  # noqa: BLE001  (the outcome below stores the ids too)
            pass
    odo = _odo_cost.pop(str(case.get("id") or ""), "")
    guesses = _guesses(batch, _plate(case))  # their rows come out of the script lines' share, so SCRIPT_ROWS still holds
    # review r18: a report field Phase A had to guess is kept for the Phase B ready event (mac_run.phase_b reads
    # phase_a_notes_<P>.json), on every outcome and never shrunk: a later run finds the field filled and cannot see the guess again
    nf = os.path.join(batch, f"phase_a_notes_{_plate(case)}.json")
    try:
        guessed = [str(n) for n in json.load(open(nf, encoding="utf-8")) or []]
    except (OSError, ValueError, TypeError):
        guessed = []
    new_g = [n for n in run.notes if "REPORT FIELD GUESSED" in n and n not in guessed] if writes else []  # r19: never a test run's
    guessed += new_g
    if new_g:
        try:
            with open(nf, "w", encoding="utf-8") as f:
                json.dump(guessed, f)
        except OSError:
            pass
    # review r11: phase_a.py keeps its Create press in the batch folder (create_submitted_<P>); with no case id back, the case says
    # so in its events, which the website reads (case-delete.ts MAY_EXIST: never deleted with a refund, the pop-up warns)
    pressed = [PRESSED_LINE] if writes and not run.case_id and not case.get("merimen_caseid") \
        and os.path.exists(os.path.join(batch, f"create_submitted_{_plate(case)}")) \
        and os.path.exists(os.path.join(batch, f"create_next_{_plate(case)}")) else []   # r12: Next was really pressed (phase_a.py next_pressed)
    common = dict(script_lines=[prep, rules_line] + pressed + ([odo] if odo else []) + guesses + _lines(run, TIMELINE_LINES - len(guesses) - len(pressed), driver),
                  browser_minutes=_minutes(run), **ids)
    if run.logged_out:
        return _logged_out(run, "A", common)
    if (gone := _chrome_gone(driver, case, port, run, "A", common)):
        return gone
    if not run.ok:
        return _failed(run, "A", driver, common)
    if not writes:
        return Outcome("done", event="Phase A test run (TEST=1): Merimen was not changed.", **common)
    if (late := _no_catalogue(batch, _plate(case), driver, common)):
        return late
    try:  # playbook 07 Step 2 head start: plan on the names the desk has now, while the user names (or Phase B's photo work runs)
        mac_headstart.start(batch, _plate(case))
    except Exception:  # noqa: BLE001  (no head start: Phase B plans in full, as before)
        pass
    done = bool(case.get("photos_done_at"))
    moves = case.get("status") in ("phase_a", None)
    nxt = ("phase_b" if done else "waiting_user") if moves else None
    return Outcome("done", case_status=nxt, enqueue=(["phase_b"] if nxt == "phase_b" else []), partial=False,
                   event=("Phase A done by the batch scripts. 照片命名台 ready." + (" Check: " + "; ".join(guessed) if guessed else ""))[:EVENT_MAX], **common)


def _phase_b(case: dict, *, writes: bool, driver, base: str | None = None, runner=mac_run.phase_b, planner=mac_headstart.plan):
    from .pipeline import Outcome

    only = os.environ.get("MERIMEN_CREATE_ONLY_CASE") or ""
    if writes and only and str(case.get("id")) != only:
        writes = False  # the supervised first live case: every other case is only tested in Phase B too
    if not case.get("merimen_caseid"):
        return _ours("B", "The case is not in Merimen yet (Phase A did not finish)", driver, "mac_phase_b")
    t_build = time.monotonic()
    try:
        batch = build(case, driver=driver, lock=False, base=base)
    except SpecError as e:
        return _spec_stop(e, case, "B", driver)
    except PhotoUnreadable as e:
        return _unreadable(e, "B", driver)
    acc, port = _account_port(driver, case)
    if not acc:
        return _no_account(case, "B", driver)
    prof = (driver.profile() if getattr(driver, "profile", None) else None) or {}
    t_wait = time.monotonic()
    try:
        lock = _lock(acc, rules.refresh)
        rules_line = lock.__enter__()  # the rules are pulled before any script of this host runs again (or the pull is skipped)
    except WorkerStopping:
        return _restart_outcome("B")
    except rules.RulesMissing as e:
        return _ours("B", str(e), driver, "rules_missing")
    with lock:
        _stop_other_head_starts(batch, case)
        if _scripts_old_now(case):  # checked again after the pull above: an old mrm.py would use TC0607's session file
            return _no_account(case, "B", driver)
        prep = _prep_line(case, (t_build, t_wait), (t_wait, time.monotonic()))
        run = runner(batch, _plate(case), planner=planner, account=acc, port=port, test=not writes,
                     manager=prof.get("manager") or "", adjuster=prof.get("adjuster") or "",
                     guard=getattr(driver, "guard", None) or (lambda: True))
    odo = _odo_cost.pop(str(case.get("id") or ""), "")  # a read made while building Phase B's batch (egm r5: every cost shown)
    common = dict(script_lines=[prep, rules_line] + ([odo] if odo else []) + _lines(run, driver=driver))
    if run.undone:  # not a stop for a person: the next 完成 press is a new Phase B (followup_steps: Done later than this job)
        return Outcome("done", event="Phase B not continued: 完成 was taken back or a photo name changed during the run. "
                                     "It starts again when 完成 is pressed.", **common)
    if run.logged_out:
        return _logged_out(run, "B", common)
    if (gone := _chrome_gone(driver, case, port, run, "B", common)):
        return gone
    if run.again and run.ok:   # owner 2026-12-06 ("try for 1 time only"): a Select Parts save not confirmed / page not loaded
        why = run.again_why or "Select Parts did not go through (a save not confirmed, or the page did not load)"
        return Outcome("requeue", event=f"Phase B interrupted ({why}). It runs once more by itself.", **common)
    if not run.ok:
        # review round 12: the notes stay OFF the stop event (they are NOTE lines on the timeline and come back on the ready event
        # of the next run of these names): the web reads the stop kind from the event's words (case-stop.ts), and a note's words
        # ("check the estimate", ADD?) would change that kind
        return _failed(run, "B", driver, common)
    if not writes:
        return Outcome("done", event="Phase B test run (TEST=1): the plan was made, Merimen was not changed.", **common)
    for f in (f"oldplan_{_plate(case)}.json", f"phase_b_upload_{_plate(case)}"):  # this Phase B ended clean: a new 完成 starts fresh
        try:
            os.remove(os.path.join(batch, f))
        except OSError:
            pass
    # owner 2026-12-06 14:40: what Step 2 tried once and could not do is shown with the result, never a stop
    notes = ("" if not run.notes else f" The worker tried these once and went on, check them in Merimen before submitting "
             f"({len(run.notes)}): " + " | ".join(run.notes))
    return Outcome(
        "done", case_status="checking", enqueue=["checks"],
        event=f"Ready to submit in Merimen by hand (Phase B done by the batch scripts).{notes}"[:EVENT_MAX],
        require_snapshot=case.get("photos_snapshot"),
        stale_event="Phase B saved, but the names changed meanwhile. A new Phase B runs once 完成 is pressed on the new names", **common,
    )


def run(phase: str, case: dict, *, writes: bool, driver):
    writes = writes and os.environ.get("MERIMEN_DRYRUN") != "on"  # MERIMEN_DRYRUN=on wins, as for the worker's own steps: TEST=1
    return phase_a(case, writes=writes, driver=driver) if phase == "A" else phase_b(case, writes=writes, driver=driver)


__all__ = ["build", "enabled", "phase_a", "phase_b", "purge", "root", "run"]
