"""b19 2026-12-17 (Mac QCL288 Yaris port): ONE Boot Lid / Tailgate Hinge (or Support Strut) row -> qty 2 + "Rear LH & Rear RH"
(side_guard.rear_pairs), and sync_check's note for an unreadable Misc file. The cases live in tools/step2/test_side_guard.py
(also runnable alone: python3 tools/step2/test_side_guard.py); this wrapper lets pytest collect them."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("test_side_guard_tools", Path(__file__).resolve().parents[2] / "tools/step2/test_side_guard.py")
_m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_m)

import unittest

for _n, _c in vars(_m).items():
    if isinstance(_c, type) and issubclass(_c, unittest.TestCase) and _c.__module__ == _m.__name__:
        globals()[_n] = _c
