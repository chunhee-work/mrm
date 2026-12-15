#!/usr/bin/env python3
"""Per-case photo naming for the 照片命名台 review page (user workflow 2026-10-16).
  .venv/bin/python case_report.py <case_dir> <PLATE> "<vehicle model>" <out_dir>
Names every photo in the folder with predict_case.py, puts the identification shots first when the folder
order is wrong, applies the opening rule, and writes <out_dir>/rows_<PLATE>.json + photos/<PLATE>/NN.jpg."""
import glob, json, os, re, subprocess, sys
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from name_rules import FIX, alts_of, pick  # old training spellings; one copy shared with naming.py and the worker
OPEN = ["Front View Right", "Front View Left", "Rear View Right", "Rear View Left"]
ID_ORDER = ["Interior View", "Road Tax", "Odometer Reading", "Chassis Number", "Engine Compartment"]
VIEW_MARGIN = float(os.environ.get("VIEW_MARGIN", "0.3"))   # how much better the model's corner order must be than the shooting order


def key(f):
    b = os.path.basename(f); m = re.match(r"(\d+)", b)
    return (int(m.group(1)) if m else 10 ** 9, int((re.search(r"\((\d+)\)", b) or [0, 0])[1]), b)


from name_map import final as _final


def name_of(p):
    """best model name after the user's naming rules (name_map.final); names the user banned fall to the next guess"""
    return pick([t[0] for t in p["top"]], _final)[0]


def viewish(p):
    """the model sees an outside view of the car in this photo (any Front/Rear View name in its top 3)"""
    return any(re.match(r"^(Front|Rear) View\b", FIX.get(t[0], t[0])) for t in p["top"][:3])


def is_view(p):
    n = name_of(p)
    return bool(re.search(r"\bview\b", n, re.I)) and n not in ("Interior View",) or n in OPEN


def arrange(P):
    """Identification block = 4 corner views, then Interior View/Road Tax, Odometer, Chassis, Engine Compartment.
    user 2026-10-16 'if u detect then u arrange'; user 2026-10-30 (PRY826): whenever the folder order is wrong (corner views
    not first, ID shots not right after them) Claude arranges it in the 照片命名台 BEFORE the user reviews — the user should
    never have to drag the opening shots. Looks at the first 16 photos only."""
    W = WI = len(P)   # user 2026-10-30: look through ALL photos, first to last
    ids = []
    for n in ID_ORDER:
        hit = [i for i in range(WI) if name_of(P[i]) == n and P[i]["conf"] >= 0.5]
        ids += hit if n == "Engine Compartment" else hit[:1]
    # user 2026-12-15 (b18 CCC2817: the 4 corner shots were re-sorted by the model's wrong view guesses; "be flexible, not always
    # fixed with the start 4 image"): the corner views are the first 4 photos in SHOOTING order (19 past cases: 17 had exactly
    # FVR, FVL, RVR, RVL as files 1-4 in the user's final names), kept in that order. A photo there that the model does not see
    # as a view at all (no view in its top 3) is NOT forced into a corner name, and no photo is pulled in from further down
    # (AED4645 / WUH8189 / DBB1830: a straight Front View / a damage shot was pulled in and named a corner).
    first = [i for i in range(W) if i not in ids][:4]
    views = [i for i in first if viewish(P[i])]
    # user 2026-12-15 "if can help me to arrange when the order is wrong": the model's corner-view probabilities are reliable
    # (b14-b17: 56/56 corner names right whenever it gave one; CCC2817 1001-1004 all right too, the old sort used its top-1
    # "Front View"/"Bonnet" instead). Put the 4 into FVR, FVL, RVR, RVL by the best assignment of those probabilities, and only
    # when it beats the shooting order clearly (MARGIN); a tie keeps the file order.
    if len(views) == 4:
        import itertools
        pr = lambda i, n: max([c for t, c in P[i]["top"] if FIX.get(t, t) == n] or [0.0])
        score = lambda perm: sum(pr(i, OPEN[k]) for k, i in enumerate(perm))
        best = max(itertools.permutations(views), key=score)
        if score(best) > score(tuple(views)) + VIEW_MARGIN:
            views = list(best)
    if not ids and len(views) < 4:
        return list(range(len(P))), False
    want = views + sorted(ids, key=lambda i: (ID_ORDER.index(name_of(P[i])), i))
    order = want + [i for i in range(len(P)) if i not in want]
    return order, order != list(range(len(P)))


def main(case_dir, plate, vehicle, out):
    fs = sorted([f for f in glob.glob(os.path.join(case_dir, "*")) if re.search(r"\.jpe?g$", f, re.I)], key=key)
    r = subprocess.run([os.path.join(HERE, ".venv/bin/python"), os.path.join(HERE, "predict_case.py"),
                        "auto"] + fs,
                       capture_output=True, text=True, env=dict(os.environ, VEHICLE=vehicle), cwd=HERE)
    P = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
    order, moved = arrange(P)
    os.makedirs(os.path.join(out, "photos", plate), exist_ok=True); rows = []
    # user 2026-10-16: photos are sometimes MISSING. The corner views are the photos before the first ID shot
    # (Interior View / Road Tax / Odometer / Chassis); with fewer than 4, name them from the model's view guess and flag them.
    PO = [P[i] for i in order]
    first_id = next((k for k, p in enumerate(PO[:12]) if name_of(p) in ID_ORDER[:4] and p["conf"] >= 0.5), 4)
    nviews = min(first_id, 4)
    for k, p in enumerate(PO, 1):
        name, how = name_of(p), "model"
        if k <= nviews:
            if nviews == 4:
                name, how = OPEN[k - 1], "rule"
            else:   # missing corner view(s): keep the model's own view name if it has one, else the next in order; user checks
                vn = [t[0] for t in p["top"] if FIX.get(t[0], t[0]) in OPEN]
                name, how = (vn[0] if vn else OPEN[k - 1]), "check"
        elif k == nviews + 1 and name in ("Front Windscreen", "Interior View"):
            name, how = "Interior View", "rule"
        im = Image.open(p["file"]).convert("RGB"); im.thumbnail((900, 900))
        fn = "photos/%s/%02d.jpg" % (plate, k); im.save(os.path.join(out, fn), quality=82)
        rows.append(dict(n=k, name=name, conf=p["conf"] if how != "check" else min(p["conf"], .5), how=how if how != "check" else "model",
                         jev=p.get("jev", False), alts=alts_of([t[0] for t in p["top"]], name, _final), src=os.path.basename(p["file"]), img=fn))
    have = {r["name"] for r in rows[:12]}
    missing = [n for n in OPEN + ["Odometer Reading", "Chassis Number", "Engine Compartment"] if n not in have]
    if not ({"Interior View", "Road Tax"} & have): missing.insert(4, "Interior View / Road Tax")
    if missing: print("%s pending %s photo" % (plate, ", ".join(missing)))
    json.dump(rows, open(os.path.join(out, "rows_%s.json" % plate), "w"), ensure_ascii=False)
    print(plate, len(rows), "photos", "REORDERED" if moved else "order kept", sum(r["conf"] < .6 and r["how"] == "model" for r in rows), "unsure")


if __name__ == "__main__":
    main(*sys.argv[1:5])
