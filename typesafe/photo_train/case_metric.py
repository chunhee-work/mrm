#!/usr/bin/env python3
"""Per-case score (idea 6, 2026-11-15): what the user feels on the 照片命名台, not top-1 per photo.
  python3 case_metric.py pred_A.jsonl [pred_B.jsonl ...]   (several files = averaged vote, like production.json)
Prints per case: photos, wrong, wrong among confident (>= TH, silent errors the user must spot), flagged (< TH)."""
import collections, json, os, sys
TH = float(os.environ.get("TH", "0.9"))
rows = [[json.loads(l) for l in open(f)] for f in sys.argv[1:]]
c = collections.defaultdict(lambda: [0, 0, 0, 0])   # photos, wrong, silent wrong, flagged
for k in range(len(rows[0])):
    s = collections.Counter()
    for r in rows:
        for n, p in r[k]["top"]: s[n] += float(p) / len(rows)
    (n, p), lab = s.most_common(1)[0], rows[0][k]["label"]
    v = c[rows[0][k]["cid"]]; v[0] += 1; v[1] += n != lab; v[2] += n != lab and p >= TH; v[3] += p < TH
N = len(c); t = [sum(v[j] for v in c.values()) for j in range(4)]
print("cases %d · photos/case %.1f · wrong/case %.2f · silent wrong/case %.2f (conf >= %.0f%%) · flagged/case %.1f · cases with 0 wrong %d"
      % (N, t[0] / N, t[1] / N, t[2] / N, TH * 100, t[3] / N, sum(v[1] == 0 for v in c.values())))
