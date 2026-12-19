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


# ---- plan #246 part E: door hinge comments set by code from the row's own bracket (HINGE_CMT_RULE, default on) ----------------------
# Round 3 of the DCD4004 speed test: rows.mjs cut names at 45 characters and setcmt.mjs keys by the first text of the cell, so the keys
# door_hinge_cmts() gave ("Door Rear Hinge [RH Upper,LH Lower]") matched no row and nothing was written, without a word.
# hinge_rule() keys by the FULL row text (rows.mjs field 4; finish.py sends it to setcmt.mjs with a "=" prefix = full-text key), takes the comment from the bracket entry for the
# door's side, keeps what a person typed (recorded in <batch>/manual_prices_<P>.json "hinge"), and says when it cannot decide.
def rule_on(env=None):
    import os
    return (env if env is not None else os.environ).get("HINGE_CMT_RULE", "on").strip().lower() not in ("off", "0", "no")


def _norm(t):
    return re.sub(r"\s+", " ", str(t or "")).strip()


def _base(t):
    return _norm(re.sub(r"\s*\[.*$", "", _norm(t)))


def _door_support(base):
    return bool(re.search(r"\bDoor\b", base, re.I)) and not HINGE.search(base) and not re.search(r"\bDoor (Back|Mirror)\b", base, re.I)


def bracket_entries(full):
    """`Door Rear Hinge [RH Upper,LH Lower]` -> [("RH", "Upper"), ("LH", "Lower")]; None when an entry is not side + Upper/Lower."""
    m = re.search(r"\[([^\]]*)\]", full or "")
    if not m:
        return None
    out = []
    for part in m.group(1).split(","):
        s = re.findall(r"\b(LH|RH)\b", part)
        p = re.findall(r"\b(Upper|Upr|Lower|Lwr)\b\.?", part, re.I)
        if len(s) == 1 and any(x.lower().startswith("up") for x in p) and any(x.lower().startswith(("lo", "lw")) for x in p):
            return None   # review r26: "[LH Upper & Lower]" is one part for both hinges of that side: the count rule decides
        if len(s) != 1 or len(p) != 1:
            return _paired_entries(m.group(1))
        out.append((s[0], "Upper" if p[0].lower().startswith("up") else "Lower"))
    return out or None


def _paired_entries(text):
    """Perodua's cut catalogue text (WUH1984 2026-12-11, Myvi 68770B1020): `[LH Lower RH Upper,LH Lower,RH]` = ONE part for the LH lower
    and the RH upper hinge. Every "side position" (or "position side") pair in the bracket, once each; None when no pair is found or a side
    gets two different positions (then the count rule decides, as before)."""
    pos = lambda t: "Upper" if t.lower().startswith("up") else "Lower"
    pairs = [(sd, pos(ps)) for sd, ps in re.findall(r"\b(LH|RH)\s+(Upper|Upr|Lower|Lwr)\b", text, re.I)]
    if not pairs:   # one reading order only: in "LH Lower RH Upper" the words "Lower RH" are not a pair
        pairs = [(sd, pos(ps)) for ps, sd in re.findall(r"\b(Upper|Upr|Lower|Lwr)\.?\s+(LH|RH)\b", text, re.I)]
    out = []
    for e in pairs:
        if e not in out:
            out.append(e)
    if not out or len({sd for sd, _ in out}) != len(out):
        return None
    return out


def _door_side(base, supports):
    own = _sides(base)
    if len(own) == 1:
        return own[0], own
    end = _end(base)
    sides = sorted({s for b in supports if end is None or _end(b) == end for s in _sides(b)})
    return (sides[0] if len(sides) == 1 else None), sides


def hinge_rule(rows, record=None):
    """rows: rows.mjs rows (field 4 = full text, field 6 = the row's comment). record: {"catalogue|<full>|": {"written": [...]}}.
    -> (fix {setcmt key: comment}, stops [sentence], lines [printed], record)."""
    record = dict(record or {})
    # review r25: a qty-0 row (left in, not deleted) is not part of the estimate, as for checkall and side_guard: it is neither
    # counted in the group nor given a comment. Its place still counts for setcmt's "#n" (setcmt numbers every row of that text).
    full = [(_norm(r[4]) if len(r) > 4 and r[4] else _norm(r[0]), (_norm(r[6]) if len(r) > 6 and r[6] is not None else None),
             str(r[1]).strip() not in ("0", "") if len(r) > 1 else True)
            for r in rows if r and _norm(r[0])]
    supports = [_base(f) for f, _, live in full if live and _door_support(_base(f))]
    groups, pos, total = {}, {}, {}
    for f, c, live in full:
        b = _base(f)
        if HINGE.search(b) and not re.search(r"Upper|Lower|Upr|Lwr", b, re.I):
            total[f] = total.get(f, 0) + 1
            if live:
                groups.setdefault(f, []).append(c)
                pos.setdefault(f, []).append(total[f])
    fix, stops, lines = {}, [], []
    for f, cmts in groups.items():
        b, n = _base(f), len(cmts)
        side, sides = _door_side(b, supports)
        ent = bracket_entries(f)
        want = None
        if n == 1 and side and ent and [p for s, p in ent if s == side].__len__() == 1:
            want = [next(f"{p} {side}" for s, p in ent if s == side)]
        else:
            if ent is None or n > 1 or (side and len([1 for s, _ in ent if s == side]) != 1):
                lines.append(f"HINGE CMT count rule for {f} ({n} row{'s' if n > 1 else ''})")
            if n == 1 and side:
                want = [f"Upper {side} & Lower {side}"]
            elif n == 2 and side:
                want = [f"Upper {side}", f"Lower {side}"]
            elif n == 2 and len(sides) == 2:
                want = ["Upper LH & Lower LH", "Upper RH & Lower RH"]
        typed = [c for c in cmts if c and re.search(r"Upper|Lower", c, re.I) and re.search(r"\b(LH|RH)\b", c)]
        if want is None and len(typed) == n:
            # review r5: the stop asks the person to write the comment; once every row of the group has one, that is the answer
            # (before, the same stop came back on every 完成 and the case could never reach Ready)
            lines.append(f"HINGE CMT kept, typed in Merimen: {f} {sorted(typed)}")
            continue
        if want is None:
            lines.append(f"HINGE SIDE UNKNOWN {f}")
            stops.append(f"door hinge side unclear: {f}. Write Upper/Lower and the side in its comment in Merimen, then press 完成 again")
            continue
        k = f"catalogue|{f}|"
        have = sorted(c for c in cmts if c)
        rec = record.get(k)
        # review r24: fewer comments than rows is a half-written group, not the person's answer: write it again
        if rec is not None and have and len(have) == n and have != sorted(rec.get("written") or []):
            lines.append(f"HINGE CMT kept, typed in Merimen: {f} {have}")
            continue
        if rec is None and have and len(have) == n:
            dup = n == 2 and len(set(have)) == 1 and len(have) == 2 and re.search(r"Upper|Lower", have[0], re.I)
            if not dup:
                lines.append(f"HINGE CMT kept, no record: {f} {have}")
                continue
        if have == sorted(want) and len(have) == n:
            record[k] = {"written": sorted(want), "count": n}
            continue
        for i, w in enumerate(want, 1):
            kk = f if total[f] == 1 else f"{f}#{pos[f][i - 1]}"
            fix[kk] = w
            old = cmts[i - 1] if i - 1 < len(cmts) else None
            lines.append(f'HINGE CMT {kk}: "{old or ""}" -> "{w}"')
        record[k] = {"written": sorted(want), "count": n}
    return fix, stops, lines, record


# ---- 2026-12-06 (WYP5152 / DCD4004): Door Regulator Motor Front/Rear from the row's own bracket ---------------------------------------
# `Door Regulator Motor [LHF & RHR same]` is ONE part for the LH front and the RH rear door. The plan's comment gives the side; the
# bracket entry for that side decides Front or Rear (RH + "RHR" -> "Rear RH", "RHF" -> "Front RH"). Same rule as fixc in applyall.mjs.
REGULATOR = re.compile(r"\bDoor Regulator Motor\b", re.I)


def regulator_cmt(full, cmt):
    """The comment a regulator motor row should carry, from its bracket and the side in `cmt`; `cmt` unchanged when the row has no
    usable bracket, the comment names no single side, or it names two doors ("&": typed by a person, or a qty-2 row)."""
    c = _norm(cmt)
    if not REGULATOR.search(full or "") or "&" in c:
        return c
    sides = re.findall(r"\b(LH|RH)\b", c)
    m = re.search(r"\[([^\]]*)\]", full or "")
    if len(set(sides)) != 1 or not m:
        return c
    e = re.search(rf"\b{sides[0]}([FR])\b", m.group(1))
    return (("Front " if e.group(1) == "F" else "Rear ") + sides[0]) if e else c


def regulator_rule(rows):
    """rows: rows.mjs rows (field 4 = full text, field 6 = comment) -> ({"=<full>[#n]": comment}, [printed lines]).
    Only rows whose comment disagrees with their bracket are written (keys as setcmt.mjs full-text keys, #n among identical rows)."""
    fix, lines, seen, tot = {}, [], {}, {}
    full = [(_norm(r[4]) if len(r) > 4 and r[4] else _norm(r[0]), _norm(r[6]) if len(r) > 6 and r[6] is not None else "")
            for r in rows if r and _norm(r[0])]
    for f, _ in full:
        tot[f] = tot.get(f, 0) + 1
    for f, c in full:
        seen[f] = seen.get(f, 0) + 1
        want = regulator_cmt(f, c)
        if c and want != c:
            k = "=" + f + (f"#{seen[f]}" if tot[f] > 1 else "")
            fix[k] = want
            lines.append(f'REGULATOR CMT {f}: "{c}" -> "{want}" (from its bracket)')
    return fix, lines
