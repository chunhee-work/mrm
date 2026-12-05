#!/usr/bin/env python3
"""Replay test: past cases done on the Mac are the answer key; today's checks run on them offline (no Merimen, no Chrome).

  python3 tools/replay/replay.py <bundle dir> [PLATE ...]        # prints the report, writes <bundle>/replay_report.json

The bundle (owner 2026-11-30, made by the Mac's Claude, see tools/replay/README.md):
  <batch>/data/<P>.json, meta.json, ids.txt, report/final_<P>.json, report/rows_<P>.json, report/extras_<P>.json, db/names/<P>-NN.json
  mrm-bot/photoplan.json, mrm-bot/s2/cat_<P>.json, mrm-bot/s2/final_plan_<P>.json
  final_rows/<P>.json  = rows.mjs read AFTER the user's own review in Merimen: the estimate parts as the user left them.

Per case it checks, against the answer key:
  1. side guard (tools/step2/side_guard.py) on the Mac plan: each part it takes out is a CATCH when the user deleted it too, a
     WRONG REMOVAL when the user kept it (that is a bug in the guard, fix it before the next case).
  2. the Mac plan's parts vs the answer key: EXTRA (planned, the user deleted it) / MISSED (the user added it, not planned), before
     and after the guard.
  3. bumper sensor rows: one side-less row must be qty 2 (playbook 07).
  4. photo names: lone-side fixes (mac_batch.fix_lone_sides) on the model names + the user's edits; a fix is RIGHT when the user's
     final name has the fixed side, WRONG when the user kept the old side (only for photos the user renamed; others are listed).
  5. Adjuster Report: Inspected At has a town (report_spec.inspect_at_of) for the case's workshop.
Labour is not in the answer key (rows.mjs reads parts only), so labour lines the guard takes out are listed, not scored."""
import copy
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "step2"))
sys.path.insert(0, os.path.join(REPO, "worker"))
import side_guard  # noqa: E402


def _load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def norm(s):
    """Row display names are cut at 45 characters and carry [..] variant notes (sometimes cut before the "]") that catalogue labels
    lack: compare on the part words only."""
    s = re.sub(r"\([^)]*(\)|$)", " ", s or "")
    s = re.sub(r"\[[^\]]*(\]|$)", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def same(label, row, qty=""):
    """Same part. A one-row pair (qty 2, the catalogue has one side only) may show the other side's word on the row (batch 13:
    plan Tailgate Hinge RH = the user's row "Tailgate Hinge LH" qty 2), so with qty 2 the side word is ignored."""
    a, b = norm(label), norm(row)
    if len((row or "").strip()) >= 44 and b and a.startswith(b):
        return True   # the row name was cut at 45 characters ("... (Less Reinforcement) R")
    if str(qty).strip() == "2":
        a, b = re.sub(r"\b(lh|rh)\b", "", a).split(), re.sub(r"\b(lh|rh)\b", "", b).split()
    return bool(a) and bool(b) and a == b


def labels(cat):
    """{value: label}. A "- as above -" row is another variant (colour, model) of the item with the same part code ("CM1145 [FRT &
    RR Bumper Same] - as above -" = Bumper Clips): the dump is sorted by label, so the row above is NOT that item; look the code up,
    same group first."""
    rows = cat.get("cat", [])
    by_code = {}
    for v, l, *_ in rows:
        t = side_guard.label(l)
        if t and not re.match(r"^-\s*as above\s*-$", t, re.I):
            code = (l.split() or [""])[0]
            by_code.setdefault((v.split("@")[0], code), t)
            by_code.setdefault(("", code), t)
    out, last = {}, ""
    for v, l, *_ in rows:
        t = side_guard.label(l)
        if re.match(r"^-\s*as above\s*-$", t, re.I):
            code = (l.split() or [""])[0]
            t = by_code.get((v.split("@")[0], code)) or by_code.get(("", code)) or last
        out[v] = last = t
    return out


def find_cases(bundle):
    """{PLATE: batch dir} for every case that has a Mac plan and an answer key."""
    out = {}
    for d in sorted({os.path.dirname(os.path.dirname(p)) for p in glob.glob(os.path.join(bundle, "**", "data", "*.json"), recursive=True)}):
        for f in glob.glob(os.path.join(d, "data", "*.json")):
            out.setdefault(os.path.splitext(os.path.basename(f))[0].upper(), d)
    return out


def home(bundle):
    for c in (os.path.join(bundle, "mrm-bot"), os.path.join(bundle, "~", "mrm-bot"), bundle):
        if os.path.isdir(os.path.join(c, "s2")):
            return c
    return os.path.join(bundle, "mrm-bot")


def answer_rows(bundle, plate):
    for p in (os.path.join(bundle, "final_rows", f"{plate}.json"), *glob.glob(os.path.join(bundle, "**", "final_rows", f"{plate}.json"), recursive=True)):
        got = _load(p)
        if isinstance(got, list):
            return got
        if isinstance(got, str) and "[" in got:
            return json.loads(got[got.index("["):])
    return None


def desk_of(batch, plate):
    """Desk rows (model name, user's final name) in the user's order, from the batch folder as the worker / Mac wrote it."""
    rows = _load(os.path.join(batch, "report", f"rows_{plate}.json"), []) or []
    edits = {}
    for f in glob.glob(os.path.join(batch, "db", "names", f"{plate}-*.json")) + glob.glob(os.path.join(batch, "db_names", f"{plate}-*.json")):
        d = _load(f, {}) or {}
        if d.get("n") is not None:
            edits[int(d["n"])] = d.get("name") or ""
    order = (_load(os.path.join(batch, "db", "orders", f"{plate}.json"), {}) or {}).get("order") or [r.get("n") for r in rows]
    by_n = {r.get("n"): r for r in rows}
    return [{"src_name": str(n), "model_name": by_n[n].get("name") or "", "final_name": edits.get(n)} for n in order if n in by_n]


def price_shadow(plan, key, model, names, cat):
    """One line per plan manual row: agent price -> code price (source, rows) | user's final price. The user's own manual rows are taken
    out of the page rows first (an old answer key has no row kind), so a row is never priced from itself."""
    sys.path.insert(0, os.path.join(REPO, "tools", "step2"))
    import tempfile
    import manual_prices
    man = {manual_prices.norm(m[1]) for m in plan.get("manual") or [] if len(m) > 1}
    page = [r for r in key or [] if manual_prices.norm(r[4] if len(r) > 4 and r[4] else r[0]) not in man]
    final = {}
    for r in key or []:
        final.setdefault(manual_prices.norm(r[4] if len(r) > 4 and r[4] else r[0]), r[2] if len(r) > 2 else "")
    known = None if names is None else ({manual_prices.base(n).lower() for n in names} |
                                        {manual_prices.base(side_guard.label(l)).lower() for _, l, _ in (cat.get("cat") or [])})
    P = copy.deepcopy(plan)
    agent = [str(m[2]) if len(m) > 2 else "" for m in P.get("manual") or []]
    lines = []
    with tempfile.TemporaryDirectory() as tmp:
        manual_prices.apply(P, plate="shadow", batch=tmp, case_id="shadow", model=model, rows=page, photo_names=known, env={},
                            out=lambda l: lines.append(l) if l.startswith("PRICE shadow ") else None)
    out = []
    for m, a, l in zip(P.get("manual") or [], agent, lines):
        src = l.split(": ", 1)[1].split(") ", 1)[0] + ")" if ": " in l else ""
        out.append(f"{m[1]}: agent {a or '-'} -> code {src} | user {final.get(manual_prices.norm(m[1]), 'deleted')}")
    return out


def one(bundle, batch, plate):
    H = home(bundle)
    res = {"plate": plate, "skipped": None}
    P = _load(os.path.join(H, "s2", f"final_plan_{plate}.json"))
    cat = _load(os.path.join(H, "s2", f"cat_{plate}.json"), {}) or {}
    key = answer_rows(bundle, plate)
    if not P or key is None:
        res["skipped"] = "no Mac plan" if not P else "no answer key (final_rows)"
        return res
    lab = labels(cat)
    keyn = [r[0] for r in key if r and r[0]]
    keyq = {r[0]: (r[1] if len(r) > 1 else "") for r in key if r and r[0]}

    def parts(plan):
        return [lab.get(v, v) for v in plan.get("CP", [])] + [m[1] for m in plan.get("manual", []) if len(m) > 1]

    def diff(plan):
        got, left = parts(plan), list(keyn)
        extra = []
        for x in got:
            i = next((i for i, r in enumerate(left) if same(x, r)), None)
            if i is None:
                i = next((i for i, r in enumerate(left) if same(x, r, keyq.get(r))), None)
            if i is None:
                extra.append(x)
            else:
                left.pop(i)
        return extra, left

    res["before"] = dict(zip(("extra", "missed"), diff(P)))
    names = side_guard.names_for(batch, plate, H)
    G = copy.deepcopy(P)
    gone = side_guard.guard(G, cat, names)
    res["guard"] = {"catch": [], "wrong": [], "labour": []}
    for kind, label, why in gone:
        if kind in ("part", "manual"):
            res["guard"]["wrong" if any(same(label, r) for r in keyn) else "catch"].append(f"{label} ({why})")
        else:
            res["guard"]["labour"].append(f"{kind} {label} ({why})")
    res["after"] = dict(zip(("extra", "missed"), diff(G)))
    # 3 sensors
    sens = [r for r in key if r and re.match(r"^(Bumper (Front|Rear) Sensor|(Front|Rear) Bumper Sensor)\b(?!.*\b(LH|RH)\b)", r[0] or "", re.I)]
    res["sensor"] = [f"{r[0]} qty {r[1]}" for r in sens]
    # 4 photo sides
    try:
        from autopilot_worker import mac_batch
        desk = desk_of(batch, plate)
        _, flips = mac_batch.fix_lone_sides(desk)
        def on_estimate(name):
            base = norm(side_guard.SIDE.sub("", name))
            sd = side_guard.side(name)
            return any(side_guard.side(r) == sd and base and set(base.split()) - {"rear", "front"} <= set(norm(r).split()) for r in keyn)
        res["sides"] = [f"{o} -> {n}: " + ("RIGHT (user's estimate has that side)" if on_estimate(n) and not on_estimate(o) else
                                           "WRONG (user's estimate has the old side)" if on_estimate(o) and not on_estimate(n) else "unclear")
                        for o, n in flips]
    except Exception as e:  # noqa: BLE001
        res["sides"] = [f"not checked: {e}"]
    # 6 manual prices (plan #246 A, shadow): the agent's price, the price the code sets now, and the price the user left in Merimen
    try:
        res["prices"] = price_shadow(P, key, _load(os.path.join(batch, "meta.json"), {}).get(plate, ""), names, cat)
    except Exception as e:  # noqa: BLE001
        res["prices"] = [f"not checked: {e}"]
    # 5 Inspected At
    try:
        from autopilot_worker.report_spec import inspect_at_of
        data = _load(os.path.join(batch, "data", f"{plate}.json"), {}) or {}
        ws = (data.get("case") or data).get("workshop") or data.get("workshopMatch") or ""
        ws = ws if isinstance(ws, dict) else {"name": ws}
        res["inspect_at"] = inspect_at_of(ws) if ws.get("name") else None
    except Exception as e:  # noqa: BLE001
        res["inspect_at"] = f"not checked: {e}"
    return res


def summary(results):
    done = [r for r in results if not r["skipped"]]
    tot = lambda k, s: sum(len(r[k][s]) for r in done)  # noqa: E731
    return {"cases": len(results), "checked": len(done), "skipped": {r["plate"]: r["skipped"] for r in results if r["skipped"]},
            "guard_catch": tot("guard", "catch"), "guard_wrong": tot("guard", "wrong"),
            "extra_before": tot("before", "extra"), "extra_after": tot("after", "extra"),
            "missed_before": tot("before", "missed"), "missed_after": tot("after", "missed")}


def main(argv):
    bundle, only = argv[0], {p.upper() for p in argv[1:]}
    cases = find_cases(bundle)
    results = [one(bundle, b, p) for p, b in cases.items() if not only or p in only]
    out = {"summary": summary(results), "cases": results}
    with open(os.path.join(bundle, "replay_report.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    s = out["summary"]
    print(f"REPLAY {s['checked']}/{s['cases']} cases checked")
    print(f"  side guard: {s['guard_catch']} right removals, {s['guard_wrong']} WRONG removals (the user kept those parts)")
    print(f"  extra parts (user deleted): {s['extra_before']} -> {s['extra_after']} with the guard")
    print(f"  missed parts (user added):  {s['missed_before']} -> {s['missed_after']} with the guard")
    from collections import Counter
    for k, what in (("extra", "planned, the user deleted"), ("missed", "the user added, not planned")):
        c = Counter(re.sub(r"\b(lh|rh)\b", "", norm(x)).strip() for r in results if not r["skipped"] for x in r["after"][k])
        rep = [f"{n} x{c[n]}" for n in sorted(c, key=lambda n: -c[n]) if c[n] > 1]
        print(f"  repeated {k} ({what}): " + (", ".join(rep) or "none"))
    for r in results:
        if r["skipped"]:
            continue
        for w in r["guard"]["wrong"]:
            print(f"  WRONG {r['plate']}: {w}")
    print("  manual prices (plan #246 shadow: agent -> code | user's final):")
    for r in results:
        for l in r.get("prices") or []:
            print(f"    {r['plate']} {l}")
    return 1 if s["guard_wrong"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
