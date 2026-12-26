"""Canonical word order, geometry on rotated and cropped pages, and the passage resolver."""
import unittest

import fitz

import anchors
import app as server
from errors import ApiError


def page_data(draw, width=600, height=800, rotate=0, crop=None):
    doc = fitz.open()
    page = doc.new_page(width=width, height=height)
    draw(page)
    if crop:
        page.set_cropbox(fitz.Rect(crop))
    page.set_rotation(rotate)
    return doc, anchors.page_words(doc, 1)


def lines(*texts, x=60, y=100, step=30, size=12):
    def draw(page):
        for n, text in enumerate(texts):
            page.insert_text((x, y + n * step), text, fontsize=size)
    return draw


def code(callable_):
    try:
        callable_()
    except ApiError as err:
        return err.code
    return "OK"


class Geometry(unittest.TestCase):
    def assert_box_covers_ink(self, doc, data):
        """Every word box must land on the glyphs in the rendered image, within 1 CSS px."""
        pix = doc[0].get_pixmap(alpha=False)
        ink = [(x, y) for y in range(pix.height) for x in range(pix.width) if sum(pix.pixel(x, y)) < 600]
        boxes = [w["box"] for w in data["words"]]
        for x, y in ink:
            self.assertTrue(any(bx * pix.width - 1 <= x <= (bx + bw) * pix.width + 1
                                and by * pix.height - 1 <= y <= (by + bh) * pix.height + 1
                                for bx, by, bw, bh in boxes), (x, y))
        self.assertTrue(ink)

    def test_every_rotation_and_a_shifted_crop_match_the_render(self):
        for rotate in (0, 90, 180, 270):
            for crop in (None, (30, 40, 560, 700)):
                with self.subTest(rotate=rotate, crop=crop):
                    doc, data = page_data(lines("alpha beta gamma"), rotate=rotate, crop=crop)
                    self.assertEqual([w["text"] for w in data["words"]], ["alpha", "beta", "gamma"])
                    self.assert_box_covers_ink(doc, data)
                    geometry = anchors.geometry_for_range(data, 0, 2)
                    self.assertEqual(len(geometry["rects"]), 1, "one line stays one strip")

    def test_multiline_and_column_gaps_split_into_strips(self):
        _, data = page_data(lines("first line ends here", "second line starts here"))
        anchor = anchors.resolve_passage(data, "ends here second line")
        self.assertEqual(len(anchor["rects"]), 2)
        self.assertEqual(anchor["first_rect"], data["words"][anchor["startIdx"]]["box"])
        self.assertGreater(anchor["bbox"][3], anchor["rects"][0][3])
        _, columns = page_data(lambda p: (p.insert_text((60, 100), "left words"),
                                          p.insert_text((360, 100), "right words")))
        self.assertEqual(len(anchors.geometry_for_range(columns, 0, 3)["rects"]), 2)

    def test_region_limits_and_shapes(self):
        _, data = page_data(lines("alpha beta gamma"))
        self.assertEqual(anchors.validate_region(data, [0.5, 0.5, 0.2, 0.2]), [0.5, 0.5, 0.2, 0.2])
        for bad in ([0, 0, 0.001, 0.1], [0, 0, 0.9, 0.9], [0.9, 0.9, 0.2, 0.05], [0, 0, float("nan"), 0.1],
                    [0, 0, "0.1", 0.1], [True, 0, 0.1, 0.1]):
            self.assertEqual(code(lambda: anchors.validate_region(data, bad)), "INVALID_GEOMETRY", bad)
        rects = anchors.geometry_for_range(data, 0, 2)["rects"]
        underline = anchors.shape_segments("underline", rects, data)
        self.assertAlmostEqual(underline[0][1], rects[0][1] + rects[0][3] * 0.92, places=5)
        self.assertEqual(len(anchors.shape_segments("bracket", rects, data)), 3)
        self.assertEqual(anchors.shape_segments("box", rects, data), rects)
        self.assertEqual(code(lambda: anchors.shape_segments("path", rects, data)), "TYPE_NOT_ALLOWED")


class Resolver(unittest.TestCase):
    def setUp(self):
        _, self.data = page_data(lines("Tap a word to listen.", "Each word lights up, word by word.",
                                       "Numbers 2024 stay."))

    def test_ambiguity_is_never_guessed_and_context_narrows_it(self):
        with self.assertRaises(ApiError) as raised:
            anchors.resolve_passage(self.data, "word")
        err = raised.exception
        if True:
            self.assertEqual(err.code, "AMBIGUOUS_QUOTE")
            self.assertEqual(len(err.candidates), 3)
            self.assertEqual(err.count, 4)
        one = anchors.resolve_passage(self.data, "word", before="Each")
        self.assertEqual(self.data["words"][one["startIdx"]]["text"], "word")
        picked = err.candidates[0]
        chosen = anchors.resolve_passage(self.data, "word", picked["startIdx"], picked["endIdx"],
                                         page_fp=picked["page_fp"])
        self.assertEqual(chosen["startIdx"], picked["startIdx"])

    def test_wrong_range_stale_page_missing_words_and_bad_input(self):
        self.assertEqual(code(lambda: anchors.resolve_passage(self.data, "listen", 0, 0)), "SPAN_MISMATCH")
        self.assertEqual(code(lambda: anchors.resolve_passage(self.data, "listen", page_fp="0" * 32)), "STALE_PAGE")
        self.assertEqual(code(lambda: anchors.resolve_passage(self.data, "absent phrase")), "QUOTE_NOT_FOUND")
        self.assertEqual(code(lambda: anchors.resolve_passage(self.data, "  ")), "QUOTE_REQUIRED")
        self.assertEqual(code(lambda: anchors.resolve_passage(self.data, "ord")), "QUOTE_NOT_FOUND")
        _, blank = page_data(lambda p: p.draw_rect(fitz.Rect(10, 10, 90, 90), fill=(0, 0, 0)))
        self.assertEqual(code(lambda: anchors.resolve_passage(blank, "x")), "NO_TEXT")
        doc = fitz.open()
        doc.new_page()
        self.assertEqual(code(lambda: anchors.page_words(doc, 2)), "PAGE_OUT_OF_RANGE")

    def test_case_edge_punctuation_and_digit_forms(self):
        self.assertTrue(anchors.resolve_passage(self.data, "tap a WORD to listen"))
        self.assertTrue(anchors.resolve_passage(self.data, "numbers ٢٠٢٤ stay"))
        self.assertEqual(code(lambda: anchors.resolve_passage(self.data, "lights up word")), "QUOTE_NOT_FOUND")

    def test_arabic_vowel_marks_and_soft_hyphen(self):
        def made(*texts):
            return {"page": 1, "page_fp": "x" * 32, "rotation": 0, "width": 600, "height": 800, "words": [
                {"i": n, "text": t, "block": 0, "line": 0, "box": [0.8 - n * 0.2, 0.1, 0.15, 0.02]}
                for n, t in enumerate(texts)]}
        data = made("القِرَاءَةُ", "الهادئة", "تســاعد", "٢٠٢٤")
        anchor = anchors.resolve_passage(data, "القراءة الهادئة")
        self.assertEqual((anchor["startIdx"], anchor["endIdx"]), (0, 1))
        self.assertIn("\u064e", anchor["quote"], "stored spelling keeps the original marks")
        self.assertEqual(anchors.resolve_passage(data, "تساعد 2024")["startIdx"], 2)
        self.assertEqual(code(lambda: anchors.resolve_passage(data, "القراءه الهادئه")), "QUOTE_NOT_FOUND")
        sample = fitz.open(stream=server._build_sample_pdf("ar"), filetype="pdf")
        page = anchors.page_words(sample, 1)
        wanted = anchors.join_extracted_tokens([w["text"] for w in page["words"][4:8]])
        found = anchors.resolve_passage(page, wanted)
        self.assertEqual((found["startIdx"], found["endIdx"]), (4, 7))
        self.assertGreater(found["first_rect"][0], found["bbox"][0], "first logical word sits at the right")
        words = [{"i": 0, "text": "infor\u00ad", "block": 0, "line": 0, "box": [0.1, 0.1, 0.1, 0.02]},
                 {"i": 1, "text": "mation", "block": 0, "line": 1, "box": [0.1, 0.2, 0.1, 0.02]},
                 {"i": 2, "text": "well-known", "block": 0, "line": 1, "box": [0.3, 0.2, 0.1, 0.02]}]
        data = {"page": 1, "page_fp": "x" * 32, "rotation": 0, "width": 600, "height": 800, "words": words}
        self.assertEqual(anchors.resolve_passage(data, "information")["endIdx"], 1)
        self.assertEqual(code(lambda: anchors.resolve_passage(data, "wellknown")), "QUOTE_NOT_FOUND")


class Parity(unittest.TestCase):
    def test_indices_match_what_extract_returns(self):
        pdf = server._build_sample_pdf("en"), server._build_sample_pdf("ar")
        for data in pdf:
            _, pages = server._parse_pdf(data)
            doc = fitz.open(stream=data, filetype="pdf")
            for number, page in enumerate(pages, 1):
                self.assertEqual([w["text"] for w in anchors.page_words(doc, number)["words"]],
                                 [w["text"] for w in page["words"]])

    def test_cache_stays_within_its_budget(self):
        cache = anchors.PageWordCache(max_bytes=4000)
        _, data = page_data(lines("alpha beta gamma"))
        for n in range(50):
            cache.put(n, data)
        self.assertLessEqual(cache.used, 4000)
        self.assertIsNone(cache.get(0))
        self.assertIsNotNone(cache.get(49))


if __name__ == "__main__":
    unittest.main()
