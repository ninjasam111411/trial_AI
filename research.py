"""
When Neural doesn't know something, it looks it up on Wikipedia in the
background, then gets back to you in the same chat and remembers the answer.

- Offline? The question waits in a queue and is tried again every few minutes.
- Personal questions ("what's my dog's name") are never sent anywhere.
- Turn it off in the Brain panel, or with NEURAL_RESEARCH=0.
"""

import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import uuid

from config import LEARNED_DIR

API = os.environ.get("NEURAL_WIKI_API", "https://en.wikipedia.org")
ENABLED = os.environ.get("NEURAL_RESEARCH", "1") == "1"
QUEUE_FILE = LEARNED_DIR / "research.json"
RETRY_EVERY = 5 * 60
GIVE_UP_AFTER = 3 * 24 * 3600  # stop retrying an offline question after 3 days

PERSONAL = {"my", "mine", "me", "i", "im", "i'm", "our", "ours", "we", "your", "yours", "you", "u", "ur"}
STOP = set("""a an the is are was were be been do does did can could would should will what whats
who whos why how when where which tell me about explain please of in on at to for and or it its this
that there their they kind sort mean means does""".split())

_lock = threading.Lock()


def keywords(text):
    return [w for w in re.findall(r"[a-z0-9']+", text.lower()) if w not in STOP and len(w) > 1]


QUESTION_RE = re.compile(r"^\s*(what|whats|what's|who|whos|who's|when|where|why|how|which|is|are|was|were|"
                         r"does|do|did|can|could|define|explain|tell me about)\b", re.I)


def is_question(text):
    return text.strip().endswith("?") or bool(QUESTION_RE.match(text))


# Polite phrasing isn't personal: "can you tell me about the aurora".
POLITE_RE = re.compile(r"\b(can|could|would|will) (you|u)\b|\b(tell|give|show|teach) (me|us)\b|"
                       r"\bexplain( to)? (me|us)\b|\bdo (you|u) know\b|\bi (want|need|would like) to know\b|"
                       r"\bi('m| am) (wondering|curious)\b|\bhelp me (understand|learn)\b|\bto (me|us)\s*[?.!]*$", re.I)


def is_personal(question):
    """About you or Neural ("my dog", "your name"): can't be looked up anywhere."""
    words = set(re.findall(r"[a-z']+", POLITE_RE.sub(" ", question.lower())))
    return bool(words & PERSONAL)


def should_research(question):
    return ENABLED and not is_personal(question) and len(keywords(question)) >= 1


def _get(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Neural/1.0 (personal study chatbot; https://github.com/ninjasam111411/trial_AI)",
        "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def _sentences(text, n=3):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(parts[:n])


def lookup(question):
    """Search Wikipedia. Returns (title, summary, url), or None if nothing fits.
    Raises OSError when offline."""
    words = keywords(question)
    query = " ".join(words) or question
    found = _get(f"{API}/w/rest.php/v1/search/page?" + urllib.parse.urlencode({"q": query, "limit": 5}))
    for page in found.get("pages", []):
        title = page.get("title", "")
        # The article should be about something the question mentions.
        title_words = set(keywords(title))
        stems = {w.rstrip("s") for w in words}
        if not ({w.rstrip("s") for w in title_words} & stems):
            continue
        key = page.get("key") or title.replace(" ", "_")
        summary = _get(f"{API}/api/rest_v1/page/summary/{urllib.parse.quote(key, safe='')}")
        if summary.get("type") == "disambiguation" or not summary.get("extract"):
            continue
        url = summary.get("content_urls", {}).get("desktop", {}).get("page",
              f"https://en.wikipedia.org/wiki/{urllib.parse.quote(key)}")
        return summary.get("title", title), _sentences(summary["extract"]), url
    return None


def passages(query, question, pages=2, limit=4500):
    """The parts of the best Wikipedia articles that fit the question: [(title, url, text)].
    Raises OSError when offline."""
    base = f"{API}/w/api.php?"
    common = {"action": "query", "format": "json", "formatversion": 2, "redirects": 1}
    found = _get(base + urllib.parse.urlencode({**common, "generator": "search", "gsrsearch": query,
                 "gsrlimit": 5, "prop": "info|pageprops", "inprop": "url", "ppprop": "disambiguation"}))
    hits = sorted(found.get("query", {}).get("pages", []), key=lambda x: x.get("index", 99))
    hits = [h for h in hits if "disambiguation" not in (h.get("pageprops") or {})]
    want = set(keywords(query))
    # An article named after what was asked beats the search order.
    hits.sort(key=lambda h: -len(want & set(keywords(h["title"]))) / max(1, len(set(keywords(h["title"])))))
    q = {w.rstrip("s") for w in keywords(question)}
    out = []
    for n, h in enumerate(hits[:pages]):
        page = _get(base + urllib.parse.urlencode({**common, "prop": "extracts", "explaintext": 1,
                                                   "pageids": h["pageid"]}))
        text = (page.get("query", {}).get("pages") or [{}])[0].get("extract") or ""
        paras = [x.strip() for x in text.split("\n") if len(x.strip()) > 60]
        if not paras:
            continue
        room = limit * 2 // 3 if n == 0 else limit // 3
        keep, used = {0}, len(paras[0])  # the first paragraph says what it is
        rank = sorted(range(1, len(paras)), key=lambda i: (
            -len(q & {w.rstrip("s") for w in keywords(paras[i])}), i))
        for i in rank:
            if used + len(paras[i]) > room:
                continue
            keep.add(i)
            used += len(paras[i])
        out.append((h["title"], h.get("fullurl"), "\n".join(paras[i] for i in sorted(keep))[:room + 800]))
    return out


class Researcher:
    def __init__(self, on_done):
        """on_done(job) is called when a lookup finishes (found or not)."""
        self.on_done = on_done
        self.jobs = self._load()
        self.wake = threading.Event()
        threading.Thread(target=self._worker, daemon=True).start()

    def _load(self):
        try:
            return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return []

    def _save(self):
        LEARNED_DIR.mkdir(parents=True, exist_ok=True)
        tmp = QUEUE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.jobs[-300:], indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(QUEUE_FILE)

    def add(self, owner, cid, question, teach=True):
        job = {"id": uuid.uuid4().hex[:10], "owner": owner, "cid": cid, "question": question,
               "status": "pending", "created": int(time.time()), "delivered": False, "teach": teach}
        with _lock:
            self.jobs.append(job)
            self._save()
        self.wake.set()
        return job["id"]

    def for_owner(self, owner):
        """Pending lookups, plus finished ones the page hasn't shown yet."""
        with _lock:
            pending = [j for j in self.jobs if j["owner"] == owner and j["status"] == "pending"]
            finished = [j for j in self.jobs if j["owner"] == owner and j["status"] != "pending"
                        and not j["delivered"]]
            for j in finished:
                j["delivered"] = True
            if finished:
                self._save()
        return pending, finished

    def _worker(self):
        while True:
            self.wake.wait(RETRY_EVERY)
            self.wake.clear()
            for job in [j for j in self.jobs if j["status"] == "pending"]:
                try:
                    hit = lookup(job["question"])
                except Exception:  # noqa: BLE001 - offline or Wikipedia busy: try later
                    if time.time() - job["created"] > GIVE_UP_AFTER:
                        job.update(status="gave_up")
                        self._finish(job)
                    continue
                if hit:
                    title, summary, url = hit
                    job.update(status="found", title=title, summary=summary, url=url)
                else:
                    job.update(status="not_found")
                self._finish(job)

    def _finish(self, job):
        job["finished"] = int(time.time())
        try:
            self.on_done(job)
        finally:
            with _lock:
                self._save()
