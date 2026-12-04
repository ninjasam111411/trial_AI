"""✏️ Notes pages: type or draw your notes right in Neural.

Each page belongs to a class. Typed text is saved as you go, and drawings (finger, stylus
or trackpad) are read with the same handwriting reader as photos (ocr.py). Everything you
write is also filed as a class note, so you can ask "what did I write in science?", the
planner spots dates like "test friday", and study tools can use it.
"""

import base64
import hashlib
import json
import re
import threading
import time
from html.parser import HTMLParser

import ocr
from config import SAVE_DIR

PAGES_DIR = SAVE_DIR / "notepages"
_lock = threading.Lock()
MAX_DRAWINGS = 40
MAX_PNG = 3 * 1024 * 1024

ALLOWED = {"h1", "h2", "h3", "p", "div", "br", "b", "strong", "i", "em", "u", "s", "ul", "ol", "li",
           "span", "input", "figure", "label", "mark"}
VOID = {"br", "input"}


class _Clean(HTMLParser):
    """Keeps only simple formatting tags (no scripts, styles, links or event handlers)."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "iframe", "object", "svg"):
            self.skip += 1
            return
        if self.skip or tag not in ALLOWED:
            return
        keep = []
        a = dict(attrs)
        if tag == "input":
            if a.get("type") != "checkbox":
                return
            keep.append('type="checkbox"')
            if "checked" in a:
                keep.append("checked")
        if tag == "figure" and re.fullmatch(r"[a-z0-9]{1,24}", a.get("data-draw") or ""):
            keep.append(f'data-draw="{a["data-draw"]}" class="draw-block" contenteditable="false"')
        if tag in ("div", "p", "li") and a.get("class") in ("chk", "chk done"):
            keep.append(f'class="{a["class"]}"')
        self.out.append(f"<{tag}{' ' + ' '.join(keep) if keep else ''}>")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "iframe", "object", "svg"):
            self.skip = max(0, self.skip - 1)
            return
        if not self.skip and tag in ALLOWED and tag not in VOID:
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data.replace("<", "&lt;").replace(">", "&gt;"))

    def handle_entityref(self, name):
        if not self.skip:
            self.out.append(f"&{name};")

    def handle_charref(self, name):
        if not self.skip:
            self.out.append(f"&#{name};")


def clean_html(html):
    p = _Clean()
    p.feed(html or "")
    p.close()
    return "".join(p.out)


def _dir(owner):
    safe = re.sub(r"[^a-zA-Z0-9_-]", "", owner or "anon")[:64] or "anon"
    return PAGES_DIR / safe


def _path(owner, page_id):
    if not re.fullmatch(r"[a-z0-9]{4,32}", page_id or ""):
        raise ValueError("bad page id")
    return _dir(owner) / f"{page_id}.json"


def load(owner, page_id):
    try:
        return json.loads(_path(owner, page_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def pages(owner):
    out = []
    d = _dir(owner)
    if d.exists():
        for f in d.glob("*.json"):
            try:
                p = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                continue
            out.append({"id": p["id"], "title": p.get("title") or "Untitled", "class": p.get("class", ""),
                        "updated": p.get("updated", 0), "preview": (p.get("text") or "")[:90]})
    return sorted(out, key=lambda p: -p["updated"])


def read_drawing(png_data_url):
    """Handwriting in a drawing -> text ('' if there's nothing readable)."""
    m = re.match(r"data:image/(png|jpeg);base64,(.+)$", png_data_url or "", re.S)
    if not m:
        return ""
    data = base64.b64decode(m.group(2))
    if len(data) > MAX_PNG:
        return ""
    try:
        return ocr.read_image("drawing." + ("jpg" if m.group(1) == "jpeg" else "png"), data).strip()
    except ocr.OCRError:
        return ""


def full_text(page):
    """Everything Neural should know from a page: title, typed text, and the handwriting it read."""
    parts = [page.get("title", "")]
    if page.get("text"):
        parts.append(page["text"])
    for d in page.get("drawings", []):
        if d.get("text"):
            parts.append(d["text"])
    return "\n".join(p.strip() for p in parts if p and p.strip())


def save(owner, class_store, data):
    """Create or update a page. Returns the saved page (with what Neural read from each drawing)."""
    page_id = str(data.get("id") or "").lower() or hashlib.sha1(f"{owner}{time.time()}".encode()).hexdigest()[:12]
    title = str(data.get("title", "")).strip()[:120]
    cls = str(data.get("class", "")).strip()[:40]
    text = str(data.get("text", ""))[:50000]
    html = clean_html(str(data.get("html", ""))[:400000])
    with _lock:
        old = load(owner, page_id) or {}
    old_draw = {d["id"]: d for d in old.get("drawings", [])}
    drawings = []
    for d in (data.get("drawings") or [])[:MAX_DRAWINGS]:
        did, png = str(d.get("id", ""))[:24], str(d.get("png", ""))
        if not re.fullmatch(r"[a-z0-9]{1,24}", did) or not re.match(r"data:image/(png|jpeg);base64,", png):
            continue
        h = hashlib.sha1(png.encode()).hexdigest()
        prev = old_draw.get(did)
        if prev and prev.get("hash") == h:
            drawings.append(prev)  # unchanged: don't read it again
            continue
        drawings.append({"id": did, "png": png, "hash": h, "text": read_drawing(png), "photo": bool(d.get("photo"))})
    if not title:  # a scanned page with no title: use its first line
        for d in drawings:
            first = next((ln.strip() for ln in (d.get("text") or "").splitlines() if len(ln.strip()) > 2), "")
            if first:
                title = first[:60]
                break
    page = {"id": page_id, "title": title, "class": cls, "html": html, "text": text,
            "drawings": drawings, "created": old.get("created", int(time.time())), "updated": int(time.time())}
    with _lock:
        _dir(owner).mkdir(parents=True, exist_ok=True)
        _path(owner, page_id).write_text(json.dumps(page, ensure_ascii=False), encoding="utf-8")
    _file_in_class(owner, class_store, page, old.get("class"))
    return page


def _file_in_class(owner, class_store, page, old_cls):
    """Keep one class note per page so Neural, the planner and study tools see it."""
    note_id = "page-" + page["id"]
    if old_cls and old_cls != page["class"]:
        class_store.remove_note_anywhere(owner, note_id)
    body = full_text(page)
    if page["class"] and body:
        class_store.upsert_note(owner, page["class"], note_id, body, source="✏️ " + (page["title"] or "Notes page"))
    else:
        class_store.remove_note_anywhere(owner, note_id)


def delete(owner, class_store, page_id):
    with _lock:
        _path(owner, page_id).unlink(missing_ok=True)
    class_store.remove_note_anywhere(owner, "page-" + page_id)
