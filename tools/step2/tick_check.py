"""Select Parts read-back after tickall.mjs (2026-12-06, WYP5152 live test). selcheck.mjs gives {sel, miss, gone, n}; apply_plan.py ticks
once more what did not stick, reads again and calls readback_lines()."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import side_guard  # noqa: E402


def _labels(cat):
    return {str(r[0]): str(r[1]) for r in (cat or {}).get("cat") or [] if len(r) > 1}


def _row_name(label):
    """A catalogue label -> its name, the same without the bracket, and the name its manual row gets ("" when there is no label)."""
    full = re.sub(r"\s+", " ", _name(label or "")).strip()
    cut = re.sub(r"\s*\[.*$", "", full).strip()
    return full, cut, _playbook_name(cut)


def full_names(cat):
    """{catalogue value: its full name, the [bracket] included, as the estimate row shows it}; a value without a name is left out."""
    got = {v: _row_name(l)[0] for v, l in _labels(cat).items()}
    return {v: n for v, n in got.items() if n}


def names(items, cat):
    """"CP <value>" items as the names a person reads; an item the catalogue file does not name stays its code."""
    lab = _labels(cat)
    return [_row_name(lab.get(i.partition(" ")[2]))[2] or i for i in items]


def manual_rows(items, cat, plan, copies=None, dups=None):
    """Owner 2026-12-06 ("all automated", playbook 07 "a catalogue miss becomes a MANUAL row, never a drop"): a planned part (CP)
    that does not stay ticked, or is not on Select Parts at all, is added as a manual estimate row instead of a hand fix.
    items = "CP <value>"; cat = cat_<P>.json {"cat": [[value, label, ...]]}, labels like "LT0095 [All] Quarter Panel Liner Rear LH
    (6563858040)". The row name is the catalogue name without the code / group prefix, the part number and any bracket
    (side_guard.label when the first word is a code, then the bracket cut): "Quarter Panel Liner Rear LH"; the group is the part's own catalogue group.
    -> (rows, skipped): rows = [group, name, "", qty, comment] (price "" = set by manual_prices, as every manual row); a name the
    plan already has as a manual row is left out (it is on the estimate already); a part whose cut name is already an
    auto row of this run goes to `dups` (when given): a note, never merged, never a silent drop (review rounds 22-23); skipped = the items with no catalogue label
    (cat_<P>.json missing or without that value): the caller prints them, never a silent drop.
    copies (a list, filled when given): the items whose name the PLAN itself has as a manual row (playbook 07 "Same catalogue item
    needed twice": the catalogue row + a manual copy). Only the copy is on the estimate then, one of the two planned rows: the
    caller prints them (review round 12), and they are not auto rows (a re-apply ticks the catalogue row again)."""
    lab = _labels(cat)
    have = {_playbook_name(str(m[1])).lower() for m in plan.get("manual") or [] if len(m) > 1}
    auto = {_playbook_name(str(m[1])).lower() for m in ((plan.get("_auto") or {}).get("manual") or []) if len(m) > 1}
    own = have - auto   # the plan's own manual rows, before this call adds any (review round 13)
    qty, cmt = plan.get("qty") or {}, plan.get("cmt") or {}
    out, skipped = [], []
    taken = set(auto)   # the auto rows' names so far in this run (review round 23)
    for it in items:
        k, _, v = it.partition(" ")
        if k != "CP":
            continue
        full, cut, name = _row_name(lab.get(v))
        if not name:
            skipped.append(it)
            continue
        if name.lower() in taken:
            # review round 23: a part whose cut name is already an auto row (of this call, an earlier call of this run, or the
            # earlier run kept by prev_auto) is never merged into it (plan qty keys and the price list's fixed qty would overwrite
            # an added qty) and never dropped silently: it goes to `dups`, printed as a note, and is no auto row (a re-apply
            # ticks it again)
            if dups is not None and it not in dups:
                dups.append(it)
            continue
        if name.lower() in have:
            if copies is not None and name.lower() in own and it not in copies:
                copies.append(it)
            continue
        have.add(name.lower())
        taken.add(name.lower())
        out.append([v.split("@")[0], name, "", str(qty.get(full) or qty.get(cut) or qty.get(name) or 1), cmt.get(full) or cmt.get(cut) or cmt.get(name) or ""])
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
