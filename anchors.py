"""Canonical page words, page-relative geometry and the passage resolver.

Pure: PyMuPDF only, no web framework, no database. `/extract`, the reader and
every write path use the same word order, so an index means one word everywhere.
"""
from __future__ import annotations

import hashlib
import re
import threading
import unicodedata
from collections import OrderedDict

from errors import ApiError

ANCHOR_VERSION = 1
_BIDI_CONTROL_RE = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
_NO_SPACE_BEFORE = set("،؛؟!,.:)]}»…٪%")
_NO_SPACE_AFTER = set("([{«")
_ALEFS = frozenset("اأإآ")
_LAM_ALEF_CANDIDATE = re.compile("[اأإآ]ل")
_MARKS = re.compile("[\u0640\u064b-\u065f\u0670\u06d6-\u06ed]")   # tatweel and optional vowel marks
_SOFT_HYPHEN = "\u00ad"


# ── Text cleanup (moved from app.py, unchanged) ──────────────────────────────

def normalize_arabic_text(text: str) -> str:
    """Convert Arabic Presentation Forms into standard letters."""
    if not text:
        return ""
    if not any((0xFB50 <= ord(c) <= 0xFDFF) or (0xFE70 <= ord(c) <= 0xFEFF) for c in text):
        return unicodedata.normalize("NFC", text)
    out = [unicodedata.normalize("NFKC", c)
           if (0xFB50 <= ord(c) <= 0xFDFF) or (0xFE70 <= ord(c) <= 0xFEFF) else c for c in text]
    return unicodedata.normalize("NFC", "".join(out))


def clean_extracted_text(text: str) -> str:
    return _BIDI_CONTROL_RE.sub("", normalize_arabic_text(text or "")).strip()


def join_extracted_tokens(tokens: list[str]) -> str:
    cleaned = [t for t in (clean_extracted_text(t) for t in tokens) if t]
    if not cleaned:
        return ""
    out = cleaned[0]
    for token in cleaned[1:]:
        out += token if token[0] in _NO_SPACE_BEFORE or out[-1] in _NO_SPACE_AFTER else " " + token
    return out


# ── Extraction ───────────────────────────────────────────────────────────────

def _is_reversed_lam_alef(alef: dict, lam: dict) -> bool:
    ax0, _, ax1, _ = alef["bbox"]
    return (alef["c"] in _ALEFS and lam["c"] == "ل"
            and ax1 - ax0 < 0.01 and abs(ax0 - lam["bbox"][2]) < 0.5)


def _fix_reversed_lam_alef(page, textpage, words: list) -> list:
    """Some fonts map the لا ligature to its letters in reverse; swap them back."""
    candidates = [i for i, w in enumerate(words) if _LAM_ALEF_CANDIDATE.search(w[4])]
    if not candidates:
        return words
    lines = {}
    for block in page.get_text("rawdict", textpage=textpage)["blocks"]:
        for line_no, line in enumerate(block.get("lines", ())):
            lines[(block["number"], line_no)] = [c for s in line["spans"] for c in s["chars"]]
    fixed = list(words)
    for i in candidates:
        x0, y0, x1, y1, text, block_no, line_no = words[i][:7]
        chars = [c for c in lines.get((block_no, line_no), ())
                 if not c["c"].isspace()
                 and x0 - 0.01 <= (c["bbox"][0] + c["bbox"][2]) / 2 <= x1 + 0.01
                 and y0 - 0.01 <= (c["bbox"][1] + c["bbox"][3]) / 2 <= y1 + 0.01]
        if "".join(c["c"] for c in chars) != text:
            continue
        out, j = list(text), 0
        while j < len(chars) - 1:
            if _is_reversed_lam_alef(chars[j], chars[j + 1]):
                out[j], out[j + 1] = out[j + 1], out[j]
                j += 2
            else:
                j += 1
        if out != list(text):
            fixed[i] = (*words[i][:4], "".join(out), *words[i][5:])
    return fixed


def page_tuples(doc, index: int, fix=None) -> tuple[list, float, float]:
    """PyMuPDF word tuples in *displayed* page space (rotation and crop applied once)."""
    import fitz
    page = doc[index]
    textpage = page.get_textpage(flags=fitz.TEXTFLAGS_WORDS)
    words = (fix or _fix_reversed_lam_alef)(page, textpage, page.get_text("words", textpage=textpage))
    if page.rotation:
        matrix = page.rotation_matrix
        words = [(*(fitz.Rect(w[:4]) * matrix).normalize(), *w[4:]) for w in words]
    return words, page.rect.width, page.rect.height


def order_words(tuples: list) -> list[dict]:
    """The single word order: clean, drop empties, then block/line/word."""
    out = []
    for idx, w in enumerate(tuples):
        text = clean_extracted_text(w[4])
        if text:
            out.append({"x0": w[0], "y0": w[1], "x1": w[2], "y1": w[3], "text": text,
                        "block": int(w[5]) if len(w) > 5 else 0,
                        "line": int(w[6]) if len(w) > 6 else 0,
                        "word": int(w[7]) if len(w) > 7 else idx})
    out.sort(key=lambda w: (w["block"], w["line"], w["word"], round(w["y0"], 3), round(w["x0"], 3)))
    return out


def page_words(doc, page_num: int) -> dict:
    """Page is 1-based. Boxes are [x, y, width, height] fractions of the displayed page."""
    if not isinstance(page_num, int) or page_num < 1 or page_num > len(doc):
        raise ApiError("PAGE_OUT_OF_RANGE")
    tuples, width, height = page_tuples(doc, page_num - 1)
    page = doc[page_num - 1]
    words = []
    for i, w in enumerate(order_words(tuples)):
        left, top = max(0.0, w["x0"]), max(0.0, w["y0"])
        right, bottom = min(width, w["x1"]), min(height, w["y1"])
        box = ([round(left / width, 6), round(top / height, 6), round((right - left) / width, 6),
                round((bottom - top) / height, 6)] if right > left and bottom > top else None)
        words.append({"i": i, "text": w["text"], "block": w["block"], "line": w["line"], "box": box})
    crop = [round(v, 3) for v in page.cropbox]
    fingerprint = hashlib.sha256(repr((ANCHOR_VERSION, page.rotation, crop, round(width, 3), round(height, 3),
                                       [(w["text"], w["box"]) for w in words])).encode("utf-8")).hexdigest()[:32]
    return {"v": ANCHOR_VERSION, "page": page_num, "pages": len(doc), "width": width, "height": height,
            "rotation": page.rotation, "crop": crop, "page_fp": fingerprint, "words": words}


class PageWordCache:
    """Small LRU so repeated resolves do not reparse a page. Bounded by estimated bytes."""

    def __init__(self, max_bytes: int = 16 * 1024 * 1024):
        self.max_bytes, self.used = max_bytes, 0
        self._items: OrderedDict = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            item = self._items.get(key)
            if item:
                self._items.move_to_end(key)
                return item[0]
        return None

    def put(self, key, data: dict) -> None:
        size = 600 + sum(350 + 2 * len(w["text"]) for w in data["words"])
        if size > self.max_bytes:
            return
        with self._lock:
            if key in self._items:
                self.used -= self._items.pop(key)[1]
            self._items[key] = (data, size)
            self.used += size
            while self.used > self.max_bytes:
                self.used -= self._items.popitem(last=False)[1][1]


# ── Geometry ─────────────────────────────────────────────────────────────────

def _union(boxes: list[list[float]]) -> list[float]:
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    right, bottom = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    return [round(left, 6), round(top, 6), round(right - left, 6), round(bottom - top, 6)]


def geometry_for_range(page_data: dict, start_idx: int, end_idx: int) -> dict:
    words = page_data["words"]
    if not 0 <= start_idx <= end_idx < len(words):
        raise ApiError("SPAN_MISMATCH")
    chosen = [w for w in words[start_idx:end_idx + 1] if w["box"]]
    if not chosen:
        raise ApiError("INVALID_GEOMETRY")
    # Rotated pages run text vertically: measure gaps along the text direction.
    axis = 1 if page_data["rotation"] in (90, 270) else 0
    extents = sorted(w["box"][3 - axis] for w in chosen)     # line thickness
    median = extents[len(extents) // 2]
    scale = (page_data["width"], page_data["height"])
    max_gap = 1.5 * median * scale[1 - axis] / scale[axis]
    runs: list[list[dict]] = [[chosen[0]]]
    for prev, word in zip(chosen, chosen[1:]):
        a, b = prev["box"], word["box"]
        gap = max(b[axis] - (a[axis] + a[axis + 2]), a[axis] - (b[axis] + b[axis + 2]))
        same_line = (prev["block"], prev["line"]) == (word["block"], word["line"])
        if same_line and word["i"] == prev["i"] + 1 and gap <= max_gap:
            runs[-1].append(word)
        else:
            runs.append([word])
    rects = [_union([w["box"] for w in run]) for run in runs]
    return {"bbox": _union(rects), "rects": rects, "first_rect": list(chosen[0]["box"])}


def validate_region(page_data: dict, bbox) -> list[float]:
    """A reader-selected rectangle on a figure or scan."""
    if (not isinstance(bbox, (list, tuple)) or len(bbox) != 4
            or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in bbox)):
        raise ApiError("INVALID_GEOMETRY")
    x, y, w, h = (float(v) for v in bbox)
    if not all(v == v and abs(v) != float("inf") for v in (x, y, w, h)):
        raise ApiError("INVALID_GEOMETRY")
    if w < 0.005 or h < 0.005 or w * h > 0.20 or x < 0 or y < 0 or x + w > 1.000001 or y + h > 1.000001:
        raise ApiError("INVALID_GEOMETRY")
    inside = sum(1 for word in page_data["words"] if word["box"]
                 and word["box"][0] < x + w and word["box"][0] + word["box"][2] > x
                 and word["box"][1] < y + h and word["box"][1] + word["box"][3] > y)
    if inside > 40:
        raise ApiError("INVALID_GEOMETRY", "That box covers a large amount of text. Mark the words instead.")
    return [round(x, 6), round(y, 6), round(w, 6), round(h, 6)]


def shape_segments(shape: str, rects: list[list[float]], page_data: dict) -> list:
    """Declarative segments in page fractions: lines [x1,y1,x2,y2] or one box [x,y,w,h]."""
    if shape == "underline":
        return [[r[0], round(r[1] + r[3] * 0.92, 6), round(r[0] + r[2], 6), round(r[1] + r[3] * 0.92, 6)]
                for r in rects]
    if shape == "box":
        return [list(r) for r in rects]
    if shape == "bracket":
        x, y, w, h = _union(rects)
        others = [word["box"] for word in page_data["words"] if word["box"]
                  and word["box"][1] < y + h and word["box"][1] + word["box"][3] > y]
        for edge, cap in ((x - 0.015, 0.008), (x + w + 0.015, -0.008)):
            if 0.002 <= edge <= 0.998 and not any(b[0] - 0.002 <= edge <= b[0] + b[2] + 0.002 for b in others):
                e, c = round(edge, 6), round(edge + cap, 6)
                return [[e, y, e, round(y + h, 6)], [e, y, c, y],
                        [e, round(y + h, 6), c, round(y + h, 6)]]
        return []        # no clear lane: the reader gets a numbered tab instead
    raise ApiError("TYPE_NOT_ALLOWED")


# ── Passage resolver ─────────────────────────────────────────────────────────

def _key(text: str, loose: bool = False) -> str:
    text = _BIDI_CONTROL_RE.sub("", unicodedata.normalize("NFC", text))
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() and unicodedata.decimal(c, None) is not None else c
                   for c in text).casefold()
    if loose:
        text = _MARKS.sub("", text)
    return text.strip()


def _stream(words: list[dict], loose: bool) -> tuple[str, dict[int, int], dict[int, int]]:
    """A match-only string plus maps from character offsets back to word indices."""
    text, starts, ends = "", {}, {}
    joined_hyphen = False
    for n, word in enumerate(words):
        token = _key(word["text"], loose)
        nxt = words[n + 1] if n + 1 < len(words) else None
        line_break = nxt is not None and (nxt["block"], nxt["line"]) != (word["block"], word["line"])
        soft = token.endswith(_SOFT_HYPHEN) and line_break        # reversible: only at a line break
        token = token.replace(_SOFT_HYPHEN, "")
        if not token:
            continue
        if text and not joined_hyphen and not (token[0] in _NO_SPACE_BEFORE or text[-1] in _NO_SPACE_AFTER):
            text += " "
        starts.setdefault(len(text), word["i"])
        text += token
        ends[len(text)] = word["i"]
        joined_hyphen = soft
    return text, starts, ends


def _query(text: str, loose: bool) -> str:
    tokens = [_key(t, loose).replace(_SOFT_HYPHEN, "") for t in text.split()]
    tokens = [t for t in tokens if t]
    if not tokens:
        return ""
    out = tokens[0]
    for token in tokens[1:]:
        out += token if token[0] in _NO_SPACE_BEFORE or out[-1] in _NO_SPACE_AFTER else " " + token
    return out


def _punct(chunk: str) -> bool:
    return all(unicodedata.category(c).startswith("P") for c in chunk)


def _occurrences(words: list[dict], quote: str, loose: bool) -> list[tuple[int, int]]:
    text, starts, ends = _stream(words, loose)
    needle = _query(quote, loose)
    if not needle:
        return []
    found, at = [], text.find(needle)
    while at >= 0:
        # Complete words only. Punctuation printed against the first or last word may be left out.
        head = text.rfind(" ", 0, at) + 1
        tail = text.find(" ", at + len(needle))
        tail = len(text) if tail < 0 else tail
        first = at if at in starts else head if head in starts and _punct(text[head:at]) else None
        stop = at + len(needle)
        last = stop if stop in ends else tail if tail in ends and _punct(text[stop:tail]) else None
        if first is not None and last is not None:
            found.append((starts[first], ends[last]))
        at = text.find(needle, at + 1)
    return found


def _context_ok(words, span, before: str, after: str, loose: bool) -> bool:
    start, end = span
    if before:
        left = _stream(words[max(0, start - 30):start], loose)[0]
        if not left.endswith(_query(before, loose)):
            return False
    if after:
        right = _stream(words[end + 1:end + 31], loose)[0]
        if not right.startswith(_query(after, loose)):
            return False
    return True


def excerpt(words: list[dict], start: int, end: int, pad: int = 0, limit: int = 160) -> str:
    text = join_extracted_tokens([w["text"] for w in words[max(0, start - pad):end + 1 + pad]])
    return text if len(text) <= limit else text[:limit - 1] + "…"


def resolve_passage(page_data: dict, quote: str, start_idx: int | None = None, end_idx: int | None = None,
                    before: str = "", after: str = "", page_fp: str | None = None) -> dict:
    """Return the one run of words this quote means, or fail. Never guesses."""
    quote = (quote or "").strip()
    if not quote:
        raise ApiError("QUOTE_REQUIRED")
    if len(quote) > 600 or len(before or "") > 80 or len(after or "") > 80 or (start_idx is None) != (end_idx is None):
        raise ApiError("INVALID_INPUT")
    if page_fp and page_fp != page_data["page_fp"]:
        raise ApiError("STALE_PAGE")
    words = page_data["words"]
    if not words:
        raise ApiError("NO_TEXT")
    matches, loose = [], False
    for loose in (False, True):       # second pass ignores optional Arabic vowel marks and tatweel
        matches = _occurrences(words, quote, loose)
        if matches:
            break
    if not matches:
        raise ApiError("QUOTE_NOT_FOUND")
    if start_idx is not None:
        if (start_idx, end_idx) not in matches or not _context_ok(words, (start_idx, end_idx), before, after, loose):
            raise ApiError("SPAN_MISMATCH")
        matches = [(start_idx, end_idx)]
    elif before or after:
        matches = [m for m in matches if _context_ok(words, m, before, after, loose)]
        if not matches:
            raise ApiError("QUOTE_NOT_FOUND")
    if len(matches) > 1:
        error = ApiError("AMBIGUOUS_QUOTE", candidates=[
            {"startIdx": s, "endIdx": e, "snippet": excerpt(words, s, e, pad=5), "page_fp": page_data["page_fp"]}
            for s, e in matches[:3]])
        error.count = len(matches)
        raise error
    start, end = matches[0]
    return {"page": page_data["page"], "startIdx": start, "endIdx": end,
            "quote": join_extracted_tokens([w["text"] for w in words[start:end + 1]]),
            "page_fp": page_data["page_fp"], "anchor_v": ANCHOR_VERSION,
            **geometry_for_range(page_data, start, end)}
