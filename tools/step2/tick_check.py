"""Select Parts read-back after tickall.mjs (2026-12-06, WYP5152 live test). selcheck.mjs gives {sel, miss, gone}; apply_plan.py ticks
once more what did not stick, reads again and calls readback_lines()."""
import json


def readback_lines(p, st):
    """-> (lines to print, parts still not ticked). A labour line Merimen takes off again cannot be done better by ticking again
    (N Front Pillar Outer RH while N Bodyside Section Front RH is ticked; N and R on the same label): it is reported, never a stop.
    "kept the N/R already ticked" = the other column of that label is ticked. A part (CP) or misc (CM) box that does not stick is a stop."""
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
    cp = [m for m in rest if m.startswith(("CP ", "CM "))]   # a misc box (CM) left off is a missing estimate line too: a stop
    # a planned misc not on Select Parts at all is the same missing estimate line (round 2 review): a stop too. A CP not on the
    # page already fails the landing check (_apply_clean); labour not on the page stays a printed line (Alternatives)
    cp += [g for g in (st.get("gone") or []) if g.startswith("CM ")]
    out = []
    if kept:
        out.append(f"{p} kept the N/R already ticked: {json.dumps(kept)}")
    if lab:
        out.append(f"{p} LABOUR NOT TICKED (Merimen took it off, check): {json.dumps(lab)}")
    if st.get("gone"):
        out.append(f"{p} planned but not on the page: {json.dumps(st['gone'])}")
    return out, cp
