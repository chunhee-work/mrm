#!/usr/bin/env python3
"""PIAM IPD code (Adjuster Report slePOLICEDCODE) of a police station, from the list behind Merimen's own "Browse..." button
(ipd_codes.json, read 2026-12-26). Before that reportpar.mjs took the first code of the list: every report said BRU01 = Brunei.

  code("TRAFIK KUALA TERENGGANU", "TRAFIKKUALATERENGGANU/001/26") -> "TRG05";  None = not known, never a guess."""
import json, os, re, sys

LIST = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ipd_codes.json"), encoding="utf-8"))


def _n(s):
    s = re.sub(r"\(.*?\)", " ", (s or "").upper()).split(" - ")[0]
    s = re.sub(r"\b(BALAI|POLIS|POLICE|STATION|TRAFIK|TRAFFIC|IPD|BP|PP|DAERAH|PONDOK|CAWANGAN)\b", " ", s)
    return re.sub(r"[^A-Z]", "", s)


def code(station, reportno=""):
    for raw in (station, re.sub(r"^\s*(TRAFIK|BALAI|IPD)", "", (reportno or "").upper().split("/")[0])):
        k = _n(raw)
        if len(k) < 3:
            continue
        for hit in ({c["code"] for c in LIST if _n(c["name"]) == k}, {c["code"] for c in LIST if any(_n(s) == k for s in c["stations"])}):
            if len(hit) == 1:
                return hit.pop()
            if hit:
                break   # the same name in two districts: not known
    return None


if __name__ == "__main__":
    print(code(*sys.argv[1:3]))
