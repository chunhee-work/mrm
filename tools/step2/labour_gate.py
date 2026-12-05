#!/usr/bin/env python3
"""Plan #246 B2: the gate for LABOUR_TABLE, offline, on tools/mrm-bot/labour_all.json split by labour_split.py.

  python3 tools/step2/labour_gate.py [--set dev|holdout|both] [--lines N]

Per case: triggers = the submitted estimate's part rows (CP labels). cat.labs = every labour label seen in the OTHER cases of labour_all.json (one account),
except that where the table offers alternatives ("Rear Panel Assembly|Rear Panel": Merimen's list depends on the model), only the
alternatives used by OTHER cases of the same vehicle model (make + model words) count. The case's own labels are never used.
Truth = the submitted N and R (box, label) pairs. Scores: precision, recall, N recall (over N pairs).
Baseline = nearest-5: the 5 dev cases (never the case itself) with the highest Jaccard on part base names; a (box, label) pair
is predicted when at least 3 of the 5 have it. The gate (holdout only): table precision >= baseline precision, recall >= 0.50,
N recall >= 0.80. Output has no plates or case ids (the repo is public): cases are "case 1, case 2..." in a fixed order.
"""
import argparse
import collections
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import labour_table as lt  # noqa: E402

DATA = os.path.join(REPO, "tools", "mrm-bot", "labour_all.json")
SPLIT = os.path.join(HERE, "labour")


def _hashes(name):
    return {l.strip() for l in open(os.path.join(SPLIT, f"labour_{name}.txt")) if l.strip() and not l.startswith("#")}


def cases(data=None):
    data = data if data is not None else json.load(open(DATA, encoding="utf-8"))
    h = lambda c: hashlib.sha256(str(c).encode()).hexdigest()[:12]  # noqa: E731
    dev, hold = _hashes("dev"), _hashes("holdout")
    out = {"dev": [], "holdout": []}
    for x in data:
        k = h(x["cid"])
        s = "dev" if k in dev else "holdout" if k in hold else None
        if s:
            out[s].append({"key": k, "model": model_key(x.get("model")), "cp": [lt.base(p) for p in (x.get("partRows") or x.get("parts") or [])],
                           "truth": {("N", lt.norm(l)) for l in x["N"]} | {("R", lt.norm(l)) for l in x["R"] if lt.norm(l) not in {lt.norm(n) for n in x["N"]}}})
    for s in out:
        out[s].sort(key=lambda c: c["key"])
    allc = [(h(x["cid"]), model_key(x.get("model")), {lt.norm(l) for l in x["N"] + x["R"]}) for x in data]
    labs = {}
    for s in out:
        for c in out[s]:
            others = [(m, l) for k, m, l in allc if k != c["key"]]   # never the case's own labels
            own = set().union(*([l for m, l in others if m == c["model"]] or [set()]))
            labs[c["key"]] = (own, sorted(set().union(*(l for _, l in others))))
    return out, labs


def case_labs(own_every, table):
    """Every label, except that for a table alternative ("A|B") only the alternatives this model's other cases used count
    (all of them when the model used none)."""
    own, every = own_every
    drop = set()
    rules = table["rules"] if isinstance(table, dict) else table
    for r in rules:
        for e in [x if isinstance(x, str) else x["label"] for b in ("N", "R") for x in r.get(b, [])]:
            if "|" not in e:
                continue
            for sd in ("LH", "RH"):
                alts = [lt.norm(a.replace("{side}", sd).replace("{other}", "RH" if sd == "LH" else "LH")) for a in e.split("|")]
                seen = [a for a in alts if a in own]
                if seen:
                    drop |= {a for a in alts if a not in seen}
    return [l for l in every if l not in drop]


def model_key(m):
    return " ".join(str(m or "").upper().split()[:2])


def table_pred(c, labs, table):
    r = lt.run(c["cp"], case_labs(labs[c["key"]], table), table)
    return {("N", l) for l in r["N"]} | {("R", l) for l in r["R"]}, r["unmatched"]


def nearest5(c, pool):
    a = set(c["cp"])
    sim = sorted(((len(a & set(o["cp"])) / (len(a | set(o["cp"])) or 1), o["key"]) for o in pool if o["key"] != c["key"]), reverse=True)[:5]
    byk = {o["key"]: o for o in pool}
    votes = collections.Counter(p for _, k in sim for p in byk[k]["truth"])
    return {p for p, v in votes.items() if v >= 3}


def score(pairs):
    tp = fp = fn = ntp = nfn = 0
    for pred, truth in pairs:
        tp += len(pred & truth); fp += len(pred - truth); fn += len(truth - pred)
        tn = {p for p in truth if p[0] == "N"}
        ntp += len(pred & tn); nfn += len(tn - pred)
    return {"precision": tp / (tp + fp) if tp + fp else 0.0, "recall": tp / (tp + fn) if tp + fn else 0.0,
            "n_recall": ntp / (ntp + nfn) if ntp + nfn else 0.0, "tp": tp, "fp": fp, "fn": fn}


def evaluate(split, labs, table=None, pool=None):
    table = table if table is not None else lt.load()
    tab, base, unm = [], [], collections.Counter()
    for c in split:
        p, u = table_pred(c, labs, table)
        unm.update(u)
        tab.append((p, c["truth"]))
        base.append((nearest5(c, pool), c["truth"]))
    return score(tab), score(base), unm, tab


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="both", choices=("dev", "holdout", "both"))
    ap.add_argument("--lines", type=int, default=0, help="print the N first wrong lines per case (dev only)")
    a = ap.parse_args(argv)
    S, labs = cases()
    ok = True
    for name in (("dev", "holdout") if a.set == "both" else (a.set,)):
        t, b, unm, rows = evaluate(S[name], labs, pool=S["dev"])
        print(f"{name}: {len(S[name])} cases | table precision {t['precision']:.2f} recall {t['recall']:.2f} N recall {t['n_recall']:.2f}"
              f" (tp {t['tp']} fp {t['fp']} fn {t['fn']}) | nearest-5 precision {b['precision']:.2f} recall {b['recall']:.2f}"
              f" N recall {b['n_recall']:.2f}")
        if name == "holdout":
            g = t["precision"] >= b["precision"] and t["recall"] >= 0.50 and t["n_recall"] >= 0.80
            print(f"GATE {'PASS' if g else 'FAIL'}: precision {t['precision']:.2f} >= {b['precision']:.2f}, recall {t['recall']:.2f} >= 0.50,"
                  f" N recall {t['n_recall']:.2f} >= 0.80")
            ok = ok and g
        if unm:
            print(f"  {name} rule outputs not in cat.labs: " + ", ".join(f"{k} ({v})" for k, v in unm.most_common()))
        if a.lines and name == "dev":
            for i, (p, tr) in enumerate(rows, 1):
                extra, miss = sorted(p - tr), sorted(tr - p)
                if extra or miss:
                    print(f"  case {i}: extra {extra[:a.lines]} | missing {miss[:a.lines]}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
