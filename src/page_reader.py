"""Read a newspaper PDF or photo and split it into articles.

    from page_reader import read_document
    articles, info = read_document("page.pdf")              # split each page into articles
    articles, info = read_document("photo.jpg", split=False)  # the whole file as one article

Text comes from the PDF's own text layer. A page without one (a scan) and any photo are read with OCR
(RapidOCR, which runs locally and needs no separate install).

Splitting a page into articles uses the layout, not the words:
  1. Lines set in much larger type than the body text are headlines; touching headline lines are joined.
  2. Each body line belongs to the nearest headline above it that covers it horizontally.
  3. Lines with no headline above them form one "untitled" piece per page.
  4. Pieces with fewer than MIN_WORDS words (captions, adverts, page furniture) are skipped.
Limits: an article continued on another page is read as two pieces, and a crooked or blurred photo reads poorly.
"""
import os
import re
import unicodedata

import numpy as np

PDF_EXT = (".pdf",)
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")
SUPPORTED = PDF_EXT + IMAGE_EXT

MIN_WORDS = 40          # shorter pieces are not treated as articles
HEADLINE_RATIO = 1.35   # a line this many times taller than the body text is a headline
HEADLINE_RATIO_OCR = 1.25  # OCR sizes are estimates, so the bar is lower (headlines measured >= 1.3, body <= 1.21)
MIN_PAGE_CHARS = 50     # a PDF page with less text than this is treated as a scan and OCR'd
OCR_DPI = 200           # resolution for rendering scanned PDF pages
OCR_MIN_SCORE = 0.5     # OCR lines below this confidence are ignored
MAX_IMAGE_SIDE = 4000   # larger photos are scaled down before OCR

_ocr_engine = None


def _ocr():
    global _ocr_engine
    if _ocr_engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr_engine = RapidOCR()
    return _ocr_engine


def _line(text, x0, y0, x1, y1, size):
    return {"text": text.strip(), "x0": float(x0), "y0": float(y0), "x1": float(x1), "y1": float(y1), "size": float(size)}


_word_cost = None


def _known(w):
    global _word_cost
    if _word_cost is None:
        import wordninja
        _word_cost = wordninja.DEFAULT_LANGUAGE_MODEL._wordcost
    return w.lower() in _word_cost


def _split_word(tok):
    """Split a run-together token ('thankedvoters') if it is not a word itself and splits into real words."""
    import wordninja
    if len(tok) < 6 or _known(tok):
        return tok
    parts = wordninja.split(tok)
    if len(parts) > 1 and "".join(parts) == tok and all(_known(p) and (len(p) > 1 or p.lower() in "ai") for p in parts):
        return " ".join(parts)
    return tok


def fix_ocr_text(text):
    """Repair OCR output: normalise full-width characters, add missing spaces after punctuation and between words."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"([,;:!?]|(?<![A-Z])\.)(?=[A-Za-z])", r"\1 ", text)
    return re.sub(r"[A-Za-z]+", lambda m: _split_word(m.group()), text)


def _ocr_lines(img):
    """img: BGR numpy array. Returns lines with an estimated type size.

    OCR gives no font size. Box height overstates it on lines with descenders; width per character overstates it
    on justified lines (OCR often drops the spaces). The smaller of the two, on the same scale, is used."""
    h, w = img.shape[:2]
    scale = min(1.0, MAX_IMAGE_SIDE / max(h, w))
    if scale < 1.0:
        import cv2
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    result, _ = _ocr()(img)
    found = [(np.array(box, dtype=float), text) for box, text, score in result or []
             if float(score) >= OCR_MIN_SCORE and text.strip()]
    # straighten a tilted photo: the long boxes' top edges give the page angle; rotate every box back by it
    long = [b for b, _ in found if b[1][0] - b[0][0] > 4 * (b[3][1] - b[0][1])]
    if long:
        angle = float(np.median([np.arctan2(b[1][1] - b[0][1], b[1][0] - b[0][0]) for b in long]))
        if abs(angle) > np.radians(0.2):
            c, s = np.cos(-angle), np.sin(-angle)
            rot = np.array([[c, -s], [s, c]])
            found = [(b @ rot.T, t) for b, t in found]
    lines = []
    for box, text in found:
        xs, ys = box[:, 0], box[:, 1]
        lines.append(_line(fix_ocr_text(text), xs.min(), ys.min(), xs.max(), ys.max(), ys.max() - ys.min()))
    if lines:
        height = np.array([l["size"] for l in lines])
        per_char = np.array([(l["x1"] - l["x0"]) / max(1, len(l["text"])) for l in lines])
        k = float(np.median(height / per_char))
        for l, s in zip(lines, np.minimum(height, k * per_char)):
            l["size"] = float(s)
    return lines


def _read_image(path):
    import cv2
    img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)  # fromfile copes with non-ASCII paths
    if img is None:
        raise ValueError("That image could not be opened.")
    return img


def _pdf_pages(path):
    """Yields (lines, used_ocr) for each page."""
    import pymupdf
    with pymupdf.open(path) as doc:
        for page in doc:
            lines = []
            for block in page.get_text("dict")["blocks"]:
                for ln in block.get("lines", []):
                    spans = [s for s in ln["spans"] if s["text"].strip()]
                    if not spans:
                        continue
                    text = " ".join(s["text"].strip() for s in spans)
                    size = max(s["size"] for s in spans)
                    x0, y0, x1, y1 = ln["bbox"]
                    lines.append(_line(text, x0, y0, x1, y1, size))
            if sum(len(l["text"]) for l in lines) >= MIN_PAGE_CHARS:
                yield lines, False
                continue
            pix = page.get_pixmap(dpi=OCR_DPI)
            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3][:, :, ::-1]
            yield _ocr_lines(np.ascontiguousarray(img)), True


def _join(lines):
    """Join lines into running text, mending words hyphenated across a line break."""
    out = ""
    for t in (l["text"] for l in lines):
        if out.endswith("-") and t[:1].islower():
            out = out[:-1] + t
        else:
            out = f"{out} {t}" if out else t
    return re.sub(r"\s+", " ", out).strip()


def _body_size(lines):
    """Type size of the body text: median line size, each line counted once per character."""
    sizes = np.repeat([l["size"] for l in lines], [max(1, len(l["text"])) for l in lines])
    return float(np.median(sizes))


def _reading_order(lines, body):
    """Sort lines column by column (left to right), top to bottom inside a column."""
    if not lines:
        return lines
    starts = sorted(l["x0"] for l in lines)
    cols, gap = [starts[0]], 3 * body
    for x in starts[1:]:
        if x - cols[-1] > gap:
            cols.append(x)
    col = lambda l: max(i for i, c in enumerate(cols) if l["x0"] >= c - 1e-6)
    return sorted(lines, key=lambda l: (col(l), l["y0"]))


def _is_headline(l, body, ratio=HEADLINE_RATIO):
    return l["size"] >= ratio * body and sum(c.isalpha() for c in l["text"]) >= 4


def split_page(lines, ocr=False):
    """Split one page's lines into articles: list of {"title", "text"}."""
    if not lines:
        return []
    body = _body_size(lines)
    ratio = HEADLINE_RATIO_OCR if ocr else HEADLINE_RATIO
    heads, rest = [], []
    for l in lines:
        (heads if _is_headline(l, body, ratio) else rest).append(l)

    # join headline lines that sit directly on top of each other
    groups = []
    for l in sorted(heads, key=lambda l: l["y0"]):
        for g in groups:
            last = g["lines"][-1]
            gap = l["y0"] - last["y1"]
            overlap = min(l["x1"], g["x1"]) - max(l["x0"], g["x0"])
            if -0.3 * l["size"] <= gap <= 0.9 * l["size"] and overlap > 0 and 0.75 <= l["size"] / last["size"] <= 1.33:
                g["lines"].append(l)
                g.update(x0=min(g["x0"], l["x0"]), x1=max(g["x1"], l["x1"]), y1=max(g["y1"], l["y1"]))
                break
        else:
            groups.append({"lines": [l], "x0": l["x0"], "x1": l["x1"], "y1": l["y1"], "body": []})

    orphans = []
    tol = 2 * body
    for l in rest:
        cx = (l["x0"] + l["x1"]) / 2
        above = [g for g in groups if g["y1"] <= l["y0"] + 0.5 * body and g["x0"] - tol <= cx <= g["x1"] + tol]
        if above:
            max(above, key=lambda g: g["y1"])["body"].append(l)
        else:
            orphans.append(l)

    articles = [{"title": _join(g["lines"]), "text": _join(_reading_order(g["body"], body))} for g in groups]
    if orphans:
        articles.append({"title": "", "text": _join(_reading_order(orphans, body))})
    return articles


def read_document(path, split=True, on_page=None):
    """Read a PDF or image. Returns (articles, info).

    on_page: optional callback(done, total) called after each page is read, for a progress bar.

    articles: list of {"title", "text", "page"} with at least MIN_WORDS words each (when split=True).
    info: {"pages", "ocr_pages", "skipped"} where skipped counts short pieces left out.
    """
    ext = os.path.splitext(path)[1].lower()
    if ext in PDF_EXT:
        import pymupdf
        with pymupdf.open(path) as doc:
            total = doc.page_count
        pages = []
        for page in _pdf_pages(path):
            pages.append(page)
            if on_page:
                on_page(len(pages), total)
    elif ext in IMAGE_EXT:
        pages = [(_ocr_lines(_read_image(path)), True)]
        if on_page:
            on_page(1, 1)
    else:
        raise ValueError(f"Unsupported file type: {ext}")
    info = {"pages": len(pages), "ocr_pages": sum(ocr for _, ocr in pages), "skipped": 0}

    if not split:
        all_lines = [l for lines, _ in pages for l in lines]
        if not all_lines:
            return [], info
        body = _body_size(all_lines)
        heads = [l for l in all_lines if _is_headline(l, body, HEADLINE_RATIO_OCR if info["ocr_pages"] else HEADLINE_RATIO)]
        title = max(heads, key=lambda l: l["size"])["text"] if heads else all_lines[0]["text"][:200]
        text = " ".join(_join(_reading_order(lines, body)) for lines, _ in pages if lines)
        return [{"title": title, "text": text, "page": 1}], info

    articles = []
    for n, (lines, ocr) in enumerate(pages, start=1):
        for a in split_page(lines, ocr):
            if len(a["text"].split()) >= MIN_WORDS:
                articles.append({**a, "page": n})
            else:
                info["skipped"] += 1
    return articles, info
