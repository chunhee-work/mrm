#!/usr/bin/env python3
"""Speed-up 3: pick the Merimen model variant from the RC data (playbook 02 "Vehicle model").

  python3 pick_model.py <model_opts.json> <case.json>     # one case: case = {"make","rcModel","cc","transmission","body","jpjReg"}
  python3 pick_model.py test                               # accuracy test against batch 3 + 4 (known answers)

Order (02): TRIM -> engine + body + transmission -> date bracket containing the registration date -> green.
Returns the best option + score + the top 3. Status OK, UNSURE (top two too close) or CLOSEST (nothing fits well).
User 2026-11-29: never stop on the model: UNSURE/CLOSEST still return the closest option, which is used and flagged
⚠️ in the car-model report.
"""
import json, os, re, sys
from difflib import SequenceMatcher

SYN = {"AV": ["ADVANCE", "ADVANCED", "AV"], "ADVANCE": ["ADVANCE", "ADVANCED", "AV"], "BASE": ["B-LINE", "BASE"],
       "BASELINE": ["B-LINE", "BASE LINE"], "HIGH": ["GLS", "HIGH"], "STD": ["STANDARD"], "STANDARD": ["STANDARD"]}
STOP = {"AUTO", "AUTOMATIK", "AUTOMATIC", "MANUAL", "CVT", "AT", "MT", "L", "I-VTEC", "IVTEC", "VVT", "DOHC", "2WD", "4WD", "TURBO", "DBA", "CBA", "DAA", "3BA", "5BA", "6AA", "LDA"}   # b18: Japanese emission prefixes (DBA-ANH20W) are not trim words


def toks(s):
    return [t for t in re.findall(r"[A-Z0-9][A-Z0-9\-+.]*", s.upper())]


def bracket(t):
    m = re.search(r"\[(\d\d)/(\d\d)-(?:(\d\d)/(\d\d))?\]", t)
    if not m:   # b16 VFB2273: year-only brackets "[15-]", "[20-]", "[15-19]" (Alphard import options) = Jan of the first year .. Dec of the last
        y = re.search(r"\[(\d\d)-(\d\d)?\]", t)
        if not y:
            return None
        yy = lambda v: 2000 + int(v) if int(v) < 50 else 1900 + int(v)  # noqa: E731
        return (yy(y.group(1)), 1), ((yy(y.group(2)), 12) if y.group(2) else None)
    a = 2000 + int(m.group(2)) if int(m.group(2)) < 50 else 1900 + int(m.group(2))
    s = (a, int(m.group(1)))
    e = None
    if m.group(3):
        b = 2000 + int(m.group(4)) if int(m.group(4)) < 50 else 1900 + int(m.group(4))
        e = (b, int(m.group(3)))
    return s, e


def strip_make(rc_model, make=""):
    """The RC model text without a leading "MAKE / ". The make words are the case's own make (MERCEDES-BENZ also as MERCEDES BENZ),
    else one word before the slash ("PERODUA/MYVI", "BMW / MINI COOPER"). A slash inside the model (HILUX D/C, VIOS A/T) is never a
    make separator: the worker passes the model already without its make."""
    t = str(rc_model or "").upper().strip()
    mk = re.sub(r"[\s\-]+", " ", str(make or "").upper()).strip()
    if mk:
        rx = r"^" + r"[\s\-]+".join(re.escape(w) for w in mk.split()) + r"\s*/\s*"
        if re.match(rx, t):
            return re.sub(rx, "", t, count=1)
    return re.sub(r"^[A-Z]{3,}\s*/\s*", "", t, count=1)  # a one-letter word before a slash is a code (D/C, A/T), not a make


def family_alias(fam, first, make=""):
    """Plan #178 §1 (owner 2026-11-29): the RC family word written differently from Merimen's first word is still the family.
    `fam` = the RC family word, `first` = the option's first word. Only these four shapes, nothing guessed beyond them:
    glued engine or code after the name (XV2.0I -> XV, SERENA2.0L -> Serena, GLC200-X253 -> GLC, NPR81UKH -> NPR81) or a missing
    hyphen (CX5 -> CX-5); the make glued in front (MAZDA2 -> 2); a Mercedes class code (E300, C 300, C200-W205A -> E-/C-Class);
    a BMW series number (330E, 320I -> 3-Series)."""
    f, w = re.sub(r"(?<=[A-Z])\.(?=\d)", "", fam.upper().replace("-", "")), first.upper()   # b17 DBB1830: RC "GEN.2" = Merimen "Gen-2"
    if not f or not w:
        return False
    m = re.match(r"^([A-Z])-CLASS$", w)
    if m:
        return bool(re.match(rf"^{m.group(1)}(?:\d|$)", f))
    m = re.match(r"^(\d)-SERIES$", w)
    if m:
        return bool(re.match(rf"^{m.group(1)}\d\d", f))
    mk = re.sub(r"[^A-Z]", "", make.upper())
    if mk and f.startswith(mk) and f[len(mk):] == w.replace("-", ""):
        return True
    w = w.replace("-", "")
    if len(w) < 2 or not f.startswith(w):
        return False
    if len(f) == len(w):
        return True
    nxt = f[len(w)]
    if w[-1].isdigit():  # NPR81UKH -> NPR81, but X50 is never X5
        return not nxt.isdigit()
    return not nxt.isalpha()  # XV2.0I -> XV, but SAGAFL is never SAGA


def score(opt, c):
    t = opt["t"]; T = t.upper(); sc = 0.0; why = []
    rc = strip_make(c["rcModel"], c.get("make") or "")   # drop "PERODUA / ", "MERCEDES-BENZ / ", "LAND ROVER / ", never "HILUX D/"
    rct = [x for x in toks(rc) if x not in STOP]
    fam = rct[0] if rct else ""
    own = re.sub(r"[^A-Z]", "", str(c.get("make") or "").upper())
    # b19 CCJ5558 RC "PEUGEOT / PEUGEOT 408": the case's own make repeated after the slash is never the family
    while (fam in ("MAZDA", "TOYOTA", "HONDA", "PROTON", "PERODUA", "MINI", "BMW", "NISSAN", "MITSUBISHI") or (own and fam == own)) and len(rct) > 1:   # "BMW / MINI COOPER S" -> COOPER
        rct = rct[1:]; fam = rct[0]
    if not re.match(re.escape(fam) + r"(?![A-Z0-9])", T) and fam not in T.split()[0:2] and not family_alias(fam, T.split()[0] if T.split() else "", c["make"]):
        return -99, ["family"]
    sc += 10; why.append("family")
    # b17 WUH8189 (RC "525I" -> picked 523i): a BMW/Mercedes model code that only matched through the series/class alias must be
    # in the option text; another code there (523i for a 525i) is a different car
    mc = re.match(r"^([A-Z]?\d{3})([A-Z]{0,2})$", fam)
    if mc and not re.match(re.escape(fam) + r"(?![A-Z0-9])", T):
        if re.search(r"(?<![A-Z0-9])" + re.escape(mc.group(1)) + r"(?![0-9])", T):
            sc += 5; why.append("code:" + fam)
        elif re.search(r"(?<![A-Z0-9])[A-Z]?\d{3}[A-Z]{0,2}(?![A-Z0-9])", T):
            sc -= 5; why.append("code-out")
    # engine size
    m = re.search(r"(?:Sal|Hatch|SUV|MPV|Van|Cab|Wagon|Coupe|Pickup|Conv)\.?\s+(\d(?:\.\d+)?)\s", t)
    cc = re.sub(r"\D", "", str(c.get("cc") or ""))  # "1,495 cc" or junk from a misread RC never breaks the pick
    if m and cc:
        d = abs(float(m.group(1)) - int(cc) / 1000)
        sc += 4 if d <= 0.06 else (1 if d <= 0.15 else -6); why.append(f"eng{d:.2f}")
    elif cc:   # b17 DBB1830: old ALL-CAPS options ("GEN 2 5 DR HATCH 1.3 (M)") had no engine check -> a wrong size is out (no bonus)
        m = re.search(r"(?:SAL|HATCH|SUV|MPV|VAN|CAB|WAGON|COUPE|PICKUP|CONV)\.?\s+(\d\.\d+)\s", T)
        if m and abs(float(m.group(1)) - int(cc) / 1000) > 0.15:
            sc -= 6; why.append("eng-out")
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
    for x in rct[1:]:
        x = re.sub(r"^(?:DBA|CBA|DAA|3BA|5BA|6AA|LDA)-", "", x)   # b18 BLN93: "DBA-ANH20W" -> ANH20W, as the grey-import options write it
        g = re.match(r"^\d(?:\.\d+)?L?([A-Z]+)$", x)          # "1.5G" -> G
        if g and g.group(1) not in STOP and g.group(1) != "L":
            trims.append(g.group(1))
        elif not re.match(r"^\d", x) and x not in STOP:
            trims.append(x)
    # user 2026-12-15 (b18 VBU4435 "SAGA 1.3L CVT" got Standard): a Proton Saga RC with CVT and no trim word = Executive
    saga_cvt = "SAGA" in rc and re.search(r"\bCVT\b", rc) and not re.search(r"EXECUTIVE|PREMIUM|PREMIER|STANDARD|STD", rc)
    if saga_cvt and re.search(r"\bEXECUTIVE\b", T):
        sc += 4; why.append("saga-cvt-executive")
    elif not re.search(r"EXECUTIVE|PREMIUM|PREMIER|SPORT|ELITE|LIMITED|HIGH", rc):   # RC names no upper trim -> prefer the base trim (TBE8692: Standard)
        if re.search(r"\b(STANDARD|STD|BASE|B-LINE|N-LINE)\b", T):
            sc += 2; why.append("base-trim")
        elif re.search(r"\b(EXECUTIVE|PREMIUM|PREMIER|SPORT|ELITE|LIMITED)\b", T):
            sc -= 1
    # special editions only when the RC says so (playbook 12 rule 14)
    for ed in ("TRD", "SPORTIVO", "LIMITED", "EDITION", "EXCLUSIVE", "BLACK SERIES", "GR SPORT"):
        if ed in T and ed not in rc:
            sc -= 3; why.append("edition-out"); break
    # user 2026-12-10 (b16 WC2332N, "got S = S"): the RC names no grade but the insurance schedule does ("HONDA CITY S") -> that grade
    if c.get("schedModel"):   # +3 < the RC's own trim word (+5): a grade printed on the RC still wins
        st = [x for x in toks(strip_make(c["schedModel"], c.get("make") or "")) if x not in STOP]
        while st and st[0] in ((c.get("make") or "").upper(), "MAZDA", "TOYOTA", "HONDA", "PROTON", "PERODUA", "NISSAN", "MITSUBISHI") and len(st) > 1:
            st = st[1:]   # "HONDA CITY S": the schedule has no "MAKE /" separator
        if st and (st[0] == fam or family_alias(st[0], fam, c.get("make") or "")):
            for x in st[1:]:
                if re.match(r"^\d", x) or x in rct or x in ("SEDAN", "SALOON", "HATCHBACK", "MPV", "SUV", "AUTO", "MANUAL", "AT", "MT", "CVT"):
                    continue
                if re.search(r"(?<![A-Z0-9])(?:GRADE\s+)?" + re.escape(x) + r"(?![A-Z0-9])", T):
                    sc += 3; why.append("sched-trim:" + x); break
    for w in trims:
        alts = SYN.get(w, [w])
        if any(re.search(r"(?<![A-Z])" + re.escape(a) + r"(?![A-Z])", T) for a in alts):
            sc += 5; why.append("trim:" + w)
    # date bracket containing the registration date
    br = bracket(t); reg = c.get("jpjReg", "")
    # playbook 12 rules 1 + 16 (b16 VFB2273 Alphard, made 2015, registered here 2020): a USED import's bracket must hold the YEAR MADE
    if re.search(r"IMPORT\s+TERPAKAI|RECOND", str(c.get("status") or ""), re.I) and re.match(r"(?:19|20)\d\d$", str(c.get("year") or "")):
        reg = "01/06/" + str(c["year"])
    if br and re.match(r"\d\d/\d\d/\d{4}", reg):
        y, mo = int(reg[6:]), int(reg[3:5]); s, e = br
        inside = (y, mo) >= s and (e is None or (y, mo) <= e)
        sc += 4 if inside else -5; why.append("date" if inside else "date-out")
    # model-name generation "2001 To 2018" / "2021 On" must contain the manufacture year (RC Tahun Dibuat)
    g = re.search(r"\b(19|20)(\d\d) (To (19|20)(\d\d)|On)\b", t)
    yr = re.match(r"(?:19|20)\d\d", str(c.get("year") or ""))
    if g and yr:
        y0 = int(g.group(1) + g.group(2)); y1 = int(g.group(4) + g.group(5)) if g.group(4) else 2100; yr = int(yr.group(0))
        if y0 <= yr <= y1:
            sc += 2; why.append("gen")
        else:
            sc -= 4; why.append("gen-out")
    # b18 2026-12-15: a Japanese model code decides (playbook 12 rules 11 + 16). CDT2000 RC "VELLFIRE" with chassis ANH25-8055326 got
    # a GGH20W option (3.5 V6); BLN93 RC "DBA-ANH20W" got the white option although the green "(Grey Import) ... ANH20W-..." exists.
    # The code comes from the RC model text, else from a Japanese chassis number ("ANH25-8055326"; a local VIN has no dash).
    jc = None
    for x in toks(rc):
        m = re.match(r"^(?:[0-9A-Z]{3}-)?([A-Z]{2,4}\d{2,3})[A-Z]{0,2}$", x)
        if m and not re.match(r"^\d", m.group(1)):
            jc = m.group(1); break
    if not jc:
        m = re.match(r"^([A-Z]{2,4}\d{2,3})[A-Z]{0,2}-\d{5,}$", str(c.get("chassis") or "").strip().upper())
        jc = m.group(1) if m else None
    if jc:
        oc = set(re.findall(r"(?<![A-Z0-9])([A-Z]{2,4}\d{2,3})[A-Z]{0,2}(?=-|\)|\s|$)", T))
        oc = {x for x in oc if not re.match(r"^(DR|SAL|MPV)\d", x)}
        if jc in oc:
            sc += 5; why.append("jcode:" + jc)
            if "GREY IMPORT" in T and opt.get("c", "").endswith("1"):
                sc += 2; why.append("grey-green")
        elif oc:
            sc -= 6; why.append("jcode-out")
    if opt.get("c", "").endswith("1"):
        sc += 1; why.append("green")
    return sc, why


HARD_OUT = ("date-out", "cab-out", "trans-out")  # an option that breaks one of these playbook 12 rules never wins on history


def _norm(t):
    return re.sub(r"\s+", " ", (t or "").strip().upper())


def history_prior(make, opts_scored, stats):
    """0-3 extra points per option from how often adjusters chose that exact option (model_choice_stats.json, 7,239 cases),
    only for options that pass the hard rules. stats keys are "MAKE|FAMILY" -> {"MAKE <option text>": count}."""
    if not stats:
        return {}
    out = {}
    for (s, why), o in opts_scored:
        if s <= -99 or any(w in why for w in HARD_OUT):
            continue
        fam = (o["t"].split() or [""])[0].upper()
        counts = {_norm(k): n for k, n in (stats.get(f"{make.upper()}|{fam}") or {}).items()}
        if not counts:
            continue
        top = max(counts.values())
        n = counts.get(_norm(f"{make} {o['t']}"), 0)
        if n:
            out[o["v"]] = round(3 * n / top, 2)
    return out


def pick(opts, c, stats=None):
    """The best option. status OK = clear winner. UNSURE = close or weak: then `closest` is still the option to use
    (owner 2026-11-29: never stop for an unsure model, take the closest and say so). `basis` says whether the RC score
    alone ("RC") or the adjusters' history ("history") decided it. A wrong family (score -99) is never taken."""
    make = c["make"].upper()
    scored = [(score(o, c), o) for o in opts.get(make, []) if o.get("t")]
    # Mac b19 JYX3217: an old-style Level0 option (no bracket, no price data / parts catalogue: dsp_estmain fails) won by 1 point on "(A)"
    # over the bracketed Level1 option of the same car -> Level0 counts 2 points less (still taken when it is the only fit)
    scored = [((s[0] - 2, s[1] + ["level0"]) if s[0] > -99 and o.get("c", "").endswith("0") else s, o) for s, o in scored]
    order = lambda sc_o, extra: (-(sc_o[0][0] + extra.get(sc_o[1]["v"], 0)), not sc_o[1].get("c", "").endswith("1"), len(sc_o[1]["t"]))  # noqa: E731
    cands = sorted(scored, key=lambda x: order(x, {}))
    top3 = lambda cs, extra=None: [(o["t"], s[0] + (extra or {}).get(o["v"], 0), o["v"]) for s, o in cs[:3]]  # noqa: E731
    if not cands or cands[0][0][0] <= -99:
        return {"pick": None, "status": "UNSURE", "top": top3(cands), "closest": None, "basis": ""}
    (s1, w1), o1 = cands[0]
    s2 = cands[1][0][0] if len(cands) > 1 else -99
    # user 2026-11-29: never stop on the model: UNSURE (top two close) and CLOSEST (nothing fits well, score < 12) still give
    # `closest`, which phase_a uses and the car-model report flags ⚠️
    st = "OK" if s1 >= 12 and s1 - s2 >= 2 else ("CLOSEST" if s1 < 12 else "UNSURE")
    res = {"pick": o1["v"] if s1 >= 12 else None, "text": o1["t"], "score": s1, "why": w1, "status": st, "top": top3(cands),
           "closest": o1["v"], "closest_text": o1["t"], "basis": "RC"}
    if st != "OK":
        extra = history_prior(make, scored, stats)
        if extra:
            again = sorted(scored, key=lambda x: order(x, extra))
            best = again[0][1]
            if again[0][0][0] > -99:
                res.update(closest=best["v"], closest_text=best["t"], top=top3(again, extra),
                           basis="history" if best["v"] != o1["v"] else "RC")
    return res


def _alike(word, fam, make):
    """How near a word of the RC is to a family of Merimen's list: 1 = the same name (written another way, or a misread O/0, I/1, S/5, B/8),
    0.85 and more = a letter or two off, 0 = another name. A name with a number in it is that number: CX-60 is not nearly CX-30."""
    a, b = (re.sub(r"[^A-Z0-9]", "", x.upper()) for x in (word, fam))
    if len(a) < 3 and not re.search(r"\d", a):   # GL, SE, V: a grade, not a name
        return 0.0
    fold = str.maketrans("OISB", "0158")
    if a.translate(fold) == b.translate(fold) or family_alias(word, fam, make):
        return 1.0
    r = 0.0 if len(b) < 3 or re.search(r"\d", a + b) else SequenceMatcher(None, a, b).ratio()
    return r if r >= 0.85 else 0.0


def closest_of_make(opts, c, stats=None):
    """The option to use when pick() finds none of the RC's family (owner 2026-12-22: "it all should be automatic, should never stop and ask
    user"): the family whose name is nearest to a word of the RC ("NEW VIOS 1.5G", "PERSNA 1.6"; basis "name"), else the option of any
    family that fits engine, body, gearbox and year best (basis "facts": Merimen does not list the car, the case says so). As pick(),
    status CLOSEST; `closest` is None only when the make has no option at all."""
    make, fams = c["make"].upper(), {}
    for o in opts.get(make, []):
        if o.get("v") and o.get("t"):
            fams.setdefault(o["t"].split()[0], []).append(o)
    words = [w for w in toks(strip_make(c.get("rcModel") or "", make)) if w not in STOP]
    best = None
    for f, group in fams.items():
        near, i = max(((_alike(w, f, make), -i) for i, w in enumerate(words)), default=(0.0, 0))
        name = words[-i] if near and family_alias(words[-i], f, make) else f   # C200 -> C-Class: the RC's own code still decides the variant
        r = pick({make: group}, {**c, "rcModel": " ".join([name] + words[1 - i if near else 1:])}, stats)
        if r["closest"] and (best is None or (near, r["score"]) > best[0]):
            best = (near, r["score"]), r
    if best is None:
        return {"pick": None, "status": "UNSURE", "top": [], "closest": None, "basis": ""}
    return {**best[1], "pick": None, "status": "CLOSEST", "basis": "name" if best[0][0] else "facts"}


# answers the user changed later: KER815 RC "SAGA 1.3L CVT" was taken as Standard in batch 3; user 2026-12-15: Saga CVT = Executive
TRUTH_OVERRIDE = {"KER815": "8889"}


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
        truth = TRUTH_OVERRIDE.get(p, truth)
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
