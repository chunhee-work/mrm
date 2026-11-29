"""Phase A steps 5-6 (plan #175, playbook 05): the pure parts of the rates + narratives step. No page, no database.

The texts are the owner's (narrpar.mjs). The betterment is READ from Merimen, never computed: `parse_betterment` takes Merimen's own
`<X> yr(s) - <Y>%` and `betterment_text` shows it the one way the narrative and the timeline both use."""

from __future__ import annotations

import html
import re

from .create_spec import SpecError

PART_DISC, SPEC_DISC, LABOUR = 10, 0, 30  # owner rule, every case (playbook 05)
RATE_FIELDS = {"PARTDISCPC": PART_DISC, "SPCDISCPC": SPEC_DISC, "LRPRATE": LABOUR, "LMTRATE": LABOUR, "LPNRATE": LABOUR, "LPARATE": LABOUR}
MANAGED = (500, 510, 520, 530, 540, 550, 560, 570, 580)  # any other cbxNarr is never touched
REQUIRED = (500, 510, 520, 530, 540)
TITLES = {530: "WITHOUT PREJUDICE", 550: "TOTAL LOSS"}

BETTERMENT_RE = re.compile(r"([0-9]+(?:[.,][0-9]+)?)\s*yrs?(?:\(s\))?\s*[-–−]\s*([0-9]+(?:\.0+)?)\s*%", re.I)


def parse_betterment(text: str) -> tuple[str, str] | None:
    """'13.8 yr(s) - 40%' -> ('13.8', '40'). Merimen's digits are kept; a decimal comma is shown as a point, '40.0' as '40'. None: not that form."""
    m = BETTERMENT_RE.search(text or "")
    if not m:
        return None
    return m.group(1).replace(",", "."), re.sub(r"\.0+$", "", m.group(2))


def betterment_text(age: str, pct: str) -> str:
    return f"{age} yr(s) - {pct}%"


def is_total_loss(v) -> bool:
    """Only a clear yes: True, 1, 'yes', 'y', 'true', '1' (any case, trimmed). 'No', '', None and anything else -> not a total loss."""
    if v is True:
        return True
    if v is False or v is None:
        return False
    if isinstance(v, (int, float)):
        return v == 1
    return str(v).strip().lower() in ("yes", "y", "true", "1")


def tp_kind(case_data: dict | None) -> str:
    """The at-fault vehicle: 'm/cycle' when the case says motorcycle (same rule as the report's collType), else 'm/car'."""
    notes = str(((case_data or {}).get("notes")) or "")
    return "m/cycle" if re.search(r"motor\s*cycle|motosikal", notes, re.I) else "m/car"


def _sides(names: list[str]) -> str:
    lh = rh = 0
    for n in names:
        toks = [t for t in re.split(r"[^a-z]+", (n or "").lower()) if t]
        lh += toks.count("lh")
        rh += toks.count("rh")
    return "left" if lh > rh else "right" if rh > lh else ""


_FRONT = re.compile(r"\b(front|bonnet|grille|grill|radiator|head\s*lamp|headlamp|fog\s*lamp)\b", re.I)
_REAR = re.compile(r"\b(rear|tail|boot|trunk|back\s*door|tailgate)\b", re.I)


def portion(impact: str, names: list[str]) -> str:
    """rear / front / left side / right side / rear left / rear right / front left / front right, else 'side'. The base is the report's
    impact; a 'side' impact (the report's Head to Side, e.g. a front corner) keeps front / rear when the photo names lean that way
    (door names never count). The side is a strict majority of whole LH vs RH tokens in the names (a tie or none: no side word)."""
    side = _sides(names)
    base = (impact or "").lower()
    if base == "side":
        f = sum(1 for n in names if _FRONT.search(n or "") and not re.search(r"\bdoor\b", n or "", re.I))
        r = sum(1 for n in names if _REAR.search(n or "") and not re.search(r"\bdoor\b", n or "", re.I))
        base = "front" if f > r else "rear" if r > f else "side"
    if base in ("rear", "front"):
        return f"{base} {side}" if side else base
    return f"{side} side" if side else "side"


def side_from_model(desk: list[dict]) -> bool:
    """True when an LH / RH word comes from a photo the user has not named yet (the model's guess): the case says to check slot 500."""
    return any(not d.get("final_name") and re.search(r"(?<![a-z])(lh|rh)(?![a-z])", (d.get("model_name") or "").lower()) for d in desk)


def norm_text(s: str) -> str:
    s = html.unescape(s or "").replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"\s+", " ", s).strip()


def inputs(case_data: dict | None, impact: str, police: str = "") -> dict:
    """What slots 500 and 510 need. SpecError('narratives_missing_data') before any write when the plate or police no is missing.
    `police`: the Adjuster Report's own Police Ref, so 510 always quotes the same number."""
    d = case_data or {}
    police_ref, police = police, d.get("police") or {}
    af = d.get("at_fault") or {}
    plate = re.sub(r"\s+", "", str(af.get("plate") or police.get("blamed_plate") or "")).upper()
    pno = re.sub(r"\s+", "", str(police_ref or police.get("report_no") or police.get("client_report_no") or "")).upper()
    miss = [k for k, v in (("at-fault plate", plate), ("police report no", pno), ("impact", impact)) if not v]
    if miss:
        raise SpecError("narratives_missing_data", ", ".join(miss))
    return {"plate": plate, "police": pno, "impact": impact, "kind": tp_kind(d), "total_loss": is_total_loss(d.get("total_loss"))}


def narratives(inp: dict, names: list[str], age: str, pct: str) -> dict[int, str]:
    n = {
        500: f"The accident occurred due to the subject vehicle was said to have knocked by a third party {inp['kind']} reg. no. {inp['plate']} "
             f"on the {portion(inp['impact'], names)} portion.",
        510: f"Our visual inspection of the subject vehicle upon sighting the police report No: {inp['police']} revealed that the damage noted is "
             "consistent with the reported accident.",
        520: "We have recommended the parts pricing based on franchise parts prices where in a discount of 10% have been applied.",
        530: "This report is strictly on a Without Prejudice basis.",
        540: f"In view that the age of the subject vehicle is {age} years, we have applied {pct}% betterment on all franchise parts recommended.",
    }
    if inp.get("total_loss"):
        n[550] = ("In view of the extent of damage sustained, the subject vehicle is deemed BEYOND ECONOMICAL REPAIR and we recommend this claim "
                  "be settled on a TOTAL LOSS basis.")
    return n


def verify_misses(want: dict[int, str], ticked: list[int], bodies: dict[int, str], titles: dict[int, str]) -> list[int]:
    """Slots that are not as written: ticked set within MANAGED must equal `want`'s keys; bodies equal after norm_text; 530/550 titles too."""
    bad = set(int(s) for s in ticked if int(s) in MANAGED) ^ set(want)
    for s, text in want.items():
        if norm_text(bodies.get(s, "")) != norm_text(text):
            bad.add(s)
        if s in TITLES and norm_text(titles.get(s, "")).upper() != TITLES[s]:
            bad.add(s)
    return sorted(bad)


def timeline_line(age: str, pct: str, slots) -> str:
    return f"Rates 10/0/30 set, betterment {betterment_text(age, pct)}, narratives 500-{max(slots)} filled"
