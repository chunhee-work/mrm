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


class CaseFolders(unittest.TestCase):
    """2026-12-31 b23: "New folder.zip" = extreme/ (4 cases) + sinar/ (6 cases) + a loose JPJ SEARCH PDF"""
    def got(self, *paths):
        return [(n, s) for n, p, s in intake.case_folders(*intake.case_root(*tree(*paths)))]

    def test_two_workshops_in_one_zip(self):
        self.assertEqual(self.got("extreme/CDP3139/1.jpg", "sinar/JNU3912/1.jpg", "sinar/WVS6275/[Originals]/1.jpg", "JPJ SEARCH JNU3912.pdf"),
                         [("CDP3139", "extreme"), ("JNU3912", "sinar"), ("WVS6275", "sinar")])

    def test_a_date_folder_with_its_own_pdf_is_the_case(self):   # VP AIRBRESH
        self.assertEqual(self.got("12-11/PJX3058 vp.pdf", "12-11/PJX3058 H. CITY/1.jpg", "13-11/VAW8266.pdf"), [("12-11", ""), ("13-11", "")])

    def test_plain_case_folders_stay(self):
        self.assertEqual(self.got("QCL288/VFX7779/1.jpg", "WYA7008/1.jpg"), [("QCL288", ""), ("WYA7008", "")])

    def test_loose_pdf_names_its_plate_anywhere(self):
        self.assertTrue(intake.names_plate("JPJ SEARCH JNU3912.pdf", "JNU3912"))
        self.assertTrue(intake.names_plate("PRY 826 adj.pdf", "PRY826"))
        self.assertFalse(intake.names_plate("JPJ SEARCH JNU3912.pdf", "JNU391"))
        self.assertFalse(intake.names_plate("QAA8497K lawan insuran.pdf", "CFE4197"))

    def test_two_cars_or_a_typing_mistake(self):
        self.assertTrue(intake.other_car("TBE5952", "TBE8338"))
        for a, b in (("CDM9704", "CDW9704"), ("BPL9459", "BPL9495"), ("TCM8370", "TCM8320")):
            self.assertFalse(intake.other_car(a, b))

    def test_a_huge_page_gives_a_small_picture(self):
        import fitz
        d = tempfile.mkdtemp(); doc = fitz.open(); f = os.path.join(d, "x.png")
        intake.page_png(doc.new_page(width=2100, height=3000), f)
        self.assertLessEqual(max(fitz.Pixmap(f).width, fitz.Pixmap(f).height), 2001)
        intake.page_png(doc.new_page(), f); self.assertEqual(fitz.Pixmap(f).height, 1287)   # A4 stays 110 dpi


if __name__ == "__main__":
    unittest.main()
