"""Regression tests for Step 1: trustworthy, reversible clean-audio filters & EN/AR trust surface.

Guards against the exact real-world PDF failure modes documented in the product review:
1. Word-level running header/footer skipping deleting common words ("the", "of", "في") in body text.
2. Blanket bottom-12% (relY >= 0.88) cutoff clipping 2-column empirical paper results.
3. Numbered agenda items (e.g. "19. ...") near the bottom of Arabic reports being mistaken for footnotes.
4. Right-column "References" headings clipping left-column body text below the same y coordinate.
5. Irreversible skips (must support per-span restore and "Read everything" literal replay).
6. Missing deterministic EN/AR Privacy, Terms & Help surface before upload.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parent.parent
import sys
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app as mnfz_app  # noqa: E402


def _build_two_column_paper_pdf() -> bytes:
    """Create a 5-page two-column English empirical paper reaching y=0.91 with headers, page numbers,
    a small-font footnote, an inline [12] citation, and a right-column References section on page 5."""
    doc = fitz.open()
    w, h = 595.0, 842.0  # A4
    for pno in range(1, 6):
        page = doc.new_page(width=w, height=h)
        # Running header strictly in top margin (y ~ 26 / 842 = 0.031)
        page.insert_text((50, 28), "Journal of Empirical NLP - Vol 12", fontsize=9)
        # Standalone page number strictly in bottom margin (y ~ 822 / 842 = 0.976)
        page.insert_text((292, 822), str(pno), fontsize=9)

        # Left column body text (x=45..280) reaching y=766 (relY = 0.910!)
        left_lines = [
            f"Left column result paragraph on page {pno} of the study.",
            "The model achieves strong empirical accuracy in the benchmark [12].",
            "Furthermore, the error analysis confirms that the of-clause remains intact.",
            "Bottom left body sentence at ninety-one percent page height must play.",
        ]
        left_ys = [110, 320, 560, 766]
        for y, txt in zip(left_ys, left_lines):
            page.insert_text((45, y), txt, fontsize=11)

        # Right column body text (x=315..555)
        if pno < 5:
            right_lines = [
                f"Right column discussion on page {pno} covering experimental setup.",
                "All tables and ablation metrics remain audible for students.",
                "Bottom right empirical conclusion at ninety percent page height.",
            ]
            right_ys = [110, 420, 758]
            for y, txt in zip(right_ys, right_lines):
                page.insert_text((315, y), txt, fontsize=11)
            # Genuine tiny footnote at y=792 (relY=0.94 is inside outer margin; put at y=735..745?
            # Put footnote at y=732 -> relY=0.87 (bottom 15%, font size 7.5pt vs 11pt body -> ratio ~0.68)
            if pno == 2:
                page.insert_text((315, 732), "* Footnote clarification printed in tiny text.", fontsize=7.5)
        else:
            # Page 5: Right column starts References at y=420 while left column STILL has body at y=560 & 766
            page.insert_text((315, 110), "Final concluding sentence before bibliography.", fontsize=11)
            page.insert_text((315, 420), "References", fontsize=11)
            page.insert_text((315, 450), "Smith, J. 2024. Deep Reading Systems.", fontsize=10)
            page.insert_text((315, 470), "Al-Mansoor, R. 2025. Bilingual Speech.", fontsize=10)

    data = doc.tobytes()
    doc.close()
    return data


def _build_arabic_agenda_pdf() -> bytes:
    """Create a 5-page document with repeated running header and numbered agenda items (18., 19., 20.)
    near the bottom of the page (relY = 0.82..0.90) that must NOT be misclassified as footnotes."""
    doc = fitz.open()
    w, h = 595.0, 842.0
    # Use a font that supports Arabic if available, otherwise test Latin+Arabic-style numbered agenda items
    # (PyMuPDF's insert_htmlbox handles Arabic shaping cleanly using built-in Noto fallback when available,
    # and we also include standard ASCII + Arabic text so extraction is deterministic on every OS).
    for pno in range(1, 6):
        page = doc.new_page(width=w, height=h)
        # Running header in outer top margin
        page.insert_text((50, 26), "WHO Executive Board - Provisional Agenda", fontsize=9)
        # Standalone page number in outer bottom margin
        page.insert_text((290, 822), f"Page {pno}", fontsize=9)

        # Body & numbered agenda items deep in the lower quarter (y = 700..762 -> relY = 0.83..0.905)
        page.insert_text((50, 140), f"Agenda section {pno} main briefing for committee delegates.", fontsize=11)
        page.insert_text((50, 700), "18. Review of regional maternal health targets and funding.", fontsize=11)
        page.insert_text((50, 730), "19. Implementation progress on primary care staffing plans.", fontsize=11)
        page.insert_text((50, 762), "20. Adoption of the provisional work programme for next year.", fontsize=11)

    data = doc.tobytes()
    doc.close()
    return data


def _run_client_skip_map(page_data: dict, page_num: int, skip_footers: bool = True,
                         read_everything: bool = False, restored_spans: list[str] | None = None) -> dict[int, dict]:
    """Execute the REAL computePageSkipMap() function from index.html inside Node.js."""
    node_bin = shutil.which("node")
    if not node_bin:
        raise unittest.SkipTest("node is required to execute client-side computePageSkipMap tests")

    html = (ROOT / "index.html").read_text(encoding="utf-8")
    m = re.search(r"(function computePageSkipMap\(pageData, pageNum\) \{[\s\S]*?\n\})", html)
    assert m, "Could not locate computePageSkipMap in index.html"
    fn_src = m.group(1)

    harness = f"""
const accessPrefs = {{ skipFooters: {json.dumps(skip_footers)}, readEverything: {json.dumps(read_everything)} }};
const _restoredSkipSpans = new Set({json.dumps(restored_spans or [])});
{fn_src}
const pageData = JSON.parse(process.argv[1]);
const pageNum = Number(process.argv[2]);
// Mimic loadPDF marking _serverSkip and _serverReason
pageData.words.forEach(w => {{
    w._serverSkip = !!w.skip;
    w._serverReason = w.skip_reason || '';
}});
const res = computePageSkipMap(pageData, pageNum);
const obj = {{}};
for (const [k, v] of res.entries()) obj[String(k)] = v;
process.stdout.write(JSON.stringify(obj));
"""
    proc = subprocess.run(
        [node_bin, "-e", harness, json.dumps(page_data), str(page_num)],
        capture_output=True,
        text=True,
        check=True,
    )
    raw = json.loads(proc.stdout)
    return {int(k): v for k, v in raw.items()}


class TestCleanAudioFilters(unittest.TestCase):
    def test_two_column_paper_preserves_body_and_tags_reasons(self):
        pdf_bytes = _build_two_column_paper_pdf()
        total_pages, pages = mnfz_app._parse_pdf(pdf_bytes)
        self.assertEqual(total_pages, 5)

        # Page 2 checks: server-side + client-side
        p2 = pages[1]
        # Verify server never clips body words (including common words like "the", "of")
        body_words_p2 = [
            w for w in p2["words"]
            if w["text"].lower() in ("bottom", "ninety-one", "empirical", "intact.", "the", "of")
            and 80 < w["y0"] < 785
        ]
        self.assertGreater(len(body_words_p2), 4)
        for w in body_words_p2:
            self.assertFalse(w["skip"], f"Server wrongly skipped body word: {w}")

        # Running header & page number MUST be flagged with reason codes on server
        header_words = [w for w in p2["words"] if w["y0"] < 50]
        self.assertTrue(header_words, "Expected running header words on page 2")
        self.assertTrue(all(w["skip"] and w["skip_reason"] == "running_header" for w in header_words))

        pnum_words = [w for w in p2["words"] if w["y1"] > 800]
        self.assertTrue(pnum_words, "Expected page number word on page 2")
        self.assertTrue(all(w["skip"] and w["skip_reason"] == "page_number" for w in pnum_words))

        # Client-side computePageSkipMap with Clean Academic Audio ON
        skip_map_p2 = _run_client_skip_map(p2, page_num=2, skip_footers=True, read_everything=False)
        for idx, w in enumerate(p2["words"]):
            txt = w["text"]
            if txt in ("Bottom", "ninety-one", "audible", "conclusion", "intact."):
                self.assertNotIn(idx, skip_map_p2, f"Client wrongly clipped body word '{txt}' at y={w['y0']}")
            if txt == "[12]." or txt == "[12]":
                # Bracketed citation token (note: if punctuation attached, check standalone token below)
                pass
            if txt == "clarification":
                self.assertIn(idx, skip_map_p2, "Expected tiny footnote word 'clarification' to be skipped")
                self.assertEqual(skip_map_p2[idx]["reason"], "footnote")

        # Read Everything (Literal Replay) must bypass ALL skips (server + client)
        literal_map = _run_client_skip_map(p2, page_num=2, skip_footers=True, read_everything=True)
        self.assertEqual(literal_map, {}, "Read Everything must return zero skipped words")

        # Per-span restore must un-skip ONLY the restored span
        header_idx = next(i for i, w in enumerate(p2["words"]) if w["y0"] < 50)
        header_span_id = skip_map_p2[header_idx]["spanId"]
        restored_map = _run_client_skip_map(
            p2, page_num=2, skip_footers=True, read_everything=False,
            restored_spans=[f"2:{header_span_id}"],
        )
        self.assertNotIn(header_idx, restored_map, "Restored header span should no longer be skipped")
        # Footnote span must remain skipped
        fn_idx = next(i for i, w in enumerate(p2["words"]) if w["text"] == "clarification")
        self.assertIn(fn_idx, restored_map, "Unrelated footnote span should stay skipped")

    def test_two_column_right_references_does_not_clip_left_column_body(self):
        pdf_bytes = _build_two_column_paper_pdf()
        _, pages = mnfz_app._parse_pdf(pdf_bytes)
        p5 = pages[4]
        skip_map_p5 = _run_client_skip_map(p5, page_num=5, skip_footers=True, read_everything=False)

        # Left column body text at y=560 & y=766 MUST NOT be skipped even though "References" is at y=420 in right col
        for idx, w in enumerate(p5["words"]):
            if w["text"] in ("intact.", "ninety-one", "Bottom", "play."):
                self.assertNotIn(
                    idx, skip_map_p5,
                    f"Right-column References wrongly clipped left-column body word '{w['text']}' at x={w['x0']}, y={w['y0']}",
                )
        # Right column References entries MUST be tagged as 'references'
        smith_idx = next(i for i, w in enumerate(p5["words"]) if w["text"] == "Smith,")
        self.assertIn(smith_idx, skip_map_p5)
        self.assertEqual(skip_map_p5[smith_idx]["reason"], "references")

    def test_numbered_agenda_items_near_bottom_are_never_clipped(self):
        pdf_bytes = _build_arabic_agenda_pdf()
        total_pages, pages = mnfz_app._parse_pdf(pdf_bytes)
        self.assertEqual(total_pages, 5)
        p3 = pages[2]

        skip_map_p3 = _run_client_skip_map(p3, page_num=3, skip_footers=True, read_everything=False)
        for idx, w in enumerate(p3["words"]):
            if w["text"] in ("18.", "19.", "20.", "Implementation", "maternal", "Adoption"):
                self.assertNotIn(
                    idx, skip_map_p3,
                    f"Numbered agenda item word '{w['text']}' at y={w['y0']} was wrongly clipped!",
                )

        # Running header & "Page 3" footer SHOULD be skipped cleanly
        who_idx = next(i for i, w in enumerate(p3["words"]) if w["text"] == "WHO")
        self.assertIn(who_idx, skip_map_p3)
        self.assertEqual(skip_map_p3[who_idx]["reason"], "running_header")

    def test_inline_bracketed_citation_and_url_skipped_with_citation_reason(self):
        fake_page = {
            "width": 595,
            "height": 842,
            "words": [
                {"text": "Results", "x0": 50, "y0": 200, "x1": 90, "y1": 212, "block": 0, "line": 0, "skip": False, "font_ratio": 1.0},
                {"text": "[12]", "x0": 95, "y0": 200, "x1": 115, "y1": 212, "block": 0, "line": 0, "skip": False, "font_ratio": 1.0},
                {"text": "see", "x0": 120, "y0": 200, "x1": 140, "y1": 212, "block": 0, "line": 0, "skip": False, "font_ratio": 1.0},
                {"text": "https://example.org/paper", "x0": 145, "y0": 200, "x1": 260, "y1": 212, "block": 0, "line": 0, "skip": False, "font_ratio": 1.0},
                {"text": "now.", "x0": 265, "y0": 200, "x1": 290, "y1": 212, "block": 0, "line": 0, "skip": False, "font_ratio": 1.0},
            ],
        }
        skip_map = _run_client_skip_map(fake_page, page_num=1, skip_footers=True, read_everything=False)
        self.assertNotIn(0, skip_map)
        self.assertEqual(skip_map[1]["reason"], "citation")
        self.assertNotIn(2, skip_map)
        self.assertEqual(skip_map[3]["reason"], "citation")
        self.assertNotIn(4, skip_map)

    def test_index_html_has_reversible_controls_and_trust_surface(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        # Ensure the old destructive blanket cutoff is permanently gone
        self.assertNotIn("if (relY >= 0.88) return true;", html)
        # Ensure Step 1 reversible UI + deterministic EN/AR trust surface exist
        for marker in (
            'id="preUploadNotice"',
            'id="homeTrustFooter"',
            'id="trustModalOverlay"',
            'id="trustTab_privacy"',
            'id="trustTab_terms"',
            'id="trustTab_help"',
            'id="skippedModalOverlay"',
            'id="skippedCountPill"',
            'id="accessReadEverything"',
            'id="accessSkippedBtn"',
            'id="accessTrustBtn"',
            'function restoreSkippedSpan(',
            'function restoreAllSkippedOnPage(',
            'function openTrustModal(',
            'الوضع السحابي: تُعالَج ملفات PDF على خوادم منفذ',
            'Cloud mode: PDFs are extracted on Mnfz servers',
        ):
            self.assertIn(marker, html, f"Missing Step 1 UI marker in index.html: {marker}")

    def test_arabic_presentation_forms_normalize_and_sample_pdf_is_clean(self):
        # Arabic Presentation Forms-B (commonly emitted by Arabic PDFs) must normalize to standard Arabic
        raw_pres = "ﻣﺮﺣﺒﺎ ﺑﻚ ﻓﻲ ﻣﻨﻔﺬ ﻻ"
        cleaned = mnfz_app.clean_extracted_text(raw_pres)
        self.assertEqual(cleaned, "مرحبا بك في منفذ لا")
        # Built-in Arabic sample PDF must extract cleanly without Presentation Forms or U+01C4 corruption
        mnfz_app._SAMPLE_PDF_CACHE.pop("ar", None)
        ar_pdf = mnfz_app._build_sample_pdf("ar")
        total, pages = mnfz_app._parse_pdf(ar_pdf)
        self.assertEqual(total, 1)
        ar_text = pages[0]["text"]
        self.assertIn("منفذ", ar_text)
        bad = [ch for ch in ar_text if (0x0100 <= ord(ch) <= 0x02FF) or (0xFB50 <= ord(ch) <= 0xFEFF)]
        self.assertEqual(bad, [], f"Arabic sample PDF contained corrupted/presentation chars: {bad[:10]}")
        # If TinyVoca is installed locally, confirm Presentation Forms synthesize at 24 kHz in <10s (not Piper fallback!)
        import tinyvoca_voice, tempfile, wave
        if tinyvoca_voice.is_available():
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                out_path = tmp.name
            try:
                tinyvoca_voice.synthesize(raw_pres, "tiny-voca-a000", out_path)
                with wave.open(out_path, "rb") as wf:
                    self.assertEqual(wf.getframerate(), 24000)
                    dur = wf.getnframes() / wf.getframerate()
                    self.assertGreater(dur, 0.5)
                    self.assertLess(dur, 8.0)
            finally:
                if os.path.exists(out_path):
                    os.unlink(out_path)

    def test_disk_backed_pdf_render_cache_survives_ram_eviction_with_owner_isolation(self):
        import hashlib, tempfile
        pdf_bytes = _build_two_column_paper_pdf()
        doc_id = hashlib.sha256(pdf_bytes).hexdigest()
        old_dir = mnfz_app._PDF_DISK_CACHE_DIR
        with tempfile.TemporaryDirectory() as tmpdir:
            mnfz_app._PDF_DISK_CACHE_DIR = tmpdir
            try:
                mnfz_app.remember_pdf_for_render(doc_id, pdf_bytes, owner="sess_owner_a")
                # Simulate container restart / RAM eviction
                with mnfz_app._PDF_RENDER_CACHE_LOCK:
                    mnfz_app._PDF_RENDER_CACHE.pop(doc_id, None)
                # Another user must still be blocked
                self.assertIsNone(mnfz_app.cached_pdf_for_render(doc_id, "sess_other_user"))
                # Original owner reloads seamlessly from disk
                entry = mnfz_app.cached_pdf_for_render(doc_id, "sess_owner_a")
                self.assertIsNotNone(entry)
                self.assertEqual(entry["bytes"], pdf_bytes)
            finally:
                mnfz_app._PDF_DISK_CACHE_DIR = old_dir
                with mnfz_app._PDF_RENDER_CACHE_LOCK:
                    mnfz_app._PDF_RENDER_CACHE.pop(doc_id, None)


if __name__ == "__main__":
    unittest.main()
