"""Manual-row prices set by code, never by the planning agent (plan #246 part A; playbook 08 "Manual parts + pricing").

The planning agent writes manual rows [group, name, price, qty, comment]; a language model does not give the same price twice
(DCD4004 2026-12-02: the Door Striker copy row got 384.20, 21.90 and 78.00 in three runs). This module sets every manual price in ONE
order, shared with tools/batch/fillprices.py:
  1. the owner's fixed prices (FIXED, first match in table order; its qty replaces the agent's qty)
  2. a copy row: the catalogue row with the same name on this case's details page -> that row's price
     (catalogue row N/A / 0.00 -> both rows are priced by 3-5 with the catalogue row's name; fillprices.py uses the recorded value)
  3. the reference price: price_lookup.py ref (the row name without its bracket; for a name that is not a photo name also the name
     without side / position words, the one with more reference rows wins, the full name on a tie)
  4. the owner's price lists tools/price-refs/<Brand>_*.tsv, same brand only
  5. nothing exact: the reference price of the name, else of the name without side / position words (this model before another tier),
     else 0.00
A price of step 5, of catalogue rows that differ, or of fewer than 5 reference rows is one to check: never a stop (owner 2026-12-22:
"never stop and ask user"), a PRICE CHECK line on the case at the end of every run (settle()) until a person types a price over it or
takes the row off.

Everything is written to <batch>/manual_prices_<P>.json (case id + rules hash, one entry per "<kind>|<description>|<group>").
`MANUAL_PRICES=off` keeps the agent's prices (today's behaviour, rollback without a revert).
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))

# playbook 08: "A price the user gives wins". pattern = regex on the row name; model = regex on the Merimen model text (None = any).
# `sample` names are checked by a unit test: no sample may match two entries (fixed() takes the first match in this order).
COMMERCIAL = (r"\b(LORRY|TRUCK|BUS|N-?SERIES|ELF|FUSO|CANTER|DYNA|LORIMAS|NPR\w*|NKR\w*|NHR\w*|NLR\w*|NQR\w*|FRR\w*|FVR\w*|FVZ\w*|"
              r"\d+(\.\d+)? ?TON)\b")
FIXED = [
    {"pattern": r"^bumper clips\b", "price": "10.00", "qty": 15, "model": None, "sample": "Bumper Clips"},
    {"pattern": r"^lamp daytime running\b", "price": "384.23", "qty": None, "model": r"\bMYVI\b", "sample": "Lamp Daytime Running LH"},
    # playbook 08 lorry reference prices (user): only for a lorry / truck / bus (price_lookup.py COMMERCIAL)
    {"pattern": r"^rear panel$", "price": "2600.00", "qty": None, "model": COMMERCIAL, "sample": "Rear Panel"},
    {"pattern": r"^rear mudflap\b", "price": "280.00", "qty": None, "model": COMMERCIAL, "sample": "Rear Mudflap"},
    {"pattern": r"^rear reflector\b", "price": "300.00", "qty": None, "model": COMMERCIAL, "sample": "Rear Reflector"},
    {"pattern": r"^grille front$", "price": "985.00", "qty": None, "model": COMMERCIAL, "sample": "Grille Front"},
    {"pattern": r"^door lock$", "price": "415.00", "qty": None, "model": COMMERCIAL, "sample": "Door Lock"},
    {"pattern": r"^dashboard$", "price": "1985.00", "qty": None, "model": COMMERCIAL, "sample": "Dashboard"},
    {"pattern": r"^wooden carrier rear door\b", "price": "1200.00", "qty": None, "model": COMMERCIAL, "sample": "Wooden Carrier Rear Door"},
    {"pattern": r"^wooden carrier rear support\b", "price": "600.00", "qty": None, "model": COMMERCIAL,
     "sample": "Wooden Carrier Rear Support Stainless Steel"},
    {"pattern": r"^wooden carrier step panel\b", "price": "450.00", "qty": None, "model": COMMERCIAL, "sample": "Wooden Carrier Step Panel"},
]
FEW = 5   # playbook 08: "Never trust a median of 2-3 rows. Flag any price with fewer than 5 reference rows"
POS_WORDS = re.compile(r"\b(LH|RH|Front|Rear|Frt|Rr|Upper|Lower|Upr|Lwr)\b\.?", re.I)
BAD = ("", "N/A", "0.00", "0", "0.0")


def on(env=None) -> bool:
    return (env if env is not None else os.environ).get("MANUAL_PRICES", "on").strip().lower() not in ("off", "0", "no")


def norm(t) -> str:
    return re.sub(r"\s+", " ", str(t or "")).strip()


def base(t) -> str:
    """The name without its bracket text (`Door Striker [All Doors]` -> `Door Striker`)."""
    return norm(re.sub(r"\s*\[.*$", "", norm(t)))


def strip_pos(t) -> str:
    return norm(POS_WORDS.sub(" ", base(t)))


def few(n) -> str:
    return f"only {n} reference row{'s' if n != 1 else ''}"


def money(v) -> str | None:
    try:
        f = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return None if f <= 0 else f"{f:.2f}"


def fixed(name, model):
    """(price, qty) of the first FIXED entry that matches the row name (and the model text when the entry has one), or None."""
    for f in FIXED:
        if re.search(f["pattern"], base(name), re.I) and (f["model"] is None or re.search(f["model"], model or "", re.I)):
            return f["price"], f["qty"]
    return None


# ---- page rows (rows.mjs) ---------------------------------------------------------------------------------------------------------
def page_rows(rows):
    """rows.mjs rows -> [{"name", "full", "kind", "price", "qty", "comment"}]. Old 4-field rows (before plan #246) have no full name
    and no kind: `full` falls back to the cut name and kind to None."""
    out = []
    for r in rows or []:
        if not isinstance(r, (list, tuple)) or not r:
            continue
        full = norm(r[4]) if len(r) > 4 and r[4] else norm(r[0])
        out.append({"name": norm(r[0]), "full": full, "kind": (r[5] if len(r) > 5 else None),
                    "qty": str(r[1]) if len(r) > 1 and r[1] is not None else "", "price": str(r[2]) if len(r) > 2 and r[2] is not None else "",
                    "comment": norm(r[6]) if len(r) > 6 else None})
    return out


def has_full_names(rows) -> bool:
    return any(isinstance(r, (list, tuple)) and len(r) > 5 for r in rows or [])


# ---- reference lookups ------------------------------------------------------------------------------------------------------------
_PL = {}
_PL_LOCK = threading.Lock()  # apply_plan.py prices several plates in threads (PAR); load once, never swap sys.stdout


def _price_lookup():
    with _PL_LOCK:
        if "mod" not in _PL:
            sys.path.insert(0, os.path.join(REPO, "tools"))
            import price_lookup  # noqa: E402
            _PL["mod"], _PL["blocks"] = price_lookup, price_lookup.load()
    return _PL["mod"], _PL["blocks"]


def price_data_file():
    """The data file price_lookup.py really reads (on the Mac the memory copy comes first), or None."""
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import price_lookup  # noqa: E402
    return price_lookup.DATA


def reference(name, model, lookup=None):
    """{"price", "rows", "label", "other_tier"} or None. `lookup(name, model)` replaces the data file in tests."""
    if lookup is not None:
        return lookup(name, model)
    mod, blocks = _price_lookup()
    info = mod.ref_info(blocks, name, model or "")
    if info is None:
        return None
    med, n, label, _ = info
    return {"price": f"{float(med):.2f}", "rows": n, "label": label, "other_tier": label == mod.OTHER_TIER}


def price_lists():
    out = []
    for f in sorted(glob.glob(os.path.join(REPO, "tools", "price-refs", "*.tsv"))):
        for line in open(f, encoding="utf-8", errors="replace"):
            c = line.rstrip("\n").split("\t")
            if len(c) == 5 and money(c[4]):
                out.append((os.path.basename(f), c[1], c[2], money(c[4])))
    return out


def brand_of(model):
    try:
        mod, _ = _price_lookup()
        return mod.brand_of(model or "")
    except Exception:  # noqa: BLE001
        return (re.sub(r"^\[OURS[^\]]*\]\s*", "", model or "").upper().split() or [""])[0]


def from_lists(name, model, lists=None, brand=None):
    """The owner's price lists, same brand only (playbook 08: last resort)."""
    lists = price_lists() if lists is None else lists
    b = (brand if brand is not None else brand_of(model)).upper()
    if not b:
        return None
    hit = [x for x in lists if x[0].split("_")[0].upper() == b.split()[0] and base(x[1]).lower() == base(name).lower()]
    return {"price": hit[0][3], "rows": 1, "label": f"price list {hit[0][0]}"} if hit else None


# ---- one manual row ---------------------------------------------------------------------------------------------------------------
def _ref_price(name, model, photo_names, lookup):
    """Step 3. Returns (result or None, printed note)."""
    if not norm(model):
        return None, "no model text in meta.json: reference step skipped"
    full = base(name)
    tries = [full]
    if photo_names is not None and full.lower() not in photo_names:
        short = strip_pos(full)
        if short and short.lower() != full.lower():
            tries.append(short)
    got = [(t, reference(t, model, lookup)) for t in tries]
    note = " / ".join(f"{t!r}: " + (f"{r['price']} ({r['rows']} rows{', OTHER TIER' if r.get('other_tier') else ''})" if r else "none")
                      for t, r in got) if len(got) > 1 else ""
    good = [(t, r) for t, r in got if r and not r.get("other_tier")]
    if not good:
        return None, note
    best = good[0]
    for t, r in good[1:]:
        if r["rows"] > best[1]["rows"]:  # the full name wins a tie (it comes first)
            best = (t, r)
    return {**best[1], "name": best[0]}, note


def _nearest_ref(name, model, lookup):
    """Step 5: the reference price of the name, else of the name without side / position words; this model before another tier."""
    got = [reference(t, model, lookup) for t in dict.fromkeys((base(name), strip_pos(name))) if t] if norm(model) else []
    got = [r for r in got if r]
    return next((r for r in got if not r.get("other_tier")), got[0] if got else None)


def price_row(row, *, model, page, photo_names=None, lookup=None, lists=None, brand=None):
    """One plan manual row -> {"price", "qty", "source", "rows", "twin", "twin_price", "check", "note"}; `check` = why a person should
    look at the price before submitting, None when it needs no look.
    `page` = page_rows() of the details page after gonext (catalogue rows priced by Merimen)."""
    name = norm(row[1]) if len(row) > 1 else ""
    agent_qty = str(row[3]) if len(row) > 3 and row[3] not in (None, "") else None
    res = {"price": None, "qty": agent_qty, "source": None, "rows": 0, "twin": None, "twin_price": None, "check": None, "note": ""}
    f = fixed(name, model)
    if f:
        res.update(price=f[0], source="fixed", rows=0)
        if f[1]:
            res["qty"] = str(f[1])
        return res
    # step 2: copy row (a catalogue row with this name on the page)
    cat = [r for r in page if r["kind"] != "manual"]
    cands = [r for r in cat if r["full"] == name] or [r for r in cat if base(r["full"]).lower() == base(name).lower()]
    priced_name = name
    if cands:
        prices = {money(r["price"]) for r in cands}
        pick = None
        if len(prices) == 1:
            pick = cands[0]
        else:
            want = {w.lower() for w in POS_WORDS.findall(name)}
            score = lambda r: len(want & {w.lower() for w in POS_WORDS.findall(r["full"])})  # noqa: E731
            best = max(score(r) for r in cands)
            top = [r for r in cands if score(r) == best]
            if len({money(r["price"]) for r in top}) == 1:
                pick = top[0]
            else:
                res["check"] = "several catalogue rows have different prices"
        if pick is not None:
            p = money(pick["price"])
            if p:
                res.update(price=p, source="copy", twin=pick["full"])
                return res
            res["twin"] = pick["full"]  # N/A catalogue twin: both rows get the value found below
            priced_name = pick["full"]
    also = f" (also {res['twin']})" if res["twin"] else ""
    tie = bool(res["check"])   # a copy-row tie: which catalogue row is its twin is not known, so step 5 with its own name
    if not tie:
        r, note = _ref_price(priced_name, model, photo_names, lookup)
        res["note"] = note
        if r is None:
            r = from_lists(priced_name, model, lists, brand)
        if r is not None:
            res.update(price=r["price"], source="ref" if "label" in r and not r["label"].startswith("price list") else "list",
                       rows=r.get("rows", 0))
            if res["twin"]:
                res["twin_price"] = res["price"]
            if 0 < res["rows"] < FEW and res["source"] == "ref":
                res["check"] = few(res["rows"]) + also
            return res
    near = _nearest_ref(priced_name, model, lookup)   # step 5: no exact price
    if near:
        res.update(price=near["price"], source="copy-tie" if tie else "other-tier" if near.get("other_tier") else "short-name", rows=near.get("rows", 0))
    else:
        res.update(price="0.00", source="none", rows=0)
    if res["twin"]:
        res["twin_price"] = res["price"]
    res["check"] = res["check"] or "no price for this car" + also
    return res


def key(kind, desc, group) -> str:
    return f"{kind}|{norm(desc)}|{norm(group)}"


# ---- rules hash -------------------------------------------------------------------------------------------------------------------
# review r25: hinge_cmt.py is not a price rule (its record survives a rules change on its own): left out
RULE_FILES = ["tools/merimen-part-prices-data.md", "tools/price_lookup.py", "tools/price-refs/*.tsv", "tools/step2/manual_prices.py",
              "tools/step2/labour_table.json", "tools/step2/labour_table.py"]


def rules_hash(root=REPO, files=RULE_FILES, data=None) -> str:
    """sha256 over the files the price decision reads, in a fixed order. Needs no .git; batch / state files do not change it.
    `data` is the price data file price_lookup.py really reads (default: its DATA), hashed by content wherever it lives."""
    h = hashlib.sha256()
    for pat in files:
        for f in sorted(glob.glob(os.path.join(root, pat))):
            h.update(os.path.relpath(f, root).encode() + b"\0")
            with open(f, "rb") as fh:
                h.update(fh.read())
    data = price_data_file() if data is None and root == REPO else data
    if data and os.path.exists(data):
        h.update(b"price data\0")
        with open(data, "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()[:16]


# ---- the batch file ---------------------------------------------------------------------------------------------------------------
def store_path(batch, plate) -> str:
    return os.path.join(batch, f"manual_prices_{plate}.json")


def load(batch, plate) -> dict:
    try:
        with open(store_path(batch, plate), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(batch, plate, data) -> None:
    tmp = store_path(batch, plate) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, store_path(batch, plate))


def test_na(case_id, env=None):
    """MRM_TEST_NA: the sandbox twin test (plan #246 A2). Honoured ONLY with MRM_TEST=1 on the speed-test case."""
    e = env if env is not None else os.environ
    if e.get("MRM_TEST") != "1" or str(case_id) not in ("21499064",):
        return set(), set()
    na = {norm(x) for x in (e.get("MRM_TEST_NA") or "").split("|") if norm(x)}
    nop = {norm(x) for x in (e.get("MRM_TEST_NOPRICE") or "").split("|") if norm(x)}
    return na, nop


def apply(plan, *, plate, batch, case_id, model, rows, photo_names=None, lookup=None, lists=None, brand=None, env=None,
          out=print, root=REPO, unread=False, replaced=()):
    """Set the price (and FIXED qty) of every plan manual row in place, write the batch file, print one line per row. Why a row needs a
    look stays in its record ("check"): settle() says it at the end of the run. `unread`: the estimate rows could not be read, so no
    copy row is known: the row is priced by the other steps, is one to check, and is priced again by the next apply that adds it.
    A row that stands on the page keeps its recorded price and check: nobody writes another price on it (addparts.mjs only adds). The price
    a person typed on it since the last look is the row's price from now on, also when this run takes the row off and adds it again.
    `replaced`: the names of the rows this run takes off itself (replan.rows_gone: another quantity or comment in this plan).
    A plan made again may put a row in another group: the one record of that name no row of the plan has is its record (not that of a row a
    person took off: the other group can be another part). "stood": the row was there before the worker had a record of it, its price is a
    person's; "unread" of the file: this run did not see the page before it added rows."""
    manual = plan.get("manual") or []
    if not manual:
        old = load(batch, plate)
        if old.get("rows"):   # an earlier plan's rows (the plan was made again): settle() would take their delete for a person's
            save(batch, plate, {**old, "rows": {}})
        return
    page = page_rows(rows)
    na, nop = test_na(case_id, env)
    if na or nop:
        out(f"TEST HOOK MRM_TEST_NA active {plate}: N/A {sorted(na)} no price {sorted(nop)}")
        page = [{**r, "price": "N/A"} if r["full"] in na or base(r["full"]) in na else r for r in page]
    rh = rules_hash(root)
    old = load(batch, plate)
    reuse = old.get("case_id") == str(case_id) and old.get("rules_hash") == rh
    if old and not reuse and old.get("case_id"):   # review r27: finish.py's hinge-only record has no case id: not another case
        out(f"PRICE {plate}: recorded prices not reused ({'other case' if old.get('case_id') != str(case_id) else 'rules changed; settled answers kept'})")
    same = old.get("case_id") == str(case_id)
    known, anew = {k: dict(e) for k, e in (old.get("rows") or {}).items()} if same else {}, {norm(n).lower() for n in replaced}
    here = _shares(known, page)
    for k, got in here.items():
        _take_typed(known[k], got)
    asked = {key("manual", m[1], m[0]) for m in manual if isinstance(m, list) and len(m) > 1}
    free = [k for k in here if k not in asked]
    keep = old if old.get("case_id") in (str(case_id), None) else {}   # r11: the person's hinge comments survive a rules change
    data = {"case_id": str(case_id), "rules_hash": rh, "rows": {}, "hinge": keep.get("hinge", {}), "filled": keep.get("filled", {}), **({"unread": True} if unread else {})}
    for m in list(manual):
        if not isinstance(m, list) or len(m) < 2:
            continue
        while len(m) < 5:
            m.append("" if len(m) != 3 else "1")
        k, off = key("manual", m[1], m[0]), norm(m[1]).lower() in anew
        agent = money(m[2])
        moved = [x for x in free if _name(x) == _name(k)] if k not in known else []
        at = moved[0] if len(moved) == 1 else k
        if at in free:
            free.remove(at)
        prev = known.get(at)
        if prev and prev.get("settled") and not prev.get("applied") and prev.get("source") == "removed in Merimen" and norm(m[1]) not in nop:
            # a person took the row off: it is not added again on a later apply
            manual.remove(m)
            data["rows"].setdefault(k, prev)
            out(f"PRICE {plate} {m[1]}: removed by the person in Merimen, not added again")
            continue
        stands = (unread or here.get(at)) and not off
        stood = not off and bool(stands and prev.get("stood") if prev else _unclaimed(_name(k), here, page))
        if prev and not prev.get("applied") and (not prev.get("written") or (not stands and (not reuse or prev.get("unread")))):
            prev = None  # other rules now (review r10), or priced without the page's rows: priced again when this run adds the row
        if norm(m[1]) in nop:
            res = {"price": "0.00", "qty": str(m[3]) if m[3] else None, "source": "none", "rows": 0, "twin": None, "twin_price": None,
                   "check": "no price for this car", "note": "TEST HOOK MRM_TEST_NOPRICE"}
        elif prev:   # a price a person typed (settled) is the value and stays settled; else the recorded one
            typed, f = prev.get("applied"), fixed(m[1], model)
            # the quantity is this plan's (made again it may ask for another one), never the record's
            res = {"price": typed or prev["written"], "qty": str((f and f[1]) or m[3] or prev.get("qty") or "") or None, "source": prev.get("source"),
                   "rows": prev.get("rows", 0), "twin": prev.get("twin"), "twin_price": prev.get("twin_price"),
                   "check": None if typed else _why(prev), "note": "price settled by the person reused" if typed else "recorded value reused"}
        else:
            res = price_row(m, model=model, page=page, photo_names=photo_names, lookup=lookup, lists=lists, brand=brand)
            if unread and res["source"] != "fixed":
                res["check"] = "the catalogue rows could not be read"
        m[2] = res["price"]
        if res["qty"]:
            m[3] = res["qty"]
        ent = data["rows"].get(k)
        if ent:  # the same description + group twice: one set, written with the same value
            ent["count"] += 1
            continue
        ent = data["rows"][k] = {"agent": agent, "written": res["price"], "applied": None, "source": res["source"], "rows": res["rows"],
                                 "twin": res["twin"], "twin_price": res["twin_price"], "qty": res["qty"], "count": 1, "check": res["check"]}
        if res["source"] != "fixed" and (prev.get("unread") and not prev.get("applied") if prev else unread):
            ent["unread"] = True
        if prev and prev.get("seen") and not off:   # a row the worker takes off itself is a new row next: not seen yet
            ent["seen"] = prev["seen"]
        if stood:
            ent["stood"] = True
        if prev and prev.get("settled") and prev.get("applied"):
            ent["applied"], ent["settled"] = res["price"], True
            if prev.get("twin_forced"):  # a full apply keeps the mark: the settled twin price is never forced a second time (r6)
                ent["twin_forced"] = prev["twin_forced"]
        tail = f" (agent wrote {agent}, ignored)" if agent and agent != res["price"] else ""
        out(f"PRICE {plate} {m[1]}: {res['price']} ({res['source']}, {res['rows']} rows){tail}" + (f" [{res['note']}]" if res["note"] else ""))
    save(batch, plate, data)


def _why(ent):
    """Why a recorded row needs a look, or None. "stop": a record written before 2026-12-22, when it stopped the case."""
    return ent.get("check") or ent.get("stop")


def _seen(ent) -> bool:
    """An earlier run left the row on the page, so another price or no row there now is a person's doing. "seen" = its prices at the last
    look (True in a record from before 2026-12-23)."""
    return bool(ent.get("seen") or ent.get("stop_at"))


def _name(k):
    return norm((k.split("|", 2) + [""])[1]).lower()


def _prices(d, page) -> list:
    """The prices of the manual rows of this name; same tolerance as missing_after_apply: case, spaces, Merimen's 45-character cut."""
    return sorted(money(r["price"]) or "0.00" for r in page if (norm(r["full"]).lower() == d or r["name"].lower() == d[:45].strip())
                  and r["kind"] in ("manual", None))


def _unclaimed(d, here, page) -> list:
    """The prices of the rows of this name that no recorded row has (here = _shares())."""
    got = _prices(d, page)
    for p in [p for k, ps in here.items() if _name(k) == d for p in ps]:
        got.remove(p)
    return got


def _shares(rows, page) -> dict:
    """{key: the prices on the page of this recorded row}. Rows of one name (two groups, two copies) cannot be told apart on the page:
    first each takes its own price, then what is left; a row more than recorded is somebody else's."""
    out = {}
    for d in dict.fromkeys(_name(k) for k in sorted(rows)):
        got = _prices(d, page)
        mine = [k for k in sorted(rows) if _name(k) == d and not (rows[k].get("settled") and not rows[k].get("applied"))]   # a row a person took off has none
        out.update({k: [] for k in mine})
        for own in (True, False):
            for k in mine:
                for p in list(got):
                    if len(out[k]) < (rows[k].get("count") or 1) and (not own or p == (rows[k].get("applied") or rows[k].get("written") or "0.00")):
                        out[k].append(p)
                        got.remove(p)
    return out


def _take_typed(ent, got) -> bool:
    """A price a person typed on the row (got = its prices on the page) settles it for good. Not one: a price that stood there at the last
    look already, and any price while a copy of the row still shows the worker's."""
    own = {"0.00", ent.get("applied") or ent.get("written") or "0.00"}
    last = ent["seen"] if isinstance(ent.get("seen"), list) else []
    typed = [p for p in got if p not in last] if _seen(ent) and not own & set(got) else []
    if not typed:
        return False
    ent.update(applied=typed[-1], source="typed in Merimen", settled=True)
    if ent.get("twin") and _why(ent):
        ent["twin_price"] = ent["applied"]  # the line names the N/A catalogue twin too: it follows the typed price (fillprices.py writes it)
    return True


def _say(plate, name, text, out):
    """One line of what to check before submitting (the worker puts it on the case: mac_run _CHECK)."""
    out(f"PRICE CHECK {plate} {name}: {text} before submitting")


def missing_after_apply(plan, rows, *, plate, out=print):
    """The plan's manual rows that are not on the page after apply, one line each, never a silent fall-through."""
    page = page_rows(rows)
    # review r20: counted per row, so two plan copies of one name (Door Striker Rear LH + Rear RH) need two rows on the page
    have = [{r["full"].lower()} | ({r["name"].lower()} if r["kind"] is None else set()) for r in page if r["kind"] in ("manual", None)]
    gone = []
    for m in plan.get("manual") or []:
        if not (isinstance(m, list) and len(m) > 1):
            continue
        keys = {norm(m[1]).lower(), norm(m[1])[:45].strip().lower()}
        at = next((i for i, h in enumerate(have) if h & keys), None)
        if at is not None:
            have.pop(at)
        else:
            gone.append(norm(m[1]))
            _say(plate, norm(m[1]), "the manual row is not on the estimate: add it", out)
    return gone


def not_landed(plan, rows, had=()):
    """Review 2026-12-22: the plan's manual rows whose price on the page is not the price the code set ("<name> <price>"); nobody compared
    them. `had`: names on the estimate before this run: what stands there stays (a price a person typed wins). A row that is not on the
    page at all is missing_after_apply's / the landing check's."""
    page = [(r["full"].lower(), money(r["price"]) or "0.00") for r in page_rows(rows) if r["kind"] == "manual"]
    off = []
    for m in plan.get("manual") or []:
        name, want = (norm(m[1]), money(m[2]) or "0.00") if isinstance(m, list) and len(m) > 2 else ("", "")
        mine = [x for x in page if x[0] == name.lower()]
        if not mine or name.lower() in had:
            continue
        if (mine[0][0], want) in mine:
            page.remove((mine[0][0], want))   # two copies of one name: each needs its own row
        else:
            off.append(f"{name} {want}")
    return off


def settle(batch, plate, rows, *, out=print, from_apply=False):
    """finish.py, at the end of every run: each recorded row against the page (any page order). A price a person typed over it settles it for
    good, and so does a person who took a row off that needs a look; every other row that needs one is said (again), and so is a row that
    shows another price than the worker gave it. Returns their keys.
    `from_apply`: apply() looked at the page earlier in this same run and took what a person had typed; another price now is one that moved when
    the manual rows were added (playbook 08), never a person's (review 2026-12-23). Not when it could not read the page ("unread")."""
    data = load(batch, plate)
    page = page_rows(rows)
    left, looked = [], from_apply and not data.get("unread")
    stood = {_name(k) for k, e in (data.get("rows") or {}).items() if e.get("stood")}
    for k, got in sorted(_shares(data.get("rows") or {}, page).items()):
        ent = data["rows"][k]
        desc, written, was = k.split("|", 2)[1], ent.get("written") or "0.00", ent.get("settled")
        new, own = not looked and _take_typed(ent, got), ent.get("applied") or written
        if not new and _why(ent) and not was:
            if page and not got and _seen(ent):
                new = True
                ent.update(source="removed in Merimen", settled=True)
            elif page and not got:
                left.append(k)
                _say(plate, desc, "the manual row is not on the estimate: add it", out)
            else:
                left.append(k)
                price = next((p for p in got if p in ("0.00", written)), next(iter(got), written))
                _say(plate, desc, f"{_why(ent)}, {price} on the estimate: {'type its price' if price == '0.00' else 'check it'}", out)
        elif not new and got and own not in got and _name(k) not in stood:
            left.append(k)
            _say(plate, desc, f"not the price it was given ({own}), {got[0]} on the estimate: {'type its price' if got[0] == '0.00' else 'check it'}", out)
        if new:
            out(f"PRICE SETTLE {plate} {desc}: {ent['source']}, written {written}, page {got or 'none'}")
        if got:
            ent["seen"] = got
    for name, (price, n) in sorted((data.get("filled") or {}).items()):   # an earlier run's; fillprices.py says its own
        if any(r["full"] == name and r["kind"] != "manual" and money(r["price"]) == price for r in page):
            _say(plate, name, f"{few(n)}, {price} on the estimate: check it", out)
    if data.get("rows"):
        save(batch, plate, data)
    return left


def note_filled(batch, plate, got, out=print) -> None:
    """fillprices.py wrote these N/A catalogue rows ({full name: [price, reference rows]}) from fewer than 5 reference rows: said now, and
    by settle() in a later run while the row still shows that price."""
    data = load(batch, plate)
    data["filled"] = {**(data.get("filled") or {}), **got}
    save(batch, plate, data)
    for name, (price, n) in sorted(got.items()):
        _say(plate, name, f"{few(n)}, {price} on the estimate: check it", out)


def twin_prices(batch, plate) -> dict:
    """{catalogue row full name: value} for N/A catalogue twins (fillprices.py prices them with this value, never its own lookup)."""
    out = {}
    for ent in (load(batch, plate).get("rows") or {}).values():
        if ent.get("twin") and ent.get("twin_price"):
            out[ent["twin"]] = ent["twin_price"]
    return out


def settled_twins(batch, plate) -> dict:
    """twin_prices, but only for a manual row whose price a PERSON typed. Only these may be written over a catalogue twin that already
    holds a price: a twin the first run priced keeps whatever a person typed over it later (playbook 08: a price the user gives wins).
    Review 2026-12-18 round 4."""
    out = {}
    for ent in (load(batch, plate).get("rows") or {}).values():
        if ent.get("twin") and ent.get("twin_price") and ent.get("settled") and ent.get("applied") and money(ent["twin_price"]) == money(ent["applied"]) \
                and ent.get("twin_forced") != money(ent["applied"]):   # written once: what a person types on the twin later stays (r5)
            out[ent["twin"]] = ent["twin_price"]
    return out


def mark_twins_forced(batch, plate, twins) -> None:
    """The settled price was written over these catalogue twins: never forced a second time for the same price."""
    data = load(batch, plate); hit = False
    for ent in (data.get("rows") or {}).values():
        if ent.get("twin") in twins and ent.get("applied"):
            ent["twin_forced"] = money(ent["applied"]); hit = True
    if hit:
        save(batch, plate, data)

