"""Owner 2026-11-30 (NCH5773, playbook 07 "Same side as the photo"): every part, labour and misc line must come from a photo name on
the SAME side and the same end of the car. That case was a rear-LH hit and the estimate also had Bumper Clips [FRT], Rear Lamp
Panel RH, Lamp Assembly Rear RH, Quarter Panel RH N, Door Front LH N + its glass / weatherstrip R, Front + Centre Pillar RH R and
Number plate, front. apply_plan.py runs guard() on the plan before anything is ticked and prints each line it takes out.

Kept although no photo has its side: R on inner / structural panels at a hit end (rear hit: rear inner panels R on both sides;
front hit: playbook 07 front R list on both sides), R&R jobs (one headlamp replaced -> the other side's Headlamp R&R),
and the bumper / bonnet / boot pairs (sensors, brackets, hinges, struts: playbook 07 companions).
Never kept without their own photo: Door Front / Door Rear lines (a photo of THAT door, that side) and Front / Centre Pillar lines
(a photo of a door, pillar or runningboard on that side)."""
import hashlib
import json
import os
import re

SIDE = re.compile(r"\b(LH|RH)\b")
FRONT = re.compile(r"\b(front|frt|fender|headlamp|bonnet|radiator|grille)\b", re.I)
REAR = re.compile(r"\b(rear|rr|quarter|tailgate|boot|trunk|back)\b", re.I)
VIEW = re.compile(r"\b(view|odometer|road tax|interior|chassis no|engine no|chassis number|engine number|engine compartment|"
                  r"tyre (?:brand|size)|dashboard)\b", re.I)
DOOR = re.compile(r"\bdoor\b(?! back)(?! mirror)", re.I)
PILLAR = re.compile(r"\b(front|centre|center|a|b) pillar\b", re.I)
SIDE_WALL = re.compile(r"\b(door|pillar|runningboard|side skirt|rocker)\b", re.I)
STRUCT = re.compile(r"\b(inner|reinforcement|reinf|chassis member|closing|section|drain channel|extension|deformation|"
                    r"rear lamp panel|quarter panel|support|mask|retainer|end plate)\b", re.I)
# a big panel (and its set: lock, striker, hinge, strut, weatherstrip...) needs a photo of THAT panel
BIG = re.compile(r"\b(tailgate|boot lid|door back|trunk lid|bonnet|hood|roof panel|roof)\b", re.I)
BIG_SAME = {"boot lid": "tailgate", "door back": "tailgate", "trunk lid": "tailgate", "hood": "bonnet", "roof panel": "roof"}
PAIR = re.compile(r"\b(sensor|bracket|retainer|hinge|strut|support strut|clips?)\b", re.I)


def side(s):
    m = set(SIDE.findall(s or ""))
    return m.pop() if len(m) == 1 else None


def zone(s):
    f, r = bool(FRONT.search(s or "")), bool(REAR.search(s or ""))
    return "front" if f and not r else "rear" if r and not f else None


def door_pos(s):
    if not DOOR.search(s or ""):
        return None
    m = re.search(r"\b(front|rear)\b", s, re.I)
    return m.group(1).lower() if m else None


def _end(n, pz):
    """The END of the car a photo proves. A door or a front / centre pillar photo ("Door Front RH", "Front Pillar LH") names a
    position along the side, not the front end: it never lets a front / rear END line through on its own (playbook 07, WYN5733:
    side hit got front misc). A "Quarter Pillar RH" or "Door Back" photo IS a rear photo and keeps its zone. Review 2026-12-18."""
    return None if (DOOR.search(n or "") or PILLAR.search(n or "")) else pz  # DOOR leaves out "Door Back" and "Door Mirror"


def photos_of(names):
    """[(name, side, zone)] for the damage photos (views and ID shots left out)."""
    return [(n, side(n), zone(n)) for n in names if n and not VIEW.search(n)]


def why_not(item, kind, ph):
    """The reason `item` (a part / labour / misc / manual label, kind CP N R CM manual) has no photo behind it, or None."""
    s, z, dp = side(item), zone(item), door_pos(item)
    if dp:
        if not any(door_pos(n) == dp and (not s or not ps or ps == s) for n, ps, _ in ph):
            return f"no Door {dp.title()}{' ' + s if s else ''} photo"
        return None
    b = BIG.search(item)
    if b and kind != "R" and not re.search(r"R\s*&\s*R", item):   # R on a panel next to the hit stays (playbook 07); owner 2026-11-30 (NCH5773: Tailgate RM502.70 + N with no Tailgate photo -> "wrong need to delete")
        w = BIG_SAME.get(b.group(1).lower(), b.group(1).lower())
        if not any((m := BIG.search(n)) and BIG_SAME.get(m.group(1).lower(), m.group(1).lower()) == w for n, _, _ in ph):
            return f"no {b.group(1)} photo"
    if PILLAR.search(item):
        if not any(SIDE_WALL.search(n) and (not s or ps == s) for n, ps, _ in ph):
            return f"no door / pillar photo on {s or 'that'} side"
        return None
    if z and not any(_end(n, pz) == z for n, _, pz in ph):
        return f"no {z} photo (the hit is not at the {z})"
    if not s:
        return None
    if any(ps == s and (not z or not pz or pz == z) for _, ps, pz in ph):
        return None
    hit_end = z and any(_end(n, pz) == z for n, _, pz in ph)
    if kind == "R" and hit_end and (z == "front" or STRUCT.search(item)):
        return None   # rear hit: rear inner panels R on both sides; front hit: front R list on both sides (playbook 07)
    if kind == "N" and re.search(r"R\s*&\s*R", item):
        return None
    if hit_end and PAIR.search(item) and re.search(r"bumper|bonnet|boot|tailgate|trunk", item, re.I):
        return None   # bumper sensors / brackets, bonnet / boot hinges, tailgate struts: both sides (playbook 07 companions)
    return f"no {s} photo{' at the ' + z if z else ''}"


def names_for(batch, plate, home):
    """The final photo names (report/final_<P>.json, else photoplan.json) + the Space extras."""
    got = []
    try:
        got = [d.get("name", "") for d in json.load(open(os.path.join(batch, "report", f"final_{plate}.json")))]
    except (OSError, ValueError):
        try:
            got = [x[2] for x in json.load(open(os.path.join(home, "photoplan.json")))[plate]]
        except (OSError, ValueError, KeyError, IndexError):
            return None
    try:
        got += list(json.load(open(os.path.join(batch, "report", f"extras_{plate}.json"))))
    except (OSError, ValueError):
        pass
    return got


# A label on Select Parts reads `CODE [bracket] Name (part number)`; the code has a digit, "Windscreen [Tinted Glass]" has none in front
LABEL = re.compile(r"^(\S*\d\S*) \[((?:[^\[\]]|\[[^\]]*\])*)\] (.*)$")
ABOVE = re.compile(r"^-\s*as above\s*-$", re.I)


def label(l):
    """The part's name in ONE label, without its code, its [bracket] in front and its part number. Of a whole catalogue: part_names()."""
    m = LABEL.match(l)
    return re.sub(r"\s*\([^()]*\)\s*$", "", m[3] if m else l).strip()


def part_names(cat):
    """{catalogue value: the part's name as its row on the estimate shows it}: "Name [bracket]", and only "Name" for [All] and for a bracket with
    nothing but years ("[ [-06/10]]"). "- as above -" is another variant of the item with the same code, wherever that stands in the list; a value
    whose item is not in the list is left out. cat = {"cat": [[value, label, ...]]}. Review 2026-12-23, read off 217 submitted estimates: until then
    the bracket in front was cut off, so a planned "Door Regulator Motor [LHF & RHR same]" was not known as the row of that name."""
    got, first = [], {}
    for r in (cat or {}).get("cat") or []:
        if len(r) < 2:
            continue
        v, l = str(r[0]), " ".join(str(r[1] if r[1] is not None else "").split())
        m = LABEL.match(l)
        code, br, name = (m[1], m[2], m[3]) if m else ("", "", l)
        if "@" not in v or v.partition("@")[2].strip():   # a part without a number has none at the end of its label
            name = re.sub(r"\s*\([^()]*\)\s*$", "", name)
        name = "" if ABOVE.match(name.strip()) else name.strip()
        if name and code:
            first.setdefault((v.partition("@")[0], code), name)
            first.setdefault(code, name)
        got.append((v, code, re.sub(r"\s*\[[^\]]*\]", "", br).strip(), name))
    out = {}
    for v, code, br, name in got:
        name = name or first.get((v.partition("@")[0], code)) or first.get(code)
        if name:
            out[v] = name if br.lower() in ("", "all") else f"{name} [{br}]"
    return out


def _judged(full):
    """A catalogue part as guard() looks at it: without its [bracket], which mostly names a place on the car that says nothing about the hit ("Lamp
    Assembly Rear RH [Inner - at Tailgate]", "Door Lock Cylinder RH [Frt. Door]"). Only a bumper part whose name does not say which bumper takes
    the end from there: owner 2026-11-30, "Bumper Clips [FRT]" on a rear hit."""
    name = base_name(full)
    end = zone(full.partition("[")[2]) if re.search(r"\bbumper\b", name, re.I) and not zone(name) else None
    return f"{name} {end}" if end else name


def guard(P, cat, names):
    """Take out of plan P every CP / N / R / CM / manual line with no photo behind it, and the quantity and comment of a part that goes (else
    the case says "NOT SET" for a part left out on purpose; review 2026-12-23). cat = {"cat": [[v, label, _]]}.
    Returns [(kind, label, reason)]. No names (files missing) -> nothing is taken out."""
    if not names:
        return []
    ph = photos_of(names)
    if not ph:
        return []
    lab = part_names(cat)
    out = []
    keep = []
    for v in P.get("CP", []):
        r = why_not(_judged(lab[v]), "CP", ph) if v in lab else None
        (out.append(("part", lab[v], r)) if r else keep.append(v))
    P["CP"] = keep
    for k, kind in (("N", "N"), ("R", "R"), ("CM", "misc")):
        keep = []
        for x in P.get(k, []):
            r = why_not(x, k, ph)
            (out.append((kind, x, r)) if r else keep.append(x))
        P[k] = keep
    keep = []
    for m in P.get("manual", []):
        r = why_not(m[1], "manual", ph) if len(m) > 1 else None
        (out.append(("manual", m[1], r)) if r else keep.append(m))
    if "manual" in P:
        P["manual"] = keep
    name = lambda n: base_name(re.sub(r"#\d+$", "", str(n))).lower()  # noqa: E731
    gone = {name(l) for kind, l, _ in out if kind in ("part", "manual")} - {name(lab[v]) for v in P["CP"] if v in lab} - {name(m[1]) for m in keep if len(m) > 1}
    for f in ("qty", "cmt"):
        if gone and P.get(f):
            P[f] = {k: v for k, v in P[f].items() if name(k) not in gone}
    return out


SENSOR = re.compile(r"^(Bumper (Front|Rear) Sensor|(Front|Rear) Bumper Sensor)$", re.I)


def sensor_pairs(P, cat):
    """Playbook 07 Sensors (owner 2026-11-30, NCH5773 had Bumper Rear Sensor qty 1, no comment): ONE side-less bumper sensor row
    for an axle = qty 2 + "Rear LH & Rear RH" / "Front LH & Front RH". Separate LH / RH sensor items are left alone (also "Bumper Rear Sensor
    [RH]"; "[LH/RH]" is the item for both sides), and so is a planned quantity of 3 or 4 (playbook 10, Jazz: the number of damaged sensors,
    their positions in the comment; review 2026-12-22)."""
    man = [m for m in P.get("manual") or [] if len(m) > 1]
    lab = [(base_name(x), side(x)) for x in [n for v, n in part_names(cat).items() if v in (P.get("CP") or [])] + [m[1] for m in man]]
    done = []
    for ax in ("Front", "Rear"):
        here = [(x, s) for x, s in lab if re.search(r"sensor", x, re.I) and re.search(rf"\b{ax}\b", x, re.I)]
        one, sided = [x for x, s in here if SENSOR.match(x) and not s], [x for x, s in here if s]
        if len(one) != 1 or sided:
            continue
        P["qty"], P["cmt"] = dict(P.get("qty") or {}), dict(P.get("cmt") or {})
        planned = [q for k, q in P["qty"].items() if re.sub(r"#\d+$", "", str(k)) == one[0]] + [m[3] for m in man if m[1] == one[0] and len(m) > 3]
        if any(str(q if q is not None else "").strip() not in ("", "1", "2") for q in planned):
            continue
        P["qty"][one[0]] = 2
        if not str(P["cmt"].get(one[0], "")).strip():
            P["cmt"][one[0]] = f"{ax} LH & {ax} RH"
        done.append(one[0])
    return done


_NOT_PART = r"(?!\s+(Cover|Bolt|Bush|Pin|Bracket|Rod|Mounting|Cap|Clip))"
REAR_PAIR = (re.compile(r"(Boot Lid|Tailgate)( Upper| Lower)? Hinge\b" + _NOT_PART, re.I),
             re.compile(r"(Boot Lid|Tailgate) (Support Strut|Support|Strut)\b" + _NOT_PART, re.I))


def base_name(n):
    """A row's or a plan's part name as the rules compare it: without its [bracket], single spaces (rows.mjs writes single spaces, a
    plan may not)."""
    return " ".join(re.sub(r"\s*\[.*$", "", str(n)).split())


def row_comments(rows):
    """[[name without its bracket, comment], ...] taken from rows.mjs rows (field 7 = the comment), the same text cmtread.mjs reads on the
    same page (2026-12-22, one page load less). None = no rows, or rows in the old short form without comments: run cmtread.mjs then."""
    if not rows or any(len(x) < 7 for x in rows):
        return None
    return [[base_name(x[0]), str(x[6] or "")] for x in rows]


def rear_pairs(rows, cmts=None):
    """Playbook 07 (user 2026-10-29; b19 QCL288 Yaris: catalogue had ONE value "Tailgate Hinge LH", apply left qty 1, no comment): ONE
    Boot Lid / Tailgate Hinge row (or ONE Tailgate Support Strut row), even if its name says LH or RH -> qty 2 + "Rear LH & Rear RH".
    Separate LH + RH rows are left alone. rows = rows.mjs rows [name, qty, ..., comment]; cmts = {name: comment}, for rows read without theirs. Returns
    {key: {"qty": "2" or None, "cmt": text or None}} for the rows that need a change (empty = nothing to do)."""
    cmts = cmts or {}
    out = {}
    for rx in REAR_PAIR:
        hit = [x for x in rows if rx.search(re.sub(r"\s*\[.*$", "", str(x[0]))) and str(x[1]).strip() not in ("0", "")]
        if len(hit) != 1:
            continue
        k = base_name(hit[0][0])
        need_q = str(hit[0][1]).strip() == "1"   # only qty 1 -> 2 (a qty 3/4 row was set on purpose: leave it)
        old = str(hit[0][6] or "" if len(hit[0]) > 6 else cmts.get(k, "")).strip()   # the row's own, not that of another row of its name
        need_c = not old   # playbook 07: never strip or overwrite a comment the user already put on a row
        note = None if not old or re.search(r"\bLH\b\s*&.*\bRH\b", old) else f"it says '{old}', not LH & RH: kept"
        if need_q or need_c or note:
            out[k] = {"qty": "2" if need_q else None, "cmt": "Rear LH & Rear RH" if need_c else None}
            if note: out[k]["note"] = note
    return out


def cp_labels(home, plate):
    """The parts the case was ticked with, by the names their rows have (part_names, the [bracket] included): s2/apply_<P>.json (apply_plan's own
    list: suffix fixes, pair rule, guard() removals applied), else s2/final_plan_<P>.json; then the plan's manual rows. For the keep of
    thatcham_extra() and plan_deletes()."""
    cp = None
    for f in (f"{home}/s2/apply_{plate}.json", f"{home}/s2/final_plan_{plate}.json"):
        try:
            cp = set(json.load(open(f)).get("CP") or [])
            break
        except (OSError, ValueError, AttributeError):
            continue
    try:
        lab = [n for v, n in part_names(json.load(open(f"{home}/s2/cat_{plate}.json"))).items() if v in (cp or set())]
    except (OSError, ValueError):
        lab = []
    try:   # the plan's own manual rows (a manual "Windscreen Front" is planned too)
        lab += [m[1] for m in json.load(open(f"{home}/s2/final_plan_{plate}.json")).get("manual") or [] if len(m) > 1]
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    try:   # review round 11: a planned part the worker turned into a manual row (apply_plan auto_manual / prev_auto) is planned too
        am = json.load(open(f"{home}/s2/automan_{plate}.json"))
        # review round 12: only the file of THIS plan (its bytes' hash, as apply_plan.one() wrote it): an old file of an earlier
        # plan of the plate would keep a Thatcham row from the delete with no word
        with open(f"{home}/s2/final_plan_{plate}.json", "rb") as f:
            now = hashlib.sha1(f.read()).hexdigest()[:16]
        if am.get("file") == now:
            lab += [m[1] for m in am.get("manual") or [] if len(m) > 1]
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return lab


def thatcham_extra(rows, names, keep=()):
    """Part rows Thatcham adds by itself that no photo asks for (playbook 07 "Thatcham"): Door Front/Rear LH/RH (from Quarter Panel
    Outer) and Windscreen Front (from N Front Pillar Outer, DCD4004 / WYP5152). rows = rows.mjs rows; names = names_for() (photo
    names + Space extras). keep = the plan's own parts (cp_labels): a row the plan ticked is never deleted here.
    No names, or only view photos -> nothing (never delete blind; the same as guard())."""
    if not names or not photos_of(names):
        return []
    kept = {base_name(k).lower() for k in keep}
    kept_full = {re.sub(r"\s+", " ", str(k)).strip().lower() for k in keep}
    out = []
    for x in rows:
        full = " ".join(str(x[4] if len(x) > 4 and x[4] else x[0]).split())   # field 0 is cut at 45 characters, a bracket ends behind that
        nm, br = base_name(full), full.partition("[")[2]
        # Mac b19 2026-12-16 (JYX3217 Civic): N "Lamp Assembly Rear LH (tts)" pulls in the INNER boot-lid lamp "[At Bootlid]" -> no
        # Inner photo, out. Checked on the full row name (bracket kept): the plan's outer lamp has the same name with another bracket or none
        # ("[outer]", "[Outer - at Quarter panel]"); the inner one reads "[inner]", "[At Bootlid]", "[at Tailgate,Inner]"...
        m = re.match(r"Lamp Assembly Rear (LH|RH)", nm)
        if m and re.search(r"inner|boot ?lid|tailgate", br, re.I) and not re.search(r"outer|quarter", br, re.I) \
                and full.lower() not in kept_full and not any(
                re.search(rf"(Rear Lamp|Lamp Rear|Tail Lamp).*Inner.*{m.group(1)}|Inner.*(Rear Lamp|Tail Lamp).*{m.group(1)}", str(n), re.I)
                for n in names):
            out.append(full)
            continue
        if nm.lower() in kept:
            continue
        m = re.match(r"Door (Front|Rear) (LH|RH)$", nm)
        # the same door-photo test as guard() / why_not: a photo of that door position on that side keeps the row
        # ("Door Front Hinge LH", "Front Door LH" ...), so a door the plan kept on purpose is never deleted here
        if m and not any(door_pos(str(n)) == m.group(1).lower() and side(str(n)) in (m.group(2), None)
                         for n in names if not VIEW.search(str(n))):
            out.append(nm)
        if re.match(r"Windscreen Front$|Front Windscreen$|Windscreen$", nm) and not any(
                re.search(r"windscreen", str(n), re.I) and not re.search(r"rear|washer|wiper", str(n), re.I) for n in names):
            out.append(nm)
    return out


THATCHAM_ROWS = ("Door Front LH", "Door Front RH", "Door Rear LH", "Door Rear RH", "Windscreen Front")


def thatcham_labour(names, plan_n=(), keep=()):
    """Owner 2026-12-06 ("all automated"): the N labour Thatcham ticks for a door / windscreen no photo asks for is unticked by the
    worker, not by a person. -> the names (THATCHAM_ROWS) whose N labour must not stay ticked: the same photo test as
    thatcham_extra; a label the plan's own N or CP has is never one of them. No names / only view photos -> nothing."""
    own = {base_name(k).lower() for k in list(plan_n) + list(keep)}
    return [n for n in thatcham_extra([[n] for n in THATCHAM_ROWS], names, keep) if n.lower() not in own]


def labour_to_untick(ticked_cl, names, plan_n=(), keep=()):
    """The ticked N labels (Select Parts CL) whose name without its [bracket] is a thatcham_labour name and not a plan N."""
    bad = {n.lower() for n in thatcham_labour(names, plan_n, keep)}
    pn = {str(n) for n in plan_n}
    return [l for l in ticked_cl or [] if l not in pn and base_name(l).lower() in bad]


def not_deleted(gone, rows, before=None):
    """The wanted deletes still on the page after delrow.mjs, matched the way delrow matches: a wanted name with an exact row
    (field 0, or field 4 = the full name) in `before` (the rows delrow saw) is checked by exact name only; otherwise by the row
    name without its [bracket]. before=None -> the rows after the delete decide."""
    # field 0 is cut at 45 characters by rows.mjs; field 4 (when there) is the full name
    names = lambda x: {str(x[0]), str(x[4]) if len(x) > 4 and x[4] else str(x[0])}
    key = lambda n: re.sub(r"\s*\[.*$", "", n).strip()
    ref = rows if before is None else before
    exact = {g for g in gone if any(n == g for x in ref for n in names(x))}
    return [g for g in gone if any((n == g) if g in exact else (key(n) == g) for x in rows for n in names(x))]


# ---- a delete that had a row of exactly its name is done once (review 2026-12-22) ----
# delrow.mjs and applyall.mjs take the exact row first ("Door Regulator Motor", the manual copy) and only without one the row that has
# the name before its [bracket]. The next look at the page finds no exact row any more, so the same delete then took the bracketed twin
# ("Door Regulator Motor [LHF & RHR same]"), a part the plan wants. The names deleted that way are kept per plan, for every later run.
def plan_id(path):
    """The plan file's bytes, short: what a record belongs to ('' when it cannot be read: no record then)."""
    try:
        return hashlib.sha1(open(path, "rb").read()).hexdigest()[:16]
    except OSError:
        return ""


def exact_deletes(deletes, rows):
    """The wanted deletes with a row of exactly that name (field 0, or field 4 = the full name)."""
    names = {str(n) for x in rows for n in (x[0], x[4] if len(x) > 4 and x[4] else x[0])}
    return [d for d in deletes if str(d) in names]


def done_deletes(home, plate, pid):
    """Names this plan already deleted by their exact row (state/deleted_<P>.json)."""
    try:
        d = json.load(open(f"{home}/state/deleted_{plate}.json"))
        return set(d["names"]) if pid and d.get("plan") == pid else set()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return set()


def note_exact_deletes(home, plate, pid, names):
    """Written before the delete runs: while the exact row is still there it is deleted all the same (plan_deletes)."""
    names = {str(n) for n in names}
    if not pid or not names:
        return
    f = f"{home}/state/deleted_{plate}.json"
    tmp = f"{f}.{os.getpid()}.tmp"
    with open(tmp, "w") as o:
        json.dump({"plan": pid, "names": sorted(names | done_deletes(home, plate, pid))}, o)
    os.replace(tmp, f)


def deleted_exactly(deletes, out):
    """The wanted deletes delrow.mjs did by a row of exactly that name (its line `deleted rows ["2:<full name>", ...]`): known this way
    also when the rows could not be read before the delete."""
    last = next((l for l in reversed((out or "").splitlines()) if l.startswith("deleted rows")), "")
    try:
        got = {str(x).partition(":")[2] for x in json.loads(last[len("deleted rows"):])}
    except (ValueError, TypeError):
        return []
    return [d for d in deletes if " ".join(str(d).split()) in got]


def kept_twins(deletes, keep):
    """The wanted deletes that are also the name before the [bracket] of a part the plan wants (keep = cp_labels): only a row of exactly
    that name may go."""
    twins = {base_name(k).lower() for k in keep if "[" in str(k)}
    return {d for d in deletes if base_name(d).lower() in twins}


def plan_deletes(deletes, rows, done=(), keep=()):
    """The plan's deletes still to do on these rows, as names for delrow.mjs. A row of exactly that name goes. Without one the rows that
    have the name before their [bracket] go (their full names are returned), but not for a name in `done`, and never a part the plan
    wants (keep; review 2026-12-22: a plan made again for changed photo names has no `done`, and its delete took such a part).
    No rows read: delrow.mjs looks at the page itself, so only names that cannot hit such a part."""
    if not rows:
        return [d for d in deletes if d not in done and d not in kept_twins(deletes, keep)]
    exact, kept = set(exact_deletes(deletes, rows)), {" ".join(str(k).split()).lower() for k in keep}
    full = [" ".join(str(x[4] if len(x) > 4 and x[4] else x[0]).split()) for x in rows]
    out = []
    for d in deletes:
        out += [d] if d in exact else [] if d in done else [f for f in full if base_name(f) == base_name(d) and f.lower() not in kept]
    return list(dict.fromkeys(out))


def until(go, mark, tries=2):
    """What a script prints that only sets what it is told (quantities, comments, empty conditions: a second run adds nothing). Started once
    more when it broke on the way, by a page that did not load or a closed tab (no result line: `mark`), or when what it read back does not
    show what it was told: a lost Save (`mark` = a function of what it printed; review 2026-12-22, 2026-12-23)."""
    done = mark if callable(mark) else lambda o: re.search(mark, o, re.M)
    for _ in range(tries):
        o = go() or ""
        if done(o):
            break
    return o


# ---- the rows file state/rows_<P>_now.json (PR 260, item 3b): one rows read shared by finish.py, checkall.py and the full check ----
def read_rows(fetch, tries=3, sleep=None):
    """rows.mjs output -> rows: cut at the first "[" (it sometimes prints noise first), `tries` reads. [] = the page was read and shows no row,
    None = it could not be read."""
    import time
    for _ in range(tries):
        o = (fetch() or "").strip()
        try:
            # r30: a Node warning with a "[" may come first: try the last line that starts with "[", then the old cut
            ln = [l for l in o.splitlines() if l.lstrip().startswith("[")]
            for cand in list(reversed(ln)) + ([o[o.index("["):]] if "[" in o else []):
                try:
                    r = json.loads(cand)
                except ValueError:
                    continue
                if isinstance(r, list):
                    return r
        except ValueError:
            pass
        (sleep or time.sleep)(5)
    return None


def parse_rows(fetch, tries=3, sleep=None):
    """read_rows() for a caller to whom an estimate without a row and one that cannot be read are the same: []."""
    return read_rows(fetch, tries, sleep) or []


def load_rows(path):
    """The rows file, or None when it is missing, empty or unreadable: never "no rows"."""
    try:
        r = json.load(open(path))
    except (OSError, ValueError):
        return None
    return r if isinstance(r, list) and r else None


def save_rows(path, rows):
    """Write the rows; a failed read (no rows) is never written: the file is removed, so the next reader reads the page."""
    if rows:   # atomic (2026-12-11): finish.py's three checks read these files while checkall may rewrite one
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            f.write(json.dumps(rows))
        os.replace(tmp, path)
    elif os.path.exists(path):
        os.remove(path)


def delete_left(gone, after, before):
    """The NOT DELETED list after delrow.mjs: wanted deletes still on the page (not_deleted); every wanted delete plus a note when
    the rows could not be read after the delete."""
    if not gone:
        return []
    if not after:
        return list(gone) + ["(rows unreadable after the delete)"]
    return not_deleted(gone, after, before or None)
