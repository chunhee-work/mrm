"""Select Parts read-back after tickall.mjs (2026-12-06, WYP5152 live test). selcheck.mjs gives {sel, miss, gone}; apply_plan.py ticks
once more what did not stick, reads again and calls readback_lines()."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import side_guard  # noqa: E402


def manual_rows(items, cat, plan, copies=None):
    """Owner 2026-12-06 ("all automated", playbook 07 "a catalogue miss becomes a MANUAL row, never a drop"): a planned part (CP)
    that does not stay ticked, or is not on Select Parts at all, is added as a manual estimate row instead of a hand fix.
    items = "CP <value>"; cat = cat_<P>.json {"cat": [[value, label, ...]]}, labels like "LT0095 [All] Quarter Panel Liner Rear LH
    (6563858040)". The row name is the catalogue name without the code / group prefix, the part number and any bracket
    (side_guard.label when the first word is a code, then the bracket cut): "Quarter Panel Liner Rear LH"; the group is the part's own catalogue group.
    -> (rows, skipped): rows = [group, name, "", qty, comment] (price "" = set by manual_prices, as every manual row); a name the
    plan already has as a manual row is left out (it is on the estimate already); two parts of one cut name in this call
    get two rows (the second keeps its bracket words) or, with the same words, one row with the qty added (review round 22); skipped = the items with no catalogue label
    (cat_<P>.json missing or without that value): the caller prints them, never a silent drop.
    copies (a list, filled when given): the items whose name the PLAN itself has as a manual row (playbook 07 "Same catalogue item
    needed twice": the catalogue row + a manual copy). Only the copy is on the estimate then, one of the two planned rows: the
    caller prints them (review round 12), and they are not auto rows (a re-apply ticks the catalogue row again)."""
    lab = {str(r[0]): str(r[1]) for r in (cat or {}).get("cat") or [] if len(r) > 1}
    have = {_playbook_name(str(m[1])).lower() for m in plan.get("manual") or [] if len(m) > 1}
    auto = {_playbook_name(str(m[1])).lower() for m in ((plan.get("_auto") or {}).get("manual") or []) if len(m) > 1}
    own = have - auto   # the plan's own manual rows, before this call adds any (review round 13)
    qty, cmt = plan.get("qty") or {}, plan.get("cmt") or {}
    out, skipped, mine = [], [], set()
    for it in items:
        k, _, v = it.partition(" ")
        if k != "CP":
            continue
        full = re.sub(r"\s+", " ", _name(lab.get(v, ""))).strip()
        cut = re.sub(r"\s*\[.*$", "", full).strip()
        name = _playbook_name(cut)
        if not name:
            skipped.append(it)
            continue
        q = str(qty.get(full) or qty.get(cut) or qty.get(name) or 1)
        if name.lower() in mine:
            # review round 22: a second part whose cut name is one this call already added (Bumper Clips [FRT] / [RR]) is never
            # dropped: its own row keeps the bracket words (no brackets in a manual row name); same words -> the qty is added
            br = re.sub(r"[\[\]]", " ", full[len(cut):])
            alt = re.sub(r"\s+", " ", f"{name} {br}").strip()
            if alt.lower() != name.lower() and alt.lower() not in have:
                name = alt
            else:
                row = next(r for r in out if r[1].lower() == name.lower())
                try:
                    row[3] = str(int(float(row[3])) + int(float(q)))
                except ValueError:
                    row[3] = str(row[3])
                continue
        elif name.lower() in have:
            if copies is not None and name.lower() in own and it not in copies:
                copies.append(it)
            continue
        have.add(name.lower())
        mine.add(name.lower())
        out.append([v.split("@")[0], name, "", q, cmt.get(full) or cmt.get(cut) or cmt.get(name) or ""])
    return out, skipped


def _playbook_name(name):
    """Playbook 07 manual-row names (review round 15): "a manual row is named Quarter Liner LH/RH, never 'Quarter Panel Liner'"."""
    return re.sub(r"^Quarter Panel Liner(?: Rear)? (LH|RH)$", r"Quarter Liner \1", name)


def _name(label):
    """side_guard.label, but the "<code> [<GROUP>] " prefix only comes off when its first word has a digit (a code): a label with no
    code, "Windscreen [Tinted Glass] (123)", keeps its first word (review round 10)."""
    if re.match(r"^\S*\d\S* \[[^\]]*\] ", label or ""):
        return side_guard.label(label)
    return re.sub(r"\s*\([^)]*\)\s*$", "", label or "").strip()


def readback_lines(p, st):
    """-> (lines to print, parts still not ticked). A labour line Merimen takes off again cannot be done better by ticking again
    (N Front Pillar Outer RH while N Bodyside Section Front RH is ticked; N and R on the same label): it is reported, never a stop.
    "kept the N/R already ticked" = the other column of that label is ticked. -> cp = the parts (CP) that did not stick or are not on
    the page: the caller turns them into manual rows (manual_rows). A misc (CM) that did not stick or is not on the page is a printed
    line only (playbook 08: only misc lines Merimen lists, never added by hand), and the case goes on."""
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
    cp = [m for m in rest if m.startswith("CP ")]
    # owner 2026-12-06 ("all automated"): a part still off, or not on Select Parts at all, is no stop and no hand fix: the caller adds
    # it as a manual estimate row (manual_rows); misc and planned labour not on the page stay printed lines
    gone = st.get("gone") or []
    cp += [m for m in gone if m.startswith("CP ") and m not in cp]
    cm = [m for m in rest if m.startswith("CM ")] + [m for m in gone if m.startswith("CM ")]
    out = []
    if kept:
        out.append(f"{p} kept the N/R already ticked: {json.dumps(kept)}")
    if lab:
        out.append(f"{p} LABOUR NOT TICKED (Merimen took it off, check): {json.dumps(lab)}")
    if cm:
        out.append(f"{p} MISC NOT TICKED (Merimen does not keep / list it, left out): {json.dumps(cm)}")
    gl = [m for m in gone if not m.startswith(("CP ", "CM "))]
    if gl:
        out.append(f"{p} planned but not on the page: {json.dumps(gl)}")
    return out, cp
