"""One website case laid out as a Mac batch folder, so the owner's batch scripts run on it unchanged (egm-mac/design.md, owner 2026-11-29:
"the worker runs the Mac scripts, not a rewritten workflow").

<root>/<case id>/            the batch folder (one case = one batch: a batch-level stop never touches another case)
  <PLATE>/<file>              the case's PDFs and the original photos (desk `src_name`), as intake.py lays them out
  data/<PLATE>.json           {"case": createpar2 fields, "report": reportpar fields, "missing": [], "notes": []}: what the Mac's
                              step-1 agents write by hand (playbook 01 / tools/mrm-bot/README.md); here it comes from the site's own
                              read of the documents (`cases.case_data`) through the same rules the worker already holds
  report/rows_<PLATE>.json    the naming desk in the shape photos.py/case_report.py writes (so phase_a skips its photo model)
  db/names|orders|extras/     the desk's edits in the shape the 照片命名台 dump has (naming.py final reads it in Phase B)
  meta.json, ids.txt          what phase_a writes on the Mac; ids.txt only once the Merimen case exists

Nothing here touches Merimen. A field the bundle lacks raises SpecError like the worker's own steps, so the case waits for the
document that holds it (create_spec.pending_doc)."""

from __future__ import annotations

import io
import json
import os
import re

from .create_spec import INS_FULL, SpecError, Spec, build_spec
from .report_spec import build_report, resolve_impact

_TIME = re.compile(r"\b(\d{1,2}):(\d{2})\b")
_FORMATS = os.path.join(os.path.dirname(__file__), "playbook", "step1-formats.json")
_CITY_COUNTS: dict[str, dict[str, int]] | None = None


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())


def city_pattern(city: str, state: str) -> str:
    """The city as the Mac data holds it (formats.json cities_by_state: the values past batches really used, with how often). Some are
    Merimen city PATTERNS ("Kemaman|Chukai"): reportpar.mjs selects the city with new RegExp(city), and the pattern is there because
    Merimen's option may carry the OTHER name. Of the values of that state that name the town, the most used one wins ("Kuala Terengganu"
    80 times beats "Kuala Terengganu|Kuala Nerus" once; "Kemaman|Chukai" 50 beats "Kemaman" 4). A town in no value, or a city that already
    is a pattern, is returned unchanged."""
    global _CITY_COUNTS
    c = _s(city)
    if not c or "|" in c:
        return c
    if _CITY_COUNTS is None:
        try:
            with open(_FORMATS, encoding="utf-8") as f:
                cbs = json.load(f).get("cities_by_state") or {}
            _CITY_COUNTS = {st: {k: int(n) for k, n in v.items()} for st, v in cbs.items() if isinstance(v, dict)}
        except (OSError, ValueError):
            _CITY_COUNTS = {}
    st = _norm(re.sub(r"\s*\(.*\)", "", state or ""))
    if not st:
        return c
    counts: dict[str, int] = {}
    for k, v in _CITY_COUNTS.items():  # "Terengganu" also takes the old "Terengganu Darul Iman" rows; Pulau Pinang its Island / Mainland rows
        if _norm(k).startswith(st):
            for val, n in v.items():
                counts[val] = counts.get(val, 0) + n
    hits = [(n, val) for val, n in counts.items() if _norm(c) in (_norm(x) for x in val.split("|"))]
    return max(hits)[1] if hits else c


def _s(v) -> str:
    return re.sub(r"\s+", " ", v).strip() if isinstance(v, str) else ""


_RX = re.compile(r"([.^$*+?()\[\]{}|\\/])")


def workshop_keys(name: str) -> tuple[str, str]:
    """(Lookup keyword, row match) for createpar2_sinar.mjs. The keyword is typed into the Lookup filter, which matches from the start
    of the name, so the first three words; the match must hit exactly the user's workshop row, so the whole name (playbook 02:
    plain "Extreme" picked another workshop). createpar2 builds a RegExp from the match and clicks the FIRST tr/a/td it hits, so the
    match is the escaped whole name anchored at both ends (a cell or link holding exactly that name, with an optional "(HQ)"):
    "Bengkel Ali" never picks "Bengkel Ali Jaya". Hyphens stay as they are (the script turns them into "."); spaces stay plain so
    phase_a.py's check of the owner's workshops still finds their names in it. No cell matching -> no repairer -> phase_a.py stops."""
    words = re.sub(r"\s*\(HQ\)\s*$", "", _s(name), flags=re.I).split()
    # The Lookup row is "Motor Repairer - <name> - <town>" in one cell (WUH1984 2026-12-11: the old ^name$ match never hit such a row), or the name
    # alone in its own cell: the name must start the text or follow " - ", and end the text or be followed by " - " ("Bengkel Ali" is not "Bengkel Ali Jaya").
    return " ".join(words[:3]).lower(), r"(^|\s-\s)\s*" + _RX.sub(r"\\\1", " ".join(words)) + r"( \(HQ\))?\s*(\s-\s|$)"


def side_of(impact: str, photo_names: list[str]) -> str:
    """`side` as the Mac's step-1 agents write it: right-side / left-side when the damage photos name one side more (RH / LH), else
    `side` (narrpar.mjs then writes "side portion"). Front and rear stay as they are."""
    if impact != "side":
        return impact
    rh = sum(1 for n in photo_names if re.search(r"\bRH\b|\bright\b", n or "", re.I))
    lh = sum(1 for n in photo_names if re.search(r"\bLH\b|\bleft\b", n or "", re.I))
    return "right-side" if rh > lh else "left-side" if lh > rh else "side"


def case_part(spec: Spec, case_data: dict, impact: str) -> dict:
    """The `case` block createpar2_sinar.mjs and phase_a.py read (keys: playbook 02 line 4, tools/mrm-bot/README.md)."""
    af = (case_data or {}).get("at_fault") or {}
    drv, own = af.get("driver") or {}, af.get("owner") or {}
    police = (case_data or {}).get("police") or {}
    t = _TIME.search(_s(police.get("accident_datetime")))
    kw, match = workshop_keys(spec.workshop_name)
    owner_name = _s(own.get("name")) or spec.atfault.get("owner_name", "")
    # playbook 01: owner unknown or owner without an NRIC -> the at-fault DRIVER (batch 13: 2 cases had the owner null and the check read found
    # no owner number; the data really used held the driver's NRIC, as the owner was the driver)
    same_person = not owner_name or _norm(owner_name) == _norm(_s(drv.get("name")))
    owner_nric = _s(own.get("nric")) or (_s(drv.get("nric")) if same_person else "")
    addr = lambda p, d: {f"{p}Addr": _s(d.get("address")), f"{p}State": _s(d.get("state")), f"{p}City": _s(d.get("city")),  # noqa: E731
                         f"{p}Postcode": _s(str(d.get("postcode") or ""))}
    return {
        "insCOID": spec.ins_coid, "insName": INS_FULL.get(spec.ins_coid, spec.insurer), "branchMatch": spec.branch_match, "polcover": {"Fire|TPFT": "TP, Fire & Theft"}.get(spec.polcover, spec.polcover),  # the Mac data holds the cover text (formats.json), createpar2 matches it as a regex
        "insVehClass": "Private/Company",
        "acc": {"date": spec.acc_date, "time": spec.acc_hour or (f"{int(t.group(1)):02d}" if t else ""), "impact": impact},
        "client": {"name": spec.client.get("name", ""), "nric": spec.client.get("nric", ""), "isCompany": bool(spec.client.get("is_company")),
                   "phone": spec.client.get("phone", ""), "insCOID": spec.client.get("ins_coid", ""), "policy": spec.client.get("policy", ""),
                   "insName": _s(((case_data or {}).get("client_policy") or {}).get("insurer"))},
        "veh": {"make": spec.veh.get("make", ""), "rcModel": (f"{spec.veh['make']} / {spec.veh['rc_model']}" if spec.veh.get("make") and spec.veh.get("rc_model") else spec.veh.get("rc_model", "")),  # "MAKE / MODEL" as on the RC (lessons 2026-12-09)
                "fuel": _s(((case_data or {}).get("client_vehicle") or {}).get("fuel")) or "Petrol", "status": _s(((case_data or {}).get("client_vehicle") or {}).get("status_asal")),
                "cc": spec.veh.get("cc", ""),
                "body": spec.veh.get("body", ""), "transmission": spec.veh.get("transmission", ""), "year": spec.veh.get("year", ""),
                "chassis": spec.veh.get("chassis", ""), "regDate": spec.veh.get("reg_date", ""), "odo": "",
                # Mac b16 2026-12-10: the model text as OUR client's insurance schedule prints it (the second check supplies it as
                # client_policy.vehicle_model); pick_model takes the grade from it when the RC names none
                "schedModel": spec.veh.get("sched_model", "")},
        "atfault": {"plate": spec.atfault.get("plate", ""), "policy": spec.atfault.get("policy", ""), "from": spec.atfault.get("from", ""),
                    "to": spec.atfault.get("to", ""), "isCoverNote": bool(spec.atfault.get("is_cover_note")),
                    "ownerName": owner_name, "ownerNric": owner_nric,
                    "ownerIsCompany": bool(spec.atfault.get("owner_is_company")),
                    "driverName": _s(drv.get("name")), "driverNric": _s(drv.get("nric")), **addr("driver", drv), **addr("owner", own)},
        "workshopKeyword": kw, "workshopMatch": match,
    }


def report_part(case_data: dict, *, workshop: dict, photo_names: list[str], extras: dict | None, at_fault_plate: str) -> dict:
    """The `report` block reportpar / disclabourpar / narrpar read. `cid`, `extid` and `adjFile` are set by phase_a.py itself once the
    case exists (step 5), so the placeholders here never reach Merimen."""
    r = build_report(case_data, case_id="0", ext_id="0", workshop=workshop, photo_names=photo_names, extras=extras)
    for k in ("cid", "extid", "adjFile"):
        r.pop(k, None)
    veh = r.get("veh") or {}
    if "labour" in veh:  # reportpar.mjs reads the labour type as veh.body (ddlbLABTYPE)
        veh["body"] = veh.pop("labour")
    if r.get("lossDescCat") in ("Head to Rear", "Head to Side", "Head on collision"):  # the full Merimen text, as the Mac data holds it (formats.json); reportpar matches it as a regex
        r["lossDescCat"] = "Collision- " + r["lossDescCat"]
    for who in ("insured", "insDriver", "claimant", "clmDriver"):  # the Merimen city pattern, as the Mac data holds it (formats.json)
        p = r.get(who)
        if isinstance(p, dict) and p.get("city"):
            p["city"] = city_pattern(p["city"], _s(p.get("state")))
    if r.get("lossCity"):
        r["lossCity"] = city_pattern(r["lossCity"], _s(r.get("lossState")))
    r["afplate"] = at_fault_plate
    r["tpKind"] = {"Motor Cycle": "m/cycle", "Lorry": "lorry", "Commercial Vehicle": "lorry", "Bus": "bus"}.get(r.get("collType"), "m/car")  # narrpar: "a third party m/cycle reg. no. …"
    return r


def data_json(case: dict, *, profile: dict, workshop: dict, photo_names: list[str], extras: dict | None = None) -> dict:
    """data/<PLATE>.json for one case. Raises SpecError (missing_data, insurer_unknown, ...) like the worker's create step."""
    cd = case.get("case_data") or {}
    plate = _s(case.get("plate")).upper().replace(" ", "")
    spec = build_spec(cd, plate, profile, workshop)
    impact, impact_note = resolve_impact(cd, photo_names, extras)
    impact = side_of(impact, photo_names)
    rep = report_part(cd, workshop=workshop, photo_names=photo_names, extras=extras, at_fault_plate=spec.atfault.get("plate", ""))
    rep["impact"] = impact
    c = case_part(spec, cd, impact)
    c["veh"]["odo"] = _s(str((rep.get("veh") or {}).get("odo") or ""))
    notes = list(spec.warnings) + [n for n in rep.get("cityGuessed") or [] if n] + ([impact_note] if impact_note else [])
    return {"case": c, "report": rep, "missing": [], "notes": list(dict.fromkeys(notes))}


def _id_key(r: dict) -> tuple:
    i = str(r.get("id") or "")
    return (0, int(i), "") if i.isdigit() else (1, 0, i)  # numeric ids by number: "100" after "99"


def photo_file(r: dict) -> str:
    """The photo's file name in <batch>/<PLATE>/: the desk id in front, so two photos the web kept (different content) that share a
    name (iOS image.jpg, WhatsApp WA0001 from two chats) never overwrite each other and upload as one image twice. Always a JPG
    name: write_batch makes the photo one (_jpeg)."""
    stem, ext = os.path.splitext(os.path.basename(str(r["src_name"])))
    return f"{r.get('id')}_{stem}{ext if ext.lower() in ('.jpg', '.jpeg') else '.jpg'}"


def _jpeg(raw: bytes) -> bytes:
    """The website takes PNG and WebP photos too, Merimen's photo list (and chkorder.mjs, which counts its "Load JPG" rows) only JPG:
    such a photo is made a JPEG (review 2026-12-22). A JPEG goes on as it is, and so does a file no picture can be read from: the
    photo check after the upload then says what is missing."""
    if raw[:2] == b"\xff\xd8":
        return raw
    from PIL import Image, ImageOps

    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGBA")
        page = Image.new("RGB", im.size, "white")  # a see-through part would turn black
        page.paste(im, mask=im.getchannel("A"))
        out = io.BytesIO()
        page.save(out, "JPEG", quality=92)
        return out.getvalue()
    except Exception:  # noqa: BLE001  (whatever Pillow says about a file it cannot read)
        return raw


_SIDE = re.compile(r"\b(LH|RH)\b")


def _side(name: str) -> str | None:
    got = set(_SIDE.findall(name or ""))
    return got.pop() if len(got) == 1 else None


def _typed(r: dict) -> bool:
    """This photo's name is the user's: typed over the model's, given to a photo the model never named (review r22, r23), or the model's own
    name that the user confirmed (`touched`: the website stores such a name as no name of the user's)."""
    own, model = r.get("final_name"), r.get("model_name")
    return bool(own and own != model) or bool(r.get("touched") and (own or model))


def fix_lone_sides(desk: list[dict]) -> tuple[list[dict], list[tuple[str, str]]]:
    """Owner 2026-11-30 (NCH5773, playbook 03): the photographer walks round the car, so one or two RH names in a run of LH photos
    (or the reverse) are a naming mistake. #48/#49 "Quarter Liner RH" and #51 "Rear Lamp Panel RH" sat between LH names the user
    had typed; they were the model's names, left as they were, and pulled RH parts into the estimate.

    In the desk order, names with no side (Rear Panel, views) are skipped. A run of at most 2 sided names that the user did NOT
    type is flipped to the other side when the nearest sided name before AND after it are the other side; a run at the start or
    end needs that one neighbour to be a name the user typed, and the other side must have at least twice as many names in the case
    (the side the photographer was on). A name the user typed or confirmed is never changed. Returns (new desk rows, the
    [(old, new)] changes); a flipped row gets the new name as its final name, so Phase B relabels the photo and plans from it."""
    rows = [r for r in desk or [] if r.get("src_name")]
    eff = [r.get("final_name") or r.get("model_name") or "" for r in rows]
    typed = [_typed(r) for r in rows]  # as desk_layout
    sided = [i for i, nm in enumerate(eff) if _side(nm)]
    flip: dict[int, str] = {}
    k = 0
    while k < len(sided):
        s = _side(eff[sided[k]])
        j = k
        while j + 1 < len(sided) and _side(eff[sided[j + 1]]) == s:
            j += 1
        run = sided[k:j + 1]
        near = [x for x in (sided[k - 1] if k else None, sided[j + 1] if j + 1 < len(sided) else None) if x is not None]
        o = "LH" if s == "RH" else "RH"
        many = sum(_side(eff[i]) == o for i in sided) >= 2 * sum(_side(eff[i]) == s for i in sided)  # the other side is the walk's side
        if len(run) <= 2 and near and many and not any(typed[i] for i in run) and (len(near) == 2 or typed[near[0]]):
            for i in run:
                flip[i] = _SIDE.sub(o, eff[i])
        k = j + 1
    if not flip:
        return list(desk or []), []
    idx = {id(r): i for i, r in enumerate(rows)}
    out = [dict(r, final_name=flip[idx[id(r)]]) if id(r) in idx and idx[id(r)] in flip else r for r in desk]
    return out, [(eff[i], flip[i]) for i in sorted(flip)]


def desk_layout(plate: str, desk: list[dict], extras: list | None = None) -> tuple[list[dict], dict, dict, list[str]]:
    """(rows_<PLATE>.json, names {n: final name the user changed}, order [n, ...], extras) from the desk rows.

    `n` is fixed by the photo's id (the order the photos arrived), so Phase A and Phase B number a photo the same way even after the
    user reordered the desk; the desk's current order is written as the user's order. The model's name is the row's name (what
    Phase A uploads); a final name that differs is a user edit (what Phase B relabels to)."""
    rows = [r for r in desk or [] if r.get("src_name")]
    by_id = sorted(rows, key=_id_key)
    num = {id(r): k for k, r in enumerate(by_id, 1)}
    # img: the photo itself, relative to report/ (naming.py build reads it for the page thumbnails; the worker never publishes them)
    out = [{"n": num[id(r)], "name": r.get("model_name") or r.get("final_name") or "", "conf": 1.0, "how": "desk",
            "src": photo_file(r), "img": os.path.join("..", plate, photo_file(r))} for r in by_id]
    # review r22: a photo the model never named (named by hand) is a user name too, so naming.py keeps a desk-list name as picked
    # ("Exhaust Silencer" was rewritten to "Rear Exhaust Pipe" by name_decisions, with no word)
    names = {num[id(r)]: r.get("final_name") or r["model_name"] for r in by_id if _typed(r)}
    order = [num[id(r)] for r in rows]  # the desk rows come in the user's order (ORDER BY position)
    ex = sorted({_s(x.get("name") if isinstance(x, dict) else x) for x in extras or []} - {""})
    return out, names, order, ex


def write_batch(root: str, case: dict, data: dict, *, desk: list[dict], files: list[tuple[str, bytes]], photos: dict[str, bytes],
                extras: list | None = None, ids: tuple[str, str] | None = None, model_text: str = "") -> str:
    """Write the batch folder; returns its path. `files` = [(file name, bytes)] of the PDFs; `photos` = {photo_file(desk row): bytes}."""
    plate = _s(case.get("plate")).upper().replace(" ", "")
    b = os.path.join(root, str(case["id"]))
    for d in (plate, "data", "report", "db/names", "db/orders", "db/extras"):
        os.makedirs(os.path.join(b, d), exist_ok=True)
    for f in os.listdir(os.path.join(b, plate)):  # a PDF the user removed on the site must not be uploaded by a later Phase A
        if f.lower().endswith(".pdf"):
            os.remove(os.path.join(b, plate, f))
    used: set[str] = set()
    for name, raw in list(files) + [(n, _jpeg(r) if r else r) for n, r in photos.items()]:
        safe = os.path.basename(name)
        if safe and raw:
            stem, ext = os.path.splitext(safe)
            k = 1
            while safe.lower() in used:  # two PDFs with one name: both kept (phase_a.py uploads every PDF in the folder)
                k += 1; safe = f"{stem}_{k}{ext}"
            used.add(safe.lower())
            dest = os.path.join(b, plate, safe)
            tmp = dest + ".part"
            with open(tmp, "wb") as f:  # whole or not at all: mac_phase.kept_photo reuses a photo found here on the next run
                f.write(raw)
            os.replace(tmp, dest)
    _dump(os.path.join(b, "data", f"{plate}.json"), data)
    for d in ("db/names", "db/extras"):  # the desk as it is NOW: a name changed back or an extra removed must not come back
        for f in os.listdir(os.path.join(b, d)):
            if f.endswith(".json"):
                os.remove(os.path.join(b, d, f))
    rows, names, order, ex = desk_layout(plate, desk, extras)
    _dump(os.path.join(b, "report", f"rows_{plate}.json"), rows)
    model = {r["n"]: r["name"] for r in rows}
    for n, nm in names.items():  # "model" like the Mac desk's ArtifactData rows: sync_check.py reads d["model"] for every edit
        _dump(os.path.join(b, "db", "names", f"{plate}-{n:02d}.json"), {"case": plate, "n": n, "name": nm, "model": model.get(n, "")})
    _dump(os.path.join(b, "db", "orders", f"{plate}.json"), {"case": plate, "order": order})
    open(os.path.join(b, "db", "orders", ".listed"), "w").close()  # naming.py final refuses to run without it (both collections dumped)
    for i, nm in enumerate(ex, 1):
        _dump(os.path.join(b, "db", "extras", f"{plate}-{i:02d}.json"), {"case": plate, "name": nm})
    meta = os.path.join(b, "meta.json")
    if model_text or not os.path.exists(meta):
        _dump(meta, {plate: model_text or data["case"]["veh"].get("rcModel", "")})
    if ids:
        with open(os.path.join(b, "ids.txt"), "w") as f:
            f.write(f"{plate} {ids[0]} {ids[1]}\n")
    return b


def _dump(path: str, obj) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


__all__ = ["SpecError", "case_part", "data_json", "desk_layout", "report_part", "workshop_keys", "write_batch"]
