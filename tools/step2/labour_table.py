#!/usr/bin/env python3
"""Plan #246 B: labour N / R from a rules table (tools/step2/labour_table.json), behind LABOUR_TABLE (default off).

Each rule: {"id", "when": {"area": "front|rear|side|any", "part": "<regex on a CP base name>"}, "sides": "trigger|both|none",
            "N": [{"label": "<template>", "needs_part": "<regex>"|null, "rr": bool}], "R": ["<template>"...], "keep": bool, "src"}
- Triggers are the CP base names (catalogue label without its code, bracket and part number). The area of a trigger is
  side_guard.zone() ("side" = a door / pillar / runningboard trigger); "any" matches every trigger.
- Templates: "{side}" = the trigger's side, "{other}" = the other side. A side-less trigger takes the rule's "sides": "both" =
  LH and RH, "none" = the template without its side word, "trigger" = no output for a sided template.
  "A|B" = the first alternative found in cat.labs (labels compared after collapsing spaces, case-insensitive); "{part}" = the
  trigger's own base name; a template that is only "{part}" ticks a part whose own name is a labour label (playbook 07:
  N = the panel replaced) and is silent otherwise.
- "when": {"unless": "<regex>"}: the rule does not fire when any CP base name matches it; {"with": "<regex>"}: it fires only
  when some CP base name also matches it (e.g. "tailgate cars").
- An N entry with "needs_part" is ticked only when a CP base name on the same side matches it; "rr": true = an R&R job (no part).
- Output: every match (owner batch 3: "tick MORE R"), deduped by (box, label); N and R on one label -> N only; sorted.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import side_guard  # noqa: E402

TABLE = os.path.join(HERE, "labour_table.json")
SIDE_WALL = re.compile(r"\b(door|pillar|runningboard|rocker|side skirt)\b", re.I)


def on(env=None) -> bool:
    return (env if env is not None else os.environ).get("LABOUR_TABLE", "off").lower() in ("1", "on", "true", "yes")


def load(path=TABLE):
    return json.load(open(path, encoding="utf-8"))


def norm(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def base(label) -> str:
    """A CP label ("LT0095 [All] Quarter Panel Liner Rear LH (6563858040)") or a part row ("... x1") -> its base name."""
    s = side_guard.label(norm(label))
    return re.sub(r"\s+x\d+$", "", s).strip()


def area(name) -> str:
    if SIDE_WALL.search(name) and not re.search(r"\bdoor (back|mirror)\b", name, re.I):
        return "side"
    return side_guard.zone(name) or "any"


def _fill(tpl, s):
    if "{side}" in tpl or "{other}" in tpl:
        if s is None:
            return None
        return tpl.replace("{side}", s).replace("{other}", "RH" if s == "LH" else "LH")
    return tpl


def _sides(rule, trig_side):
    if trig_side:
        return [trig_side]
    mode = rule.get("sides", "trigger")
    return ["LH", "RH"] if mode == "both" else ["none"] if mode == "none" else [None]


def _resolve(tpl, s, labs, parts=()):
    """(label found in labs | None, the text tried)."""
    tried = []
    alts = []
    for alt in tpl.split("|"):
        alt = alt.strip()
        alts += list(parts) if alt == "{part}" else [alt]
    for alt in alts:
        t = (re.sub(r"\s*\{(side|other)\}", "", alt) if s == "none" else _fill(alt, s))
        if t is None:
            continue
        t = norm(t)
        tried.append(t)
        if t.lower() in labs:
            return labs[t.lower()], t
    return None, (tried[0] if tried else None)


def run(cp, labs, table=None):
    """cp: CP labels (or base names); labs: the case's labour labels (cat.labs names).
    -> {"N": [...], "R": [...], "why": {"N|label": [rule ids]}, "unmatched": [label texts not in labs]}"""
    table = table if table is not None else load()
    rules = table["rules"] if isinstance(table, dict) else table
    names = [base(x) for x in cp if x]
    L = {norm(l).lower(): norm(l) for l in labs if l}
    got, why, unmatched = {}, {}, set()
    for r in rules:
        rx = re.compile(r["when"]["part"], re.I)
        want_area = r["when"].get("area", "any")
        trig = [n for n in names if rx.search(n) and (want_area == "any" or area(n) == want_area)]
        if not trig:
            continue
        if r["when"].get("unless") and any(re.search(r["when"]["unless"], n, re.I) for n in names):
            continue
        if r["when"].get("with") and not any(re.search(r["when"]["with"], n, re.I) for n in names):
            continue
        sides = []
        for n in trig:
            for s in _sides(r, side_guard.side(n)):
                if s not in sides:
                    sides.append(s)
        for box in ("N", "R"):
            for e in r.get(box, []):
                tpl, need = (e, None) if isinstance(e, str) else (e["label"], e.get("needs_part"))
                for s in sides:
                    if need:
                        nx = re.compile(need, re.I)
                        if not any(nx.search(n) and (s in (None, "none") or side_guard.side(n) in (None, s)) for n in names):
                            continue
                    own = [n for n in trig if s in (None, "none") or side_guard.side(n) in (None, s)]
                    lab, tried = _resolve(tpl, s, L, own)
                    if tried is None:
                        continue
                    if lab is None:
                        if tpl.strip() != "{part}":   # "{part}" alone = only when the part's own name is a labour label
                            unmatched.add(tried)
                        continue
                    k = (box, lab)
                    got[k] = True
                    why.setdefault(f"{box}|{lab}", []).append(r["id"])
    n = sorted(l for b, l in got if b == "N")
    rr = sorted(l for b, l in got if b == "R" and l not in n)
    return {"N": n, "R": rr, "why": {k: sorted(set(v)) for k, v in why.items()}, "unmatched": sorted(unmatched)}


def _photos(e):
    p = e.get("photos")
    return [str(x) for x in p] if isinstance(p, list) and p else None


def plan_labour(P, cat, *, plate, table=None, out=print):
    """LABOUR_TABLE=on, in apply_plan.py before side_guard.guard(): P["N"] / P["R"] = the table on the plan's CP, then the agent's
    labour_extra / labour_drop (each needs photo numbers and a why; a "keep" rule's label cannot be dropped). A plan written
    before the switch (N / R and no labour_extra / labour_drop) gets the table and a case note. Returns the notes for the case."""
    table = table if table is not None else load()
    lab = {v: side_guard.base_name(n) for v, n in side_guard.part_names(cat).items()}
    labs = [x[0] if isinstance(x, (list, tuple)) else x for x in (cat or {}).get("labs", [])]
    res = run([lab[v] for v in P.get("CP", []) if v in lab], labs, table)
    notes = []
    old = (P.get("N") or P.get("R")) and "labour_extra" not in P and "labour_drop" not in P
    if old:
        a, b = set(P.get("N") or []) | set(P.get("R") or []), set(res["N"]) | set(res["R"])
        out(f"LABOUR {plate} older plan: the agent's N/R not used; table adds {sorted(b - a)}, leaves out {sorted(a - b)}")
        notes.append("labour chosen by the rules table; the AI's older labour list was not used")
    for u in res["unmatched"]:
        out(f"TABLE {plate} no labour label \"{u}\"")
    N, R = list(res["N"]), list(res["R"])
    L = {norm(l).lower(): norm(l) for l in labs}
    rules = table["rules"] if isinstance(table, dict) else table
    keep = {k.split("|", 1)[1] for k, ids in res["why"].items() if any(r["id"] in ids and r.get("keep") for r in rules)}
    lst = lambda k: P.get(k) if isinstance(P.get(k), list) else []  # noqa: E731  anything else from the agent is ignored
    for e in lst("labour_extra"):
        if not isinstance(e, dict):
            out(f"LABOUR {plate} extra ignored (not an entry): {e}")
            continue
        l, box = norm(e.get("label")), str(e.get("box") or "R").upper()
        if not _photos(e) or not e.get("why") or l.lower() not in L or box not in ("N", "R"):
            out(f"LABOUR {plate} extra ignored (needs a label in cat.labs, box N/R, photo numbers and why): {e}")
            continue
        l = L[l.lower()]
        (N if box == "N" else R).append(l)
        out(f"LABOUR EXTRA {plate} {l}: {e['why']} (photo {', '.join(_photos(e))})")
        notes.append(f"labour added: {l} ({e['why']})")
    for e in lst("labour_drop"):
        if not isinstance(e, dict) or not _photos(e) or not e.get("why"):
            out(f"LABOUR {plate} drop ignored (needs photo numbers and why): {e}")
            continue
        hit = [x for x in N + R if x.lower() == norm(e.get("label")).lower()]
        if not hit:
            out(f"LABOUR {plate} drop ignored, not in the labour list: {e.get('label')}")
            continue
        l = hit[0]
        if l in keep:
            out(f"LABOUR {plate} drop ignored, a keep rule: {l}")
            continue
        N, R = [x for x in N if x != l], [x for x in R if x != l]
        out(f"LABOUR DROP {plate} {l}: {e['why']} (photo {', '.join(_photos(e))})")
        notes.append(f"labour left out: {l} ({e['why']})")
    P["N"] = sorted(set(N))
    P["R"] = sorted(set(R) - set(N))
    out(f"LABOUR {plate} table: N {len(P['N'])}, R {len(P['R'])}")
    return notes
