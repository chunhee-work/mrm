#!/usr/bin/env python3
"""Build the Step 2 planning prompt for ONE case with everything inline (2026-12-06, "规划 agent 读得太多").

  python3 tools/step2/slim_brief.py <batch_dir> <PLATE> [--revise] [--out <plan.json>]   -> prints the prompt

The old brief made the agent Read playbook 07 + 08 + 10 + the mistakes log + the catalogue JSON + the price tsv (~230 KB,
8+ tool round trips). This takes only the planning sections BY HEADING (so it follows the playbooks when they change), only
this make's part of playbook 10, the case data, the draft and the catalogue as short lines. The agent reads nothing else;
it only opens a photo when a name is ambiguous and runs price_lookup for a manual row that has no price below.
SLIM=0 in autorun.py goes back to the old brief.
Website worker (2026-12-11, web WUH1984: the brief.md prompt took 4 min 40 s; this one ~70 s, A/B on 6 b16 cases recall 95% vs 91%):
worker/autopilot_worker/mac_plan.py builds its prompt with build(..., names_file=, revise_lines=, price_cmd=, extra=). WORKER_SLIM=off = brief.md.
"""
import threading
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # the worker loads this file by its path
import split_plan

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
H = os.path.expanduser("~/mrm-bot")

# `##` headings (prefix match) the planner needs. A heading that is not found is reported on stderr, never silently dropped.
P07 = ["Rule 1", "Rule 2", "Group codes", "Quantity + comments", "Sensors", "Companion parts", "Labour N / R", "Misc ticks",
       "Website worker: Thatcham door with no photo", "DCD4004 lessons"]
P07_PART = {"Tools + commands": r"Thatcham|b14 deep review"}   # only the top-level bullets (with their sub-bullets) that match
P08 = ["Row comments", "Liners", "Manual-row groups", "Manual parts + pricing", "Quantities to check on every case"]
MIS = ["Select Parts", "Prices", "14.", "16.", "17."]
MAKES = ("toyota honda proton perodua mitsubishi nissan hyundai mini mercedes mazda subaru kia ford bmw volkswagen suzuki isuzu "
         "daihatsu lexus audi volvo peugeot chevrolet").split()
# exact Misc label texts (tickall matches the text). Used when the catalogue dump has no "misc" list (dumps before 2026-12-06).
MISC = ["Electrical (check & diagnose)", "Other items", "Underseal materials",
        "Mounting/dismounting onto Car-O-Liner frame aligner bench; knock, putty & respray to make good clamp marks on RH & LH Rocker Panel",
        "Floor board sealant", "Tail lamp sealant", "Windscreen sealant, rear", "Number plate, rear", "Number plate, front",
        "Road test", "Road wheel alignment", "Road wheel balancing", "Air cond system checking", "Air-cond gas (Normal)", "Radiator coolant",
        "Tyre LH, front", "Tyre RH, front", "Tyre LH, rear", "Tyre RH, rear"]
VIEW = re.compile(r"(?i)\bview\b|road tax|odometer|chassis number|engine compartment|^dashboard$|tyre (brand|size)")


def blocks(path):
    """[(level, heading, text)] split at every ## / ### heading; level 0 = the text before the first heading."""
    out, lvl, head, buf = [], 0, "", []
    for l in open(os.path.join(REPO, path), encoding="utf-8").read().splitlines():
        m = re.match(r"(#{2,3}) +(.*)", l)
        if m:
            out.append((lvl, head, "\n".join(buf))); lvl, head, buf = len(m.group(1)), m.group(2).strip(), [l]
        else:
            buf.append(l)
    out.append((lvl, head, "\n".join(buf)))
    return out


def pick(path, wanted, part=None):
    """the wanted `##` sections with their `###` children, in file order."""
    bl, out, found, on = blocks(path), [], set(), None
    for lvl, head, text in bl:
        if lvl == 2:
            on = next((w for w in wanted if head.startswith(w)), None)
            pk = next((k for k in (part or {}) if head.startswith(k)), None)
            if pk:
                found.add(pk); keep, cur = [], []
                for l in text.splitlines()[1:] + ["- "]:
                    if l.startswith("- "):
                        if cur and re.search(part[pk], "\n".join(cur)): keep += cur
                        cur = [l]
                    elif cur: cur.append(l)
                if keep: out.append(f"## {head} (only the planning rules)\n" + "\n".join(keep))
        if lvl >= 2 and on:
            found.add(on); out.append(text)
    for w in list(wanted) + list(part or {}):
        if w not in found: print(f"slim_brief: heading not found in {path}: {w}", file=sys.stderr)
    return "\n".join(out).strip()


def models(make, model):
    """playbook 10: the intro, this make's whole section, and any other section whose heading names the make or the model."""
    mk = re.split(r"[^a-z]", make.lower())[0]
    rx = [r"\b%s\b" % re.escape(mk)] if mk else []
    if model: rx.append(r"\b%s\b" % re.escape(model.lower()) if len(model) > 2 and not model.isdigit() else r"\b%s\s*%s\b" % (re.escape(mk), re.escape(model.lower())))
    hit = lambda h: any(re.search(r, h.lower()) for r in rx)
    out, sec = [], False
    for lvl, head, text in blocks("playbook/10-car-models.md"):
        if lvl == 0: out.append(text); continue
        if lvl == 2: sec = head.lower().split()[0].startswith(mk) if mk else False
        other = any(re.search(r"\b%s\b" % m, head.lower()) for m in MAKES if m != mk)
        if hit(head) or (sec and (lvl == 2 or not other)): out.append(text)
    return "\n".join(out).strip()


def brief_rules():
    s = open(os.path.join(REPO, "tools", "step2", "brief.md"), encoding="utf-8").read()
    a = s.index("Rules to apply that the draft often misses:"); b = s.index("## REVISE mode")
    return s[a:b].strip(), s[b:].strip()


def jload(f, d=None):
    try: return json.load(open(f))
    except Exception: return d


def case(B, p, names_file=None):
    meta = (jload(os.path.join(B, "meta.json"), {}) or {}).get(p) or (jload(os.path.join(B, "meta_rc.json"), {}) or {}).get(p, "")
    d = jload(os.path.join(B, "data", f"{p}.json"), {}) or {}
    rep, cs = d.get("report") or {}, d.get("case") or {}
    imp = rep.get("impact") or (cs.get("acc") or {}).get("impact") or ""
    fin = jload(names_file or os.path.join(B, "report", f"final_{p}.json"), []) or []
    ext = jload(os.path.join(B, "report", f"extras_{p}.json"), []) or []
    return meta, imp, rep, cs, fin, ext, d.get("notes")


def catalogue(p):
    C = jload(os.path.join(H, "s2", f"cat_{p}.json"))
    if not C: sys.exit(f"slim_brief: no catalogue ~/mrm-bot/s2/cat_{p}.json (Phase A head start / selcat2.mjs)")
    lab, g, out = {}, None, []
    for v, l, _ in C["cat"]:
        lab[v] = l
        grp, _, no = v.partition("@")
        if grp != g: g = grp; out.append(f"-- group {g}@")
        s = re.sub(r"^[A-Z]{2,3}\d{3,4} ", "", l)                    # Thatcham code, not needed
        s = s[:-len(no) - 2].rstrip() if no and s.endswith(f"({no})") else s  # the part number is already the value
        out.append(f"{no}|{s}")
    return "\n".join(out), [l for l, _ in C["labs"]], lab, (C.get("misc") or MISC)


def precedent(p, meta):
    """N / R / CM of the latest plans for the same make + model (index ~/mrm-bot/s2/models.json, kept by this script)."""
    f = os.path.join(H, "s2", "models.json"); M = jload(f, {}) or {}
    if meta and M.get(p) != meta:
        M[p] = meta
        tmp = f"{f}.{os.getpid()}.{threading.get_ident()}.tmp"   # up to 20 planners at once: never a half-written index (a broken read would wipe it)
        json.dump(M, open(tmp, "w"), ensure_ascii=False, indent=0); os.replace(tmp, f)
    key = lambda t: " ".join(t.lower().split()[:2])
    def _mt(q):   # review r19: another case's plan may be purged between the look and the read (20 planners at once)
        try:
            return os.path.getmtime(os.path.join(H, "s2", f"final_plan_{q}.json"))
        except OSError:
            return None
    same = [(q, m) for q, t in M.items() if q != p and meta and key(t) == key(meta) for m in [_mt(q)] if m is not None]
    same = [q for q, _ in sorted(same, key=lambda x: -x[1])]
    out = []
    for q in same[:2]:
        P = jload(os.path.join(H, "s2", f"final_plan_{q}.json"), {}) or {}
        # no plate: the other case may be another firm's, and this text goes to an agent whose last line is shown on the case page
        out.append(f"- an earlier case ({M[q]}): N {json.dumps(P.get('N', []))} | R {json.dumps(P.get('R', []))} | CM {json.dumps(P.get('CM', []))}")
    # the user's FINAL labour for cases of this model in memory/labour-diff-log.md (plates from the playbook-10 headings of this model)
    mk, md = (meta.split() + ["", ""])[:2]
    pl = set()
    for lvl, head, _ in blocks("playbook/10-car-models.md"):
        if lvl and md and len(md) > 2 and re.search(r"\b%s\b" % re.escape(md.lower()), head.lower()) and "·" in head:
            pl |= set(re.findall(r"\b[A-Z]{1,3}\d{1,4}[A-Z]?\b", head.split("·", 1)[1]))
    try:
        log = open(os.path.join(REPO, "memory", "labour-diff-log.md"), encoding="utf-8").read().splitlines()
    except OSError:
        log = []
    for q in sorted(pl - {p})[:3]:
        hit = [l for l in log if re.match(r"- (\*\*%s\*\*|%s:)" % (q, q), l)]
        out += [f"- labour log, {md} {l[2:1400]}" for l in hit[-2:]]
    return "\n".join(out)


def price(name, model):
    try:
        o = subprocess.run([sys.executable, os.path.join(REPO, "tools", "price_lookup.py"), "ref", name, "--model", model],
                           capture_output=True, text=True, timeout=60, cwd=REPO).stdout
        m = re.search(r"REF .*?RM([\d,]+\.\d\d)\s+<- median of (\d+) rows, ([^\n]*)", o)
        return f"{m.group(1).replace(',', '')} ({m.group(2)} rows, {m.group(3).strip()[:60]})" if m else "no reference"
    except Exception as e:
        return f"lookup failed ({type(e).__name__})"


def prices(names, model):
    """one price_lookup per name, all at once (each is its own python start + file load, ~1-2 s; 3-6 names were 6-10 s one after another).
    The order of `names` is kept."""
    names = list(names)
    if not names: return []
    with ThreadPoolExecutor(min(8, len(names))) as ex:
        return [f"- {n}: {r}" for n, r in zip(names, ex.map(lambda n: price(n, model), names))]


def build(B, p, revise=False, out=None, names_file=None, revise_lines=None, price_cmd=None, extra="", lookup=True, share=None):
    """names_file: the names to plan on (website head start: headstart_names_<P>.json); revise_lines: the changed names as lines
    (website REVISE); price_cmd: the price script as the planner may run it; extra: host lines (MANUAL_PRICES / LABOUR_TABLE);
    lookup=False: no price lookups here (the code prices the manual rows).
    share = one of split_plan.SHARES: only that planner's part of the case"""
    S = sections(B, p, revise, out, names_file, revise_lines, price_cmd, extra, lookup)
    return "\n\n".join(split_plan.prompt(S, share) if share else S)


def door_names(names, have):
    """2026-12-26: the door rows that are often a manual copy (one catalogue value for two doors) or missing from the catalogue. Every planner
    with a door looked up the same ones itself, 5-8 s each time -> priced here, each for its own door (a bare name made the planner write one
    bare row for two doors). have = names priced already."""
    D = sorted({m.groups() for n in names if (m := re.fullmatch(r"Door (Front|Rear) (LH|RH)", n or ""))})
    if not D: return []
    out = ["Door Striker"] + [f"Door Regulator Motor {s}" for s in sorted({s for _, s in D})]
    for d, s in D:
        out += [f"Door Outer Release Handle {d} {s}", f"Weather Sheeting Door {d} {s}", f"Door {d} Hinge Upper {s}", f"Door {d} Hinge Lower {s}", f"Door Check Strap {d} {s}"]
    return [n for n in out if n not in have]


def sections(B, p, revise=False, out=None, names_file=None, revise_lines=None, price_cmd=None, extra="", lookup=True, first=False):
    """first=True (2027-01-02, the Mac's two halves): before the case is in Merimen: no catalogue, draft or prices yet (their sections stay empty)"""
    out = out or os.path.join(H, "s2", f"final_plan_{p}.json")
    pc = price_cmd or "python3 tools/price_lookup.py"
    meta, imp, rep, cs, fin, ext, notes = case(B, p, names_file)
    tok = meta.split()
    make, model = (tok[0] if tok else ""), (tok[1] if len(tok) > 1 else "")
    cat, labs, lab, misc = ("", [], {}, []) if first else catalogue(p)
    prec = precedent(p, meta)
    tick = {} if first else jload(os.path.join(H, "s2", f"tick_{p}.json"), {}) or {}
    miss = {} if first else jload(os.path.join(H, "s2", f"miss_{p}.json"), {}) or {}
    why = miss.get("why") or {}
    rules, rev = brief_rules()
    names = [f"{x.get('n')}. {x.get('name')}" for x in fin]
    ask = [n for n in (miss.get("missing") or []) if not VIEW.search(n)]
    prices_ = prices(ask + door_names([x.get("name") for x in fin] + [str(x) for x in ext], ask), meta) if lookup and not first else []
    S = [f"""You are a Step 2 PLANNING agent for ONE Merimen motor-claim case: {p} ({meta}; impact: {imp or '?'}).
PLANNING ONLY. Never touch Merimen, never run any .mjs or anything that talks to Chrome. You write ONE file: {out}

Everything you need is in this message: the user's rules (cut from the playbooks), the case's photo names, the draft and the
whole catalogue. Do NOT read the playbooks, brief.md, the catalogue JSON or tools/price-refs. Allowed tool use, only when needed:
- open a photo when a name is ambiguous (side, how many sensors, replaced or repaired, steel or alloy wheel):
  {B}/report/photos/{p}/NN.jpg  (NN = the photo number below, two digits);
- a bumper is on the list and no name says Sensor: open that bumper photo once. Sensors or sensor holes in it -> both sensors; none -> no sensor row;
- a price for a manual row that is not listed under PRICES (run from {REPO}):
  {pc} refs "<part 1>" "<part 2>" ... --model "{meta}"   -> one price per part, ALL names in ONE call;
  note the row count, flag < 5 rows.
Decide from the names first and write the file once. Before writing, check: every CP value is in the catalogue below and in a
group that fits the part (07 Group codes: a Boot Lid Hinge under 100@ Front Door is wrong -> the other side's value, qty 2,
comment "Rear LH & Rear RH"); every N / R / CM text is copied exactly from the LABOUR / MISC lists below."""
         + (f"\n{extra}" if extra else ""),
         "# RULES — brief\n" + rules,
         "# RULES — playbook 07 (Select Parts + Labour)\n" + pick("playbook/07-select-parts-and-labour.md", P07, P07_PART),
         "# RULES — playbook 08 (estimate details: comments, manual rows, quantities)\n" + pick("playbook/08-estimate-details.md", P08),
         "# RULES — past mistakes\n" + pick("memory/mistakes-log-sinar-batch2.md", MIS),
         f"# RULES — playbook 10, this make ({make} {model})\n" + models(make, model),
         f"# CASE {p}\nMerimen model: {meta}\nImpact: {imp}\nVehicle (case data): {json.dumps(cs.get('veh') or rep.get('veh') or {}, ensure_ascii=False)}"
         + (f"\nNotes: {json.dumps(notes, ensure_ascii=False)[:600]}" if notes else ""),
         "## Photo names (the names decide the parts; n = photo number)\n" + "\n".join(names),
         "## Parts the user added with Space (no photo; select them exactly like a photo name)\n" + (json.dumps(ext, ensure_ascii=False) if ext else "none"),
         ("## DRAFT: none (step2_plan.py failed or had no catalogue): plan every name from the photo names and the catalogue below"
          if not os.path.exists(os.path.join(H, "s2", f"tick_{p}.json")) else  # review r15/r16: no empty draft that looks real
          "## DRAFT from step2_plan.py (often wrong: wrong group, same value twice, one side only, missed items — fix it)\n"
         + "CP:\n" + "\n".join(f"{v} | {lab.get(v, '?? NOT IN CATALOGUE')} | {why.get(v, '')}" for v in tick.get("CP", []))
         + "\nN: " + json.dumps(tick.get("N", [])) + "\nR: " + json.dumps(tick.get("R", [])) + "\nCM: " + json.dumps(tick.get("CM", []))
         + "\nNames the draft found no catalogue item for: " + json.dumps(miss.get("missing") or [])),
         "## Earlier cases of the same model (precedent for labour and misc — e.g. which R&R jobs and inner panels the user keeps; NOT rules, "
         "the photo names of THIS case decide)\n" + (prec or "none"),
         "## PRICES already looked up for those names and for the usual door copies (same model -> same brand -> all); a price for a part that is a catalogue row is only for its manual copy\n" + ("\n".join(prices_) or "none"),
         "## CATALOGUE (every item). Line = partno|label ; the CP value is <group>@<partno> with the group header above the line. "
         "Copy values exactly.\n" + cat,
         "## LABOUR labels (N and R use ONLY these exact texts)\n" + "\n".join(labs),
         "## MISC labels (CM uses ONLY these exact texts; the playbook's short names such as \"Car-O-Liner bench\" or \"Windscreen sealant rear\" "
         "mean the full label here)\n" + "\n".join(misc),
         f"""# OUTPUT — write {out} as JSON with exactly these keys
"CP": ["<group>@<partno>", ...]            catalogue values to tick (each value once)
"N": [labour labels], "R": [labour labels]  exact texts from LABOUR labels
"CM": [misc labels]                         exact texts from MISC labels (sets: playbook 07 Misc ticks)
"manual": [["<group>", "<name>", "<price>", "<qty>", "<comment>"], ...]   rows with no catalogue item (photo name)
"qty": {{"<row name>": "<n>"}}                row name = the catalogue label's part name
"cmt": {{"<row name>": "<comment>"}}
"delete": ["<display name>", ...]           Thatcham auto-added rows with no photo (Door Rear LH, Windscreen Front ...)
"flags": [one short line each (max 12 words): a doubt, a price with < 5 rows, `misc: <areas> combined`]   nothing else; no prose
"coverage": {{"<photo name>": "<what covers it>"}}   ONLY a photo name whose covering row has a DIFFERENT name (alias, part-number match,
                                              manual row, evidence only); a name that equals its row's name is left out
Write the file ONCE, compact (no indentation, no blank lines). Then reply exactly one line: `{p} ok CP <n> N <n> R <n> CM <n> manual <n>`.
Only when you could NOT write a valid plan (a STOP): say why, in at most 5 lines."""]
    if revise:
        rv = jload(os.path.join(B, f"revise_{p}.json"), {}) or {}
        old = open(out).read() if os.path.exists(out) else "{}"
        changed = ("  " + "\n  ".join(revise_lines)) if revise_lines else (
            f"  new names:     {json.dumps(rv.get('new') or [], ensure_ascii=False)}\n"
            f"  removed names: {json.dumps(rv.get('removed') or [], ensure_ascii=False)}")
        S.insert(1, f"""# REVISE MODE — do NOT plan from zero
{rev}

The existing plan (made from the MODEL's names) is below. The user's final names differ ONLY in:
{changed}
Remove what only a removed name needed, add what each new name needs (companions, labour, misc, qty/cmt, price), keep
"coverage" (only names whose covering row has a different name) and "flags" right for those names, keep everything else as it is, and overwrite {out}.

EXISTING PLAN:
{old}""")
    return S


if __name__ == "__main__":
    a = sys.argv[1:]
    o = a[a.index("--out") + 1] if "--out" in a else None
    print(build(os.path.abspath(a[0]), a[1], "--revise" in a, o))
