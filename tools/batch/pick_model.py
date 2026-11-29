#!/usr/bin/env python3
"""Speed-up 3: pick the Merimen model variant from the RC data (playbook 02 "Vehicle model").

  python3 pick_model.py <model_opts.json> <case.json>     # one case: case = {"make","rcModel","cc","transmission","body","jpjReg"}
  python3 pick_model.py test                               # accuracy test against batch 3 + 4 (known answers)

Order (02): TRIM -> engine + body + transmission -> date bracket containing the registration date -> green.
Playbook 12 rules in score(): 1b used-import bracket by year made, 5 base-trim table, 6 trim synonyms, 7 family aliases,
11/16/18/19 chassis and model codes, 15 drive, 20 known wrong trim words, 21 fuel, 22 CKD for local BMW / Mercedes.
Returns the best option + score + the top 3, and "UNSURE" when the top two are too close or nothing fits —
then Claude checks it by hand (as before).
"""
import json, os, re, sys

SYN = {"AV": ["ADVANCE", "ADVANCED", "AV"], "ADVANCE": ["ADVANCE", "ADVANCED", "AV"], "BASE": ["B-LINE", "BASE"],
       "BASELINE": ["B-LINE", "BASE LINE"], "HIGH": ["GLS", "HIGH"], "STD": ["STANDARD"], "STANDARD": ["STANDARD"], "H": ["HIGH", "H"]}
STOP = {"AUTO", "AUTOMATIK", "AUTOMATIC", "MANUAL", "CVT", "AT", "MT", "L", "I-VTEC", "IVTEC", "VVT", "DOHC", "2WD", "4WD", "TURBO"}

# playbook 12 rule 5: RC with no trim word -> the base trim of that model (RC regex, option regex)
BASE_TRIM = ((r"\bSAGA FL\b", r"\bFL \(STANDARD\)|FLX \(STANDARD\)"), (r"\bSAGA\b", r"\bB-LINE\b|\bSTANDARD\b(?! LITE)"),
             (r"\bPERSONA\b", r"\bBASE LINE\b"), (r"\bPREVE\b", r"\bEXECUTIVE\b"), (r"\bIRIZ\b", r"\bSTANDARD\b"),
             (r"\bERTIGA\b", r"\bEXECUTIVE\b"), (r"\bSWIFT\b", r"\bGLX\b"), (r"\bGRAND STAREX\b", r"\bROYALE\b"),
             (r"\bHILUX\b.*\b(D/C|DOUBLE CAB)\b", r"(?<![A-Z0-9])G(?![A-Z0-9])"), (r"\bCIVIC\b", r"(?<![A-Z0-9.])2 S\b"))
# playbook 12 rule 20: RC word -> the wrong option word adjusters took (RC regex, wrong-option regex)
WRONG_TRIM = ((r"\bVTI-L\b", r"\bVTI(?![A-Z0-9\-])"), (r"\bSE-L\b", r"\bSE(?![A-Z0-9\-])"), (r"\bSX\b", r"\bSE\b"),
              (r"\b1\.5 ?G\b", r"\b1\.5 J\b"), (r"\bHIGH PLUS\b", r"\bHIGH\b(?! PLUS)"), (r"\bAUTOBIO", r"\bVOGUE\b"),
              (r"\bAVANTGARDE\b", r"\bAMG LINE\b"), (r"\bRS\b", r"\bTC\b"), (r"\bSPORT\b", r"\bLX\b"), (r"\bEZ\b", r"(?<![A-Z0-9])S(?![A-Z0-9+])|\bEZQ\b"),
              (r"\bSXI\b", r"\bSXE\b"), (r"\bPREMIUM\b", r"\bR3\b"))
CODE = re.compile(r"(?<![A-Z0-9])([A-Z]{1,4}\d{1,4}[A-Z0-9]{0,6})(?![A-Z0-9])")


def family_alias(fam, T, make):
    """Playbook 12 rule 7: the RC family is not always Merimen's ("330E" -> 3-Series, "C200" -> C-Class, "CX5" -> CX-5,
    "SERENA2.0L" -> Serena, "MAZDA2" -> 2). Returns the option family it matched, or "" (then the option is another family)."""
    first = (T.split() or [""])[0]
    lead = (re.match(r"^[A-Z]+", fam) or [""])[0]
    cands = []
    if make == "BMW" and re.match(r"^\d\d\d", fam):
        cands.append(fam[0] + "-SERIES")
    if make.startswith("MERCEDES") and lead:
        cands += [lead + "-CLASS", lead]
    if re.match(r"^[A-Z]+\d", fam):
        cands.append(re.sub(r"^([A-Z]+)(\d)", r"\1-\2", fam).split(".")[0])
    if len(lead) >= 2:
        cands.append(lead)
    ser = (re.match(r"^[A-Z]{2,4}(?=\d)", fam) or [""])[0]
    if ser and re.match(r"^" + ser + r"\d", first) and CODE.match(first):  # a truck / bus code series (rule 19): WU300R for WU410R
        cands.append(first)
    m = re.match(r"^MAZDA(\d)$", fam)
    if m:
        cands.append(m.group(1))
    return next((a for a in cands if a and first == a), "")


def codes(c, rc):
    """Chassis / model codes from the RC (rules 11, 16, 18, 19): code tokens of the model text and the chassis number's
    dash-separated parts (DBA-AGH30W-..., GK5-...), and a Mercedes VIN prefix WDD205 / WDB211 read as W205 / W211."""
    out = []
    for part in re.split(r"[\s\-/()]+", rc):
        if CODE.fullmatch(part) and len(part) >= 4 and re.search(r"\d\d", part):
            out.append(part)
    ch = (c.get("chassis") or "").upper()
    m = re.match(r"^WD[BCD](\d{3})", ch)
    if m:
        out.append("W" + m.group(1))
    for part in ch.split("-")[:2] if "-" in ch else []:
        if CODE.fullmatch(part) and re.search(r"\d", part) and 3 <= len(part) <= 8:
            out.append(part)
    return list(dict.fromkeys(out))


def _alpha(code):
    return (re.match(r"^[A-Z]+", code) or [""])[0]


def rule_terms(T, rc, c, why):
    """Playbook 12 rules 11/16/18/19 (codes), 15 (drive), 20 (wrong trim words), 21 (fuel), 22 (CKD vs CBU). Each adds to `why`."""
    sc = 0
    have = set(CODE.findall(T)) | {x for t in CODE.findall(T) for x in t.split("-")}
    hit = out = ""
    for code in codes(c, rc):
        if code in have or code in T:
            hit = hit or code
        elif _alpha(code) not in ("E", "C", "S", "A", "G") and any(_alpha(h) == _alpha(code) and len(h) >= 3 for h in have):
            out = out or code  # a different code of the same series is named (WU300R for WU410R, W204 for W205)
    if hit:
        sc += 8; why.append("code:" + hit)
    if out:
        sc -= 8; why.append("code-out")
    want = "4" if re.search(r"\b(4WD|AWD|4X4|QUATTRO|XDRIVE)", rc) else ("2" if re.search(r"\b2WD\b", rc) else None)
    has = "4" if re.search(r"\b(4WD|AWD|4X4)\b", T) else ("2" if re.search(r"\b2WD\b", T) else None)
    if want and has:
        if want == has:
            sc += 4; why.append("drive")
        else:
            sc -= 4; why.append("drive-out")
    for w, bad in WRONG_TRIM:
        if re.search(w, rc) and re.search(bad, T) and not re.search(w, T):
            sc -= 4; why.append("trim-out"); break
    fuel = (c.get("fuel") or "").upper() + " " + rc
    rc_h = bool(re.search(r"HYBRID|\bHEV\b|E:HEV|\d{3}E\b|XDRIVE\d\dE\b|ELEKTRIK", fuel))
    rc_d = bool(re.search(r"DIESEL|\(D\)|\bCDI\b|\bTDI\b|\bCRDI\b|XDRIVE\d\dD\b|\b\d{3}D\b", fuel))
    o_h = bool(re.search(r"HYBRID|\bHEV\b|E:HEV|\b\d{3}E\b|XDRIVE\d\dE\b|BLUETEC HYBRID", T))
    o_d = bool(re.search(r"\bDIESEL\b|\bCDI\b|\bTDI\b|\bCRDI\b|XDRIVE\d\dD\b|\b\d{3}D\b|\bD\b(?! FACELIFT)|BLUETEC(?! HYBRID)", T))
    if rc_h or rc_d:
        if (rc_h and o_h) or (rc_d and o_d):
            sc += 4; why.append("fuel")
        elif (rc_h and not o_h and o_d) or (rc_d and not o_d and o_h) or (rc_h and not o_h and re.search(r"\b\d{3}[A-Z]?\b", T)):
            sc -= 4; why.append("fuel-out")
    elif (c.get("fuel") or "").upper().startswith("PETROL") and (o_h or o_d):
        sc -= 4; why.append("fuel-out")
    asm = (c.get("assembly") or c.get("status_asal") or "").upper()
    if c.get("make", "").upper() in ("BMW", "MERCEDES-BENZ") and re.search(r"TEMPATAN|LOCALLY", asm):
        if "CKD" in T:
            sc += 2; why.append("ckd")
        elif "CBU" in T:
            sc -= 2; why.append("cbu-out")
    return sc


def toks(s):
    return [t for t in re.findall(r"[A-Z0-9][A-Z0-9\-+.]*", s.upper())]


def bracket(t):
    m = re.search(r"\[(\d\d)/(\d\d)-(?:(\d\d)/(\d\d))?\]", t)
    if not m:
        return None
    a = 2000 + int(m.group(2)) if int(m.group(2)) < 50 else 1900 + int(m.group(2))
    s = (a, int(m.group(1)))
    e = None
    if m.group(3):
        b = 2000 + int(m.group(4)) if int(m.group(4)) < 50 else 1900 + int(m.group(4))
        e = (b, int(m.group(3)))
    return s, e


def score(opt, c):
    t = opt["t"]; T = t.upper(); sc = 0.0; why = []
    rc = re.sub(r"^[A-Z]+\s*/\s*", "", c["rcModel"].upper())          # drop "PERODUA / "
    rct = [x for x in toks(rc) if x not in STOP]
    fam = rct[0] if rct else ""
    while fam in ("MAZDA", "TOYOTA", "HONDA", "PROTON", "PERODUA", "MINI", "BMW", "NISSAN", "MITSUBISHI", "SUBARU") and len(rct) > 1:   # "BMW / MINI COOPER S" -> COOPER
        rct = rct[1:]; fam = rct[0]
    rest = rct[1:]
    if not T.startswith(fam) and fam not in T.split()[0:2]:
        alias = family_alias(fam, T, c["make"].upper())
        if not alias:
            return -99, ["family"]
        rest = rct  # "330E" named the family (3-Series): it is also the variant word
        why.append("family:" + alias)
    sc += 10; why.append("family")
    # engine size
    m = re.search(r"(?:Sal|Hatch|SUV|MPV|Van|Cab|Wagon|Coupe|Pickup|Conv)\.?\s+(\d(?:\.\d+)?)\s", t)
    if m and c.get("cc"):
        d = abs(float(m.group(1)) - int(c["cc"]) / 1000)
        sc += 4 if d <= 0.06 else (1 if d <= 0.15 else -6); why.append(f"eng{d:.2f}")
    # body
    if c.get("body"):
        b = c["body"].upper()
        if ("4 DR" in b and "4 DR" in T) or ("5 DR" in b and ("5 DR" in T or "HATCH" in T)) or ("MPV" in b and "MPV" in T) or ("SUV" in b and "SUV" in T):
            sc += 2; why.append("body")
        elif re.search(r"\d DR", b) and re.search(r"\d DR", T):
            sc -= 3
    # pickup cab (playbook 12 rule 3, user 2026-11-03 BPR7678): single cab never a Dbl.Cab, double cab never a 2-door pickup
    if re.search(r"S/C|SINGLE CAB", rc):
        if "DBL" in T or "DOUBLE" in T: sc -= 8; why.append("cab-out")
        elif "2 DR PICKUP" in T: sc += 3; why.append("cab")
    elif re.search(r"D/C|DOUBLE CAB|DBL", rc):
        if "2 DR PICKUP" in T: sc -= 8; why.append("cab-out")
        elif "DBL" in T: sc += 3; why.append("cab")
    # transmission
    tr = (c.get("transmission") or "").upper() + " " + rc
    want = "M" if re.search(r"MANUAL|\(M\)|\bMT\b", tr) else ("A" if re.search(r"AUTO|CVT|\bAT\b|\(A\)", tr) else None)
    if want:
        if f"({want})" in T or (want == "A" and "CVT" in T):
            sc += 3; why.append("trans")
        elif re.search(r"\((A|M)\)", T):
            sc -= 4; why.append("trans-out")
    # trim words (everything in the RC model after the family, minus engine/transmission words)
    trims = []
    for x in rest:
        g = re.match(r"^\d(?:\.\d+)?L?([A-Z]+)$", x)          # "1.5G" -> G
        if g and g.group(1) not in STOP and g.group(1) != "L":
            trims.append(g.group(1))
        elif not re.match(r"^\d", x) and x not in STOP:
            trims.append(x)
    upper = re.search(r"EXECUTIVE|PREMIUM|PREMIER|SPORT|ELITE|LIMITED|HIGH", rc)
    tbl = next((w for f, w in BASE_TRIM if re.search(f, rc)), None) if not upper and set(trims) <= {"FL"} else None
    if tbl and re.search(tbl, T):  # playbook 12 rule 5: the base trim of that model when the RC names none
        sc += 3; why.append("base-trim:5")
    elif not upper:   # RC names no upper trim -> prefer the base trim (Saga KER815/TBE8692: Standard)
        if re.search(r"\b(STANDARD|STD|BASE|B-LINE|N-LINE)\b", T):
            sc += 2; why.append("base-trim")
        elif re.search(r"\b(EXECUTIVE|PREMIUM|PREMIER|SPORT|ELITE|LIMITED)\b", T):
            sc -= 1
    # special editions only when the RC says so (playbook 12 rule 14)
    for ed in ("TRD", "SPORTIVO", "LIMITED", "EDITION", "EXCLUSIVE", "BLACK SERIES", "GR SPORT"):
        if ed in T and ed not in rc:
            sc -= 3; why.append("edition-out"); break
    for w in trims:
        alts = SYN.get(w, [w])
        if any(re.search(r"(?<![A-Z])" + re.escape(a) + r"(?![A-Z])", T) for a in alts):
            sc += 5; why.append("trim:" + w)
    # date bracket containing the registration date
    # a used import (rule 1b / 16): the bracket must hold the year made, not the registration date
    br = bracket(t); reg = c.get("jpjReg", "")
    used = "TERPAKAI" in (c.get("status_asal") or "").upper() or "IMPORT TERPAKAI" in rc
    made = int(str(c.get("year") or "0")[:4] or 0)
    if br and used and made > 1900:
        s, e = br
        inside = s[0] <= made and (e is None or made <= e[0])
        sc += 4 if inside else -5; why.append("date-made" if inside else "date-out")
    elif br and re.match(r"\d\d/\d\d/\d{4}", reg):
        y, mo = int(reg[6:]), int(reg[3:5]); s, e = br
        inside = (y, mo) >= s and (e is None or (y, mo) <= e)
        sc += 4 if inside else -5; why.append("date" if inside else "date-out")
    if used and "GREY IMPORT" in T:
        sc += 4; why.append("import")
    elif not used and "GREY IMPORT" in T and c.get("status_asal"):
        sc -= 4; why.append("import-out")
    sc += rule_terms(T, rc, c, why)
    # model-name generation "2001 To 2018" / "2021 On" must contain the manufacture year (RC Tahun Dibuat)
    g = re.search(r"\b(19|20)(\d\d) (To (19|20)(\d\d)|On)\b", t)
    if g and c.get("year"):
        y0 = int(g.group(1) + g.group(2)); y1 = int(g.group(4) + g.group(5)) if g.group(4) else 2100; yr = int(str(c["year"])[:4])
        if y0 <= yr <= y1:
            sc += 2; why.append("gen")
        else:
            sc -= 4; why.append("gen-out")
    if opt.get("c", "").endswith("1"):
        sc += 1; why.append("green")
    return sc, why


HARD_OUT = ("date-out", "cab-out", "trans-out", "code-out", "fuel-out", "drive-out")  # an option that breaks one of these playbook 12 rules never wins on history


def _norm(t):
    return re.sub(r"\s+", " ", (t or "").strip().upper())


def history_prior(make, opts_scored, stats):
    """0-3 extra points per option from how often adjusters chose that exact option (model_choice_stats.json, 7,239 cases),
    only for options that pass the hard rules: 3 x its count / the count of the most-chosen option in this list.
    stats keys are "MAKE|FAMILY" -> {"MAKE <option text>": count}; every key of the make is read (the family there is the RC's)."""
    if not stats:
        return {}
    counts = {}
    for key, rows in stats.items():
        if key.split("|", 1)[0] == make.upper():
            for k, n in rows.items():
                counts[_norm(k)] = counts.get(_norm(k), 0) + n
    n_of = {o["v"]: counts.get(_norm(f"{make} {o['t']}"), 0) for (s, why), o in opts_scored
            if s > -99 and not any(w in why for w in HARD_OUT)}
    top = max(n_of.values(), default=0)
    return {v: round(3 * n / top, 2) for v, n in n_of.items() if n and top}


def pick(opts, c, stats=None):
    """The best option. status OK = clear winner. UNSURE = close or weak: then `closest` is still the option to use
    (owner 2026-11-29: never stop for an unsure model, take the closest and say so). `basis` says whether the RC score
    alone ("RC") or the adjusters' history ("history") decided it. A wrong family (score -99) is never taken."""
    make = c["make"].upper()
    scored = [(score(o, c), o) for o in opts.get(make, []) if o.get("t")]
    order = lambda sc_o, extra: (-(sc_o[0][0] + extra.get(sc_o[1]["v"], 0)), not sc_o[1].get("c", "").endswith("1"), len(sc_o[1]["t"]))  # noqa: E731
    cands = sorted(scored, key=lambda x: order(x, {}))
    top3 = lambda cs, extra=None: [(o["t"], s[0] + (extra or {}).get(o["v"], 0), o["v"]) for s, o in cs[:3]]  # noqa: E731
    if not cands or cands[0][0][0] <= -99:
        return {"pick": None, "status": "UNSURE", "top": top3(cands), "closest": None, "basis": ""}
    (s1, w1), o1 = cands[0]
    s2 = cands[1][0][0] if len(cands) > 1 else -99
    st = "OK" if s1 >= 12 and s1 - s2 >= 2 else "UNSURE"
    res = {"pick": o1["v"] if s1 >= 12 else None, "text": o1["t"], "score": s1, "why": w1, "status": st, "top": top3(cands),
           "closest": o1["v"], "closest_text": o1["t"], "basis": "RC"}
    if st == "UNSURE":
        extra = history_prior(make, scored, stats)
        if extra:
            again = sorted(scored, key=lambda x: order(x, extra))
            best = again[0][1]
            if again[0][0][0] > -99:
                res.update(closest=best["v"], closest_text=best["t"], top=top3(again, extra),
                           basis="history" if best["v"] != o1["v"] else "RC")
    return res


def test():
    H = os.path.expanduser("~/mrm-bot"); opts = json.load(open(os.path.join(H, "model_opts_sinar.json")))
    cases = []
    for cf, rf in (("cases_b3.json", "report_b3.json"), ("cases_b4.json", "report_b4.json")):
        C = json.load(open(os.path.join(H, cf))); R = json.load(open(os.path.join(H, rf)))
        for p, d in C.items():
            v = d["veh"]
            if not v.get("modelValue") or p not in R:
                continue
            cases.append((p, {"make": v["make"], "rcModel": v.get("rcModel", ""), "cc": v.get("cc", ""), "transmission": v.get("transmission", ""),
                              "body": v.get("body", ""), "jpjReg": R[p]["veh"].get("jpjReg", ""), "year": v.get("year") or R[p]["veh"].get("manYear", "")}, v["modelValue"]))
    ok = unsure_right = wrong = 0
    for p, c, truth in cases:
        r = pick(opts, c)
        right = r["pick"] == truth
        tt = next((o["t"] for o in opts.get(c["make"].upper(), []) if o["v"] == truth), "?")
        if right and r["status"] == "OK":
            ok += 1; tag = "OK     "
        elif right:
            unsure_right += 1; tag = "UNSURE+"
        else:
            wrong += 1; tag = "WRONG  " if r["status"] == "OK" else "UNSURE-"
        print(f"{tag} {p:8} RC {c['rcModel'][:34]:34} -> {str(r.get('text'))[:60]:60} | truth {tt[:60]}")
    print(f"\n{len(cases)} cases: {ok} right & sure, {unsure_right} right but flagged unsure, {wrong} not right (of which flagged unsure = safe)")


if __name__ == "__main__":
    if sys.argv[1] == "test":
        test()
    else:
        print(json.dumps(pick(json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))), indent=1))
