#!/usr/bin/env python3
"""Fill catalogue rows that Merimen shows with NO price (N/A / 0.00).

  python3 fillprices.py <batch_dir> [PLATE ...]      # dry run: prints the price it would use + source + ref count
  APPLY=1 python3 fillprices.py <batch_dir> [PLATE ...]

Price order (playbook 08): 1) same row elsewhere in this case (e.g. LH priced, RH N/A), 2) tools/price_lookup.py ref --model,
3) ONLY when there is no reference price: the user's price lists tools/price-refs/*.tsv (same brand; part number, then name),
0) FIRST the owner's fixed prices (tools/step2/manual_prices.py FIXED, plan #246), and an N/A twin of a manual copy row takes the
value recorded for it. Prices with < 5 reference rows are marked "FLAG", and said in a PRICE CHECK line once they are on the page.
"""
import glob, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mrm import safe, par, ids, wait_login, H

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "step2"))
import side_guard  # noqa: E402
import manual_prices  # noqa: E402  plan #246: ONE fixed-price table + evaluator for manual rows and N/A catalogue rows


def refs():
    out = []
    for f in glob.glob(os.path.join(REPO, "tools", "price-refs", "*.tsv")):
        for l in open(f):
            c = l.rstrip("\n").split("\t")
            if len(c) == 5 and re.match(r"^[\d.]+$", c[4] or "") and float(c[4]) > 0:
                out.append((os.path.basename(f), c[1], c[2], float(c[4])))
    return out


def base(n):
    return re.sub(r"\s*\[.*$", "", n).strip()


def lookup(name, model=""):
    # 2026-11-04: use `ref --model` (same model -> brand -> same class in the tier); the old all-models median priced a Mazda from a Vellfire
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "price_lookup.py"), "ref", name, "--model", model or ""], capture_output=True, text=True, cwd=REPO)
    m = re.search(r"REF .*?RM([\d,]+\.\d\d)\s+<- median of (\d+) rows, ([^\n]*)", r.stdout)
    if not m or "OTHER TIER" in m.group(3):
        return (None, 0)
    return (m.group(1).replace(",", ""), int(m.group(2)))


# a twin that already holds a price: written by its own setprices.mjs run with FORCE=1 (the plain run never touches a priced row)
SETTLED = "the price settled on its manual copy row (plan #246)"


def plan(p, cat, rows, R, model="", twins=None, settled=None):
    """twins (plan #246 A): {catalogue row full name: value} recorded by manual_prices.py for an N/A catalogue twin of a manual copy
    row; that row gets exactly that value (never its own lookup), so the two rows cannot differ."""
    out = {}; twins = twins or {}; settled = settled or {}   # settled: manual_prices.settled_twins (a person's price), the only forced write
    # setprices.mjs writes a key into EVERY unpriced row of that text: a catalogue row whose text is also a manual row's text gets
    # only the recorded twin value, never its own lookup (that would fill a stopped 0.00 manual row behind the code's back)
    mtext = {str(x[4]).lower() for x in rows if len(x) > 5 and x[5] == "manual" and x[4]} if manual_prices.on() else set()
    # review r22: with MANUAL_PRICES on, a manual row's price may be one a person still has to check (other tier, copy tie): it is
    # never copied to the other side's catalogue row; only catalogue rows give an "other side" price
    priced = {base(x[0]): x[2] for x in rows if x[2] not in ("", "N/A", "0.00") and not (manual_prices.on() and len(x) > 5 and x[5] == "manual")}
    pn = {v: (re.search(r"\(([^)]+)\)\s*$", l) or [None, None])[1] for v, l, _ in cat}; nm = side_guard.part_names({"cat": cat})
    for x in rows:
        if x[2] not in ("", "N/A", "0.00"):
            # review 2026-12-18: a catalogue twin that already holds a price (the other-tier value of the first run) still takes the
            # price a PERSON settled on its manual copy row (never a price the code only recorded: a hand-typed price wins)
            fl = re.sub(r"\s+", " ", str(x[4])).strip() if len(x) > 4 and x[4] else x[0]
            tw = settled.get(fl) or settled.get(x[0])
            if tw and tw != "0.00" and not (len(x) > 5 and x[5] == "manual") and manual_prices.money(x[2]) != manual_prices.money(tw):
                out[fl] = (tw, SETTLED, 99)
            continue
        if manual_prices.on() and len(x) > 5 and x[5] == "manual":
            continue  # plan #246 A: manual prices are set by code; a 0.00 manual row is a PRICE CHECK line for the person who submits, never filled here
        name = x[0]; b = base(name); side = re.sub(r"\b(LH|RH)\b", lambda m: "RH" if m.group(1) == "LH" else "LH", b)
        full = re.sub(r"\s+", " ", str(x[4])).strip() if len(x) > 4 and x[4] else name
        key = full  # setprices.mjs matches the whole description; the 45-character cut never matches a longer name
        fx = manual_prices.fixed(b, model)
        if fx:  # the same fixed value a manual copy row gets from the code: safe to write into both
            out[key] = (fx[0], "rule", 99)
        elif full in twins or name in twins:
            out[key] = (twins.get(full) or twins[name], "same value as its manual copy row (plan #246)", 99)
        elif key.lower() in mtext:
            continue
        else:
            if side in priced:
                out[key] = (priced[side].replace(",", ""), "other side in this case", 99); continue
            # the part numbers of the row's own variant ("[Inner - at Tailgate]"), else of every part of that name
            own = [v for v in pn if nm.get(v, "").lower() == full.lower()] or [v for v in pn if base(nm.get(v, "")) == b]; nos = [pn[v] for v in own if pn[v]]
            mk = (model.split() or [""])[0].upper()   # 2026-11-04: a price list only for its own brand (a Suzuki got a Perodua Myvi price)
            RB = [rf for rf in R if rf[0].split("_")[0].upper() == mk]
            hit = [rf for rf in RB if rf[2] in nos] or [rf for rf in RB if rf[1].lower() == b.lower()]
            # 2026-11-04 (user): the Myvi / Proton / Toyota price lists are a LAST resort; the reference price comes first
            v, n = lookup(b, model)
            if v:
                out[key] = (v, f"price_lookup median of {n}", n); continue
            if hit:
                out[key] = ("%.2f" % hit[0][3], f"price list {hit[0][0]} (no reference price)", 1)
    return out


def shown(out):
    """{row text in lower case: [price or None, ...]} of setprices.mjs's read-back (its VERIFY line: "<desc> x<qty> @<price> | ...")"""
    v = next((l for l in (out or "").splitlines()[::-1] if l.startswith("VERIFY")), "")
    got = {}
    for part in v[len("VERIFY"):].split(" | "):
        m = re.match(r"\s*(.*?) x\S* @(.*)$", part)
        if m:
            got.setdefault(m[1].strip().lower(), []).append(manual_prices.money(m[2].replace(",", "").strip()))
    return got


def landed(out, prices):
    """The keys whose price setprices.mjs read back after its save. Review r7: a save that did not land must not count as written (the
    settled twin would never be written again)."""
    got = shown(out)
    # review r8: EVERY row of that text must show it: the manual copy row often has the twin's exact text and already holds the
    # settled price, so "any row" would count a twin whose save did not land
    return {k for k, val in prices.items() if got.get(k.lower()) and all(x == manual_prices.money(val) for x in got[k.lower()])}


def main():
    b = sys.argv[1]; I = ids(os.path.join(b, "ids.txt")); plates = sys.argv[2:] or list(I); R = refs(); apply = os.environ.get("APPLY") == "1"
    if apply:
        wait_login(True)
    global META
    try: META = json.load(open(os.path.join(b, "meta.json")))
    except (OSError, ValueError): META = {}
    def one(p):
        c, e = I[p]
        # 2026-12-06: finish.py passes ROWS_STATE=1 when ~/mrm-bot/state/rows_<P>_now.json is applyall's fresh read-back (no second read)
        rf = os.path.join(H, "state", f"rows_{p}_now.json")
        rows = side_guard.load_rows(rf) if os.environ.get("ROWS_STATE") == "1" else None   # None: missing, empty or unreadable
        if rows is None:
            rows = side_guard.parse_rows(lambda: safe("rows.mjs", c, e, "session_base.txt"))
        if not rows:  # review r25: it printed nothing and exited 0; now the run ends non-zero, so finish.py tries once more, then notes it
            print(f"{p} rows.mjs gave no rows: no price written", file=sys.stderr, flush=True)
            EMPTY.append(p)
            return
        cat = json.load(open(os.path.join(H, "s2", f"cat_{p}.json")))["cat"]
        pl = plan(p, cat, rows, R, META.get(p, ""), manual_prices.twin_prices(b, p) if manual_prices.on() else None,
                  manual_prices.settled_twins(b, p) if manual_prices.on() else None)
        for k, (v, src, n) in pl.items():
            print(f"{p}  {k} -> {v}  ({src}){'  FLAG <5 refs' if n < 5 else ''}", flush=True)
        plain = {k: v for k, (v, src, _) in pl.items() if src != SETTLED}
        forced = {k: v for k, (v, src, _) in pl.items() if src == SETTLED}

        def put(name, prices, force=False):
            """setprices.mjs for these rows, then once more for those its read-back does not show (review 2026-12-22: one save Merimen did not
            take lost the price; the same value again changes nothing). Without `force` only for a row that still has no price at all: one
            that holds another price is not written anyway. -> the keys that are on the page"""
            f = os.path.join(H, "s2", name); env = {**os.environ, "FORCE": "1"} if force else None; got = set()
            for _ in range(2):
                left = {k: v for k, v in prices.items() if k not in got}
                json.dump(left, open(f, "w"))
                o = safe("setprices.mjs", c, e, "session_base.txt", f, env=env).strip()
                print(p, (o.splitlines() or ["setprices printed nothing"])[-1], flush=True)
                got |= landed(o, left); page = shown(o)
                if not any(k not in got and (force or None in page.get(k.lower(), [None])) for k in left):
                    break
            return got
        if apply and plain:
            on = put(f"autoprice_{p}.json", plain)
            # a settled twin filled by the plain write (it was still N/A) counts as written too: a price the person types on it
            # later is theirs, never forced over (review r6)
            st = manual_prices.settled_twins(b, p) if manual_prices.on() else {}
            done = {k for k in on if k in st and manual_prices.money(plain[k]) == manual_prices.money(st[k])}
            if done:
                manual_prices.mark_twins_forced(b, p, done)
            thin = {k for k in on if pl[k][1].startswith("price_lookup") and pl[k][2] < manual_prices.FEW}
            if manual_prices.on() and thin:
                manual_prices.note_filled(b, p, {k: [manual_prices.money(plain[k]), pl[k][2]] for k in thin})
        if apply and forced:
            # only these keys, with FORCE=1: the catalogue twin already holds the first run's price and must take the settled one
            if (done := put(f"autoprice_settled_{p}.json", forced, force=True)):
                manual_prices.mark_twins_forced(b, p, done)   # once: a price typed on the twin afterwards is the person's
            for k in sorted(set(forced) - done):   # the two rows of one part show two prices now: said, not left in a line nobody reads
                was = next((x[2] for x in rows if k in (re.sub(r"\s+", " ", str(x[4])).strip() if len(x) > 4 else "", x[0]) and x[5:6] != ["manual"]), "0.00")
                print(f"PRICE CHECK {p} {k}: its copy row has {forced[k]}, {was} on the estimate: check it before submitting", flush=True)
    par(one, plates)
    if EMPTY:
        sys.exit(3)


EMPTY = []

if __name__ == "__main__":
    main()
