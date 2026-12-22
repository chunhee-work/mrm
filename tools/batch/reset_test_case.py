#!/usr/bin/env python3
"""Put the speed-test case back to "Step 2 not done" so the next website run plans and ticks from zero (owner 2026-12-02: speed
tests reuse WYP5152, the Merimen sandbox case). Refuses any other Merimen case.

    python3 tools/batch/reset_test_case.py <batch_dir> <PLATE>

1. Removes the Phase B marks of the plate (plan_made / plan_done / plan_applied / plan_unloaded, the batch's final_plan copy, the list
   of what the worker ticked) and the plate's plan files in ~/mrm-bot/s2, so the next Phase B plans again.
2. Unticks every ticked part / labour / misc box on Select Parts (untick.mjs, by label from selstate.mjs).
3. Deletes every row still on the estimate (delrow.mjs: the manual rows; the ticked rows went with step 2).
4. Prints what is left (0 ticked, 0 rows when clean).
"""
import glob, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mrm import H, ids, run  # noqa: E402

TEST_CIDS = {"21499064"}  # WYP5152 (Merimen sandbox). Never any other case: this removes the whole estimate.


def _json_line(out: str):
    for line in reversed(out.splitlines()):
        line = line.strip()
        if line.startswith("{") or line.startswith("["):
            try:
                return json.loads(line)
            except ValueError:
                continue
    return None


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    batch, plate = sys.argv[1], sys.argv[2]
    cid, ext = ids(os.path.join(batch, "ids.txt"))[plate]
    if str(cid) not in TEST_CIDS:
        print(f"REFUSED {plate}: Merimen case {cid} is not the speed-test case")
        return 2
    gone = []
    # the plan outputs only: cat_<P>.json (Phase A's catalogue dump) stays, the planner needs it; so do the head-start files (Phase A
    # starts a fresh head start at its end, and the reset runs right after Phase A, while that planner may still be working)
    keep = ("cat_", "headstart_")
    s2 = [f for f in glob.glob(os.path.join(H, "s2", f"*{plate}*")) if not os.path.basename(f).startswith(keep)]
    for f in [os.path.join(batch, f"{k}_{plate}.txt") for k in ("plan_made", "plan_done", "plan_applied", "plan_unloaded")] + \
            [os.path.join(batch, f"{k}_{plate}.json") for k in ("final_plan", "manual_prices", "ticked")] + s2:
        if os.path.isfile(f):
            os.remove(f)
            gone.append(os.path.basename(f))
    print(f"marks/plans removed: {len(gone)} {' '.join(sorted(gone))}")
    sel = _json_line(run("selstate.mjs", cid, ext, "session_base.txt"))
    # a logged-out page also reads as "nothing ticked": Select Parts is only real when its Save / Next buttons are there
    if not isinstance(sel, dict) or not sel.get("btns"):
        print("LOGGEDOUT or Select Parts unreadable: nothing unticked (run it while a job keeps Merimen logged in)")
        return 1
    ticked = {k: sel.get(k) or [] for k in ("CP", "CL", "CLR", "CM")}
    if any(ticked.values()):
        print(run("untick.mjs", cid, ext, "session_base.txt", json.dumps(ticked)).strip()[-400:])
    rows = _json_line(run("rows.mjs", cid, ext, "session_base.txt"))
    if not isinstance(rows, list):
        print("LOGGEDOUT or estimate page unreadable: rows not deleted")
        return 1
    # the FULL row text (rows.mjs field 4): delrow.mjs matches whole names, and field 0 is cut at 45 characters
    names = sorted({(r[4] if len(r) > 4 and r[4] else r[0]) for r in rows if r and r[0]})
    if names:
        print(run("delrow.mjs", cid, ext, "session_base.txt", "|".join(names)).strip()[-400:])
    sel = _json_line(run("selstate.mjs", cid, ext, "session_base.txt"))
    rows = _json_line(run("rows.mjs", cid, ext, "session_base.txt"))
    if not isinstance(sel, dict) or not sel.get("btns") or not isinstance(rows, list):
        print("LOGGEDOUT or page unreadable at the final check")
        return 1
    left = sum(len(sel.get(k) or []) for k in ("CP", "CL", "CLR", "CM"))
    print(f"RESET {plate}: ticked left {left}, estimate rows left {len(rows)}")
    return 0 if left == 0 and not rows else 1


if __name__ == "__main__":
    sys.exit(main())
