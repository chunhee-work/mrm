"""Short lines for the case timeline (playbook 09 car-model report, speed doc §4 step timing). Pure: no page, no database.

They go only to the case's own timeline (case_events), which only the case's owner sees on the website: never to stdout."""

from __future__ import annotations

import re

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
