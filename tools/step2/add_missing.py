#!/usr/bin/env python3
"""Add photo items that are missing from a finished estimate (user 2026-11-04 audit).

  python3 add_missing.py <audit_dir> PLATE ...     # audit_dir has <PLATE>.json (cid, ext) + out_<PLATE>.json (agent decisions)
  DRY=1 ...                                          # print only

decision "add"    -> tick that catalogue value (tickall.mjs only ADDS ticks) -> gonext -> fillprices APPLY -> fillempty
decision "manual" -> addparts.mjs row with the photo name, price from price_lookup ref --model (same group as a sibling part)
Then rows.mjs refresh. Nothing else is changed.
"""
import json, os, re, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "batch"))
from mrm import safe, wait_login, old_select_parts_copies, OLD_COPIES_FIX
H = os.path.expanduser("~/mrm-bot"); REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DRY = os.environ.get("DRY") == "1"


def group(cat, name):
    if re.search(r"suspension crossmember|crossmember.*suspension", name, re.I):
        return "130"   # user 2026-11-04: Suspension Crossmember Front / Rear ALWAYS in Undercarriage
    want = "Front" if re.search(r"front|bonnet|headlamp|fender|grille|radiator|windscreen", name, re.I) else \
           "Rear" if re.search(r"rear|tailgate|boot|quarter|trunk|spare", name, re.I) else None
    for v, l in cat:
        if want and re.search(rf"Bumper {want} Cover", l):
            return v.split("@")[0]
    return cat[0][0].split("@")[0]


def model_text(p):
    import glob
    # 2026-12-17: batch folders live in ~/mrm-bot/batches/b<N> (a reboot clears /private/tmp); the scratchpad glob stays for old runs
    B = os.path.expanduser("~/mrm-bot/batches")
    fs = glob.glob(B + "/*/meta.json") + glob.glob(B + "/*/meta_rc.json") + glob.glob("/private/tmp/claude-501/*/*/scratchpad/*/meta.json") + glob.glob("/private/tmp/claude-501/*/*/scratchpad/*/meta_rc.json")
    for f in sorted(fs, key=lambda x: os.path.getmtime(x), reverse=True):   # newest batch first (a plate can be in several batches)
        try:
            m = json.load(open(f))
            if p in m: return m[p]
        except Exception: pass
    return ""


def submitted():
    """caseids in the worklist's stat=3 list (submitted, Pending for Approval) — read-only caselist.mjs"""
    f = os.path.join(H, "state", "caselist_now.json")
    if not os.path.exists(os.path.join(H, "caselist.mjs")):   # not shipped in the repo: only the owner's own ~/mrm-bot has it
        print("STOP: caselist.mjs is not in ~/mrm-bot, so the submitted cases cannot be listed: nothing was ticked", flush=True)
        sys.exit(3)
    try: os.remove(f)   # review 2026-12-18: never read LAST time's list when this run's read wrote nothing
    except OSError: pass
    safe("caselist.mjs", "session_base.txt", f, timeout=600)
    try:
        return {c for c, v in json.load(open(f)).items() if v.get("st") == 3}
    except (OSError, ValueError):
        print("STOP: the worklist could not be read (caselist.mjs wrote no list): nothing was ticked, so no submitted case is touched", flush=True)
        sys.exit(3)


def main():
    d, plates = sys.argv[1], sys.argv[2:]
    old = old_select_parts_copies()
    if old and not DRY:   # review round 23: the same check as apply_plan.py, before anything is ticked
        print(f"OLD COPIES: ~/mrm-bot has old copies of {', '.join(old)}: {OLD_COPIES_FIX}, then run add_missing.py again", flush=True)
        sys.exit(3)
    if not DRY: wait_login(unsure_ok=True)
    st = submitted()
    for p in plates:
        t0 = __import__("time").time()
        inp = json.load(open(os.path.join(d, f"{p}.json")))
        if inp["cid"] in st:   # user 2026-11-04: a case already submitted (Pending for Approval) is NEVER touched
            print(f"{p}: SUBMITTED (pending approval) -> not touched", flush=True); continue
        out = json.load(open(os.path.join(d, f"out_{p}.json")))
        c, e = inp["cid"], inp["ext"]
        adds = sorted({v for x in out if x.get("decision") == "add" and x.get("value")
                       for v in (x["value"] if isinstance(x["value"], list) else [x["value"]])})
        man = []
        for x in out:
            if x.get("decision") == "manual" and x.get("manual_name") and not x.get("skip"):
                r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "price_lookup.py"), "ref", x["manual_name"], "--model", model_text(p)],
                                   capture_output=True, text=True, cwd=REPO).stdout
                m = re.search(r"REF .*?RM([\d,]+\.\d\d)\s+<- median of (\d+) rows, ([^\n]*)", r)
                price = m.group(1).replace(",", "") if m and "OTHER TIER" not in m.group(3) else ""
                price = x.get("price") or price   # 2026-12-05: a price chosen by hand (price_lookup on a near name) wins
                man.append([group(inp["catalogue"], x["manual_name"]), x["manual_name"], price, "1", ""])
        print(f"{p}: tick {adds} | manual {[(m[1], m[2] or 'NO PRICE') for m in man]}", flush=True)
        if DRY or not (adds or man):
            continue
        if adds:
            json.dump({"CP": adds, "N": [], "R": [], "CM": []}, open(f"{H}/s2/add_{p}.json", "w"))
            to = safe("tickall.mjs", c, e, "session_base.txt", f"{H}/s2/add_{p}.json")
            print("  ", to.strip().splitlines()[:1])
            # wait-polling design: tickall / gonext end every failure in a STOP line, else an "at" line. A Select Parts save that was
            # not confirmed: nothing more is written on this plate (run add_missing again; twice -> by hand, playbook 07)
            stops = [l.strip() for l in to.splitlines() if l.strip().startswith("STOP")]
            if not stops and not any(l.startswith("at ") for l in to.splitlines()):
                stops = ["STOP: tickall.mjs gave no result (Save not confirmed)"]
            if not stops:
                go = safe("gonext.mjs", c, e, "session_base.txt")
                stops = [l.strip() for l in go.splitlines() if l.strip().startswith("STOP")]
                if not stops and not any(l.startswith("at ") for l in go.splitlines()):
                    stops = ["STOP: gonext.mjs gave no result (Next not confirmed)"]
            if stops:
                # review round 20: name every step this plate now skips, so a hand fix does not stop at the ticks
                left = "Next (Save & Edit Estimates)" + (f", the manual rows {[m[1] for m in man]}" if man else "") \
                    + ", the prices (fillprices.py APPLY) and the empty PDC fill (fillempty.mjs)"
                print(f"   {p} {stops[0]} -> fix: run add_missing.py again for {p}; if it stops again, by hand (playbook 07) tick "
                      f"{adds}, press Save and each Apply & Submit on Select Parts, then {left}", flush=True)
                continue
        if man:
            # 2026-12-06 (b15): a manual row with no price was dropped here without a word -> say it, every time
            for m in man:
                if not m[2]:
                    print(f"   {p}: NOT ADDED (no price) {m[1]} -> give it a price: \"price\" in the input (tools/price_lookup.py ref on a near name)", flush=True)
            json.dump([m for m in man if m[2]], open(f"{H}/s2/addman_{p}.json", "w"))
            o = safe("addparts.mjs", c, e, "session_base.txt", f"{H}/s2/addman_{p}.json", "save")
            print("  ", [l for l in o.splitlines() if l.startswith("added")][:1])
            # review 2026-12-23: only that line was shown, not a row or a price that did not go in
            for l in o.splitlines():
                if " ERR " in l or l.startswith(("prices put back", "PRICE NOT PUT BACK")): print("  ", p, l[:300], flush=True)
            if not re.search(r"^VERIFY", o, re.M):
                print(f"   {p}: addparts.mjs did not finish: the prices of other rows may have moved -> run add_missing.py again for {p} (it puts them back first)", flush=True)
        r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "batch", "fillprices.py"), d, p], env={**os.environ, "APPLY": "1", "ROWS_STATE": "0"}, capture_output=True, text=True)
        for l in r.stdout.splitlines(): print("  ", l, flush=True)
        if r.returncode: print(f"   {p}: fillprices.py failed ({(r.stderr.strip().splitlines() or ['no output'])[-1][:160]}): check the rows without a price", flush=True)
        safe("fillempty.mjs", c, e, "session_base.txt")
        open(f"{H}/state/rows_{p}_now.json", "w").write(safe("rows.mjs", c, e, "session_base.txt"))
        print(f"   {p} done in {__import__('time').time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
