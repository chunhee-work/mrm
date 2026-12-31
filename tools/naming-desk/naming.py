#!/usr/bin/env python3
"""照片命名台 (photo-naming review page) helper: build the page, merge the user's edits, write the upload plan.

  python3 naming.py build <out_dir> <meta.json>              -> <out_dir>/naming.html + <out_dir>/pics/<PLATE>.json
  python3 naming.py final <out_dir> <db_dir> [PLATE ...]     -> <out_dir>/final_<PLATE>.json (+ prints every user edit)
  python3 naming.py plan  <out_dir> <cases_root> [PLATE ...] -> adds/replaces <PLATE> in ~/mrm-bot/photoplan.json

<out_dir>    case_report.py output: rows_<PLATE>.json + photos/<PLATE>/NN.jpg (900 px copies for the page).
<meta.json>  {"<PLATE>": "<RC make/model text shown on the tab>"}; its keys choose which cases go on the page.
<db_dir>     ArtifactData out_dir after `list` of collections `names` and `orders` of the page
             (files <db_dir>/names/<PLATE>-NN.json and <db_dir>/orders/<PLATE>.json).
             `names` holds ONLY the photos the user renamed; `orders` only the cases the user reordered.
<cases_root> folder that holds <PLATE>/<original photo files> (the `src` of each row). The upload uses the originals.
PHOTOPLAN=<path> overrides the photoplan.json location (default ~/mrm-bot/photoplan.json).
"""
import base64, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "typesafe", "photo_train"))
from name_map import final as norm  # the user's naming rules; returns None for banned names (General View, TAIL LAMP…)
PAGE_NAMES = set(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "names.json"), encoding="utf-8")))

from name_rules import apply_case  # the shop's naming rules, one copy shared with the worker (typesafe/photo_train/name_rules.py)

CORNERS = {"Front View Right", "Front View Left", "Rear View Right", "Rear View Left"}
FTYPE = {"Odometer Reading": "Odometer Reading", "Chassis Number": "Chassis Number", "Engine Compartment": "Engine view"}


def ftype(name):
    if name in CORNERS:
        return "4 angles of vehicle photos"
    return FTYPE.get(name, "Photographs of Damaged Parts")


def rows_of(out, plate):
    return json.load(open(os.path.join(out, "rows_%s.json" % plate), encoding="utf-8"))


def plates_in(out, given):
    return given or sorted(os.path.basename(f)[5:-5] for f in glob.glob(os.path.join(out, "rows_*.json")))


PENDING = re.compile(r"\s*\(pending ([^)]*)\)")   # meta text "<car> (pending <what is missing>)"


def build(out, meta_file):
    meta = json.load(open(meta_file, encoding="utf-8"))
    # user 2026-12-31: "always put event it is missing but mark missing in the 命名台" -> every case has a tab; what is missing is a red mark on it.
    # A pending case with no photos yet has no rows file: an empty tab. Without the mark a missing rows file still stops the build.
    missing = {p: m.group(1).strip() for p, t in meta.items() if (m := PENDING.search(t))}
    meta = {p: PENDING.sub("", t).strip() for p, t in meta.items()}
    rows = {p: [] if p in missing and not os.path.exists(os.path.join(out, "rows_%s.json" % p)) else rows_of(out, p) for p in meta}
    names = set(json.load(open(os.path.join(HERE, "names.json"), encoding="utf-8")))
    for plate, rs in rows.items():
        if not rs: continue
        save = lambda rs=rs, plate=plate: json.dump(rs, open(os.path.join(out, "rows_%s.json" % plate), "w", encoding="utf-8"), ensure_ascii=False)
        for line in apply_case(rs, meta.get(plate, ""), norm, save=save):   # saved back so `final` agrees
            print(f"{plate} {line}")
        for r in rs:
            names.add(r["name"]); names.update(r.get("alts", []))  # review r14: a row with no name has no alts
    names = {n for n in map(norm, names) if n}
    js = lambda o: json.dumps(o, ensure_ascii=False).replace("</", "<\\/")
    tpl = open(os.path.join(HERE, "template.html"), encoding="utf-8").read()
    html = tpl.replace("__DATA__", js({"meta": meta, "rows": rows, "missing": missing})).replace("__NAMES__", js(sorted(names)))
    open(os.path.join(out, "naming.html"), "w", encoding="utf-8").write(html)
    os.makedirs(os.path.join(out, "pics"), exist_ok=True)
    for p, rs in rows.items():
        pics = {str(r["n"]): "data:image/jpeg;base64," + base64.b64encode(open(os.path.join(out, r["img"]), "rb").read()).decode()
                for r in rs}
        json.dump(pics, open(os.path.join(out, "pics", p + ".json"), "w"))
        # 2026-11-04 (user: "load quite long"): small first-look copies (320 px, ~10 KB each) the page shows at once; the
        # full 640 px file then replaces them in the background, and the other cases preload so a tab switch is instant
        from PIL import Image
        import io
        def small(f):
            im = Image.open(f); im.thumbnail((320, 320)); b = io.BytesIO(); im.convert("RGB").save(b, "JPEG", quality=50)
            return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
        json.dump({str(r["n"]): small(os.path.join(out, r["img"])) for r in rs}, open(os.path.join(out, "pics", p + "_s.json"), "w"))
        print(p, len(rs), "photos")
    print("publish %s/naming.html with files {\"pics/<PLATE>.json\", \"pics/<PLATE>_s.json\": ...} to the existing artifact URL" % out)


def load_db(db):
    names, orders = {}, {}
    for f in glob.glob(os.path.join(db, "names", "*.json")):
        d = json.load(open(f, encoding="utf-8")); d = d.get("data", d)
        names[(d["case"], int(d["n"]))] = d["name"]
    for f in glob.glob(os.path.join(db, "orders", "*.json")):
        d = json.load(open(f, encoding="utf-8")); d = d.get("data", d)
        orders[d.get("case") or os.path.basename(f)[:-5]] = [int(x) for x in d["order"]]
    return names, orders


def final(out, db, plates):
    # user 2026-10-30 (PRY826): the photo ORDER the user set was not uploaded because only `names` was dumped.
    # `final` refuses to run until BOTH collections were listed: after `ArtifactData list orders` (even 0 docs) do `touch <db>/orders/.listed`.
    if not os.path.exists(os.path.join(db, "orders", ".listed")) or not os.path.isdir(os.path.join(db, "names")):
        sys.exit("STOP: dump BOTH db collections first: ArtifactData list `names` AND `orders` -> %s, then `touch %s/orders/.listed`" % (db, db))
    names, orders = load_db(db)
    for p in plates_in(out, plates):
        rs = rows_of(out, p)
        if p in orders:
            by_n = {r["n"]: r for r in rs}
            rs = [by_n[n] for n in orders[p] if n in by_n] + [r for r in rs if r["n"] not in orders[p]]
        fixes = []
        for r in rs:
            raw = names.get((p, r["n"]), r["name"])
            if (p, r["n"]) in names:
                r["user"] = True
                if raw != r["name"]:
                    print("  %s #%d  model: %s  ->  user: %s" % (p, r["n"], r["name"], raw))
            # 2026-11-12 TCP2136: a name the user picked from the page list is final; name_decisions must not rewrite it
            # (an old decision turned "Door Rear Window RH" into "Door Window Regulator Rear RH").
            n = raw if (r.get("user") and raw in PAGE_NAMES) else norm(raw)
            if n is None:
                fixes.append("#%d %s" % (r["n"], raw)); n = raw
            r["name"] = n
        json.dump(rs, open(os.path.join(out, "final_%s.json" % p), "w", encoding="utf-8"), ensure_ascii=False)
        # 2026-11-06 user: parts added with Space on the page (no photo) -> extras_<PLATE>.json, Step 2 must select them too.
        # Dump the db collection `extras` into <db>/extras/ (ArtifactData list extras); an empty/missing folder = none.
        ex = sorted({(json.load(open(f, encoding="utf-8")).get("data") or json.load(open(f, encoding="utf-8"))).get("name", "")
                     for f in glob.glob(os.path.join(db, "extras", "*.json"))
                     if (json.load(open(f, encoding="utf-8")).get("data") or json.load(open(f, encoding="utf-8"))).get("case") == p} - {""})
        json.dump(ex, open(os.path.join(out, "extras_%s.json" % p), "w", encoding="utf-8"), ensure_ascii=False)
        if ex:
            print(p, "parts with no photo (Space):", ", ".join(ex))
        print(p, len(rs), "photos", "reordered" if p in orders else "", ("NEEDS A NAME (banned): " + ", ".join(fixes)) if fixes else "")


def plan(out, root, plates):
    pf = os.environ.get("PHOTOPLAN") or os.path.expanduser("~/mrm-bot/photoplan.json")
    pp = {}
    for p in plates_in(out, plates):
        fp = os.path.join(out, "final_%s.json" % p)
        if not os.path.exists(fp):
            sys.exit("run `final` first: %s missing" % fp)
        rs = json.load(open(fp, encoding="utf-8"))
        missing = [r["src"] for r in rs if not os.path.exists(os.path.join(root, p, r["src"]))]
        if missing:
            sys.exit("%s: original photos not found under %s/%s: %s" % (p, root, p, missing[:5]))
        pp[p] = [[os.path.join(root, p, r["src"]), ftype(r["name"]), r["name"]] for r in rs]
        print(p, len(rs), "photos ->", pf)
    merge_json(pf, pp)


def merge_json(pf, new):
    """2026-12-02 (the website worker runs several cases' scripts at once): photoplan.json holds every case of the host. Read, add
    this run's plates and write under a file lock, and swap the file in whole, so two runs never drop each other's plate and a
    reader (uploadphotos.mjs, chkorder.mjs) never meets half a file."""
    import fcntl
    import tempfile
    with open(pf + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        pp = json.load(open(pf, encoding="utf-8")) if os.path.exists(pf) else {}
        pp.update(new)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(pf)), prefix=".photoplan.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(pp, f, ensure_ascii=False)
            os.chmod(tmp, 0o644)
            os.replace(tmp, pf)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 3 or a[0] not in ("build", "final", "plan"):
        sys.exit(__doc__)
    {"build": lambda: build(a[1], a[2]), "final": lambda: final(a[1], a[2], a[3:]), "plan": lambda: plan(a[1], a[2], a[3:])}[a[0]]()
