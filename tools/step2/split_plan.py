#!/usr/bin/env python3
"""One case planned by several planners AT ONCE (2026-12-26, user: "Yes pls do 1& 2"). Used by autorun.plan(); SPLIT_PLAN=0 = one planner as before.

  ends     parts of the front and the rear of the car
  side     parts of the sides (doors, pillars, sills, interior)
  labour   all labour + misc
  labour2  the same labour + misc by the other model (second opinion): a labour line stays only when BOTH want the panel.
           It runs beside the others and is done before `side`, so it costs no time.

Measured on 7 reviewed cases: memory/step2-model-ab-test.md. A share that is missing or broken = no plan here (autorun then plans with one
planner); only `labour2` may fail, then the first labour planner stands.
"""
import json, os, re, threading

SHARES = ("ends", "side", "labour", "labour2")
MODEL2 = os.environ.get("PLAN_MODEL2", "claude-opus-5-6")   # labour2, effort medium
ENDS = ("the FRONT of the car (bumper front, bonnet, headlamps, grille, radiator and engine bay, front fenders, front wheels, front suspension, windscreen front) "
        "and the REAR of the car (bumper rear, boot lid / tailgate, rear lamps, rear panel, boot floor, quarter panels, rear wheels, rear suspension, windscreen rear), and every part that is on neither side (exhaust, fuel tank, underbody, wiring, badges, car-wide items)")
SIDE = "the SIDES of the car (front and rear doors with everything in or on them, mirrors, door glass, pillars, sills / runningboards, roof and rooflining, seats, airbags, interior)"
HEAD = ("# YOUR SHARE OF THIS CASE (this overrides the output list above)\nSeveral planners do this case at the same moment and their files are merged. "
        "Read all photo names to understand the damage, but plan ONLY your share, completely; what is not yours is done by another planner: do not mention it, no flag for it.\n")
# sections of the slim prompt a share does not need (start of the section)
SKIP_LAB = ("## CATALOGUE", "## PRICES")
SKIP_PARTS = ("## LABOUR labels", "## MISC labels", "## Earlier cases")


def prompt(sections, share):
    """slim_brief's sections cut down to one share, with the share as the last word"""
    lab = share.startswith("labour")
    S = [s for s in sections if not s.startswith(SKIP_LAB if lab else SKIP_PARTS)]
    S[-1] = re.sub(r'"coverage": \{"<photo name>".*?(?=\nWrite the file ONCE)', '(no "coverage" key)', S[-1], flags=re.S)
    if lab:
        S.append(HEAD + 'Yours: ALL labour and misc. Write only the keys "N", "R", "CM", "flags". Another planner ticks the parts exactly as the photo names say (the catalogue '
                 'is not shown here); work out which parts are replaced and decide the labour from that. Write nothing about parts.')
    else:
        S.append(HEAD + f'Yours: the PARTS of {ENDS if share == "ends" else SIDE}. Write only "CP", "manual", "qty", "cmt", "delete", "flags". NO "N", "R", "CM": another planner '
                 'does all labour and misc. A part belongs to the area of the PLACE it sits on the car, whichever catalogue group its value is in. '
                 'A photo named Front / Rear Number Plate is a misc line, never a Number Plate Holder.')
    return S


def merge(got):
    P = {"CP": [], "N": [], "R": [], "CM": [], "manual": [], "qty": {}, "cmt": {}, "delete": [], "flags": [], "labour_left_out": []}
    rows = set()
    for k in ("ends", "side"):
        g = got[k]
        for key in ("CP", "delete"):
            P[key] += [v for v in g.get(key) or [] if v not in P[key]]
        for m in g.get("manual") or []:
            t = tuple(str(x).strip().lower() for x in (m[0], m[1], m[4] if len(m) > 4 else ""))   # group, name, comment: a second price is not a second row
            if t not in rows: rows.add(t); P["manual"].append(m)
        for key in ("qty", "cmt"):
            for a, b in (g.get(key) or {}).items():
                if P[key].setdefault(a, b) != b: P["flags"].append(f"check {a}: {key} '{P[key][a]}' at the ends, '{b}' at the sides")
    both = [v for v in got["side"].get("CP") or [] if v in (got["ends"].get("CP") or [])]
    if both: P["flags"].append("used at the ends AND the sides, check the second copy: " + ", ".join(both))
    one, two = got["labour"], got.get("labour2")
    N = list(dict.fromkeys(one.get("N") or [])); R = [x for x in dict.fromkeys(one.get("R") or []) if x not in N]
    if two:
        want = list(dict.fromkeys((two.get("N") or []) + (two.get("R") or [])))
        P["labour_left_out"] = [x for x in N + R if x not in want] + [x for x in want if x not in N + R]
        N, R = [x for x in N if x in want], [x for x in R if x in want]
    P["N"], P["R"], P["CM"] = N, R, list(dict.fromkeys(one.get("CM") or []))
    for k in ("ends", "side", "labour"): P["flags"] += got[k].get("flags") or []
    return P


def read(path, share):
    """the share's file, or None. A parts planner with nothing to do still writes its empty CP list; labour must have a line."""
    try:
        with open(path) as f: g = json.load(f)
    except (OSError, ValueError): return None
    if not isinstance(g, dict): return None
    if share.startswith("labour"): return g if isinstance(g.get("N"), list) and isinstance(g.get("R"), list) and g["N"] + g["R"] else None
    return g if isinstance(g.get("CP"), list) else None


def run(out, ask, say):
    """ask(share, path) = one planner run that writes `path`. True = the merged plan is in `out`."""
    path = {k: f"{os.path.splitext(out)[0]}.{k}.json" for k in SHARES}

    def one(k):
        try: ask(k, path[k])
        except Exception as e: say(f"planner {k}: {type(e).__name__} {str(e)[:80]}")
    for f in path.values():
        if os.path.exists(f): os.remove(f)
    T = [threading.Thread(target=one, args=(k,)) for k in SHARES]
    for t in T: t.start()
    for t in T: t.join()
    got = {k: read(f, k) for k, f in path.items()}
    for f in path.values():
        if os.path.exists(f): os.remove(f)
    lost = [k for k in SHARES if not got[k]]
    if lost: say(f"planner share without an answer: {', '.join(lost)}")
    if set(lost) - {"labour2"}: return False
    try: P = merge(got)
    except (AttributeError, IndexError, KeyError, TypeError) as e:
        say(f"planner shares do not fit together: {type(e).__name__} {str(e)[:80]}"); return False
    with open(out, "w") as f: json.dump(P, f, ensure_ascii=False)
    if P["labour_left_out"]: say("labour only one planner wanted, left out: " + ", ".join(P["labour_left_out"]))
    return True
