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


_DOOR = (("Door Handle Outer Release {e} {s}", r"Outer.*(Handle|Release)|Handle.*Outer"), ("Weather Sheeting Door {e} {s}", r"Sheeting"),
         ("Door {e} Hinge Upper {s}|Door {e} Hinge Lower {s}", r"Hinge"))


def door_set(P, C, price):
    """Playbook 07 (user 2026-10-20): a replaced door brings its whole set; an item the catalogue lacks is a manual row. WB8100R 2026-12-26: the
    planner only wrote the gaps into its flags. price(name) = same-model price or None. Changes P["manual"], returns the lines to print."""
    rows = C.get("cat", []); CP = P.get("CP", []); say = []
    code = {l.split()[0]: _name(l) for _, l, *_ in rows if "- as above -" not in l}
    nm = lambda l: code.get(l.split()[0], "") if "- as above -" in l else _name(l)
    have = [nm(l) for v, l, *_ in rows if v in CP] + [f"{m[1]} {m[4] if len(m) > 4 else ''}" for m in P.get("manual", []) if len(m) > 1]
    fits = lambda x, rx, e, s: "Door" in x and re.search(rx, x, re.I) and not re.search("Back|Boot|Tailgate|Mirror", x) \
        and (e in x or not re.search("Front|Rear", x)) and (s in x or not re.search(r"\b[LR]H\b", x))
    for e, s in [m.groups() for x in list(have) for m in [re.match(r"Door (Front|Rear) (LH|RH)\s*$", x)] if m]:
        for want, rx in _DOOR:
            if any(fits(x, rx, e, s) for x in have): continue
            listed = any(fits(nm(l), rx, e, s) for _, l, *_ in rows)
            for n in ([want.split("|")[0]] if listed else want.split("|")):
                n = n.format(e=e, s=s); rm = None if listed else price(n)
                if rm: P.setdefault("manual", []).append(["40" if (e, s) == ("Front", "LH") else "50" if s == "LH" else "100" if e == "Front" else "90", n, rm, "1", ""])
                say.append(f"DOOR SET added {n} by hand at {rm}" if rm else f"PHOTO CHECK look: door {e} {s} is replaced, no {n} in the plan" + (" (it is in the catalogue)" if listed else " (no price)"))
    return say


def _name(l):
    return re.sub(r"\s*\([^()]*\)\s*$", "", re.sub(r"^\S+\s+(\[(?:[^\[\]]|\[[^\]]*\])*\]\s*)?", "", l)).strip()
