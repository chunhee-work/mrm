#!/usr/bin/env python3
"""One case planned by several planners AT ONCE (2026-12-26, user: "Yes pls do 1& 2"). Used by autorun.plan(); SPLIT_PLAN=0 = one planner as before.

  ends     parts of the front and the rear of the car
  side     parts of the sides (doors, pillars, sills, interior)
  labour   all labour + misc
  labour2  the same labour + misc by the other model (second opinion): a labour line stays only when BOTH want the panel.
           It runs beside the others and is done before `side`, so it costs no time.

Measured on 7 reviewed cases: memory/step2-model-ab-test.md. A share that is missing or broken = no plan here (autorun then plans with one
planner); only `labour2` may fail, then the first labour planner stands.
"""
import json, os, queue, re, subprocess, threading, time

SHARES = ("ends", "side", "labour", "labour2")
MODEL2 = os.environ.get("PLAN_MODEL2", "claude-opus-5-6")   # labour2, effort medium
ENDS = ("the FRONT of the car (bumper front, bonnet, headlamps, grille, radiator and engine bay, front fenders, front wheels, front suspension, windscreen front) "
        "and the REAR of the car (bumper rear, boot lid / tailgate, rear lamps, rear panel, boot floor, quarter panels, rear wheels, rear suspension, windscreen rear), and every part that is on neither side (exhaust, fuel tank, underbody, wiring, badges, car-wide items)")
SIDE = "the SIDES of the car (front and rear doors with everything in or on them, mirrors, door glass, pillars, sills / runningboards, roof and rooflining, seats, airbags, interior)"
HEAD = ("# YOUR SHARE OF THIS CASE (this overrides the output list above)\nSeveral planners do this case at the same moment and their files are merged. "
        "Read all photo names to understand the damage, but plan ONLY your share, completely; what is not yours is done by another planner: do not mention it, no flag for it.\n")
# sections of the slim prompt a share does not need (start of the section)
SKIP_LAB = ("## CATALOGUE", "## PRICES")
SKIP_PARTS = ("## LABOUR labels", "## MISC labels", "## Earlier cases")


def prompt(sections, share):
    """slim_brief's sections cut down to one share, with the share as the last word"""
    lab = share.startswith("labour")
    S = [s for s in sections if not s.startswith(SKIP_LAB if lab else SKIP_PARTS)]
    S[-1] = re.sub(r'"coverage": \{"<photo name>".*?(?=\nWrite the file ONCE)', '(no "coverage" key)', S[-1], flags=re.S)
    if lab:
        S.append(HEAD + 'Yours: ALL labour and misc. Write only the keys "N", "R", "CM", "flags". Another planner ticks the parts exactly as the photo names say (the catalogue '
                 'is not shown here); work out which parts are replaced and decide the labour from that. Write nothing about parts.')
    else:
        S.append(HEAD + f'Yours: the PARTS of {ENDS if share == "ends" else SIDE}. Write only "CP", "manual", "qty", "cmt", "delete", "flags". NO "N", "R", "CM": another planner '
                 'does all labour and misc. A part belongs to the area of the PLACE it sits on the car, whichever catalogue group its value is in. '
                 'A photo named Front / Rear Number Plate is a misc line, never a Number Plate Holder.')
    return S


# 2027-01-01 (user "speed up the slow part"): each planner in two halves of ONE conversation. The first half (rules, photo names, earlier cases) needs
# nothing from Merimen and runs while the case is being created; the second half brings the catalogue, the labels, the draft and the prices. Six reviewed
# cases: catalogue -> plan 39 s in one go, 24 s this way, as many missed and extra rows (memory/step2-model-ab-test.md).
LATE = ("## DRAFT", "## PRICES", "## CATALOGUE", "## LABOUR labels", "## MISC labels", "# OUTPUT")
HALF1 = """# FIRST HALF OF THE JOB (now)
The catalogue, the labour / misc labels, the draft, the prices and the output format come in my NEXT message (they are being read from Merimen). Do not write any file now.
Decide now, from the photo names and the rules, everything that does not need the catalogue: open the photos you need now (not later), then answer with one compact list of
YOUR SHARE only, one line per row, no headings, no explanations, no notes after the list: <part name with side> | <group code> | <qty> | <comment or -> | <manual price only if you looked one up, else ->
(labour planner: <panel with side> | N or R, then the misc lines). Include companion parts, liners, clips, sensors and everything the rules ask for."""
HALF2 = """# SECOND HALF: the catalogue is here. Turn your list into the file.
Your list stands. Match each line to the catalogue / label text above, take what is not in the catalogue as a manual row (parts) or the nearest exact label (labour), check the DRAFT for a part your
list forgot, and write the file. Think only about lines that do not match clearly. Do not open photos again."""

HALF2_LAB = """# SECOND HALF: the labels are here. Turn your list into the file.
1. Match each line of your list to its exact label. 2. Then go through the LABOUR label list from top to bottom once: your list was made without it, so add every label the rules and the earlier
cases ask for on this hit (the inner panels, reinforcements, closings and R&R jobs behind a replaced panel, on the right side) that your list does not have. Only labels a rule or an
earlier case names for this kind of hit: no mounting brackets, nothing away from the hit. 3. The same for the
misc labels. Then write the file. Do not open photos again."""


def first(sections, share):
    """sections = slim_brief.sections(first=True)"""
    return [s for s in prompt(sections, share) if not s.startswith(LATE)] + [HALF1]


def second(sections, share):
    """sections = the full slim_brief.sections(), made after the catalogue was read"""
    S = prompt(sections, share)
    return [s for s in S if s.startswith(LATE)] + [S[-1], HALF2_LAB if share.startswith("labour") else HALF2]


class Talk:
    """one planner process that is asked twice. Every wait has an end; close() stops it."""
    def __init__(self, cmd, text, cwd, log, env=None):
        self.q, self.ok = queue.Queue(), None
        with open(log, "a") as f:
            self.w = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=f, text=True, errors="replace")
        self.log = log
        threading.Thread(target=self.listen, daemon=True).start()
        self.say(text)

    def say(self, text):
        try: self.w.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n"); self.w.stdin.flush()
        except OSError: pass   # it has ended: the wait below says so

    def listen(self):
        for l in iter(self.w.stdout.readline, ""):
            try: e = json.loads(l)
            except ValueError: e = None
            if not isinstance(e, dict): continue
            if e.get("type") == "result":
                with open(self.log, "a") as f: f.write(f"{time.strftime('%H:%M:%S')} {str(e.get('result'))[:4000]}\n")
            if e.get("type") in ("user", "result"): self.q.put(e)
        self.w.stdout.close(); self.q.put(None)   # the process has ended

    def next(self, end):
        try: return self.q.get(timeout=max(0.01, end - time.time()))
        except queue.Empty: return {"type": "late"}

    def ready(self, most):
        """True = the first half is answered"""
        end = time.time() + most
        while self.ok is None:
            e = self.next(end)
            if e is None or e["type"] in ("late", "result"): self.ok = bool(e) and e["type"] == "result" and not e.get("is_error")
        return self.ok

    def ask(self, text, have, most):
        """the second half. have() = the written answer, if it is there and whole: taken at once, the planner's last words are not waited for (2 s)"""
        end = time.time() + most
        try:
            if not self.ready(most): return False
            self.say(text)
            while True:
                e = self.next(end)
                if have(): return True
                if e is None or e["type"] in ("late", "result"): return False
        finally: self.close()

    def close(self):
        if self.w.poll() is None: self.w.terminate()
        try: self.w.wait(5)
        except subprocess.TimeoutExpired: self.w.kill(); self.w.wait()
        try: self.w.stdin.close()
        except OSError: pass


def merge(got):
    P = {"CP": [], "N": [], "R": [], "CM": [], "manual": [], "qty": {}, "cmt": {}, "delete": [], "flags": [], "labour_left_out": []}
    rows = set()
    for k in ("ends", "side"):
        g = got[k]
        for key in ("CP", "delete"):
            P[key] += [v for v in g.get(key) or [] if v not in P[key]]
        for m in g.get("manual") or []:
            t = tuple(str(x).strip().lower() for x in (m[0], m[1], m[4] if len(m) > 4 else ""))   # group, name, comment: a second price is not a second row
            if t not in rows: rows.add(t); P["manual"].append(m)
        for key in ("qty", "cmt"):
            for a, b in (g.get(key) or {}).items():
                if P[key].setdefault(a, b) != b: P["flags"].append(f"check {a}: {key} '{P[key][a]}' at the ends, '{b}' at the sides")
    both = [v for v in got["side"].get("CP") or [] if v in (got["ends"].get("CP") or [])]
    if both: P["flags"].append("used at the ends AND the sides, check the second copy: " + ", ".join(both))
    one, two = got["labour"], got.get("labour2")
    N = list(dict.fromkeys(one.get("N") or [])); R = [x for x in dict.fromkeys(one.get("R") or []) if x not in N]
    if two:
        want = list(dict.fromkeys((two.get("N") or []) + (two.get("R") or [])))
        P["labour_left_out"] = [x for x in N + R if x not in want] + [x for x in want if x not in N + R]
        N, R = [x for x in N if x in want], [x for x in R if x in want]
    P["N"], P["R"], P["CM"] = N, R, list(dict.fromkeys(one.get("CM") or []))
    for k in ("ends", "side", "labour"): P["flags"] += got[k].get("flags") or []
    return P


def read(path, share):
    """the share's file, or None. A parts planner with nothing to do still writes its empty CP list; labour must have a line."""
    try:
        with open(path) as f: g = json.load(f)
    except (OSError, ValueError): return None
    if not isinstance(g, dict): return None
    if share.startswith("labour"): return g if isinstance(g.get("N"), list) and isinstance(g.get("R"), list) and g["N"] + g["R"] else None
    return g if isinstance(g.get("CP"), list) else None


def share_file(out, share):
    return f"{os.path.splitext(out)[0]}.{share}.json"


def run(out, ask, say):
    """ask(share, path) = one planner run that writes `path`. True = the merged plan is in `out`."""
    path = {k: share_file(out, k) for k in SHARES}

    def one(k):
        try: ask(k, path[k])
        except Exception as e: say(f"planner {k}: {type(e).__name__} {str(e)[:80]}")
    for f in path.values():
        if os.path.exists(f): os.remove(f)
    T = [threading.Thread(target=one, args=(k,)) for k in SHARES]
    for t in T: t.start()
    for t in T: t.join()
    got = {k: read(f, k) for k, f in path.items()}
    for f in path.values():
        if os.path.exists(f): os.remove(f)
    lost = [k for k in SHARES if not got[k]]
    if lost: say(f"planner share without an answer: {', '.join(lost)}")
    if set(lost) - {"labour2"}: return False
    try: P = merge(got)
    except (AttributeError, IndexError, KeyError, TypeError) as e:
        say(f"planner shares do not fit together: {type(e).__name__} {str(e)[:80]}"); return False
    with open(out, "w") as f: json.dump(P, f, ensure_ascii=False)
    if P["labour_left_out"]: say("labour only one planner wanted, left out: " + ", ".join(P["labour_left_out"]))
    return True
