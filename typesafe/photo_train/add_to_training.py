#!/usr/bin/env python3
"""2026-11-07 (user idea 3): after every finished batch, the user's FINAL photo names go into the training queue automatically.
  python3 add_to_training.py <ids.txt: PLATE caseid extid> [PLATE ...]
Reads ~/mrm-bot/photoplan.json (final names, final order), copies each photo as a 256 px JPEG into data/queue/<PLATE>/NNN.jpg and
appends "label<TAB>caseid<TAB>seq<TAB>path" rows to train_queue.tsv (a plate already queued is skipped).
2026-12-26 user "when ever what i change in 命名台 all feed to image AI model": autorun.py runs this for a case as soon as it is DONE; a photo whose
name the USER changed gets a 5th column "user" (build_n6 always learns those names, also new ones; subset_meta keeps them and repeats them).
The next label build (build_n6 ...) adds train_queue.tsv as training photos; names go through name_map.final."""
import fcntl, glob, json, os, sys
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
Q = os.path.join(HERE, "train_queue.tsv")
ids = {l.split()[0]: l.split()[1] for l in open(sys.argv[1]) if l.strip()}
plates = sys.argv[2:] or list(ids)
plan = json.load(open(os.path.expanduser("~/mrm-bot/photoplan.json")))
def changed(p):
    """{file name: final name} of the photos the user renamed on the 照片命名台 (<batch>/db/names, written by take_done.py)"""
    out = {}
    for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "db", "names", p + "-*.json")):
        try: d = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError): continue
        if d.get("name") and d.get("name") != d.get("model"): out[d.get("src") or ""] = d["name"]
    return out
lk = open(Q + ".lock", "w"); fcntl.flock(lk, fcntl.LOCK_EX)   # several cases can finish together
done = {l.split("\t")[1] for l in open(Q)} if os.path.exists(Q) else set()
n = u = 0
with open(Q, "a") as q:
    for p in plates:
        if p not in plan or ids[p] in done:
            continue
        ch = changed(p); out = os.path.join(HERE, "data", "queue", p); os.makedirs(out, exist_ok=True)
        for seq, (src, _cat, lab) in enumerate(plan[p], 1):
            if not os.path.exists(src):
                continue
            dst = os.path.join(out, "%03d.jpg" % seq)
            if not os.path.exists(dst):
                im = Image.open(src).convert("RGB"); im.thumbnail((256, 256)); im.save(dst, quality=90)
            mine = os.path.basename(src) in ch
            q.write("%s\t%s\t%d\t%s%s\n" % (lab, ids[p], seq, os.path.relpath(dst, HERE), "\tuser" if mine else "")); n += 1; u += mine
print("queued", n, "photos,", u, "with a name the user changed ->", Q)
