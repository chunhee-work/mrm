"""Select Parts read-back after tickall.mjs (2026-12-06, WYP5152 live test). selcheck.mjs gives {sel, miss, gone}; apply_plan.py ticks
once more what did not stick, reads again and calls readback_lines()."""
import json
import re


def manual_rows(items, cat, plan):
    """Owner 2026-12-06 ("all automated", playbook 07 "a catalogue miss becomes a MANUAL row, never a drop"): a planned part (CP) or
    misc (CM) that does not stay ticked, or is not on Select Parts at all, is added as a manual estimate row instead of a hand fix.
    items = "CP <value>" / "CM <label>"; cat = cat_<P>.json {"cat": [[value, label, ...]]}. -> [group, name, "", qty, comment]
    rows (price "" = set by manual_prices, as every manual row); a name the plan already has as a manual row is skipped."""
    lab = {str(r[0]): str(r[1]) for r in (cat or {}).get("cat") or [] if len(r) > 1}
    have = {str(m[1]).lower() for m in plan.get("manual") or [] if len(m) > 1}
    qty, cmt = plan.get("qty") or {}, plan.get("cmt") or {}
    out = []
    for it in items:
        k, _, v = it.partition(" ")
        if k == "CP":
            name, grp = lab.get(v, ""), v.split("@")[0]
        else:
            name, grp = v, _group(lab, v)
        full = re.sub(r"\s+", " ", re.sub(r"\(.*?\)", "", name)).strip()
        name = re.sub(r"\s*\[.*$", "", full).strip()
        if not name or not grp or name.lower() in have:
            continue
        have.add(name.lower())
        out.append([grp, name, "", str(qty.get(full) or qty.get(name) or 1), cmt.get(full) or cmt.get(name) or ""])
    return out


def _group(lab, name):
    """The estimate group for a misc turned into a part row: the side / end of the car (add_missing.group's rule)."""
    want = "Front" if re.search(r"front|bonnet|headlamp|fender|grille|radiator|windscreen", name, re.I) else \
        "Rear" if re.search(r"rear|tailgate|boot|quarter|trunk|spare", name, re.I) else None
    for v, l in lab.items():
        if want and re.search(rf"Bumper {want} Cover", l):
            return v.split("@")[0]
    return next(iter(lab), "@").split("@")[0]


def readback_lines(p, st):
    """-> (lines to print, parts still not ticked). A labour line Merimen takes off again cannot be done better by ticking again
    (N Front Pillar Outer RH while N Bodyside Section Front RH is ticked; N and R on the same label): it is reported, never a stop.
    "kept the N/R already ticked" = the other column of that label is ticked. -> cp = the parts (CP) / misc (CM) that did not stick or
    are not on the page: the caller turns them into manual rows (manual_rows)."""
    other = {"N": "CLR", "R": "CL"}
    sel = st.get("sel") or {}
    miss = st.get("miss") or []
    kept = []
    for m in miss:
        k, _, label = m.partition(" ")
        if k in other and label in (sel.get(other[k]) or []):
            kept.append(m)
    rest = [m for m in miss if m not in kept]
    lab = [m for m in rest if not m.startswith(("CP ", "CM "))]
    cp = [m for m in rest if m.startswith(("CP ", "CM "))]
    # owner 2026-12-06 ("all automated"): a part / misc still off, or not on Select Parts at all, is no stop and no hand fix: the
    # caller adds it as a manual estimate row (manual_rows); only planned labour not on the page stays a printed line
    gone = st.get("gone") or []
    cp += [m for m in gone if m.startswith(("CP ", "CM ")) and m not in cp]
    out = []
    if kept:
        out.append(f"{p} kept the N/R already ticked: {json.dumps(kept)}")
    if lab:
        out.append(f"{p} LABOUR NOT TICKED (Merimen took it off, check): {json.dumps(lab)}")
    gl = [m for m in gone if not m.startswith(("CP ", "CM "))]
    if gl:
        out.append(f"{p} planned but not on the page: {json.dumps(gl)}")
    return out, cp
