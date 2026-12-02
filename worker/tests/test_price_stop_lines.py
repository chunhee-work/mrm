"""Plan #246: a manual price / door hinge comment a person must check stops the case with a plain sentence on the case line."""
from autopilot_worker import mac_run


def test_price_and_hinge_stop_lines_become_plain_stops(tmp_path):
    out = "\n".join([
        "PRICE WYP5152 Door Striker: 384.20 (copy, 0 rows) (agent wrote 21.90, ignored)",
        "PRICE STOP WYP5152 Wiper Cowl: no price for this car. Check and type its price in Merimen, then press 完成 again",
        "PRICE STOP WYP5152 Wiper Cowl: no price for this car. Check and type its price in Merimen, then press 完成 again",
        "HINGE STOP WYP5152 door hinge side unclear: Door Front Hinge [RH Upper,LH Lower]. Write it, then press 完成 again",
        "PRICE STOP OTHER1 Bonnet: no price for this car.",
    ])
    run = mac_run.parse("B", "WYP5152", 0, out, str(tmp_path), script="apply_plan.py")
    assert run.stops == [
        "WYP5152: Wiper Cowl: no price for this car. Check and type its price in Merimen, then press 完成 again",
        "WYP5152: door hinge side unclear: Door Front Hinge [RH Upper,LH Lower]. Write it, then press 完成 again"]
    assert not run.ok
