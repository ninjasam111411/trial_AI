"""
Neural's offline encyclopedia: all of Simple English Wikipedia, searchable on
your computer with no internet. Answers come straight from the articles, so
they're real facts, not guesses from the neural network.

    python download_data.py --only wiki --wiki-all   # get the articles (~250 MB)
    python encyclopedia.py build                     # build the search index

(The 📖 button in the Brain panel does both.)
"""

import re
import sqlite3
import sys
import threading

from config import PRETRAIN_DIR, SAVE_DIR

INDEX_FILE = SAVE_DIR / "encyclopedia.db"
SOURCE_FILE = PRETRAIN_DIR / "wikipedia.txt"
STOP = set("""a an the is are was were be been do does did can could would should will what whats
who whos why how when where which tell me about explain please of in on at to for and or it its this
that there their they kind sort mean means does know many much""".split())


def keywords(text):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 1]


def _stem(w):
    for suf in ("ing", "ed", "es", "s", "d"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _hits(wanted, have):
    """Words that match, counting 'die' ~ 'died' and 'plant' ~ 'plants'."""
    return {w for w in wanted if any(h.startswith(w) or w.startswith(h) for h in have if len(h) >= 3)}


def _sentences(text, n=3):
    return " ".join(re.split(r"(?<=[.!?])\s+", text.strip())[:n])


def _articles(path):
    """Yield (title, text). New downloads start each article with its title line."""
    buf = []
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            if line.strip() == "<|end|>":
                if buf:
                    doc = "".join(buf).strip()
                    first, _, rest = doc.partition("\n")
                    if rest.strip() and len(first) < 120 and not first.rstrip().endswith("."):
                        yield first.strip(), rest.strip()
                    else:  # older downloads have no title line
                        yield " ".join(doc.split()[:6]), doc
                buf = []
            else:
                buf.append(line)


def build(source=SOURCE_FILE, out=INDEX_FILE):
    if not source.exists():
        sys.exit("No Wikipedia text yet. Run: python download_data.py --only wiki --wiki-all")
    tmp = out.with_suffix(".building")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.execute("CREATE VIRTUAL TABLE pages USING fts5(title, body, tokenize='porter unicode61')")
    n, batch = 0, []
    for title, text in _articles(source):
        # One row per paragraph, so answers quote just the part that matters.
        for para in (p.strip() for p in text.split("\n\n")):
            if len(para) > 80:
                batch.append((title, para[:2000]))
        n += 1
        if len(batch) > 5000:
            db.executemany("INSERT INTO pages VALUES (?, ?)", batch)
            batch = []
            print(f"Indexed {n:,} articles", flush=True)
    db.executemany("INSERT INTO pages VALUES (?, ?)", batch)
    db.execute("INSERT INTO pages(pages) VALUES('optimize')")
    db.commit()
    db.close()
    tmp.replace(out)
    print(f"Done! {n:,} articles in your offline encyclopedia.", flush=True)


class Encyclopedia:
    def __init__(self, path=INDEX_FILE):
        self.path = path
        self.db = None
        self.lock = threading.Lock()

    def available(self):
        return self.path.exists()

    def _conn(self):
        if self.db is None:
            self.db = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, check_same_thread=False)
        return self.db

    def count(self):
        try:
            with self.lock:
                return self._conn().execute("SELECT COUNT(DISTINCT title) FROM pages").fetchone()[0]
        except sqlite3.Error:
            return 0

    def passages(self, question, n=4):
        """Several (title, text) paragraphs that fit, for the Genius models to read."""
        words = list(dict.fromkeys(keywords(question)))
        if not words or not self.available():
            return []
        query = " OR ".join(f'"{w}"' for w in words[:12])
        try:
            with self.lock:
                rows = self._conn().execute(
                    "SELECT title, body FROM pages WHERE pages MATCH ? ORDER BY bm25(pages, 8.0, 1.0) LIMIT 30",
                    (query,)).fetchall()
        except sqlite3.Error:
            return []
        stems = {_stem(w) for w in words}

        def score(row):
            in_title = _hits(stems, {_stem(w) for w in keywords(row[0])})
            return len(in_title) * 1.5 + len(_hits(stems, {_stem(w) for w in keywords(row[1])}))
        merged = {}
        for title, body in sorted(rows, key=score, reverse=True)[:n]:
            merged[title] = merged.get(title, "") + body[:1500] + "\n"
        return list(merged.items())

    def search(self, question):
        """Best (title, answer) for a question, or None."""
        if not self.available():
            return None
        words = keywords(question)
        if not words:
            return None
        query = " OR ".join(f'"{w}"' for w in words[:8])
        try:
            with self.lock:
                rows = self._conn().execute(
                    "SELECT title, body, bm25(pages, 8.0, 1.0) AS rank FROM pages "
                    "WHERE pages MATCH ? ORDER BY rank LIMIT 25", (query,)).fetchall()
        except sqlite3.Error:
            return None
        stems = {_stem(w) for w in words}
        best, best_score = None, 0.0
        for i, (title, body, _rank) in enumerate(rows):
            in_title = _hits(stems, {_stem(w) for w in keywords(title)})
            in_body = _hits(stems, {_stem(w) for w in keywords(body)})
            rest = stems - in_title
            coverage = len(in_body | in_title) / len(stems)
            # 1) articles named after what you asked about, 2) the paragraph that
            # covers the rest of your question ("where did napoleon DIE"),
            # 3) search rank as a tie-breaker.
            score = len(in_title) * 2 + (len(rest & in_body) / len(rest) * 1.5 if rest else 1.0) - i * 0.02
            if coverage >= 0.99 and len(stems) >= 2:
                score = max(score, 1.6 - i * 0.02)  # every word you asked about is here
            if score > best_score:
                best, best_score = (title, body), score
        if not best or best_score < 1.55:
            return None
        title, body = best
        return title, _sentences(body)


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
    elif sys.argv[1:2] == ["ask"]:
        print(Encyclopedia().search(" ".join(sys.argv[2:])))
    else:
        print(__doc__)
