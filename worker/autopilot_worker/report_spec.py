"""What the Adjuster Report (dsp_estmain, playbook 04) gets for one case. Pure: no page, no database, no network.

Ported from the owner's tools/mrm-bot/build_report.py + reportpar.mjs and playbook 04. The input is what the site's document read stored in
`cases.case_data` (web/src/lib/read-docs.ts, with the Adjuster Report fields of PR #121), the case's workshop, and the photo names of the
desk (where our car was hit). Anything the bundle does not hold and the playbook gives no fixed value for stops with a `SpecError`,
never a guess: a wrong report is worse than a report a person finishes."""

from __future__ import annotations

import re
from datetime import date

from .create_spec import SpecError, date_dmy, hour_of, insurer_of, is_company, _s
from .my_postcode import fix_city, guess_city, postcode_for
from . import my_postcode

DEFAULT_PHONE = "0123456789"  # user rule 2026-08-17: never NOPHONE, a valid MY mobile placeholder

# Merimen's own state spelling (owner 2026-12-09, batch 13 against the data really used): the short name, "Terengganu", never
# "Terengganu Darul Iman". reportpar's SV() matches the option text as a regex, so the short name finds the option either way.
# Kuala Lumpur is "Kuala Lumpur" in formats.json (batches 13/14); Pulau Pinang keeps (Island) / (Mainland).
STATES = {
    "terengganu": "Terengganu", "kedah": "Kedah", "perlis": "Perlis", "pahang": "Pahang",
    "kelantan": "Kelantan", "johor": "Johor", "perak": "Perak", "selangor": "Selangor",
    "negeri sembilan": "Negeri Sembilan", "melaka": "Melaka", "malacca": "Melaka", "sabah": "Sabah", "sarawak": "Sarawak",
    "kuala lumpur": "Kuala Lumpur", "putrajaya": "Wilayah Persekutuan Putrajaya", "labuan": "Wilayah Persekutuan Labuan",
}


def state_name(raw: str) -> str:
    t = _s(raw)
    low = t.lower()
    if not low:
        return ""
    if "pinang" in low or "penang" in low:
        return t if "(" in t else "Pulau Pinang (Island)"  # the reader keeps Island / Mainland when the address says it
    for k, v in STATES.items():
        if low.startswith(k) or low == v.lower() or low.startswith("wilayah persekutuan " + k):
            return v
    return t


def coll_type(d: dict) -> str:
    """Merimen's collision type: the read's own `coll_type` (the second check settles it), else the notes; "Private Vehicle" by default."""
    t = _s(d.get("coll_type"))
    if re.search(r"motor\s*cycle|motosikal", t or _s(d.get("notes")), re.I):
        return "Motor Cycle"
    for word in ("Commercial Vehicle", "Lorry", "Bus"):  # the other collision types batches 13/14 used (formats.json report.collType)
        if t.lower() == word.lower():
            return word
    return "Private Vehicle"


def city_name(raw: str, addr: str = "") -> str:
    """One town. A Merimen city pattern from the read ("Kemaman|Chukai|Cukai", formats.json) becomes the alternative the address prints,
    else its first one: the site's own report filler and the address tail need ONE town (mac_batch turns it back into the pattern)."""
    t = _s(raw)
    if "|" in t:
        alts = [a.strip() for a in t.split("|") if a.strip()]
        t = next((a for a in alts if re.search(r"\b" + re.escape(a) + r"\b", addr or "", re.I)), alts[0] if alts else "")
    return "George Town" if re.fullmatch(r"george\s*town|georgetown", t, re.I) else t


def nric_dob_gender(nric: str, today: date) -> tuple[str, str]:
    """12-digit Malaysian NRIC -> ("dd/mm/yyyy", "Male"/"Female"); anything else ("", "")."""
    n = re.sub(r"[^0-9]", "", nric or "")
    if len(n) != 12:
        return "", ""
    yy, mm, dd = int(n[:2]), int(n[2:4]), int(n[4:6])
    if not (1 <= mm <= 12 and 1 <= dd <= 31):
        return "", ""
    y = 2000 + yy if 2000 + yy <= today.year - 16 else 1900 + yy  # a driver is at least 16
    return f"{dd:02d}/{mm:02d}/{y}", ("Male" if int(n[-1]) % 2 else "Female")


def _dmy_to_date(dmy: str | None) -> date | None:
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})$", dmy or "")
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None
    except ValueError:
        return None


def driving_exp(dob: str, today: date) -> str:
    """playbook 04: driving experience = age - 18 (at least 1). No date of birth: 10, as the owner's script."""
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})$", dob or "")
    if not m:
        return "10"
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    age = today.year - y - ((today.month, today.day) < (mo, d))
    return str(max(1, min(age - 18, 60)))


def phone(raw: str) -> str:
    p = re.sub(r"[^0-9]", "", raw or "")
    if p.startswith("60"):
        p = "0" + p[2:]
    return p if len(p) >= 9 else DEFAULT_PHONE


_FRONT = re.compile(r"\b(front|bonnet|grille|grill|radiator|head\s*lamp|headlamp|fog\s*lamp)\b")
_REAR = re.compile(r"\b(rear|tail|boot|trunk|back\s*door|door\s*back|tailgate)\b")
_SIDE = re.compile(r"\b(door|fender|wing|side|quarter|sill|mirror|lh|rh)\b")


_OVERVIEW = re.compile(r"\bview\b|overview|\bfull\b|number\s*plate")  # playbook 03 photos 1-4 (Front View Right ...): not damage
_DOOR = re.compile(r"\bdoor\b(?<!back door)")


def _direction(name: str) -> str | None:
    """front / rear / side of one damage photo name, None for an overview or a name with no direction. A door (Door Front LH,
    Door Rear RH) is the car's side (playbook 04); only the back door / tailgate is rear."""
    t = (name or "").lower()
    if _OVERVIEW.search(t):
        return None
    if _DOOR.search(t) and not re.search(r"back\s*door|door\s*back|tailgate", t):  # names.json: "Door Back ..." is the tailgate too
        return "side"
    if _FRONT.search(t):
        return "front"
    if _REAR.search(t):
        return "rear"
    if _SIDE.search(t):
        return "side"
    return None


def impact_of(names: list[str]) -> str | None:
    """playbook 04: the circumstances follow where OUR car was hit, read from the photos. The desk names (final, else the model's) are counted:
    front / rear / side words. A clear winner, else None; `resolve_impact` then breaks the tie (plan #178 §3)."""
    score = {"front": 0, "rear": 0, "side": 0}
    for n in names:
        d = _direction(n)
        if d:
            score[d] += 1
    best = sorted(score.items(), key=lambda kv: -kv[1])
    if best[0][1] == 0 or best[0][1] == best[1][1]:
        return None
    # a front corner or side-swipe is "Head to Side" (playbook 04): front with as many side parts is side
    if best[0][0] == "front" and score["side"] >= score["front"] / 2 and score["side"] > 0:
        return "side"
    return best[0][0]


_SAID = (("rear", re.compile(r"\b(rear|belakang|head\s*to\s*rear|from\s*behind)\b", re.I)),
         ("side", re.compile(r"\b(side|sisi|head\s*to\s*side|kiri|kanan)\b", re.I)),
         ("front", re.compile(r"\b(front|depan|head\s*on|hadapan)\b", re.I)))


def _said_impact(d: dict) -> str | None:
    """The impact the police report / loss description states (the keys `step2_run.impact_of` reads), as front / rear / side."""
    for raw in (d.get("impact"), (d.get("police") or {}).get("impact"), (d.get("accident") or {}).get("impact")):
        t = _s(raw).lower()
        if t in LOSS:
            return t
        if re.search(r"front[\s_-]*(left|right|kiri|kanan)", t):  # a front corner is "Head to Side" (playbook 04)
            return "side"
        hits = [k for k, rx in _SAID if rx.search(t)]
        if len(hits) == 1:
            return hits[0]
    return None


def resolve_impact(case_data: dict | None, photo_names: list[str], extras: dict | None = None) -> tuple[str, str]:
    """(impact, guess note) for the report and narrative 500 (plan #178 §3), computed fresh each time, nothing stored.
    Order: the read's own value (extras) -> the police report's impact words -> the photo names (clear winner) -> on a tie,
    the direction of the first damage photo in the naming-desk order -> `side` only when no photo name shows a direction.
    The note is "" when nothing was guessed."""
    ex, d = extras or {}, case_data or {}
    given = _s(ex.get("impact")).lower()
    if given in LOSS:
        return given, ""
    said = _said_impact(d)
    clear = impact_of(photo_names)
    if said:
        return said, (f"impact {said} (police report; the photo names say {clear})" if clear and clear != said else "")
    if clear:
        return clear, ""
    counts = {"front": 0, "rear": 0, "side": 0}
    dirs = [x for x in (_direction(n) for n in photo_names) if x]
    for x in dirs:
        counts[x] += 1
    top = max(counts.values())
    if top == 0:
        return "side", "impact side (no photo name shows where the car was hit)"
    tied = {k for k, v in counts.items() if v == top}
    first = next(x for x in dirs if x in tied)
    return first, f"impact {first} (photo names tie; the first damage photo)"


LOSS = {"front": "Head on collision", "rear": "Head to Rear", "side": "Head to Side"}

# Thatcham labour type (ddlbLABTYPE) from the RC body type (playbook 04)
def labour_rx(body: str) -> str | None:
    b = (body or "").lower()
    if re.search(r"mpv|multi\s*purpose|van", b):
        return "MPV"
    if re.search(r"pick\s*-?\s*up|double\s*cab|d/c|4x4|suv|wagon|estate", b):  # before the door counts: "5 Dr SUV" is an SUV (review r5)
        return "4X4|SUV|ESTATE|PICK"
    if re.search(r"3\s*d(?:r|oor)?\b.*hatch|three\s*door", b):
        return "3 DR HATCH"
    if re.search(r"hatch|5\s*d|five\s*door", b):  # RC "4 Dr Hatch" (Myvi) is a five-door hatch in Thatcham terms
        return "5 DR HATCH"
    if re.search(r"saloon|sedan|4\s*d|four\s*door", b):
        return "4 DR|SALOON"
    if re.search(r"pick\s*up|pickup|double\s*cab|d/c|4x4|suv|wagon|estate", b):
        return "4X4|SUV|ESTATE|PICK"
    return None


# RC body type "MOTOKAR" (just "car") says nothing: the labour type then comes from the model (owner 2026-11-28: never stop to ask)
_MODEL_LABOUR = (
    (r"alza|aruz|avanza|exora|ertiga|innova|serena|stream|odyssey|estima|alphard|vellfire|freed|br-?v|staria|starex|hiace|vito|v-class|caddy|carnival|rush", "MPV"),
    (r"hilux|navara|triton|ranger|d-?max|bt-?50|ativa|x50|x70|x90|cr-?v|hr-?v|cx-?[3589]|rav4|fortuner|harrier|corolla\s*cross|x-?trail|outlander|asx|sportage|tucson|seltos|forester|xv|land\s*cruiser|prado|pajero|vitara|kicks|wr-?v|santa\s*fe|sorento|ecosport|kona|venue|t-?cross|tiguan|q[357]\b|x[1-7]\b|glc|gla|glb|gle", "4X4|SUV|ESTATE|PICK"),
    (r"myvi|axia|kancil|kelisa|viva|kenari|iriz|savvy|satria|compact|jazz|brio|yaris|swift|picanto|mazda\s*2|i10|i20|march|note|polo|fiesta|golf|mini|celerio|ignis|wira\s*aeroback|persona\s*elegance|saga\s*flx|saga\s*blm\s*hatch", "5 DR HATCH"),
    (r"bezza|saga|persona|preve|wira|waja|inspira|perdana|s70|city|civic|accord|vios|camry|corolla|altis|almera|sylphy|teana|elantra|sonata|accent|cerato|k5|optima|lancer|attrage|mazda\s*[36]|3\s*series|5\s*series|c-?class|e-?class|a-?class\s*sedan|jetta|passat|ciaz|city\s*hatch", "4 DR|SALOON"),
)


def _labour_in_model(m: str) -> str | None:
    """A body named inside a model text, whole words only (review r4): labour_rx is written for the RC body-type field, and on a
    model text its loose "van" / "5 d" / "4 d" read ADVANCE as MPV and a "D/C 4 DR" pick-up as a saloon. Pick-up words first."""
    if re.search(r"pick\s*-?\s*up|double\s*cab|\bd/c\b|\b4x4\b|\bsuv\b|\bwagon\b|\bestate\b", m):
        return "4X4|SUV|ESTATE|PICK"
    if re.search(r"\bmpv\b|multi\s*purpose|\b(mini)?van\b", m):
        return "MPV"
    if re.search(r"\b3\s*d(?:r|oors?)\b.*hatch|three\s*door", m):
        return "3 DR HATCH"
    if re.search(r"hatch|\b5\s*d(?:r|oors?)\b|five\s*door", m):
        return "5 DR HATCH"
    if re.search(r"saloon|sedan|\b4\s*d(?:r|oors?)\b|four\s*door", m):
        return "4 DR|SALOON"
    return None


def labour_from_model(model: str) -> str | None:
    m = (model or "").lower()
    if not m:
        return None
    hit = _labour_in_model(m)  # a model text that names the body ("Myvi 2011 On 5 Dr Hatch") wins
    if hit:
        return hit
    for rx, lab in _MODEL_LABOUR:
        if re.search(rx, m):
            return lab
    return None


def inspect_at_of(workshop: dict) -> tuple[str, bool]:
    """playbook 04: Inspected At = the workshop's name AND address, e.g. "Bengkel Kereta Sinar Gemilang, Kemaman" (owner 2026-11-29, DCD4004 had
    only "Bengkel Kereta Sinar Gemilang (HQ)"). From an address stored with the workshop, else the name + town Merimen's Lookup row showed
    when the case was made (`place`), else the name alone. Never a "(HQ)" tag. -> (text, has a town or address)."""
    name, addr, place = _s(workshop.get("name")), _s(workshop.get("address")), _s(workshop.get("place"))
    from .merimen_create import norm, strip_hq

    bare = strip_hq(name) or name
    if addr:
        return f"{bare}, {addr}", True
    # the Lookup row stored when the case was made: only while it is still this workshop (the case's workshop may have changed since)
    # the caller passes a place only for the workshop the case was made with (FOR_WS tag); the whole-word rule of pick_workshop_row on top
    if place and norm(bare) and f" {norm(bare)} " in f" {norm(place.rsplit(',', 1)[0])} ":
        return place, True
    # owner 2026-11-30 (NCH5773, same miss as DCD4004): the Mac batch scripts make the case (no Lookup row is kept), so the town of
    # the workshops playbook 02 lists comes from that table
    town = next((t for k, t in KNOWN_TOWNS if re.search(k, bare, re.I)), "")
    if town:
        return f"{bare}, {town}", True
    return bare, False


# playbook 02 "Workshop": the Lookup row's town for each workshop the user works with
KNOWN_TOWNS = (
    (r"\bbengkel kereta sinar gemilang\b", "Kemaman"),
    (r"\bextreme auto car care\b", "Kuantan"),
    (r"\blee kean hin\b", "George Town"),
    (r"\bvp air ?bresh\b", "Kuala Lumpur"),
)


# a space is a thousands mark only when the 3-digit group ends the number ("169 199 km"; "199 345.6" is two numbers)
ODO_RE = r"\d{1,3}(?:[,.]\d{3})+(?![\d])|\d{1,3}(?: \d{3})+(?![\d.,])|\d+"


def odo_number(text: str) -> str:
    """The FIRST number only, whole km: thousands marks only between 3-digit groups ("169,199", "169.199", "169 199"; "199 345.6" -> 199, see ODO_RE), decimals and anything
    after the number dropped ("169199.5km" -> 169199; a trip figure is never glued on). '' when there is none (or 0)."""
    m = re.search(ODO_RE, text or "")
    return re.sub(r"[^0-9]", "", m.group(0) if m else "").lstrip("0")


ADDR_KEYS = ("addr", "state", "city", "postcode", "cityGuessed", "pcGuessed")


def _key(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def address_set(report: dict, policy: dict) -> tuple[dict, list[str]]:
    """playbook 04: the at-fault police report's address (`report`, from _person) first, the policy's (`policy`) only to fill what the report
    lacks. Street: the report's, else the policy's. Town (state, city, postcode): from the street's own source when it has state AND city,
    else from the other one. Each policy part is said on the case. Never a real street replaced by "-", never an empty town when one source has it."""
    has_street = lambda x: x["addr"] not in ("", "-")  # noqa: E731
    # a city read off the source's own street or postcode is its town; only the state-capital guess is no town
    has_town = lambda x: bool(x["state"] and x["city"] and x["cityGuessed"] != "state")  # noqa: E731
    street = report if has_street(report) or not has_street(policy) else policy  # street and town are chosen apart:
    # the report's town wins even when its street is missing; the policy's town only when the report has none, and never across states
    same_state = not report["state"] or not policy["state"] or report["state"] == policy["state"]
    report_city = bool(report["city"]) and report["cityGuessed"] != "state"  # a city with no state is still the report's town
    town = report if has_town(report) or report_city or not has_town(policy) or not same_state else policy
    out = {"addr": street["addr"]} | {k: town[k] for k in ADDR_KEYS if k != "addr"}
    same_town = town is report and report["city"] and _key(report["city"]) == _key(policy["city"])
    borrowed = []
    if same_town and not out["state"] and policy["state"]:  # the report names the town but not its state: the policy's state for that SAME town
        out["state"] = policy["state"]
        borrowed.append("state")
    if same_town and (not out["postcode"] or out["pcGuessed"]) and policy["postcode"] and not policy["pcGuessed"]:  # a real one beats a main-postcode guess
        out["postcode"], out["pcGuessed"] = policy["postcode"], ""
        borrowed.append("postcode")
    if town is not street and out["cityGuessed"] == "address":  # that note speaks of the other source's street; a postcode / town guess stays
        out["cityGuessed"] = ""
    notes = []
    if street is policy:
        notes.append("insured street from the policy (the at-fault police report gives no street)")
    if town is policy:
        notes.append("insured town from the policy (the at-fault police report gives no town): check it")
    if borrowed:
        notes.append(f"insured {' and '.join(borrowed)} from the policy (same town, the at-fault police report gives none): check it")
    return out, notes


_AREA_STOP = {"jalan", "jln", "lorong", "lebuh", "persiaran", "kampung", "kg", "taman", "tmn", "batu", "kilometer", "bandar", "pekan", "simpang",
              "lebuhraya", "highway", "depan", "berhampiran", "bertentangan", "hadapan", "dekat", "arah", "dari", "ke", "dan", "kuala", "bukit", "sungai", "sg",
              # review r6: state names and common street words are shared by places far apart (an address always ends with its state)
              "johor", "kedah", "kelantan", "melaka", "malacca", "negeri", "sembilan", "pahang", "perak", "perlis", "pinang", "penang", "pulau",
              "sabah", "sarawak", "selangor", "terengganu", "lumpur", "putrajaya", "labuan", "wilayah", "persekutuan", "darul", "ehsan", "makmur",
              "takzim", "aman", "naim", "ridzuan", "khusus", "iman", "raya", "baru", "besar", "jaya", "lama", "utama", "indah", "kota", "timur",
              "barat", "utara", "selatan", "tengah", "seksyen", "section"}


def _area_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", (text or "").lower()) if w not in _AREA_STOP}


def loss_postcode_pick(place: str, printed: str, party_addrs: list[str], office_pc: str, city: str, state: str) -> tuple[str, str]:
    """(postcode, where it came from), the first source found wins (owner 2026-12-09, batch 13): (a) printed with the accident place;
    (b) the postcode of a party's address in the same village / area as the place; (c) the postcode of the investigating police office;
    (d) the main postcode of the loss town (my_postcode). "" only when none of them knows one."""
    pc = (re.search(r"\b\d{5}\b", printed or "") or [""])[0]
    if pc:
        return pc, "printed with the accident place"
    words = _area_words(place)
    if words:
        for addr in party_addrs:
            pc_a = my_postcode.address_postcode(addr or "")  # review r13: the address's own postcode, never a lot number
            m = [pc_a] if pc_a else None
            got = my_postcode.lookup(m[0]) if m else None
            if state and got and my_postcode._area(got[1]) != my_postcode._area(state):  # r15: KL / Selangor / Putrajaya as one
                continue  # review r6: a party living in another state is never "the same area"
            if m and words & _area_words(re.sub(r"\b\d{5}\b", " ", addr)):
                return m[0], "a party's address in the same area as the accident place"
    pc = (re.search(r"\b\d{5}\b", office_pc or "") or [""])[0]
    if pc:
        return pc, "the investigating police office"
    pc = postcode_for(city, state) if city else ""
    return (pc, f"main postcode of {city}") if pc else ("", "")


def _acc_place(place: str, state: str, town: str = "", area: str = "") -> str:
    """The accident place as the Mac data holds it: "<Tempat Kejadian as written>, [<village / area the police statements name>,] <TOWN>, <STATE>" in
    capitals (batch 13): FOUR parts when a statement names the area (and the place does not already say it), else three. The town (the loss
    city) and the state are added when the text does not end with them already."""
    t = re.sub(r"\s+", " ", place).strip().rstrip(",").upper()
    if not t:
        return ""
    st = state_name(state).upper()
    tw = re.sub(r"\s+", " ", town or "").strip().upper()
    ar = re.sub(r"\s+", " ", area or "").strip().strip(",").upper()
    body = re.sub(r",\s*" + re.escape(st) + r"$", "", t) if st else t
    if body == st:
        body = ""
    if tw and not re.search(r"(^|,\s*)" + re.escape(tw) + r"$", body):
        if ar and ar != tw and ar not in body and not re.search(re.escape(ar) + r"$", tw):
            body += f", {ar}"
        body += f", {tw}"
    elif ar and ar not in body:
        body = re.sub(r",\s*" + re.escape(tw) + r"$", "", body) + f", {ar}" + (f", {tw}" if tw else "")
    return body + (f", {st}" if st else "")


def _full_addr(addr: str, postcode: str, city: str, state: str) -> str:
    """The address as printed, ending ", <postcode> <TOWN>, <STATE>" (step1_example.json). What the print lacks is added: no postcode -> the
    town's postcode the code knows, no town -> the town of the postcode, no state -> the state. The street / village / taman part before the
    postcode is never touched (a town or state already at the end is not said twice)."""
    a = re.sub(r"\s+", " ", addr).strip().rstrip(",")
    if not a or a == "-" or not postcode:
        return addr or "-"
    if postcode in a:
        head, tail = a.rsplit(postcode, 1)
        head = head.rstrip(" ,")
        rest = tail.strip(" ,")
        for t in (city, state, city):  # what follows the postcode: the printed town and state, either order
            if t:
                rest = re.sub(r",?\s*" + re.escape(t) + r"\s*$", "", rest, flags=re.I).strip(" ,")
        if rest:  # the print has its own words after the postcode (e.g. a second place name): keep them, only add a missing state
            low = tail.lower()
            return a if (not state or state.lower() in low) else f"{a}, {state}"
        low = tail.lower()
        no_city = low.replace(city.lower(), " ") if city else low  # "Terengganu" inside "Kuala Terengganu" is the town, not the state
        if not (city or state) or ((not city or city.lower() in low) and (not state or state.lower() in no_city)):
            return a  # the print already ends with its town and state
        return f"{head}, {postcode} {city.upper()}, {state}".replace(" ,", ",").strip(", ") if head else f"{postcode} {city.upper()}, {state}".strip(", ")
    for tail in (state, city):
        if tail:
            a = re.sub(r",?\s*" + re.escape(tail) + r"\s*$", "", a, flags=re.I)
    return f"{a}, {postcode} {city.upper()}, {state}".replace(" ,", ",").strip(", ") if city or state else f"{a}, {postcode}"


def _person(p: dict | None, today: date) -> dict:
    p = p or {}
    nric = _s(p.get("nric"))
    dob = date_dmy(_s(p.get("dob"))) or ""
    gender = _s(p.get("gender")).title()
    ndob, ngender = nric_dob_gender(nric, today)
    dob = dob or ndob
    gender = gender if gender in ("Male", "Female") else ngender
    passport = bool(re.search(r"[A-Za-z]", nric)) and not is_company(_s(p.get("name")))
    addr, state = _s(p.get("address")), state_name(_s(p.get("state")))
    city = city_name(_s(p.get("city")), addr)
    postcode = (re.search(r"\b\d{5}\b", _s(p.get("postcode"))) or [""])[0] or my_postcode.address_postcode(addr, state)  # r13: never a lot number
    guessed = ""
    if not city and (addr or postcode):  # owner 2026-11-28: never stop on a missing city; the guess is said on the case
        city, state, guessed = guess_city(postcode=postcode, state=state, address=addr)
        state = state_name(state)
    elif city and not state:  # "21300 Kuala Terengganu" with no state: the town's own state (never another source's), said on the case
        # the city alone, else the postcode: a street named after another town ("Jalan Kuala Lumpur") never gives the state
        state = state_name(guess_city(postcode="", state="", address=city)[1] or (guess_city(postcode=postcode, state="", address=postcode)[1] if postcode else ""))
        guessed = "town" if state else ""
    if city and postcode:  # the reader's city is a shorter form of the postcode's town ("TERENGGANU" for "KUALA TERENGGANU"): the town, so the address and the city field agree
        fixed, how = fix_city(city, postcode, state)
        if how == "short form":
            guessed, city = f"postcode, the read said {city}", fixed
    pc_guessed = ""
    if not postcode and city:  # Merimen requires the postcode too: the town's main one, said on the case
        postcode = postcode_for(city, state)
        pc_guessed = postcode and f"postcode {postcode} (main postcode of {city})"
    return {"name": _s(p.get("name")).upper(), "nric": nric, "idType": "Passport" if passport else "NRIC", "dob": dob, "gender": gender,
            "addr": _full_addr(addr, postcode, city, state), "state": state, "city": city,
            "postcode": postcode, "phone": phone(_s(p.get("phone"))), "cityGuessed": guessed, "pcGuessed": pc_guessed}


def build_report(case_data: dict | None, *, case_id: str, ext_id: str, workshop: dict | None, photo_names: list[str], extras: dict | None = None,
                 today: date | None = None) -> dict:
    """The report JSON reportpar.mjs reads (same keys), for one case. `extras` may carry what only a photo shows: colour, odometer;
    `no_colour_ok`: go on without a colour (reportpar.mjs then leaves the field alone)."""
    d = case_data or {}
    # owner 2026-12-09: driving experience = full years of age ON THE ACCIDENT DATE - 18 (not on the day the report is built)
    today = today or _dmy_to_date(date_dmy(_s((d.get("police") or {}).get("accident_datetime")))) or date.today()
    ex = extras or {}
    if not case_id or not ext_id:
        raise SpecError("no_case", "the Merimen case id or ext id is not stored")
    if not workshop or not _s(workshop.get("name")):
        raise SpecError("workshop_missing", "the case's workshop has no name")
    veh = d.get("client_vehicle") or {}
    police = d.get("police") or {}
    af = d.get("at_fault") or {}
    drv = af.get("driver") or af.get("owner")
    own = af.get("owner") if _s((af.get("owner") or {}).get("name")) else drv
    claimant = _person(veh.get("owner"), today)
    cd_phone = phone(_s((d.get("client_driver") or {}).get("phone")))
    if claimant["phone"] == DEFAULT_PHONE and cd_phone != DEFAULT_PHONE:  # the owner's phone not read: the one in our client's police report (batch 13)
        claimant["phone"] = cd_phone
    clm_driver = _person(d.get("client_driver"), today) if _s((d.get("client_driver") or {}).get("name")) else dict(claimant)
    ins_driver = _person(drv, today)
    insured = _person(own, today)
    # playbook 04 (owner 2026-11-29, DCD4004): the Insured AND the Insured Driver take the address of the at-fault DRIVER's police report,
    # never the policy's address (that one was Cyberjaya, the police report said Kuala Terengganu). One set for both of them
    insured_addr, addr_notes = address_set(ins_driver, insured)
    insured.update(insured_addr)
    ins_driver.update(insured_addr)
    loss_state, loss_city = state_name(_s(police.get("loss_state"))), city_name(_s(police.get("loss_city")), _s(police.get("place")))
    loss_pc = (re.search(r"\b\d{5}\b", _s(police.get("loss_postcode"))) or [""])[0]
    loss_pc_from = "printed with the accident place" if loss_pc else ""
    loss_guessed = ""
    if not loss_city and (loss_pc or _s(police.get("place"))):
        loss_city, loss_state, loss_guessed = guess_city(postcode=loss_pc, state=loss_state, address=_s(police.get("place")))
        loss_state = state_name(loss_state)
    parties = [("at-fault driver", ins_driver), ("claimant", claimant), ("claimant driver", clm_driver)]  # the insured shares the driver's set
    guessed = [f"{who} state {p['state']} (from the town {p['city']})" if p["cityGuessed"] == "town" else
               f"{who} city {p['city']} (from the {p['cityGuessed']})" for who, p in parties if p.get("cityGuessed")]
    guessed += addr_notes
    if "jpj_log_book_no" in veh and not _s(veh.get("jpj_log_book_no")):  # the RC's top-right code may be cut at the scan edge: "-" and said on the case
        guessed.append("JPJ log book code not read (top-right corner of the RC may be cut at the scan edge)")
    if loss_guessed:
        guessed.append(f"accident city {loss_city} (from the {loss_guessed})")
    if not loss_pc:  # DCD4004: "KM 362.8 LPT2", Dungun, no postcode; Merimen refuses an empty sleAPcode. Sources in order, the first found wins
        loss_pc, loss_pc_from = loss_postcode_pick(_s(police.get("place")) + " " + _s(police.get("area")), "", [_s(p.get("addr")) for p in (ins_driver, claimant, clm_driver)],
                                                   _s(police.get("office_postcode")), loss_city, loss_state)
        if loss_pc:
            guessed.append(f"accident postcode {loss_pc} (from {loss_pc_from})")
    if loss_pc and loss_city and (loss_pc_from.startswith("printed") or loss_pc_from.startswith("a party's address")):
        # the accident town is checked only against a postcode that belongs to the place (not the office's or the town's own main postcode)
        fixed, how = fix_city(loss_city, loss_pc, loss_state)
        if how == "short form":
            guessed.append(f"accident city {fixed} (from the postcode; the read said {loss_city})")
            loss_city = fixed
    guessed += [f"{who} {p['pcGuessed']}" for who, p in parties if p.get("pcGuessed")]
    miss = [k for k, v in (
        ("police report no", _s(police.get("report_no")).replace(" ", "")),
        ("police report date", date_dmy(_s(police.get("report_datetime"))) or date_dmy(_s(police.get("accident_datetime")))),
        ("accident place", _s(police.get("place"))),
        ("accident state", loss_state), ("accident city", loss_city),
        ("at-fault driver name", ins_driver["name"]), ("at-fault driver NRIC", ins_driver["nric"]),
        ("claimant name", claimant["name"]), ("claimant NRIC", claimant["nric"]),
        ("claimant state", claimant["state"]), ("claimant city", claimant["city"]),
        ("at-fault state", ins_driver["state"]), ("at-fault city", ins_driver["city"]),
        ("engine no", _s(veh.get("engine_no"))), ("JPJ registration date", date_dmy(_s(veh.get("registration_date")))),
        ("cc", (re.search(r"\d{3,5}", _s(veh.get("cc")).replace(",", "")) or [""])[0]),
    ) if not v]
    if miss:
        raise SpecError("missing_data", ", ".join(miss))
    impact, impact_guess = resolve_impact(d, photo_names, ex)  # plan #178 §3: never a stop, a guess is said in the report line
    lab = labour_rx(_s(veh.get("body_type")))
    lab_guessed = ""
    if lab is None:  # RC "MOTOKAR" (DCD4004): from the model; a model we do not know is taken as a saloon and said on the case
        lab = labour_from_model(_s(veh.get("model")))
        lab_guessed = f"labour type {lab} (from the model)" if lab else "labour type 4 DR|SALOON (body type and model unknown)"
        lab = lab or "4 DR|SALOON"
    colour = _s(ex.get("colour")) or _s(veh.get("colour"))
    if not colour and not ex.get("no_colour_ok"):  # no answer at all (the reader is down): the job tries again like any passing failure (plan #178 §3)
        raise SpecError("colour_unknown", "the car colour comes from the photos and Jev gave no answer")
    conf = ex.get("colour_conf")
    colour_guess = "" if _s(veh.get("colour")) else "colour left empty (could not be read from the photos: check it)" if not colour else (
        f"colour {colour} (from the photo, Jev {float(conf):.0%} sure)" if isinstance(conf, (int, float)) and not isinstance(conf, bool)
        else f"colour {colour} (from the photo)")
    # whole km: decimals after a point ("169199.5", "169,199.50 km") are cut; a point before 3 digits ("169.199") is a thousands mark
    odo_raw = _s(str(ex.get("odometer") or veh.get("odometer") or ""))
    odo = odo_number(odo_raw)
    m_odo = re.search(ODO_RE, odo_raw)
    if odo and m_odo and re.search(r"\d", re.sub(r"^[.,]\d+", "", odo_raw[m_odo.end():])):  # a decimal tail is fine, a second number is not
        guessed.append(f"odometer {odo} (the reading holds another number too: check it)")
    if not odo:  # playbook 04: 0 ONLY when the dashboard photo is really unreadable, and then a person looks (owner 2026-11-29, DCD4004)
        guessed.append("odometer 0 (no reading from the dashboard photo: check it)")
    pol = af.get("policy") or {}
    coid = (insurer_of(_s(pol.get("insurer"))) or ("", ""))[1]
    takaful_my = coid == "72"
    rep_dt = _s(police.get("report_datetime"))
    band = hour_of(rep_dt)
    if band is None:  # the owner's script: two hours after the accident, at most 22:00
        acc = hour_of(_s(police.get("accident_datetime")))
        band = f"{min(int(acc) + 2, 22):02d}" if acc is not None else None
    if band is None:
        raise SpecError("missing_data", "police report time")
    station = _s(police.get("station"))
    rn = _s(police.get("report_no")).upper().strip()
    # keep the spaces of a multi-word town when the report number has them ("TRAFIK KUALA TERENGGANU/..."); the reader writes it without spaces otherwise
    town = re.sub(r"^TRAFIK\s*", "", (re.match(r"([A-Z ]+?)\s*/", rn) or ["", ""])[1] or "").strip()
    year = (re.search(r"(?:19|20)\d{2}", _s(veh.get("year_body"))) or [(date_dmy(_s(veh.get("registration_date"))) or "")[-4:]])[0]
    inspect_at, has_town = inspect_at_of(workshop)
    if not has_town:
        guessed.append("Inspected At: add the workshop's town")
    out = {
        "cid": str(case_id), "extid": str(ext_id), "TL": "Yes" if d.get("total_loss") else "No", "adjFile": f"EXT/{case_id}/TP",
        "reserve": "10000.00", "repdays": "25", "inspectAt": inspect_at,
        "police": _s(police.get("report_no")).replace(" ", "").upper(),
        "policeDate": date_dmy(rep_dt) or date_dmy(_s(police.get("accident_datetime"))) or "",
        "policeTimeBand": band,
        "policeStation": station or (f"TRAFIK {town.upper()}" if town else ""),
        "stationGuessed": not station,
        "damType": "THIRD PARTY PROPERTY DAMAGE" if takaful_my else "Collision",
        "collType": coll_type(d),
        "lossDescCat": LOSS[impact], "impact": impact,
        "lossSelect": "Collision" if takaful_my else "",
        "accPlace": _acc_place(_s(police.get("place")), loss_state, loss_city, _s(police.get("area"))), "lossState": loss_state, "lossCity": loss_city,
        "lossPostcode": loss_pc, "cityGuessed": guessed + [g for g in (lab_guessed, impact_guess, colour_guess) if g],
        "isCompanyInsured": is_company(insured["name"]),
        "insured": insured,
        "insDriver": {**ins_driver, "exp": driving_exp(ins_driver["dob"], today)},
        "claimant": {**claimant, "isCompany": is_company(claimant["name"])},
        "clmDriver": {**clm_driver, "exp": driving_exp(clm_driver["dob"], today)},
        "veh": {"eng": _s(veh.get("engine_no")).upper(), "jpjLogbook": _s(veh.get("jpj_log_book_no")) or "-",
                "jpjReg": date_dmy(_s(veh.get("registration_date"))) or "", "manYear": year,
                "cc": (re.search(r"\d{3,5}", _s(veh.get("cc")).replace(",", "")) or [""])[0],
                "assembly": veh.get("assembly_type") or "Locally Assembled", "colour": colour, "odo": odo or "0", "labour": lab,
                # read from the RC / photos (owner 2026-12-09); "" = not read, the script keeps its old default (Petrol / Private)
                "fuel": _s(veh.get("fuel")), "vehClass": _s(veh.get("veh_class")), "roadTax": date_dmy(_s(veh.get("road_tax_expiry"))) or ""},
    }
    return out
