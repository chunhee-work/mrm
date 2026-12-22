"""Car colour for the Adjuster Report, read by Jev from one of the case's own photos.

Owner decision 2026-11-27 (option A: the reader extracts the report fields from documents AND photos, extra AI cost accepted; playbook 04:
the colour is what the photo shows). ONE overview photo per case is sent.

Odometer (owner 2026-11-29, DCD4004 was left at 0 while the dashboard photo read 169,199 km): the dashboard photo is sent too. Jev answers
choices, not free numbers, so it is asked digit by digit (one choice per position, counted from the right), then asked once more whether
the photo shows exactly that total. Only a reading that passes both is used; anything else leaves the odometer out (the report then puts
0 and says "check by hand", playbook 04: 0 only when it is really unreadable).

Results are kept for this process so repeated dry runs do not pay again. Colour (plan #178 §3, owner 2026-11-29: the worker stops only
for a missing document and 「完成」): Jev's top answer is used at any confidence and returned with it (`colour_conf`), so the report line
says how sure Jev was. No answer at all (an error, Jev off) returns no colour; a final answer with no colour on the list, or no stored
photo, also sets colour_final (asking Jev again cannot help). mac_phase then has a second reader look at up to COLOUR_PHOTOS photos, and
a colour no photo shows is left empty and said on the case: never a stop (owner 2026-12-22)."""

from __future__ import annotations

import base64
import io
import re
import uuid

from .jev import Jev

MODEL = "jev-preview"  # image questions need the preview model (same as jev_pages)
ODO_CONF = 0.6  # each digit
ODO_CHECK = 0.8  # the yes/no check of the whole reading
ODO_DIGITS = 7  # 9,999,999 km is more than any car; positions with no digit answer "-"
MAX_SIDE = 1600
COLOURS = {c: f"The car body is {c.lower()}." for c in (
    "White", "Black", "Silver", "Grey", "Red", "Maroon", "Blue", "Green", "Brown", "Gold", "Beige", "Yellow", "Orange", "Purple")}

_cache: dict[str, dict] = {}

OVERVIEW = re.compile(r"overview|full|front\s*view|rear\s*view|view|45|plate|number\s*plate|whole", re.I)
WHOLE = re.compile(r"^(general view|front view|rear view|fr(on)?t full view|rear full view|front end view|rear end view)\b|overview|whole|45", re.I)
NOT_BODY = re.compile(r"interior|inner|suspension|undercarriage|tread\s*plate|plate|lamp|holder|engine|chassis|closed view", re.I)
ODO = re.compile(r"odo|mileage", re.I)
COLOUR_PHOTOS = 3  # the second reader looks at this many at once


def _name(d: dict) -> str:
    return d.get("final_name") or d.get("model_name") or ""


def _overviews(rows: list[dict]) -> list[dict]:
    """The photos whose name says they show the car's body, the whole-car names first (Front View Left, General View Rear RH, ...).
    review r4: "Interior View", "Front Suspension View", "Bumper Rear Treadplate", "Front Number Plate" also match OVERVIEW and show no
    body colour."""
    body = [d for d in rows if not NOT_BODY.search(_name(d))]
    whole = [d for d in body if WHOLE.search(_name(d))]
    return whole + [d for d in body if OVERVIEW.search(_name(d)) and d not in whole]


def colour_photos(desk: list[dict]) -> list[dict]:
    """The photos for the second colour reader: the overview photos, then any photo that is not a close-up without body paint."""
    rows = [d for d in desk or [] if d.get("blob_path")]
    over = _overviews(rows)
    return (over + [d for d in rows if d not in over and not NOT_BODY.search(_name(d)) and not ODO.search(_name(d))])[:COLOUR_PHOTOS]


def pick_photos(desk: list[dict]) -> tuple[dict | None, dict | None]:
    """(overview photo, dashboard photo) from the desk rows. Overview: a name that says so, else the first photo."""
    rows = [d for d in desk or [] if d.get("blob_path")]
    over = (_overviews(rows) or rows or [None])[0]
    # only "Odometer Reading" (playbook 03's name for it): "Dashboard" / "Meter" are also damaged-part names (a broken dashboard shows
    # no reading, and 8 Jev questions on it are wasted); no odometer photo -> 0 with the "check it" note
    dash = next((d for d in rows if ODO.search(_name(d))), None)
    return over, dash


_POS = ("units", "tens", "hundreds", "thousands", "ten-thousands", "hundred-thousands", "millions")
DIGITS = {str(n): f"The digit is {n}." for n in range(10)} | {"-": "There is no digit at this position (the reading is shorter)."}


def odo_questions() -> dict:
    return {f"d{i}": {"type": "choice", "criteria": DIGITS, "instructions": (
        "`photo` shows a car's instrument cluster. Find the TOTAL odometer reading (ODO, in km), not the trip meter (TRIP A / TRIP B), "
        "not the speed, rpm, fuel or clock. "
        "Whole km only: if the odometer shows a tenths digit (a last digit after a decimal point, or in a different colour or box), leave it out "
        f"and count from the whole-km units digit. What is its {_POS[i]} digit (position {i + 1} from the right)?")} for i in range(ODO_DIGITS)}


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


def read_odometer(jev: Jev, raw: bytes, cid: str, memo: dict | None = None, key=None) -> str | None:
    """`memo[key]` keeps the digits read for this photo: when the yes/no check errors (timeout), the next read asks only the check again,
    never the 7 paid digit questions. A check that answers "no" is a real answer and is kept as the result (no re-ask in this process)."""
    ref, assets = _asset(_small_jpg(raw))
    num = memo.get(key) if memo is not None else None
    if not num:
        num = odo_from(jev.ask({"photo": ref}, odo_questions(), purpose="photo_odometer", case_id=cid or None, assets=assets, model=MODEL).get("answers") or {})
        if num and memo is not None:
            memo[key] = num
    if not num:
        return None
    q = {"same": {"type": "noul", "instructions": (
        "Does `photo` show a TOTAL odometer (ODO) reading of exactly `odometer` km? A trip meter (TRIP A / B) does not count. "
        "Thousands separators do not matter, and a tenths digit after the whole km (decimal point, other colour or box) is ignored; "
        "any other digit that differs means no.")}}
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
    """{"colour": "Silver", "colour_conf": 0.42, "odometer": "169199"}: only fields in `want`; the colour is Jev's top answer at any
    confidence, the odometer only when read with confidence. Per field and per PHOTO, only
    a real Jev answer is kept for this process (sure or not): another photo (renamed on the desk) is asked again, and no photo, an empty
    fetch or an error is asked again next time."""
    cid = str(case.get("id") or "")
    kept = _cache.setdefault(cid, {}) if cid else {}
    over, dash = pick_photos(case.get("desk") or [])
    src = {"odometer": dash, "colour": over}
    have: dict = {}
    final = False  # colour: a retry cannot help (Jev answered with no colour of the list, or there is no photo)
    for f in want:
        d = src.get(f)
        k = (f, (d or {}).get("blob_path"))
        if d and k in kept:
            have[f] = kept[k]
            continue
        if f == "colour" and not d and (case.get("desk") or []):
            final = True  # no photo to read: asking again cannot help
        if jev is None or not d:
            continue
        try:
            raw = fetch(d["blob_path"])
            if not raw:
                continue
            if f == "odometer":
                val = read_odometer(jev, raw, cid, kept if cid else None, ("odometer_digits", d["blob_path"]))
            else:
                ref, assets = _asset(_small_jpg(raw))
                ans = jev.ask({"photo": ref}, {"colour": {"type": "choice", "criteria": COLOURS,
                                                          "instructions": "`photo` shows a car from a motor claim. What is the main body colour of the car?"}},
                              purpose="photo_colour", case_id=cid or None, assets=assets, model=MODEL).get("answers") or {}
                a = ans.get("colour") or {}
                conf = a.get("confidence")
                val = (a["choice"] if a.get("choice") in COLOURS else None,
                       float(conf) if isinstance(conf, (int, float)) and not isinstance(conf, bool) else None)  # a real answer, kept
        except Exception:  # noqa: BLE001  (nothing here may stop a case: no colour -> the second reader; odometer 0 + check by hand)
            continue
        if cid:
            kept[k] = val
        have[f] = val
    out = {f: v for f, v in have.items() if v and f != "colour"}
    if have.get("colour"):
        choice, conf = have["colour"]
        if choice:
            out["colour"] = choice
            if conf is not None:
                out["colour_conf"] = conf
        else:
            final = True  # Jev answered, but with no colour of the list: the same photo gives the same answer
    if final:
        out["colour_final"] = True
    return out
