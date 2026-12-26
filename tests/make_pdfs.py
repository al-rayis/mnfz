"""Synthetic test documents, generated locally.

    .venv311/bin/python tests/make_pdfs.py <outdir>
"""
import pathlib
import sys

import fitz

EN = "Calm reading keeps the page first and every note tied to exact words on it".split()
AR = "القراءة الهادئة تضع الصفحة أولا وتربط كل ملاحظة بكلمات محددة".split()
ARABIC_FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"


def build(pages: int, bilingual: bool = False) -> bytes:
    doc = fitz.open()
    for n in range(1, pages + 1):
        page = doc.new_page(width=420, height=595)
        page.insert_text((40, 40), f"Chapter {(n - 1) // 20 + 1} page {n}", fontsize=12)
        for row in range(22):
            words = [EN[(n + row + i) % len(EN)] for i in range(7)]
            page.insert_text((40, 72 + row * 22), " ".join(words), fontsize=11)
        if bilingual and n % 2 == 0 and pathlib.Path(ARABIC_FONT).exists():
            writer = fitz.TextWriter(page.rect)
            font = fitz.Font(fontfile=ARABIC_FONT)
            for row in range(3):
                writer.append((380, 540 + row * 16), " ".join(AR[(n + row + i) % len(AR)] for i in range(5)),
                              font=font, fontsize=11, right_to_left=1)
            writer.write_text(page)
    doc.set_toc([[1, f"Chapter {i + 1}", i * 20 + 1] for i in range((pages + 19) // 20)])
    doc.subset_fonts()
    data = doc.tobytes(deflate=True, garbage=3)
    doc.close()
    return data


def build_turned() -> bytes:
    """Page 1 rotated 90, page 2 rotated 180, page 3 rotated 270, page 4 cropped."""
    doc = fitz.open()
    for n in range(4):
        page = doc.new_page(width=420, height=595)
        for row in range(14):
            page.insert_text((60, 80 + row * 24), " ".join(EN[(n + row + i) % len(EN)] for i in range(6)), fontsize=11)
        if n < 3:
            page.set_rotation((90, 180, 270)[n])
        else:
            page.set_cropbox(fitz.Rect(30, 40, 400, 560))
    data = doc.tobytes(deflate=True, garbage=3)
    doc.close()
    return data


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    (out / "bilingual-220.pdf").write_bytes(build(220, bilingual=True))
    (out / "annotated-320.pdf").write_bytes(build(320))
    (out / "turned.pdf").write_bytes(build_turned())
    print(*(f"{p.name} {p.stat().st_size}" for p in sorted(out.glob("*.pdf"))), sep="\n")
