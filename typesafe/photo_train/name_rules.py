"""The shop's naming rules on the photo model's names: ONE copy, used by tools/naming-desk/naming.py build (owner's Mac) and by the
worker (worker/autopilot_worker/photos.apply_name_rules). Add a new rule here, not in either caller (2026-11-28).

rows: one dict per photo of a case, in shooting order: {"name": str, "conf": float, "alts": [str, ...]} (name and alts already
through case_report's first pick). apply_case changes them in place and returns a list of log lines.
"""
import json
import os
import re

FIX = {"ENGINEVIEW": "Engine Compartment", "FRT GENERAL VIEW": "Front View"}   # old training spellings (case_report.py)

# the badge brands and the Rear Lamp rule are also applied by the website (web/src/lib/photos/order-rules.ts) from
# playbook/photo-rules.json; read them from that same file (the worker image has its copy in autopilot_worker/playbook/)
_HERE = os.path.dirname(os.path.abspath(__file__))
_RULES_JSON = next((p for p in (os.path.join(_HERE, "..", "..", "playbook", "photo-rules.json"),
                                os.path.join(_HERE, "..", "..", "worker", "autopilot_worker", "playbook", "photo-rules.json"))
                    if os.path.isfile(p)), None)
if _RULES_JSON is None:
    raise ImportError("playbook/photo-rules.json not found")
_PR = json.load(open(_RULES_JSON, encoding="utf-8"))
_TWO_WORD = [b.split() for b in _PR["badge"]["twoWordBrands"]]
_LAMP_PLAIN, _LAMP_PAIR, _LAMP_UNSURE = _PR["rearLamp"]["plain"], _PR["rearLamp"]["pair"], float(_PR["rearLamp"]["unsure"])
# names a car model does NOT have (user rules, playbook 10) and model swaps (vehicle must NOT match -> replacement):
# the data lives in playbook/photo-rules.json (modelBans / modelSwaps); the logic is here
MODEL_BANS = [(b["vehicle"], b["name"]) for b in _PR["modelBans"]]
MODEL_SWAPS = [(w["notVehicle"], w["name"], w["to"]) for w in _PR["modelSwaps"]]


# badge text -> the make it belongs to (brand logos + model badges in names.json); grade words shared by makes (ELITE, DVVT, SE) are left out
_BADGE_MAKE = {b: b for b in ("PERODUA", "PROTON", "TOYOTA", "HONDA", "NISSAN", "MAZDA", "SUZUKI", "MITSUBISHI", "HYUNDAI", "KIA",
                              "ISUZU", "FORD", "VOLKSWAGEN", "MERCEDES-BENZ", "BMW", "LEXUS", "SUBARU", "PEUGEOT", "BYD", "CHERY",
                              "DAIHATSU", "INOKOM", "NAZA", "HICOM", "AUDI", "VOLVO", "MINI")}
_BADGE_MAKE.update({m: "PERODUA" for m in ("MYVI", "AXIA", "BEZZA", "ALZA", "VIVA", "KANCIL", "KENARI", "KELISA", "ARUZ", "ATIVA")})
_BADGE_MAKE.update({m: "PROTON" for m in ("SAGA", "PERSONA", "WAJA", "WIRA", "IRIZ", "PREVE", "EXORA", "X50", "X70", "FLX")})
_BADGE_MAKE.update({m: "TOYOTA" for m in ("VIOS", "YARIS", "HILUX", "AVANZA", "VELLFIRE", "ALPHARD", "INNOVA", "CAMRY", "WISH")})
_BADGE_MAKE.update({m: "HONDA" for m in ("CITY", "JAZZ", "CIVIC", "ACCORD", "I-VTEC", "ECO IDLE", "HR-V", "CR-V")})
_BADGE_MAKE.update({m: "NISSAN" for m in ("ALMERA", "LIVINA", "X-TRAIL", "NAVARA")})

# models that are always a 5-door SUV / MPV (Tailgate), also when the RC text names no body
SUV_RE = r"\bCX-?\d+\b|\b(HR|CR|BR|WR)-?V\b|\bX(50|70|90)\b|\bATIVA\b|\bARUZ\b|\bX-?TRAIL\b|\bCOROLLA CROSS\b|\bALPHARD\b|\bVELLFIRE\b"


# review r18 (playbook 11: write the logo on the car): these makes sell other makes' cars with that make's badge on them
_REBADGE = {"INOKOM": {"HYUNDAI"}, "NAZA": {"KIA", "PEUGEOT"}}
_MAKE_ALIAS = {"MERCEDES": "MERCEDES-BENZ", "MERC": "MERCEDES-BENZ", "BENZ": "MERCEDES-BENZ", "VW": "VOLKSWAGEN"}


def brand_of(vehicle):
    """The car's make as the badge names write it. review r4: "KIA/CERATO" gave the brand "KIA/CERATO" and "MERCEDES BENZ C200"
    gave "MERCEDES" (the badge is "MERCEDES-BENZ"): split at a slash too, and the two-word Mercedes is one make."""
    w = [x for x in re.split(r"[\s/]+", (vehicle or "").upper()) if x]
    if w[:2] in _TWO_WORD:
        return " ".join(w[:2])
    if w[:2] == ["BMW", "MINI"]:   # review r18: the RC writes a MINI as "BMW MINI ..." (create_spec.make_and_model); its logo is MINI
        return "MINI"
    return _MAKE_ALIAS.get(w[0], w[0]) if w else ""


def pick(top, final):
    """case_report's first pick: the first of the model's names (best first) the naming rules allow, else the raw top-1; and up to two
    allowed alternatives from the next three."""
    name = next((n for n in (final(FIX.get(t, t)) for t in top) if n), None) or FIX.get(top[0], top[0])
    return name, alts_of(top, name, final)


def pick_conf(top, final, conf):
    """pick, plus the score that belongs to the picked name: the model's score is the top-1 name's. When the rules dropped that
    name and a lower one was taken (or none was allowed), the row is unsure, never above the "sure" line (review 2026-12-18:
    a 0.04 second name was stored at the banned top name's 0.92, so nobody was asked to confirm it)."""
    name, alts = pick(top, final)
    if name != final(FIX.get(top[0], top[0])):
        conf = min(conf or 0, 0.59)
    return name, alts, conf


def alts_of(top, name, final):
    """up to two allowed alternatives from the model's 2nd-4th names, other than name"""
    return [a for a in (final(FIX.get(t, t)) for t in top[1:4]) if a and a != name][:2]


def apply_case(rows, vehicle, norm, save=None):
    """norm = name_map.final (None = a banned name). Same order as naming.py build had it: model bans, model swaps, naming rules,
    logo badge, then the case-wide Rear Lamp Inner/Outer rule. save(): called at the points where naming.py build saved
    rows_<PLATE>.json (after bans when the car has any, after swaps that changed a name, after a Rear Lamp change)."""
    vehicle = (vehicle or "").strip()   # same as the worker: leading spaces never hide a PERODUA
    log = []
    save = save or (lambda: None)
    bans = [b for v, b in MODEL_BANS if re.search(v, vehicle, re.I)]
    if bans:   # names this car model does not have -> next alternative, marked unsure
        for r in rs_with_name(rows):
            if any(re.search(b, r["name"]) for b in bans):
                alt = next((a for a in r.get("alts", []) if a and not any(re.search(b, a) for b in bans)), None)
                if alt:
                    r["name"], r["conf"] = alt, min(r.get("conf", 0), 0.3)
                else:
                    r["conf"] = 0.0   # review r4: a name this car does not have, with nothing to take its place: the user looks
        save()
    # user 2026-11-30 (b13: 11 of 15 engine-bay shots came out "Engine Number" at 4-33%): a photo that shows the whole engine is
    # Engine Compartment; Engine Number only for the zoomed-in shot where the number can be read -> a low-confidence
    # Engine Number becomes Engine Compartment (still unsure so the user looks at it). Merged from the Mac naming.py.
    fixed = 0
    for r in rs_with_name(rows):
        if r.get("name") == "Engine Number" and r.get("how") != "rule" and r.get("conf", 0) < 0.5:
            r["alts"] = ["Engine Number"] + [a for a in r.get("alts", []) if a not in ("Engine Number", "Engine Compartment")]
            r["name"] = "Engine Compartment"; fixed += 1
    if fixed:
        log.append(f"{fixed} low-confidence Engine Number -> Engine Compartment")
        save()
    # user 2026-12-31 (TBE8338: the engine bay came out "Interior View" at 2%): the photo right after the Chassis Number at the start
    # of a case is the engine bay (1008 in 23 of 23 finished cases). Only when the model is unsure and no photo is Engine Compartment yet.
    L = rs_with_name(rows)
    if not any(r["name"] == "Engine Compartment" for r in L):
        for a, r in zip(L[:9], L[1:10]):
            if a["name"] == "Chassis Number" and r.get("how") != "rule" and r.get("conf", 0) < 0.5:
                r["alts"] = [r["name"]] + [x for x in r.get("alts", []) if x not in (r["name"], "Engine Compartment")]
                r["name"] = "Engine Compartment"; log.append(f"#{r.get('n')} after the Chassis Number -> Engine Compartment"); save()
                break
    swapped = 0
    for notv, nm, rep in MODEL_SWAPS:
        if not re.search(notv, vehicle, re.I):
            for r in rs_with_name(rows):
                if re.search(nm, r["name"]):
                    r["name"] = rep
                    swapped += 1
                    log.append(f"model swap -> {rep}")
    if swapped:
        save()
    # user 2026-12-15 (b18 VJW4318): a Hilux / any pick-up always has a Tailgate, never a Boot Lid (also after name merges such as
    # Bootlid Rear -> Boot Lid that run after predict_case's door rule)
    if re.search(r"\bpick ?-?up\b|\bdbl\.? ?cab\b|\b(double|single) cab\b|\b[DS] ?/? ?C\b|\bHILUX\b|\bNAVARA\b|\bTRITON\b|\bRANGER\b|\bD-?MAX\b|\bAMAROK\b|\b4 ?X ?4\b|\b4WD\b", vehicle, re.I):
        for r in rs_with_name(rows):
            if re.match(r"^Boot ?Lid", r["name"]):
                new = re.sub(r"^Boot ?Lid", "Tailgate", r["name"]); log.append(f"#{r.get('n', '?')}: {r['name']} -> {new} (pick-up)"); r["name"] = new
            r["alts"] = [re.sub(r"^Boot ?Lid", "Tailgate", a) for a in r.get("alts", [])]
    # user 2026-12-31 (b23 CFG7046 Mazda CX-30 got one "Boot Lid" among its Tailgates): never both on one car. A known SUV = Tailgate; any
    # other car whose photos carry both = the name with the higher summed confidence, for names and alternatives alike
    DOOR = r"^(Boot ?Lid|Tailgate)\b"
    share = {"Boot Lid": 0.0, "Tailgate": 0.0}
    for r in rs_with_name(rows):
        m = re.match(DOOR, r["name"])
        if m:
            share["Tailgate" if m.group(1) == "Tailgate" else "Boot Lid"] += float(r.get("conf") or 0)
    door = "Tailgate" if re.search(SUV_RE, vehicle, re.I) else max(share, key=share.get) if any(share.values()) else None
    if door:
        for r in rs_with_name(rows):
            new = re.sub(DOOR, door, r["name"])
            if new != r["name"]:
                log.append(f"#{r.get('n', '?')}: {r['name']} -> {new} (one car = one name)"); r["name"] = new
            r["alts"] = [a for a in dict.fromkeys(re.sub(DOOR, door, a) for a in r.get("alts", [])) if a != r["name"]]
    # user 2026-12-16 (b19 QCL288 Yaris got "Front Panel Upper RH"): Front Panel Upper is ONE part, never LH / RH / Centre; and only Perodua
    # has it as a photo name -> every other make: Front Panel Assembly
    FPU = r"^Front Panel Upper( (LH|RH|Centre))?$"
    fpu_to = "Front Panel Upper" if re.search(r"\bPERODUA\b", vehicle or "", re.I) else "Front Panel Assembly"
    for r in rs_with_name(rows):
        if re.match(FPU, r["name"]) and r["name"] != fpu_to:
            log.append(f"#{r.get('n', '?')}: {r['name']} -> {fpu_to} (one part{'' if fpu_to == 'Front Panel Upper' else ', not Perodua'})"); r["name"] = fpu_to
        r["alts"] = [a for a in dict.fromkeys(fpu_to if re.match(FPU, a) else a for a in r.get("alts", [])) if a != r["name"]]
    # user 2026-12-15 (b18 CCC2817 Avanza): every make EXCEPT Perodua has no separate Headlamp Panel photo name -> Front Panel Assembly
    if vehicle and not re.search(r"\bPERODUA\b", vehicle, re.I):
        for r in rs_with_name(rows):
            if re.match(r"^Headlamp Panel( (LH|RH))?$", r["name"]):
                log.append(f"#{r.get('n', '?')}: {r['name']} -> Front Panel Assembly (not Perodua)"); r["name"] = "Front Panel Assembly"
            r["alts"] = list(dict.fromkeys("Front Panel Assembly" if re.match(r"^Headlamp Panel( (LH|RH))?$", a) else a for a in r.get("alts", [])))
    brand = brand_of(vehicle)
    for r in rs_with_name(rows):   # only names the naming rules allow (merged spelling, banned names dropped)
        n0 = norm(r["name"])
        if n0 is None:   # banned name (user "never use") -> first allowed alternative, marked unsure
            n0 = next((x for x in map(norm, r.get("alts", [])) if x), None)
            if n0:
                r["conf"] = min(r.get("conf", 0), 0.59)
                log.append(f"#{r.get('n', '?')}: banned {r['name']} -> {n0}")
            else:   # no allowed name at all: the banned one stays as a placeholder, at no confidence (a person names it)
                r["conf"] = 0.0
        r["name"] = n0 or r["name"]
        if brand and r["name"].endswith("Badge (LOGO)"):   # playbook 11: a bare logo badge = the car's brand, in CAPITALS
            r["name"] = r["name"].replace("(LOGO)", "(" + brand + ")")
            if brand in _REBADGE:   # review r19: an Inokom / Naza may wear the Hyundai H / KIA / Peugeot logo: a person confirms
                r["conf"] = min(r.get("conf", 0), 0.59)
        # user 2026-12-15 (b18 CDT2000 Vellfire got "Tailgate Badge (PERODUA)" x4): the badge follows the car model -> another
        # make's logo or another make's model badge becomes the car's own (its model word when that badge exists, else its brand)
        mb = re.match(r"^(Grille|Boot Lid|Tailgate) Badge \((.+)\)$", r["name"])
        if brand and mb and mb.group(2) != brand:
            owner = _BADGE_MAKE.get(mb.group(2))
            if owner and owner != brand and owner not in _REBADGE.get(brand, ()):
                mw = next((w for w in re.split(r"[\s/]+", vehicle.upper())[1:] if w in _BADGE_MAKE and _BADGE_MAKE[w] == brand), None)
                is_logo = _BADGE_MAKE.get(mb.group(2)) == mb.group(2)   # another make's LOGO -> our logo; its MODEL badge -> our model word
                new = "%s Badge (%s)" % (mb.group(1), brand if is_logo else (mw or brand))
                log.append(f"#{r.get('n', '?')}: {r['name']} -> {new} (badge follows the car)")
                r["name"], r["conf"] = new, min(r.get("conf", 0), 0.59)
        r["alts"] = list(dict.fromkeys(n for n in map(norm, r.get("alts", [])) if n))
    # user 2026-12-26 (CDN8745 #45-48 "all these is window"): a regulator is INSIDE the door, so it is only seen near photos of the open door
    # (trimboard, lock, motor, weatherstrip seal …); with none of these within 6 photos it is the window glass -> marked unsure, regulator kept
    # as the first alternative. On the labelled test photos all 7 true regulators had such a neighbour.
    inside = re.compile(r"Trim ?board|Trim Board|Door .*(Lock|Motor|Aperture|Run Felt)|Weather Sheeting")
    rs = list(rs_with_name(rows))
    for i, r in enumerate(rs):
        m = re.match(r"^Door Window Regulator (Front|Rear) (LH|RH)$", r["name"])
        if m and not any(inside.search(x["name"]) for x in rs[max(0, i - 6):i + 7]):
            new = "Door %s Window %s" % m.groups(); log.append(f"#{r.get('n', '?')}: {r['name']} -> {new} (door closed: glass)")
            r["alts"] = [r["name"]] + [a for a in r.get("alts", []) if a not in (new, r["name"])][:1]
            r["name"], r["conf"] = new, min(r.get("conf", 0), 0.59)
    # user 2026-11-03: a car with Rear Lamp Inner also has Rear Lamp Outer (and the other way round) -> plain "Rear Lamp LH/RH" becomes the missing one
    have = {m.group(1) for m in (re.match(_LAMP_PAIR, r["name"]) for r in rs_with_name(rows)) if m}
    if have:
        to = "Outer" if "Inner" in have else "Inner"
        changed = 0
        for r in rs_with_name(rows):
            m = re.match(_LAMP_PLAIN, r["name"])
            if m:
                r["name"], r["conf"] = f"Rear Lamp {to} {m.group(1)}", min(r.get("conf", 0), _LAMP_UNSURE)
                changed += 1
                log.append(f"plain Rear Lamp -> Rear Lamp {to}")
        if changed:
            save()
    # user 2026-12-12 ("when the last few images are Boot Floor, Floor Panel would not appear"): a model "Floor Panel" with Boot Floor
    # among the 3 photos before it is the boot floor -> Boot Floor, marked unsure (runs flip one after another). In past Merimen cases
    # only 30 of 2,278 Floor Panel photos came within 3 after a Boot Floor. A name the user typed is never changed.
    named = rs_with_name(rows); bf = 0
    for i, r in enumerate(named):
        if r["name"] == "Floor Panel" and r.get("how") in (None, "model") and any(x["name"] == "Boot Floor" for x in named[max(0, i - 3):i]):
            r["alts"] = ["Floor Panel"] + [a for a in r.get("alts", []) if a not in ("Floor Panel", "Boot Floor")]
            r["name"], r["conf"] = "Boot Floor", min(r.get("conf", 0), 0.59); bf += 1
    if bf:
        log.append(f"{bf} Floor Panel after Boot Floor -> Boot Floor")
        save()
    return log


def rs_with_name(rows):
    return [r for r in rows if r.get("name")]
