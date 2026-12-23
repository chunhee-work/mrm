"""Step 2 on a case the worker already ticked: the photo names changed after 「完成」, so the plan was made again. Ticking only adds, so what
only the earlier plan needed would stay on the claim. Owner 2026-12-22 ("it all should be automatic, should never stop and ask user"):
apply_plan.py takes it off, so the estimate ends as if the new plan had been the first one. What a person added or typed is never touched
(playbook 07).

<batch>/ticked_<PLATE>.json (written by apply_plan.py under the worker only) says what stands on Select Parts because of the worker:
  plan     the plan's own ticks
  added    what Thatcham added for them. It goes off only together with a tick of the plan: Thatcham's next Apply & Submit adds again what
           the new plan's parts need (playbook 07: such an untick does not stick)
  others   what was ticked before a run of the worker and is neither of the two
  manual, qty, cmt   the plan's manual rows, quantities and comments
  pairs    {"qty": {"Name#n": ...}, "cmt": {...}}: what finish.py set because ONE row stood for both sides (note_pairs), and pairs_for =
           the parts of the plan it was set for. A plan with other parts (also with only one more: the other side's own row) takes it
           back, and finish.py sets it again where it still fits
  typed    {"qty": {name: [values]}, "cmt": {name: [values]}, "rows": [[name, quantity, comment], ...]}: what a person typed on a row
           (note_typed). Every run ends with a read of the rows, so the last read tells a person's value from the worker's only once
  since    when the record was begun
plan / added / others = {"CP": [catalogue values], "N": [labels], "R": [labels], "CM": [labels]}.
While a run is under way it holds the earlier plan and the new one (a run cut off half way must still know both); the new one alone once
the earlier plan's things are off. What stands on the estimate is read from the page, never taken from the record.
Not known: what Thatcham added in a run that was cut off between its Save and the read-back, and in gonext.mjs's own round (both count as
others on a later run). APPLYALL=1 (off by default): applyall.mjs does not say what was ticked before it."""
import hashlib
import json
import os
import re
import time
from collections import Counter, namedtuple

KINDS = ("CP", "N", "R", "CM")


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, TypeError, ValueError):   # TypeError: no path (the owner's own run keeps no record)
        return {}


def save(path, rec):
    if not path:
        return
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def _list(d, k):
    return (d or {}).get(k) or []


def minus(a, b):
    """{kind: what a has and b has not}; None = nothing."""
    return {k: [x for x in _list(a, k) if x not in _list(b, k)] for k in KINDS}


def common(a, b):
    return {k: [x for x in _list(a, k) if x in _list(b, k)] for k in KINDS}


def plus(a, b):
    return {k: list(dict.fromkeys(_list(a, k) + _list(b, k))) for k in KINDS}


def _norm(t):
    return " ".join(str(t if t is not None else "").split())


def _same(t):
    """A name as it is compared: the page may write "Door Striker[FRT]" for the catalogue's "Door Striker [FRT]"."""
    return "".join(str(t or "").split()).lower()


def _cut(name):
    return re.sub(r"\s*\[.*$", "", name)


def _row(m):
    """A manual row of a plan as the page shows it: (name, quantity, comment)."""
    m = list(m) + [""] * 5
    return _same(m[1]), _norm(m[3]) or "1", _norm(m[4])


def _manual(d):
    return [m for m in _list(d, "manual") if len(m) > 1]


# ---- the plan against the record ----
def _auto(P):
    """The parts of this plan that are manual rows by now (apply_plan.py auto_manual took them out of the ticks)."""
    return [str(i)[3:] for i in _list(P.get("_auto"), "items") if str(i).startswith("CP ")]


def gone(was, P):
    """The earlier plan's own ticks this plan does not have. Not one of them: what was ticked before the worker came, and a part of this
    plan that is a manual row by now."""
    return minus(minus(was.get("plan"), was.get("others")), {**P, "CP": _list(P, "CP") + _auto(P)})


def off(was, P):
    """What tickall.mjs unticks first (its T.OFF): nothing while every tick of the earlier plan is in this one (the same plan once more must
    not take off what Thatcham added for it), else those and everything Thatcham added that this plan does not have."""
    if not any(gone(was, P).values()):
        return {}
    return minus(minus(plus(was.get("plan"), was.get("added")), was.get("others")), P)


def parts_off(was, P):
    """The parts whose estimate row goes with the tick: the earlier plan's own and what Thatcham added for them (review 2026-12-23: the row of a
    door mirror it had ticked itself stayed on the claim, and nobody said so). Not a part that is a manual row by now."""
    return [v for v in _list(off(was, P), "CP") if v not in _auto(P)]


def rows_gone(was, P):
    """The recorded manual rows the plan does not have (a row with another quantity or comment is another row: addparts.mjs never
    changes one that is there)."""
    left, out = Counter(_row(m) for m in _manual(P)), []
    for m in _manual(was):
        if left[_row(m)] > 0:
            left[_row(m)] -= 1
        else:
            out.append(m)
    return out


def changed(was, P):
    """Something of the earlier plan is not in this one."""
    return bool(any(gone(was, P).values()) or rows_gone(was, P)
                or any(k not in (P.get(f) or {}) for f in ("qty", "cmt") for k in was.get(f) or {}))


def _parts(P):
    """Which parts the plan has, for pairs_for. The same plan gives the same answer in every run: without the parts that are manual rows by now
    (the next run does not tick them) and without the quantities of the manual rows (manual_prices.py can set them)."""
    auto = _auto(P)
    return hashlib.sha1(json.dumps([sorted(v for v in _list(P, "CP") if v not in auto), sorted(_row(m)[::2] for m in _manual(P))]).encode()).hexdigest()[:16]


def pairs_old(was, P):
    """finish.py set something for both sides on one row, and this plan has other parts now."""
    return any((was.get("pairs") or {}).values()) and was.get("pairs_for") != _parts(P)


def both(was, P, before=None, now=None):
    """The record while a run is under way: the earlier plan and this one. before / now = ticked when tickall.mjs opened Select Parts / after
    its Save (None: not known yet)."""
    plan, others = plus(was.get("plan"), P), plus(was.get("others"), minus(minus(before, was.get("plan")), was.get("added")))
    return {"plan": plan, "added": plus(was.get("added"), minus(minus(now, plan), others)), "others": others, "manual": rows_gone(was, P) + _manual(P),
            "qty": {**(was.get("qty") or {}), **(P.get("qty") or {})}, "cmt": {**(was.get("cmt") or {}), **(P.get("cmt") or {})},
            "pairs": was.get("pairs") or {}, "pairs_for": was.get("pairs_for"), "typed": was.get("typed") or {}, "since": was.get("since") or time.time()}


def after(was, P, before, now):
    """The record once only this plan is left."""
    others = both(was, P, before)["others"]
    return {"plan": common(P, now), "added": minus(minus(now, P), others), "others": others, "manual": _manual(P),
            "qty": dict(P.get("qty") or {}), "cmt": dict(P.get("cmt") or {}), "pairs": {} if pairs_old(was, P) else was.get("pairs") or {},
            "pairs_for": _parts(P), "typed": was.get("typed") or {}, "since": was.get("since") or time.time()}


def note_pairs(path, qty, cmt):
    """finish.py, before it writes them: the quantities and comments of its pair rules, {"Name#n": value} each."""
    rec = load(path)
    if rec and (qty or cmt):   # no record = the owner's own run, nothing is taken off there
        old = rec.get("pairs") or {}
        save(path, {**rec, "pairs": {"qty": {**(old.get("qty") or {}), **qty}, "cmt": {**(old.get("cmt") or {}), **cmt}}})


def note_typed(path, was, found):
    """What keep_typed() and leftover() found a person typed ({"qty": {name: [values]}, "cmt": ..., "rows": [...]}) goes into the record in use and
    its file. Review 2026-12-23: at the end of the run the worker reads the rows again, so the run after it took the person's value for its own
    and wrote over it."""
    if not any((found or {}).values()):
        return
    old = was.get("typed") or {}
    typed = {f: dict(old.get(f) or {}) for f in FIELDS}
    for f in FIELDS:
        for name, values in (found.get(f) or {}).items():
            typed[f][name] = list(dict.fromkeys((typed[f].get(name) or []) + values))
    had = [list(r) for r in old.get("rows") or []]
    typed["rows"] = had + [r for r in found.get("rows") or [] if r not in had]
    was["typed"] = typed
    rec = load(path)
    if rec:
        save(path, {**rec, "typed": typed})


def typed_since(rows, was, P, seen):
    """What a person typed since the worker last read the rows (seen), for note_typed(). Looked for in every run, before the rows file is written
    again: a run with no reason to touch such a row put it into that file, and the next changed plan took it for the worker's own (review
    2026-12-23). A manual row counts as a whole: leftover() deletes rows, never one a person changed."""
    pg, last, found = page(rows), page(seen), {}
    if not last:
        return found
    for f, none in FIELDS.items():
        keep_typed(rows, {f"{r.first}#{r.nth}": none for r in pg}, f, was, P, seen, found)
    ours = {(r.name, r.qty, r.cmt) for r in last} | {(*_row(m)[:2], c) for m in _manual(was) + _manual(P) for c in (_row(m)[2], "")}

    def same(r):   # as the worker left it, also with what finish.py sets for both sides
        q, c = _pairs(was, "qty", r.first), _pairs(was, "cmt", r.first)
        return any(n == r.name and r.qty in {x} | q and r.cmt in {y} | c for n, x, y in ours)

    changed_rows = [[name_of(r), r.qty, r.cmt] for r in pg if r.kind != "catalogue" and not same(r)]
    return {**found, **({"rows": changed_rows} if changed_rows else {})}


def before(out):
    """tickall.mjs's line `before {...}` ({} when it did not get that far)."""
    for l in (out or "").splitlines():
        if l.startswith("before {"):
            try:
                return json.loads(l[len("before "):])
            except ValueError:
                pass
    return {}


# ---- the plan against the estimate rows (rows.mjs: [name cut at 45, quantity, price, condition, full name, kind, comment]) ----
# key = the row for delrow.mjs, `=<full name>#<n>`: the n-th row of exactly that text; first, nth = the row for setqty.mjs / setcmt.mjs:
# the n-th row of that first text (the [bracket] of a catalogue row is no part of it)
Row = namedtuple("Row", "name kind qty cmt key first nth")


def page(rows):
    full_n, first_n, out = Counter(), Counter(), []
    for r in rows or []:
        full, kind = _norm(r[4] if len(r) > 4 and r[4] else r[0]), r[5] if len(r) > 5 else None
        first = full if kind == "manual" else _cut(full)
        full_n[full] += 1
        first_n[first] += 1
        out.append(Row(_same(full), kind, _norm(r[1]) if len(r) > 1 else "", _norm(r[6]) if len(r) > 6 else "", f"={full}#{full_n[full]}", first, first_n[first]))
    return out


def last_read(path, was):
    """The estimate rows as the worker last read or wrote them on this case (state/rows_<P>_now.json; finish.py writes its new quantities and
    comments into the file before their Save); [] when it has not read them yet: a file from before the record was begun is of another case of the plate."""
    try:
        if not was.get("since") or os.path.getmtime(path) + 1 < was["since"]:   # + 1: a file's time can be a few ms behind the clock
            return []
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def name_of(r):
    """The row's full name, from its key."""
    return r.key[1:].rpartition("#")[0]


def _pair(want, have):
    """Rows of one name, [(quantity, comment)] each: {index in want: index in have}. The closest first: the same comment before none on the
    page (it did not stick) before another one, then the same quantity; at a tie the first in `want`."""
    near = lambda w, h: (4 if w[1] == h[1] else 0 if h[1] else 2) + (w[0] == h[0])
    hit = {}
    for least in range(5, -1, -1):
        for i, w in enumerate(want):
            j = None if i in hit else next((j for j, h in enumerate(have) if j not in hit.values() and near(w, h) >= least), None)
            if j is not None:
                hit[i] = j
    return hit


def leftover(rows, was, P, now, lab, seen=(), found=None):
    """The rows only the earlier plan needed -> (delrow.mjs keys, {(name, kind): [(quantity, comment, goes)] of all rows of a name that loses
    one}, names of rows that are left: a person changed them, or their text is no name of this catalogue). lab = {catalogue value: the name of its
    row} (side_guard.part_names), now = what is ticked, seen = the rows as the worker last read them, found = filled with the changed rows for
    note_typed().
    A catalogue row goes with its part, never one of a part that is still ticked. A manual row goes when it stands as the plan had it (its
    comment may be missing) or as the worker last read it; a row of that name that is neither is somebody else's, and stays that."""
    pg, go, left = page(rows), [], []
    theirs = {(_same(n), _norm(q), _norm(c)) for n, q, c in (was.get("typed") or {}).get("rows") or []}
    on = [v for v in _list(now, "CP") if v in lab]
    out = [v for v in parts_off(was, P) if v in lab and v not in on]
    unknown, last = {r.name for r in pg if r.kind is None}, {(r.name, r.qty, r.cmt) for r in page(seen)}
    # rows.mjs calls a row manual when it has no part number, so a catalogue part without one is looked for there (not verified live)
    as_manual = lambda v: not str(v).partition("@")[2].strip() or _same(lab[v]) in unknown
    group = lambda v: int(str(v).split("@")[0]) if str(v).split("@")[0].isdigit() else 0
    given = lambda d, n: tuple(_norm((d.get(f) or {}).get(n, (d.get(f) or {}).get(_cut(n)))) or none for f, none in FIELDS.items())
    for name in dict.fromkeys(_same(lab[v]) for v in out if not as_manual(v)):
        mine = [r for r in pg if r.name == name and r.kind == "catalogue"]
        vals = sorted((v for v in on + out if _same(lab[v]) == name and not as_manual(v)), key=group)   # the page has them in group order
        i = [k for k, v in enumerate(vals) if v in out]
        n = min(len(i), len(mine) - len(vals) + len(i))   # two ticked parts can share one row (playbook 07): it stays
        go += [mine[k] for k in (i if len(mine) == len(vals) else range(len(mine)))][:max(0, n)]
    # the page may write a [bracket] another way than Select Parts: such a row is not deleted on a guess, it is named
    there, known = {r.name for r in pg if r.kind == "catalogue"}, {_same(n) for n in lab.values()}
    lost = {_same(_cut(lab[v])) for v in out if not as_manual(v) and _same(lab[v]) not in there}
    left += [name_of(r) for r in pg if r.kind == "catalogue" and r.name not in known and _same(r.first) in lost]
    stay = [(m[1], _row(m)[1:]) for m in _manual(P)] + [(lab[v], given(P, lab[v])) for v in on if as_manual(v)]
    drop = [(m[1], _row(m)[1:]) for m in rows_gone(was, P)] + [(lab[v], given(was, lab[v])) for v in out if as_manual(v)]
    for name in dict.fromkeys(_same(n) for n, _ in drop):
        mine, keep = [r for r in pg if r.name == name and r.kind != "catalogue"], [x for n, x in stay if _same(n) == name]
        want = keep + [x for n, x in drop if _same(n) == name]
        for i, j in _pair(want, [(r.qty, r.cmt) for r in mine]).items():
            r = mine[j]
            if i < len(keep):
                continue
            as_it_stands = (r.name, r.qty, r.cmt)
            if as_it_stands[1:] in (want[i], (want[i][0], "")) or (as_it_stands in last and as_it_stands not in theirs):
                go.append(r)
            else:
                left.append(name_of(r))
                if found is not None:
                    found.setdefault("rows", []).append([name_of(r), r.qty, r.cmt])
    of = {(r.name, r.kind): [] for r in go}
    for r in pg:
        if (r.name, r.kind) in of:
            of[(r.name, r.kind)].append((r.qty, r.cmt, r in go))
    return [r.key for r in pg if r in go], of, left


def surplus(rows, of):
    """After a delete: the delrow.mjs keys of the rows that are still too many (of = leftover()'s second answer)."""
    pg, out = page(rows), []
    for k, had in of.items():
        mine = [r for r in pg if (r.name, r.kind) == k]
        if len(mine) == len(had):   # not one of them was deleted: the same places again
            out += [r for r, h in zip(mine, had) if h[2]]
        else:
            stay = _pair([h[:2] for h in had if not h[2]], [(r.qty, r.cmt) for r in mine]).values()
            out += [r for j, r in enumerate(mine) if j not in stay]
    return [r.key for r in pg if r in out]


def missing(rows, was, P, now, lab):
    """Names of the plan's ticked catalogue parts with no row on the page. Playbook 08: after Select Parts is saved again, a row whose N/A
    price was set can vanish; one more gonext.mjs brings it back. By name: one item ticked in two groups is one row. A row whose text is no name of
    this catalogue counts for a part that has the same name but for the [bracket]: Next is not pressed again for a spelling. A part without a number
    is a manual row to rows.mjs: it is there when the page has more of them than the worker added."""
    pg, known, out = page(rows), {_same(n) for n in lab.values()}, []
    have, man = {r.name for r in pg if r.kind != "manual"}, Counter(r.name for r in pg if r.kind == "manual")
    man.subtract(Counter(_row(m)[0] for m in _manual(was)))
    other = Counter(_same(r.first) for r in pg if r.kind != "manual" and r.name not in known)
    for n in sorted({lab[v] for v in _list(P, "CP") if v in lab and v in _list(now, "CP")}):
        free = next(((c, k) for c, k in ((other, _same(_cut(n))), (man, _same(n)), (man, _same(_cut(n)))) if c[k] > 0), None)
        if _same(n) in have:
            continue
        if free:
            free[0][free[1]] -= 1   # one row stands for one part
        else:
            out.append(n)
    return out


def standing_first(rows, P):
    """The plan's manual rows, those that stand on the estimate already first: addparts.mjs takes a row that is there for the first one of
    that name in its list (it looks at the name only), so the others are the ones it adds."""
    man, pg, there = _manual(P), page(rows), set()
    for name in {_row(m)[0] for m in man}:
        i = [k for k, m in enumerate(man) if _row(m)[0] == name]
        there |= {i[k] for k in _pair([_row(man[k])[1:] for k in i], [(r.qty, r.cmt) for r in pg if r.name == name and r.kind != "catalogue"])}
    return [man[k] for k in sorted(range(len(man)), key=lambda k: k not in there)]


def _hits(k, r, names, begins):
    """Row r is one the key k sets, by setqty.mjs' / setcmt.mjs' rule: `Name` or `Name#n`; for a quantity (begins) a key that is no row's name
    is the beginning of one."""
    m = re.match(r"^(.*)#(\d+)$", str(k))
    base, n = (m.group(1), int(m.group(2))) if m else (str(k), 0)
    return (r.first == base or (begins and base not in names and r.first.startswith(base))) and n in (0, r.nth)


FIELDS = {"qty": "1", "cmt": ""}   # what a row has when nobody set anything


def undo(rows, was, P):
    """The quantities and comments only the earlier plan gave a catalogue row that stays, and those finish.py set on any row for a plan with
    other parts (pairs_old), while the row still shows them: {"qty": {"Name#n": "1"}, "cmt": {"Name#n": ""}} for setqty.mjs / setcmt.mjs."""
    pg, own, out, old = page(rows), {_row(m)[0] for m in _manual(P)}, {f: {} for f in FIELDS}, pairs_old(was, P)
    names = {r.first for r in pg}
    for r in pg:
        man = r.kind == "manual" or (r.kind is None and r.name in own)   # a manual row carries its own (rows_gone); it has no [bracket]
        for i, (f, none) in enumerate(FIELDS.items(), 1):
            def given(d):
                keys = [k for k in d.get(f) or {} if _hits(k, r, names, f == "qty")]
                keys.sort(key=lambda k: "#" not in str(k))   # Name#n wins over Name
                return _norm(d[f][keys[0]]) if keys else None
            here = getattr(r, f)
            if here == none or given(P) is not None or (man and any(_row(m)[0] == r.name and _row(m)[i] == here for m in _manual(P))):
                continue
            if (not man and here == given(was)) or (old and here in _pairs(was, f, r.first)):
                out[f][f"{r.first}#{r.nth}"] = none
    return out


def _pairs(was, f, name):
    """By the name alone, as finish.py writes them: a row that is new on the page can change the numbers."""
    return {_norm(v) for k, v in ((was.get("pairs") or {}).get(f) or {}).items() if re.sub(r"#\d+$", "", k) == name}


def keep_typed(rows, want, f, was, P, seen, found=None):
    """want = the quantities (f "qty") or comments ("cmt") to write -> (those without the rows a person typed another value on, names of these
    rows). A person's value = the worker last read the row (seen) with another one, or an earlier run noted it (`typed` in the record); and it
    is neither the default nor one a plan of the worker gives that row. found = filled with them for note_typed()."""
    pg, last, out, typed = page(rows), {}, {}, []
    names, theirs = {r.first for r in pg}, (was.get("typed") or {}).get(f) or {}
    for r in page(seen):
        last.setdefault(r.first, set()).add(getattr(r, f))

    def mine(r, v):
        ours = {_row(m)[1 if f == "qty" else 2] for m in _manual(was) + _manual(P) if _row(m)[0] == r.name}
        ours |= {_norm(x) for d in (was, P) for k, x in (d.get(f) or {}).items() if _hits(k, r, names, f == "qty")} | _pairs(was, f, r.first)
        here = getattr(r, f)
        return here in {FIELDS[f], _norm(v)} | ours or (here not in (theirs.get(r.first) or []) and (r.first not in last or here in last[r.first]))

    for k, v in want.items():
        hit = [r for r in pg if _hits(k, r, names, f == "qty")]
        if all(mine(r, v) for r in hit):
            out[k] = v
            continue
        other = [r for r in hit if not mine(r, v)]
        typed += [f"{r.first} {getattr(r, f)}" for r in other]
        for r in other if found is not None else ():
            found.setdefault(f, {}).setdefault(r.first, []).append(getattr(r, f))
        for r in hit:
            if mine(r, v) and f"{r.first}#{r.nth}" not in want:
                out[f"{r.first}#{r.nth}"] = v
    return out, typed
