"""Labour every plan must have, added before anything is ticked (apply_plan.py)."""
import re


def doorskins(P, C):
    """Playbook 07: a replaced door also gets R Doorskin of that door (the user added it in KCM8604, WA9150L, WVH6628; missed in RP4115
    2026-12-26). Only a label Merimen offers, not one the plan already has as N. Changes P["R"], returns what was added."""
    labs = {l for l, *_ in C.get("labs", [])}; new = []
    for v, l, *_ in C.get("cat", []):
        m = v in P["CP"] and re.search(r"\] Door (Front|Rear) (LH|RH) \(", l)
        d = m and f"Doorskin {m[1]} {m[2]}"
        if d and d in labs and d not in P["R"] + P["N"] + new: new.append(d)
    P["R"] += new
    return new
