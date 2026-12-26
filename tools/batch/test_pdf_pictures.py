"""python3 tools/batch/test_pdf_pictures.py : a PDF Merimen refuses is rebuilt from its page pictures (RP4115)."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fitz  # noqa: E402
import phase_a  # noqa: E402


class Pictures(unittest.TestCase):
    def test_same_pages_original_kept(self):
        t = tempfile.mkdtemp(); f = os.path.join(t, "A_DOC.pdf"); d = fitz.open()
        for i in range(3):
            d.new_page(width=842 if i == 1 else 595, height=595 if i == 1 else 842).insert_text((60, 90), f"page {i}")
        d.save(f)
        self.assertIn("3 pages", phase_a.pdf_as_pictures(f))
        n = fitz.open(f)
        self.assertEqual([p.rect.width > p.rect.height for p in n], [False, True, False])
        self.assertTrue(all(p.get_images() and not p.get_text().strip() for p in n))
        self.assertIn("page 0", fitz.open(os.path.join(t, "orig", "A_DOC.pdf"))[0].get_text())

    def test_the_kind_merimen_refuses_is_known_before_it_is_sent(self):   # RP4115, WB8100R: iLovePDF, PDF-1.4
        import tempfile
        def f(head, prod):
            p = tempfile.mktemp(suffix=".pdf"); open(p, "wb").write(head + b"\n1 0 obj<</Producer (" + prod + b")>>endobj\n%%EOF"); return p
        self.assertTrue(phase_a.refused_kind(f(b"%PDF-1.4", b"iLovePDF"))); self.assertFalse(phase_a.refused_kind(f(b"%PDF-1.7", b"iLovePDF")))
        self.assertFalse(phase_a.refused_kind(f(b"%PDF-1.4", b"PDFium"))); self.assertFalse(phase_a.refused_kind("/nowhere.pdf"))

    def test_bad_file_never_stops_the_run(self):
        t = tempfile.mkdtemp(); f = os.path.join(t, "B.pdf"); open(f, "wb").write(b"no pdf")
        self.assertIn("not rebuilt", phase_a.pdf_as_pictures(f))
        self.assertEqual(open(f, "rb").read(), b"no pdf")


class Side(unittest.TestCase):
    def test_opposite_side_is_corrected(self):   # RP4115
        self.assertEqual(phase_a.side_from_names("left-side", ["Door Front RH"] * 61 + ["Side View"]), "right-side")
        self.assertEqual(phase_a.side_from_names("front-right", ["Fender LH"] * 12 + ["Headlamp RH"]), "front-left")

    def test_unclear_or_right_is_left_alone(self):
        self.assertIsNone(phase_a.side_from_names("rear-right", ["Rear Lamp LH"] * 16 + ["Rear Lamp RH"] * 17))   # CDS7190
        self.assertIsNone(phase_a.side_from_names("rear", ["Rear Lamp LH"] * 20))
        self.assertIsNone(phase_a.side_from_names("left-side", ["Door RH"] * 3))
        self.assertIsNone(phase_a.side_from_names(None, []))


if __name__ == "__main__":
    unittest.main()
