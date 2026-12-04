"""📸 Read text from photos: worksheets, handwritten notes, screenshots, whiteboards.

On a Mac it uses Apple's own text recognition (the same as Live Text in Photos), which
handles handwriting well and works offline. Elsewhere it uses RapidOCR (small, offline).
The needed package installs itself the first time (no admin).
"""

import io
import platform
import re
import subprocess
import sys

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".heic", ".heif", ".tif", ".tiff"}


class OCRError(Exception):
    pass


def _pip(pkg):
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", pkg], check=True)


def _pil(data, name):
    try:
        from PIL import Image
    except ImportError:
        _pip("pillow")
        from PIL import Image
    if name.lower().endswith((".heic", ".heif")):
        try:
            import pillow_heif
        except ImportError:
            _pip("pillow-heif")
            import pillow_heif
        pillow_heif.register_heif_opener()
    img = Image.open(io.BytesIO(data))
    img.load()
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    return img


def _lines_from_boxes(items):
    """[(text, x, y)] -> text in reading order (top to bottom, left to right)."""
    items.sort(key=lambda t: (round(t[2] / 18), t[1]))
    lines, row, last = [], [], None
    for text, x, y in items:
        if last is not None and abs(y - last) > 14:
            lines.append(" ".join(row))
            row = []
        row.append(text)
        last = y
    if row:
        lines.append(" ".join(row))
    return "\n".join(lines)


def _mac(img):
    try:
        from ocrmac import ocrmac
    except ImportError:
        _pip("ocrmac")
        from ocrmac import ocrmac
    res = ocrmac.OCR(img, recognition_level="accurate", language_preference=["en-US"]).recognize()
    # bbox is (x, y, w, h) with y measured from the bottom
    items = [(t, b[0] * 1000, (1 - b[1] - b[3]) * 1000) for t, conf, b in res if t.strip()]
    return _lines_from_boxes(items)


def _rapid(img):
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        _pip("rapidocr_onnxruntime")
        from rapidocr_onnxruntime import RapidOCR
    import numpy as np
    result, _ = RapidOCR()(np.array(img.convert("RGB")))
    items = [(_spaces(text), box[0][0], box[0][1]) for box, text, score in (result or []) if text.strip() and float(score) > 0.5]
    return _lines_from_boxes(items)


def _spaces(text):
    """RapidOCR sometimes drops the spaces in handwriting ("quiznexttuesday"): put them back."""
    if not re.search(r"[A-Za-z]{8,}", text):
        return text
    try:
        import wordninja
    except ImportError:
        try:
            _pip("wordninja")
            import wordninja
        except Exception:  # noqa: BLE001
            return text
    return re.sub(r"[A-Za-z]{8,}", lambda m: " ".join(wordninja.split(m.group(0))), text)


def read_image(name, data):
    """Text in a photo or screenshot."""
    img = _pil(data, name)
    img.thumbnail((2400, 2400))
    try:
        text = _mac(img) if platform.system() == "Darwin" else _rapid(img)
    except subprocess.CalledProcessError:
        raise OCRError("I couldn't install the text reader. Are you online? (Only needed the first time.)") from None
    except Exception as e:  # noqa: BLE001
        if platform.system() == "Darwin":  # Apple's reader failed: try the other one
            try:
                text = _rapid(img)
            except Exception:  # noqa: BLE001
                raise OCRError(f"I couldn't read that picture ({e}).") from None
        else:
            raise OCRError(f"I couldn't read that picture ({e}).") from None
    if not text.strip():
        raise OCRError("I couldn't find any writing in that picture. Try a clearer, closer photo.")
    return text
