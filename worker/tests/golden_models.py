"""The golden corpus for pick_model (plan #178 PR B): every ✓ row of playbook 12's "All RCs read → model chosen" tables.

Each row is run against the option list of its make, rebuilt from model_choice_stats.json (every option adjusters chose
for that make, as Merimen lists them), with the chosen option added when the stats do not hold it. ✗ rows (a past
adjuster's wrong choice) are left out. Pure: reads two repo files, no page, no database."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "playbook" / "12-model-choices.md"
STATS = ROOT / "worker" / "autopilot_worker" / "playbook" / "model_choice_stats.json"

_ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*([\d,]*)\s*\|\s*(\d{4})?\s*\|\s*(\d\d/\d\d/\d{4})\s*\|\s*([^|]+?)\s*\|\s*✓\s*\|\s*$")


def stats() -> dict:
    return json.loads(STATS.read_text())


def options_by_make(st: dict) -> dict[str, list[str]]:
    """MAKE -> option texts (without the make), each once, in the order first seen."""
    out: dict[str, list[str]] = {}
    for key, counts in st.items():
        make = key.split("|", 1)[0]
        for full in counts:
            if full.upper().startswith(make + " "):
                t = full[len(make) + 1:]
                lst = out.setdefault(make, [])
                if t not in lst:
                    lst.append(t)
    return out


def rows() -> list[dict]:
    """Every ✓ row: rc (the RC text as written, '(import)' notes dropped), cc, year, reg, chosen 'MAKE option text'."""
    out = []
    for line in PLAYBOOK.read_text().splitlines():
        m = _ROW.match(line)
        if not m:
            continue
        rc, cc, year, reg, chosen = m.groups()
        if "RC (Buatan" in rc:
            continue
        imported = "(import)" in rc
        rc = re.sub(r"\s*\((?:import|HB|local)\)\s*", " ", rc, flags=re.I).strip()
        out.append({"rc": rc, "cc": cc.replace(",", ""), "year": year or reg[-4:], "reg": reg, "chosen": chosen.strip(), "imported": imported})
    return out


def case_of(row: dict, make: str, model: str) -> dict:
    return {"make": make, "rcModel": f"{make} / {model}", "cc": row["cc"], "transmission": "", "body": "", "jpjReg": row["reg"], "year": row["year"],
            "status_asal": "KENDERAAN IMPORT TERPAKAI" if row["imported"] else ""}


def run(pick, make_and_model, st: dict | None = None) -> tuple[list[str], int]:
    """(the RC texts whose closest option is the chosen one, how many rows could be run at all)."""
    st = stats() if st is None else st
    by_make = options_by_make(st)
    hits, ran = [], 0
    for r in rows():
        make, model = make_and_model(r["rc"])
        texts = by_make.get(make)
        if not texts or not r["chosen"].upper().startswith(make + " "):
            continue
        chosen_t = r["chosen"][len(make) + 1:]
        texts = texts if chosen_t in texts else texts + [chosen_t]
        opts = {make: [{"v": str(i), "t": t, "c": "clsMTRModelLevel1"} for i, t in enumerate(texts)]}
        ran += 1
        res = pick(opts, case_of(r, make, model), st)
        if res.get("closest") is not None and texts[int(res["closest"])] == chosen_t:
            hits.append(f"{r['rc']} | {r['reg']}")
    return hits, ran
