"""Mac b18 2026-12-15 port (playbook 03 "Order + opening shots"): typesafe/photo_train/case_report.arrange keeps the first 4 photos as the
corner views in SHOOTING order, never pulls a view in from further down, and puts the 4 into FVR, FVL, RVR, RVL by the model's corner-view
probabilities only when that beats the shooting order by VIEW_MARGIN. Made-up model answers, no photos, no model."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PT = ROOT / "typesafe" / "photo_train"
FVR, FVL, RVR, RVL = "Front View Right", "Front View Left", "Rear View Right", "Rear View Left"


def _cr(monkeypatch):
    monkeypatch.syspath_prepend(str(PT))
    spec = importlib.util.spec_from_file_location("case_report_b18_test", PT / "case_report.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def ph(*top, conf=None):
    return {"top": [list(t) for t in top], "conf": conf if conf is not None else top[0][1], "file": "x.jpg"}


# #1: FVR 0.4 / FVL 0.5, #2: FVR 0.5 / FVL 0.35 -> shooting order 0.4 + 0.35, swapped 0.5 + 0.5 (0.25 better)
CLOSE = [ph((FVL, 0.5), (FVR, 0.4)), ph((FVR, 0.5), (FVL, 0.35)), ph((RVR, 0.6), (RVL, 0.3)), ph((RVL, 0.7), (RVR, 0.2))]


def tail():
    return [ph(("Odometer Reading", 0.9)), ph(("Chassis Number", 0.9)), ph(("Engine Compartment", 0.9)), ph(("Bonnet", 0.8)),
            ph(("Front Bumper", 0.8)), ph(("Front View", 0.7), ("Front View Right", 0.2))]


def test_the_first_four_stay_in_shooting_order_when_the_model_is_not_clearly_better(monkeypatch):
    cr = _cr(monkeypatch)
    P = CLOSE + tail()
    order, moved = cr.arrange(P)
    assert order[:4] == [0, 1, 2, 3] and not moved   # swapping #1/#2 is 0.25 better: less than VIEW_MARGIN 0.3


def test_a_wrong_shooting_order_is_put_right_by_the_corner_probabilities(monkeypatch):
    cr = _cr(monkeypatch)
    P = [ph((RVL, 0.9)), ph((FVR, 0.9)), ph((RVR, 0.8)), ph((FVL, 0.85))] + tail()
    order, moved = cr.arrange(P)
    assert order[:4] == [1, 3, 2, 0] and moved


def test_no_view_is_pulled_in_from_further_down(monkeypatch):
    cr = _cr(monkeypatch)
    # #4 is a damage shot (no view in its top 3): only 3 corner views, and the straight "Front View" at the end stays where it is
    P = [ph((FVR, 0.9)), ph((FVL, 0.9)), ph((RVR, 0.9)), ph(("Rear Bumper", 0.8), ("Boot Lid", 0.1))] + tail()
    order, _ = cr.arrange(P)
    assert order[:3] == [0, 1, 2] and order[-1] == len(P) - 1 and 3 not in order[:3]


def test_view_margin_can_be_set(monkeypatch):
    cr = _cr(monkeypatch)
    monkeypatch.setattr(cr, "VIEW_MARGIN", 0.0)
    assert cr.arrange(CLOSE + tail())[0][:4] == [1, 0, 2, 3]   # with no margin the better assignment is taken
