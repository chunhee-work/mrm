"""Phase A steps 5-6 (plan #175): the pure narrative texts, and the page driver against a local stand-in for dsp_details + dsp_estmain."""
import json

import pytest

from autopilot_worker import narrative_spec as ns
from autopilot_worker.create_spec import SpecError
from autopilot_worker.merimen_narratives import MerimenNarratives
from test_merimen_create import LOGGED_IN, browser  # noqa: F401  (fixture)

CASE = {"at_fault": {"plate": "tdg 1378"}, "police": {"report_no": "trafikdungun/002889/26"}, "notes": ""}


def test_the_five_texts():
    inp = ns.inputs(CASE, "rear")
    n = ns.narratives(inp, ["Rear Bumper", "Tail Lamp LH", "Rear Panel LH"], "13.8", "40")
    assert sorted(n) == [500, 510, 520, 530, 540]
    assert n[500] == "The accident occurred due to the subject vehicle was said to have knocked by a third party m/car reg. no. TDG1378 on the rear left portion."
    assert "police report No: TRAFIKDUNGUN/002889/26 revealed" in n[510]
    assert n[520].endswith("a discount of 10% have been applied.") and n[530] == "This report is strictly on a Without Prejudice basis."
    assert n[540] == "In view that the age of the subject vehicle is 13.8 years, we have applied 40% betterment on all franchise parts recommended."
    tl = ns.narratives(ns.inputs({**CASE, "total_loss": "Yes ", "notes": "TP motosikal"}, "front"), [], "5", "15")
    assert 550 in tl and "TOTAL LOSS basis" in tl[550] and "third party m/cycle" in tl[500] and "on the front portion" in tl[500]
    assert ns.timeline_line("13.8", "40", n) == "Rates 10/0/30 set, betterment 13.8 yr(s) - 40%, narratives 500-540 filled"
    assert ns.timeline_line("5", "15", tl).endswith("500-550 filled")
    pol = ns.inputs({"at_fault": {}, "police": {"blamed_plate": "ABC 1", "client_report_no": "x/1 /2", "report_no": "y"}}, "side")
    assert (pol["plate"], pol["police"]) == ("ABC1", "Y")  # the same number as the report's Police Ref
    assert ns.inputs(CASE, "rear", police="TRAFIKDUNGUN/002889/26")["police"] == "TRAFIKDUNGUN/002889/26"
    assert ns.inputs({"at_fault": {"plate": "A1"}, "police": {"client_report_no": "k / 9"}}, "rear")["police"] == "K/9"


def test_missing_inputs_stop_before_any_write():
    for d, imp in (({"police": {"report_no": "x"}}, "rear"), ({"at_fault": {"plate": "A1"}, "police": {}}, "rear"), (CASE, "")):
        with pytest.raises(SpecError) as e:
            ns.inputs(d, imp)
        assert e.value.code == "narratives_missing_data"


def test_portion():
    assert ns.portion("rear", []) == "rear" and ns.portion("front", ["Bumper RH", "Fender RH", "Lamp LH"]) == "front right"
    assert ns.portion("side", ["Door LH"]) == "left side" and ns.portion("side", ["Door RH"]) == "right side"
    assert ns.portion("side", ["Door LH", "Door RH"]) == "side"  # a tie: no side word
    assert ns.portion("rear", ["Rear THROUGH bar", "Tail lamp lh"]) == "rear left"  # "rh" inside a word is no token; case does not matter
    assert ns.portion("", []) == "side"
    assert ns.portion("side", ["Front Bumper", "Head Lamp LH", "Fender LH"]) == "front left"  # a front corner the report calls Head to Side
    assert ns.portion("side", ["Front Door LH", "Rear Door LH", "Fender LH"]) == "left side"  # door names never pick front / rear
    assert ns.side_from_model([{"model_name": "Tail Lamp LH"}]) and not ns.side_from_model([{"model_name": "Tail Lamp LH", "final_name": "Tail Lamp"}])


def test_betterment_is_read_never_computed():
    P = ns.parse_betterment
    assert P("13.8 yr(s) - 40%") == ("13.8", "40") and P("14,5 yr - 40.0%") == ("14.5", "40") and P(" 20.5  yr(s)  –  40 % ") == ("20.5", "40")
    assert P("20.5 yrs - 40 %") == ("20.5", "40") and P("3 yr(s) − 10%") == ("3", "10") and P("0 yr(s) - 0%") == ("0", "0")
    assert P("") is None and P("N/A") is None and P("13.8 yrs") is None
    assert ns.betterment_text("13.8", "40") == "13.8 yr(s) - 40%"


def test_total_loss_only_on_a_clear_yes():
    for v in (True, 1, "yes", "Yes ", "y", "true", "1"):
        assert ns.is_total_loss(v)
    for v in (False, 0, "No", "", None, "n", "maybe"):
        assert not ns.is_total_loss(v)


def test_verify_normalises_and_checks_the_whole_range():
    want = {500: "A  b", 530: "x"}
    assert ns.verify_misses(want, [500, 530], {500: "A&nbsp;b".replace("&nbsp;", " "), 530: "x\r\n"}, {530: "without prejudice"}) == []
    assert ns.verify_misses(want, [500, 530, 560], {500: "A b", 530: "x"}, {530: "WITHOUT PREJUDICE"}) == [560]
    assert ns.verify_misses(want, [500, 530], {500: "A &amp; b", 530: "x"}, {530: "MARKET VALUE"}) == [500, 530]
    assert ns.verify_misses(want, [500, 530, 600], {500: "A b", 530: "x"}, {530: "WITHOUT PREJUDICE"}) == []  # outside 500-580: never ours


DETAILS = """<html><body><span onclick="show('p')">Parts</span> <span onclick="show('l')">Labour</span>
<div id=p>Std Betterment [%(bt)s]<input name=PARTDISCPC value="%(PARTDISCPC)s"><input name=SPCDISCPC value="%(SPCDISCPC)s"></div>
<div id=l style="display:none"><input name=LRPRATE value="%(LRPRATE)s"><input name=LMTRATE value="%(LMTRATE)s"><input name=LPNRATE value="%(LPNRATE)s"><input name=LPARATE value="%(LPARATE)s"></div>
<button onclick="save()">Save</button><div id=ok style="display:none"><input type=button value=OK onclick="this.parentElement.style.display='none'"></div>
<script>function show(t){document.getElementById('p').style.display=t=='p'?'':'none';document.getElementById('l').style.display=t=='l'?'':'none';}
if (%(start_labour)s) show('l');
function save(){var o={};document.querySelectorAll('input[name]').forEach(e=>o[e.name]=e.value);
 fetch('/save_rates',{method:'POST',body:JSON.stringify(o)}).then(()=>{document.getElementById('ok').style.display='';});}</script></body></html>"""

ESTMAIN = """<html><body><a onclick="mseClick(this,1)">Narratives</a><div id=n style="display:none">%(rows)s</div>
<script>function mseClick(){document.getElementById('n').style.display='';}
function NarrCheck(){}
function SaveReport(){var o={};document.querySelectorAll('input[name=cbxNarr]').forEach(c=>o['t'+c.value]=c.checked);
 document.querySelectorAll('[name^=mlePara],[name^=AWTitle]').forEach(e=>o[e.name]=e.value);
 fetch('/save_narr',{method:'POST',body:JSON.stringify(o)});}</script></body></html>"""


def site(browser, *, bt="13.8 yr(s) - 40%", resets=False, start_labour=False, drop=0, ticked=(530, 560), template=True):  # noqa: F811
    ctx = browser.new_context()
    st = {"rates": {k: "0.00" for k in ns.RATE_FIELDS}, "opened": [], "saves": 0, "narr_saves": 0, "drop": drop,
          "narr": {s: {"t": s in ticked, "mlePara": ("The accident occurred due to ..." if s == 500 else "police report No: xxxxxxxxx") if template else "",
                       "AWTitle": "MARKET VALUE" if s == 530 else f"T{s}"} for s in ns.MANAGED}}

    def route(r):
        url = r.request.url
        if r.request.method == "POST" and url.endswith("/save_rates"):
            st["saves"] += 1
            if not resets:
                st["rates"].update({k: v for k, v in json.loads(r.request.post_data).items() if k in st["rates"]})
            return r.fulfill(body="ok")
        if r.request.method == "POST" and url.endswith("/save_narr"):
            st["narr_saves"] += 1
            o = json.loads(r.request.post_data)
            for s in ns.MANAGED:
                if st["drop"] and s == 540:
                    continue
                st["narr"][s] = {"t": o.get(f"t{s}", False), "mlePara": o.get(f"mlePara{s}", ""), "AWTitle": o.get(f"AWTitle{s}", "")}
            st["drop"] = max(0, st["drop"] - 1)
            return r.fulfill(body="ok")
        if "fuseaction=dsp_details" in url:
            st["opened"].append("details:" + str("caseid=22322999&extid=9800111" in url))
            return r.fulfill(content_type="text/html", body=DETAILS % {**st["rates"], "bt": bt, "start_labour": "true" if start_labour else "false"})
        if "fuseaction=dsp_estmain" in url:
            st["opened"].append("estmain:" + str("caseid=22322999&extid=9800111" in url))
            rows = "".join(f'<input type=checkbox name=cbxNarr value="{s}" onclick="NarrCheck()"{" checked" if v["t"] else ""}>'
                           f'<input name=AWTitle{s} value="{v["AWTitle"]}"><textarea name=mlePara{s}>{v["mlePara"]}</textarea>'
                           for s, v in st["narr"].items())
            return r.fulfill(content_type="text/html", body=ESTMAIN % {"rows": rows})
        return r.fulfill(content_type="text/html", body="<html><body>home</body></html>")

    ctx.route("https://www.merimen.com.my/**", route)
    base = ctx.new_page()
    base.goto(LOGGED_IN)
    return ctx, base, st


def make(age, pct):
    return ns.narratives(ns.inputs(CASE, "rear"), ["Rear Bumper", "Tail Lamp LH"], age, pct)


def run(base, **kw):
    return MerimenNarratives(base, timeout_scale=0.05).run("22322999", "9800111", make)


def test_rates_betterment_and_narratives_are_written_and_verified(browser):  # noqa: F811
    ctx, base, st = site(browser)
    res = run(base)
    assert res.code == "" and res.misses == [] and (res.age, res.pct) == ("13.8", "40")
    assert st["rates"] == {"PARTDISCPC": "10", "SPCDISCPC": "0", "LRPRATE": "30", "LMTRATE": "30", "LPNRATE": "30", "LPARATE": "30"}
    n = st["narr"]
    assert sorted(s for s, v in n.items() if v["t"]) == [500, 510, 520, 530, 540]  # 560 unticked, the template 500/510 overwritten
    assert n[530]["AWTitle"] == "WITHOUT PREJUDICE" and n[540]["mlePara"].startswith("In view that the age of the subject vehicle is 13.8 years")
    assert "rear left portion" in n[500]["mlePara"] and all(o.endswith("True") for o in st["opened"])  # only this case's pages
    assert res.line() == "Rates 10/0/30 set, betterment 13.8 yr(s) - 40%, narratives 500-540 filled"
    ctx.close()


def test_a_reload_that_opens_on_labour_still_reads_back(browser):  # noqa: F811
    ctx, base, _st = site(browser, start_labour=True)
    assert run(base).code == ""
    ctx.close()


def test_a_labour_tab_that_never_shows_is_tried_again(browser):  # noqa: F811
    ctx, base, st = site(browser)
    base.context.add_init_script("document.addEventListener('DOMContentLoaded', () => { var l = document.getElementById('l'); if (l) l.remove(); })")
    res = run(base)
    assert res.code == "rates_page_missing" and res.transient and st["narr_saves"] == 0
    ctx.close()


def test_rates_that_do_not_stick_stop_and_no_narrative_is_written(browser):  # noqa: F811
    ctx, base, st = site(browser, resets=True)
    res = run(base)
    assert res.code == "rates_not_saved" and not res.transient and st["narr_saves"] == 0
    ctx.close()


@pytest.mark.parametrize("bt,code", [("", "betterment_unread"), ("   ", "betterment_unread"), ("N/A", "betterment_unparsed")])
def test_without_a_read_betterment_no_narrative_is_written(browser, bt, code):  # noqa: F811
    ctx, base, st = site(browser, bt=bt)
    res = run(base)
    assert res.code == code and st["narr_saves"] == 0 and res.transient is (code == "betterment_unread")
    ctx.close()


def test_a_dropped_slot_is_written_once_more(browser):  # noqa: F811
    ctx, base, st = site(browser, drop=1)
    res = run(base)
    assert res.code == "" and res.misses == [] and st["narr_saves"] == 2
    ctx.close()


def test_two_misses_are_said_and_the_step_ends(browser):  # noqa: F811
    ctx, base, st = site(browser, drop=5)
    res = run(base)
    assert res.code == "" and res.misses == [540] and st["narr_saves"] == 2
    assert res.line().endswith("Narratives did not save as written (slots 540): check them by hand")
    ctx.close()


def test_a_case_without_ids_opens_nothing(browser):  # noqa: F811
    ctx, base, st = site(browser)
    assert MerimenNarratives(base, timeout_scale=0.05).run("../x", "1", make).code == "no_case" and st["opened"] == []
    ctx.close()


def test_a_driver_error_keeps_only_the_class_name():
    class Boom:
        url = "https://www.merimen.com.my/claims/index.cfm?CFID=1&CFTOKEN=2&USID=secret123&RID=4"

        class context:
            @staticmethod
            def new_page():
                raise TimeoutError("Timeout 30000ms exceeded navigating to " + Boom.url)

    res = MerimenNarratives(Boom()).run("22322999", "9800111", make)
    assert res.code == "rates_error: TimeoutError" and "secret" not in res.line() and res.transient


def _driver(monkeypatch, *, fresh=True, done=False, busy=False, run_code="", case=None):
    from autopilot_worker import merimen_narratives as mn
    from autopilot_worker.__main__ import _CdpDriver
    from autopilot_worker.merimen_docs import DocReport
    from autopilot_worker.pipeline import DriveResult

    for k, v in (("MERIMEN_WRITES", "on"), ("WORKER_SUBMIT", "on")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("MERIMEN_DRYRUN", raising=False)
    calls = {"run": 0, "docs": 0, "done": 0}

    class Fake:
        def __init__(self, page):
            pass

        def run(self, cid, ext, mk):
            calls["run"] += 1
            r = mn.NarrResult(code=run_code, age="13.8", pct="40", slots=sorted(mk("13.8", "40")))
            return r

    monkeypatch.setattr(mn, "MerimenNarratives", Fake)
    d = _CdpDriver("x.mjs")
    d._create = lambda live: DriveResult(ok=True, case_id="22322999", ext_id="9800111", partial=True)
    d._report = lambda live, cid, ext: (setattr(d, "_report_d", {"impact": "rear"}) or True, False, "Adjuster Report saved")
    d.case = case or {"id": "c1", "org_id": "o1", "case_data": CASE, "desk": []}
    d.page_for = lambda org, strict=False: object()
    d.narr_state = lambda: (fresh, done)
    d.narr_done = lambda: calls.__setitem__("done", calls["done"] + 1)
    d.case_busy = lambda: busy
    d._docs = lambda *a: calls.__setitem__("docs", calls["docs"] + 1) or DocReport(ok=True, planned=0)
    return d, calls


def test_pipeline_report_then_narratives_then_documents(monkeypatch):
    d, calls = _driver(monkeypatch)
    r = d.save("A", ())
    assert r.ok and calls == {"run": 1, "docs": 1, "done": 1} and "betterment 13.8 yr(s) - 40%, narratives 500-540 filled" in r.line


def test_a_case_from_before_is_never_written(monkeypatch):
    d, calls = _driver(monkeypatch, fresh=False)
    r = d.save("A", ())
    assert r.ok and calls["run"] == 0 and calls["docs"] == 1 and "fill them by hand" in r.line
    d, calls = _driver(monkeypatch, done=True)  # done once: a person's later edits are never overwritten
    assert d.save("A", ()).ok and calls["run"] == 0 and calls["docs"] == 1


def test_stops_keep_the_documents_waiting(monkeypatch):
    d, calls = _driver(monkeypatch, run_code="betterment_unread")
    r = d.save("A", ())
    assert not r.ok and not r.fatal and r.error == "narratives" and r.case_id == "22322999" and calls["docs"] == 0 and calls["done"] == 0
    d, calls = _driver(monkeypatch, run_code="rates_not_saved")
    assert d.save("A", ()).fatal and calls["docs"] == 0
    d, calls = _driver(monkeypatch, busy=True)
    r = d.save("A", ())
    assert not r.ok and not r.fatal and calls["run"] == 0
    d, calls = _driver(monkeypatch, case={"id": "c1", "org_id": "o1", "case_data": {"police": {}}, "desk": []})
    r = d.save("A", ())
    assert r.fatal and "narratives_missing_data" in r.line and calls["run"] == 0 and calls["docs"] == 0  # no write at all


def test_the_case_number_and_the_fresh_mark_are_one_statement():
    from autopilot_worker.store import PgRepo
    from test_store_sql import Rec

    rec = Rec()
    PgRepo("", db=rec).record_merimen_id("c1", "123", "456")
    assert len(rec.calls) == 1 and "narratives_fresh" in rec.calls[0][0] and "RETURNING id" in rec.calls[0][0]
    rec = Rec({"execute": [("narratives_fresh",)]})
    assert PgRepo("", db=rec).narratives_state("c1") == (True, False)


def test_the_case_page_hides_the_machine_rows():
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[2] / "web" / "src" / "app"
    for f in ("cases/[id]/page.tsx", "api/cases/[id]/brief/route.ts"):
        src = (root / f).read_text()
        assert "NOT IN ('workshop_place', 'narratives_fresh', 'narratives_done')" in src
