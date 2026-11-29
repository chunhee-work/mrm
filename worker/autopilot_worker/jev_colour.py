"""Car colour for the Adjuster Report, read by Jev from one of the case's own photos.

Owner decision 2026-11-27 (option A: the reader extracts the report fields from documents AND photos, extra AI cost accepted; playbook 04:
the colour is what the photo shows). ONE overview photo per case is sent.

Odometer (owner 2026-11-29, DCD4004 was left at 0 while the dashboard photo read 169,199 km): the dashboard photo is sent too. Jev answers
choices, not free numbers, so it is asked digit by digit (one choice per position, counted from the right), then asked once more whether
the photo shows exactly that total. Only a reading that passes both is used; anything else leaves the odometer out (the report then puts
0 and says "check by hand", playbook 04: 0 only when it is really unreadable).

Results are kept for this process so repeated dry runs do not pay again. Any error, a low confidence or Jev being off returns nothing for that
field: the report then stops at `colour_unknown` for a person, never a guessed colour."""

from __future__ import annotations

import base64
import io
import re
import uuid

from .jev import Jev

MODEL = "jev-preview"  # image questions need the preview model (same as jev_pages)
MIN_CONF = 0.6
ODO_CONF = 0.6  # each digit
ODO_CHECK = 0.8  # the yes/no check of the whole reading
ODO_DIGITS = 7  # 9,999,999 km is more than any car; positions with no digit answer "-"
MAX_SIDE = 1600
COLOURS = {c: f"The car body is {c.lower()}." for c in (
    "White", "Black", "Silver", "Grey", "Red", "Maroon", "Blue", "Green", "Brown", "Gold", "Beige", "Yellow", "Orange", "Purple")}

_cache: dict[str, dict] = {}

OVERVIEW = re.compile(r"overview|full|front\s*view|rear\s*view|view|45|plate|number\s*plate|whole", re.I)
DASH = re.compile(r"odo|odometer|dashboard|meter|mileage", re.I)
ODO = re.compile(r"odo|mileage", re.I)


def pick_photos(desk: list[dict]) -> tuple[dict | None, dict | None]:
    """(overview photo, dashboard photo) from the desk rows. Overview: a name that says so, else the first photo."""
    rows = [d for d in desk or [] if d.get("blob_path")]
    name = lambda d: d.get("final_name") or d.get("model_name") or ""  # noqa: E731
    over = next((d for d in rows if OVERVIEW.search(name(d))), rows[0] if rows else None)
    # "Odometer Reading" first: "Dashboard" is also a damaged-part name (a broken dashboard shows no reading)
    dash = next((d for d in rows if ODO.search(name(d))), None) or next((d for d in rows if DASH.search(name(d))), None)
    return over, dash


_POS = ("units", "tens", "hundreds", "thousands", "ten-thousands", "hundred-thousands", "millions")
DIGITS = {str(n): f"The digit is {n}." for n in range(10)} | {"-": "There is no digit at this position (the reading is shorter)."}


def odo_questions() -> dict:
    return {f"d{i}": {"type": "choice", "criteria": DIGITS, "instructions": (
        "`photo` shows a car's instrument cluster. Find the TOTAL odometer reading (ODO, in km), not the trip meter (TRIP A / TRIP B), "
        f"not the speed, rpm, fuel or clock. What is its {_POS[i]} digit (position {i + 1} from the right)?")} for i in range(ODO_DIGITS)}


def odo_from(ans: dict) -> str | None:
    """The reading from the digit answers, or None when a digit is unsure or the digits do not make one number."""
    got = []
    for i in range(ODO_DIGITS):
        a = (ans or {}).get(f"d{i}") or {}
        c = a.get("choice")
        if c not in DIGITS or not isinstance(a.get("confidence"), (int, float)) or a["confidence"] < ODO_CONF:
            return None
        got.append(c)
    n = 0
    while n < len(got) and got[n] != "-":
        n += 1
    if n == 0 or any(c != "-" for c in got[n:]):  # no units digit, or a digit after a gap
        return None
    num = "".join(reversed(got[:n])).lstrip("0")
    return num or None  # a reading of 0 is no reading


def read_odometer(jev: Jev, raw: bytes, cid: str) -> str | None:
    ref, assets = _asset(_small_jpg(raw))
    num = odo_from(jev.ask({"photo": ref}, odo_questions(), purpose="photo_odometer", case_id=cid or None, assets=assets, model=MODEL).get("answers") or {})
    if not num:
        return None
    q = {"same": {"type": "noul", "instructions": (
        "Does `photo` show a TOTAL odometer (ODO) reading of exactly `odometer` km? A trip meter (TRIP A / B) does not count. "
        "Thousands separators do not matter; any other digit that differs means no.")}}
    a = (jev.ask({"photo": ref, "odometer": num}, q, purpose="photo_odometer_check", case_id=cid or None, assets=assets, model=MODEL)
         .get("answers") or {}).get("same") or {}
    p = a.get("noul") if isinstance(a, dict) else None
    return num if isinstance(p, (int, float)) and not isinstance(p, bool) and p >= ODO_CHECK else None


def _small_jpg(raw: bytes) -> bytes:
    from PIL import Image

    im = Image.open(io.BytesIO(raw))
    im = im.convert("RGB")
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=82)
    return out.getvalue()


def _asset(jpg: bytes) -> tuple[str, dict]:
    ref = str(uuid.uuid4())
    return ref, {ref: {"type": "image", "format": "jpg", "data_base64": base64.b64encode(jpg).decode()}}


def read(jev: Jev | None, case: dict, fetch, *, want: tuple[str, ...] = ("colour", "odometer")) -> dict:
    """{"colour": "Silver", "odometer": "169199"}: each field only when read with confidence (and asked for in `want`)."""
    cid = str(case.get("id") or "")
    kept = _cache.get(cid, {}) if cid else {}  # per field: {"colour": "Silver" | None, ...}; a field whose read failed is not kept
    if cid and all(f in kept for f in want):
        return {f: kept[f] for f in want if kept[f]}
    if jev is None:
        return {}
    want = tuple(f for f in want if f not in kept)
    over, dash = pick_photos(case.get("desk") or [])
    out: dict = {f: kept[f] for f in kept if kept[f]}
    failed = False
    try:
        if dash and "odometer" in want:
            raw = fetch(dash["blob_path"])
            num = read_odometer(jev, raw, cid) if raw else None
            if num:
                out["odometer"] = num
    except Exception:  # noqa: BLE001  (the odometer then goes in as 0 with "check by hand"; the colour is still read)
        failed = True  # not kept: the next run asks again
    try:
        if over and "colour" in want:
            raw = fetch(over["blob_path"])
            if raw:
                ref, assets = _asset(_small_jpg(raw))
                ans = jev.ask({"photo": ref}, {"colour": {"type": "choice", "criteria": COLOURS,
                                                          "instructions": "`photo` shows a car from a motor claim. What is the main body colour of the car?"}},
                              purpose="photo_colour", case_id=cid or None, assets=assets, model=MODEL).get("answers") or {}
                a = ans.get("colour") or {}
                if a.get("choice") in COLOURS and isinstance(a.get("confidence"), (int, float)) and a["confidence"] >= MIN_CONF:
                    out["colour"] = a["choice"]
    except Exception:  # noqa: BLE001  (nothing here may stop a case: the report then stops at colour_unknown for a person)
        if cid and "odometer" in want and not failed:
            _cache.setdefault(cid, {})["odometer"] = out.get("odometer")
        return out
    if cid:
        mine = _cache.setdefault(cid, {})
        for f in want:
            if f == "odometer" and failed:
                continue  # asked again next time
            mine[f] = out.get(f)
    return out
