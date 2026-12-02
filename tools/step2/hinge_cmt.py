"""Door hinge comments the Step 2 plan forgot (playbook 07 + 08: every door hinge row whose name does not say Upper/Lower gets
"Upper LH & Lower LH" / "Upper RH" / "Lower RH"...). 2026-12-02 website speed test round 4 (DCD4004): the plan ticked
Door Front Hinge x2 and Door Rear Hinge x2 with no comment -> checkall "HINGE NO CMT" stopped Phase B. finish.py now fills them.

door_hinge_cmts(rows, cmts) -> {setcmt key: comment}
  rows: rows.mjs rows ([display name, qty, ...] in page order); cmts: cmtread.mjs pairs ([display name, comment] in page order)
  The side comes from the row name (LH/RH) or, for a side-less hinge, from the other door parts of that end (Door Lock Front RH...).
  Rows of the same name are keyed "Name#n" (setcmt.mjs counts them in page order). Unclear cases are left alone (checkall still flags).
"""
import re

HINGE = re.compile(r"\bDoor\b.*\bHinge\b|\bHinge\b.*\bDoor\b", re.I)


def _end(name):
    return "Front" if re.search(r"\bF(ro)?nt\b", name, re.I) else "Rear" if re.search(r"\bRe?a?r\b", name, re.I) else None


def _sides(name):
    return [s for s in ("LH", "RH") if re.search(rf"\b{s}\b", name)]


def door_hinge_cmts(rows, cmts):
    names = [str(r[0]).strip() for r in rows if r and str(r[0]).strip()]
    # comments per display name, in page order (same order setcmt counts)
    said = {}
    for n, v in cmts or []:
        said.setdefault(str(n).strip(), []).append(str(v).strip())
    groups = {}
    for n in names:
        if HINGE.search(n) and not re.search(r"Upper|Lower|Upr|Lwr", re.sub(r"\[.*$", "", n), re.I):
            groups.setdefault(n, 0)
            groups[n] += 1
    fix = {}
    for n, count in groups.items():
        if any(re.search(r"Upper|Lower", v, re.I) for v in said.get(n, [])):
            continue   # already commented (checkall passes it)
        base = re.sub(r"\s*\[.*$", "", n)
        own = _sides(base)
        if own:
            side = own
        else:
            end = _end(base)
            if not end:
                continue
            side = sorted({s for m in names if re.search(r"\bDoor\b", m) and not HINGE.search(m) and _end(m) == end for s in _sides(m)})
        if count == 1 and len(side) == 1:
            fix[n] = f"Upper {side[0]} & Lower {side[0]}"
        elif count == 2 and len(side) == 1:
            fix[n + "#1"], fix[n + "#2"] = f"Upper {side[0]}", f"Lower {side[0]}"
        elif count == 2 and len(side) == 2:
            fix[n + "#1"], fix[n + "#2"] = "Upper LH & Lower LH", "Upper RH & Lower RH"
    return fix
