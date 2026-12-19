"""Estimate details (merimen_estimate.py): the playbook 08 rules, and the adapter against a local stand-in for dsp_details."""
import json

from autopilot_worker.merimen_estimate import MerimenEstimate, _paint_ok, cond, misc, plan_details
from test_merimen_create import LOGGED_IN, browser  # noqa: F401  (fixture)

CASE = {"org_id": "o1", "merimen_caseid": "22322999", "merimen_extid": "9800111"}


def test_conditions_follow_the_playbook_order():
    assert cond("Spare Wheel Retainer") == "Bent"  # user 2026-11-04, before the retainer rule
    assert cond("Rooflining") == "Broken" and cond("Roof Lining") == "Broken"
    assert cond("Bumper Front Side Retainer RH") == "Bracket cracked"
    assert cond("Fender Signal Lamp Front RH") == "Cracked"
    assert cond("Grille Front") == "Cut" and cond("Grille Front Badge") == "Broken"
    assert cond("Bumper Rear Sensor") == "Cut" and cond("Fender Liner Front LH") == "Damage"
    assert cond("Door Front Hinge LH") == "Bent" and cond("Bumper Clips") == "Necessary"
    assert cond("Tailgate Support Strut") == "Broken" and cond("Bumper Rear Cover") == "Broken"
    assert cond("Something Odd") == "Bent"


def test_misc_prices_and_paint_once():
    assert misc("Paintwork Materials") == "500.00" and misc("Paintwork material (Water-based)") is None
    assert misc("Windscreen sealant rear") == "120.00" and misc("Tail lamp sealant") == "15.00" and misc("Body sealant") == "30.00"
    assert misc("Car-O-Liner frame aligner bench") == "400.00" and misc("Radiator coolant") == "35.00" and misc("Towing") is None
    plan = plan_details([], [[1, "Paintwork Materials", True, "0.00"], [2, "Paintwork material (Solvent)", True, ""], [3, "Paintwork material (Water-based)", True, ""],
                             [4, "Underseal", True, "60.00"], [5, "Electrical", False, ""]])
    assert plan["MMI"] == {"2": "500.00", "5": "35.00"}  # generic row skipped next to Solvent (never 500 twice); read-only non-paint skipped
    assert _paint_ok([[1, "Paintwork Materials", False, "500.00"]]) and not _paint_ok([[1, "Paintwork Materials", False, "0.00"]])
    assert _paint_ok([[1, "Underseal", False, "60"]])  # no paint row: nothing to check


def test_only_empty_rows_get_a_condition_in_the_second_pass():
    rows = [[1, "Bumper Rear Cover", False, "Broken"], [2, "Tail Lamp LH", False, ""], [3, "Boot Lid", True, ""], [4, "", False, ""]]
    assert plan_details(rows, [], only_empty=True)["PDC"] == {"2": "Cracked"}
    assert plan_details(rows, [])["PDC"] == {"1": "Broken", "2": "Cracked"}


# The stand-in keeps what Save stored in localStorage, so a reload shows the saved values (as Merimen does).
DET = """<html><body><input name=PROWCNT value=%(n)d><input name=MROWCNT value=2><table id=t></table>
<table><tr><td>Paintwork Materials</td><td><input name=MMI1 readonly value="0.00"></td><td><img src="x" onclick="PWEdit(0,0)"><input type=button value=Edit onclick="PWEdit(0,0)"></td></tr>
<tr><td>Underseal</td><td><input name=MMI2 value=""></td></tr></table><div id=pwm_man0></div>
<div id=pop style="display:none"><select id=slePNTMAN><option value=1>Sikkens</option><option value=-1>Other</option></select>
<input id=sleMANCUSTOM style="display:none"><input type=checkbox id=slePNTCONSUM checked>
<input type=button value=Submit onclick="PWSubmitConfirm()"></div>
%(savebtn)s
<script>
const S = JSON.parse(localStorage.getItem('S') || '{}'); const names = %(names)s; const late = %(late)s;
function row(i, nm) { const tr = document.createElement('tr'); tr.innerHTML = '<td><input name=PPT' + i + '></td><td>' + nm + '</td><td><input name=PDC' + i + ' value="' + (S['PDC' + i] || '') + '"></td>'; document.getElementById('t').appendChild(tr); }
names.forEach((nm, j) => { if (j < names.length - late) row(j + 1, nm); });
setTimeout(() => names.forEach((nm, j) => { if (j >= names.length - late) row(j + 1, nm); }), 150);  // the render race
for (const k of ['MMI1', 'MMI2']) if (S[k] !== undefined) document.querySelector('[name=' + k + ']').value = S[k];
if (S.man) document.getElementById('pwm_man0').innerText = 'Paint Manufacturer: ' + S.man;
function PWEdit(a, b) { %(pw)s }
function PWSubmitConfirm() { if (!confirm('Unsaved values will be reset. Continue?')) return; window.man = document.getElementById('sleMANCUSTOM').value;
  window.consum = document.getElementById('slePNTCONSUM').checked; document.getElementById('pop').style.display = 'none';
  document.getElementById('pwm_man0').innerText = 'Paint Manufacturer: ' + window.man; %(ask)s }
function save() { %(skip)s const o = {}; document.querySelectorAll('[name^=PDC],[name^=MMI]').forEach(e => o[e.name] = e.value); if (window.man) o.man = window.man;
  else if (S.man) o.man = S.man; localStorage.setItem('S', JSON.stringify(o)); window.saves = (window.saves || 0) + 1; document.title = 'saved' + window.saves; }
</script></body></html>"""


SHOW = "document.getElementById('pop').style.display = '';"


SAVE_SPAN = '<span onclick="save()">Save</span>'


def site(browser, names, *, late=0, ask="", skip="", pw=SHOW, savebtn=SAVE_SPAN):  # noqa: F811
    ctx = browser.new_context()
    seen = {"urls": []}

    def route(r):
        url = r.request.url
        seen["urls"].append(url)
        if "fuseaction=dsp_details" in url:
            r.fulfill(content_type="text/html", body=DET % {"n": len(names), "names": json.dumps(names), "late": late, "ask": ask, "skip": skip, "pw": pw, "savebtn": savebtn})
        else:
            r.fulfill(content_type="text/html", body="<html><body>home</body></html>")

    ctx.route("https://www.merimen.com.my/**", route)
    base = ctx.new_page()
    base.goto(LOGGED_IN)
    return ctx, base, seen


def _stored(ctx):
    p = ctx.new_page()
    p.goto("https://www.merimen.com.my/claims/index.cfm?fusebox=x")
    s = p.evaluate("() => JSON.parse(localStorage.getItem('S') || '{}')")
    p.close()
    return s


def test_fill_sets_paint_conditions_and_misc_then_reads_back(browser):  # noqa: F811
    ctx, base, seen = site(browser, ["Bumper Rear Cover", "Tail Lamp LH", "Spare Wheel Retainer"], late=1)
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).fill(CASE)
    assert r.ok, r.line()
    assert r.parts == 3 and r.empty == 0 and r.paint == "Paint Manufacturer: anything"
    s = _stored(ctx)
    assert s["PDC1"] == "Broken" and s["PDC2"] == "Cracked" and s["PDC3"] == "Bent"  # the late row was waited for
    assert s["MMI1"] == "500.00" and s["MMI2"] == "60.00" and s["man"] == "anything"
    assert all("caseid=22322999&extid=9800111" in u for u in seen["urls"][1:] if "dsp_details" in u)
    assert "Estimate details set: conditions on 3 part rows, misc 2" in r.line()
    assert len(ctx.pages) == 1
    ctx.close()


def test_dry_run_reads_and_plans_without_typing(browser):  # noqa: F811
    ctx, base, _ = site(browser, ["Bumper Rear Cover", "Tail Lamp LH"])
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).read(CASE)
    assert r.ok and r.mode == "dry" and r.parts == 2 and r.empty == 2 and r.misc == {"Paintwork Materials": "500.00", "Underseal": "60.00"}
    assert r.line().startswith("Estimate details would set")
    assert _stored(ctx) == {}  # nothing saved
    ctx.close()


def test_a_question_box_is_never_answered(browser):  # noqa: F811
    ask = "const d = document.createElement('div'); d.className = 'modal'; d.innerHTML = 'Are you sure you want to delete these rows? <input type=button value=OK>'; document.body.appendChild(d);"
    ctx, base, _ = site(browser, ["Bumper Rear Cover"], ask=ask)
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).fill(CASE)
    assert not r.ok and r.code == "unexpected_dialog"
    ctx.close()


def test_a_save_that_did_not_stick_stops_for_a_person(browser):  # noqa: F811
    ctx, base, _ = site(browser, ["Bumper Rear Cover"], skip="return;")
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).fill(CASE)
    assert not r.ok and r.code == "empty_conditions" and "1 part rows still have no Damage Condition" in r.line()
    # NCH5773 2026-11-29: the stop line says what was typed, what Save was and what the box holds after the reload
    assert "typed row1=Broken -> input:text val=\"Broken\"" in r.line() and "saved via span save()" in r.line(), r.line()
    assert "after reload row1 'Bumper Rear Cover' input:text val=\"\"" in r.line() and "fa=dsp_details" in r.line() and len(r.line()) <= 395
    ctx.close()


def test_a_refused_save_says_what_the_page_showed(browser):  # noqa: F811
    # NCH5773 2026-11-29: the save stayed on the page and nothing stuck; the stop line carries the page's own message
    refuse = ("const m = document.createElement('div'); m.innerText = 'Please select a Paint Manufacturer before saving.'; "
              "document.body.appendChild(m); return;")
    ctx, base, _ = site(browser, ["Bumper Rear Cover"], skip=refuse)
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).fill(CASE)
    assert not r.ok and r.code == "empty_conditions"
    assert "said 'Please select a Paint Manufacturer before saving.'" in r.line(), r.line()
    assert len(r.line()) <= 395
    ctx.close()


def test_no_ids_or_no_login_opens_nothing(browser):  # noqa: F811
    ctx, base, seen = site(browser, ["Bumper Rear Cover"])
    assert MerimenEstimate(lambda: base).read({"org_id": "o1", "merimen_caseid": "22322999", "merimen_extid": ""}).code == "unreadable"
    assert MerimenEstimate(lambda: None).fill(CASE).code == "unreadable"
    assert len(seen["urls"]) == 1
    ctx.close()


def test_the_driver_saves_b_only_with_both_switches_and_never_claims_checks(monkeypatch):
    from autopilot_worker.__main__ import _CdpDriver
    from autopilot_worker.merimen_estimate import EstimateResult

    class Est:
        def __init__(self, r):
            self.r = r

        def fill(self, case, names=None):
            return self.r

        def read(self, case):
            return EstimateResult(ok=True, parts=2, misc={"Underseal": "60.00"})

    d = _CdpDriver("x")
    d.case = CASE
    for k, v in (("MERIMEN_WRITES", "on"), ("WORKER_SUBMIT", "on"), ("MERIMEN_DRYRUN", "off")):
        monkeypatch.setenv(k, v)
    from autopilot_worker import merimen_estimate as me

    monkeypatch.setattr(me, "read_total", lambda pf, case: 7123.4)
    d._estimate = lambda: Est(EstimateResult(ok=True, mode="live", parts=3, misc={"Underseal": "60.00"}))
    r = d.save("B", ())
    assert not r.ok and r.error == "step_not_ported" and "Estimate details set: conditions on 3 part rows" in r.line
    assert "All checks passed (total RM7,123.40). Ready to submit in Merimen by hand." in r.line and r.total_rm == "7123.40"  # never submitted
    monkeypatch.setattr(me, "read_total", lambda pf, case: 5200.0)
    r = d.save("B", ())
    assert r.fatal and r.error == "checks" and "total RM5,200.00 is below RM6,000" in r.line
    monkeypatch.setattr(me, "read_total", lambda pf, case: 9000.0)
    d._estimate = lambda: Est(EstimateResult(ok=True, mode="live", parts=3, review=["Bonnet Hinge qty 1 (2, single row)"]))
    r = d.save("B", ())
    assert r.fatal and r.error == "checks" and "Not submitted, 1 to fix: Bonnet Hinge qty 1" in r.line
    d._estimate = lambda: Est(EstimateResult(ok=False, mode="live", code="empty_conditions", empty=1))
    r = d.save("B", ())
    assert r.fatal and r.error == "estimate"
    d._estimate = lambda: Est(EstimateResult(ok=False, mode="live", code="unreadable"))
    assert not d.save("B", ()).fatal  # try again later
    monkeypatch.setenv("MERIMEN_DRYRUN", "on")
    called = []
    d._estimate = lambda: called.append(1)
    assert d.save("B", ()).error == "step_not_ported" and called == []  # dry run: never saves
    d._estimate = lambda: Est(None)
    assert d.dry_run("B", ()).line.startswith("Estimate details would set")


def test_read_back_review_lists_quantities_and_comments_for_the_person_who_submits():
    from autopilot_worker.merimen_estimate import review_rows

    rows = [[1, "Bumper Clips", False, "Necessary", "1", ""], [2, "Bumper Clips", False, "Necessary", "30", ""], [3, "Grille Clips", False, "Necessary", "9", ""],
            [4, "Bonnet Hinge", False, "Bent", "1", ""], [5, "Grille Badge", False, "Broken", "1", "proton"], [6, "Boot Lid Badge", False, "Broken", "1", "(SAGA)"],
            [7, "Door Front Hinge LH", False, "Bent", "2", ""], [8, "Bonnet Support Strut LH", False, "Broken", "1", "LH"],
            [9, "Door Front Hinge LH", False, "Bent", "2", "Upper LH & Lower LH"], [10, "Bumper Rear Bracket Side", False, "Bracket cracked", "2", ""]]
    got = review_rows(rows)
    assert got == ["Bumper Clips qty 1 (15 per bumper)", "Bonnet Hinge qty 1 (2, single row)", "Grille Badge: comment should be the badge name in capitals, e.g. (PROTON)",
                   "Door Front Hinge LH: comment Upper / Lower missing", "Bonnet Support Strut LH: has LH/RH, no comment needed",
                   "Bumper Rear Bracket Side: qty 2 needs the sides in the comment (Front LH & Front RH)"]


def test_the_total_is_read_from_the_claim_subfolder_page_only(browser):  # noqa: F811
    from autopilot_worker.merimen_estimate import read_total

    ctx = browser.new_context()
    urls = []

    def route(r):
        urls.append(r.request.url)
        body = "<html><body>Adj Rpt RM10,668.09 Est RM9,000.00</body></html>" if "dsp_clmheader" in r.request.url else "<html><body>home</body></html>"
        r.fulfill(content_type="text/html", body=body)

    ctx.route("https://www.merimen.com.my/**", route)
    base = ctx.new_page()
    base.goto(LOGGED_IN)
    assert read_total(lambda: base, CASE, timeout_scale=0.02) == 10668.09
    assert "fusebox=MTRroot&fuseaction=dsp_clmheader&caseid=22322999&" in urls[-1]
    assert read_total(lambda: None, CASE) is None and len(ctx.pages) == 1
    ctx.close()


def test_quantities_and_comments_the_rules_are_sure_of_are_fixed():
    from autopilot_worker.merimen_estimate import fixes_for, review_rows

    rows = [[1, "Bumper Clips", False, "Necessary", "1", ""], [2, "Grille Clips", False, "Necessary", "3", ""], [3, "Bonnet Hinge", False, "Bent", "1", ""],
            [4, "Grille Badge", False, "Broken", "1", ""], [5, "Door Front Hinge LH", False, "Bent", "2", ""], [6, "Bonnet Support Strut LH", False, "Broken", "1", "LH"],
            [7, "Bumper Front Bracket Side", False, "Bracket cracked", "2", ""], [8, "Tailgate Badge", False, "Broken", "1", ""], [9, "Boot Lid", True, "", "1", ""]]
    fx = fixes_for(rows, ["Grille Badge (proton)", "Front Bumper", "Tailgate Badge"])
    assert fx["qty"] == {"1": "15", "2": "9", "3": "2"}
    assert fx["cmt"] == {"4": "(PROTON)", "5": "Upper LH & Lower LH", "6": "", "7": "Front LH & Front RH"}  # no logo for the tailgate: left for review
    fixed = [[r[0], r[1], r[2], r[3], fx["qty"].get(str(r[0]), r[4]), fx["cmt"].get(str(r[0]), r[5])] for r in rows]
    assert review_rows(fixed) == ["Tailgate Badge: comment should be the badge name in capitals, e.g. (PROTON)"]


def test_the_fix_script_sets_qty_and_comments_by_row_number_on_the_page(browser):  # noqa: F811
    from autopilot_worker.merimen_estimate import _FIX

    p = browser.new_page()
    p.set_content("""<input name=PBT1 readonly value=1><input name=PBT2 value=1><input id=PCM2 value="LH">
<script>window.made = []; function AddCmmt(t, i) { const c = document.createElement('input'); c.id = 'PCM' + i; document.body.appendChild(c); made.push(t + i); return c; }</script>""")
    p.evaluate(_FIX, {"qty": {"1": "15"}, "cmt": {"1": "(PROTON)", "2": ""}})
    assert p.evaluate("() => [document.querySelector('[name=PBT1]').value, document.getElementById('PCM1').value, document.getElementById('PCM2').value, made]") == ["15", "(PROTON)", "", ["P1"]]
    p.close()


# NCH5773 2026-11-29: on the worker box the popup was not there 2 s after Edit ("noPopup"). Merimen builds it after PWEdit retrieves the paint data.
LATE_POPUP = ("const pop = document.getElementById('pop'); pop.remove(); window.edits = (window.edits || 0) + 1;"
              " setTimeout(() => { document.body.appendChild(pop); pop.style.display = ''; }, 400);")


def test_a_paint_popup_that_comes_late_is_waited_for(browser):  # noqa: F811
    ctx, base, _ = site(browser, ["Bumper Rear Cover"], pw=LATE_POPUP)
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).fill(CASE)
    assert r.ok, r.line()
    assert r.paint == "Paint Manufacturer: anything" and _stored(ctx)["man"] == "anything"
    ctx.close()


def test_an_edit_click_that_opens_nothing_calls_the_popup_once_more(browser):  # noqa: F811
    once = "const p = document.getElementById('pop'); if (!window.tried) { window.tried = p; p.remove(); return; } document.body.appendChild(window.tried); " + SHOW  # the first Edit (the button click) does nothing
    ctx, base, _ = site(browser, ["Bumper Rear Cover"], pw=once)
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).fill(CASE)
    assert r.ok, r.line()
    ctx.close()


def test_no_popup_at_all_fills_the_rest_and_asks_the_person_to_set_the_paint_maker(browser):  # noqa: F811
    pw = "document.getElementById('pop')?.remove(); alert('No paint data for this model');"
    ctx, base, _ = site(browser, ["Bumper Rear Cover"], pw=pw)
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).fill(CASE)
    assert r.ok, r.line()  # owner "never stop": conditions + misc still go in
    s = _stored(ctx)
    assert s["PDC1"] == "Broken" and s["MMI1"] == "500.00" and "man" not in s
    assert r.paint == "" and "paint popup did not open" in r.review[0] and "No paint data for this model" in r.review[0]
    assert "Check before submit" in r.line()
    ctx.close()


def test_a_question_from_the_edit_button_is_named_not_called_no_popup(browser):  # noqa: F811
    ctx, base, _ = site(browser, ["Bumper Rear Cover"], pw="const p = window.pp = window.pp || document.getElementById('pop'); p.remove(); if (!confirm('Copy paint data from the previous estimate?')) return; document.body.appendChild(p); " + SHOW)
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).fill(CASE)
    assert not r.ok and r.code == "unexpected_dialog"
    ctx.close()


# NCH5773 2026-11-29: on the worker box "Save" is a menu link (MAClk(event,this)) and a click at its position saved nothing.
COVERED = ('<a href="#" onclick="MAClk(event,this); return false;" style="position:relative">Save</a>'
           '<div style="position:fixed;inset:0;z-index:9;background:transparent"></div>'
           '<script>function MAClk(ev, el) { if (ev && ev.type === "click") save(); }</script>')


def test_a_save_link_under_a_cover_is_still_clicked_and_waited_for(browser):  # noqa: F811
    ctx, base, _ = site(browser, ["Bumper Rear Cover"], savebtn=COVERED)
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).fill(CASE)
    assert r.ok, r.line()
    assert _stored(ctx)["PDC1"] == "Broken"
    ctx.close()


def test_the_miscellaneous_tab_is_opened_before_the_paint_edit(browser):  # noqa: F811
    # playbook 08 (owner 2026-11-29): Miscellaneous tab -> Paintwork Materials row -> Edit. A popup that only opens on that tab.
    tab = SAVE_SPAN + '<a href="#" onclick="window.tab = \'misc\'; return false;">Miscellaneous</a>'
    pw = "const p = window.pp = window.pp || document.getElementById('pop'); if (window.tab !== 'misc') { p.remove(); return; } document.body.appendChild(p); " + SHOW
    ctx, base, _ = site(browser, ["Bumper Rear Cover"], pw=pw, savebtn=tab)
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).fill(CASE)
    assert r.ok, r.line()
    assert r.paint == "Paint Manufacturer: anything" and _stored(ctx)["man"] == "anything"
    ctx.close()


RATES_HTML = SAVE_SPAN + """<input name=PARTDISCPC value="" onblur="LSetRate(event)"><input name=SPCDISCPC value="">
<a href="#" onclick="window.tab = 'labour'; return false;">Labour</a>
<input name=LRPRATE value="" onblur="LSetRate(event)"><input name=LMTRATE value=""><input name=LPNRATE value=""><input name=LPARATE value="">
<script>function LSetRate(ev) { return ev.target.name; }  // Merimen's handler reads the event: a direct onblur() call throws (NCH5773)
for (const kv of JSON.parse(localStorage.getItem('R') || '[]')) { const [n, v] = kv.split('='); document.querySelector('[name=' + n + ']').value = v; }</script>"""
RATES_GATE = ("const pd = document.querySelector('[name=PARTDISCPC]'); if (!pd.value) { document.body.insertAdjacentHTML('beforeend', "
              "'<div>Std Parts Discount (%) must be specified.</div>'); return; } "
              "localStorage.setItem('R', JSON.stringify([...document.querySelectorAll('[name$=DISCPC],[name$=RATE]')].map(e => e.name + '=' + e.value)));")


def test_rates_are_set_first_so_merimen_keeps_the_save(browser):  # noqa: F811
    # NCH5773 2026-11-29: "Std Parts Discount (%) must be specified." refused every Save; playbook 05 rates go in first
    ctx, base, _ = site(browser, ["Bumper Rear Cover", "Tail Lamp LH"], savebtn=RATES_HTML, skip=RATES_GATE)
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).fill(CASE)
    assert r.ok, r.line()
    assert "PARTDISCPC=set" in r.rates and "LPARATE=set" in r.rates
    p = ctx.new_page()
    p.goto("https://www.merimen.com.my/claims/index.cfm?fusebox=x")
    saved = p.evaluate("() => JSON.parse(localStorage.getItem('R') || '[]')")
    p.close()
    assert saved == ["PARTDISCPC=10", "SPCDISCPC=0", "LRPRATE=30", "LMTRATE=30", "LPNRATE=30", "LPARATE=30"]
    assert _stored(ctx)["PDC1"] == "Broken"
    ctx.close()


def test_rates_already_set_are_left_alone(browser):  # noqa: F811
    html = RATES_HTML.replace('name=PARTDISCPC value=""', 'name=PARTDISCPC value="10.00"').replace('name=SPCDISCPC value=""', 'name=SPCDISCPC value="0.00"')
    for n in ("LRPRATE", "LMTRATE", "LPNRATE", "LPARATE"):
        html = html.replace(f'name={n} value=""', f'name={n} value="30.00"')
    ctx, base, _ = site(browser, ["Bumper Rear Cover"], savebtn=html)
    r = MerimenEstimate(lambda: base, timeout_scale=0.05).fill(CASE)
    assert r.ok, r.line() and r.rates == "ok"
    assert r.rates == "ok"
    ctx.close()


def test_review_r28_bracket_text_never_decides_the_condition():
    from autopilot_worker.merimen_estimate import cond
    assert cond("Rear Panel Upper Section LH [Below Rr. Lamp Assy]") == "Bent"
    assert cond("Bumper Rear Section RH [Below Rear Lamp]") == "Broken"
    assert cond("Quarter Panel Extension LH [Rear Lamp Housing]") == "Bent"
    assert cond("Tail Lamp LH [Outer]") == "Cracked"
