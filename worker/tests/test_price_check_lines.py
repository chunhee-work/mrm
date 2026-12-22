"""Plan #246, owner 2026-12-22 ("never stop and ask user"): a manual price / door hinge comment a person should look at is a note on the
"ready to submit" event, never a stop."""
from autopilot_worker import mac_run


def test_price_and_hinge_check_lines_become_plain_notes(tmp_path):
    out = "\n".join([
        "PRICE WYP5152 Door Striker: 384.20 (copy, 0 rows) (agent wrote 21.90, ignored)",
        "PRICE CHECK WYP5152 Wiper Cowl: no price for this car, 88.00 on the estimate: check it before submitting",
        "PRICE CHECK WYP5152 Wiper Cowl: no price for this car, 88.00 on the estimate: check it before submitting",
        "HINGE CHECK WYP5152 Door Front Hinge [RH Upper,LH Lower]: the door's side is unclear: write it before submitting",
        "PRICE CHECK OTHER1 Bonnet: no price for this car",
    ])
    run = mac_run.parse("B", "WYP5152", 0, out, str(tmp_path), script="apply_plan.py")
    assert run.ok and run.stops == []
    assert run.notes == [
        "WYP5152: Wiper Cowl: no price for this car, 88.00 on the estimate: check it before submitting",
        "WYP5152: Door Front Hinge [RH Upper,LH Lower]: the door's side is unclear: write it before submitting"]
    # the note goes on the timeline as its own line (phase_b), so the script's line is not there a second time
    assert run.lines == ["PRICE WYP5152 Door Striker: 384.20 (copy, 0 rows) (agent wrote 21.90, ignored)"]
