"""🎞️ Slides: "make slides about the civil war" -> a slide deck in the chat
that you can flip through, present full screen, or download as PowerPoint.

Content comes from (best first): your class notes (if you name a class),
Wikipedia (when online), the offline encyclopedia, then Neural's own knowledge.
"""

import io
import json
import re
import subprocess
import sys
import urllib.parse

import research

SLIDES_RE = re.compile(
    r"\b(?:make|create|build|generate|give me|do|write|design|need)\b.{0,20}?\b(?:slides?|slideshow|slide ?deck|deck|"
    r"presentation|power ?point|ppt)\b(?:\s+(?:about|on|for|of|from|covering)\s+(?P<topic>.+))?$|"
    r"^(?:slides?|presentation|slideshow)\s+(?:about|on|for)\s+(?P<topic2>.+)$", re.I)
SKIP = re.compile(r"^(references|see also|external links|notes|further reading|bibliography|gallery|sources|"
                  r"citations|footnotes|works cited|explanatory notes)$", re.I)
THEMES = ["midnight", "sunset", "ocean", "paper"]


def topic_of(message):
    m = SLIDES_RE.search(message.strip().rstrip("?.!"))
    if not m:
        return None
    t = (m.group("topic") or m.group("topic2") or "").strip()
    t = re.sub(r"^(the topic of |my )", "", t, flags=re.I)
    return t or ""


def bulletize(text, n=4, max_words=16):
    out = []
    # (don't split "Ulysses S. Grant" at the "S.")
    for s in re.split(r"(?<! [A-Z]\.)(?<!\b(?:Mr|Dr|St|Ms)\.)(?<=[.!?])\s+", re.sub(r"\s*\([^)]*\)", "", text.strip())):
        s = s.strip().rstrip(".")
        if len(s.split()) < 4:
            continue
        words = s.split()
        if len(words) > max_words:  # cut at a comma or clause break near the limit
            cut = " ".join(words[:max_words])
            for mark in (";", ",", " which", " and", " but"):
                i = cut.rfind(mark)
                if i > 30:
                    cut = cut[:i]
                    break
            s = cut.rstrip(",;") + "..." if not cut.endswith((".", "!")) else cut
        out.append(s)
        if len(out) >= n:
            break
    return out


def make_deck(title, sections, subtitle="", source=""):
    """sections: [(heading, text)] -> deck dict."""
    slides = []
    for heading, text in sections:
        if SKIP.match(heading.strip()) or not text.strip():
            continue
        bullets = bulletize(text)
        if len(bullets) >= 2:
            slides.append({"title": heading.strip(), "bullets": bullets})
        if len(slides) >= 7:
            break
    if not slides:
        return None
    takeaways = [s["bullets"][0] for s in slides[:4]]
    slides.append({"title": "Key takeaways", "bullets": takeaways})
    return {"title": title, "subtitle": subtitle or f"{len(slides)} slides", "source": source,
            "slides": slides, "theme": "midnight"}


# ---- where the content comes from ------------------------------------------
def from_wikipedia(topic):
    found = research.lookup(topic)
    if not found:
        return None
    title, summary, url = found
    api = research.API
    data = research._get(f"{api}/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1, "format": "json",
        "titles": title}))
    page = next(iter(data.get("query", {}).get("pages", {}).values()), {})
    text = page.get("extract") or ""
    parts = re.split(r"\n={2,3}\s*(.+?)\s*={2,3}\n", "\n" + text)
    sections = [("Overview", parts[0])]
    for i in range(1, len(parts) - 1, 2):
        sections.append((parts[i], parts[i + 1]))
    return make_deck(title, sections, subtitle=summary.split(".")[0] + ".", source=f"Wikipedia: {url}")


def from_encyclopedia(topic, ency):
    if not ency or not ency.available():
        return None
    hit = ency.search(topic)
    if not hit:
        return None
    title = hit[0]
    try:
        with ency.lock:
            rows = ency._conn().execute("SELECT body FROM pages WHERE title = ? LIMIT 12", (title,)).fetchall()
    except Exception:  # noqa: BLE001
        rows = [(hit[1],)]
    paras = [r[0] for r in rows]
    if len(paras) == 1:  # one long paragraph: split it into chunks of sentences
        sents = re.split(r"(?<=[.!?])\s+", paras[0])
        paras = [" ".join(sents[i:i + 4]) for i in range(0, len(sents), 4)]
    names = ["Overview", "Background", "Key facts", "Details", "Impact", "More to know", "Later on"]
    return make_deck(title, list(zip(names, paras)), source="Offline encyclopedia")


def from_notes(cls, notes):
    text = "\n".join(n["text"] for n in notes)
    sents = [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.split()) >= 4]
    if len(sents) < 3:
        return None
    size = max(3, len(sents) // 5)
    sections = [(f"Part {i // size + 1}", " ".join(sents[i:i + size])) for i in range(0, len(sents), size)]
    deck = make_deck(f"{cls}", sections, subtitle="From your class notes", source="Your notes")
    if deck:  # better slide titles: the most common important word of each slide
        for s in deck["slides"][:-1]:
            words = re.findall(r"\b[A-Z][a-z]{3,}(?: [A-Z][a-z]+)?", " ".join(s["bullets"]))
            if words:
                s["title"] = max(set(words), key=words.count)
    return deck


def from_brain(topic, brain):
    r = brain.respond(f"what is {topic}", learn=False, style="plain")
    if r.get("source") in ("fallback",) or len(r["answer"].split()) < 15:
        return None
    return make_deck(topic.title(), [("Overview", r["answer"])], source="Neural's knowledge")


def build(topic, brain=None, ency=None, class_notes=None):
    """Returns (deck or None, note)."""
    if class_notes:
        cls, notes = class_notes
        return from_notes(cls, notes), "notes"
    try:
        deck = from_wikipedia(topic)
        if deck:
            return deck, "wikipedia"
    except OSError:
        pass  # offline
    deck = from_encyclopedia(topic, ency)
    if deck:
        return deck, "encyclopedia"
    if brain:
        deck = from_brain(topic, brain)
        if deck:
            return deck, "brain"
    return None, "none"


# ---- PowerPoint ------------------------------------------------------------
PPT_THEMES = {"midnight": ("0F0B24", "FFFFFF", "A78BFA"), "sunset": ("2A0F1F", "FFF7ED", "FB923C"),
              "ocean": ("06213A", "F0F9FF", "38BDF8"), "paper": ("FAFAF7", "1F2937", "7C3AED")}


def to_pptx(deck):
    try:
        from pptx import Presentation  # noqa: F401
    except ImportError:  # one-time install of the one package it needs
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "python-pptx"], check=True)
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt

    bg, fg, accent = PPT_THEMES.get(deck.get("theme"), PPT_THEMES["midnight"])
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]

    def base():
        s = prs.slides.add_slide(blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = RGBColor.from_string(bg)
        bar = s.shapes.add_shape(1, Inches(0.8), Inches(0.75), Inches(0.9), Inches(0.08))
        bar.fill.solid()
        bar.fill.fore_color.rgb = RGBColor.from_string(accent)
        bar.line.fill.background()
        return s

    def text(slide, x, y, w, h, value, size, bold=False, color=fg):
        tf = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = value
        p.font.size, p.font.bold = Pt(size), bold
        p.font.color.rgb = RGBColor.from_string(color)
        return tf

    s = base()
    text(s, 0.8, 2.4, 11.5, 1.6, deck["title"], 54, True)
    text(s, 0.8, 4.0, 11.5, 1.2, deck.get("subtitle", ""), 22, color=accent)
    for sl in deck["slides"]:
        s = base()
        text(s, 0.8, 1.0, 11.7, 1.0, sl["title"], 36, True)
        tf = text(s, 0.8, 2.2, 11.7, 4.8, "", 22)
        for i, b in enumerate(sl["bullets"]):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = "•  " + b
            p.font.size = Pt(22)
            p.font.color.rgb = RGBColor.from_string(fg)
            p.space_after = Pt(14)
    if deck.get("source"):
        text(prs.slides[0], 0.8, 6.6, 11.5, 0.5, "Source: " + deck["source"], 12, color=accent)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


if __name__ == "__main__":
    print(json.dumps(build(" ".join(sys.argv[1:]) or "civil war")[0], indent=1)[:3000])
