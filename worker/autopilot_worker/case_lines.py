"""Short lines for the case timeline (playbook 09 car-model report, speed doc §4 step timing). Pure: no page, no database.

They go only to the case's own timeline (case_events), which only the case's owner sees on the website: never to stdout."""

from __future__ import annotations

import re

EVENT_MAX = 2000  # a timeline event before it is cut into rows of ROW_MAX (store.write: each row is one case_events line)
ROW_MAX = 400

_BRACKET = re.compile(r"\s*\[(\d\d/\d\d-(?:\d\d/\d\d)?)\]\s*")


def car_model_line(veh: dict, model_text: str, status: str, note: str = "", white: bool = False) -> str:
    """`Car model: Registration Date 📅 dd/mm/yyyy · RC <model · cc> · Merimen <variant> · 📅 <bracket> · <reason>`.
    veh = the create spec's vehicle block (rc_model, cc, transmission, reg_date). Reason: ✅ exact (a clear pick) / closest match (RC|history)."""
    text = (model_text or "").strip()
    m = _BRACKET.search(text)
    bracket = m.group(1) if m else ""
    variant = _BRACKET.sub(" ", text).strip()
    rc = " · ".join(x for x in (str(veh.get("rc_model") or "").strip(), f"{veh['cc']}cc" if veh.get("cc") else "",
                                 str(veh.get("transmission") or "").strip()) if x)
    if status == "OK":
        reason = "✅ exact"
    else:
        hit = re.search(r"closest match \((RC|history)\)", note or "")
        reason = f"closest match ({hit.group(1)})" if hit else "closest match"
        also = re.search(r"also close: (.+)$", note or "")
        if also and also.group(1).strip():
            reason += f"; also close: {also.group(1).strip()}"
    if white:
        reason += " · ⚠️ no price data"
    bits = [f"Registration Date 📅 {veh.get('reg_date')}" if veh.get("reg_date") else "", f"RC {rc}" if rc else "",
            f"Merimen {variant}" if variant else "", f"📅 {bracket}" if bracket else "", reason]
    return "Car model: " + " · ".join(b for b in bits if b)


def took(seconds: float) -> str:
    """` (41 s)` / ` (2 min 05 s)`: how long one step took, added to the end of its timeline line."""
    s = max(0, int(round(seconds)))
    return f" ({s} s)" if s < 60 else f" ({s // 60} min {s % 60:02d} s)"


def completion_line(case_id, done: dict | None, photos=None) -> str:
    """Playbook 09 completion table as one line, at the end of Phase A:
    `Done: Case ID 123 · Adjuster Report ✅ · Documents ✅ 7 · Photos ✅ 24 · Rates — · Narratives — · Betterment —`.
    ✅ done, ❌ not done, — not done by the worker (yet). `done` = DriveResult.done: {"report": bool, "docs": int, ...};
    `photos` = the photo step's report (upload / relabel counts), or None."""
    d = done or {}

    def mark(key):
        if key not in d:
            return "—"
        v = d[key]
        if isinstance(v, bool):
            return "✅" if v else "❌"
        return f"✅ {v}" if v else "✅"  # a step that had nothing to do (0) is done, not failed

    if photos is None:
        ph = "—"
    else:
        n = int(getattr(photos, "upload", 0) or 0) + int(getattr(photos, "relabel", 0) or 0)
        ok = bool(getattr(photos, "ok", False))  # never a ✅ it did not see
        ph = (f"✅ {n}" if n else "✅") if ok else "❌"
    bits = [f"Case ID {case_id}" if case_id else "Case ID —", f"Adjuster Report {mark('report')}", f"Documents {mark('docs')}",
            f"Photos {ph}", f"Rates {mark('rates')}", f"Narratives {mark('narratives')}", f"Betterment {mark('betterment')}"]
    return "Done: " + " · ".join(bits)


def event_rows(msg: str, n: int = ROW_MAX) -> list[str]:
    """A long timeline event as rows of at most `n` characters, cut only between step lines ("; ") or sentences (". "), in order,
    so no step line and its seconds are lost (plan #178 §4). A single part longer than `n` is cut at `n`."""
    msg = (msg or "").strip()
    if len(msg) <= n:
        return [msg] if msg else []
    parts = re.split(r"(?<=;) |(?<=\.) (?=[A-Z])", msg)
    rows: list[str] = []
    cur = ""
    for p in parts:
        cand = f"{cur} {p}" if cur else p
        if len(cand) <= n:
            cur = cand
            continue
        if cur:
            rows.append(cur)
        while len(p) > n:
            rows.append(p[:n])
            p = p[n:]
        cur = p
    if cur:
        rows.append(cur)
    return rows
