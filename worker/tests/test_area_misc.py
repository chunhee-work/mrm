from autopilot_worker.step2_run import area_misc, hit_areas

CAT = ["Electrical (check & diagnose)", "Floor board sealant", "Car-O-Liner frame aligner bench", "Number plate, rear", "Number plate, front",
       "Other items", "Tail lamp sealant", "Underseal materials", "Windscreen sealant, rear", "Road test", "Road wheel alignment",
       "Road wheel balancing", "Air cond system checking", "Air-cond gas (Normal)", "Radiator coolant", "Tyre LH, rear"]


def test_rear_hit_gets_the_rear_set():
    got = area_misc(["Bumper Rear", "Boot Lid", "Tail Lamp LH"], ["Bumper Rear Cover", "Boot Lid"], CAT)
    assert set(got) == {"Electrical (check & diagnose)", "Floor board sealant", "Car-O-Liner frame aligner bench", "Number plate, rear",
                        "Other items", "Tail lamp sealant", "Underseal materials", "Windscreen sealant, rear"}


def test_front_hit_without_radiator_gets_no_aircon_lines():
    got = area_misc(["Bumper Front", "Bonnet", "Headlamp LH"], ["Bumper Front Cover", "Bonnet"], CAT)
    assert "Number plate, front" in got and "Number plate, rear" not in got
    assert not {"Air cond system checking", "Air-cond gas (Normal)", "Radiator coolant"} & set(got)
    got = area_misc(["Bumper Front", "Radiator"], ["Bumper Front Cover", "Radiator"], CAT)
    assert {"Air cond system checking", "Air-cond gas (Normal)", "Radiator coolant"} <= set(got)


def test_side_hit_has_no_number_plate_and_gets_the_road_lines():
    got = area_misc(["Door Front LH", "Door Rear LH"], ["Door Front LH", "Door Rear LH"], CAT)
    assert not [m for m in got if "Number plate" in m]
    assert {"Road test", "Road wheel alignment", "Road wheel balancing", "Electrical (check & diagnose)"} <= set(got)


def test_rear_and_side_together_tick_both_sets_once():
    # NCH5773: doors + rear tyre + rear bumper -> rear + side, no duplicates; a tyre adds the road lines
    names = ["Door Front LH", "Bumper Rear", "Rear Tyre LH"]
    assert hit_areas(names) == ["rear", "side"]
    got = area_misc(names, ["Door Front LH", "Bumper Rear Cover"], CAT)
    assert len(got) == len(set(got))
    assert "Number plate, rear" in got and "Road test" in got and "Floor board sealant" in got
    assert "Tyre LH, rear" not in got  # the tyre line comes from its photo (tyre_misc), not from the area set


def test_only_lines_merimen_lists():
    assert area_misc(["Bumper Rear"], ["Bumper Rear Cover"], ["Electrical (check & diagnose)"]) == ["Electrical (check & diagnose)"]
    assert area_misc(["Bumper Rear"], [], []) == []
