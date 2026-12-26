#!/usr/bin/env python3
"""python3 tools/batch/test_intake.py - which folders of a zip are the case folders (no network, no WhatsApp, no readers)."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import intake


def tree(*paths):
    """a folder with these files in it -> (its path, its own entries)"""
    root = tempfile.mkdtemp()
    for p in paths:
        f = os.path.join(root, p); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").close()
    return root, sorted(os.listdir(root))


class CardPlate(unittest.TestCase):
    """2026-12-26 b21: folder BPL9459, RC BPL9459, but the PDF was named BPL9495: the RC decides, not the PDF's name"""
    def read(self, answer):
        import fitz
        from unittest import mock
        def run(cmd, **k):
            with open(cmd[-1], "w") as h:
                h.write(answer)
        with tempfile.TemporaryDirectory() as d:
            doc = fitz.open(); doc.new_page(); doc.save(os.path.join(d, "BPL9495 sinar.pdf"))
            with mock.patch.object(intake.subprocess, "run", run):
                return intake.card_plate(d, "BPL9459")

    def test_the_plate_on_the_card(self):
        self.assertEqual(self.read('{"BPL9459": {"plate": "BPL 9459"}}'), "BPL9459")

    def test_no_card_read_gives_nothing(self):
        self.assertEqual(self.read('{}'), "")
        self.assertEqual(self.read('not json'), "")


class CaseRoot(unittest.TestCase):
    def names(self, *paths):
        root, top = intake.case_root(*tree(*paths))
        self.assertEqual(sorted(x for x in os.listdir(root) if not x.startswith(".")), top)   # the folder and its entries fit together
        return top

    def test_a_wrapper_folder_is_opened(self):
        self.assertEqual(self.names("sinar/QCL288/1.jpg", "sinar/WYA7008/1.jpg"), ["QCL288", "WYA7008"])

    def test_a_workshop_name_that_looks_like_a_plate_is_opened_too(self):   # hl2u.zip = HL2U's batch, not a case "HL2U"
        self.assertEqual(self.names("hl2u/JMS1491/1.jpg", "hl2u/WUH8189/1.jpg"), ["JMS1491", "WUH8189"])
        self.assertEqual(self.names("HL2U 22-12/JMS1491/1.jpg"), ["JMS1491"])

    def test_one_case_folder_is_never_opened(self):   # its subfolders are the case's own (photos, the at-fault car), never cases
        self.assertEqual(self.names("QCL288/VFX7779/1.jpg", "QCL288/photo/2.jpg"), ["QCL288"])
        self.assertEqual(self.names("QCL 288/VFX7779/1.jpg"), ["QCL 288"])


if __name__ == "__main__":
    unittest.main()
