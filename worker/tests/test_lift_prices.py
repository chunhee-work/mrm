"""estfill's misc(): Paintwork Materials and Car-O-Liner go up by the LIFT amount (user 2026-12-26: RM100 more each until RM6,000)."""
import re
from pathlib import Path

import pytest

from test_merimen_report import browser  # noqa: F401

SRC = (Path(__file__).resolve().parents[2] / "tools" / "mrm-bot" / "estfill.mjs").read_text(encoding="utf-8")


def fn(name):
    s = SRC.index(f"function {name}(")
    depth = 0
    for i in range(s, len(SRC)):
        depth += {"{": 1, "}": -1}.get(SRC[i], 0)
        if SRC[i] == "}" and depth == 0:
            return SRC[s:i + 1]
    raise AssertionError(name)


@pytest.mark.parametrize("up, paint, bench", [(0, "500.00", "400.00"), (100, "600.00", "500.00"), (200, "700.00", "600.00"), (300, "800.00", "700.00")])
def test_lift_adds_to_both_prices_only(browser, up, paint, bench):  # noqa: F811
    page = browser.new_page()
    got = page.evaluate("([src, names]) => { const misc = eval('(' + src + ')'); return names.map(misc); }",
                        [fn("misc").replace("__LIFT__", str(up)), ["Paintwork Materials", "Mounting onto Car-O-Liner frame aligner bench", "Electrical (check & diagnose)"]])
    page.close()
    assert got == [paint, bench, "35.00"]


def test_the_glove_box_is_broken_not_its_lock(browser):  # noqa: F811
    page = browser.new_page()
    got = page.evaluate("([src, names]) => { const cond = eval('(' + src + ')'); return names.map(cond); }", [fn("cond"), ["Glove Compartment Assy", "Glove Box Lid Lock"]])
    page.close()
    assert got[0] == "Broken" and got[1] != "Broken"
    from autopilot_worker.merimen_estimate import cond

    assert cond("Glove Compartment Assy") == "Broken" and cond("Glove Box Lid Lock") == got[1]
