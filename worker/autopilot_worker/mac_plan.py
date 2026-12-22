"""The Step 2 planning agent of the Mac flow, run on the worker host (egm-mac/design.md, "The planner").

A headless Claude Code (`claude -p`) in the rules checkout, with the short prompt of tools/step2/slim_brief.py (the rules, the final photo
names, the draft and the catalogue inside it). tools/step2/brief.md is used when the short one cannot be built or WORKER_SLIM=off. The
agent writes the plan in a folder of this run only; plan() then puts it at ~/mrm-bot/s2/final_plan_<PLATE>.json, which apply_plan.py
applies. The agent only plans: it never runs a .mjs script or touches Merimen (the brief says so; the allowed tools leave no way to).

WORKER_PLANNER_CMD (default "claude") is the command; WORKER_PLANNER_TIMEOUT seconds (default 900)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import re
import time

from . import agent, rules

MRM_BOT = os.path.expanduser("~/mrm-bot")
# No bare Write/Edit: the agent may write only inside its working folders (acceptEdits), which is the plan's own folder only (the
# batch is read, not written, egm r12), never the rest of ~/mrm-bot (node_modules, photoplan.json, other cases' batches) or the rules checkout (agent.deny).
# The price script is allowed by its absolute path in the rules checkout (no Edit/Write there, agent.deny): a relative path would also
# match a tools/price_lookup.py the agent wrote into a folder it may write in and then cd'd into (egm r11).
def tools() -> str:
    return f"Read,Glob,Grep,WebSearch,Bash(python3 {_price()}:*)"


def _price() -> str:
    return os.path.join(rules.root(), "tools", "price_lookup.py")


def _batch_deny(batch: str, plate: str) -> list[str]:
    """The batch files the next scripts trust; mac_run.phase_b also checks them after the run."""
    b = agent._abs(batch)
    return [f"{v}({b}/{f})" for f in ("ids.txt", "meta.json", "plan_*", "final_plan_*", "headstart_*", "data/**", "db/**", "report/**") for v in ("Edit", "Write")] \
        + _others_deny(batch) + PLANNER_DENY


_CASE_FILE = re.compile(r"^(cases|report|uploads)_(.+)\.json$")


def _others_deny(batch: str) -> list[str]:
    """Review 2026-12-18: the planner reads text that comes from a user's own documents and its last line is shown on that user's
    case page, so it must not be able to open another firm's case: every OTHER case's batch folder and ~/mrm-bot case file that
    exists when it starts is denied by name (a deny rule wins over the bare Read), and so are the hidden files of the login
    user's real home (the worker's HOME is its own folder, so agent.DENY's ~/ rules do not reach it)."""
    own = os.path.basename(os.path.abspath(batch))
    root = os.path.dirname(os.path.abspath(batch))
    out: list[str] = []
    try:
        from . import mac_phase  # only folders that still hold customer files: a purged case keeps just its marks, for ever

        def holds_files(d):
            try:
                return any(not mac_phase.KEEP_AFTER_DONE.match(n) for n in os.listdir(os.path.join(root, d)))
            except OSError:
                return True  # a folder that cannot be listed is denied, and never drops the rule for the others (review r5)

        out += [f"Read({agent._abs(os.path.join(root, d))}/**)" for d in sorted(os.listdir(root))
                if d != own and os.path.isdir(os.path.join(root, d)) and holds_files(d)]
    except OSError:
        pass
    try:
        out += [f"Read({agent._abs(os.path.join(MRM_BOT, f))})" for f in sorted(os.listdir(MRM_BOT))
                if (m := _CASE_FILE.match(f)) and m.group(2) != own]
    except OSError:
        pass
    # review r8: the failed-save screenshots (rep_/creg_<PLATE>.png, full forms with names and NRIC) of any case, its own included
    out += [f"Read({agent._abs(MRM_BOT)}/{x}_*.png)" for x in ("rep", "creg")]
    try:
        import pwd

        real = pwd.getpwuid(os.getuid()).pw_dir
        if real and os.path.abspath(real) != os.path.abspath(os.path.expanduser("~")):
            out += [f"Read({agent._abs(real)}/.*)", f"Read({agent._abs(real)}/.*/**)"]
    except (ImportError, KeyError, OSError):
        pass
    return out


# egm-mac r9: the planner runs in the rules checkout with its project settings (owner brief 2026-11-30), so an allow rule there
# could widen its Bash. Deny wins over allow: no run of the Merimen scripts or of another shell, whatever the checkout allows.
PLANNER_DENY = [
    "Bash(node *)", "Bash(npx *)", "Bash(bash *)", "Bash(sh *)", "Bash(zsh *)", "Bash(osascript *)", "Bash(curl *)", "Bash(wget *)",
    "Bash(*.mjs*)", "Bash(*phase_a.py*)", "Bash(*phase_b.py*)", "Bash(*apply_plan.py*)", "Bash(*finish.py*)", "Bash(*intake.py*)",
    "Bash(*mrm.py*)", "Bash(python3 -c*)", "Bash(python -c*)",
    "Bash(git *)", "Bash(gh *)", "Bash(ssh *)", "Bash(scp *)",  # egm-mac r13: no push of the rules repo, nothing leaves the host
]


def _brief(batch: str) -> str:
    brief = open(rules.path("tools", "step2", "brief.md"), encoding="utf-8").read()
    mac = "/Users/chunhee/Documents/VS Code/gacha-smm-playbook/mrm"
    brief = brief.replace(mac, rules.root()).replace("~/mrm-bot", MRM_BOT).replace("<BATCH_DIR>", batch)
    return brief.replace("`python3 tools/price_lookup.py", f"`python3 {_price()}")


def _host_lines() -> tuple[str, str]:
    mp = "MANUAL_PRICES=off: price the manual rows yourself" if os.environ.get("MANUAL_PRICES", "on").lower() in ("off", "0", "no") \
        else "MANUAL_PRICES=on: write 0 as every manual row's price (the code prices them)"
    lt = ("LABOUR_TABLE=on: do not write N or R; the labour table decides (playbook 07). Write only labour_extra / labour_drop "
          "([{\"label\", \"box\", \"photos\": [n...], \"why\"}], drop without box), each with photo numbers and why"
          if os.environ.get("LABOUR_TABLE", "off").lower() in ("on", "1", "true", "yes")
          else "LABOUR_TABLE=off: write N and R yourself (playbook 07)")
    return mp, lt


def slim_prompt(batch: str, plate: str, out: str, *, head_start: bool = False, revise_lines: list[str] | None = None) -> str | None:
    """The Mac's short prompt (tools/step2/slim_brief.py, playbook 07 Autopilot): the rules that matter for this case, the names,
    the draft and the whole catalogue INSIDE the prompt, so the planner reads no playbook (web WUH1984 2026-12-11: brief.md took
    4 min 40 s; A/B on 6 b16 cases: slim ~70 s, recall 95% vs 91%). None when it cannot be built (no catalogue, WORKER_SLIM=off):
    the caller then uses the brief.md prompt, as before."""
    if os.environ.get("WORKER_SLIM", "on").lower() in ("off", "0", "no"):
        return None
    try:
        import importlib.util

        spec = importlib.util.spec_from_file_location("slim_brief", rules.path("tools", "step2", "slim_brief.py"))
        sb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sb)
        sb.H = MRM_BOT
        mp, lt = _host_lines()
        own_prices = mp.startswith("MANUAL_PRICES=off")
        extra = (f"THIS HOST (wins over the lines above): {mp}. {lt}. Write only {out}; every other file is read-only to you."
                 + ("" if own_prices else " Do not run the price script: every manual row's price is 0."))
        names = os.path.join(batch, f"headstart_names_{plate}.json") if head_start else None
        return sb.build(batch, plate, revise=bool(revise_lines), out=out, names_file=names, revise_lines=revise_lines,
                        price_cmd=f"python3 {_price()}", extra=extra, lookup=own_prices)
    except (Exception, SystemExit):  # noqa: BLE001  (slim_brief exits when the catalogue is missing): the brief.md prompt
        return None


def prompt(batch: str, plate: str, out: str | None = None, *, head_start: bool = False) -> str:
    """The brief with this host's paths, for one case, in full-plan mode (Phase B runs once, after the user's 「完成」). head_start:
    right after Phase A, on the names the desk has now (mostly the model's), while the user is still naming (playbook 07 head start).
    The short prompt first (slim_prompt); brief.md when it cannot be built."""
    slim = slim_prompt(batch, plate, out or plan_path(plate), head_start=head_start)
    if slim:
        return slim
    brief = _brief(batch)
    who = ("The user is still naming the photos (playbook 07 Step 2 head start): B/headstart_names_{p}.json holds the names the "
           "desk had after Phase A (mostly the model's); use it in place of B/report/final_{p}.json, which may change while you work, "
           if head_start else "The user has pressed 完成: B/report/final_{p}.json holds the user's final names").format(p=plate)
    mp, lt = _host_lines()
    return (
        f"{brief}\n\n---\n{mp}.\n{lt}.\nCase: {plate}. B = {batch}. {who} "
        f"and B/report/extras_{plate}.json the parts added with Space. Plan this case IN FULL (not REVISE: there is no earlier "
        f"final plan on this host) and write {out or plan_path(plate)} in the format apply_plan.py reads "
        f"(CP, N, R, CM, manual, qty, cmt, delete, after, flags, coverage); write no other final_plan file. Then reply with one line: the number of parts, labour "
        f"and manual rows, and every flag."
    )


def plan_path(plate: str, test: bool = False) -> str:
    """TEST writes final_plan_<PLATE>_test.json, so a test never replaces the plan apply_plan.py reads."""
    return os.path.join(MRM_BOT, "s2", f"final_plan_{plate}{'_test' if test else ''}.json")


def plan(batch: str, plate: str, _phase_b_out: str = "", *, test: bool = False, runner=None, now=time.time,
         out: str | None = None, text: str | None = None) -> tuple[bool, str]:
    """(ok, one line). ok only when the agent finished and the plan file was (re)written by this run. `out` / `text`: another plan
    file and prompt (the head start and REVISE runs, mac_headstart)."""
    out = out or plan_path(plate, test)
    t0 = now()
    # review r11/r12: the planner writes only inside a private folder of this run (its one working folder), never the shared s2 folder
    # where other cases' plans and catalogues sit (another firm's text must not reach their files): every file directly in s2 is
    # denied, and the finished plan is moved to `out` here. A REVISE edits a copy of the live plan.
    own = private_path(out)
    os.makedirs(os.path.dirname(own), exist_ok=True)
    if os.path.exists(out):
        shutil.copy2(out, own)
        os.utime(own, (t0 - 60, t0 - 60))   # r12: dated before this run, so a run that writes nothing never counts as a new plan
    elif os.path.exists(own):
        os.remove(own)
    task = (text or prompt(batch, plate, out)).replace(out, own)
    # review r12: the brief's own text (REVISE) still names ~/mrm-bot/s2/final_plan_<P>.json, which is read-only for this run
    task += (f"\n\nYour plan file for this run is {own}: read and write the plan only there. Files directly in "
             f"{os.path.abspath(os.path.dirname(out))} are read-only for you; any s2 final_plan path in the brief means this file.")
    try:
        res = agent.run(task, tools=tools(), add_dirs=(os.path.dirname(own),),
                        timeout=int(os.environ.get("WORKER_PLANNER_TIMEOUT") or 900), runner=runner,
                        extra_deny=_batch_deny(batch, plate) + [f"Write({agent._abs(os.path.dirname(out))}/*)", f"Edit({agent._abs(os.path.dirname(out))}/*)"], writes=True)
        if res.code in (124, 127):
            why = "the planning agent ran over its time" if res.code == 124 else "the planning agent (claude) is not installed on the worker host"
            return False, why + agent.cost_note(res)
        last = (res.text.strip().splitlines() or [""])[-1][:300]
        if res.code != 0:
            # claude -p prints its own failures (not signed in, usage limit) on stdout, so fall back to it when stderr is empty
            return False, f"the planning agent ended with code {res.code}: {' '.join(x for x in (res.error, last) if x)[:300]}" + agent.cost_note(res)
        if not os.path.exists(own) or os.path.getmtime(own) < t0 - 2:  # 2 s: a file time can read a few ms older than the clock that took t0
            return False, "the planning agent wrote no final plan" + agent.cost_note(res)  # a failed run is billed too (egm r12)
        if bad := _unusable(own):
            return False, f"the planning agent's plan file cannot be used: {bad}" + agent.cost_note(res)
        os.replace(own, out)
        return True, (last or "plan written") + agent.cost_note(res)
    finally:
        shutil.rmtree(os.path.dirname(own), ignore_errors=True)   # review r13: no copy of a plan is left behind in s2_runs


def _unusable(path: str) -> str:
    """What keeps apply_plan.py from working with the plan file ("" = nothing; null counts as empty there). The agent has no tool to check
    what it wrote: one comma too many broke Step 2 the same way in every try, and nothing made a new plan (review 2026-12-22)."""
    try:
        with open(path, encoding="utf-8") as f:
            plan = json.load(f)
    except (OSError, ValueError) as e:
        return f"no valid JSON ({e})"
    if not isinstance(plan, dict):
        return "no JSON object"
    of = lambda kind: lambda v: isinstance(v, list) and all(isinstance(x, kind) for x in v)  # noqa: E731
    fits = {**dict.fromkeys(("CP", "N", "R", "CM", "delete"), of(str)), "manual": of(list),
            **dict.fromkeys(("qty", "cmt"), lambda v: isinstance(v, dict))}
    return next((f'"{k}" has another form than the brief asks for' for k, ok in fits.items() if plan.get(k) is not None and not ok(plan[k])), "")


def private_path(out: str) -> str:
    """The run's own copy of `out`: s2_runs/run_<name>/<name>.json beside s2 (review r11/r12: outside the denied s2 folder, so a
    deny rule on s2/* can never reach it)."""
    name = os.path.basename(out)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(out))), "s2_runs", "run_" + os.path.splitext(name)[0], name)


__all__ = ["plan", "prompt", "slim_prompt"]
