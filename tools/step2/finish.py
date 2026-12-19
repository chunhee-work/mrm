#!/usr/bin/env python3
"""Auto-fix + check after apply_plan (batch 7, 2026-11-04: these fixes took ~15 min by hand).

  BATCH_DIR=<b> [NAMES_DIR=<db dump>/names] [WORKSHOP="LEE KEAN HIN"] python3 tools/step2/finish.py PLATE ...

Per case, in parallel:
  1. delrow the plan's "delete" rows + Thatcham's own adds with no photo (Door Front/Rear LH/RH, Windscreen Front); a delete
     still on the page after one more automatic delete is printed "NOT DELETED after the automatic second delete ...: [...]" (a note)
  2. fillprices APPLY (N/A rows -> other side / price lists / price_lookup; flags < 5 refs)
  3. qty-2 Sensor/Bracket/Hinge/Strut... rows with no comment -> "Front LH & Front RH" / "Rear LH & Rear RH" (08);
     door hinge rows with no Upper/Lower comment -> "Upper LH & Lower LH" / "Upper RH"... (07, 08; tools/step2/hinge_cmt.py)
Then checkall.py and sync_check.py (when NAMES_DIR is given), and the Google Sheet rows (09) to paste.
"""
import datetime, json, os, re, signal, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "batch"))
from mrm import safe, par, ids, wait_login, H
from checkall import CMT_RX
from hinge_cmt import door_hinge_cmts, hinge_rule, regulator_rule, rule_on as hinge_rule_on
sys.path.insert(0, HERE)
import manual_prices  # noqa: E402
import side_guard  # noqa: E402
import cmt_verify  # noqa: E402

B = os.environ["BATCH_DIR"]; I = ids(os.path.join(B, "ids.txt")); plates = sys.argv[1:] or list(I)


def rows(c, e):
    # 2026-11-29 (b13 TBD8129/TCT5203): rows.mjs sometimes prints nothing while other runs use Chrome -> read again, never crash
    R = side_guard.parse_rows(lambda: safe("rows.mjs", c, e, "session_base.txt"))
    if not R:
        print(f"   rows.mjs gave no rows for {c} after 3 tries", flush=True)
    return R


FRESH = {x for x in os.environ.get("FRESH", "").split(",") if x}   # cases applyall.mjs read back seconds ago (apply_plan.py, APPLYALL=1)
class _Dirty(set):
    """cases this script changed in Merimen -> their applyall read-back is stale; n[p] counts the changes (a rows read stays current
    while n[p] is unchanged)"""
    n = {}

    def add(self, p):
        self.n[p] = self.n.get(p, 0) + 1
        super().add(p)


DIRTY = _Dirty()


def fresh(p):
    """applyall.mjs's read-back of this case (state/fresh_<P>.json: comments, empty conditions, total), when it is under 15 min old."""
    if p not in FRESH:
        return None
    try:
        F = json.load(open(f"{H}/state/fresh_{p}.json"))
        if __import__("time").time() - F["t"] >= 900 or side_guard.load_rows(f"{H}/state/rows_{p}_now.json") is None:
            return None
        return F   # a missing or corrupt rows file is not fresh: one() reads the page and checkall gets no REUSE
    except (OSError, ValueError, KeyError):
        return None


def _key(x):
    return re.sub(r"\s*\[.*$", "", str(x[0])).strip()


def one(p):
    c, e = I[p]; out = []
    P = json.load(open(f"{H}/s2/final_plan_{p}.json"))
    # rows to delete: the plan's "delete" + Thatcham's own adds with no photo (Door Front/Rear LH/RH, Windscreen Front; playbook 07).
    # 2026-12-06 (WYP5152 / b14): on every run, not only under MRM_WORKER, and Windscreen Front too (N Front Pillar Outer pulls it in)
    F = fresh(p)
    rf = f"{H}/state/rows_{p}_now.json"
    # 2026-12-06: after applyall.mjs its read-back is used (no Merimen page); otherwise one rows read, as before
    try:
        R0 = json.load(open(rf)) if F else None
    except (OSError, ValueError):
        F = None; R0 = None
    if R0 is None or not isinstance(R0, list):
        F = None; R0 = rows(c, e)
    full = [str(x[4]) if len(x) > 4 and x[4] else str(x[0]) for x in R0]   # field 0 is cut at 45 characters
    have = {x[0] for x in R0} | {_key(x) for x in R0} | set(full) | {_key([n]) for n in full}
    # every finish.py run, the finish-only run after a hand fix too (a person's own Select Parts Save brings Thatcham's rows back);
    # a part the plan ticked (s2/apply_<P>.json) is never one of them
    tx = side_guard.thatcham_extra(R0, side_guard.names_for(B, p, H), side_guard.cp_labels(H, p))
    gone = sorted({d for d in P.get("delete") or [] if not R0 or d in have} | set(tx))
    if gone:
        o = safe("delrow.mjs", c, e, "session_base.txt", "|".join(gone)); DIRTY.add(p)
        last = next((l for l in reversed(o.splitlines()) if l.startswith("deleted rows")), "")
        out.append(("Thatcham add with no photo " + json.dumps(tx) + "; " if tx else "") + (last[:160] or "delrow printed nothing"))
    if manual_prices.on() and os.environ.get("FINISH_FROM_APPLY") != "1" and manual_prices.load(B, p).get("rows"):
        # plan #246 A: the next 完成 after a price stop (finish-only branch): settle every stopped manual price from the page.
        # Before fillprices.py (review 2026-12-18): the N/A catalogue twin must be written with the price the person just settled,
        # not once more with the stopped 0.00
        at = os.environ.get("DONE_PRESSED_AT")
        manual_prices.settle(B, p, rows(c, e), pressed_at=float(at) if at else None, out=lambda l: print(l, flush=True))
    reuse = bool(F) and p not in DIRTY   # nothing changed since applyall's read-back: fillprices takes the rows file (ROWS_STATE)
    # r9/r10: it stays in the worker's process group (a worker stop kills it with the rest); on its own time-out the setprices.mjs it
    # started is killed first, then fillprices itself (never two saves on one page)
    def fill(state):
        fp = subprocess.Popen([sys.executable, os.path.join(REPO, "tools/batch/fillprices.py"), B, p],
                              env={**os.environ, "APPLY": "1", **({"ROWS_STATE": "1"} if state else {})},
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=REPO)
        try:
            so, se = fp.communicate(timeout=1800)
            return (so or "").strip(), fp.returncode, (se or "").strip()
        except subprocess.TimeoutExpired:
            fp.send_signal(signal.SIGSTOP)   # r11: frozen first, so it cannot start a new setprices.mjs between the two kills
            subprocess.run(["pkill", "-KILL", "-P", str(fp.pid)], check=False)
            fp.kill()
            fp.communicate()
            return "", -1, "ran over 1800 s"
    o, rc, err = fill(reuse)
    if rc not in (0, 75, -1):   # review r10: a crash is tried once more (owner 2026-12-06: try once, then pass with a note)
        o2, rc, err = fill(False)   # the page may have changed: read it afresh
        o = "\n".join(x for x in (o, o2) if x)
    if rc == 75:   # r9: fillprices gave up on a logout: this run ends too, so the worker logs in and runs it again (never "ready" unpriced)
        print("LOGGEDOUT: Merimen logged out while the prices were written (fillprices.py)", flush=True); sys.exit(75)
    if o:
        out.append("prices: " + " | ".join(o.splitlines())); DIRTY.add(p)
    if rc != 0:   # review r8: a crash of fillprices is said on the case, never silent
        last = (err.splitlines() or ["?"])[-1][:160]
        out.append(f"prices: fillprices.py failed (exit {rc}): {last}"); DIRTY.add(p)
        print(f"PRICES NOT WRITTEN {p}: fillprices.py failed ({last}): check the N/A rows and the settled prices in Merimen", flush=True)  # a note (mac_run _NOTE)
    reuse = bool(F) and p not in DIRTY
    cm = F["cmt"] if reuse else None
    for _ in range(2):   # review r4: a page that did not load prints NOTLOADED, not "[]": read once more, then "not read"
        if isinstance(cm, list):
            break
        try:
            cm = json.loads(safe("cmtread.mjs", c, e) or "null")
        except ValueError:
            cm = None
    cm_read = isinstance(cm, list)
    if not cm_read:
        # the comments on the page are not known: nothing here may write a comment where one could already stand
        cm = []; out.append("⚠ row comments not read (page did not load twice): pair / hinge comments NOT written, check before submitting")
    has = {n for n, v in cm if v.strip()}
    fix = {}
    R = R0 if reuse else rows(c, e)
    nR = DIRTY.n.get(p, 0)   # R is what the page shows until the next change
    if gone:
        # 2026-12-06 (WYP5152 test): the line said "deleted" while delrow had matched nothing -> say what is still there
        left = side_guard.delete_left(gone, R, R0)   # the rows could not be read: nothing is known to be gone
        if left and R:   # owner 2026-12-06 ("all automated"): the worker deletes once more before anyone is asked
            o = safe("delrow.mjs", c, e, "session_base.txt", "|".join(left)); DIRTY.add(p)
            R = rows(c, e); nR = DIRTY.n.get(p, 0)
            out.append("delete retried: " + (next((l for l in reversed(o.splitlines()) if l.startswith("deleted rows")), "")[:160]
                                              or "delrow printed nothing"))
            left = side_guard.delete_left(gone, R, R0)
        if left:   # owner 2026-12-06 14:40 ("try for 1 time only, if can't then just pass"): a note on the case, never a stop
            print(f"{p} NOT DELETED after the automatic second delete (left on the estimate, check before submitting): {json.dumps(left)}", flush=True)
            out.append("NOT DELETED after 2 tries: " + json.dumps(left))
        tg = [t for t in tx if t not in left] if R else []
        if tg:   # after the check, only rows that are gone; starts with the plate, so mac_run.parse puts it on the case timeline
            print(f"{p} THATCHAM DELETED (no photo): {json.dumps(tg)}", flush=True)
    # owner 2026-11-30 (NCH5773: Bumper Rear Sensor qty 1, no comment; playbook 07 Sensors): ONE side-less bumper sensor row for an
    # axle and no LH / RH sensor row there -> qty 2 (the comment below then adds "Rear LH & Rear RH")
    sq = {}
    for ax in ("Front", "Rear"):
        one = [x for x in R if re.match(rf"^(Bumper {ax} Sensor|{ax} Bumper Sensor)\b(?!.*\b(LH|RH)\b)", x[0], re.I) and str(x[1]).strip() != "0"]   # r30: a row left at qty 0 stays 0
        sided = [x for x in R if re.search(r"Sensor", x[0], re.I) and re.search(rf"\b{ax}\b", x[0], re.I) and re.search(r"\b(LH|RH)\b", x[0])]
        if len(one) == 1 and not sided and str(one[0][1]).strip() != "2":
            sq[re.sub(r"\s*\[.*$", "", one[0][0]).strip()] = 2
            one[0][1] = "2"
    if sq:
        DIRTY.add(p)
        o = safe("setqty.mjs", c, e, "session_base.txt", json.dumps(sq)); out.append("sensor qty 2: " + (o.strip()[-120:] or json.dumps(sq)))
    # user 2026-12-11 (WUH1984 + 7 b16 cases): a catalogue row keeps its catalogue price, always. Price boxes that moved (rows shifted
    # down after manual rows were inserted mid-table) are set back to the catalogue price in one page load and read again
    lp = safe("listprice.mjs", "session_base.txt", c, e)
    try:
        lpr = json.loads(lp[lp.rindex("{\"set\""):lp.rindex("}") + 1])
        if lpr.get("set"):
            out.append(f"catalogue prices put back: {lpr['set']} rows" + (f", STILL OFF {lpr['after_mismatch']}" if lpr.get("after_mismatch") else ""))
            DIRTY.add(p)
        if lpr.get("after_mismatch"):   # review r18: a note on the ready event (mac_run _NOTE), never only in the summary
            print(p, "CATALOGUE PRICES STILL OFF:", str(lpr["after_mismatch"])[:160], flush=True)
    except ValueError:
        out.append("catalogue price check gave no result (listprice.mjs)")
        DIRTY.add(p)   # review r19: it may have saved part of it before the page broke
        print(p, "CATALOGUE PRICES NOT CHECKED: listprice.mjs gave no result (it may have saved part of it)", flush=True)
    # user 2026-12-11 (JMS1491): Front Panel Upper is ONE part: no side comment
    # review r20: keyed by the row's full text ("=" in setcmt.mjs, as the hinge rule): a plain key only matches the cell's first text
    fpu = {("=" + x[4] if len(x) > 4 and x[4] else x[0]): "" for x in R if re.match(r"^Front Panel Upper\b(?!.*\b(LH|RH)\b)", x[0]) and len(x) > 6 and str(x[6] or "").strip()}
    if fpu:
        f2 = f"{H}/s2/fpu_{p}.json"; json.dump(fpu, open(f2, "w"))
        o2 = safe("setcmt.mjs", c, e, "session_base.txt", f2) or ""; DIRTY.add(p)
        left = set(k.strip() for k in re.findall(r"^NOT SET (.+)$", o2, re.M))
        if cmt_verify.unread(o2):   # review r22: the page was not read back: unknown, told as a note, never "taken off"
            for k in fpu:
                if k not in left: print(f"{p} comment not checked {k.lstrip('=')} (the page did not load after Save)", flush=True)
            gone = []
        else:
            left |= set(cmt_verify.missing(fpu, o2))
            gone = [k.lstrip("=") for k in fpu if k not in left]
        if gone: out.append("side comment taken off: " + ", ".join(gone))
        for k in left: print(f"{p} comment NOT SET {k.lstrip('=')} (side comment not taken off)", flush=True)
    # playbook 07/08 (user 2026-12-11, web WUH1984: both Bumper Clips rows left at 1): every Bumper Clips row = 15, one set per bumper
    cq = [x for x in R if re.match(r"^Bumper Clips\b", x[0], re.I) and str(x[1]).strip() not in ("15", "0")]
    if cq:
        o = safe("setqty.mjs", c, e, "session_base.txt", json.dumps({"Bumper Clips": "15"})); out.append("clips qty 15: " + (o.strip()[-120:] or str(len(cq)))); DIRTY.add(p)
        for x in cq:
            x[1] = "15"
    # user 2026-12-11: every Cowl Grille Clips row = 9
    wq = [x for x in R if re.search(r"Cowl.*Clip|Clip.*Cowl", x[0], re.I) and str(x[1]).strip() not in ("9", "0")]
    if wq:
        o = safe("setqty.mjs", c, e, "session_base.txt", json.dumps({_key(x): "9" for x in wq})); out.append("cowl clips qty 9: " + (o.strip()[-120:] or str(len(wq)))); DIRTY.add(p)
        for x in wq:
            x[1] = "9"
    # b19 2026-12-17 (Mac QCL288 Yaris, catalogue = ONE value "Tailgate Hinge LH"): playbook 07: one Boot Lid / Tailgate Hinge row (or one
    # Tailgate Support Strut row) = qty 2 + "Rear LH & Rear RH", even when its name says LH or RH
    rp = side_guard.rear_pairs(R, {n: v for n, v in cm if str(v).strip()})
    rq = {k: "2" for k, d in rp.items() if d["qty"]}
    # review 2026-12-18: setqty matched by prefix. Since r5 it takes the exact name first (r6: so only a name with no exact row and
    # several rows starting with it is left alone)
    for k in [k for k in rq if not any(_key(x) == k for x in R) and sum(1 for x in R if _key(x).startswith(k)) > 1]:   # r7: setqty's bracket-free name
        rq.pop(k); out.append(f"⚠ {k}: qty 2 NOT set (another row starts with the same name, e.g. a Cover/Bracket; setqty would change it too) -> set by hand")
    if rq:
        o = safe("setqty.mjs", c, e, "session_base.txt", json.dumps(rq)); out.append("hinge/strut qty 2: " + (o.strip()[-120:] or json.dumps(rq))); DIRTY.add(p)
        for x in R:
            if _key(x) in rq: x[1] = "2"
    for k, d in rp.items():
        if d["cmt"] and cm_read: fix[k] = d["cmt"]
        if d.get("note"): out.append(f"⚠ {k} {d['note']}")
    for x in R:
        key = re.sub(r"\s*\[.*$", "", x[0]).strip()
        if x[1] == "2" and re.search(CMT_RX, key) and not re.search(r"Door .*Hinge", key) and key not in has and cm_read:
            ax = "Front" if re.search(r"\bF(ro)?nt\b|Front", key) else "Rear" if re.search(r"\bRe?a?r\b|Rear|Tailgate|Boot", key) else None
            if ax: fix[key] = f"{ax} LH & {ax} RH"
    # Mac b19 2026-12-16 (WSS2376): the two checks below need the full rows shape (field 5 catalogue/manual, field 6 comment); a short
    # read-back has neither -> read the rows once more
    if any(len(x) < 7 for x in R):
        R = rows(c, e); nR = DIRTY.n.get(p, 0)
    # Mac b19 2026-12-16 (BQV446 Estima, 4 rear sensors): the plan's sensor comments carry the position "(Inner)" / "(Outer)" but its
    # keys ("... RH#1") did not match the page names ("... LH") -> when the axle's sensor rows equal the plan's positioned comments,
    # write them in page order where a row has no position yet
    cmts = dict(P.get("cmt") or {})
    nth = lambda k: int(k.rsplit("#", 1)[1]) if re.search(r"#\d+$", k) else 0  # noqa: E731
    for ax in ("Front", "Rear"):
        vals = [cmts[k] for k in sorted((k for k in cmts if re.search(r"Sensor", k, re.I) and re.search(rf"\b{ax}\b", k)
                                         and re.search(r"\((Inner|Outer|Centre)\)", str(cmts[k]))), key=nth)]
        sr = [x for x in R if re.search(rf"Bumper {ax}\b.*Sensor|{ax} Bumper Sensor", x[0], re.I) and str(x[1]).strip() not in ("0", "")]
        if vals and len(vals) == len(sr):
            cnt = {}
            for x in R:
                k = _key(x); cnt[k] = cnt.get(k, 0) + 1
                ix = [i for i, y in enumerate(sr) if y is x]   # review 2026-12-18: identical rows are equal lists -> match by identity
                if ix and not re.search(r"\((Inner|Outer|Centre)\)", str(x[6] if len(x) > 6 else "")):
                    fix[f"{k}#{cnt[k]}"] = vals[ix[0]]
    # Mac b19 2026-12-16 (BHX8151, CCJ5558, JPT8273): a manual row's own comment (plan manual[4]) was lost in the apply save; write it
    # again with '#n' keys (n = n-th row of that base name in page order), manual copies in group order, only where the row's comment
    # is still blank
    want = {}
    for m in sorted(P.get("manual") or [], key=lambda m: int(str(m[0]) or 0) if str(m[0]).isdigit() else 0):
        if len(m) > 4 and m[4]:
            want.setdefault(str(m[1]).strip(), []).append(str(m[4]))
    seen_n, used = {}, {}
    for x in R:
        k = _key(x); seen_n[k] = seen_n.get(k, 0) + 1
        if len(x) > 6 and x[5] == "manual" and k in want:
            i = used.get(k, 0); used[k] = i + 1
            if i < len(want[k]) and not str(x[6] or "").strip():
                fix[f"{k}#{seen_n[k]}"] = want[k][i]
    # 2026-12-02 (DCD4004 speed test 4): door hinge rows the plan left without "Upper LH & Lower LH"... (07, 08) -> fill them here
    hk, rec = set(), None
    if hinge_rule_on():
        # plan #246 E: the comment comes from the row's own bracket for the door's side, keyed by the FULL row text; what a person
        # typed is kept (record in <batch>/manual_prices_<P>.json "hinge"); an unclear side is a stop, never a guess
        st = manual_prices.load(B, p)
        hfix, hstops, hlines, rec = hinge_rule(R, st.get("hinge"))
        for l in hlines: print(f"{p} {l}", flush=True)
        for s_ in hstops: print(f"HINGE STOP {p} {s_}", flush=True)
        fix.update({"=" + k: v for k, v in hfix.items()}); hk = {"=" + k for k in hfix}   # "=" = full-text key in setcmt.mjs
    elif cm_read:
        fix.update(door_hinge_cmts(R, cm))
    # 2026-12-06 (WYP5152): Door Regulator Motor [LHF & RHR same] / [RHF & LHR same]: Front/Rear from the row's own bracket
    rfix, rlines = regulator_rule(R)
    for l in rlines: print(f"{p} {l}", flush=True)
    fix.update(rfix)
    if fix:
        f = f"{H}/s2/autocmt_{p}.json"; json.dump(fix, open(f, "w"))
        DIRTY.add(p)
        o = safe("setcmt.mjs", c, e, "session_base.txt", f) or ""; out.append("comments: " + json.dumps(fix, ensure_ascii=False))
        told = set()
        for k in re.findall(r"^NOT SET (.+)$", o, re.M):
            k = k.strip(); told.add(k)
            print(f"{p} comment NOT SET {k}", flush=True)
            if k in hk:
                k = k[1:]
                print(f"HINGE STOP {p} door hinge comment could not be written: {k}. Write it in Merimen, then press 完成 again", flush=True)
                if rec is not None: rec.pop(f"catalogue|{re.sub(r'#[0-9]+$', '', k)}|", None)
        if cmt_verify.unread(o):   # review r22: the page did not load after the Save (setcmt reloads twice): unknown, a note, never a stop
            for k in fix:
                if k not in told: print(f"{p} comment not checked {k.lstrip('=')} (the page did not load after Save)", flush=True)
        for k in ([] if cmt_verify.unread(o) else cmt_verify.missing(fix, o)):   # review r20: not on the page after the Save: it did not land
            if k in told:
                continue
            print(f"{p} comment NOT SET {k.lstrip('=')} (not on the page after Save)", flush=True)
            if k in hk:   # review r21: the same as a hinge key setcmt could not write: a stop, and its record is not kept as written
                print(f"HINGE STOP {p} door hinge comment could not be written: {k[1:]}. Write it in Merimen, then press 完成 again", flush=True)
                if rec is not None: rec.pop(f"catalogue|{re.sub(r'#[0-9]+$', '', k[1:])}|", None)
    if rec is not None:
        st = manual_prices.load(B, p); st["hinge"] = rec; manual_prices.save(B, p, st)
    if not (F and p not in DIRTY):   # applyall's read-back is still what the page shows: no second read
        Rn = R if R and DIRTY.n.get(p, 0) == nR else rows(c, e)   # no change since R was read: R is current
        side_guard.save_rows(rf, Rn)   # a failed read is never handed to checkall as "no rows" (ROWS_STATE): checkall reads the page
    print(f"== {p}\n  " + ("\n  ".join(out) or "nothing to fix"), flush=True)


wait_login(True)
par(one, plates)
# Fresh rows first (the full check below needs every case's rows file; checkall then reads the same files).
for p in [x for x in plates if not os.path.exists(os.path.join(H, "state", f"rows_{x}_now.json"))]:
    # 2026-12-06: one() wrote every rows file after its last change in Merimen (or kept applyall's read-back): read only a missing one
    c, e = I[p]
    # 2026-11-30 (NCH5773 "FULL CHECK DID NOT RUN"): the raw rows.mjs output is not always plain JSON, and sync_check json.load()s
    # this file -> it crashed. Write the parsed rows (read again up to 3 times) like one() does.
    # a failed read is never written: the full check then says DID NOT RUN instead of comparing photos with no rows
    side_guard.save_rows(os.path.join(H, "state", f"rows_{p}_now.json"), rows(c, e))
# 2026-12-06: one() has just written every rows_<P>_now.json (ROWS_STATE); a case applyall.mjs read back and nothing changed since opens no
# page at all in checkall (REUSE). 2026-12-11 (Mac 2026-12-06 port, web WUH1984 speed): checkall + the two sync checks run AT THE SAME
# TIME (they only read the state files written above; they ran one after the other before). checkall rewrites a rows file only when
# it could not read it, and that write is atomic (side_guard.save_rows).
env = {**os.environ, "ROWS_STATE": "1", "REUSE": ",".join(p for p in plates if fresh(p) and p not in DIRTY)}
py = lambda path, *a, **k: subprocess.Popen([sys.executable, path, *a], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,  # noqa: E731
                                            cwd=REPO, env={**k.pop("base", os.environ), **k})
SC = os.path.join(REPO, "tools/naming-desk/sync_check.py")
# b19 2026-12-17 (Mac QCL288: false "ADD? Front Number Plate"): checkall rewrites state/sel_<P>_now.json and sync_check reads the Misc ticks
# from that same file -> run together, sync_check found it empty. So the sync checks start only after checkall has finished.
j_chk = py(os.path.join(REPO, "tools/batch/checkall.py"), B, *plates, base=env)
chk = j_chk.communicate()[0]
j_syn = py(SC, os.environ["NAMES_DIR"], *plates) if os.environ.get("NAMES_DIR") else None
# 2026-11-04 (user audit: 45 cases had photo items never selected): EVERY photo name vs the estimate rows, every case.
# Any "ADD?" line must be resolved (tick / manual row / say why it is covered) before the case is done.
j_full = py(SC, os.environ.get("NAMES_DIR", "/nonexistent"), *plates, FULL="1")
# 2026-12-06: the worker-only second delete of DOOR? / WINDSCREEN? rows after checkall is gone: one() deletes the same Thatcham adds
# (side_guard.thatcham_extra) on every run and a delete still on the page after the second try is a "NOT DELETED" note; checkall only reports.
print(chk)
if j_syn:
    print(j_syn.communicate()[0])
full, ferr = j_full.communicate()
# 2026-11-30 (NCH5773, still "DID NOT RUN" after #197): say WHY - the last stderr line of sync_check (it was thrown away)
why = ((ferr or "").strip().splitlines() or [""])[-1][:200]
miss = [l for l in full.splitlines() if "ADD?" in l and not re.search(r"Chassis Number|Engine Number|Tyre (Size|Brand)", l)]
print("PHOTO ITEMS NOT ON THE ESTIMATE (resolve every line):\n" + ("\n".join(miss) if miss else "  none"))
# 2026-11-29 (website worker): say per case whether the full check really ran (a bad rows read crashes sync_check: "none" alone is no pass)
for p in plates:
    print(f"FULL CHECK {p}: " + ("ran" if re.search(rf"^{p}: (OK|\d+ to check)", full, re.M) else "DID NOT RUN, check by hand" + (f" ({why})" if why else "")))
d = datetime.date.today().strftime("%d/%m/%Y"); w = os.environ.get("WORKSHOP", "?")
print("SHEET ROWS\n" + "\n".join(f"{d}\t{p}\t{w}\tD" for p in plates))
