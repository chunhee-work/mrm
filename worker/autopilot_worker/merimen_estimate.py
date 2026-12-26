"""Phase B estimate details in Merimen (playbook 08, step 10): the paint popup, a Damage Condition on every part row and our own misc
prices. Ported from the owner's tools/mrm-bot/estfill.mjs (cond(), misc(), the save and the read-back), pwset.mjs (paintStep) and
fillempty.mjs (a condition on rows still empty after the save).

Same rules as the other Merimen steps: only this case's dsp_details address (case id + ext id stored by Phase A), session marks never
logged, a question box is never answered. A dry run only reads the page and says what it would set. Saving is idempotent (the same
values are set again), so running Phase B again is safe.

Not here yet: manual rows with reference prices, row comments (badge / hinge / side), quantities, and the RM6,000 lift (playbook 08):
the case stops before the checks so a person does those."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .merimen_create import CLAIMS, redact, session_query

# --- cond(): lower-case, FIRST match wins (playbook 08 "Damage Condition"). The spare wheel retainer rule comes before the retainer rules.
_COND = [
    (r"spare wheel retainer", "Bent"),  # user 2026-11-04
    (r"roof ?lining", "Broken"),  # user 2026-10-24
    (r"front pillar inner", "Broken"),  # user 2026-12-20 JMS1491
    (r"bumper.*retainer", "Bracket cracked"),
    (r"bracket", "Bracket cracked"),
    (r"weather sheeting|wheel hub|wheel bearing", "Necessary"),
    (r"weatherstrip|weather strip", "Cut"),
    (r"bumper.*sensor|sensor.*bumper", "Cut"),
    (r"glove (?:compartment|box)(?!.*(?:lock|striker))", "Broken"),  # 2026-12-26 BPL9459: plastic box, cracked back side
    (r"mirror", "Broken"),
    (r"support strut|\bstrut\b", "Broken"),
    (r"windscreen|windshield", "Broken"),
    (r"centre guide|center guide", "Broken"),
    (r"spare wheel well|wheel well", "Broken"),
    (r"lock|striker|hinge", "Bent"),
    (r"lamp panel", "Bent"),
    (r"reinforcement", "Bent"),
    (r"liner", "Damage"),
    (r"reflector|fog lamp|lamp assembly|head ?lamp|signal lamp|tail ?lamp|\blamp\b", "Cracked"),
    (r"glass|window", "Cracked"),
    (r"sensor", "Necessary"),
    (r"clip|retainer|\bguide\b|nozzle|grommet|washer", "Necessary"),
    (r"^(grille front|front grille)$", "Cut"),  # user correction FB438: Grille Front = Cut, not Broken
    (r"trim|finisher|garnish|moulding|spoiler|skirt|extractor vent|\bvent\b|badge|emblem|grille|\bmask\b|valance|\bcover\b|cladding|\bflap\b|deflector", "Broken"),
    (r"rim|tyre|wheel", "Bent"),
    (r"absorber|control arm|tie rod|crossmember|drive ?shaft|stabilizer|\blink\b|knuckle", "Bent"),
    (r"panel|tailgate|boot ?lid|bonnet|fender|quarter|\bdoor\b|floor|wheelhouse|member|pillar|roof|firewall|apron|\bdeck\b|body side|support", "Bent"),
    (r"bumper", "Broken"),
]
CONDITIONS = ("Bent", "Broken", "Cracked", "Cut", "Damage", "Necessary", "Bracket cracked")


def cond(name: str) -> str:
    n = re.sub(r"\s*\[.*$", "", (name or "").lower()).strip()  # review r28: the [bracket] only says where the part sits (DBB1830)
    for rx, v in _COND:
        if re.search(rx, n):
            return v
    return "Bent"


# --- misc(): FIRST match wins, only rows Merimen lists; None = leave the row as it is (playbook 08 "Misc prices")
_MISC = [
    (r"paintwork material.*water|water.*paintwork", None),
    (r"paintwork material.*solvent", "500.00"),  # user 2026-10-10
    (r"paintwork", "500.00"),  # the generic Paintwork Materials row after the popup: 500 (user 2026-10-11)
    (r"car-o-liner|frame aligner|aligner bench|frame bench", "400.00"),
    (r"electrical", "35.00"),
    (r"underseal", "60.00"),
    (r"road test", "30.00"),
    (r"road wheel align|alignment", "45.00"),
    (r"balancing", "35.00"),
    (r"number plate", "25.00"),
    (r"windscreen sealant|glass sealant", "120.00"),  # user 2026-10-23
    (r"floor ?board sealant", "60.00"),
    (r"tail ?lamp sealant", "15.00"),
    (r"sealant", "30.00"),
    (r"other items", "35.00"),
    (r"\btyres?\b", "350.00"),  # owner 2026-11-29: a damaged tyre is a misc line (Tyre LH, rear)
    (r"air.?cond|r134", "150.00"),
    (r"fogging", "45.00"),
    (r"radiator coolant|coolant", "35.00"),  # user 2026-10-10
]


def misc(name: str) -> str | None:
    n = (name or "").lower()
    for rx, v in _MISC:
        if re.search(rx, n):
            return v
    return None


def plan_details(parts: list, miscs: list, *, only_empty: bool = False) -> dict:
    """parts: [i, name, readOnly, value]; miscs: [k, name, readOnly, value]. Returns {"PDC": {i: cond}, "MMI": {k: price}}.
    A Paintwork row is set even when Merimen makes it read-only (the popup leaves it so); the generic one is skipped when a Solvent row
    exists (never 500 twice)."""
    pdc = {}
    for i, name, ro, val, *_ in parts:
        if ro or not (name or "").strip() or (only_empty and (val or "").strip()):
            continue
        pdc[str(i)] = cond(name)
    solvent = any(re.search(r"paintwork material.*solvent", (m[1] or "").lower()) for m in miscs)
    mmi = {}
    for k, name, ro, _val in miscs:
        low = (name or "").lower()
        pw = "paintwork" in low
        if ro and not pw:
            continue
        if pw and solvent and not re.search(r"solvent|water", low):
            continue
        p = misc(name)
        if p is not None:
            mmi[str(k)] = p
    return {"PDC": pdc, "MMI": mmi}


_NAME = """el => { const tr = el && el.closest('tr'); if (!tr) return ''; for (const td of tr.querySelectorAll('td')) { const t = (td.innerText || '').trim();
  if (t && !/^[<>=*]$/.test(t)) return t.replace(/\\s+/g, ' ').slice(0, 120); } return ''; }"""
_READ = "() => { const rowName = " + _NAME + """; const v = s => document.querySelector(s);
  const pn = +((v('[name=PROWCNT]') || {}).value || 0), mn = +((v('[name=MROWCNT]') || {}).value || 0), parts = [], miscs = [];
  for (let i = 1; i <= pn; i++) { const e = v('[name=PDC' + i + ']'); if (!e) continue; const ppt = v('[name=PPT' + i + ']');
    let nm = rowName(ppt || e); if (!nm) { const d = document.getElementById('PDS' + i) || document.getElementById('PTDS' + i); nm = d ? (d.tagName === 'INPUT' ? d.value : d.textContent).replace(/\\s+/g, ' ').trim() : ''; }
    const q = v('[name=PBT' + i + ']'), c = document.getElementById('PCM' + i);
    parts.push([i, nm, !!e.readOnly, e.value || '', q ? (q.value || '1') : '1', c ? (c.value || '').trim() : '']); }
  for (let k = 1; k <= mn; k++) { const m = v('[name=MMI' + k + ']'); if (!m) continue; miscs.push([k, rowName(m), !!m.readOnly, m.value || '']); }
  return {pn, mn, pdc: document.querySelectorAll('[name^=PDC]').length, parts, miscs, man: (document.getElementById('pwm_man0') || {}).innerText || '',
          pw: typeof PWEdit === 'function'}; }"""
_SET = """(P) => { const fire = e => { e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); };
  let a = 0, b = 0; for (const [i, c] of Object.entries(P.PDC)) { const e = document.querySelector('[name=PDC' + i + ']'); if (e && !e.readOnly) { e.value = c; fire(e); a++; } }
  for (const [k, p] of Object.entries(P.MMI)) { const m = document.querySelector('[name=MMI' + k + ']'); if (m) { m.readOnly = false; m.value = p; fire(m); b++; } }
  return [a, b]; }"""
_EDIT = """() => { const b = [...document.querySelectorAll('input,button,a,img,td,span')].find(e => /PWEdit\\(\\s*0\\s*,\\s*0\\s*\\)/.test(e.getAttribute('onclick') || '') || /PWEdit\\(\\s*0\\s*,\\s*0\\s*\\)/.test(e.getAttribute('href') || ''));
  if (b) { b.click(); return 'button'; } if (typeof PWEdit === 'function') { PWEdit(0, 0); return 'call'; } return ''; }"""
# the Miscellaneous tab of dsp_details (Parts / Labour / Miscellaneous): the Paintwork Materials Edit lives there
_MISC_TAB = r"""() => { const t = [...document.querySelectorAll('a,td,span,div,li,input[type=button]')]
  .filter(e => /^miscellaneous$/i.test((e.innerText || e.value || '').replace(/\s+/g, ' ').trim()) && (e.onclick || e.getAttribute('href') || e.tagName === 'A'));
  if (!t.length) return ''; t[0].click(); return (t[0].tagName || '').toLowerCase(); }"""
_POPUP = """() => { const m = document.getElementById('slePNTMAN'); if (!m) return 'noPopup'; m.value = '-1'; m.dispatchEvent(new Event('change', {bubbles: true}));
  const c = document.getElementById('sleMANCUSTOM'); if (!c) return 'noCustom'; c.style.display = ''; c.value = 'anything';
  c.dispatchEvent(new Event('change', {bubbles: true})); c.dispatchEvent(new Event('blur', {bubbles: true}));
  const k = document.getElementById('slePNTCONSUM'); if (k && k.checked) k.click();
  const s = [...document.querySelectorAll('input[type=button],button')].find(e => (e.value || e.innerText || '').trim() === 'Submit' && /PWSubmitConfirm/.test(e.getAttribute('onclick') || ''));
  if (!s) return 'noSubmit'; s.click(); return 'submitted'; }"""
_OK = """() => { const t = [...document.querySelectorAll('input,button')].find(e => /^(OK|Ok)$/.test((e.value || e.innerText || '').trim()) && e.offsetParent !== null);
  if (!t) return ''; const box = t.closest('[role=dialog],[class*=modal],[class*=dialog],[class*=popup]') || t.parentElement; const tx = (box.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 140);
  if (/are you sure|delete|overwrite|duplicate|remove/i.test(tx)) return 'STOP:' + tx; t.click(); return 'OK'; }"""
_FIX = """(F) => { const fire = e => { e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); };
  for (const [i, q] of Object.entries(F.qty)) { const e = document.querySelector('[name=PBT' + i + ']'); if (e) { e.readOnly = false; e.value = q; fire(e); if (e.onchange) e.onchange(); } }
  for (const [i, t] of Object.entries(F.cmt)) { let c = document.getElementById('PCM' + i); if (!c && typeof AddCmmt === 'function') c = AddCmmt('P', String(i));
    if (c) { c.value = t; if (typeof FormStoreUpdate === 'function') FormStoreUpdate(c); if (c.onblur) c.onblur(); fire(c); } }
  return 1; }"""
_WHAT = """e => { const t = (e.tagName || '').toLowerCase(), o = (e.getAttribute('onclick') || e.getAttribute('href') || '').replace(/\\s+/g, ' ').slice(0, 40);
  return t + (e.offsetParent === null ? ' hidden' : '') + (o ? ' ' + o : ''); }"""
# the first empty condition box: what kind of box it is and what it holds, so a value that never sticks can be explained
_BOX = """(i) => { const e = document.querySelector('[name=PDC' + i + ']'); if (!e) return 'none'; const t = e.tagName.toLowerCase();
  const o = t === 'select' ? ' opts=' + [...e.options].slice(0, 6).map(x => x.value + '/' + x.text.trim()).join('|') : '';
  return t + (e.type ? ':' + e.type : '') + (e.readOnly ? ' ro' : '') + (e.disabled ? ' dis' : '') + ' val=' + JSON.stringify(e.value || '').slice(0, 20) +
    (e.getAttribute('list') ? ' list' : '') + (e.onchange || e.getAttribute('onchange') ? ' onchange' : '') + o; }"""
# playbook 05 (disclabourpar.mjs): Part Discount 10 / Special Discount 0 on the Parts tab, the four Labour rates 30 on the Labour tab.
# NCH5773 2026-11-29: the Save said "Std Parts Discount (%) must be specified." and kept nothing; the rewritten worker never set the rates.
RATES = {"PARTDISCPC": "10", "SPCDISCPC": "0", "LRPRATE": "30", "LMTRATE": "30", "LPNRATE": "30", "LPARATE": "30"}
_LABOUR_TAB = r"""() => { const t = [...document.querySelectorAll('a,td,span,div,li,input[type=button]')]
  .filter(e => /^labour$/i.test((e.innerText || e.value || '').replace(/\s+/g, ' ').trim()) && (e.onclick || e.getAttribute('href') || e.tagName === 'A'));
  if (!t.length) return ''; t[0].click(); return (t[0].tagName || '').toLowerCase(); }"""
_NOIMG = "() => document.querySelectorAll('img').forEach(im => im.style.pointerEvents = 'none')"
# the paint popup's own messages ("Unsaved values will be reset...", "Retrieval completed!") are the only questions it may accept
_PAINT_OK = re.compile(r"unsaved values will be reset|retrieval completed", re.I)


class EstimateError(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass
class EstimateResult:
    ok: bool
    code: str = ""
    mode: str = "dry"  # dry: read and planned only; live: set and saved
    parts: int = 0
    empty: int = 0  # part rows still without a Damage Condition after the save (live) / before (dry)
    misc: dict = field(default_factory=dict)  # misc row name -> price set (or planned)
    paint: str = ""  # the Paint Manufacturer line after the popup
    rates: str = ""  # playbook 05 discounts + labour rates: "ok" when already set, else what was set / missing
    notes: list = field(default_factory=list)
    fixed: int = 0  # quantities / comments set by the playbook 08 rules
    review: list = field(default_factory=list)  # read-only findings for the person who submits (quantities, comments: playbook 08)

    def line(self) -> str:
        if not self.ok:
            why = {"unreadable": "the estimate page could not be read", "empty_conditions": f"{self.empty} part rows still have no Damage Condition",
                   "paint_not_set": "the Paintwork Materials price is not 500.00", "unexpected_dialog": "Merimen asked a question the worker never answers",
                   "no_save_button": "the Save button was not found", "paint_popup": f"the paint popup did not finish ({self.paint or 'no popup'})",
                   "no_rows": "the estimate has no part rows yet"}.get(self.code, self.code)
            extra = f" [{self.notes[-1]}]" if self.code == "empty_conditions" and self.notes else ""
            return (f"Estimate details stopped: {why}." + extra)[:395]
        verb = "set" if self.mode == "live" else "would set"
        m = ", ".join(f"{k} {v}" for k, v in list(self.misc.items())[:6])
        out = f"Estimate details {verb}: conditions on {self.parts} part rows, misc {len(self.misc)}" + (f" ({m})" if m else "") + (
            f", paint '{self.paint}'" if self.paint else "") + (f", {self.fixed} quantities/comments fixed" if self.fixed else "") + "."
        if self.mode == "live":
            out += (f" Check before submit ({len(self.review)}): " + "; ".join(self.review[:5]) + ("; ..." if len(self.review) > 5 else "") + "."
                    if self.review else " Read-back check: nothing to fix.")
        return out


class MerimenEstimate:
    """`page_for()` returns the logged-in Merimen tab (or None). Every call opens its own tab on this case's dsp_details and closes it."""

    def __init__(self, page_for, *, timeout_scale: float = 1.0):
        self.page_for = page_for
        self.scale = timeout_scale
        self.unexpected: list[str] = []
        self.alerts: list[str] = []
        self.saves: list[str] = []  # what each Save click hit (diagnosis)
        self.typed = ""  # what the first condition box held right after it was typed (diagnosis)
        self.tab = ""  # the Miscellaneous tab click before the paint Edit (diagnosis)

    def _ms(self, ms):
        return max(0, int(ms * self.scale))

    def _dialog(self, d):
        msg = d.message or ""
        if d.type in ("alert", "beforeunload") or _PAINT_OK.search(msg):
            if d.type == "alert" and not _PAINT_OK.search(msg):
                self.alerts.append(redact(msg[:120]))  # kept for the paint-popup diagnosis (NCH5773: no popup, reason unknown)
            d.accept()
            return
        self.unexpected.append(redact(msg[:120]))
        d.dismiss()

    def _open(self, case: dict):
        base = self.page_for()
        q = session_query(base.url) if base is not None else None
        cid, ext = str(case.get("merimen_caseid") or ""), str(case.get("merimen_extid") or "")
        if not q or not re.fullmatch(r"\d{4,12}", cid) or not re.fullmatch(r"\d{4,12}", ext):
            return None
        page = base.context.new_page()
        page.on("dialog", self._dialog)
        page.goto(f"{CLAIMS}?fusebox=MTRestinterface&fuseaction=dsp_details&caseid={cid}&extid={ext}&tpins=0&{q}", wait_until="domcontentloaded")
        page.wait_for_timeout(self._ms(4000))
        if page.locator("input[type=password]").count() > 0:
            from . import login_seen

            login_seen.mark_if_shown(page)
            page.close()
            return None
        return page

    def _reload(self, page):
        page.goto(page.url, wait_until="domcontentloaded")
        page.wait_for_timeout(self._ms(3500))

    def _settled(self, page, tries: int = 6) -> dict:
        """Render race (CDR332 filled 30 of 65): every PDC box must be on the page, and the count must hold over ~2 s."""
        last = None
        for _ in range(tries):
            r = page.evaluate(_READ)
            if r["pdc"] >= r["pn"] and last is not None and last["pdc"] == r["pdc"] and len(last["parts"]) == len(r["parts"]):
                return r
            last = r
            page.wait_for_timeout(self._ms(2000))
        raise EstimateError("unreadable")

    def _oks(self, page, rounds=3):
        for _ in range(rounds):
            r = page.evaluate(_OK) or ""
            if not r:
                return
            if r.startswith("STOP:"):
                self.unexpected.append(redact(r[5:]))
                raise EstimateError("unexpected_dialog")
            page.wait_for_timeout(self._ms(1200))

    def _save(self, page):
        page.evaluate(_NOIMG)
        btn = page.get_by_text("Save", exact=True)
        if btn.count() == 0:
            raise EstimateError("no_save_button")
        try:  # NCH5773 2026-11-29: conditions did not stick after two saves; say what "Save" was
            self.saves.append(btn.first.evaluate(_WHAT) + f" of{btn.count()}")
        except Exception:  # noqa: BLE001
            self.saves.append("?")
        # NCH5773 2026-11-29: "Save" is a menu link (MAClk(event,this)); on the slow worker box a coordinate click 5 s before the reload
        # saved nothing (29 empty rows, twice). Send the click to the link itself and wait for the save to finish before anything else.
        before = page.url
        try:
            with page.expect_navigation(timeout=self._ms(30000)):
                btn.first.evaluate("e => e.click()")
            how = "nav"
        except Exception:  # noqa: BLE001 - a save that stays on the page (no navigation) is fine: wait for its requests below
            how = "stay"
        try:
            page.wait_for_load_state("networkidle", timeout=self._ms(30000))
        except Exception:  # noqa: BLE001
            how += "+busy"
        page.wait_for_timeout(self._ms(3000))
        try:  # NCH5773 2026-11-29: the save "stayed" and nothing stuck: say what the page showed (a refusal, a required field)
            said = page.evaluate(_SAID)
        except Exception:  # noqa: BLE001
            said = ""
        if self.saves:
            self.saves[-1] += f" {how}" + ("" if page.url == before else " url-changed") + (f" said '{said}'" if said else "")
        self._oks(page)
        if self.unexpected:
            raise EstimateError("unexpected_dialog")

    def _popup(self, page, tries: int = 12):
        """The paint popup is loaded after PWEdit (it retrieves the paint data), so wait up to ~18 s for it, in the page, any frame,
        or a window it opened."""
        for _ in range(tries):
            page.wait_for_timeout(self._ms(1500))
            wins = [p for p in page.context.pages if p is not page and not p.is_closed()]
            for fr in [page.main_frame] + [f for f in page.frames if f is not page.main_frame] + [f for w in wins for f in w.frames]:
                try:
                    if fr.evaluate("() => !!document.getElementById('slePNTMAN')"):
                        return fr
                except Exception:  # noqa: BLE001 - a frame that is navigating away
                    continue
            if self.unexpected:
                return None
        return None

    _IDS = """() => { const ids = [...document.querySelectorAll('[id]')].map(e => e.id).filter(i => /PNT|PWM|PW_|MAN|paint/i.test(i));
      const m = [...document.querySelectorAll('[class*=modal],[class*=dialog],[class*=popup],[role=dialog]')].filter(e => e.offsetParent !== null)
        .map(e => (e.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 80)).filter(Boolean);
      return 'ids=' + ids.slice(0, 8).join(',') + (m.length ? ' box=' + m[0] : ''); }"""

    def _diag(self, page) -> str:
        """One short line on what the page showed instead of the popup: alerts, other windows, paint-like element ids, a visible box."""
        try:
            ids = page.evaluate(self._IDS)
        except Exception:  # noqa: BLE001
            ids = "ids=?"
        wins = sum(1 for p in page.context.pages if p is not page and not p.is_closed())
        return redact(f"(alerts={'|'.join(self.alerts[:2]) or '-'} windows={wins} {ids})")[:220]

    def _oks_all(self, page, box, rounds):
        if box is not page.main_frame:
            self._oks(box, rounds)
        self._oks(page, rounds)

    def _rates(self, page) -> str:
        """disclabourpar.mjs: click each rate box and type into it like a person (Playwright fill), discounts on the Parts tab, then the
        Labour tab rates, one Save. Never calls the page's own handlers: NCH5773 2026-11-29 a direct onblur() made LSetRate read an
        undefined event and stopped the job. Skipped when every rate already holds its value."""
        got = {}

        def put(names):
            for n in names:
                loc = page.locator(f"[name={n}]").first
                try:
                    if page.locator(f"[name={n}]").count() == 0:
                        got[n] = "none"
                        continue
                    # a box's own action keeps at least 1.5 s whatever the time scale (CI 2026-12-11: at the tests' 0.05 scale a busy
                    # runner failed PARTDISCPC in 125-200 ms; live the scale is 1, so 2.5 s as before)
                    have = loc.input_value(timeout=max(self._ms(2500), 1500))
                    if have.strip() and float(have) == float(RATES[n]):
                        got[n] = "ok"
                        continue
                    loc.click(timeout=max(self._ms(2500), 1500))
                    loc.fill(RATES[n], timeout=max(self._ms(2500), 1500))
                    got[n] = "set"
                except Exception:  # noqa: BLE001 - a box that cannot be typed into is reported, the next one still goes in
                    got[n] = "fail"

        put([k for k in RATES if not k.startswith("L")])
        try:
            if page.evaluate(_LABOUR_TAB):
                page.wait_for_timeout(self._ms(1500))
        except Exception:  # noqa: BLE001
            pass
        put([k for k in RATES if k.startswith("L")])
        if "set" in got.values():
            self._save(page)
            self._reload(page)
        return " ".join(f"{k}={v}" for k, v in got.items() if v != "ok") or "ok"

    def _paint(self, page) -> str:
        """pwset.mjs: Edit -> Paint Manufacturer Other + "anything" -> consumables unticked -> Submit -> OK -> Save. Done FIRST: its confirm
        resets unsaved values."""
        # playbook 08: Miscellaneous tab FIRST, then that row's Edit (owner 2026-11-29: "read the playbook how to add the Miscellaneous part")
        try:
            self.tab = page.evaluate(_MISC_TAB)
        except Exception:  # noqa: BLE001
            self.tab = "?"
        if self.tab:
            page.wait_for_timeout(self._ms(1500))
        how = page.evaluate(_EDIT)
        if not how:
            return ""
        box = self._popup(page)
        if box is None and how == "button":  # NCH5773 2026-11-29: the Edit click opened nothing in 2 s on the worker box; call PWEdit itself once
            page.evaluate("() => { if (typeof PWEdit === 'function') PWEdit(0, 0); }")
            box = self._popup(page)
        if self.unexpected:  # PWEdit asked a question the worker never answers: say so, not "no popup"
            raise EstimateError("unexpected_dialog")
        if box is None:
            raise EstimateError("paint_popup:noPopup " + self._diag(page))
        st = box.evaluate(_POPUP)
        if st != "submitted":
            raise EstimateError("paint_popup:" + st)
        page.wait_for_timeout(self._ms(1500))
        self._oks_all(page, box, 4)
        page.wait_for_timeout(self._ms(4000))
        self._oks_all(page, box, 4)
        man = page.evaluate("() => (document.getElementById('pwm_man0') || {}).innerText || ''")
        self._save(page)
        return man.strip()[:60]

    def read(self, case: dict) -> EstimateResult:
        """Dry run: read the page and say what would be set. Nothing is typed, nothing is clicked."""
        try:
            page = self._open(case)
        except Exception:  # noqa: BLE001
            page = None
        if page is None:
            return EstimateResult(ok=False, code="unreadable")
        try:
            r = self._settled(page)
            plan = plan_details(r["parts"], r["miscs"])
            names = {str(k): n for k, n, _ro, _v in r["miscs"]}
            return EstimateResult(ok=True, mode="dry", parts=len(plan["PDC"]), empty=sum(1 for p in r["parts"] if not p[2] and not (p[3] or "").strip()),
                                  misc={names[k][:28]: v for k, v in plan["MMI"].items()}, paint=("popup" if r["pw"] else ""))
        except EstimateError as e:
            return EstimateResult(ok=False, code=e.code)
        except Exception:  # noqa: BLE001
            return EstimateResult(ok=False, code="unreadable")
        finally:
            _close(page)

    def fill(self, case: dict, names: list | None = None) -> EstimateResult:
        """Live: paint popup, save, reload; conditions + misc, save, reload; conditions on rows still empty (fillempty), save; read back.
        Done = 0 empty part rows and the Paintwork price 500.00 (playbook 08 "Save + verify")."""
        page = self._open(case)
        if page is None:
            return EstimateResult(ok=False, code="unreadable", mode="live")
        res = EstimateResult(ok=False, mode="live")
        try:
            first = self._settled(page)
            if not first["parts"]:
                res.code = "no_rows"
                return res
            res.rates = self._rates(page)  # playbook 05 first: without the discount Merimen refuses every later Save
            first = self._settled(page)
            nopop = ""
            try:
                res.paint = self._paint(page) if first["pw"] else ""
            except EstimateError as e:  # owner 2026-11-28 "never stop": no popup -> the rest still goes in; the person sets the paint maker
                if not e.code.startswith("paint_popup:noPopup"):
                    raise
                nopop, res.paint = e.code.split(":", 1)[1], ""
                res.notes.append(nopop)
            self._reload(page)
            r = self._settled(page)
            plan = plan_details(r["parts"], r["miscs"])
            misc_names = {str(k): n for k, n, _ro, _v in r["miscs"]}
            page.evaluate(_SET, plan)
            if plan["PDC"]:
                first_i = next(iter(plan["PDC"]))
                try:
                    self.typed = f"row{first_i}={plan['PDC'][first_i]} -> " + page.evaluate(_BOX, first_i)
                except Exception:  # noqa: BLE001
                    self.typed = "?"
            self._save(page)
            res.parts, res.misc = len(plan["PDC"]), {misc_names[k][:28]: v for k, v in plan["MMI"].items()}
            self._reload(page)
            r = self._settled(page)
            again = plan_details(r["parts"], [], only_empty=True)
            if again["PDC"]:  # fillempty.mjs: rows that came in during the save (manual rows move)
                page.evaluate(_SET, again)
                self._save(page)
                self._reload(page)
                r = self._settled(page)
            res.empty = sum(1 for p in r["parts"] if not p[2] and (p[1] or "").strip() and not (p[3] or "").strip())
            if res.empty:
                res.code = "empty_conditions"
                gone = next((p for p in r["parts"] if not p[2] and (p[1] or "").strip() and not (p[3] or "").strip()), None)
                try:
                    after = page.evaluate(_BOX, gone[0]) if gone else ""
                except Exception:  # noqa: BLE001
                    after = "?"
                fa = (re.search(r"fuseaction=(\w+)", page.url or "") or [None, "?"])[1]
                pre = (f"rates {res.rates[:60]}; " if res.rates and res.rates != "ok" else "") + (f"paint popup not opened (misc tab {self.tab or 'none'}); " if nopop else "") + (f"alerts {'|'.join(a[:60] for a in self.alerts[-2:])}; " if self.alerts else "")
                res.notes.append(redact(f"{pre}saved via {' / '.join(x.replace('a MAClk(event,this) ', '') for x in self.saves[:3])}; typed {self.typed}; "
                                        f"after reload row{gone[0] if gone else '?'} '{(gone[1] if gone else '')[:24]}' {after}; rows {len(r['parts'])}; fa={fa}")[:320])
                return res
            if not _paint_ok(r["miscs"]):
                res.code = "paint_not_set"
                return res
            fx = fixes_for(r["parts"], names or [])
            if fx["qty"] or fx["cmt"]:  # setqty.mjs + setcmt.mjs: playbook 08 quantities and row comments, set by row name on this load
                page.evaluate(_FIX, fx)
                self._save(page)
                self._reload(page)
                r = self._settled(page)
                res.fixed = len(fx["qty"]) + len(fx["cmt"])
            res.ok = True
            res.review = review_rows(r["parts"])
            if nopop:
                res.review.insert(0, "Paintwork Materials: the paint popup did not open, so Paint Manufacturer is not set; set it to Other / anything "
                                     + nopop[len("noPopup "):][:160])
            return res
        except EstimateError as e:
            res.code = e.code.split(":")[0]
            if e.code.startswith("paint_popup:"):
                res.paint = e.code.split(":", 1)[1]
            return res
        finally:
            _close(page)


# what the page says after a Save: the newest alert-like text a person would read (a refusal or a required field)
_SAID = r"""() => { const rx = /please|required|mandatory|must|invalid|cannot|not saved|error|select/i;
  const els = [...document.querySelectorAll('div,span,td,font,p,b,li,label')].filter(e => e.offsetParent !== null && e.children.length === 0);
  const t = els.map(e => (e.innerText || '').replace(/\s+/g, ' ').trim()).find(x => x.length > 6 && x.length < 200 && rx.test(x));
  return (t || '').slice(0, 90); }"""


_PAIR = re.compile(r"^(bonnet hinge|tailgate support strut|boot ?lid hinge|tailgate hinge|bumper (front|rear) sensor|door (front|rear) hinge)$")


def _logo(name: str, photo_names: list) -> str:
    """The badge name in brackets, as in the photo name (playbook 08 + 11): "Grille Badge (PROTON)" -> "(PROTON)"."""
    base = re.sub(r"\s+", " ", name.lower()).strip()
    for pn in photo_names:
        m = re.search(r"\(([^()]+)\)\s*$", str(pn or ""))
        if m and re.sub(r"\s*\([^()]*\)\s*$", "", str(pn)).strip().lower() == base:
            return f"({m.group(1).strip().upper()})"
    return ""


def fixes_for(parts: list, photo_names: list) -> dict:
    """setqty.mjs / setcmt.mjs from the playbook 08 rules: {"qty": {i: q}, "cmt": {i: text}}. Only what the rules say for sure;
    anything else stays for review_rows to list."""
    qty, cmt = {}, {}
    for row in parts:
        i, name = str(row[0]), (row[1] or "").strip()
        q0, c0 = (row[4] if len(row) > 4 else "1"), (row[5] if len(row) > 5 else "")
        n = name.lower()
        try:
            q = int(float(q0 or "1"))
        except ValueError:
            q = 1
        if not name or (len(row) > 2 and row[2]):
            continue
        if re.search(r"bumper clips", n) and q < 15:
            qty[i] = q = "15"
        elif re.search(r"grille clips", n) and q != 9:
            qty[i] = q = "9"
        elif _PAIR.search(n) and q != 2:
            qty[i] = q = "2"
        q = int(q)
        side = re.search(r"\b(lh|rh)\b", n)
        if re.search(r"badge|emblem", n):
            logo = _logo(name, photo_names)
            if logo and c0 != logo:
                cmt[i] = logo
        elif re.search(r"door .*hinge", n) and not re.search(r"upper|lower", n) and not re.search(r"upper|lower", c0, re.I):
            s = side.group(1).upper() if side else ""
            if s:
                cmt[i] = f"Upper {s} & Lower {s}" if q >= 2 else ""
                if not cmt[i]:
                    del cmt[i]
        elif side and c0 and not re.search(r"hinge", n):
            cmt[i] = ""  # the row name already says LH / RH: no comment (user 2026-10-30)
        elif not side and q == 2 and not c0 and re.search(r"sensor|bracket|link|absorber|lamp", n):
            pos = "Front" if "front" in n else "Rear" if "rear" in n else ""
            if pos:
                cmt[i] = f"{pos} LH & {pos} RH"
    return {"qty": qty, "cmt": cmt}


def review_rows(parts: list) -> list:
    """Read-only checks on the saved rows (playbook 08 "Quantities to check" and "Row comments"). Nothing is changed: each finding is
    one short line for the person who submits."""
    out = []
    for row in parts:
        name = (row[1] or "").strip()
        qty, cmt = (row[4] if len(row) > 4 else "1"), (row[5] if len(row) > 5 else "")
        n = name.lower()
        try:
            q = int(float(qty or "1"))
        except ValueError:
            q = 1
        if not name:
            continue
        side = re.search(r"\b(lh|rh)\b", n)
        if re.search(r"bumper clips", n) and q % 15:
            out.append(f"{name} qty {q} (15 per bumper)")
        elif re.search(r"grille clips", n) and q != 9:
            out.append(f"{name} qty {q} (9)")
        elif _PAIR.search(n) and q != 2:
            out.append(f"{name} qty {q} (2, single row)")
        if re.search(r"badge|emblem", n) and not re.fullmatch(r"\([A-Z0-9 .\-/]+\)", cmt):
            out.append(f"{name}: comment should be the badge name in capitals, e.g. (PROTON)")
        elif re.search(r"door .*hinge", n) and not re.search(r"upper|lower", n) and not re.search(r"upper|lower", cmt, re.I):
            out.append(f"{name}: comment Upper / Lower missing")
        elif side and cmt and not re.search(r"hinge", n):
            out.append(f"{name}: has LH/RH, no comment needed")
        elif not side and q == 2 and not cmt and re.search(r"sensor|bracket|link|absorber|lamp", n):
            out.append(f"{name}: qty 2 needs the sides in the comment (Front LH & Front RH)")
    return out


def _paint_ok(miscs: list) -> bool:
    """No Paintwork row at all = nothing to check. A Solvent row must read 500.00; otherwise the generic row must."""
    rows = [(n.lower(), v) for _k, n, _ro, v in miscs if "paintwork" in (n or "").lower()]
    if not rows:
        return True
    want = [v for n, v in rows if "solvent" in n] or [v for n, v in rows if "water" not in n]
    return any(_money(v) == 500.0 for v in want)


def _money(v) -> float | None:
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return None


def _close(page):
    try:
        page.close()
    except Exception:  # noqa: BLE001
        pass


MIN_TOTAL = 6000.0  # playbook 08: every case total >= RM6,000 (the Adj Rpt total on the Claim Subfolder page)


def read_total(page_for, case: dict, *, timeout_scale: float = 1.0) -> float | None:
    """adjtotal.mjs: the first RM figure on this case's Claim Subfolder page (dsp_clmheader). Read-only; None when it cannot be read."""
    base = page_for()
    q = session_query(base.url) if base is not None else None
    cid = str(case.get("merimen_caseid") or "")
    if not q or not re.fullmatch(r"\d{4,12}", cid):
        return None
    page = base.context.new_page()
    page.on("dialog", lambda d: d.dismiss())
    try:
        page.goto(f"{CLAIMS}?fusebox=MTRroot&fuseaction=dsp_clmheader&caseid={cid}&{q}", wait_until="domcontentloaded")
        page.wait_for_timeout(max(0, int(3500 * timeout_scale)))
        if page.locator("input[type=password]").count() > 0:
            from . import login_seen

            login_seen.mark_if_shown(page)
            return None
        m = re.search(r"RM\s?([\d,]+\.\d\d)", page.evaluate("() => document.body.innerText") or "")
        return _money(m.group(1)) if m else None
    except Exception:  # noqa: BLE001
        return None
    finally:
        _close(page)


def gate(est: EstimateResult, total: float | None) -> list:
    """Every check the owner set before a case may go to the insurer (2026-11-27). [] = all passed. The parts / photo-name two-way
    check and the manual-row prices passed already (Step 2 stops the case otherwise)."""
    out = []
    if not est.ok:
        out.append(est.line())
    out += est.review
    if total is None:
        out.append("the case total could not be read")
    elif total < MIN_TOTAL:
        out.append(f"total RM{total:,.2f} is below RM6,000")
    return out
