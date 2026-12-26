#!/usr/bin/env python3
"""What did the user change in Merimen after the autopilot finished a case? (labour-diff learning, playbook 09; read-only)
  python3 tools/batch/user_edits.py <batch> P1 [P2 …]
Prints the rows, Select Parts ticks and labour the user added / removed / changed against what the autopilot left
(state/rows_<P>_now.json + state/sel_<P>_mine.json), the misc prices and the Adj Rpt total. The live state is saved to
<batch>/user_<P>.json; the autopilot's own files are not touched."""
import json, os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from mrm import H, SESSF, ids, par, safe


def load(f):
    try: return json.load(open(f, encoding="utf-8"))
    except (OSError, ValueError): return None


def diff(a, b):
    """-> (added, removed) as multisets"""
    a, b = [json.dumps(x, ensure_ascii=False) for x in a], [json.dumps(x, ensure_ascii=False) for x in b]
    for x in list(a):
        if x in b: a.remove(x); b.remove(x)
    return [json.loads(x) for x in b], [json.loads(x) for x in a]


def one(b, p, c, e):
    from checkall import read_rows
    rows = read_rows(c, e) or []
    m = re.search(r"\{.*\}", safe("selstate.mjs", c, e, SESSF) or "", re.S); sel = json.loads(m.group(0)) if m else {}
    misc = safe("miscread.mjs", c, e, SESSF) or ""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f: f.write("%s %s %s\n" % (p, c, e))
    total = (safe("adjtotal.mjs", f.name) or "").strip(); os.remove(f.name)
    json.dump({"rows": rows, "sel": sel, "misc": misc, "total": total}, open(os.path.join(b, "user_%s.json" % p), "w"), ensure_ascii=False)
    out = ["== %s   total %s" % (p, total)]
    key = lambda R: [[r[0], r[1], r[2], r[3], r[6]] for r in R]
    if not rows: return "\n".join(out + ["  NO ROWS READ: nothing below was compared"])
    add, gone = diff(key(load(os.path.join(H, "state", "rows_%s_now.json" % p)) or []), key(rows))
    out += ["  row +  %s" % r for r in add] + ["  row -  %s" % r for r in gone]
    mine = load(os.path.join(H, "state", "sel_%s_mine.json" % p)) or {}
    for k in sorted(set(sel) | set(mine)):
        if isinstance(sel.get(k, mine.get(k)), list):
            add, gone = diff(mine.get(k) or [], sel.get(k) or [])
            out += ["  %s +  %s" % (k, x) for x in add] + ["  %s -  %s" % (k, x) for x in gone]
    return "\n".join(out + ["  misc: " + " ".join(misc.split())[:1500]])


if __name__ == "__main__":
    if len(sys.argv) < 3: sys.exit(__doc__)
    b = os.path.abspath(os.path.expanduser(sys.argv[1])); I = ids(os.path.join(b, "ids.txt"))
    print("\n".join(par(lambda p: one(b, p, *I[p][:2]), sys.argv[2:], 3)))
