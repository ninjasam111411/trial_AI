"""📓 Classes: tell Neural what's happening in class, or give it your notes,
and it knows what you're doing in each class.

    "in history we're learning about the civil war"   -> saved to History
    "history notes: test on friday, chapters 4-6"      -> saved to History
    attach a file + "these are my science notes"        -> saved to Science
    "what are we doing in history?"                     -> answers from your notes
    "when is the history test?"                         -> finds it in your notes

Notes belong to each browser (like your chats), in saved/classes/<id>.json.
"""

import json
import re
import threading
import time

from config import SAVE_DIR
from files import chunk, keywords
import smart
import study

CLASSES_DIR = SAVE_DIR / "classes"
_lock = threading.Lock()

SUBJECTS = ("math", "algebra", "geometry", "calculus", "statistics", "english", "ela", "reading",
            "writing", "literature", "history", "social studies", "government", "civics",
            "economics", "science", "biology", "chemistry", "physics", "earth science",
            "psychology", "spanish", "french", "german", "latin", "chinese", "art", "music",
            "band", "choir", "drama", "pe", "gym", "health", "computer science", "coding",
            "geography", "world history", "us history", "apush", "homeroom")
_SUBJ = "|".join(sorted((re.escape(s) for s in SUBJECTS), key=len, reverse=True))
_NAME = rf"(?:ap |honors )?(?:{_SUBJ})"

# "in history (class) we're learning about X", "today in math we did X"
TELL_RE = re.compile(rf"^(?:so |ok |okay |today |yesterday |this week |rn |right now )*(?:in|for) (?:my )?"
                     rf"(?P<cls>{_NAME}|\w+ class)(?: class)?(?: today| this week| right now)?[, ]+"
                     rf"(?P<what>(?:we|we're|were|we are|the teacher|my teacher|mr\.? \w+|mrs\.? \w+|ms\.? \w+|"
                     rf"our teacher|they|i|there'?s|its|it's)\b.+)", re.I)
# "history notes: ...", "notes for math: ...", "add to my science notes: ..."
NOTE_RE = re.compile(rf"^(?:add (?:this )?to (?:my )?)?(?:(?P<a>{_NAME}|\w+ class)(?: class)? notes?|"
                     rf"notes? (?:for|from) (?:my )?(?P<b>{_NAME}|\w+ class)(?: class)?)\s*[:\-]\s*(?P<what>.+)",
                     re.I | re.S)
# attach a file, then "these are my history notes"
FILE_NOTE_RE = re.compile(rf"\b(?:this|these|that|it)(?: is| are|'s)? (?:my |our )?(?P<cls>{_NAME}|\w+ class)"
                          rf"(?: class)? notes?\b|\bsave (?:it|this|that|the file) (?:to|as|in) (?:my )?"
                          rf"(?P<cls2>{_NAME}|\w+ class)(?: class)?(?: notes?)?\b", re.I)
# "what are we doing in history", "what did we learn in math", "what's happening in science"
ASK_RE = re.compile(rf"\b(?:what|whats|what's|wat)\b.*\b(?:we|i|class|happening|going on|covering|studying)\b.*"
                    rf"\b(?:in|for) (?:my )?(?P<cls>{_NAME}|\w+ class)\b(?: class)?", re.I)
CLASS_WORD_RE = re.compile(rf"\b(?:my |our |the )?(?P<cls>{_NAME})(?: class)?\b", re.I)
MY_CLASS_RE = re.compile(r"\b(in class|my class|our class|my notes|our notes|the test|the quiz|homework|"
                         r"the project|due|teacher|we're learning|we are learning|we learned|we did)\b", re.I)
HELP_STUDY_RE = re.compile(r"\b(help me study|study with me|i need to study|help me (prepare|review|get ready)|"
                           r"(can|could) you help me study|how should i study)\b", re.I)
QUIZ_RE = re.compile(rf"\b(quiz|test) me\b|\bpractice (questions|quiz|test)\b|\bgive me a (quiz|practice test)\b", re.I)
CARDS_RE = re.compile(r"\bflash ?cards?\b|\bstudy cards?\b", re.I)
SUMMARY_RE = re.compile(r"\b(summarize|summarise|summary|sum up|recap|tl;?dr)\b.*\bnotes?\b|\b(summarize|summarise|recap)\b.*\bclass\b", re.I)
DUE_ASK_RE = re.compile(r"^(?=.*\b(what|whats|what's|which|any|anything|do i have|list|show|upcoming|coming up)\b)"
                        r"(?=.*\b(due|tests?|quiz(zes)?|exams?|homework|assignments?|projects?|coming up)\b)"
                        r"(?=.*\b(due|coming up|upcoming|do i have|i have|my|any|this week|next week)\b)", re.I)
LIST_RE = re.compile(r"\b(what|which|list|show)\b.*\b(my )?(classes|class notes|notes)\b", re.I)


def tidy_name(name):
    name = re.sub(r"\s+class$", "", name.strip(), flags=re.I).strip()
    special = {"ela": "ELA", "pe": "PE", "apush": "APUSH", "us history": "US History"}
    if name.lower() in special:
        return special[name.lower()]
    return " ".join(w.upper() if w.lower() == "ap" else w.capitalize() for w in name.split())


class Classes:
    def _path(self, owner):
        safe = re.sub(r"[^a-zA-Z0-9_-]", "", owner or "anon")[:64] or "anon"
        return CLASSES_DIR / f"{safe}.json"

    def load(self, owner):
        try:
            return json.loads(self._path(owner).read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}

    def _save(self, owner, data):
        CLASSES_DIR.mkdir(parents=True, exist_ok=True)
        self._path(owner).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def add_note(self, owner, cls, text, source="chat"):
        cls = tidy_name(cls)
        with _lock:
            data = self.load(owner)
            key = next((k for k in data if k.lower() == cls.lower()), cls)
            notes = data.setdefault(key, [])
            note = {"id": f"{int(time.time() * 1000)}", "text": text.strip(), "time": int(time.time()),
                    "source": source}
            notes.append(note)
            self._save(owner, data)
        return key, note

    def upsert_note(self, owner, cls, note_id, text, source="notes page"):
        """Add a note with a fixed id, or replace it if it's already there (notes pages use this)."""
        cls = tidy_name(cls)
        with _lock:
            data = self.load(owner)
            key = next((k for k in data if k.lower() == cls.lower()), cls)
            notes = data.setdefault(key, [])
            note = {"id": note_id, "text": text.strip(), "time": int(time.time()), "source": source}
            for i, n in enumerate(notes):
                if n["id"] == note_id:
                    notes[i] = note
                    break
            else:
                notes.append(note)
            self._save(owner, data)
        return key, note

    def remove_note_anywhere(self, owner, note_id):
        with _lock:
            data = self.load(owner)
            changed = False
            for k in list(data):
                keep = [n for n in data[k] if n["id"] != note_id]
                if len(keep) != len(data[k]):
                    changed = True
                    data[k] = keep
                    if not keep:
                        del data[k]
            if changed:
                self._save(owner, data)

    def delete_note(self, owner, cls, note_id):
        with _lock:
            data = self.load(owner)
            if cls in data:
                data[cls] = [n for n in data[cls] if n["id"] != note_id]
                if not data[cls]:
                    del data[cls]
                self._save(owner, data)

    def delete_class(self, owner, cls):
        with _lock:
            data = self.load(owner)
            data.pop(cls, None)
            self._save(owner, data)

    def find_class(self, owner, name):
        data = self.load(owner)
        name = tidy_name(name).lower()
        for k in data:
            if k.lower() == name or name in k.lower() or k.lower() in name:
                return k
        return None

    def search(self, owner, question, cls=None):
        """Best (score, class, passage) in your notes."""
        q = keywords(question) - {"class", "note", "notes", "learn", "learning", "doing", "today"}
        best = (0.0, None, None)
        if not q:
            return best
        for name, notes in self.load(owner).items():
            if cls and name != cls:
                continue
            for n in notes:
                for passage in chunk(n["text"], 400):
                    hit = len(q & keywords(passage + " " + name)) / len(q)
                    if hit > best[0]:
                        best = (hit, name, passage)
        return best


def dt_label(iso):
    import datetime as dt
    d = dt.date.fromisoformat(iso)
    return f"{d:%a %b} {d.day}"  # (no %-d: it breaks on Windows)


def when(t):
    days = int((time.time() - t) // 86400)
    return "today" if days == 0 else "yesterday" if days == 1 else f"{days} days ago"


def respond(store, owner, message, files=(), picked=False, model=None):
    """Handle class talk. Returns (answer, extra) or None if it isn't about classes.
    model: a Genius model, if one is on. Questions about notes then go to smart.py, which reads them."""
    m = NOTE_RE.match(message.strip())
    if m:
        cls, note = store.add_note(owner, m.group("a") or m.group("b"), m.group("what"))
        return (f"Got it, saved to your 📓 **{cls}** notes. Ask me \"what are we doing in {cls.lower()}?\" "
                "anytime."), {"class": cls}
    m = TELL_RE.match(message.strip())
    if m:
        cls, note = store.add_note(owner, m.group("cls"), m.group("what"))
        return (f"Cool, I'll remember that for **{cls}** 📓. Tell me more anytime, or give me your notes "
                f"(type \"{cls.lower()} notes:\" and paste them, or attach a file)."), {"class": cls}
    m = re.match(rf"^(?:(?:i|we) have an? |there'?s an? |my |our )?(?P<cls>{_NAME})(?: class)? "
                 rf"(?P<what>(?:{study.TASK_WORDS})\b.+)", message.strip(), re.I)
    if m and study.DUE_RE.search(m.group("what")):
        cls, note = store.add_note(owner, m.group("cls"), m.group("what"))
        due = [d for d in study.due_dates({cls: [note]})]
        when_txt = f" It's {study.when_text(due[0]['days'])} ({dt_label(due[0]['date'])})." if due else ""
        return (f"📅 Got it, saved to **{cls}**.{when_txt} Want me to quiz you on it? Say \"quiz me on "
                f"{cls.lower()}\"."), {"class": cls}
    m = FILE_NOTE_RE.search(message)
    if m and files:
        doc = files[-1]
        cls, _ = store.add_note(owner, m.group("cls") or m.group("cls2"),
                                " ".join(doc["chunks"]), source=doc["name"])
        return (f"Saved **{doc['name']}** to your 📓 **{cls}** notes ({doc['words']:,} words). "
                f"Now I know what you're doing in {cls}!"), {"class": cls}

    data = store.load(owner)
    if not data:
        if QUIZ_RE.search(message) or CARDS_RE.search(message) or SUMMARY_RE.search(message):
            return ("I don't have any class notes yet 📓. Tell me what you're doing in class "
                    "(\"in history we're learning about...\") or give me your notes, then I can quiz you!"), {}
        return None

    def which_class():
        for cm in CLASS_WORD_RE.finditer(message):
            if found := store.find_class(owner, cm.group("cls")):
                return found
        return None

    # "help me study" -> a question card: how do you want to study?
    if HELP_STUDY_RE.search(message):
        cls = which_class() or max(data, key=lambda k: data[k][-1]["time"])
        c = cls.lower()
        due = [d for d in study.due_dates(data) if d["class"] == cls]
        opts = [{"label": "Quiz me", "description": "5 questions from your notes, with a score", "send": f"quiz me on {c}"},
                {"label": "Flashcards", "description": "Cards you tap to flip", "send": f"flashcards for {c}"},
                {"label": "Summary", "description": "The key points in a few lines", "send": f"summarize my {c} notes"},
                {"label": "What's due", "description": "Tests and homework coming up", "send": f"what's due in {c}"}]
        note = f" Your {cls} {due[0]['task']} is {study.when_text(due[0]['days'])}!" if due else ""
        return f"Let's study {cls} 📚{note}", {"class": cls, "ask": {
            "header": cls, "question": f"How do you want to study {cls}?", "options": opts}}

    # 🎯 Quiz me / 🃏 flashcards / 📝 summary, from your notes.
    if QUIZ_RE.search(message) or CARDS_RE.search(message) or SUMMARY_RE.search(message):
        cls = which_class()
        if not cls and len(data) > 1:  # which class? ask with a card
            kind = "flashcards for" if CARDS_RE.search(message) else "summarize my" if SUMMARY_RE.search(message) \
                else "quiz me on"
            tail = " notes" if kind == "summarize my" else ""
            opts = [{"label": k, "description": f"{len(v)} note{'s' * (len(v) != 1)}", "send": f"{kind} {k.lower()}{tail}"}
                    for k, v in sorted(data.items(), key=lambda kv: -kv[1][-1]["time"])[:4]]
            return "Which class? 📓", {"ask": {"header": "Classes", "question": "Which class should I use?",
                                               "options": opts}}
        cls = cls or next(iter(data))
        text = "\n".join(n["text"] for n in data[cls])
        if CARDS_RE.search(message):
            cards = (smart.flashcards(model, text) if model else None) or study.flashcards(text)
            if cards:
                return (f"🃏 Here are {len(cards)} flashcards from your **{cls}** notes. Tap one to flip it."), \
                    {"class": cls, "cards": cards}
        elif SUMMARY_RE.search(message):
            if model:
                return None  # smart.py writes a real summary from your notes
            points = study.summarize(text)
            if points:
                return f"📝 **{cls}** in a nutshell:\n" + "\n".join(f"- {p}" for p in points), {"class": cls}
        else:
            quiz = (smart.make_quiz(model, text) if model else None) or study.make_quiz(text)
            if quiz:
                return (f"🎯 Quiz time! {len(quiz)} questions from your **{cls}** notes. Good luck!"), \
                    {"class": cls, "quiz": quiz}
        return (f"Your **{cls}** notes are a bit short for that. Give me more notes "
                f"(\"{cls.lower()} notes:\" and paste them, or attach a file) and try again!"), {"class": cls}

    # 📅 What's due?
    if DUE_ASK_RE.search(message):
        cls = which_class()
        items = [d for d in study.due_dates(data) if not cls or d["class"] == cls]
        if items:
            lines = [f"- **{d['class']} {d['task']}**: {dt_label(d['date'])} ({study.when_text(d['days'])})"
                     for d in items[:8]]
            return "📅 Coming up, from your notes:\n" + "\n".join(lines), {}
        if cls or re.search(r"\b(due|tests?|homework)\b", message, re.I):
            return ("Nothing coming up in your notes" + (f" for **{cls}**" if cls else "") +
                    ". If you have a test, tell me, like \"history test on friday\" 📅"), {}
    if LIST_RE.search(message) and not ASK_RE.search(message):
        lines = [f"- **{k}**: {len(v)} note{'s' * (len(v) != 1)}, last one {when(v[-1]['time'])}"
                 for k, v in data.items()]
        return "Here are your classes 📓:\n" + "\n".join(lines), {}
    if model:
        return None
    m = ASK_RE.search(message)
    if m:
        cls = store.find_class(owner, m.group("cls"))
        if cls:
            recent = data[cls][-3:]
            body = "\n".join(f"- ({when(n['time'])}) {n['text'][:300]}" for n in reversed(recent))
            return f"Here's what's going on in **{cls}**, from your notes 📓:\n{body}", {"class": cls}
    # A question about one class ("when is the history test?"), or about class in general.
    named = None
    for cm in CLASS_WORD_RE.finditer(message):
        named = store.find_class(owner, cm.group("cls"))
        if named:
            break
    if named or picked or MY_CLASS_RE.search(message):
        score, cls, passage = store.search(owner, message, named)
        if passage and score >= (0.34 if picked else 0.5):
            return f"From your 📓 **{cls}** notes:\n\n{passage}", {"class": cls}
    return None
