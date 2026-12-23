"""review r20: setcmt.mjs prints a VERIFY line read back from the page after its Save ("<row> -> <comment> | ..."). A plan comment
that is not on that line did not land (the Save click is swallowed, the save was refused, the page logged out): the callers turn it
into a NOT SET note instead of counting it as written."""
from __future__ import annotations

import json
import re


def _rows(out: str) -> list[tuple[str, str]] | None:
    m = re.search(r"^VERIFY(?: (.*))?$", out or "", re.M)   # not the VERIFYK line
    if not m or (m.group(1) or "").strip() == "NOTLOADED":   # review r21: the reload after Save did not show the estimate
        return None
    rows = []
    for part in (m.group(1) or "").split(" | "):
        if " -> " in part:
            name, val = part.split(" -> ", 1)
            rows.append((name.strip(), val.strip()))
    return rows


def _name(key: str) -> str:
    k = re.sub(r"#[0-9]+$", "", key[1:] if key.startswith("=") else key)
    return k.split("[")[0].strip().lower()


def _side(s: str) -> str:
    return ",".join(sorted(set(re.findall(r"\b(LH|RH)\b", s or ""))))


_REWRITTEN = re.compile(r"door (front|rear) hinge|door regulator motor", re.I)   # setcmt's fixc rewrites these from the bracket


def _keyed(out: str) -> dict | None:
    """review r22: setcmt's VERIFYK line, {key: comment, or None for a row with no box}, read with the write's own keys."""
    m = re.search(r"^VERIFYK (\{.*\})\s*$", out or "", re.M)
    if not m:
        return None
    try:
        d = json.loads(m.group(1))
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def unread(out: str) -> bool:
    """review r22/r23: the page was not read back after the Save (VERIFY NOTLOADED only; setcmt dying first is "not written"): the comments are unknown,
    which callers must not treat as "not written" (a note, never a stop)."""
    return bool(re.search(r"^VERIFY NOTLOADED\s*$", out or "", re.M)) and _keyed(out) is None   # review r23: no VERIFY at all = setcmt died, not "unread"


def landed(planned: dict, out: str) -> bool:
    """setcmt.mjs has nothing left to do: the page shows every planned comment, or has no row for its key (NOT SET). False = the Save was lost, or the
    page was not read back: setcmt.mjs is started once more with the same file (review 2026-12-23). The whole file: with only the lost keys a plain
    `Name` would also be written on the row of `Name#2`."""
    told = {k.strip() for k in re.findall(r"^NOT SET (.+)$", out or "", re.M)}
    return bool(re.search(r"^VERIFY", out or "", re.M)) and not unread(out) and all(k.strip() in told for k in missing(planned, out))


def _ok(k: str, want: str, val, side_ok: bool) -> bool:
    if want == "":
        return not val   # taken off: an empty box, or the box is gone
    return val is not None and (val == want or (side_ok and bool(_side(want)) and bool(val) and _side(val) == _side(want)))


def missing(planned: dict, out: str) -> list[str]:
    """The planned keys whose comment the VERIFY line does not show (every key when there is no VERIFY line).
    review r21: a key is checked against ITS row (the n-th row of that name, as setcmt counts, when the page lists that many),
    rows of exactly that name before rows that only start with it, and a same-side comment counts only on the rows setcmt
    rewrites (door hinge, door regulator motor)."""
    keyed = _keyed(out)
    if keyed is not None:   # review r22: each key against the very row setcmt wrote
        def vals(k):   # review r23: a plain key writes every row of that text: each row it wrote must show it
            x = keyed.get(k)
            return x if isinstance(x, list) else [x]
        return [k for k, v in planned.items()
                if not (k not in keyed and str(v or "").strip() == "")   # a take-off whose row is gone
                and not all(_ok(k, str(v or "").strip(), x, bool(_REWRITTEN.search(_name(k)))) for x in vals(k))]
    rows = _rows(out)
    if rows is None:
        return list(planned)
    miss = []
    for k, v in planned.items():
        want, n = str(v or "").strip(), _name(k)
        nth = re.search(r"#([0-9]+)$", k)
        exact = [val for name, val in rows if name.lower() == n]
        mine = exact or [val for name, val in rows if name.lower().startswith(n) or (name and n.startswith(name.lower()))]
        if nth and exact and len(exact) >= int(nth.group(1)) >= 1:
            mine = [exact[int(nth.group(1)) - 1]]
        side_ok = bool(_REWRITTEN.search(n))
        if want == "":
            ok = any(val == "" for val in mine) or (not mine and bool(rows))   # taken off: an empty box, or the box is gone
        else:
            ok = any(val == want or (side_ok and _side(want) and val and _side(val) == _side(want)) for val in mine)
        if not ok:
            miss.append(k)
    return miss
