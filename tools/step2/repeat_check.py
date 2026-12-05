#!/usr/bin/env python3
"""Repeat check (plan #246 C): does the same case give the same manual prices and door hinge comments on every planner run?

  python3 tools/step2/repeat_check.py <batch> <PLATE> [--runs 2] [--manual-prices on|off] [--hinge on|off] [--labour-table on|off]
  python3 tools/step2/repeat_check.py <batch> <PLATE> --plans planA.json planB.json ...     # compare plans already written
  With --labour-table on it also compares the labour table (plan #246 B3): run 1's CP in every run must give the same labour.

It runs the Step 2 planner in TEST mode (writes final_plan_<P>_rc<n>.json, never applied, never Merimen), then applies the code rules
OFFLINE from the case's last real run: ~/mrm-bot/s2/cat_<P>.json, ~/mrm-bot/state/rows_<P>_now.json (full names + prices, written by
every apply run since plan #246), <batch>/meta.json and the final photo names. It proves the planner + the code rules give the same
result; it does not exercise the live page (gonext, fillprices, setcmt): the sandbox runs do that.

Exit 0: prices of rows with the same name and the hinge comments are identical. Exit 1: they differ. Exit 2: a snapshot is missing.
Name / CP differences are printed on their own lines and do not change the exit code. Run by hand only (never by the worker):
max 3 planner runs, each with the worker's planner timeout; it stops at the first planner failure.
"""
import argparse
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import hinge_cmt  # noqa: E402
import manual_prices  # noqa: E402
import side_guard  # noqa: E402
import labour_table  # noqa: E402

H = os.path.expanduser(os.environ.get("MRM_BOT", "~/mrm-bot"))


def snapshot(batch, plate, home=None):
    """(cat, rows, model, names) of the case's last real run; exit 2 with the missing file."""
    home = home or H
    need = {"cat": os.path.join(home, "s2", f"cat_{plate}.json"), "rows": os.path.join(home, "state", f"rows_{plate}_now.json"),
            "meta": os.path.join(batch, "meta.json")}
    got = {}
    for k, f in need.items():
        try:
            got[k] = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            print(f"no snapshot: {f}")
            sys.exit(2)
    if not manual_prices.has_full_names(got["rows"]):
        print(f"snapshot from before PR 1: {need['rows']} has no full names: run the case once more")
        sys.exit(2)
    return got["cat"], got["rows"], got["meta"].get(plate, ""), side_guard.names_for(batch, plate, home)


def offline(plan, *, batch, plate, cat, rows, model, names, manual_on=True, hinge_on=True):
    """The code rules on one plan, without Merimen: {"prices": {name: [prices]}, "hinge": {...}, "cp": [...], "names": [...]}."""
    plan = json.loads(json.dumps(plan))
    if manual_on:
        known = None if names is None else ({manual_prices.base(n).lower() for n in names} |
                                            {manual_prices.base(side_guard.label(l)).lower() for _, l, _ in (cat.get("cat") or [])})
        with tempfile.TemporaryDirectory() as tmp:  # never the case's real record
            manual_prices.apply(plan, plate=plate, batch=tmp, case_id="repeat-check", model=model, rows=rows, photo_names=known,
                                env={}, out=lambda l: None)
    prices = {}
    for m in plan.get("manual") or []:
        if isinstance(m, list) and len(m) > 2:
            prices.setdefault(manual_prices.norm(m[1]), []).append(str(m[2]))
    hinge = hinge_cmt.hinge_rule(rows)[0] if hinge_on else hinge_cmt.door_hinge_cmts(rows, [])
    return {"prices": {k: sorted(v) for k, v in prices.items()}, "hinge": hinge, "cp": sorted(plan.get("CP") or []),
            "names": sorted(prices)}


def compare(results, out=print):
    """1 when prices of the same name or hinge comments differ between runs; other differences are printed only."""
    bad = 0
    first = results[0]
    for i, r in enumerate(results[1:], 2):
        for name in sorted(set(first["prices"]) & set(r["prices"])):
            if first["prices"][name] != r["prices"][name]:
                out(f"DIFF price {name}: run 1 {first['prices'][name]} / run {i} {r['prices'][name]}")
                bad = 1
        if first["hinge"] != r["hinge"]:
            out(f"DIFF hinge comments: run 1 {first['hinge']} / run {i} {r['hinge']}")
            bad = 1
        a, b = set(first["names"]), set(r["names"])
        if a != b:
            out(f"note: manual names differ, run 1 only {sorted(a - b)}, run {i} only {sorted(b - a)}")
        if first["cp"] != r["cp"]:
            out(f"note: CP differs, run 1 only {sorted(set(first['cp']) - set(r['cp']))}, run {i} only {sorted(set(r['cp']) - set(first['cp']))}")
    out("SAME manual prices and hinge comments in every run" if not bad else "DIFFERENT: see DIFF lines")
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("batch")
    ap.add_argument("plate")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--plans", nargs="+")
    for s, env in (("manual-prices", "MANUAL_PRICES"), ("hinge", "HINGE_CMT_RULE"), ("labour-table", "LABOUR_TABLE")):
        ap.add_argument(f"--{s}", choices=("on", "off"), default=os.environ.get(env, "off" if env == "LABOUR_TABLE" else "on"))
    a = ap.parse_args(argv)
    cat, rows, model, names = snapshot(a.batch, a.plate)
    print(f"switches: MANUAL_PRICES={a.manual_prices} HINGE_CMT_RULE={a.hinge} LABOUR_TABLE={a.labour_table}")
    print(f"model: {model!r}  rules hash: {manual_prices.rules_hash()}")
    plans = []
    if a.plans:
        plans = [json.load(open(f, encoding="utf-8")) for f in a.plans]
    else:
        runs = max(1, min(3, a.runs))
        sys.path.insert(0, os.path.join(REPO, "worker"))
        from autopilot_worker import mac_plan  # noqa: E402  the worker's planner (claude -p, the same brief)
        os.environ["LABOUR_TABLE"] = a.labour_table
        for i in range(1, runs + 1):
            f = os.path.join(H, "s2", f"final_plan_{a.plate}_rc{i}.json")
            ok, note = mac_plan.plan(a.batch, a.plate, test=True, out=f)
            print(f"planner run {i}: {note}")
            if not ok:
                print("planner failed: stopped")
                return 2
            plans.append(json.load(open(f, encoding="utf-8")))
    res = [offline(p, batch=a.batch, plate=a.plate, cat=cat, rows=rows, model=model, names=names,
                   manual_on=a.manual_prices == "on", hinge_on=a.hinge == "on") for p in plans]
    for i, r in enumerate(res, 1):
        print(f"run {i}: " + ", ".join(f"{k} {'/'.join(v)}" for k, v in sorted(r["prices"].items())))
    bad = compare(res)
    if a.labour_table == "on":
        bad = max(bad, labour_compare(plans, cat))
    return bad


def labour_compare(plans, cat, out=print):
    """Plan #246 B3: the table on run 1's CP for every run must be identical (exit 1 otherwise); the table on each run's own CP
    and the runs' labour_extra / labour_drop are printed as notes (a different CP is the planner's, not the table's)."""
    def lab(P):
        Q = {"CP": list(P.get("CP") or []), "N": [], "R": [], "labour_extra": P.get("labour_extra") or [],
             "labour_drop": P.get("labour_drop") or []}
        labour_table.plan_labour(Q, cat, plate="repeat-check", out=lambda l: None)
        return Q["N"], Q["R"]
    first = [lab({"CP": plans[0].get("CP")}) for _ in plans]
    bad = 1 if any(x != first[0] for x in first) else 0
    out("DIFF table labour on run 1's CP" if bad else "SAME table labour on run 1's CP in every run")
    own = [lab(P) for P in plans]
    for i, x in enumerate(own[1:], 2):
        if x != own[0]:
            out(f"note: labour with run {i}'s own CP / extras / drops differs: N {sorted(set(x[0]) ^ set(own[0][0]))}, "
                f"R {sorted(set(x[1]) ^ set(own[0][1]))}")
    return bad


if __name__ == "__main__":
    sys.exit(main())
