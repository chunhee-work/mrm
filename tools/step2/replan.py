"""Step 2 on a case the worker already ticked: the photo names changed after 「完成」, so the plan was made again. Ticking only adds, so what
only the earlier plan needed would stay on the claim. Owner 2026-12-22 ("it all should be automatic, should never stop and ask user"):
apply_plan.py takes it off, so the estimate ends as if the new plan had been the first one. What a person added is never touched.

<batch>/ticked_<PLATE>.json (written by apply_plan.py under the worker only) says what stands in Merimen because of the worker:
  ours     what is ticked on Select Parts because of the worker: the plan's ticks and what Thatcham added for them. Thatcham's own adds
           go off too: its next Apply & Submit adds again what the new plan's parts need (playbook 07: such an untick does not stick)
  others   what was ticked before a run of the worker and is not its own
  manual, qty, cmt   the plan's manual rows, quantities and comments
ours / others = {"CP": [catalogue values], "N": [labels], "R": [labels], "CM": [labels]}.
Written twice in a run: before anything is ticked (earlier plan + new plan: a run cut off half way must still know both), and when the
earlier plan's things are off. A run cut off between its Save and the read-back does not know what Thatcham added: that counts as others.
APPLYALL=1 (off by default): applyall.mjs does not say what was ticked before it, only the plan's own ticks are recorded then."""
import json
import os
import re
from collections import Counter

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


def minus(a, b):
    """{kind: what a has and b has not}; None = nothing."""
    return {k: [x for x in (a or {}).get(k) or [] if x not in ((b or {}).get(k) or [])] for k in KINDS}


def plus(a, b):
    return {k: list(dict.fromkeys(((a or {}).get(k) or []) + ((b or {}).get(k) or []))) for k in KINDS}


def _norm(t):
    return " ".join(str(t or "").split())


def _same(t):
    """A name as it is compared: the page may write "Door Striker[FRT]" for the catalogue's "Door Striker [FRT]"."""
    return "".join(str(t or "").split()).lower()


def _row(m):
    """A manual row of a plan as the page shows it: (name, qty, comment)."""
    m = list(m) + [""] * 5
    return _same(m[1]), _norm(m[3]) or "1", _norm(m[4])


def _manual(d):
    return [m for m in (d or {}).get("manual") or [] if len(m) > 1]


def rows_gone(was, P):
    """The recorded manual rows the plan does not have (a row with another quantity or comment is another row: addparts.mjs never
    changes one that is there)."""
    left = Counter(_row(m) for m in _manual(P))
    out = []
    for m in _manual(was):
        if left[_row(m)] > 0:
            left[_row(m)] -= 1
        else:
            out.append(m)
    return out


def standing_first(was, P):
    """The plan's manual rows, those that stand on the estimate already first: addparts.mjs takes a row that is there for the first one of
    that name in its list, so the others are the ones it adds."""
    have = Counter(_row(m) for m in _manual(was))

    def new(m):
        have[_row(m)] -= 1
        return have[_row(m)] < 0

    return sorted(_manual(P), key=new)


def both(was, P):
    """The record before anything is ticked: the earlier plan and this one."""
    return {"ours": plus(was.get("ours"), P), "others": plus(was.get("others"), None), "manual": rows_gone(was, P) + _manual(P),
            "qty": {**(was.get("qty") or {}), **(P.get("qty") or {})}, "cmt": {**(was.get("cmt") or {}), **(P.get("cmt") or {})}}


def after(was, P, before, now):
    """The record once only this plan is left. before / now = ticked when tickall.mjs opened Select Parts / after its Save."""
    others = plus(was.get("others"), minus(before, was.get("ours")))
    return {"ours": minus(now, others), "others": others, "manual": _manual(P), "qty": dict(P.get("qty") or {}), "cmt": dict(P.get("cmt") or {})}


def before(out):
    """tickall.mjs's line `before {...}` ({} when it did not get that far)."""
    for l in (out or "").splitlines():
        if l.startswith("before {"):
            try:
                return json.loads(l[len("before "):])
            except ValueError:
                pass
    return {}


def changed(was, P):
    """Something of the earlier plan is not in this one."""
    return bool(any(minus(was.get("ours"), P).values()) or rows_gone(was, P)
                or any(k not in (P.get(f) or {}) for f in ("qty", "cmt") for k in was.get(f) or {}))


# ---- the estimate rows (rows.mjs: [name cut at 45, qty, price, condition, full name, kind, comment]) ----
def _full(r):
    return _norm(r[4] if len(r) > 4 and r[4] else r[0])


def _kind(r):
    return r[5] if len(r) > 5 else None


def missing(rows, P, now, lab):
    """Names of the plan's ticked catalogue parts with no row of their own. Playbook 08: after Select Parts is saved again, a row whose
    N/A price was set can vanish; one more gonext.mjs brings it back."""
    have = Counter(_same(_full(r)) for r in rows if _kind(r) != "manual")
    want = [lab[v] for v in P.get("CP") or [] if v in lab and v in (now.get("CP") or [])]
    n = Counter(_same(x) for x in want)
    return sorted({x for x in want if have[_same(x)] < n[_same(x)]})


def undo(rows, was, P):
    """The quantities and comments only the earlier plan gave a catalogue row that stays, while the row still shows them:
    {"qty": {"Name#n": "1"}, "cmt": {"Name#n": ""}} for setqty.mjs / setcmt.mjs. #n = the n-th row of that first text on the page (the
    [bracket] of a catalogue row is no part of it)."""
    first = [_full(r) if _kind(r) == "manual" else re.sub(r"\s*\[.*$", "", _full(r)) for r in rows]
    names, own = set(first), {_row(m)[0] for m in _manual(P)}

    def given(d, name, n, begins):
        d = {str(k): _norm(v) for k, v in (d or {}).items()}
        if f"{name}#{n}" in d:
            return d[f"{name}#{n}"]
        # setqty.mjs only: a key that is no row's name is the beginning of one
        return d.get(name) if name in d else next((v for k, v in d.items() if begins and k not in names and "#" not in k and name.startswith(k)), None)

    out, seen = {"qty": {}, "cmt": {}}, Counter()
    for r, name in zip(rows, first):
        seen[name] += 1
        if _kind(r) == "manual" or (_kind(r) is None and _same(_full(r)) in own):   # a manual row carries its own (rows_gone); it has no [bracket]
            continue
        for f, col, none in (("qty", 1, "1"), ("cmt", 6, "")):
            old, shown = given(was.get(f), name, seen[name], f == "qty"), _norm(r[col]) if len(r) > col else none
            if old is not None and old != none and shown == old and given(P.get(f), name, seen[name], f == "qty") is None:
                out[f][f"{name}#{seen[name]}"] = none
    return out


def stay(rows, was, P, now, lab):
    """What the earlier plan left on the estimate and how many rows of that name stay there: {key: (name, count, comments of the rows to go,
    comments of the rows to stay)}. One row goes per part that is not ticked any more and per manual row the plan does not have; more
    rows of that name than the worker put there are somebody else's and stay."""
    known = any(_kind(r) for r in rows)
    key = lambda name, kind: (_same(name), kind if known else None)
    page = Counter(key(_full(r), _kind(r)) for r in rows)
    name, on, go, bad, good = {}, Counter(), Counter(), {}, {}
    for v in now.get("CP") or []:
        on[key(lab.get(v), "catalogue")] += 1
    for v in minus(was.get("ours"), P)["CP"]:
        if v in lab and v not in (now.get("CP") or []):
            k = key(lab[v], "catalogue"); go[k] += 1; name[k] = lab[v]
    left = Counter(_row(m) for m in _manual(was))
    for m in rows_gone(was, P):
        k = key(m[1], "manual"); go[k] += 1; name[k] = _norm(m[1])
        bad.setdefault(k, set()).add(_row(m)[2]); left[_row(m)] -= 1
    for (n, _q, cmt), i in left.items():
        if i > 0:
            on[key(n, "manual")] += i; good.setdefault(key(n, "manual"), set()).add(cmt)
    return {k: (name[k], max(on[k], page[k] - n), bad.get(k, set()), good.get(k, set())) for k, n in go.items()}


def surplus(rows, stays):
    """delrow.mjs keys (`=<name>#<n>`: the n-th row of exactly that text) of the rows that are too many."""
    known = any(_kind(r) for r in rows)
    seen, mine = Counter(), {}
    for r in rows:
        seen[_full(r)] += 1
        mine.setdefault((_same(_full(r)), _kind(r) if known else None), []).append((f"={_full(r)}#{seen[_full(r)]}", _norm(r[6]) if len(r) > 6 else ""))
    out = []
    for k, (_name, n, bad, good) in stays.items():
        have = mine.get(k, [])   # the row with the earlier plan's comment goes first, one whose comment stays last
        out += [x[0] for x in sorted(have, key=lambda x: (x[1] not in bad, x[1] in good))[:max(0, len(have) - n)]]
    return out
