"""Phase A steps 5-6 (plan #175, playbook 05): discount + labour rates, the betterment read, the 5 narratives. Ported from the owner's
proven scripts tools/mrm-bot/disclabourpar.mjs (rates + betterment) and narrpar.mjs (narratives + verify).

Same rules as the other Merimen steps: it opens only THIS case's dsp_details and dsp_estmain (case id + ext id stored by Phase A), never
types a password, never logs a page address or the session, never Logout, never dsp_docmanage / act_docinfo. A driver error is kept
as `<code>: <ExceptionClass>` only (a Playwright message quotes the address). Writing the same values again is harmless, so a re-run
simply does the whole step again."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import narrative_spec as ns
from .merimen_create import CLAIMS, session_query

_OK = """() => { var t = [...document.querySelectorAll('input,button')].find(e => ((e.value || e.innerText || '').trim() === 'OK') && e.offsetParent !== null);
  if (!t) return false; t.click(); return true; }"""
_BETTER = """() => { var m = (document.body.innerText || '').match(/Std\\s*Betterment\\s*\\[([^\\]]*)\\]/i); return m ? m[1] : null; }"""
_NARR_TAB = """() => { var t = [...document.querySelectorAll('[onclick*="mseClick"]')].find(e => /Narratives/.test(e.innerText || '')); if (t) { t.click(); return true; } return false; }"""
_READ = """(slots) => { var o = {ticked: [], bodies: {}, titles: {}};
  document.querySelectorAll('input[name=cbxNarr]').forEach(c => { if (c.checked) o.ticked.push(+c.value); });
  slots.forEach(s => { var p = document.querySelector('[name=mlePara' + s + ']'); if (p) o.bodies[s] = p.value;
    var t = document.querySelector('[name=AWTitle' + s + ']'); if (t) o.titles[s] = t.value; });
  return o; }"""
_TICK = """({s, on}) => { var c = document.querySelector('input[name=cbxNarr][value="' + s + '"]'); if (!c) return null;
  if (c.checked !== on) c.click(); return c.checked; }"""
_SET = """({n, v}) => { var e = document.querySelector('[name=' + n + ']'); if (!e) return 0; e.value = v;
  e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); return 1; }"""


@dataclass
class NarrResult:
    code: str = ""  # "" = done (clean or with the "check them" line)
    age: str = ""
    pct: str = ""
    misses: list[int] = field(default_factory=list)  # slots still not as written after the second write
    slots: list[int] = field(default_factory=list)

    @property
    def transient(self) -> bool:
        return self.code.split(":")[0] in TRANSIENT

    def line(self) -> str:
        if self.code:
            return f"Rates and narratives not done: {self.code}"
        out = ns.timeline_line(self.age, self.pct, self.slots)
        if self.misses:
            out += f". Narratives did not save as written (slots {', '.join(map(str, self.misses))}): check them by hand"
        return out


TRANSIENT = ("not_logged_in", "rates_page_missing", "betterment_unread", "case_busy", "rates_error", "narratives_error", "narratives_page_missing")


class MerimenNarratives:
    def __init__(self, base_page, *, timeout_scale: float = 1.0):
        self.base, self.scale, self.cur = base_page, timeout_scale, None

    def _w(self, ms: int) -> None:
        self.cur.wait_for_timeout(max(0, int(ms * self.scale)))

    def close(self) -> None:
        if self.cur is not None:
            try:
                self.cur.close()
            except Exception:  # noqa: BLE001
                pass
            self.cur = None

    def _goto(self, fusebox: str, fuseaction: str, cid: str, ext: str, extra: str = "") -> str | None:
        q = session_query(self.base.url)
        if not q:
            return "not_logged_in"
        if self.cur is None:
            self.cur = self.base.context.new_page()
            self.cur.on("dialog", lambda d: d.accept())  # "Remember to save..." and Merimen's alerts: OK (playbook 05)
        self.cur.goto(f"{CLAIMS}?fusebox={fusebox}&fuseaction={fuseaction}&caseid={cid}&extid={ext}{extra}&{q}", wait_until="domcontentloaded")
        self._w(3500)
        if self.cur.locator("input[type=password]").count() > 0:
            from . import login_seen

            login_seen.mark_if_shown(self.cur)
            return "not_logged_in"
        return None

    def _oks(self) -> None:
        for _ in range(4):  # 0 to 4 notices, any order
            if not self.cur.evaluate(_OK):
                break
            self._w(1000)

    def _visible(self, name: str, ms: int = 15000) -> bool:
        try:
            self.cur.locator(f"[name={name}]").first.wait_for(state="visible", timeout=max(200, int(ms * self.scale)))
            return True
        except Exception:  # noqa: BLE001
            return False

    def _tab(self, text: str) -> None:
        try:
            self.cur.get_by_text(text, exact=True).first.click(force=True, timeout=max(200, int(2500 * self.scale)))
        except Exception:  # noqa: BLE001
            pass
        self._w(1200)

    def _fill(self, name: str, val: str) -> bool:
        try:
            loc = self.cur.locator(f"[name={name}]").first
            if not loc.is_enabled() or loc.get_attribute("readonly") is not None:
                return False
            loc.click(timeout=max(200, int(2500 * self.scale)))
            loc.fill(val, timeout=max(200, int(2500 * self.scale)))
            return True
        except Exception:  # noqa: BLE001
            return False

    def rates(self, cid: str, ext: str) -> tuple[str, tuple[str, str] | None]:
        """Step 1 + 2: (code, (age, pct)). The rates are set, saved, read back; then the betterment is read on the reloaded Parts tab."""
        bad = self._goto("MTRestinterface", "dsp_details", cid, ext, "&tpins=0")
        if bad:
            return bad, None
        self._tab("Parts")  # the page may open on another tab
        if not self._visible("PARTDISCPC"):
            return "rates_page_missing", None
        ok = self._fill("PARTDISCPC", str(ns.PART_DISC)) & self._fill("SPCDISCPC", str(ns.SPEC_DISC))
        self._w(500)
        self._tab("Labour")
        if not self._visible("LRPRATE"):
            return "rates_page_missing", None  # a slow page: tried again
        for n in ("LRPRATE", "LMTRATE", "LPNRATE", "LPARATE"):
            ok = self._fill(n, str(ns.LABOUR)) and ok
        if not ok:
            return "rates_page_missing", None  # a box that took no value: nothing was saved yet, tried again
        self.cur.evaluate("() => { document.querySelectorAll('img').forEach(im => im.style.pointerEvents = 'none'); }")
        try:
            self.cur.get_by_text("Save", exact=True).first.click(force=True, timeout=max(200, int(2500 * self.scale)))
        except Exception:  # noqa: BLE001
            return "rates_page_missing", None
        self._w(4500)
        self._oks()
        bad = self._goto("MTRestinterface", "dsp_details", cid, ext, "&tpins=0")
        if bad:
            return bad, None
        self._tab("Parts")
        if not self._visible("PARTDISCPC"):
            return "rates_page_missing", None
        vals = self.cur.evaluate("(ns) => ns.map(n => { var e = document.querySelector('[name=' + n + ']'); return e ? e.value : null; })", list(ns.RATE_FIELDS))
        for (n, want), got in zip(ns.RATE_FIELDS.items(), vals):
            try:
                if abs(float(str(got).replace(",", "")) - want) > 1e-6:
                    return "rates_not_saved", None
            except ValueError:
                return "rates_not_saved", None
        raw = None
        for i in range(3):  # the label may still be loading: 3 reads, 3 s apart
            raw = self.cur.evaluate(_BETTER)
            if raw and raw.strip():
                break
            if i < 2:
                self._w(3000)
        if not raw or not raw.strip():
            return "betterment_unread", None
        got = ns.parse_betterment(raw)
        if not got:
            return "betterment_unparsed", None
        return "", got

    def _open_narr(self, cid: str, ext: str) -> str | None:
        bad = self._goto("MTRadjuster", "dsp_estmain", cid, ext)
        if bad:
            return bad
        self.cur.evaluate(_NARR_TAB)
        self._w(2200)
        if not self.cur.locator("input[name=cbxNarr]").count():
            return "narratives_page_missing"
        return None

    def _write(self, want: dict[int, str]) -> None:
        for s in ns.MANAGED:
            self.cur.evaluate(_TICK, {"s": s, "on": s in want})
            if s not in want:
                continue
            if s in ns.TITLES:
                self.cur.evaluate(_SET, {"n": f"AWTitle{s}", "v": ns.TITLES[s]})
            self.cur.evaluate(_SET, {"n": f"mlePara{s}", "v": want[s]})
        self._w(700)
        self.cur.evaluate("() => { try { SaveReport(1); } catch (e) {} }")
        self._w(6000)
        self._oks()

    def _misses(self, cid: str, ext: str, want: dict[int, str]) -> list[int] | str:
        bad = self._open_narr(cid, ext)
        if bad:
            return bad
        got = self.cur.evaluate(_READ, list(ns.MANAGED))
        return ns.verify_misses(want, got["ticked"], {int(k): v for k, v in got["bodies"].items()}, {int(k): v for k, v in got["titles"].items()})

    def run(self, cid: str, ext: str, make) -> NarrResult:
        """make(age, pct) -> {slot: text}. Always closes its tab."""
        res = NarrResult()
        if not re.fullmatch(r"\d{4,12}", str(cid or "")) or not re.fullmatch(r"\d{4,12}", str(ext or "")):
            res.code = "no_case"
            return res
        step = "rates"
        try:
            code, bt = self.rates(cid, ext)
            if code:
                res.code = code
                return res
            res.age, res.pct = bt
            want = make(*bt)
            res.slots = sorted(want)
            step = "narratives"
            for attempt in range(2):  # one rewrite with the same values after a miss
                bad = self._open_narr(cid, ext)
                if bad:
                    res.code = bad
                    return res
                self._write(want)
                miss = self._misses(cid, ext, want)
                if isinstance(miss, str):
                    res.code = miss
                    return res
                res.misses = miss
                if not miss:
                    return res
            return res  # still wrong: said on the case, the step is done (owner: never stop to ask during the workflow)
        except Exception as e:  # noqa: BLE001
            res.code = f"{step}_error: {type(e).__name__}"
            return res
        finally:
            self.close()
