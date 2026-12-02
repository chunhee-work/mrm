#!/usr/bin/env python3
"""Plan #246 B2: split the submitted estimates in tools/mrm-bot/labour_all.json into dev and holdout BEFORE any labour rule is
written (this file and its output are the first commit of PR 2, so the order is auditable in the PR history).

  python3 tools/step2/labour_split.py            # writes tools/step2/labour/{labour_dev.txt,labour_holdout.txt}
  python3 tools/step2/labour_split.py --check    # exit 1 when the written lists differ from a fresh split

- Left out: every case whose plate or case id is named in the files the labour lessons came from (playbook 07, playbook 10, the
  sinar batch memory files), and the sandbox case (reset_test_case.py TEST_CIDS: it is DCD4004, a lesson case, under another
  plate), so no rule is measured on the case it was written from.
- Holdout = Merimen case id with an odd last digit; dev = the rest. Rules are written looking at dev only; the gate uses holdout only.
- The lists hold only the first 12 characters of sha256(case id): never plates or case ids (the repo is public). Each list starts
  with the sha256 of the labour_all.json it read and the counts.
"""
import hashlib
import json
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DATA = os.path.join(REPO, "tools", "mrm-bot", "labour_all.json")
LESSON_FILES = ["playbook/07-select-parts-and-labour.md", "playbook/10-car-models.md", "memory/mistakes-log-sinar-batch2.md",
                "memory/labour-reference-sinar-batch.md"]
OUT = os.path.join(REPO, "tools", "step2", "labour")


def case_hash(cid) -> str:
    return hashlib.sha256(str(cid).encode()).hexdigest()[:12]


def lesson_plates(root=REPO, files=LESSON_FILES) -> set:
    """Plates and case ids named in the lesson files, plus the sandbox case ids."""
    names = set()
    for f in files:
        try:
            txt = open(os.path.join(root, f), encoding="utf-8").read()
        except OSError:
            sys.exit(f"lesson file missing: {f}")
        names |= {p.replace(" ", "") for p in re.findall(r"\b[A-Z]{1,3}\s?[0-9]{1,4}\s?[A-Z]?\b", txt)}
        names |= set(re.findall(r"\b\d{8}\b", txt))
    rt = open(os.path.join(root, "tools", "batch", "reset_test_case.py"), encoding="utf-8").read()
    names |= set(re.findall(r"\d{8}", re.search(r"^TEST_CIDS\s*=\s*(.+)$", rt, re.M).group(1)))
    return names


def split(cases, lessons):
    """-> (dev hashes, holdout hashes, left-out count); both lists sorted, so the output does not depend on file order."""
    dev, hold, out = [], [], 0
    for c in cases:
        if str(c.get("plate", "")).replace(" ", "").upper() in lessons or str(c["cid"]) in lessons:
            out += 1
            continue
        (hold if int(str(c["cid"])[-1]) % 2 else dev).append(case_hash(c["cid"]))
    return sorted(dev), sorted(hold), out


def render(name, hashes, data_sha, total, left_out):
    return (f"# {name}: first 12 chars of sha256(Merimen case id), one per line (plan #246 B2)\n"
            f"# labour_all.json sha256 {data_sha}\n# cases {total}, left out (lesson cases) {left_out}, in this list {len(hashes)}\n"
            + "".join(h + "\n" for h in hashes))


def main(argv):
    raw = open(DATA, "rb").read()
    data_sha = hashlib.sha256(raw).hexdigest()
    cases = json.loads(raw)
    dev, hold, out = split(cases, lesson_plates())
    files = {"labour_dev.txt": render("dev", dev, data_sha, len(cases), out),
             "labour_holdout.txt": render("holdout", hold, data_sha, len(cases), out)}
    if "--check" in argv:
        bad = [f for f, t in files.items() if not os.path.exists(os.path.join(OUT, f)) or open(os.path.join(OUT, f)).read() != t]
        print("split differs: " + ", ".join(bad) if bad else "split unchanged")
        return 1 if bad else 0
    os.makedirs(OUT, exist_ok=True)
    for f, t in files.items():
        open(os.path.join(OUT, f), "w").write(t)
    print(f"cases {len(cases)}, left out {out}, dev {len(dev)}, holdout {len(hold)}, labour_all.json sha256 {data_sha[:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
