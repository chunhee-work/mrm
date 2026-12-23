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
2026-12-22: what a case shows after its last change is read by checkall.py only (ROWS_LIVE), not here and there; comments come from the
rows; all quantities are written by ONE setqty.mjs and all comments by ONE setcmt.mjs (each save is a page load + a Save).
"""
import datetime, json, os, re, signal, subprocess, sys, traceback
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "batch")); sys.path.insert(0, HERE)
from mrm import safe, par, ids, wait_login, H  # noqa: E402
from checkall import CMT_RX, read_rows as rows  # noqa: E402
from hinge_cmt import door_hinge_cmts, hinge_rule, regulator_rule, rule_on as hinge_rule_on  # noqa: E402
import manual_prices  # noqa: E402
import side_guard  # noqa: E402
import cmt_verify  # noqa: E402
import replan  # noqa: E402

B = os.environ["BATCH_DIR"]; I = ids(os.path.join(B, "ids.txt")); plates = sys.argv[1:] or list(I)


FRESH = {x for x in os.environ.get("FRESH", "").split(",") if x}   # cases applyall.mjs read back seconds ago (apply_plan.py, APPLYALL=1)
DIRTY = set()   # cases this script changed in Merimen -> their read-back is stale
TICKS = set()   # cases whose state/sel_<P>_now.json is what Select Parts shows now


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


def ticks_known(p):
    """applyall.mjs saved Select Parts, loaded it again and read the ticks (state/sel_<P>_now.json, apply_plan.py): checkall.py need not
    read that page once more after a price / quantity / comment change (SEL_STATE). A row deleted later takes the case out of TICKS."""
    try:
        return bool(json.load(open(f"{H}/state/sel_{p}_now.json")).get("CP"))
    except (OSError, ValueError, AttributeError):
        return False


def _key(x):
    return side_guard.base_name(x[0])


def one_part(name):
    """user 2026-12-11 (JMS1491): Front Panel Upper is ONE part: no side comment."""
    return re.match(r"^Front Panel Upper\b(?!.*\b(LH|RH)\b)", name)


def one(p):
    c, e = I[p]; out = []
    P = json.load(open(f"{H}/s2/final_plan_{p}.json")); pid = side_guard.plan_id(f"{H}/s2/final_plan_{p}.json")
    # rows to delete: the plan's "delete" + Thatcham's own adds with no photo (Door Front/Rear LH/RH, Windscreen Front; playbook 07).
    # 2026-12-06 (WYP5152 / b14): on every run, not only under MRM_WORKER, and Windscreen Front too (N Front Pillar Outer pulls it in)
    F = fresh(p)
    rf = f"{H}/state/rows_{p}_now.json"
    # 2026-12-06: after applyall.mjs its read-back is used (no Merimen page); otherwise one rows read
    R = side_guard.load_rows(rf) if F else None
    if R is None:
        F = None; R = rows(c, e)
    if F and ticks_known(p):
        TICKS.add(p)
    # Mac b19 2026-12-16 (WSS2376): the checks below need the full rows shape (field 5 catalogue/manual, field 6 comment); a short
    # read-back has neither -> read the rows once more, before a quantity is changed in memory
    if any(len(x) < 7 for x in R):
        R = rows(c, e) or R
    R0 = R
    # what is set here because ONE row stands for both sides is noted before it is written (replan.py): when changed photo names bring the
    # other side's own row, apply_plan.py takes it back. The worker only
    rec_f = f"{B}/ticked_{p}.json" if os.environ.get("MRM_WORKER") == "1" else None; was = replan.load(rec_f)
    if was and R: replan.note_typed(rec_f, was, replan.typed_since(R, was, P, replan.last_read(rf, was)))   # before the rows file is written again
    # every finish.py run, the finish-only run after a hand fix too (a person's own Select Parts Save brings Thatcham's rows back);
    # a part the plan ticked (s2/apply_<P>.json) is never one of them
    keep = side_guard.cp_labels(H, p)
    tx = side_guard.thatcham_extra(R0, side_guard.names_for(B, p, H), keep)
    # review 2026-12-22: a planned delete whose exact row is gone already (applyall.mjs, or an earlier run of this script) is done: without
    # this it took the row with the same name and a [bracket] next, a part the plan wants
    D, left = P.get("delete") or [], []
    done = side_guard.done_deletes(H, p, pid)
    gone = sorted(set(side_guard.plan_deletes(D, R0, done, keep)) | set(tx))
    if gone:
        side_guard.note_exact_deletes(H, p, pid, side_guard.exact_deletes(D, R0))
        o = safe("delrow.mjs", c, e, "session_base.txt", "|".join(gone)); DIRTY.add(p); TICKS.discard(p)
        side_guard.note_exact_deletes(H, p, pid, side_guard.deleted_exactly(D, o))   # also when R0 could not be read
        last = next((l for l in reversed(o.splitlines()) if l.startswith("deleted rows")), "")
        out.append(("Thatcham add with no photo " + json.dumps(tx) + "; " if tx else "") + (last[:160] or "delrow printed nothing"))
        # 2026-12-06 (WYP5152 test): the line said "deleted" while delrow had matched nothing -> read the rows, say what is still there.
        # 2026-12-22: read right here (it was after fillprices), so the prices and all checks below use this same read
        R = rows(c, e)
        left = side_guard.delete_left(gone, R, R0)   # the rows could not be read: nothing is known to be gone
        if left and R:   # owner 2026-12-06 ("all automated"): the worker deletes once more before anyone is asked
            o = safe("delrow.mjs", c, e, "session_base.txt", "|".join(left))
            R = rows(c, e)
            out.append("delete retried: " + (next((l for l in reversed(o.splitlines()) if l.startswith("deleted rows")), "")[:160]
                                              or "delrow printed nothing"))
            left = side_guard.delete_left(gone, R, R0)
        tg = [t for t in tx if t not in left] if R else []
        if tg:   # after the check, only rows that are gone; starts with the plate, so mac_run.parse puts it on the case timeline
            print(f"{p} THATCHAM DELETED (no photo): {json.dumps(tg)}", flush=True)
    if not R0:   # the rows could not be read before: a name that could have hit a part of the plan was not sent to delrow.mjs
        blind = [d for d in side_guard.kept_twins(D, keep) if d not in done]
        left += [d for d in (side_guard.exact_deletes(blind, R) if R else blind) if d not in left]
    if left:   # owner 2026-12-06 14:40 ("try for 1 time only, if can't then just pass"): a note on the case, never a stop
        print(f"{p} NOT DELETED after the automatic second delete (left on the estimate, check before submitting): {json.dumps(left)}", flush=True)
        out.append("NOT DELETED after 2 tries: " + json.dumps(left))
    st = manual_prices.load(B, p)
    if manual_prices.on() and (st.get("rows") or st.get("filled")):
        # plan #246 A: the manual prices a person should look at, against the page: said once per run (never a stop, owner 2026-12-22).
        # Before fillprices.py (review 2026-12-18): the N/A catalogue twin must be written with the price a person typed on the copy row
        R = R or rows(c, e)
        # from_apply: apply_plan.py priced this plate's rows against the page in this same run (an EMPTY PLAN is not; review 2026-12-23)
        manual_prices.settle(B, p, R, out=lambda l: print(l, flush=True), from_apply=p in os.environ.get("FINISH_FROM_APPLY", "").split(","))
    # R is what the page shows now (read above, or applyall's read-back with nothing changed since): fillprices takes the rows file
    # (ROWS_STATE) instead of a second read. A failed read is never written (the file is removed): fillprices then reads the page
    side_guard.save_rows(rf, R)

    # r9/r10: it stays in the worker's process group (a worker stop kills it with the rest); on its own time-out the setprices.mjs it
    # started is killed first, then fillprices itself (never two saves on one page)
    def fill(state):
        fp = subprocess.Popen([sys.executable, os.path.join(REPO, "tools/batch/fillprices.py"), B, p],
                              env={**os.environ, "APPLY": "1", "ROWS_STATE": "1" if state else "0"},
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
    o, rc, err = fill(bool(R))
    if rc not in (0, 75, -1):   # review r10: a crash is tried once more (owner 2026-12-06: try once, then pass with a note)
        o2, rc, err = fill(False)   # the page may have changed: read it afresh
        o = "\n".join(x for x in (o, o2) if x); DIRTY.add(p)
    if rc == 75:   # r9: fillprices gave up on a logout: this run ends too, so the worker logs in and runs it again (never "ready" unpriced)
        print("LOGGEDOUT: Merimen logged out while the prices were written (fillprices.py)", flush=True); sys.exit(75)
    if o:
        chk = [l for l in dict.fromkeys(o.splitlines()) if l.startswith("PRICE CHECK ")]   # each on a line of its own: a note on the case
        for l in chk: print(l, flush=True)
        out.append("prices: " + " | ".join(l for l in o.splitlines() if l not in chk)); DIRTY.add(p)
    if rc != 0:   # review r8: a crash of fillprices is said on the case, never silent
        last = (err.splitlines() or ["?"])[-1][:160]
        out.append(f"prices: fillprices.py failed (exit {rc}): {last}"); DIRTY.add(p)
        print(f"PRICES NOT WRITTEN {p}: fillprices.py failed ({last}): check the N/A rows and the settled prices in Merimen", flush=True)  # a note (mac_run _NOTE)
    if not R:   # the rows were not read above: one more try before the quantity / comment rules (fillprices changes prices only)
        R = rows(c, e)
        if any(len(x) < 7 for x in R):
            R = rows(c, e) or R
    cm = F["cmt"] if F and p not in DIRTY else side_guard.row_comments(R)
    for _ in range(2):   # review r4: a page that did not load prints NOTLOADED, not "[]": read once more, then "not read"
        if isinstance(cm, list):
            break
        try:   # only for rows without the comment field (short form) or no rows: the comment page
            cm = json.loads(safe("cmtread.mjs", c, e) or "null")
        except ValueError:
            cm = None
    cm_read = isinstance(cm, list)
    if not cm_read:
        # the comments on the page are not known: nothing here may write a comment where one could already stand
        cm = []; print(f"{p} comment not checked (the page did not load twice): pair and hinge comments not written, check before submitting", flush=True)
    has = {n for n, v in cm if v.strip()}
    said_there = lambda x: str(x[6] or "").strip() if len(x) > 6 else _key(x) in has  # noqa: E731  the row's own comment, not that of another row of its name
    fix = {}
    at = {id(x): f"{r.first}#{r.nth}" for x, r in zip(R, replan.page(R))}
    # review r20: keyed by the row's full text ("=" in setcmt.mjs, as the hinge rule), '#n' = the n-th row of that full text: exactly this row. A plain
    # key only matches the cell's first text, so it is every row of that name, another [bracket] too (all there is for a short row)
    fk = lambda x: "=" + x[4] if len(x) > 4 and x[4] else _key(x)  # noqa: E731
    exact, nf = {}, {}
    for x in R:
        nf[fk(x)] = nf.get(fk(x), 0) + 1; exact[id(x)] = f"{fk(x)}#{nf[fk(x)]}"
    pair_q, pair_c = {}, {}
    Q, said = {}, []   # every quantity to set: written by ONE setqty.mjs below (2026-12-22: was up to four saves, each with its own page load)
    # owner 2026-11-30 (NCH5773: Bumper Rear Sensor qty 1, no comment; playbook 07 Sensors): ONE side-less bumper sensor row for an
    # axle and no LH / RH sensor row there -> qty 2 (the comment below then adds "Rear LH & Rear RH"). As side_guard.sensor_pairs on the plan:
    # "Bumper Rear Sensor [LH/RH]" is the item for both sides, "[RH]" is one side, "Bumper Rear Sensor Bracket" is no sensor (review 2026-12-23)
    for ax in ("Front", "Rear"):
        here = [(x, side_guard.side(str(x[4] if len(x) > 4 and x[4] else x[0]))) for x in R if re.search(r"Sensor", _key(x), re.I) and re.search(rf"\b{ax}\b", _key(x), re.I)]
        one = [x for x, s in here if side_guard.SENSOR.match(_key(x)) and not s and str(x[1]).strip() != "0"]   # r30: a row left at qty 0 stays 0
        if len(one) == 1 and not any(s for _, s in here) and str(one[0][1]).strip() in ("", "1"):   # 3 or 4 = the number of damaged sensors (playbook 10)
            Q[_key(one[0])] = pair_q[at[id(one[0])]] = "2"; said.append("sensor qty 2 " + _key(one[0]))
            one[0][1] = "2"
    # user 2026-12-11 (WUH1984 + 7 b16 cases): a catalogue row keeps its catalogue price, always. Price boxes that moved (rows shifted
    # down after manual rows were inserted mid-table) are set back to the catalogue price in one page load and read again.
    # 2026-12-22: applyall.mjs compares the same prices on its last page load (priceOff); an empty list on an unchanged case = done already
    if not (F and p not in DIRTY and F.get("priceOff") == []):
        put, lpr = 0, None
        for _ in range(2):   # review 2026-12-23: once more when it gave no result, or rows still differ after its Save (a lost Save looks like that)
            lp = safe("listprice.mjs", "session_base.txt", c, e)
            try:
                lpr = json.loads(lp[lp.rindex("{\"set\""):lp.rindex("}") + 1])
            except ValueError:
                lpr = None; DIRTY.add(p)   # review r19: it may have saved part of it before the page broke
                continue
            put = max(put, lpr.get("set") or 0)
            if not lpr.get("after_mismatch"): break
        off = (lpr or {}).get("after_mismatch")
        if put:
            out.append(f"catalogue prices put back: {put} rows" + (f", STILL OFF {off}" if off else "")); DIRTY.add(p)
        if off:   # review r18: a note on the ready event (mac_run _NOTE), never only in the summary
            print(p, "CATALOGUE PRICES STILL OFF:", str(off)[:160], flush=True)
        if lpr is None:
            out.append("catalogue price check gave no result (listprice.mjs)")
            print(p, "CATALOGUE PRICES NOT CHECKED: listprice.mjs gave no result (it may have saved part of it)", flush=True)
    # user 2026-12-11 (JMS1491): Front Panel Upper is ONE part: no side comment
    # Only a side comment (review 2026-12-22: any comment went, also one a person wrote), row by row
    fpu = {exact[id(x)]: "" for x in R if one_part(x[0]) and len(x) > 6 and re.search(r"\b(LH|RH)\b", str(x[6] or ""), re.I)}
    # playbook 07/08 (user 2026-12-11, web WUH1984: both Bumper Clips rows left at 1): every Bumper Clips row = 15, one set per bumper
    cq = [x for x in R if re.match(r"^Bumper Clips\b", x[0], re.I) and str(x[1]).strip() not in ("15", "0")]
    if cq:
        Q["Bumper Clips"] = "15"; said.append("clips qty 15")
        for x in cq:
            x[1] = "15"
    # user 2026-12-11: every Cowl Grille Clips row = 9
    wq = [x for x in R if re.search(r"Cowl.*Clip|Clip.*Cowl", x[0], re.I) and str(x[1]).strip() not in ("9", "0")]
    if wq:
        Q.update({_key(x): "9" for x in wq}); said.append("cowl clips qty 9")
        for x in wq:
            x[1] = "9"
    # b19 2026-12-17 (Mac QCL288 Yaris, catalogue = ONE value "Tailgate Hinge LH"): playbook 07: one Boot Lid / Tailgate Hinge row (or one
    # Tailgate Support Strut row) = qty 2 + "Rear LH & Rear RH", even when its name says LH or RH
    rp = side_guard.rear_pairs(R, {n: v for n, v in cm if str(v).strip()})
    rq = {k: "2" for k, d in rp.items() if d["qty"]}
    if rq:
        Q.update(rq); said.append("hinge/strut qty 2 " + ", ".join(rq))
        for x in R:   # not a row of that name a person set to 0: setqty.mjs leaves it too
            if _key(x) in rq and str(x[1]).strip() != "0": x[1] = pair_q[at[id(x)]] = "2"
    if Q:
        DIRTY.add(p); replan.note_pairs(rec_f, pair_q, {})
        side_guard.save_rows(rf, R)   # with the new quantities: cut off after the Save, the next run must not take them for a person's (typed_since)
        o = side_guard.until(lambda: safe("setqty.mjs", c, e, "session_base.txt", json.dumps(Q)), r"^set\b").strip(); out.append("; ".join(said) + ": " + (o[-240:] or json.dumps(Q)))
        ran = re.search(r"^set\b", o, re.M)   # as apply_plan.set_qty: without that line no quantity was set
        for k in (re.findall(r"^NOT SET (.+)$", o, re.M) if ran else Q):
            print(f"{p} quantity NOT SET {k.strip()}" + ("" if ran else " (setqty did not run)"), flush=True)
    for k, d in rp.items():
        if d["cmt"] and cm_read:
            for x in R:   # the one row rear_pairs() found, not a row of its name that a person set to 0
                if _key(x) == k and str(x[1]).strip() not in ("0", ""): fix[exact[id(x)]] = pair_c[at[id(x)]] = d["cmt"]
        if d.get("note"): print(f"{p} comment NOT SET {k} ({d['note']})", flush=True)
    for x in R:
        key = _key(x)
        if x[1] == "2" and re.search(CMT_RX, key) and not re.search(r"Door .*Hinge", key) and not said_there(x) and cm_read:
            ax = "Front" if re.search(r"\bF(ro)?nt\b|Front", key) else "Rear" if re.search(r"\bRe?a?r\b|Rear|Tailgate|Boot", key) else None
            if ax: fix[exact[id(x)]] = pair_c[at[id(x)]] = f"{ax} LH & {ax} RH"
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
            for x, v in zip(sr, vals):
                if not re.search(r"\((Inner|Outer|Centre)\)", str(x[6] if len(x) > 6 else "")): fix[exact[id(x)]] = pair_c[at[id(x)]] = v
    # Mac b19 2026-12-16 (BHX8151, CCJ5558, JPT8273): a manual row's own comment (plan manual[4]) was lost in the apply save; write it
    # again by the row's full text ('=...#n': n-th row of that text in page order), manual copies in group order, only where the row's comment
    # is still blank (or is a Front Panel Upper side comment that goes off below)
    want = {}
    for m in sorted(P.get("manual") or [], key=lambda m: int(str(m[0]) or 0) if str(m[0]).isdigit() else 0):
        if len(m) > 4 and m[4]:
            want.setdefault(side_guard.base_name(m[1]), []).append(str(m[4]))
    used = {}
    for x in R:
        k = _key(x)
        if len(x) > 6 and x[5] == "manual" and k in want:
            i = used.get(k, 0); used[k] = i + 1
            if i >= len(want[k]) or (one_part(k) and re.search(r"\b(LH|RH)\b", want[k][i])):   # one part: no side comment, planned or not
                continue
            if fpu.pop(exact[id(x)], None) is not None or not str(x[6] or "").strip():   # its planned comment replaces the side comment
                fix[exact[id(x)]] = want[k][i]
    # 2026-12-02 (DCD4004 speed test 4): door hinge rows the plan left without "Upper LH & Lower LH"... (07, 08) -> fill them here
    hk, rec = set(), None
    if hinge_rule_on():
        # plan #246 E: the comment comes from the row's own bracket for the door's side, keyed by the FULL row text; what a person
        # typed is kept (record in <batch>/manual_prices_<P>.json "hinge"); an unclear side is a line to check, never a guess
        st = manual_prices.load(B, p)
        hfix, hchecks, hlines, rec = hinge_rule(R, st.get("hinge"))
        for l in hlines: print(f"{p} {l}", flush=True)
        for s_ in hchecks: print(f"HINGE CHECK {p} {s_}", flush=True)
        fix.update({"=" + k: v for k, v in hfix.items()}); hk = {"=" + k for k in hfix}   # "=" = full-text key in setcmt.mjs
    elif cm_read:
        fix.update(door_hinge_cmts(R, cm))
    # 2026-12-06 (WYP5152): Door Regulator Motor [LHF & RHR same] / [RHF & LHR same]: Front/Rear from the row's own bracket
    rfix, rlines = regulator_rule(R)
    for l in rlines: print(f"{p} {l}", flush=True)
    fix.update(rfix)
    # setcmt.mjs writes a row by the most exact of its keys ("=full#n", "=full", "name#n", "name") and says NOT SET for a key no row was written by.
    # Review 2026-12-23: a manual qty-2 row whose own comment is written again has two, and the case said NOT SET for a comment that was there
    for k in hk: fix.pop(k + "#1", None)   # the one row of that text: its comment is the hinge rule's, never the plan's
    both, nk, used, less = {**fpu, **fix}, {}, {}, set()
    for x in R:
        k = _key(x); nk[k] = nk.get(k, 0) + 1
        ks = [y for y in dict.fromkeys((exact[id(x)], fk(x), f"{k}#{nk[k]}", k)) if y in both]; less.update(ks[1:])
        if ks: used[at[id(x)]] = ks[0]
    for k in less - set(used.values()): fix.pop(k, None)
    pair_c = {a: v for a, v in pair_c.items() if both.get(used.get(a)) == v}   # only what is written: the plan's own comment is no pair's
    if fpu or fix:   # one save for all comments (2026-12-22: the side comments of Front Panel Upper had their own save)
        both = {**fpu, **fix}
        f = f"{H}/s2/autocmt_{p}.json"; json.dump(both, open(f, "w"))
        DIRTY.add(p); replan.note_pairs(rec_f, {}, pair_c)
        for x in R:   # as the quantities above
            if len(x) > 6 and at[id(x)] in used: x[6] = both.get(used[at[id(x)]], x[6])
        side_guard.save_rows(rf, R)
        o = side_guard.until(lambda: safe("setcmt.mjs", c, e, "session_base.txt", f), lambda o: cmt_verify.landed(both, o))
        if fix: out.append("comments: " + json.dumps(fix, ensure_ascii=False))
        told = set(k.strip() for k in re.findall(r"^NOT SET (.+)$", o, re.M))
        unread = cmt_verify.unread(o)
        # review r20: a comment that is not on the page after the Save did not land. review r22: the page did not load after the Save
        # (setcmt reloads twice): unknown, a note, never a stop
        lost = [k for k in ([] if unread else cmt_verify.missing(both, o)) if k not in told]
        name = lambda k: re.sub(r"#1$", "", k.lstrip("="))  # noqa: E731
        off = [name(k) for k in fpu if k not in told and k not in lost] if not unread else []
        if off: out.append("side comment taken off: " + ", ".join(off))
        for k in sorted(told) + lost:
            why = "(side comment not taken off)" if k in fpu else "" if k in told else "(not on the page after Save)"
            print(f"{p} comment NOT SET {name(k)} {why}".rstrip(), flush=True)
            if k in hk and rec is not None:   # review r21: its record is not kept as written
                rec.pop(f"catalogue|{re.sub(r'#[0-9]+$', '', k[1:])}|", None)
        if unread:
            for k in both:
                if k not in told: print(f"{p} comment not checked {name(k)} (the page did not load after Save)", flush=True)
    if rec is not None:
        st = manual_prices.load(B, p); st["hinge"] = rec; manual_prices.save(B, p, st)
    if p not in DIRTY:   # nothing changed: R (or applyall's read-back) is what the page shows, checkall reads this file (ROWS_STATE)
        side_guard.save_rows(rf, R)
    # a changed case: checkall.py reads its rows live, together with its other pages, and writes the file (ROWS_LIVE)
    print(f"== {p}\n  " + ("\n  ".join(out) or "nothing to fix"), flush=True)


CRASHED = []


def alone(p):
    """one(); a case that breaks does not keep the others from their checks (as in apply_plan.py). Its traceback is printed as Python prints it (mac_run
    makes it a stop of that case), everything of it is read from Merimen again below, and this run ends with exit 1."""
    try: one(p)
    except Exception: CRASHED.append(p); DIRTY.add(p); TICKS.discard(p); print(traceback.format_exc() + f"{p} broke in finish.py", file=sys.stderr, flush=True)


wait_login(True)
par(alone, plates)
# Rows files first (the full check below needs every case's rows file). one() wrote the file of every unchanged case; a changed case is
# read by checkall.py. Only an unchanged case whose file is missing (a failed read) is read here.
for p in [x for x in plates if x not in DIRTY and not os.path.exists(os.path.join(H, "state", f"rows_{x}_now.json"))]:
    c, e = I[p]
    # 2026-11-30 (NCH5773 "FULL CHECK DID NOT RUN"): the raw rows.mjs output is not always plain JSON, and sync_check json.load()s
    # this file -> it crashed. Write the parsed rows (read again up to 3 times) like one() does.
    # a failed read is never written: the full check then says DID NOT RUN instead of comparing photos with no rows
    side_guard.save_rows(os.path.join(H, "state", f"rows_{p}_now.json"), rows(c, e))
# 2026-12-06: a case applyall.mjs read back and nothing changed since opens no page at all in checkall (REUSE). 2026-12-22: a case changed
# above has its rows read by checkall.py at the same time as its other pages (ROWS_LIVE; that write is atomic, side_guard.save_rows);
# its ticks are read again only when they are not known from applyall or rows were deleted (SEL_STATE).
env = {**os.environ, "ROWS_STATE": "1", "REUSE": ",".join(p for p in plates if fresh(p) and p not in DIRTY),
       "ROWS_LIVE": ",".join(p for p in plates if p in DIRTY), "SEL_STATE": ",".join(p for p in plates if p in TICKS)}
py = lambda path, *a, **k: subprocess.Popen([sys.executable, path, *a], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,  # noqa: E731
                                            cwd=REPO, env={**k.pop("base", os.environ), **k})
SC = os.path.join(REPO, "tools/naming-desk/sync_check.py")
# b19 2026-12-17 (Mac QCL288: false "ADD? Front Number Plate"): checkall rewrites state/sel_<P>_now.json and sync_check reads the Misc ticks
# from that same file -> run together, sync_check found it empty. So the sync checks start only after checkall has finished.
tail = lambda e: ((e or "").strip().splitlines() or [""])[-1][:200]  # noqa: E731
gone = lambda t: [p for p in plates if not re.search(rf"^{re.escape(p)}: ", t, re.M)]  # noqa: E731
j_chk = py(os.path.join(REPO, "tools/batch/checkall.py"), B, *plates, base=env)
chk, cerr = j_chk.communicate()
# review 2026-12-22: a checkall.py that broke left no word on the case (its stderr was thrown away). Once more, every page read afresh, then said
if gone(chk) and j_chk.returncode not in (0, 75, 76):   # 75, 76 = logged out, Chrome went away: the run is put back
    print(f"checkall.py broke ({tail(cerr)}): once more", flush=True)
    j_chk = py(os.path.join(REPO, "tools/batch/checkall.py"), B, *plates, base={**env, "REUSE": "", "ROWS_STATE": "0", "SEL_STATE": ""})
    chk, cerr = j_chk.communicate()
j_syn = py(SC, os.environ["NAMES_DIR"], *plates) if os.environ.get("NAMES_DIR") else None
# 2026-11-04 (user audit: 45 cases had photo items never selected): EVERY photo name vs the estimate rows, every case.
# Any "ADD?" line must be resolved (tick / manual row / say why it is covered) before the case is done.
j_full = py(SC, os.environ.get("NAMES_DIR", "/nonexistent"), *plates, FULL="1")
# 2026-12-06: the worker-only second delete of DOOR? / WINDSCREEN? rows after checkall is gone: one() deletes the same Thatcham adds
# (side_guard.thatcham_extra) on every run and a delete still on the page after the second try is a "NOT DELETED" note; checkall only reports.
print(chk)
for p in gone(chk):
    print(f"FINAL CHECK {p}: DID NOT RUN" + (f" ({tail(cerr)})" if tail(cerr) else ""))
if j_syn:
    print(j_syn.communicate()[0])
full, ferr = j_full.communicate()
# 2026-11-30 (NCH5773, still "DID NOT RUN" after #197): say WHY - the last stderr line of sync_check (it was thrown away)
why = tail(ferr)
miss = [l for l in full.splitlines() if "ADD?" in l and not re.search(r"Chassis Number|Engine Number|Tyre (Size|Brand)", l)]
print("PHOTO ITEMS NOT ON THE ESTIMATE (resolve every line):\n" + ("\n".join(miss) if miss else "  none"))
# 2026-11-29 (website worker): say per case whether the full check really ran (a bad rows read crashes sync_check: "none" alone is no pass)
for p in plates:
    print(f"FULL CHECK {p}: " + ("ran" if re.search(rf"^{p}: (OK|\d+ to check)", full, re.M) else "DID NOT RUN" + (f" ({why})" if why else "")))
d = datetime.date.today().strftime("%d/%m/%Y"); w = os.environ.get("WORKSHOP", "?")
print("SHEET ROWS\n" + "\n".join(f"{d}\t{p}\t{w}\tD" for p in plates))
if CRASHED: sys.exit(1)
