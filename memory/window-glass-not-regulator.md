---
name: window-glass-not-regulator
description: Door glass with X marks / scratches / reflections = Door Front/Rear Window LH/RH, never Door Window Regulator (user 2026-12-26, with photos); why the photo model got it wrong
metadata:
  type: feedback
---

CDN8745 photos 45–48: closed door, glass with yellow X marks and scratches, the mirror and the photographer reflected in it. The user: "all these is window pls take note understand it". Name = **Door Front Window RH**.

**Why:** the model said Door Window Regulator Front RH at 58–87%. An old decision (2026-10-31) had renamed "Door Front/Rear Window RH" captions to the regulator; it was undone in the names on 2026-11-12 but 182 training photos kept the wrong label (RH only).
**How to apply:** rule in playbook 03 (side parts) and `typesafe/photo_train/name_rules.py`; the training labels are fixed in the Mac repo (`build_n6.py`). When a naming decision is undone, rebuild the training labels and retrain too. See [[glove-compartment-assy]].
