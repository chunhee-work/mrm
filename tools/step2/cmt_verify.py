"""review r20: setcmt.mjs prints a VERIFY line read back from the page after its Save ("<row> -> <comment> | ..."). A plan comment
that is not on that line did not land (the Save click is swallowed, the save was refused, the page logged out): the callers turn it
into a NOT SET note instead of counting it as written."""
from __future__ import annotations

import re


def _rows(out: str) -> list[tuple[str, str]] | None:
    m = re.search(r"^VERIFY ?(.*)$", out or "", re.M)
    if not m:
        return None
    rows = []
    for part in m.group(1).split(" | "):
        if " -> " in part:
            name, val = part.split(" -> ", 1)
            rows.append((name.strip(), val.strip()))
    return rows


def _name(key: str) -> str:
    k = re.sub(r"#[0-9]+$", "", key[1:] if key.startswith("=") else key)
    return k.split("[")[0].strip().lower()


def _side(s: str) -> str:
    return ",".join(sorted(set(re.findall(r"\b(LH|RH)\b", s or ""))))


def missing(planned: dict, out: str) -> list[str]:
    """The planned keys whose comment the VERIFY line does not show (every key when there is no VERIFY line)."""
    rows = _rows(out)
    if rows is None:
        return list(planned)
    miss = []
    for k, v in planned.items():
        want, n = str(v or "").strip(), _name(k)
        mine = [val for name, val in rows if name.lower() == n or name.lower().startswith(n) or (name and n.startswith(name.lower()))]
        if want == "":
            ok = any(val == "" for val in mine) or not mine   # taken off: an empty box, or the box is gone
        else:
            # setcmt rewrites a door hinge / regulator comment from the row's own bracket (fixc): the same side is enough there
            ok = any(val == want or (_side(want) and val and _side(val) == _side(want)) for val in mine)
        if not ok:
            miss.append(k)
    return miss
