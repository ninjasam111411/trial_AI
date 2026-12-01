"""Study tools made from your class notes: quizzes, flashcards, summaries and
due dates ("test on friday" -> 📅 History test, Fri Dec 4)."""

import datetime as dt
import random
import re

from files import STOP, keywords

SENT_RE = re.compile(r"(?<=[.!?])\s+|\n+|;\s+")
DEF_RE = re.compile(r"^(?P<art>the |a |an )?(?P<term>[A-Za-z][\w' -]{1,40}?)\s+(?P<verb>is|are|was|were|means|"
                    r"refers to)\s+(?P<def>(?:the |a |an )?.{6,200})$", re.I)


def def_question(m):
    """"Reconstruction is the period..." -> "What is Reconstruction?"; people get "Who"."""
    meaning = m.group("def").strip()
    first = meaning.split()[0].lower()
    if first.endswith("ed") and first not in ("the", "a", "an"):
        return None  # "was issued in 1863" isn't a definition
    term, verb = m.group("term").strip(), m.group("verb").lower()
    art = (m.group("art") or "").lower()
    person = not art and len(term.split()) >= 2 and all(w[0].isupper() for w in term.split())
    if verb in ("means", "refers to"):
        return f"What does {art}{term} mean?", term, meaning
    return f"{'Who' if person else 'What'} {verb} {art}{term}?", term, meaning
TASK_WORDS = r"test|quiz|exam|final|midterm|project|essay|paper|homework|hw|assignment|presentation|lab|report"
DUE_RE = re.compile(rf"\b(?P<task>{TASK_WORDS})\b[^.\n]{{0,60}}?\b(?:on|by|due|is|this|next|for)?\s*"
                    rf"(?P<when>today|tonight|tomorrow|(?:this |next )?(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)"
                    rf"(?:day)?|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.? \d{{1,2}}(?:st|nd|rd|th)?|"
                    rf"\d{{1,2}}/\d{{1,2}}|in \d+ days?|next week)\b", re.I)
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def sentences(text):
    out = []
    for s in SENT_RE.split(text):
        s = re.sub(r"^[\s\-*•\d.)]+", "", s).strip()
        if 4 <= len(s.split()) <= 40:
            out.append(s.rstrip("."))
    return out


def _important(word):
    w = word.strip(".,;:!?()\"'").lower()
    return len(w) > 3 and w not in STOP and not w.isdigit() or (w.isdigit() and len(w) == 4)


def _candidates(text):
    """Words worth quizzing on: names, years, longer subject words."""
    words = re.findall(r"[A-Za-z][A-Za-z'-]+|\d{4}", text)
    return [w for w in words if _important(w)]


def make_quiz(notes_text, n=5, seed=None):
    """Multiple-choice questions from notes. Each is {q, options, answer, explain}."""
    rng = random.Random(seed)
    sents = sentences(notes_text)
    pool = list(dict.fromkeys(_candidates(notes_text)))
    questions, used = [], set()
    # "X is Y" -> "What is X?"
    defs = [d for s in sents if (m := DEF_RE.match(s)) and (d := def_question(m))]
    rng.shuffle(defs)
    for q, term, meaning in defs[:max(2, n - 2)]:
        others = [d for _, t, d in defs if t != term]
        if len(others) < 1:
            break
        opts = [meaning] + rng.sample(others, min(3, len(others)))
        rng.shuffle(opts)
        questions.append({"q": q, "options": opts, "answer": meaning,
                          "explain": (lambda e: e[0].upper() + e[1:])(f"{q[:-1].split(' ', 2)[2]} {q.split()[1]} {meaning}.")})
        used.add(term.lower())
    # Fill in the blank.
    rng.shuffle(sents)
    for s in sents:
        if len(questions) >= n:
            break
        cands = [w for w in _candidates(s) if w.lower() not in used]
        if not cands:
            continue
        # Prefer names and years, then the longest word.
        cands.sort(key=lambda w: (w[0].isupper() and s.index(w) > 0, w.isdigit(), len(w)), reverse=True)
        word = cands[0]
        same_kind = [p for p in pool if p.lower() != word.lower() and p.isdigit() == word.isdigit()
                     and (p[0].isupper() == word[0].isupper())]
        if len(same_kind) < 3:
            same_kind = [p for p in pool if p.lower() != word.lower()]
        if len(same_kind) < 2:
            continue
        opts = [word] + rng.sample(same_kind, min(3, len(same_kind)))
        rng.shuffle(opts)
        blank = re.sub(rf"\b{re.escape(word)}\b", "_____", s, count=1)
        questions.append({"q": f"Fill in the blank: {blank}", "options": opts, "answer": word,
                          "explain": s + "."})
        used.add(word.lower())
    return questions[:n]


def flashcards(notes_text, n=10):
    cards = []
    for s in sentences(notes_text):
        m = DEF_RE.match(s)
        if m and (d := def_question(m)):
            cards.append({"front": d[0], "back": d[2]})
    if len(cards) < n:  # key facts as cards too
        for s in sentences(notes_text):
            c = _candidates(s)
            if len(cards) >= n or not c:
                break
            word = max(c, key=len)
            if any(card["front"] == word for card in cards):
                continue
            cards.append({"front": re.sub(rf"\b{re.escape(word)}\b", "_____", s, count=1), "back": word})
    return cards[:n]


def summarize(notes_text, n=5):
    """The most important sentences, in their original order."""
    sents = sentences(notes_text)
    if len(sents) <= n:
        return sents
    freq = {}
    for s in sents:
        for w in keywords(s):
            freq[w] = freq.get(w, 0) + 1
    scored = sorted(range(len(sents)), key=lambda i: -sum(freq.get(w, 0) for w in keywords(sents[i]))
                    / (1 + len(sents[i].split()) ** 0.5))
    return [sents[i] for i in sorted(scored[:n])]


def _resolve(when, written):
    """Turn "friday" / "dec 5" / "tomorrow" into a date, counting from when the note was written."""
    w = when.lower().strip()
    base = written.date()
    if w in ("today", "tonight"):
        return base
    if w == "tomorrow":
        return base + dt.timedelta(days=1)
    if w == "next week":
        return base + dt.timedelta(days=7 - base.weekday())
    if m := re.match(r"in (\d+) days?", w):
        return base + dt.timedelta(days=int(m.group(1)))
    nxt = w.startswith("next ")
    w = w.replace("this ", "").replace("next ", "")
    for i, d in enumerate(DAYS):
        if w.startswith(d):
            ahead = (i - base.weekday()) % 7 or 7
            if nxt and i > base.weekday():  # "next friday" said on a monday = the one after
                ahead += 7
            return base + dt.timedelta(days=ahead)
    if m := re.match(r"(\d{1,2})/(\d{1,2})", w):
        mo, day = int(m.group(1)), int(m.group(2))
    elif m := re.match(r"([a-z]+)\.? (\d{1,2})", w):
        mo, day = MONTHS.index(m.group(1)[:3]) + 1, int(m.group(2))
    else:
        return None
    try:
        d = dt.date(base.year, mo, day)
    except ValueError:
        return None
    return d if d >= base - dt.timedelta(days=60) else dt.date(base.year + 1, mo, day)


def due_dates(classes_data, include_past=False):
    """Tests and assignments found in your notes, soonest first."""
    today = dt.date.today()
    found = {}
    for cls, notes in classes_data.items():
        for note in notes:
            written = dt.datetime.fromtimestamp(note["time"])
            for m in DUE_RE.finditer(note["text"]):
                d = _resolve(m.group("when"), written)
                if not d or (d < today and not include_past):
                    continue
                task = m.group("task").lower().replace("hw", "homework")
                key = (cls, task, d)
                start = max(0, m.start() - 40)
                found[key] = {"class": cls, "task": task, "date": d.isoformat(),
                              "days": (d - today).days, "context": note["text"][start:m.end() + 40].strip()}
    return sorted(found.values(), key=lambda x: x["date"])


def when_text(days):
    if days < 0:
        return f"{-days} day{'s' * (days != -1)} ago"
    return {0: "today", 1: "tomorrow"}.get(days, f"in {days} days")
