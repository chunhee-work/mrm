"""The worker decides by what the batch scripts print (mac_run.py). These tests read the scripts' own source, so a text that is changed on
one side only is found here and not on a live case (design review 2026-12-22)."""

import ast
import glob
import os
import re

import pytest

from autopilot_worker import mac_phase, mac_run

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PLATE = "BNN6055"
BATCH = ("tools/batch/phase_a.py", "tools/batch/phase_b.py", "tools/batch/photos.py", "tools/batch/pick_model.py")


def _read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def _docstrings(source: str) -> set[int]:
    """The line numbers of the texts that only explain the code (a string that stands alone): nobody prints them."""
    return {i for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)
            for i in range(n.lineno, n.end_lineno + 1)}


def _script_lines() -> list[str]:
    """Every line of the scripts the worker runs, without the comment lines and docstrings."""
    out = []
    for g in ("tools/batch/*.py", "tools/step2/*.py", "tools/naming-desk/*.py", "tools/mrm-bot/*.mjs"):
        for f in sorted(glob.glob(os.path.join(ROOT, g))):
            if not os.path.basename(f).startswith("test_"):
                source = _read(os.path.relpath(f, ROOT))
                skip = _docstrings(source) if f.endswith(".py") else ()
                out += [x.strip() for i, x in enumerate(source.splitlines(), 1) if i not in skip and not x.strip().startswith(("#", "//"))]
    return out


def _alternatives(rx: re.Pattern) -> list[str]:
    """The top-level alternatives of a pattern: "a|b(c|d)" -> ["a", "b(c|d)"]."""
    out, cur, depth, i, s = [], "", 0, 0, rx.pattern
    while i < len(s):
        if s[i] == "\\":
            cur += s[i:i + 2]
            i += 2
            continue
        depth += {"(": 1, ")": -1}.get(s[i], 0)
        if s[i] == "|" and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += s[i]
        i += 1
    return out + [cur]


# texts no script prints: Python's own crash header, and what the worker writes itself (mac_run.py)
NOT_FROM_A_SCRIPT = {
    r"Traceback \(most recent call last\)",
    "Merimen's list has no ",
    "did not fully land",
    "not confirmed twice",
    "Select Parts ticking printed nothing",
    "the manual rows printed nothing",
    r"the estimate details \(conditions, misc, paint\) printed nothing",
}
# print('manual', [...]): the empty list is only there at run time, so the word the script prints first is looked for
FIRST_WORD = {r"^manual \[\]$": "print('  manual',", r"^est \[\]$": "print('  est',", r"^\S+ tick \[\]$": "print(p,'tick',"}


@pytest.mark.parametrize("name", ["_STOP", "_PHOTO_OFF", "_NOTE", "_APPLY_NOTE", "_CHECK", "_SOFT_A", "_SOFT_PHOTOS", "_SOFT", "_ERR",
                                  "_USER", "_UNCLEAR", "_NEVER"])  # the last three decide who is asked (mac_phase.py)
def test_every_text_the_worker_looks_for_is_still_printed_by_a_script(name):
    lines = _script_lines()
    source = _read("worker/autopilot_worker/mac_run.py")
    tree, doc = ast.parse(source), _docstrings(source)
    pattern = {id(x) for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "compile" for x in ast.walk(n)}
    own = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in pattern and n.lineno not in doc]
    found = getattr(mac_run, name, None) or getattr(mac_phase, name)
    for rx in found if isinstance(found, list) else [found]:
        for alt in _alternatives(rx):
            if alt in NOT_FROM_A_SCRIPT:
                assert "Traceback" in alt or any(re.search(alt, x) for x in own), f"{name}: the worker does not write {alt!r} any more"
                continue
            if alt in FIRST_WORD:
                assert any(FIRST_WORD[alt] in x for x in lines), f"{name}: no script prints {alt!r}"
                continue
            assert any(re.search(alt.lstrip("^"), x) for x in lines), f"{name}: no script prints {alt!r}"


def _texts(rel: str) -> list[tuple[int, str]]:
    """Every text a script prints or puts together, as it would stand in the output: a value that names plates becomes the plate, any other
    value an x. A print(p, "…") is one text."""
    plates = {"p", "plates", "todo", "ok", "P"}

    def show(n) -> str:
        if isinstance(n, ast.Constant):
            return str(n.value) if isinstance(n.value, (str, int)) else ""
        if isinstance(n, ast.JoinedStr):
            return "".join(show(v) for v in n.values)
        if isinstance(n, ast.FormattedValue):
            return PLATE if plates & {x.id for x in ast.walk(n.value) if isinstance(x, ast.Name)} else "x"
        if isinstance(n, ast.Name):
            return PLATE if n.id in plates else "x"
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            return show(n.left) + show(n.right)
        return "x"

    out, inside = [], set()
    for n in ast.walk(ast.parse(_read(rel))):
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "print":
            out.append((n.lineno, " ".join(show(a) for a in n.args)))
            inside |= {id(x) for a in n.args for x in ast.walk(a)}
    for n in ast.walk(ast.parse(_read(rel))):  # a stop line that is put in a list first
        if isinstance(n, ast.JoinedStr) and show(n).strip().startswith("STOP:") and (n.lineno, show(n)) not in out:
            out.append((n.lineno, show(n)))
    return out


def test_every_stop_line_of_the_batch_scripts_stops_the_case(tmp_path):
    seen = 0
    for rel in BATCH:
        for line, text in _texts(rel):
            if not re.search(r"\bSTOP:", text):
                continue
            seen += 1
            phase = "B" if rel.endswith("phase_b.py") else "A"
            run = mac_run.parse(phase, PLATE, 0, text + "\n", str(tmp_path))
            assert run.stops == [text.strip()], f"{rel}:{line}: {text}"
            assert not run.ok, f"{rel}:{line}: {text}"
    assert seen >= 20  # the reader above still finds them


def test_a_line_that_is_no_stop_is_not_read_as_one(tmp_path):
    """Review round 2, 2026-12-22: "case N is not in the worklist yet, going on ..." held the words of a stop: a Phase A that had done all
    its work was counted as interrupted and run again."""
    for rel in [*BATCH[:2], "tools/batch/mrm.py"]:
        for line, text in _texts(rel):
            if not re.search(r"\bSTOP\b|^(LOGGEDOUT|CHROMECHANGED)", text):
                assert mac_run.parse("B" if rel.endswith("phase_b.py") else "A", PLATE, 0, text + "\n", str(tmp_path)).stops == [], f"{rel}:{line}: {text}"


def test_every_photo_line_that_leaves_photos_out_is_read(tmp_path):
    """photos.py: a photo it would not guess about is said with "playbook 06" or in capitals, a case without a photo plan in words. Each of
    these lines is found; the lines about photos that are fine are not."""
    left_out, fine = [], []
    for _, text in _texts("tools/batch/photos.py"):
        if text.startswith(PLATE) and "make/model" not in text:  # the photo model's own line, on the owner's Mac only
            (left_out if re.search(r"\bNOT\b|playbook 06|still short|not in photoplan", text) else fine).append(text)
    assert len(left_out) >= 12 and len(fine) >= 5
    for text in left_out:
        assert mac_run.parse("A", PLATE, 0, text + "\n", str(tmp_path)).stops == [text], text
    for text in fine:
        assert mac_run.parse("A", PLATE, 0, text + "\n", str(tmp_path)).stops == [], text


def test_a_page_script_that_broke_for_this_case_is_read(tmp_path):
    """reportpar.mjs, narrpar.mjs and the create script say `<plate>: ERR <why>` when the page broke for one case."""
    for rel in ("tools/mrm-bot/reportpar.mjs", "tools/mrm-bot/narrpar.mjs", "tools/mrm-bot/createpar2_sinar.mjs"):
        assert re.search(r": ERR ", _read(rel)), rel
    run = mac_run.parse("A", PLATE, 0, f"   {PLATE}: ERR page not loaded\n", str(tmp_path))
    assert run.stops == [f"{PLATE}: ERR page not loaded"]


# The lines that say a step went through: (the script, the pieces of its source that make the line, the line). A line that is changed on one
# side only would make every case do the step again and carry a note that is not true
SAID_WELL_A = [
    ("reportpar.mjs", ("PLATE+': '+fa+(fa==='dsp_selection'||fa==='dsp_details'?' ✅':' ⛔')",), f"{PLATE}: dsp_selection ✅"),
    ("reportpar.mjs", ("PLATE+': names mgr='+WHO.mgr+' adj='+WHO.adj",), f"{PLATE}: names mgr=1 adj=1"),
    ("pinkchk.mjs", ("return {pink,station:", "p+' '+JSON.stringify(r)"), f'{PLATE} {{"pink":[],"station":"X"}}'),
    ("disclabourpar.mjs", ("'PD='+g('PARTDISCPC')+' SP='+g('SPCDISCPC')+' L='+g('LRPRATE')+'/'", "PLATE+': '+v+' | Betterment='"),
     f"{PLATE}: PD=10 SP=0 L=30/30/30/30 | Betterment=0%"),
    ("narrpar.mjs", ("r.s+':'+(r.on?'✓':'✗')+(saved(r)?'T':'0')", "PLATE+' VERIFY: '+chk"), f"{PLATE} VERIFY: 500:✓T 510:✓T 520:✓T 530:✓T 540:✓T"),
    ("../batch/phase_a.py", ("{p}: PDF rows in Merimen = {'?' if n < 0 else n} of {want}",), f"   {PLATE}: PDF rows in Merimen = 3 of 3"),
]
SAID_WELL_FINISH = [
    ("../batch/checkall.py", ("{p}: {'OK' if not bad else ''}  ",), f"{PLATE}: OK  TOTAL RM9,000.00"),
    ("../naming-desk/sync_check.py", ("{p}: {'OK' if not out else",), f"{PLATE}: OK"),
    ("../step2/finish.py", ('"PHOTO ITEMS NOT ON THE ESTIMATE (resolve every line):',), "PHOTO ITEMS NOT ON THE ESTIMATE (resolve every line):\n  none"),
    ("../step2/finish.py", ('f"FULL CHECK {p}: " + ("ran" if',), f"FULL CHECK {PLATE}: ran"),
]
SAID_WELL_APPLY = [
    ("tickall.mjs", ("{r:p+'|'+n+'|'+r+'|'+m", "console.log('ticked',r)"), f"{PLATE} tick ['ticked 2|0|0|0']"),
    ("../step2/apply_plan.py", ("print(p,'tick',[l for l in",), None),
    ("estfill.mjs", ("'PDC filled='+filled+' empty='+empty",), f"  est ['{PLATE} VERIFY PDC filled=2 empty=0 | PWEDIT=1']"),
    ("../step2/apply_plan.py", ("print('  est',est)",), None),
    ("fillempty.mjs", ("console.log('empty left',",), "  fillempty ['empty left 0']"),
    ("../step2/apply_plan.py", ("print('  fillempty',[l.strip()",), None),
]


@pytest.mark.parametrize("lines, clean", [
    (SAID_WELL_A, lambda out: mac_run._checks_a(PLATE, out) == ([], {})),
    (SAID_WELL_FINISH, lambda out: mac_run._checks_b_finish(PLATE, out) == []),
    (SAID_WELL_APPLY, lambda out: mac_run._apply_clean(PLATE, out, {"CP": ["1", "2"]})),
], ids=["phase_a", "final_checks", "apply_plan"])
def test_the_lines_that_say_a_step_went_through_are_the_ones_the_scripts_print(lines, clean):
    """Review 2026-12-23: only the texts of the stops and notes were compared with the scripts."""
    for script, pieces, _ in lines:
        source = _read(os.path.normpath(os.path.join("tools", "mrm-bot", script)))
        assert [x for x in pieces if x not in source] == [], script
    said = [x for *_, x in lines if x]
    assert clean("\n".join(said))
    for x in said:  # each of them counts: without it the step has not gone through
        assert not clean("\n".join(y for y in said if y is not x)), x


def test_the_photo_count_of_phase_b_is_the_line_the_script_prints(tmp_path):
    source = _read("tools/mrm-bot/chkorder.mjs")
    assert "console.log(PLATE,'photos',L.length,'plan',P.length,'mismatch',bad.length" in source
    assert f'print("{mac_run.PHOTO_START}"' in _read("tools/batch/phase_b.py")
    for text, off in ((f"{PLATE} photos 12 plan 12 mismatch 0 ", ""), (f"{PLATE} photos 11 plan 12 mismatch 0 ", "only 11 of 12 photos are in Merimen, check the photos before submitting"),
                      ("", "the photo list in Merimen could not be checked, check the photos before submitting")):
        run = mac_run.parse("B", PLATE, 0, text + "\n", str(tmp_path))
        assert mac_run._photos_off(run, text) == off


def test_the_step_headings_of_phase_a_are_the_ones_the_worker_reads():
    """The second run of Phase A names the steps by number (REDO=5,6,12,7): the numbers are the headings phase_a.py prints."""
    heads = set(re.findall(r"""step\(\s*f?["'](\d+) """, _read("tools/batch/phase_a.py"))) | set(re.findall(r"""["']== ?(\d+) """, _read("tools/batch/phase_a.py")))
    wanted = {n for steps in mac_run._REDO_A.values() for n in steps} | set(mac_run._STEPS_A)
    assert wanted <= heads, (wanted, heads)
