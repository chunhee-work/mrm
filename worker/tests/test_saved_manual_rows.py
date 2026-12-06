"""A SAVED manual row on dsp_details has no PDS<i> input: it is text in td PTDS<i> plus a part-number field [name=PPN<i>]
(2026-12-06 WYP5152 live test: a second run added the manual row again). addparts.mjs and the worker's _ADD must see it."""
import os
import re

from autopilot_worker.merimen_step2 import _ADD
from test_merimen_create import browser  # noqa: F401  (fixture)

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
PAGE = """<html><body><input name=PROWCNT id=PROWCNT value=3><table id=t>
<tr><td><input name=PPT1></td><td><input id=PDS1 value="Bumper Front Cover"></td></tr>
<tr><td><input name=PPT2></td><td id=PTDS2>Quarter Liner LH <span>(manual)</span></td><td><input name=PPN2 value=""></td></tr>
<tr><td><input name=PPT3></td><td id=PTDS3>Door Rear LH [catalogue]</td></tr></table>
<input id=PADDGP><input id=PADDDS><input id=PADDPT>
<script>var oest={PGrp:{'70':'Rear Panel','10':'Front Panel'}};var added=[];
function PCloneRow(){const c=document.getElementById('PROWCNT');c.value=+c.value+1;added.push(document.getElementById('PADDDS').value);}</script>
</body></html>"""


def _page(browser):  # noqa: F811
    p = browser.new_page()
    p.set_content(PAGE)
    return p


def test_worker_add_skips_a_saved_manual_row(browser):  # noqa: F811
    p = _page(browser)
    out = p.evaluate(_ADD, [["70", "Quarter Liner LH", "325.00", "1", ""], ["10", "Bumper Clips", "10.00", "15", ""],
                            ["70", "Door Rear LH", "1.00", "1", ""]])
    assert out[:2] == ["have", "ok"]
    assert out[2] == "ok"  # a catalogue row (no PPN) is not a manual row: the old behaviour stays
    assert p.evaluate("added") == ["Bumper Clips", "Door Rear LH"]
    p.close()


def test_addparts_reads_saved_manual_rows(browser):  # noqa: F811
    src = open(os.path.join(ROOT, "tools", "mrm-bot", "addparts.mjs")).read()
    fn = re.search(r"const existing=await page\.evaluate\((\(\)=>\{.*?return o;\})\);", src).group(1)
    p = _page(browser)
    assert p.evaluate(fn) == ["bumper front cover", "quarter liner lh"]
    p.close()
