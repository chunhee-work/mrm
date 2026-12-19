"""Step 2 head start on the worker (playbook 07 "Step 2 head start + one-shot finish", user 2026-11-04 / owner 2026-11-30 speed).

On the Mac, Claude starts the planning agent on the model's names right after Phase A, while the user names the photos; after 完成
it only REVISEs the plan for the names the user changed. The worker planned in full only after 完成 (one `claude -p` run of several
minutes while the user waits). Now:

  start()   end of Phase A (user still naming): snapshot report/final_<P>.json (+ extras) as headstart_names_<P>.json and start
            `python -m autopilot_worker.mac_headstart <batch> <plate>` in its own session (survives a worker restart). It writes
            headstart_plan_<P>.json and headstart_done_<P>.json {"ok", "note"}.
  plan()    the Phase B planner (mac_run.phase_b calls it in place of mac_plan.plan): waits for a head start still running, then
            - names unchanged since the snapshot -> the head-start plan is the plan (no agent run);
            - some names changed -> the head-start plan is copied to the live plan and the agent REVISEs only those names;
            - no head start / it failed -> the full plan, as before.
WORKER_HEADSTART=off turns it off (the full plan after 完成, as before)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time

from . import mac_plan, progress, rules


def enabled(env=None) -> bool:
    # review r25: "Off", "0", "false", "no" count as off too (a mistyped value kept the paid planner on)
    return str((env if env is not None else os.environ).get("WORKER_HEADSTART") or "on").strip().lower() not in ("off", "0", "false", "no")


def _p(batch: str, kind: str, plate: str, ext: str = "json") -> str:
    if kind == "plan":  # the plan folder: the only folder the planner may write in; the batch folder is read-only to it (egm r12)
        return os.path.join(mac_plan.MRM_BOT, "s2", f"headstart_plan_{plate}.{ext}")
    return os.path.join(batch, f"headstart_{kind}_{plate}.{ext}")


def _load(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _names(batch: str, plate: str) -> dict:
    """{"names": {n: name}, "extras": [..]} the planner reads now."""
    fin = _load(os.path.join(batch, "report", f"final_{plate}.json"), []) or []
    ext = _load(os.path.join(batch, "report", f"extras_{plate}.json"), []) or []
    return {"names": {str(d.get("n")): d.get("name") or "" for d in fin if isinstance(d, dict)}, "extras": sorted(map(str, ext))}


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    try:  # a finished child of this process stays a zombie until reaped
        return os.waitpid(pid, os.WNOHANG) == (0, 0)
    except ChildProcessError:
        return True


# head-start planners alive at once on this host; one more is not started and Phase B plans in full (egm r16). 2026-12-11 (owner "do all",
# audit vs the Mac: autorun has no cap): 2 -> 6. A planner is one `claude -p` (~300 MB; the Mac mini has 16 GB) and the short prompt
# (slim_brief) makes each run ~70 s, so 6 at once is ~2 GB. WORKER_HEADSTART_MAX overrides.
def _live_max() -> int:
    try:
        return max(1, int(os.environ.get("WORKER_HEADSTART_MAX") or 6))
    except ValueError:
        return 6


LIVE_MAX = _live_max()


def _live_file() -> str:
    import tempfile

    return os.path.join(os.environ.get("WORKER_LOCK_DIR") or tempfile.gettempdir(), f"mrm-headstart-{os.getuid()}.json")


def _live() -> list[int]:
    """The pids of head-start planners that are still running (the file keeps the ones this host started)."""
    return [p for p in (_load(_live_file(), []) or []) if isinstance(p, int) and _alive(p)]


def stop(batch: str, plate: str) -> bool:
    """End this case's head-start planner if it still runs, with the agent it started (the agent runs in a process group of its
    own, recorded in the head start's running file), so a late plan never lands after Phase B stopped waiting for it, or in the next
    case of the plate (egm-mac r4/r5). Only a process that is provably the one this case started (pid AND start time) is touched,
    never a reused pid; a head start that wrote its done file has ended already. True when one was ended."""
    import signal

    from . import mac_run

    if os.path.exists(_p(batch, "done", plate)):
        return False
    meta = _load(_p(batch, "pid", plate), {}) or {}
    pid, began = meta.get("pid"), meta.get("started")
    if not isinstance(pid, int) or not began:
        return False
    ended = False
    if mac_run._started(pid) == began:
        try:  # the head start first (its own group), so it starts no new agent while its agents are ended
            os.killpg(pid, signal.SIGKILL)
            ended = True
        except OSError:
            pass
    try:  # then its agents, read AFTER that kill; also when the head start itself died and left an agent running
        with open(mac_run._running_file(owner=pid)) as f:
            run = json.load(f) or {}
    except (OSError, ValueError):
        run = {}
    if run.get("owner") == began:  # this running file is that head start's (pid AND start time), not a reused pid's
        for g, st in (run.get("groups") or {}).items():
            try:
                if st and mac_run._started(int(g)) == st:
                    os.killpg(int(g), signal.SIGKILL)  # each agent was started with start_new_session: its pid is its group
                    ended = True
            except (OSError, ValueError):
                pass
    return ended


def stop_others(root: str, plate: str, own: str) -> int:
    """End a head start of this plate that another case's batch folder left running (a case deleted or failed while it planned):
    it would read and write the plate's s2 files beside this case (egm-mac r5). Called by this case's Phase A / B under its plate
    lock. -> how many ended."""
    import glob

    n = 0
    for f in glob.glob(os.path.join(glob.escape(root), "*", f"headstart_pid_{plate}.json")):
        b = os.path.dirname(f)
        if os.path.abspath(b) != os.path.abspath(own) and stop(b, plate):
            n += 1
    return n


def start(batch: str, plate: str, *, popen=subprocess.Popen) -> bool:
    """Start the head-start planner for this case once (True when started). Needs Phase A's final names and catalogue."""
    if _same_run(batch, plate):
        return True   # phase_a.py started it mid-Phase A (web WUH1984 2026-12-11 speed): same names, rules and catalogue -> keep it
    # a head start of an EARLIER Phase A of this case still plans on old names: end it with its agent first, whatever happens
    # below (switch off, limit reached, stale catalogue), else it keeps a LIVE_MAX place and writes s2 beside this case (egm-mac r9/r10)
    _end_earlier(batch, plate)
    if not enabled() or not os.path.exists(os.path.join(batch, "report", f"final_{plate}.json")):
        return False
    import fcntl

    # one host-wide lock around read-check-write of the live file: two slots ending Phase A together must not both see 1 running
    os.makedirs(os.path.dirname(_live_file()), mode=0o700, exist_ok=True)
    with open(_live_file() + ".lock", "a+") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        return _start(batch, plate, popen)


def _same_run(batch: str, plate: str) -> bool:
    """True when this Phase A's head start already runs (or ran) on exactly what start() would give it now: the same names snapshot,
    the same rules commit, and a catalogue written before it started (a later Phase A that rewrote cat_<P>.json starts a new one).
    phase_a.py starts it right after the catalogue step; the worker's start() at the end of Phase A must not end and restart it."""
    if not enabled():
        return False
    snap, meta = _load(_p(batch, "snap", plate)), _load(_p(batch, "pid", plate), {}) or {}
    pid, at = meta.get("pid"), meta.get("at")
    if not snap or not isinstance(pid, int) or not isinstance(at, (int, float)) or snap != _names(batch, plate):
        return False
    if not meta.get("rules") or meta.get("rules") != rules.sha():
        return False
    try:
        if os.path.getmtime(os.path.join(mac_plan.MRM_BOT, "s2", f"cat_{plate}.json")) > at:
            return False
    except OSError:
        return False
    if os.path.exists(_p(batch, "done", plate)):
        return True
    from . import mac_run

    return _alive(pid) and mac_run._started(pid) == meta.get("started")


def _end_earlier(batch: str, plate: str) -> None:
    """End this case's earlier head start if it still runs (stop() touches only a provably-own process), and wait for the kill."""
    meta = _load(_p(batch, "pid", plate), {}) or {}
    if isinstance(meta.get("pid"), int) and stop(batch, plate):
        for _ in range(20):  # a killed child is reaped by _alive's waitpid; give the kill a moment to land
            if not _alive(meta["pid"]):
                break
            time.sleep(0.1)


def _start(batch: str, plate: str, popen) -> bool:
    # a head start of an EARLIER Phase A of this case must never be used for this one, also when this one is skipped below:
    # without its snapshot Phase B plans in full (egm-mac r8)
    for k in ("snap", "done"):
        try:
            os.remove(_p(batch, k, plate))
        except OSError:
            pass
    live = _live()
    if len(live) >= _live_max():  # a batch of many cases would run many opus plans at once (host memory, shared API limits)
        print(f"head start {plate}: skipped, {len(live)} already running (Phase B plans in full)", file=sys.stderr, flush=True)
        return False
    cat = os.path.join(mac_plan.MRM_BOT, "s2", f"cat_{plate}.json")
    try:  # the catalogue must be this Phase A's (step 12 writes it after step 9's final names), not one an earlier case of the
        # plate or the owner's own run left in the shared s2 folder (egm-mac r5: SPEC=0 or a failed catalogue step)
        if os.path.getmtime(cat) < os.path.getmtime(os.path.join(batch, "report", f"final_{plate}.json")):
            print(f"head start {plate}: skipped, the Step 2 catalogue is older than this Phase A (Phase B plans in full)",
                  file=sys.stderr, flush=True)
            return False
    except OSError:
        return False
    pid = _load(_p(batch, "pid", plate), {}) or {}
    if pid.get("pid") and _alive(int(pid["pid"])):  # an earlier one start() could not prove its own (a reused pid): Phase B plans in full
        return False
    for k in ("done", "plan"):
        try:
            os.remove(_p(batch, k, plate))
        except OSError:
            pass
    snap = _names(batch, plate)
    fin = _load(os.path.join(batch, "report", f"final_{plate}.json"), [])
    with open(_p(batch, "names", plate), "w", encoding="utf-8") as f:
        json.dump(fin, f, ensure_ascii=False)
    with open(_p(batch, "snap", plate), "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False)
    log = open(_p(batch, "log", plate, "txt"), "w")
    proc = popen([sys.executable, "-m", "autopilot_worker.mac_headstart", batch, plate], stdout=log, stderr=subprocess.STDOUT,
                 cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), start_new_session=True)
    from . import mac_run

    with open(_p(batch, "pid", plate), "w") as f:  # the rules commit it plans on: Phase B re-plans in full when it moved since
        # started: with the pid it names this one process (stop() never touches a reused pid)
        json.dump({"pid": proc.pid, "started": mac_run._started(proc.pid), "at": time.time(), "rules": rules.sha()}, f)
    try:
        with open(_live_file(), "w", encoding="utf-8") as f:
            json.dump(live + [proc.pid], f)
    except OSError:
        pass
    return True


def _run(batch: str, plate: str, *, planner=mac_plan.plan) -> None:
    """The detached head-start run: the full plan from the snapshot names, into headstart_plan_<P>.json."""
    out = _p(batch, "plan", plate)
    ok, note = planner(batch, plate, "", out=out, text=mac_plan.prompt(batch, plate, out, head_start=True))
    with open(_p(batch, "done", plate), "w", encoding="utf-8") as f:  # the batch folder: no agent may write it (deny list)
        # the plan's hash: s2/ is writable by every planner run, so Phase B uses only the very file this run wrote (egm-mac r6)
        json.dump({"ok": bool(ok), "note": note, "sha": _sha(out) if ok else ""}, f, ensure_ascii=False)


def _sha(path: str) -> str:
    import hashlib

    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return ""


def changes(batch: str, plate: str) -> list[str] | None:
    """The names that differ between the head-start snapshot and now, as "#n old -> new" lines; None without a snapshot."""
    snap = _load(_p(batch, "snap", plate))
    if not snap:
        return None
    now = _names(batch, plate)
    a, b = snap.get("names") or {}, now["names"]
    out = [f"#{n} {a.get(n) or '(no photo)'} -> {b.get(n) or '(photo removed)'}" for n in sorted(set(a) | set(b), key=lambda x: int(x) if x.isdigit() else 0)
           if (a.get(n) or "") != (b.get(n) or "")]
    sa, sb = set(snap.get("extras") or []), set(now["extras"])
    out += [f"Space part added: {x}" for x in sorted(sb - sa)] + [f"Space part removed: {x}" for x in sorted(sa - sb)]
    return out


def revise_prompt(batch: str, plate: str, out: str, lines: list[str]) -> str:
    slim = mac_plan.slim_prompt(batch, plate, out, revise_lines=lines)  # the Mac's short REVISE prompt (playbook 07 Autopilot)
    if slim:
        return slim
    return (
        f"{mac_plan._brief(batch)}\n\n---\nCase: {plate}. B = {batch}. REVISE mode (see the brief): {out} was planned from the names the "
        f"desk had before the user finished naming. The user has pressed 完成: B/report/final_{plate}.json holds the final names, "
        f"B/report/extras_{plate}.json the parts added with Space. Changed since that plan:\n" + "\n".join(lines) +
        f"\nRevise {out} for these changes only (remove what only an old name needed, add what a new name needs, same rules) and "
        "overwrite it in the same format; write no other final_plan file. Then reply with one line: what you changed and every flag."
    )


def plan(batch: str, plate: str, phase_b_out: str = "", *, test: bool = False, runner=None, now=time.time,
         sleep=time.sleep, wait: int | None = None) -> tuple[bool, str]:
    """The Phase B planner: the head start when there is one (see the module text), else mac_plan.plan."""
    done: dict = {}
    # a head start that is not used still cost money: its cost goes on the line too (egm r4)
    full = lambda why: _note(mac_plan.plan(batch, plate, phase_b_out, test=test, runner=runner, now=now),  # noqa: E731
                             why + _cost(done, "head start, not used"))
    if test or not enabled() or not os.path.exists(_p(batch, "snap", plate)):
        if not test:  # no usable head start: one still running from an earlier Phase A of this case must not write beside this plan
            _end_earlier(batch, plate)
        return mac_plan.plan(batch, plate, phase_b_out, test=test, runner=runner, now=now)
    limit = now() + (wait if wait is not None else int(os.environ.get("WORKER_PLANNER_TIMEOUT") or 900))
    meta = _load(_p(batch, "pid", plate), {}) or {}
    pid = meta.get("pid")
    from . import mac_run

    while pid and not os.path.exists(_p(batch, "done", plate)) and _alive(int(pid)) and now() < limit:
        if mac_run.STOPPING:
            # a deploy restart: the wait ends now and the job is given back (mac_run turns this into a cut-off run, mac_phase
            # into `worker_restart`). The head start keeps running by itself and the next run uses it (review r4)
            return False, "the worker is stopping"
        progress.tick()  # waiting on our own planner is not "stuck" (the limit above ends the wait)
        sleep(5)
    done.update(_load(_p(batch, "done", plate), {}) or {})
    from . import agent

    if not done.get("ok") and agent._BILLING.search(str(done.get("note") or "")):
        agent.BILLING_SEEN[0] = time.time()  # the head start ran in its own process: its out-of-credit answer is raised here
    if not done.get("ok") or not os.path.exists(_p(batch, "plan", plate)):
        if not done:
            stop(batch, plate)  # not waited for any longer: it must not write its plan later (egm-mac r4)
        return full("head start " + ("failed: " + str(done.get("note"))[:120] if done else "did not finish"))
    # the head start runs outside the host lock: a pull for another job may have moved the rules while it planned
    then, cur = str(meta.get("rules") or ""), rules.sha()
    if not then or not cur or then != cur:
        return full(f"rules moved since the head start ({then or '?'} -> {cur or '?'})")
    lines = changes(batch, plate) or []
    live = mac_plan.plan_path(plate)
    os.makedirs(os.path.dirname(live), exist_ok=True)
    shutil.copyfile(_p(batch, "plan", plate), live)
    # the copy itself must be the file the head start recorded (a done file with no hash, from older code, is not trusted): s2/ is
    # writable by every planner run, so a plan changed after the head start ended is never used (egm-mac r6/r7)
    if not done.get("sha") or _sha(live) != done["sha"]:
        return full("head-start plan was changed after it was written")
    if not lines:
        os.utime(live)
        return True, "head-start plan used (no names changed after Phase A)" + _cost(done)
    old = now() - 60  # the copy is dated before the revise, so a revise that rewrites nothing counts as failed (egm r19)
    os.utime(live, (old, old))
    ok, note = mac_plan.plan(batch, plate, phase_b_out, runner=runner, now=now, out=live, text=revise_prompt(batch, plate, live, lines))
    if not ok:
        return full(f"REVISE failed: {note[:120]}" + _cost({"note": note}, "revise"))
    return True, f"head-start plan revised for {len(lines)} changed names: {note}" + _cost(done, "head start")


def _cost(done: dict, label: str = "") -> str:
    """The head start's own agent cost (its done file keeps the planner's note, which ends with it): shown on the Phase B line."""
    import re

    m = re.search(r"\(agent cost US\$[0-9.]+\)", str(done.get("note") or ""))
    return f" ({label} {m.group(0)[1:-1]})" if m and label else (f" {m.group(0)}" if m else "")


def _note(res: tuple[bool, str], why: str) -> tuple[bool, str]:
    return res[0], f"{res[1]} (full plan: {why})"


if __name__ == "__main__":
    _run(sys.argv[1], sys.argv[2])
