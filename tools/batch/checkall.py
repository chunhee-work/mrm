#!/usr/bin/env python3
"""ONE command for the end-of-batch checks (playbook 07/08/09), all cases in parallel.

  python3 checkall.py <batch_dir> [PLATE ...]

Per case it prints only problems:
  - EMPTY COND   rows with no Damage Condition
  - NO PRICE     rows with N/A / 0.00 price           (fix: fillprices.py)
  - QTY2 NO CMT  qty-2 sensor/bracket/hinge/strut rows without "LH & RH" comment
  - HINGE        a lone Boot Lid / Tailgate Hinge row that is not qty 2
  - DOOR?        Door Front/Rear LH/RH part with no photo of that door (Thatcham auto-add, Saga/Myvi)
  - CMT NOT NEEDED / HINGE NO CMT / AIRCON MISC / CHASSIS SET   user rules 2026-10-30
  - SYNC         photo name <-> estimate row problems (tools/naming-desk/sync_check.py), if <batch_dir>/db_names exists
  - TOTAL        Adj Rpt total (Claim Subfolder page); "< 6000" is flagged
  - WINDSCREEN?  Windscreen Front part with no windscreen photo (Thatcham auto-add from N Front Pillar Outer; finish.py deletes it)
Needs <batch_dir>/ids.txt; photo names from <batch_dir>/report/final_<P>.json + extras (else ~/mrm-bot/photoplan.json).
2026-12-06, no second read of what was just read: ROWS_STATE=1 = ~/mrm-bot/state/rows_<P>_now.json is fresh (finish.py wrote it);
REUSE=P1,P2 = applyall.mjs read those cases back seconds ago and nothing changed since (state/fresh_<P>.json: comments, empty
conditions, total; state/sel_<P>_now.json) -> no Merimen page is opened for them.
2026-12-22: the pages of one case are read at the same time, and the comments come from the rows (cmtread.mjs only for old short rows).
ROWS_LIVE=P1,P2 = finish.py changed those cases after the rows file was written -> read the rows here, even with ROWS_STATE=1;
SEL_STATE=P1,P2 = state/sel_<P>_now.json is what Select Parts shows now -> selstate.mjs is not run for them.
"""
import json, os, re, subprocess, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mrm import safe, par, ids, wait_login, H, close_tabs_if_alone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "step2"))
import side_guard  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CMT_RX = r"Sensor|Bracket|Hinge|Spring|Shock|Driveshaft|Strut|Retainer"
PAUSE = float(os.environ.get("ROWS_PAUSE", "5"))


def answer(out, p, rx):
    """"<answer>" of a script's line "<PLATE> <answer>" when the answer starts with `rx`, else "": a line of an error around it does not count."""
    return next((l.split(" ", 1)[1] for l in (out or "").splitlines() if re.match(rf"{re.escape(p)} (?:{rx})", l)), "")


def ticks(out):
    """The ticks selstate.mjs printed ({"CP": [...], ...}), or {}: the page did not load."""
    for l in (out or "").splitlines():
        try:
            if l.startswith("{") and isinstance(d := json.loads(l), dict): return d
        except ValueError:
            pass
    return {}


def twice(read, good):
    """A page that did not load is read once more (review 2026-12-22: the case said "please check" for what a second look could read)."""
    out = read()
    return out if good(out) else read()


def read_rows(c, e):
    # 2026-11-29 (b13 TBD8129/TCT5203): rows.mjs sometimes prints nothing while other runs use Chrome -> read again, never crash.
    # The one reader is side_guard.parse_rows (Node noise before the rows, 3 tries); [] = not read.
    rows = side_guard.parse_rows(lambda: safe("rows.mjs", c, e, "session_base.txt"), sleep=lambda _: time.sleep(PAUSE))
    if not rows:
        print(f"   rows.mjs gave no rows for {c} after 3 tries", flush=True)
    return rows


def main():
    b = sys.argv[1]; I = ids(os.path.join(b, "ids.txt")); plates = sys.argv[2:] or list(I)
    wait_login(True)
    named = lambda k: {x for x in os.environ.get(k, "").split(",") if x}
    reuse, rows_live, sel_state = named("REUSE"), named("ROWS_LIVE"), named("SEL_STATE"); rows_state = os.environ.get("ROWS_STATE") == "1"
    tmp = os.path.join(b, "_one_ids")
    os.makedirs(tmp, exist_ok=True)

    def one(p):
        c, e = I[p]; probs = []
        f1 = os.path.join(tmp, p + ".txt"); open(f1, "w").write(f"{p} {c} {e}\n")
        F = None
        if p in reuse:
            try:
                F = json.load(open(os.path.join(H, "state", f"fresh_{p}.json")))
                if time.time() - F["t"] >= 900: F = None   # same 15-min boundary as finish.py
            except (OSError, ValueError, KeyError):
                F = None
        rf = os.path.join(H, "state", f"rows_{p}_now.json"); sf = os.path.join(H, "state", f"sel_{p}_now.json")
        # every page this case still needs, all at the same time (mrm.run keeps the script starts 0.5 s apart)
        need = {}
        # a missing, empty or unreadable rows file = "not read", never "no rows"
        rows = side_guard.load_rows(rf) if F or (rows_state and p not in rows_live) else None
        if rows is None:
            need["rows"] = lambda: read_rows(c, e)
        if not F:
            need["empty"] = lambda: twice(lambda: safe("emptycond.mjs", f1), lambda o: answer(o, p, r"\["))
            if p not in sel_state:
                need["sel"] = lambda: twice(lambda: safe("selstate.mjs", c, e, "session_base.txt"), ticks)
        if not (F and F.get("total")):
            need["total"] = lambda: twice(lambda: safe("adjtotal.mjs", f1), lambda o: answer(o, p, r"\d"))
        with ThreadPoolExecutor(4) as ex:
            got = dict(zip(need, ex.map(lambda f: f(), need.values())))
        if "rows" in got:
            rows = got["rows"]
            side_guard.save_rows(rf, rows)   # a failed read is never written: finish.py's last check reads the page again
        if "sel" in got:   # what is not the ticks is written too: a reader must see "not read", never the ticks of an earlier run
            open(sf, "w").write(json.dumps(ticks(got["sel"]), ensure_ascii=False) if ticks(got["sel"]) else got["sel"])
        if not rows:
            probs.append("ROWS NOT READ (rows.mjs gave no rows after 3 tries; nothing below was checked: run checkall.py again)")
        empty = json.dumps(F["empty"]) if F else answer(got["empty"], p, r"\[") or "NOT READ (the page did not load twice)"
        try:   # a locked row ("... (readonly)") cannot take a condition: not a problem here, as in applyall and finish.py
            el = [x for x in json.loads(empty) if not str(x).endswith("(readonly)")]
            empty = json.dumps(el) if el else "[]"
        except ValueError:
            pass
        if empty != "[]":
            probs.append("EMPTY COND " + empty)
        na = [x[0] for x in rows if x[2] in ("", "N/A", "0.00") and str(x[1]).strip() != "0"]   # r31: a row left at qty 0 costs nothing
        if na:
            probs.append("NO PRICE " + ", ".join(na))
        cm = F["cmt"] if F else side_guard.row_comments(rows)
        if cm is None:   # rows without the comment field (old short form): the comment page
            try:
                cm = json.loads(safe("cmtread.mjs", c, e) or "null")
            except ValueError:
                cm = None
        if not isinstance(cm, list):   # review r5: the page did not load (NOTLOADED): not read is not "no comments"
            cm = None; probs.append("COMMENTS NOT READ (the page did not load): comment checks skipped")
        cm_read = cm is not None
        has = {}
        for n, v in cm or []:
            has.setdefault(n, []).append(v.strip())
        for x in rows:
            if cm_read and x[1] == "2" and re.search(CMT_RX, x[0]) and not re.search(r"Door .*Hinge", x[0]):
                key = re.sub(r"\s*\[.*$", "", x[0]).strip()
                if not any(v for k, vs in has.items() if k == key or k.startswith(key) for v in vs):
                    probs.append(f"QTY2 NO CMT {x[0]}")
        for ax in ("Front", "Rear"):   # user 2026-10-30: a front/rear bumper ALWAYS has its bumper brackets
            bump = [x for x in rows if re.search(rf"Bumper {ax} Cover|{ax} Bumper$|Bumper {ax}$", x[0])]
            brk = [x for x in rows if re.search(r"Bracket|Retainer", x[0]) and re.search(ax, x[0])]
            if bump and not brk:
                probs.append(f"NO {ax.upper()} BUMPER BRACKET (bumper selected, no {ax} bracket/retainer)")
        # b16 (2026-12-10): applyall added the manual rows, the old-chain fallback added them again (23 rows in 8 cases). Two MANUAL rows
        # with the same name and price = a duplicate (a catalogue row + its manual copy is fine: that is one manual row).
        from collections import Counter
        dup = Counter((x[0], x[2]) for x in rows if len(x) > 5 and x[5] == "manual" and str(x[1]).strip() not in ("0", ""))
        for (nm, pr), k in dup.items():
            same = [x for x in rows if re.sub(r"\s*\[.*$", "", x[0]).strip() == nm]
            if len({v for v in has.get(nm, []) if v}) >= len(same):   # WUH1984 (2026-12-11): one shared part no. copied per door, each row its own comment (Rear LH / Rear RH) = not a duplicate
                continue
            if k > 1:
                probs.append(f"DUP ROW {nm} x{k} at {pr} (node dedup_rows.mjs <cid> <ext> <session file> \"{nm}\")")
        # web DBB1830 (2026-12-14): the same part twice = a catalogue row + its manual copy (front + rear rim / centre, front + rear
        # door striker): EVERY copy needs its own comment, all different (playbook 07). The DUP ROW check above only sees manual pairs.
        if rows and all(len(x) > 6 for x in rows):
            grp = {}
            for x in rows:
                if str(x[1]).strip() not in ("0", ""):
                    grp.setdefault(re.sub(r"\s*\[.*$", "", x[4] or x[0]).strip(), []).append(x)
            for nm, xs in grp.items():
                if len(xs) > 1 and any(x[5] == "manual" for x in xs):
                    cms = [(x[6] or "").strip() for x in xs]
                    if not all(cms) or len(set(cms)) < len(cms):
                        probs.append(f"COPY NO CMT {nm} x{len(xs)} comments {cms} (each copy its own, e.g. Front LH / Rear LH)")
        for x in rows:   # playbook 08 (user 2026-12-11 web WUH1984): every Bumper Clips row is 15
            if re.match(r"^Bumper Clips\b", x[0], re.I) and str(x[1]).strip() not in ("15", "0"):
                probs.append(f"CLIPS QTY {x[0]} qty {x[1]} (must be 15)")
        if any(re.match(r"Cowl (Panel )?Grille", x[0], re.I) and not re.search(r"Clip", x[0], re.I) for x in rows) \
                and not any(re.search(r"Cowl.*Clip|Clip.*Cowl", x[0], re.I) for x in rows):   # playbook 07 (user 2026-12-11)
            probs.append("COWL CLIPS missing (Cowl Panel Grille selected, no Cowl Grille Clips row)")
        for x in rows:   # user 2026-12-11: Cowl Grille Clips qty 9
            if re.search(r"Cowl.*Clip|Clip.*Cowl", x[0], re.I) and str(x[1]).strip() not in ("9", "0"):
                probs.append(f"CLIPS QTY {x[0]} qty {x[1]} (must be 9)")
        hinges = [x for x in rows if re.search(r"(Boot Lid|Tailgate)( Upper| Lower)? Hinge", x[0]) and str(x[1]).strip() != "0"]   # b16 VNF4385 Axia: "Tailgate Upper Hinge LH" (LH/RH share one part no.)
        if len(hinges) == 1 and hinges[0][1] != "2":
            probs.append(f"HINGE {hinges[0][0]} qty {hinges[0][1]} (must be 2 + Rear LH & Rear RH)")
        # user 2026-10-30 (batch 5 review)
        for x in rows:   # a row whose name already says LH/RH gets NO comment (door hinge Upper/Lower is the only exception)
            key = re.sub(r"\s*\[.*$", "", x[0]).strip()
            if re.search(r"\b(LH|RH)\b", key) and x[1] != "2" and not re.search(r"Door .*Hinge", key) and any(v for v in has.get(key, [])):   # qty 2 keeps "LH & RH" (08)
                probs.append(f"CMT NOT NEEDED {key} ({has[key]})")
            if cm_read and re.search(r"Door .*Hinge", key) and not re.search(r"Upper|Lower", key) and not any(re.search(r"Upper|Lower", v) for v in has.get(key, [])):
                probs.append(f"HINGE NO CMT {key} (needs Upper LH & Lower LH etc.)")
        try:
            sel = json.load(open(sf))
        except (ValueError, OSError):  # review r15: a missing file is "not read" too
            sel = {}
        if not isinstance(sel, dict) or not sel:   # NOTLOADED / an empty file: the misc ticks were not read
            sel = {}; probs.append("SELECT PARTS NOT READ (the page did not load): misc checks skipped")
        if not any(re.search(r"Radiator|Condenser", x[0]) for x in rows):   # air-cond / coolant misc only with Radiator / A/C Condenser
            bad = [m for m in sel.get("CM", []) if re.search(r"Air.cond|Radiator coolant", m)]
            if bad:
                probs.append(f"AIRCON MISC without Radiator/Condenser: {bad}")
        catf = os.path.join(H, "s2", f"cat_{p}.json")
        if os.path.exists(catf):   # front chassis member side -> its End Plate / Front Section / Rear Section too (if in the catalogue)
            cat = [re.sub(r"^\S+ \[[^]]*\] | \([^)]*\)$", "", x[1]) for x in json.load(open(catf))["cat"]]
            rn = {re.sub(r"\s*\[.*$", "", x[0]).strip() for x in rows}
            for sd in ("LH", "RH"):
                if any(re.match(rf"Chassis Member Front.*\b{sd}\b", n) for n in rn):
                    want = [c for c in cat if re.match(rf"Chassis Member Front (End Plate {sd}|{sd} (Front|Rear) Section)$", c)]
                    miss = sorted({w for w in want if w not in rn})
                    if miss:
                        probs.append(f"CHASSIS SET missing {miss}")
        # the same keep as finish.py: a part the case was ticked with is never reported here
        for nm in side_guard.thatcham_extra(rows, side_guard.names_for(b, p, H), side_guard.cp_labels(H, p)):
            probs.append(("WINDSCREEN? " if nm.startswith(("Windscreen", "Front Windscreen")) else "LAMP? " if nm.startswith("Lamp") else "DOOR? ") + nm
                         + " has no photo (Thatcham add? delete it in Merimen, or add a photo of it)")
        t = str(F["total"]) if "total" not in got else (answer(got["total"], p, r"\d").split() or ["?"])[0]
        try:
            say = "  < 6000 !" if float(t.replace(",", "")) < 6000 else ""
        except ValueError:
            say = "  NOT READ !"
        probs.append(f"TOTAL RM{t}{say}")
        return p, probs

    broke = []
    def alone(p):
        """a plate whose check breaks (a half-written file) does not take the other plates' lines with it: finish.py sees that its line is missing"""
        try: return one(p)
        except Exception: broke.append(p); print(traceback.format_exc(), file=sys.stderr, flush=True)
    res = [x for x in par(alone, plates) if x]
    dbn = os.path.join(b, "db_names")
    if os.path.isdir(dbn):
        r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "naming-desk", "sync_check.py"), dbn, *plates], capture_output=True, text=True)
        sync = r.stdout
    else:
        sync = ""
    for p, probs in res:
        bad = [x for x in probs if not x.startswith("TOTAL") or "!" in x]
        print(f"{p}: {'OK' if not bad else ''}  " + " | ".join(probs))
    if sync:
        bad = "\n".join(l for l in sync.splitlines() if l.strip() and not l.endswith(": OK"))
        print("SYNC: all OK" if not bad else "SYNC:\n" + bad)
    close_tabs_if_alone()
    if broke: sys.exit(1)


if __name__ == "__main__":
    main()
