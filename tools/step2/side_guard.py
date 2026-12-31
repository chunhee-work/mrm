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
    if re.search(r"(?i)plate.*holder", item) and not any(re.search(r"(?i)holder", n) for n, _, _ in ph):
        return "no number plate holder photo (the plate itself is a Misc line)"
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


def label(l):
    return re.sub(r"\s*\([^)]*\)\s*$", "", re.sub(r"^\S+ \[(?:[^\[\]]|\[[^\]]*\])*\] ", "", l)).strip()


def full_names(C):
    """catalogue rows -> {value: name}; a colour / side variant is listed "- as above -": it has the name of the first row with its code"""
    first = {}
    for _, l, *_ in C:
        if "- as above -" not in l: first.setdefault(l.split()[0], label(l))
    return {v: first.get(l.split()[0], label(l)) if "- as above -" in l else label(l) for v, l, *_ in C}


def guard(P, cat, names):
    """Take out of plan P every CP / N / R / CM / manual line with no photo behind it. cat = {"cat": [[v, label, _]]}.
    Returns [(kind, label, reason)]. No names (files missing) -> nothing is taken out."""
    if not names:
        return []
    ph = photos_of(names)
    if not ph:
        return []
    lab = {v: label(l) for v, l, *_ in (cat or {}).get("cat", [])}
    out = []
    keep = []
    for v in P.get("CP", []):
        r = why_not(lab.get(v, ""), "CP", ph) if v in lab else None
        if r and re.search(r"@7680[1-9]", v) and any(re.search(r"(?i)(boot ?lid|tailgate) (finisher|moulding|garnish)", n) for n, _, _ in ph):
            r = None   # Toyota 7680x "Number Plate Holder Rear" = the chrome strip over the plate (TBE8338 Camry 2027-01-01)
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
    return out


SENSOR = re.compile(r"^(Bumper (Front|Rear) Sensor|(Front|Rear) Bumper Sensor)$", re.I)


def sensor_pairs(P, cat):
    """Playbook 07 Sensors (owner 2026-11-30, NCH5773 had Bumper Rear Sensor qty 1, no comment): ONE side-less bumper sensor row
    for an axle = qty 2 + "Rear LH & Rear RH" / "Front LH & Front RH". Separate LH / RH sensor items are left alone."""
    full = full_names((cat or {}).get("cat", []))
    lab = [full[v] for v in P.get("CP", []) if v in full] + [m[1] for m in P.get("manual", []) if len(m) > 1]
    done = []
    for ax in ("Front", "Rear"):
        one = [x for x in lab if SENSOR.match(x) and ax.lower() in x.lower()]
        sided = [x for x in lab if re.search(r"sensor", x, re.I) and re.search(rf"\b{ax}\b", x, re.I) and side(x)]
        if len(one) == 1 and not sided:
            P.setdefault("qty", {})[one[0]] = 2
            P["cmt"] = dict(P.get("cmt") or {})
            if not str(P["cmt"].get(one[0], "")).strip():
                P["cmt"][one[0]] = f"{ax} LH & {ax} RH"
            done.append(one[0])
    return done


def motor_comments(P, cat):
    """A Door Regulator Motor whose bracket names two doors ("[LHF & RHR same]") always says which door (W3990A 2026-12-26: two rows, no
    comment). The side of the replaced doors goes in; applyall.mjs / setcmt.mjs take Front / Rear from each row's own bracket. Doors on
    both sides, or a comment already planned = left alone. A colour / side variant is listed as "- as above -": same code (CE5000)."""
    C = (cat or {}).get("cat", []); on = [l for v, l, *_ in C if v in P.get("CP", [])]
    code = {l.split()[0] for _, l, *_ in C if label(l) == "Door Regulator Motor"}
    if any(k.startswith("Door Regulator Motor") for k in P.get("cmt") or {}) or not any(
            l.split()[0] in code and re.search(r"\[[^\]]*\b(LH|RH)[FR]\b", l) for l in on):
        return []
    sd = {m.group(2) for l in on for m in [re.match(r"Door (Front|Rear) (LH|RH)$", label(l))] if m}
    if len(sd) != 1:
        return []
    P["cmt"] = dict(P.get("cmt") or {}); P["cmt"]["Door Regulator Motor"] = "Front " + sd.pop()
    return ["Door Regulator Motor"]


_NOT_PART = r"(?!\s+(Cover|Bolt|Bush|Pin|Bracket|Rod|Mounting|Cap|Clip))"
REAR_PAIR = (re.compile(r"(Boot Lid|Tailgate)( Upper| Lower)? Hinge\b" + _NOT_PART, re.I),
             re.compile(r"(Boot Lid|Tailgate) (Support Strut|Support|Strut)\b" + _NOT_PART, re.I))


def manual_places(P, cat):
    """A manual copy named "Door Front Hinge Upper RH" takes the catalogue's name "Door Front Hinge" with "Upper RH" as its comment, so that applyall.mjs
    finds the catalogue price of that place (WYP5152 test 2026-12-26: 25.20 instead of 152.30). Only when the catalogue part is ticked in this plan."""
    on = {label(l) for v, l, *_ in (cat or {}).get("cat", []) if v in P.get("CP", [])}; out = []
    for m in P.get("manual") or []:
        x = re.match(r"(Door (?:Front|Rear) Hinge) ((?:Upper|Lower) (?:LH|RH))$", " ".join(str(m[1]).split()))
        if not x or x.group(1) not in on or (len(m) > 4 and m[4] and m[4] != x.group(2)): continue
        out.append(m[1])
        for D in ("cmt", "qty"): (P.get(D) or {}).pop(m[1], None)
        m[1:] = [x.group(1), *m[2:4], x.group(2)]
    return out


def wheel_centre(P, cat, price):
    """playbook 07 "Suspension Crossmember -> Wheel Centre + Wheel Hub" (all 7 reviewed cases with both have it; the planner forgets it now and then):
    a hub AND a crossmember on one axle and no Wheel Centre there -> added beside the hub with the hub's side. price(name) -> "34.70" or ""."""
    names = {v: label(l) for v, l, *_ in (cat or {}).get("cat", [])}; cmt = P.get("cmt") or {}
    rows = [(v.split("@")[0], names[v], cmt.get(names[v]) or "") for v in P.get("CP", []) if v in names]
    rows += [(str(m[0]), " ".join(str(m[1]).split()), (m[4] if len(m) > 4 else "") or cmt.get(m[1]) or "") for m in P.get("manual") or []]
    out = []
    for ax in ("Front", "Rear"):
        on = lambda rx: [r for r in rows if re.search(rx, r[1], re.I) and re.search(rf"\b{ax}\b", r[1] + " " + r[2], re.I)]
        hub = on(r"\bwheel hub\b")
        if not hub or not on(r"suspension crossmember"): continue
        g, n, c = hub[0]; sd = re.findall(r"\b(LH|RH)\b", n + " " + c)
        if on(r"wheel cent(re|er)\b") or any(r[0] == g and re.search(r"wheel cent(re|er)\b", r[1], re.I) for r in rows) or not sd: continue
        place = c if c else f"{ax} {sd[0]}"
        v = next((v for v, l in names.items() if v.split("@")[0] == g and re.match(r"Wheel Cent(re|er)$", l)), None)
        if v and names[v] not in cmt:
            P["CP"].append(v); P.setdefault("cmt", {})[names[v]] = place; out.append(f"{names[v]} {place} from the catalogue"); continue
        rm = price("Wheel Centre")
        if not rm: out.append(f"Wheel Centre {place}: no price, add it by hand"); continue
        if not P.get("manual"): P["manual"] = []
        P["manual"].append([g, "Wheel Centre", rm, "1", place]); out.append(f"Wheel Centre {place} {rm}")
    return out


def row_comments(rows):
    """[[name without its bracket, comment], ...] taken from rows.mjs rows (field 7 = the comment), the same text cmtread.mjs reads on the
    same page (2026-12-22, one page load less). None = no rows, or rows in the old short form without comments: run cmtread.mjs then."""
    if not rows or any(len(x) < 7 for x in rows):
        return None
    return [[re.sub(r"\s*\[.*$", "", str(x[0])).strip(), str(x[6] or "")] for x in rows]


def rear_pairs(rows, cmts=None):
    """Playbook 07 (user 2026-10-29; b19 QCL288 Yaris: catalogue had ONE value "Tailgate Hinge LH", apply left qty 1, no comment): ONE
    Boot Lid / Tailgate Hinge row (or ONE Tailgate Support Strut row), even if its name says LH or RH -> qty 2 + "Rear LH & Rear RH".
    Separate LH + RH rows are left alone. rows = rows.mjs rows [name, qty, ...]; cmts = {row name: comment} (cmtread). Returns
    {key: {"qty": "2" or None, "cmt": text or None}} for the rows that need a change (empty = nothing to do)."""
    cmts = cmts or {}
    out = {}
    for rx in REAR_PAIR:
        hit = [x for x in rows if rx.search(re.sub(r"\s*\[.*$", "", str(x[0]))) and str(x[1]).strip() not in ("0", "")]
        if len(hit) != 1:
            continue
        k = re.sub(r"\s*\[.*$", "", str(hit[0][0])).strip()
        need_q = str(hit[0][1]).strip() == "1"   # only qty 1 -> 2 (a qty 3/4 row was set on purpose: leave it)
        old = str(cmts.get(k, "")).strip()
        need_c = not old   # playbook 07: never strip or overwrite a comment the user already put on a row
        note = None if not old or re.search(r"\bLH\b\s*&.*\bRH\b", old) else f"has comment '{old}' (not LH & RH): check by hand"
        if need_q or need_c or note:
            out[k] = {"qty": "2" if need_q else None, "cmt": "Rear LH & Rear RH" if need_c else None}
            if note: out[k]["note"] = note
    return out


def cp_labels(home, plate):
    """Labels of the CP values the case was ticked with: s2/apply_<P>.json (apply_plan's own list: suffix fixes, pair rule,
    guard() removals applied), else s2/final_plan_<P>.json; labels from s2/cat_<P>.json. For thatcham_extra's keep."""
    cp = None
    for f in (f"{home}/s2/apply_{plate}.json", f"{home}/s2/final_plan_{plate}.json"):
        try:
            cp = set(json.load(open(f)).get("CP") or [])
            break
        except (OSError, ValueError, AttributeError):
            continue
    try:
        cat = json.load(open(f"{home}/s2/cat_{plate}.json"))
        lab = [label(l) for v, l, *_ in cat.get("cat", []) if v in (cp or set())]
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
    names + Space extras). keep = labels of the plan's own CP (cat_<P>.json): a row the plan ticked is never deleted here.
    No names, or only view photos -> nothing (never delete blind; the same as guard())."""
    if not names or not photos_of(names):
        return []
    kept = {re.sub(r"\s*\[.*$", "", str(k)).strip().lower() for k in keep}
    kept_full = {re.sub(r"\s+", " ", str(k)).strip().lower() for k in keep}
    out = []
    for x in rows:
        nm = re.sub(r"\s*\[.*$", "", str(x[0])).strip()
        # Mac b19 2026-12-16 (JYX3217 Civic): N "Lamp Assembly Rear LH (tts)" pulls in the INNER boot-lid lamp "[At Bootlid]" -> no
        # Inner photo, out. Checked on the full row name (bracket kept): the plan's outer lamp has the same name without bracket.
        m = re.match(r"Lamp Assembly Rear (LH|RH)", nm)
        if m and re.search(r"\[(At )?Boot ?lid|\[Inner|Tailgate\]", str(x[0]), re.I) \
                and re.sub(r"\s+", " ", str(x[0])).strip().lower() not in kept_full and not any(
                re.search(rf"(Rear Lamp|Lamp Rear|Tail Lamp).*Inner.*{m.group(1)}|Inner.*(Rear Lamp|Tail Lamp).*{m.group(1)}", str(n), re.I)
                for n in names):
            out.append(str(x[0]).strip())
            continue
        if nm.lower() in kept:
            continue
        m = re.match(r"Door (Front|Rear) (LH|RH)$", nm)
        # the same door-photo test as guard() / why_not: a photo of that door position on that side keeps the row
        # ("Door Front Hinge LH", "Front Door LH" ...), so a door the plan kept on purpose is never deleted here
        if m and not any(door_pos(str(n)) == m.group(1).lower() and side(str(n)) in (m.group(2), None)
                         for n in names if not VIEW.search(str(n))):
            out.append(nm)
        # TBR2682 Axia 2026-12-26: N "Runningboard Panel LH" pulls in the plastic side skirt "[Accessories]" beside the metal sill -> out, no skirt photo
        m = re.match(r"Runningboard Panel (LH|RH) \[Accessories\]", str(x[0]))
        if m and any(str(y[0]).startswith(f"Runningboard Panel Outer {m.group(1)}") for y in rows) and not any(re.search(r"skirt|spoiler|accessor", str(n), re.I) for n in names):
            out.append(str(x[0]).strip())
        if re.match(r"Windscreen Front$|Front Windscreen$|Windscreen$", nm) and not any(
                re.search(r"windscreen", str(n), re.I) and not re.search(r"rear|washer|wiper", str(n), re.I) for n in names):
            out.append(nm)
    return out


THATCHAM_ROWS = ("Door Front LH", "Door Front RH", "Door Rear LH", "Door Rear RH", "Windscreen Front")


def thatcham_labour(names, plan_n=(), keep=()):
    """Owner 2026-12-06 ("all automated"): the N labour Thatcham ticks for a door / windscreen no photo asks for is unticked by the
    worker, not by a person. -> the names (THATCHAM_ROWS) whose N labour must not stay ticked: the same photo test as
    thatcham_extra; a label the plan's own N or CP has is never one of them. No names / only view photos -> nothing."""
    own = {re.sub(r"\s*\[.*$", "", str(k)).strip().lower() for k in list(plan_n) + list(keep)}
    return [n for n in thatcham_extra([[n] for n in THATCHAM_ROWS], names, keep) if n.lower() not in own]


def labour_to_untick(ticked_cl, names, plan_n=(), keep=()):
    """The ticked N labels (Select Parts CL) whose name without its [bracket] is a thatcham_labour name and not a plan N."""
    bad = {n.lower() for n in thatcham_labour(names, plan_n, keep)}
    pn = {str(n) for n in plan_n}
    return [l for l in ticked_cl or [] if l not in pn and re.sub(r"\s*\[.*$", "", str(l)).strip().lower() in bad]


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


# ---- the rows file state/rows_<P>_now.json (PR 260, item 3b): one rows read shared by finish.py, checkall.py and the full check ----
def parse_rows(fetch, tries=3, sleep=None):
    """rows.mjs output -> rows: cut at the first "[" (it sometimes prints noise first), `tries` reads; [] when none parsed."""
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
    return []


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
    the rows could not be read after the delete. The note avoids "could not be read" (web case-stop reads that as our side)."""
    if not gone:
        return []
    if not after:
        return list(gone) + ["(rows unreadable after the delete)"]
    return not_deleted(gone, after, before or None)
