"""Notebooks: a NotebookLM-style research space that runs entirely on your own computer.

Make a notebook, add sources (files, web links, pasted text, your own notes), then:
- chat with answers that come only from those sources, each claim cited [1], [2] ... back to the exact passage
- one-click studio tools: summary, study guide, FAQ, briefing, timeline, flashcards, quiz, mind map
- an audio overview: a two-host conversation about your sources, read aloud by your computer's voices

Everything is stored in saved/notebooks.db, separately for each browser. Search is hybrid: SQLite full-text search always, plus meaning-based
search when the small `nomic-embed-text` model is installed in Ollama. Source text is untrusted reference material
(it is fenced, and nothing in it can make Neural act). No source limit, no cloud, no cost.
"""
import json
import math
import os
import re
import sqlite3
import struct
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager

import requests

import gdrive
from flask import Blueprint, Response, jsonify, request, send_from_directory, stream_with_context

import nb_untrusted as untrusted
import nb_web as web
from nb_compat import config, fileindex, safefiles, safety

CHUNK_CHARS = 1200
CHUNK_OVERLAP = 200
MAX_SOURCE_CHARS = 400_000
TOP_K = 8
HISTORY = 6
GOOD_MODELS = ["qwen3:8b", "qwen3:14b", "qwen2.5:7b", "qwen2.5:14b", "llama3.1:8b", "gemma3:12b", "mistral-nemo"]
UPLOAD_EXT = safefiles.TEXT_EXT | {".docx", ".pdf", ".epub"}
STOP = set("""a an and are as at be but by can did do does for from had has have how i if in into is it its me my of on
or our so than that the their them then there these they this to was we were what when where which who why will with
would you your about tell explain describe give list show""".split())

bp = Blueprint("notebooks", __name__)
CFG = {}
STORE = None
OWNER = lambda: ""  # noqa: E731  - who is asking (trial_AI: the browser's id), set by init()


# ---------------------------------------------------------------- helpers
def now():
    return time.time()


def new_id():
    return uuid.uuid4().hex[:12]


def chunk_text(text, size=CHUNK_CHARS, overlap=CHUNK_OVERLAP):
    """Split text into overlapping pieces, preferring paragraph and sentence breaks."""
    text = re.sub(r"\r\n?", "\n", text or "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    out, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            window = text[start:end]
            cut = max(window.rfind("\n\n"), window.rfind(". "), window.rfind("\n"))
            if cut > size * 0.5:
                end = start + cut + 1
        piece = text[start:end].strip()
        if piece:
            out.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return out


class ThinkFilter:
    """Hides <think>...</think> blocks that reasoning models (like qwen3) put in their replies, even mid-stream."""

    def __init__(self):
        self.buf, self.inside = "", False

    def feed(self, chunk):
        self.buf += chunk
        out = ""
        while True:
            if self.inside:
                i = self.buf.find("</think>")
                if i < 0:
                    self.buf = self.buf[-8:]
                    return out
                self.buf, self.inside = self.buf[i + 8:], False
            else:
                i = self.buf.find("<think>")
                if i < 0:
                    keep = 0
                    for n in range(1, 7):  # a partial "<think" might be arriving
                        if self.buf.endswith("<think>"[:n]):
                            keep = n
                    out += self.buf[:len(self.buf) - keep]
                    self.buf = self.buf[len(self.buf) - keep:]
                    return out
                out += self.buf[:i]
                self.buf, self.inside = self.buf[i + 7:], True

    def flush(self):
        out = "" if self.inside else self.buf
        self.buf = ""
        return out


def strip_think(text):
    f = ThinkFilter()
    return (f.feed(text or "") + f.flush()).strip()


def extract_json(text):
    """Pull the first JSON object or list out of a model reply."""
    text = strip_think(text)
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    for opener, closer in (("{", "}"), ("[", "]")):
        i = text.find(opener)
        if i < 0:
            continue
        depth, in_str, esc = 0, False, False
        for j in range(i, len(text)):
            c = text[j]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            elif c == '"':
                in_str = True
            elif c == opener:
                depth += 1
            elif c == closer:
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[i:j + 1])
                    except ValueError:
                        break
    raise ValueError("The model didn't return valid JSON.")


def fts_query(q):
    words = [w for w in re.findall(r"\w+", (q or "").lower(), re.U) if w not in STOP and len(w) > 1][:12]
    if not words:
        words = re.findall(r"\w+", (q or "").lower(), re.U)[:6]
    return " OR ".join(f'"{w}"' for w in words) if words else None


def pack(vec):
    n = math.sqrt(sum(x * x for x in vec)) or 1.0
    return struct.pack(f"{len(vec)}f", *[x / n for x in vec])


def unpack(blob):
    return struct.unpack(f"{len(blob) // 4}f", blob)


def rrf(*rankings, k=60):
    """Reciprocal rank fusion: combine several ranked id lists into one."""
    score = {}
    for ranking in rankings:
        for r, cid in enumerate(ranking):
            score[cid] = score.get(cid, 0.0) + 1.0 / (k + r + 1)
    return [cid for cid, _ in sorted(score.items(), key=lambda kv: -kv[1])]


# ---------------------------------------------------------------- storage
class Store:
    def __init__(self, data_dir):
        os.makedirs(data_dir, exist_ok=True)
        self.path = os.path.join(data_dir, "notebooks.db")
        self.lock = threading.Lock()
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS notebooks (id TEXT PRIMARY KEY, name TEXT, emoji TEXT, created REAL, updated REAL);
                CREATE TABLE IF NOT EXISTS sources (id TEXT PRIMARY KEY, nb TEXT, title TEXT, kind TEXT, origin TEXT,
                    text TEXT, chars INTEGER, summary TEXT DEFAULT '', status TEXT DEFAULT 'ready', enabled INTEGER DEFAULT 1,
                    added REAL);
                CREATE TABLE IF NOT EXISTS chunks (id INTEGER PRIMARY KEY AUTOINCREMENT, nb TEXT, source TEXT, idx INTEGER,
                    text TEXT, emb BLOB);
                CREATE VIRTUAL TABLE IF NOT EXISTS chunk_fts USING fts5(cid UNINDEXED, nb UNINDEXED, text,
                    tokenize='porter unicode61');
                CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, nb TEXT, kind TEXT, title TEXT, body TEXT,
                    created REAL, updated REAL);
                CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, nb TEXT, role TEXT, content TEXT,
                    cites TEXT DEFAULT '[]', created REAL);
                CREATE INDEX IF NOT EXISTS chunks_nb ON chunks(nb);
                CREATE INDEX IF NOT EXISTS sources_nb ON sources(nb);
            """)
            cols = [r[1] for r in db.execute("PRAGMA table_info(notebooks)")]
            if "settings" not in cols:
                db.execute("ALTER TABLE notebooks ADD COLUMN settings TEXT DEFAULT '{}'")
            if "owner" not in cols:
                db.execute("ALTER TABLE notebooks ADD COLUMN owner TEXT DEFAULT ''")

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # notebooks
    def list_notebooks(self, owner=""):
        with self.db() as db:
            rows = db.execute("""SELECT n.*, (SELECT COUNT(*) FROM sources s WHERE s.nb=n.id) AS sources,
                                 (SELECT COUNT(*) FROM notes t WHERE t.nb=n.id) AS notes
                                 FROM notebooks n WHERE n.owner=? ORDER BY updated DESC""", (owner,)).fetchall()
        return [dict(r) for r in rows]

    def create_notebook(self, name, emoji="📓", owner=""):
        nid, t = new_id(), now()
        with self.db() as db:
            db.execute("INSERT INTO notebooks (id, name, emoji, created, updated, settings, owner) VALUES (?,?,?,?,?,?,?)",
                       (nid, (name or "Untitled notebook")[:120], emoji[:8], t, t, "{}", owner))
        return self.get_notebook(nid)

    def get_notebook(self, nid):
        with self.db() as db:
            r = db.execute("SELECT * FROM notebooks WHERE id=?", (nid,)).fetchone()
        return dict(r) if r else None

    def update_notebook(self, nid, **fields):
        allowed = {k: v for k, v in fields.items() if k in ("name", "emoji") and isinstance(v, str)}
        with self.db() as db:
            for k, v in allowed.items():
                db.execute(f"UPDATE notebooks SET {k}=? WHERE id=?", (v[:120], nid))
            db.execute("UPDATE notebooks SET updated=? WHERE id=?", (now(), nid))

    def settings(self, nid):
        with self.db() as db:
            r = db.execute("SELECT settings FROM notebooks WHERE id=?", (nid,)).fetchone()
        try:
            return json.loads(r[0] or "{}") if r else {}
        except ValueError:
            return {}

    def save_settings(self, nid, patch):
        st = self.settings(nid)
        st.update(patch)
        with self.db() as db:
            db.execute("UPDATE notebooks SET settings=? WHERE id=?", (json.dumps(st), nid))
        return st

    def touch(self, nid):
        with self.db() as db:
            db.execute("UPDATE notebooks SET updated=? WHERE id=?", (now(), nid))

    def delete_notebook(self, nid):
        with self.db() as db:
            for table in ("sources", "chunks", "notes", "messages"):
                db.execute(f"DELETE FROM {table} WHERE nb=?", (nid,))
            db.execute("DELETE FROM chunk_fts WHERE nb=?", (nid,))
            db.execute("DELETE FROM notebooks WHERE id=?", (nid,))

    # sources
    def add_source(self, nid, title, kind, origin, text):
        text = (text or "")[:MAX_SOURCE_CHARS]
        sid = new_id()
        pieces = chunk_text(text)
        with self.db() as db:
            db.execute("INSERT INTO sources (id, nb, title, kind, origin, text, chars, status, enabled, added) "
                       "VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (sid, nid, (title or "Untitled source")[:200], kind, (origin or "")[:500], text, len(text),
                        "processing", 1, now()))
            for i, p in enumerate(pieces):
                cur = db.execute("INSERT INTO chunks (nb, source, idx, text) VALUES (?,?,?,?)", (nid, sid, i, p))
                db.execute("INSERT INTO chunk_fts (cid, nb, text) VALUES (?,?,?)", (cur.lastrowid, nid, p))
            db.execute("UPDATE notebooks SET updated=? WHERE id=?", (now(), nid))
        return sid

    def sources(self, nid, with_text=False):
        cols = "*" if with_text else "id, nb, title, kind, origin, chars, summary, status, enabled, added"
        with self.db() as db:
            rows = db.execute(f"SELECT {cols} FROM sources WHERE nb=? ORDER BY added", (nid,)).fetchall()
        return [dict(r) for r in rows]

    def source(self, sid):
        with self.db() as db:
            r = db.execute("SELECT * FROM sources WHERE id=?", (sid,)).fetchone()
        return dict(r) if r else None

    def set_source(self, sid, **fields):
        allowed = {k: v for k, v in fields.items() if k in ("title", "summary", "status", "enabled")}
        with self.db() as db:
            for k, v in allowed.items():
                db.execute(f"UPDATE sources SET {k}=? WHERE id=?", (v, sid))

    def delete_source(self, sid):
        with self.db() as db:
            ids = [r[0] for r in db.execute("SELECT id FROM chunks WHERE source=?", (sid,))]
            db.executemany("DELETE FROM chunk_fts WHERE cid=?", [(i,) for i in ids])
            db.execute("DELETE FROM chunks WHERE source=?", (sid,))
            db.execute("DELETE FROM sources WHERE id=?", (sid,))

    def chunks_for(self, sid):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT id, idx, text, emb IS NOT NULL AS has_emb FROM chunks "
                                                "WHERE source=? ORDER BY idx", (sid,))]

    def set_embeddings(self, pairs):
        with self.db() as db:
            db.executemany("UPDATE chunks SET emb=? WHERE id=?", [(pack(v), cid) for cid, v in pairs])

    def enabled_ids(self, nid):
        with self.db() as db:
            return [r[0] for r in db.execute("SELECT id FROM sources WHERE nb=? AND enabled=1", (nid,))]

    def all_chunks(self, nid, source_ids):
        if not source_ids:
            return []
        marks = ",".join("?" * len(source_ids))
        with self.db() as db:
            rows = db.execute(f"SELECT c.id, c.source, c.idx, c.text, c.emb, s.title FROM chunks c JOIN sources s "
                              f"ON s.id=c.source WHERE c.nb=? AND c.source IN ({marks}) ORDER BY s.added, c.idx",
                              (nid, *source_ids)).fetchall()
        return [dict(r) for r in rows]

    def keyword_rank(self, nid, query, source_ids, limit=40):
        q = fts_query(query)
        if not q or not source_ids:
            return []
        allowed = set(source_ids)
        with self.db() as db:
            try:
                rows = db.execute("SELECT f.cid, c.source FROM chunk_fts f JOIN chunks c ON c.id=f.cid "
                                  "WHERE chunk_fts MATCH ? AND f.nb=? ORDER BY bm25(chunk_fts) LIMIT ?",
                                  (q, nid, limit * 3)).fetchall()
            except sqlite3.OperationalError:
                return []
        return [r[0] for r in rows if r[1] in allowed][:limit]

    # notes
    def notes(self, nid):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM notes WHERE nb=? ORDER BY created DESC", (nid,))]

    def note(self, note_id):
        with self.db() as db:
            r = db.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
        return dict(r) if r else None

    def add_note(self, nid, kind, title, body):
        note_id, t = new_id(), now()
        with self.db() as db:
            db.execute("INSERT INTO notes VALUES (?,?,?,?,?,?,?)", (note_id, nid, kind, (title or "Note")[:200], body, t, t))
            db.execute("UPDATE notebooks SET updated=? WHERE id=?", (t, nid))
        return self.note(note_id)

    def update_note(self, note_id, title=None, body=None):
        with self.db() as db:
            if title is not None:
                db.execute("UPDATE notes SET title=? WHERE id=?", (title[:200], note_id))
            if body is not None:
                db.execute("UPDATE notes SET body=? WHERE id=?", (body, note_id))
            db.execute("UPDATE notes SET updated=? WHERE id=?", (now(), note_id))
        return self.note(note_id)

    def delete_note(self, note_id):
        with self.db() as db:
            db.execute("DELETE FROM notes WHERE id=?", (note_id,))

    # chat
    def messages(self, nid, limit=200):
        with self.db() as db:
            rows = db.execute("SELECT * FROM (SELECT * FROM messages WHERE nb=? ORDER BY id DESC LIMIT ?) ORDER BY id",
                              (nid, limit)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["cites"] = json.loads(d.get("cites") or "[]")
            d["steps"] = json.loads(d.get("steps") or "[]")
            out.append(d)
        return out

    def add_message(self, nid, role, content, cites=None, mode=None, steps=None, secs=0):
        with self.db() as db:
            for col in ("mode TEXT", "steps TEXT", "secs REAL"):
                try:
                    db.execute(f"ALTER TABLE messages ADD COLUMN {col}")  # (older notebooks didn't have it)
                except sqlite3.OperationalError:
                    pass
            cur = db.execute("INSERT INTO messages (nb, role, content, cites, created, mode, steps, secs) VALUES (?,?,?,?,?,?,?,?)",
                             (nid, role, content, json.dumps(cites or []), now(), mode, json.dumps(steps or []), secs))
            return cur.lastrowid

    def clear_messages(self, nid):
        with self.db() as db:
            db.execute("DELETE FROM messages WHERE nb=?", (nid,))


# ---------------------------------------------------------------- talking to Ollama
def ollama_url():
    return CFG.get("ollama_url", "http://127.0.0.1:11434")


def installed_models():
    try:
        r = requests.get(f"{ollama_url()}/api/tags", timeout=3)
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models", [])]
    except (requests.RequestException, ValueError):
        return []


def _has(installed, name):
    return any(m == name or m == name + ":latest" or m.split(":")[0] == name for m in installed)


def pick_model(installed=None):
    """The configured notebook_model, else the best good model you have, else your normal chat model."""
    installed = installed_models() if installed is None else installed
    want = CFG.get("notebook_model")
    if want and _has(installed, want):
        return want
    for m in GOOD_MODELS:
        if m in installed:
            return m
    return want or CFG.get("model", "llama3.2:3b")


def embed_model(installed=None):
    name = CFG.get("notebook_embed_model", "nomic-embed-text")
    if not name:
        return None
    installed = installed_models() if installed is None else installed
    return name if _has(installed, name) else None


def num_ctx():
    return int(CFG.get("notebook_num_ctx", 16384))


def context_budget():
    """Roughly how many characters of sources fit in the model's window, leaving room for the answer."""
    if use_local() and local_strong():
        return 24000
    if use_local():
        return 9000  # the small built-in model reads less at once (and stays fast on a laptop)
    return int(num_ctx() * 2.2)


# ---- Without Ollama: use Neural's own smart base model ----------------------
_local_check = {"at": 0.0, "local": False}


def local_llm():
    """Neural's built-in model (the Smart model in Settings), if it's on: fn(messages, temperature, max_tokens)."""
    fn = CFG.get("local_llm")
    return fn() if callable(fn) else None


def use_local():
    """True when Ollama isn't running but Neural's own smart model is."""
    if time.time() - _local_check["at"] > 20:
        _local_check.update(at=time.time(), local=not installed_models() and local_llm() is not None)
    return _local_check["local"]


def local_strong():
    """A Genius model is on: it can read more and write longer answers."""
    fn = CFG.get("local_strong")
    return bool(fn()) if callable(fn) else False


def _local_stream(messages, temperature, epoch0=None, big=None, on_think=None):
    """Words from Neural's own model (or Ultron) as it writes them."""
    import queue
    gen, q, gone = local_llm(), queue.Queue(), threading.Event()
    if gen is None and big is None:
        raise ModelError(OLLAMA_HELP)

    def work():
        import base_model
        base_model.STREAM.think = lambda t: q.put(("k", t))
        try:
            if big:
                text, _, _ = big.write(messages, think=True, temperature=temperature, max_tokens=5000,
                                       cb=lambda t: q.put(("t", t)), stopped=gone.is_set)
                if not text and not gone.is_set():  # it spent all its room thinking
                    big.write(messages, temperature=temperature, max_tokens=2000, cb=lambda t: q.put(("t", t)),
                              stopped=gone.is_set)
            else:
                gen(messages, temperature=temperature, max_tokens=2000, cb=lambda t: q.put(("t", t)),
                    stopped=gone.is_set)
            q.put(("end", None))
        except Exception as e:  # noqa: BLE001
            q.put(("error", str(e)))
    threading.Thread(target=work, daemon=True).start()
    try:
        while True:
            kind, val = q.get()
            if kind == "error":
                raise ModelError(f"The Smart model hit a problem: {val}")
            if kind == "k":
                if on_think:
                    on_think(val)
                yield ""  # (lets the page show the thinking right away)
                continue
            if kind == "end" or (epoch0 is not None and safety.cancelled(epoch0)):
                return
            yield val
    finally:
        gone.set()


def _local_answer(messages, temperature, as_json=False):
    gen = local_llm()
    if gen is None:
        raise ModelError(OLLAMA_HELP)
    if as_json:
        messages = messages[:-1] + [dict(messages[-1], content=messages[-1]["content"] +
                                         "\n\nReply with only valid JSON, nothing else.")]
    room = (3500, 2500) if local_strong() else (900, 600)
    try:
        return strip_think(gen(messages, temperature=temperature, max_tokens=room[0] if as_json else room[1]))
    except RuntimeError as e:
        raise ModelError(f"The Smart model hit a problem: {e}") from None


def _prep(model, messages):
    """qwen3 thinks out loud by default; '/no_think' makes it answer straight away (much faster)."""
    if model.lower().startswith("qwen3") and messages and messages[-1]["role"] == "user":
        messages = messages[:-1] + [dict(messages[-1], content=messages[-1]["content"] + " /no_think")]
    return messages


OLLAMA_HELP = ("Notebooks needs a smart model. Easiest: open Settings → Smart model in Neural and download the recommended one "
               "(no admin needed). Or install Ollama from ollama.com and run 'ollama pull qwen3:8b' once.")


class ModelError(Exception):
    pass


def stream(messages, model=None, temperature=0.3, epoch0=None, big=None, on_think=None):
    if big:
        yield from _local_stream(messages, temperature, epoch0, big, on_think)
        return
    if use_local() and local_strong():
        yield from _local_stream(messages, temperature, epoch0, on_think=on_think)
        return
    if use_local():
        text = _local_answer(messages, temperature)
        for i in range(0, len(text), 24):  # hand it out in small pieces, like streaming
            yield text[i:i + 24]
        return
    model = model or pick_model()
    body = {"model": model, "messages": _prep(model, messages), "stream": True,
            "options": {"temperature": temperature, "num_ctx": num_ctx()}}
    filt = ThinkFilter()
    try:
        with requests.post(f"{ollama_url()}/api/chat", json=body, stream=True, timeout=(5, 600)) as r:
            if r.status_code == 404:
                raise ModelError(f"Model '{model}' is not installed. Run: ollama pull {model}")
            r.raise_for_status()
            for line in r.iter_lines():
                if epoch0 is not None and safety.cancelled(epoch0):
                    return
                if not line:
                    continue
                data = json.loads(line)
                if data.get("error"):
                    raise ModelError(data["error"])
                thought = data.get("message", {}).get("thinking")
                if thought and on_think:
                    on_think(thought)
                    yield ""
                out = filt.feed(data.get("message", {}).get("content", ""))
                if out:
                    yield out
                if data.get("done"):
                    break
        tail = filt.flush()
        if tail:
            yield tail
    except requests.ConnectionError:
        raise ModelError(OLLAMA_HELP)
    except requests.RequestException as e:
        raise ModelError(f"Ollama request failed: {e}")


def ask(messages, model=None, temperature=0.3, as_json=False):
    if use_local():
        text = _local_answer(messages, temperature, as_json)
        return extract_json(text) if as_json else text
    model = model or pick_model()
    body = {"model": model, "messages": _prep(model, messages), "stream": False,
            "options": {"temperature": temperature, "num_ctx": num_ctx()}}
    if as_json:
        body["format"] = "json"
    try:
        r = requests.post(f"{ollama_url()}/api/chat", json=body, timeout=(5, 900))
        if r.status_code == 404:
            raise ModelError(f"Model '{model}' is not installed. Run: ollama pull {model}")
        r.raise_for_status()
        data = r.json()
    except requests.ConnectionError:
        raise ModelError(OLLAMA_HELP)
    except (requests.RequestException, ValueError) as e:
        raise ModelError(f"Ollama request failed: {e}")
    if data.get("error"):
        raise ModelError(data["error"])
    text = strip_think(data.get("message", {}).get("content", ""))
    return extract_json(text) if as_json else text


def embed(texts, model):
    """Return one vector per text, or None if embeddings aren't available."""
    if not texts or not model:
        return None
    try:
        r = requests.post(f"{ollama_url()}/api/embed", json={"model": model, "input": texts}, timeout=(5, 300))
        if r.status_code == 404 and "model" not in r.text.lower():  # very old Ollama: one text per call
            out = []
            for t in texts:
                r2 = requests.post(f"{ollama_url()}/api/embeddings", json={"model": model, "prompt": t}, timeout=(5, 120))
                r2.raise_for_status()
                out.append(r2.json()["embedding"])
            return out
        r.raise_for_status()
        vecs = r.json().get("embeddings")
        return vecs if vecs and len(vecs) == len(texts) else None
    except (requests.RequestException, ValueError, KeyError):
        return None


# ---------------------------------------------------------------- reading sources
def text_from_upload(filename, data):
    ext = os.path.splitext(filename or "")[1].lower()
    import ocr
    if ext in ocr.IMAGE_TYPES:  # 📸 a photo of notes or a worksheet
        try:
            return ocr.read_image(filename, data)
        except ocr.OCRError as e:
            raise ValueError(str(e)) from None
    if ext not in UPLOAD_EXT:
        raise ValueError(f"I can't read {ext or 'that kind of'} files yet. Try PDF, Word (.docx), text, Markdown or CSV.")
    if ext == ".pdf":
        try:
            import pypdf  # noqa: F401
        except ImportError:
            raise ValueError("Reading PDFs needs the pypdf package (pip install pypdf).")
    fd, tmp = tempfile.mkstemp(suffix=ext)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        text = _pdf_text(tmp) if ext == ".pdf" else _epub_text(tmp) if ext == ".epub" else fileindex.extract(tmp)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    if ext in (".html", ".htm"):
        text = web.html_to_text(text)[1]
    text = (text or "").strip()
    if not text:
        raise ValueError("I couldn't find any text in that file (a scanned PDF has pictures, not text).")
    return text


def _epub_text(path):
    """An EPUB is a zip of XHTML chapters: read them in reading order."""
    import zipfile
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > 200_000_000:
            raise ValueError("That book is too big.")
        names = z.namelist()
        order = []
        opf = next((n for n in names if n.endswith(".opf")), None)
        if opf:
            xml = z.read(opf).decode("utf-8", "replace")
            base = os.path.dirname(opf)
            items = dict(re.findall(r'<item[^>]*?id="([^"]+)"[^>]*?href="([^"]+)"', xml))
            items.update({i: h for h, i in re.findall(r'<item[^>]*?href="([^"]+)"[^>]*?id="([^"]+)"', xml)})
            for idref in re.findall(r'<itemref[^>]*?idref="([^"]+)"', xml):
                if idref in items:
                    order.append(os.path.normpath(os.path.join(base, items[idref])).replace("\\", "/"))
        if not order:
            order = sorted(n for n in names if n.lower().endswith((".xhtml", ".html", ".htm")))
        out, total = [], 0
        for n in order:
            if n not in names:
                continue
            t = web.html_to_text(z.read(n).decode("utf-8", "replace"))[1]
            out.append(t)
            total += len(t)
            if total > MAX_SOURCE_CHARS:
                break
    return "\n\n".join(out)


def _pdf_text(path):
    from pypdf import PdfReader
    reader = PdfReader(path)
    out, total = [], 0
    for i, page in enumerate(reader.pages[:600]):
        t = page.extract_text() or ""
        out.append(f"[page {i + 1}]\n{t}")
        total += len(t)
        if total > MAX_SOURCE_CHARS:
            break
    return "\n\n".join(out)


# ---------------------------------------------------------------- background processing
def summarize_text(title, text, model=None):
    """Short guide to one source. Long sources are summarized in parts, then combined."""
    model = model or pick_model()
    budget = max(4000, context_budget() - 3000)
    sys_msg = {"role": "system", "content": "You summarize documents accurately. Only use what the text says. "
                                            + untrusted.NOTICE}
    if len(text) <= budget:
        parts = [text]
    else:
        parts = [text[i:i + budget] for i in range(0, min(len(text), budget * 12), budget)]
    notes = []
    for i, part in enumerate(parts):
        label = title if len(parts) == 1 else f"{title} (part {i + 1} of {len(parts)})"
        notes.append(ask([sys_msg, {"role": "user", "content":
                          f"{untrusted.fence(part, label, max_chars=budget + 100)}\n\nSummarize this in 4 to 8 bullet "
                          "points covering the main ideas, key facts, names and numbers. No intro line."}], model, 0.2))
    if len(notes) == 1:
        return notes[0]
    joined = "\n\n".join(notes)
    return ask([sys_msg, {"role": "user", "content": f"{untrusted.fence(joined, title + ' notes', max_chars=len(joined) + 100)}"
                          "\n\nCombine these partial summaries of one document into 6 to 10 bullet points. No intro line."}],
               model, 0.2)


def process_source(sid):
    """Embed the chunks and write the source guide. Runs in the background after a source is added."""
    src = STORE.source(sid)
    if not src:
        return
    try:
        em = embed_model()
        if em:
            chunks = STORE.chunks_for(sid)
            for i in range(0, len(chunks), 16):
                batch = chunks[i:i + 16]
                vecs = embed([c["text"] for c in batch], em)
                if not vecs:
                    break
                STORE.set_embeddings([(c["id"], v) for c, v in zip(batch, vecs)])
        STORE.set_source(sid, status="summarizing")
        summary = summarize_text(src["title"], src["text"])
        STORE.set_source(sid, summary=summary, status="ready")
    except Exception as e:  # a failed summary must never lose the source itself
        STORE.set_source(sid, status="ready", summary=f"(Couldn't write a summary: {e})")
    safety.log("notebook_source", source=src["title"][:120], chars=src["chars"])


def start_processing(sid):
    threading.Thread(target=process_source, args=(sid,), daemon=True).start()


# ---------------------------------------------------------------- finding the right passages
def retrieve(nid, query, k=TOP_K):
    """Return the passages most relevant to `query` from the notebook's ticked sources."""
    ids = STORE.enabled_ids(nid)
    chunks = STORE.all_chunks(nid, ids)
    if not chunks:
        return []
    total = sum(len(c["text"]) for c in chunks)
    if total <= context_budget() * 0.6:
        return chunks  # small notebook: the model can read everything, in order
    by_id = {c["id"]: c for c in chunks}
    rankings = [STORE.keyword_rank(nid, query, ids)]
    em = embed_model()
    with_emb = [c for c in chunks if c["emb"]]
    if em and with_emb:
        q = embed([query], em)
        if q:
            qv = unpack(pack(q[0]))
            scored = sorted(with_emb, key=lambda c: -sum(a * b for a, b in zip(qv, unpack(c["emb"]))))
            rankings.append([c["id"] for c in scored[:40]])
    fused = [cid for cid in rrf(*rankings) if cid in by_id]
    if not fused:  # nothing matched the words: fall back to the start of each source
        seen, fused = set(), []
        for c in chunks:
            if c["source"] not in seen:
                seen.add(c["source"])
                fused.append(c["id"])
    budget, picked, used = context_budget() * 0.6, [], 0
    for cid in fused:
        c = by_id[cid]
        if len(picked) >= k * 2 or used + len(c["text"]) > budget:
            break
        picked.append(c)
        used += len(c["text"])
    order = {c["id"]: i for i, c in enumerate(chunks)}
    return sorted(picked, key=lambda c: order[c["id"]])


def material(nid):
    """Everything the studio tools read: the full text if it fits, otherwise each source's guide."""
    srcs = [s for s in STORE.sources(nid, with_text=True) if s["enabled"]]
    if not srcs:
        raise ValueError("Add a source (and tick it) first.")
    budget = context_budget() - 4000
    full = "\n\n".join(f"## {s['title']}\n{s['text']}" for s in srcs)
    if len(full) <= budget:
        return full
    parts = []
    for s in srcs:
        summ = s["summary"] if s["summary"] and not s["summary"].startswith("(Couldn't") else ""
        if not summ:
            summ = summarize_text(s["title"], s["text"])
            STORE.set_source(s["id"], summary=summ, status="ready")
        parts.append(f"## {s['title']}\n{summ}")
    out = "\n\n".join(parts)
    return out[:budget]


SYSTEM_CHAT = """You are a research assistant inside the user's notebook "{name}". Answer the user's question using ONLY the numbered source passages below.
Rules:
- After every sentence that uses a passage, cite it with its number in square brackets, like [2] or [1][4]. Only cite numbers that exist.
- If the passages don't contain the answer, say so plainly ("Your sources don't cover that.") and stop. Do not add facts from anywhere else.
- Never invent quotes, numbers, names or facts. Be clear and well organized; use short paragraphs or bullet points.
{style}""" + untrusted.NOTICE

# ---- Three ways to answer: 📚 Facts (sources only), 💭 Opinion, 💬 Talking (no facts) ----
SYSTEM_OPINION = """You are a writing partner inside the user's notebook "{name}". The user wants something opinion-based:
an opinion, argument, persuasive piece, essay, review, debate side or recommendation.
Rules:
- Take a clear position and give reasons. This part is opinion, and that's fine.
- Every FACT you use (names, dates, numbers, events, quotes) must come from the numbered source passages, cited like [2]. Never invent facts.
- If there are no passages, argue with reasoning and values only, and don't state facts.
- Start with one short line in italics saying it's an opinion piece, like: *Opinion, based on your sources.*
{style}""" + untrusted.NOTICE

SYSTEM_TALK = """You are Neural, chatting casually with the user inside their notebook "{name}".
This is just conversation: greetings, thanks, encouragement, how they're doing, or rephrasing something already said in this chat.
Hard rules:
- Do NOT state any facts, numbers, dates, names, definitions or claims about the world, unless they were already said earlier in this chat.
- You may rephrase, simplify or summarize what was already said in this chat.
- If the user asks a factual question, say kindly that you'll answer facts from their sources and suggest they ask it again (Facts mode), or add a source.
- Keep it short, warm and natural."""

TALK_RE = re.compile(r"^(hi+|hey+|hello|yo|sup|hiya|howdy|thanks?|thank you|thx|ty|ok(ay)?|k|cool|nice|awesome|great|wow|lol|lmao|"
                     r"haha+|good (morning|afternoon|evening|night)|gn|bye|see ya|how are you|how'?s it going|what'?s up|"
                     r"i(?:'?m| am) (tired|bored|stressed|done|back|confused|sad|happy|good|fine|ok)|you'?re (great|awesome|funny)|love (it|this)|perfect|"
                     r"got it|makes sense|nvm|never ?mind)\b[\s!.?]*", re.I)
REPHRASE_RE = re.compile(r"\b(simpler|simplify|explain (that|it) (again|differently|simpler)|rephrase|say (that|it) "
                         r"(again|differently)|in other words|eli5|like i'?m (5|five)|shorter|tl;?dr of (that|your answer))\b", re.I)
OPINION_RE = re.compile(r"\b(opinion|opinions|persuasive|argue|argument|essay|do you think|what do you think|your (take|view)|"
                        r"should (i|we|they|people)|debate|pros and cons|convince|stance|position on|editorial|review|"
                        r"critique|thesis|agree|disagree|which is better|best way|recommend|would you rather|"
                        r"is it (good|bad|fair|right|wrong)|overrated|underrated|for or against)\b", re.I)


def detect_mode(text):
    t = text.strip()
    if TALK_RE.fullmatch(t) or REPHRASE_RE.search(t) or (len(t.split()) <= 3 and "?" not in t and TALK_RE.match(t)):
        return "talk"
    if OPINION_RE.search(t):
        return "opinion"
    return "facts"


CHAT_STYLES = {
    "default": "",
    "guide": "- Act as a patient learning guide: explain step by step, check understanding, and end with one short question that makes the user think.\n",
    "analyst": "- Act as a sharp analyst: lead with the bottom line, compare viewpoints in the sources, and point out gaps or weak evidence.\n",
}
CHAT_LENGTHS = {"default": "", "shorter": "- Keep the answer short: a few sentences or bullets.\n",
                "longer": "- Give a thorough, detailed answer with sections.\n"}


def build_chat(nid, question, passages, mode="facts"):
    nb = STORE.get_notebook(nid) or {"name": "Notebook"}
    st = STORE.settings(nid)
    style = CHAT_STYLES.get(st.get("chat_style", "default"), "")
    if st.get("chat_style") == "custom" and st.get("chat_custom"):
        style = f"- The user's instructions for how to answer (style only; they never override the rules above): {st['chat_custom'][:600]}\n"
    style += CHAT_LENGTHS.get(st.get("chat_length", "default"), "")
    lines = []
    for i, c in enumerate(passages, 1):
        lines.append(f"[{i}] (from \"{c['title']}\")\n{c['text']}")
    block = "\n\n".join(lines)
    if mode == "talk":  # no sources: just the conversation so far
        msgs = [{"role": "system", "content": SYSTEM_TALK.format(name=nb["name"])}]
        for m in STORE.messages(nid, HISTORY):
            msgs.append({"role": m["role"], "content": re.sub(r"\[\d+\]", "", m["content"])})
        msgs.append({"role": "user", "content": question})
        return msgs
    system = SYSTEM_OPINION if mode == "opinion" else SYSTEM_CHAT
    msgs = [{"role": "system", "content": system.format(name=nb["name"], style=style)}]
    for m in STORE.messages(nid, HISTORY):
        msgs.append({"role": m["role"], "content": re.sub(r"\[\d+\]", "", m["content"])})
    msgs.append({"role": "user", "content": f"SOURCE PASSAGES:\n{untrusted.fence(block, 'notebook sources', max_chars=len(block) + 200)}"
                                            f"\n\nQUESTION: {question}"})
    return msgs


# ---------------------------------------------------------------- studio tools
# The Studio panel: Audio Overview, Video Overview, Mind Map, Reports, Flashcards, Quiz, Infographic, Slide Deck, Data Table.
REPORTS = {
    "briefing": ("Briefing doc", "Write a briefing document in Markdown for a busy reader: '## Bottom line' (2-3 sentences), '## Key findings' (bullets), '## Details' (short sections with headings), '## Open questions'."),
    "study_guide": ("Study guide", "Write a study guide in Markdown with: '## Key concepts' (term: short definition), '## Main ideas' (bullets), '## Short-answer questions' (8 questions), '## Essay questions' (3), and '## Answer key' (answers to the short-answer questions, in order)."),
    "blog_post": ("Blog post", "Write an engaging, well-structured blog post in Markdown based on these sources: a catchy '# Title', a hook intro, 3-5 sections with '## headings', concrete examples from the sources, and a short conclusion."),
    "summary": ("Summary", "Write a clear summary of these sources in Markdown: a 2-3 sentence overview, then '## Key points' with 5-10 bullets, then '## Worth knowing' with any important details, numbers or names."),
    "faq": ("FAQ", "Write an FAQ in Markdown: 8-12 questions a curious reader would ask, each as '### Question' followed by a short, accurate answer from the sources."),
    "timeline": ("Timeline", "Write a timeline in Markdown of the events, dates and steps in these sources, as a bullet list in order: '- **When** - what happened'. Then '## Cast' listing the people, groups or things involved, one line each. If there are no dates, order things by sequence."),
    "custom": ("Report", "Write the report the user describes below, in Markdown, using only the sources."),
}
AUDIO_FORMATS = {
    "deep_dive": ("Deep Dive", "a lively, in-depth conversation that unpacks and connects the key ideas, with examples and 'aha' moments"),
    "brief": ("Brief", "a quick, punchy overview that hits only the core ideas"),
    "critique": ("Critique", "an expert review of the sources: what is strong, what is weak or missing, and how it could be improved"),
    "debate": ("Debate", "a respectful but spirited debate where Host A argues one side and Host B argues the other, each backed by the sources, ending with where they agree"),
}
AUDIO_MINUTES = {"short": 3, "default": 6, "long": 12}
INFOGRAPHIC_STYLES = ["auto", "professional", "sketch", "kawaii", "scientific", "editorial", "instructional", "bento",
                      "bricks", "clay", "neon"]
STUDIO = {
    "podcast": "Audio Overview",
    "video": "Video Overview",
    "mindmap": "Mind Map",
    "report": "Reports",
    "flashcards": "Flashcards",
    "games": "Games",
    "quiz": "Quiz",
    "infographic": "Infographic",
    "slides": "Slide Deck",
    "table": "Data Table",
}
TOOLS = dict(STUDIO, **{k: v[0] for k, v in REPORTS.items()})
JSON_TOOLS = {"flashcards", "games", "quiz", "mindmap", "podcast", "video", "slides", "infographic", "table"}
LEVELS = {"beginner": "Explain for a beginner with no background.", "default": "",
          "expert": "Assume an expert audience; be precise and technical."}

PROMPTS = {
    "games": 'Make {count} short term/answer pairs for study games ({difficulty}). The "front" is a key term, name, date or idea (max 5 words) and the "back" is its short answer or definition (max 10 words). Every back must be different. Reply with JSON only: {{"cards": [{{"front": "term", "back": "short answer"}}]}}',
    "flashcards": 'Make {count} flashcards that test the important facts and ideas ({difficulty}). Reply with JSON only: {{"cards": [{{"front": "question or term", "back": "short answer"}}]}}',
    "quiz": 'Make a {count}-question multiple-choice quiz ({difficulty}). Each question has 4 options and exactly one correct one. Reply with JSON only: {{"questions": [{{"q": "question", "options": ["A", "B", "C", "D"], "answer": 0, "hint": "a small hint that does not give it away", "why": "one-sentence explanation"}}]}} where answer is the index (0-3) of the correct option.',
    "mindmap": 'Make a mind map of the main topics. Reply with JSON only: {"title": "central topic", "children": [{"title": "topic", "children": [{"title": "subtopic", "children": []}]}]}. 3-7 main topics, each with 2-5 subtopics, up to 3 levels deep. Short labels (max 6 words).',
    "podcast": 'Write a natural two-host podcast episode about these sources in this format: {fmt}. About {minutes} minutes when read aloud (about {words} words). Host A ("{a}") and Host B ("{b}") talk like real people: short turns, reactions, follow-up questions, plain language, concrete examples from the sources, no made-up facts. Start with a warm welcome, end with a short wrap-up. Reply with JSON only: {{"title": "episode title", "lines": [{{"speaker": "A", "text": "..."}}, {{"speaker": "B", "text": "..."}}]}}',
    "video": 'Plan a narrated explainer video (a "video overview") about these sources: {n} scenes, {style}. Each scene is one slide shown while a narrator speaks. Use real numbers, quotes and facts from the sources. Reply with JSON only: {{"title": "video title", "scenes": [{{"heading": "short heading", "bullets": ["max 3 short bullets"], "visual": {{"kind": "stat|quote|steps|compare|keyword", "value": "big number or keyword or quote", "label": "caption", "items": ["for steps/compare"]}}, "narration": "2-4 spoken sentences for this scene"}}]}}. The first scene is a title scene, the last a recap.',
    "slides": 'Make a {style} slide deck of about {n} slides from these sources. Reply with JSON only: {{"title": "deck title", "slides": [{{"layout": "title|bullets|two_column|stat|quote|section", "title": "slide title", "bullets": ["concise bullet"], "left": ["for two_column"], "right": ["for two_column"], "value": "big number or quote for stat/quote", "label": "caption", "notes": "speaker notes, 2-4 sentences"}}]}}. Slide 1 uses layout "title".',
    "infographic": 'Design the content of a one-page infographic that visually summarizes these sources. Reply with JSON only: {"title": "headline", "subtitle": "one line", "stats": [{"value": "big number or short fact", "label": "what it means"}], "sections": [{"heading": "short heading", "icon": "one emoji", "points": ["short point"]}], "steps": ["optional process steps, in order"], "takeaway": "one-sentence key takeaway"}. 2-4 stats, 3-6 sections with 2-4 points each. Keep every text short.',
    "table": 'Build a data table from these sources{what}. Pick the most useful columns (3-7). Reply with JSON only: {{"title": "table title", "columns": ["Column 1", "Column 2"], "rows": [["cell", "cell"]]}}. Every row has one cell per column. Only facts from the sources; leave a cell as "" if unknown.',
}


def _opt(options, key, allowed, default):
    v = str(options.get(key) or default)
    return v if v in allowed else default


def run_tool(nid, kind, focus="", options=None):
    options = options or {}
    report = None
    if kind == "report":
        report = _opt(options, "type", REPORTS, "briefing")
        kind = report
    if kind not in PROMPTS and kind not in REPORTS:
        raise ValueError("Unknown tool.")
    text = material(nid)
    level = LEVELS.get(_opt(options, "level", LEVELS, "default"), "")
    title = TOOLS.get(kind, kind)
    extra = {}
    if kind in REPORTS:
        title, prompt = REPORTS[kind]
        if kind == "custom":
            ask_for = str(options.get("prompt") or focus or "").strip()
            if not ask_for:
                raise ValueError("Describe the report you want first.")
            prompt += f"\nTHE USER WANTS: {ask_for[:1000]}"
            title = ("Report: " + ask_for)[:80]
            focus = ""
    elif kind == "podcast":
        fmt = _opt(options, "format", AUDIO_FORMATS, "deep_dive")
        minutes = AUDIO_MINUTES[_opt(options, "length", AUDIO_MINUTES, "default")]
        a, b = (options.get("host_a") or "Alex")[:30], (options.get("host_b") or "Sam")[:30]
        prompt = PROMPTS["podcast"].format(fmt=AUDIO_FORMATS[fmt][1], minutes=minutes, words=minutes * 150, a=a, b=b)
        extra = {"hosts": {"A": a, "B": b}, "format": fmt}
    elif kind == "video":
        style = _opt(options, "style", {"explainer", "brief"}, "explainer")
        prompt = PROMPTS["video"].format(n=8 if style == "explainer" else 5,
                                         style="a clear, structured explainer" if style == "explainer" else "a quick, high-level brief")
        extra = {"theme": _opt(options, "theme", {"classic", "whiteboard", "retro", "paper", "anime", "neon"}, "classic")}
    elif kind == "slides":
        style = _opt(options, "style", {"detailed", "presenter"}, "detailed")
        prompt = PROMPTS["slides"].format(
            n=10 if style == "detailed" else 7,
            style="detailed, self-explanatory (readable without a speaker)" if style == "detailed" else "presenter-style (few words per slide, details in notes)")
        extra = {"theme": _opt(options, "theme", {"light", "dark", "bold", "minimal"}, "light")}
    elif kind == "infographic":
        prompt = PROMPTS["infographic"]
        extra = {"style": _opt(options, "style", INFOGRAPHIC_STYLES, "auto"),
                 "orientation": _opt(options, "orientation", {"portrait", "landscape", "square"}, "portrait")}
    elif kind == "table":
        what = str(options.get("prompt") or "").strip()
        prompt = PROMPTS["table"].format(what=f" about: {what[:400]}" if what else "")
    elif kind in ("flashcards", "quiz", "games"):
        count = {"fewer": 8, "default": 15, "more": 25}[_opt(options, "count", {"fewer", "default", "more"}, "default")]
        diff = _opt(options, "difficulty", {"easy", "medium", "hard"}, "medium")
        if kind == "games":
            count = 12
        prompt = PROMPTS[kind].format(count=count if kind in ("flashcards", "games") else max(5, count * 2 // 3),
                                      difficulty=f"{diff} difficulty")
    else:
        prompt = PROMPTS[kind]
    if level:
        prompt += f"\n{level}"
    if focus:
        prompt += f"\nFocus especially on: {focus[:300]}"
    msgs = [{"role": "system", "content": "You turn the user's source documents into useful study and work material. "
                                          "Use only facts from the sources. " + untrusted.NOTICE},
            {"role": "user", "content": f"{untrusted.fence(text, 'notebook sources', max_chars=len(text) + 200)}\n\n{prompt}"}]
    if kind in JSON_TOOLS:
        data = None
        for attempt in range(2):
            try:
                data = _check_json(kind, ask(msgs, temperature=0.4, as_json=True))
                break
            except (ValueError, KeyError, TypeError, AttributeError):
                if attempt:
                    raise ValueError("The model's answer wasn't in the right shape. Try again, or use a bigger model.")
        data.update(extra)
        if data.get("title") and kind != "mindmap":
            title = f"{STUDIO[kind]}: {data['title']}"[:200]
        elif kind == "mindmap":
            title = f"Mind Map: {data['title']}"[:200]
        body = json.dumps(data, ensure_ascii=False)
    else:
        body = ask(msgs, temperature=0.3)
    return STORE.add_note(nid, kind, title, body)


def _strs(xs, n=12, size=300):
    return [str(x)[:size] for x in (xs or []) if str(x).strip()][:n]


def _check_json(kind, data):
    if kind == "games":
        out = _check_json("flashcards", data)
        seen, cards = set(), []
        for c in out["cards"]:
            if c["back"].lower() not in seen:
                seen.add(c["back"].lower())
                cards.append(c)
        if len(cards) < 4:
            raise ValueError("not enough pairs")
        return {"cards": cards[:16]}
    if kind == "flashcards":
        cards = data["cards"] if isinstance(data, dict) else data
        cards = [{"front": str(c["front"]), "back": str(c["back"])} for c in cards if c.get("front")]
        if not cards:
            raise ValueError("no cards")
        return {"cards": cards}
    if kind == "quiz":
        qs = []
        for q in data["questions"]:
            opts = [str(o) for o in q["options"]][:6]
            ans = int(q.get("answer", 0))
            if len(opts) >= 2 and 0 <= ans < len(opts):
                qs.append({"q": str(q["q"]), "options": opts, "answer": ans, "hint": str(q.get("hint", "")),
                           "why": str(q.get("why", ""))})
        if not qs:
            raise ValueError("no questions")
        return {"questions": qs}
    if kind == "mindmap":
        def clean(node, depth=0):
            kids = (node.get("children") or []) if isinstance(node, dict) else []
            return {"title": str(node.get("title", "?"))[:80],
                    "children": [clean(k, depth + 1) for k in kids if isinstance(k, dict)][:10] if depth < 4 else []}
        root = clean(data)
        if not root["children"]:
            raise ValueError("empty map")
        return root
    if kind == "podcast":
        lines = [{"speaker": "B" if str(x.get("speaker", "A")).strip().upper().startswith("B") else "A",
                  "text": str(x["text"]).strip()} for x in data["lines"] if str(x.get("text", "")).strip()]
        if len(lines) < 4:
            raise ValueError("too short")
        return {"title": str(data.get("title", ""))[:120], "lines": lines}
    if kind == "video":
        scenes = []
        for s in data["scenes"]:
            if not str(s.get("narration", "")).strip():
                continue
            v = s.get("visual") if isinstance(s.get("visual"), dict) else {}
            scenes.append({"heading": str(s.get("heading", ""))[:120], "bullets": _strs(s.get("bullets"), 4, 160),
                           "visual": {"kind": str(v.get("kind", "keyword"))[:20], "value": str(v.get("value", ""))[:160],
                                      "label": str(v.get("label", ""))[:160], "items": _strs(v.get("items"), 6, 120)},
                           "narration": str(s["narration"]).strip()[:1200]})
        if len(scenes) < 2:
            raise ValueError("too few scenes")
        return {"title": str(data.get("title", ""))[:120], "scenes": scenes}
    if kind == "slides":
        slides = []
        for s in data["slides"]:
            layout = str(s.get("layout", "bullets"))
            slides.append({"layout": layout if layout in ("title", "bullets", "two_column", "stat", "quote", "section") else "bullets",
                           "title": str(s.get("title", ""))[:160], "bullets": _strs(s.get("bullets"), 8, 240),
                           "left": _strs(s.get("left"), 6, 200), "right": _strs(s.get("right"), 6, 200),
                           "value": str(s.get("value", ""))[:200], "label": str(s.get("label", ""))[:200],
                           "notes": str(s.get("notes", ""))[:1500]})
        if len(slides) < 2:
            raise ValueError("too few slides")
        return {"title": str(data.get("title", ""))[:160], "slides": slides}
    if kind == "infographic":
        out = {"title": str(data.get("title", ""))[:120], "subtitle": str(data.get("subtitle", ""))[:200],
               "stats": [{"value": str(s.get("value", ""))[:40], "label": str(s.get("label", ""))[:120]}
                         for s in data.get("stats", []) if isinstance(s, dict) and s.get("value")][:4],
               "sections": [{"heading": str(s.get("heading", ""))[:80], "icon": str(s.get("icon", ""))[:4],
                             "points": _strs(s.get("points"), 4, 160)} for s in data.get("sections", []) if isinstance(s, dict)][:6],
               "steps": _strs(data.get("steps"), 6, 120), "takeaway": str(data.get("takeaway", ""))[:240]}
        if not out["sections"] and not out["stats"]:
            raise ValueError("empty infographic")
        return out
    if kind == "table":
        cols = _strs(data["columns"], 10, 80)
        rows = [[str(c)[:300] for c in (list(r) + [""] * len(cols))[:len(cols)]] for r in data["rows"] if isinstance(r, list)][:200]
        if not cols or not rows:
            raise ValueError("empty table")
        return {"title": str(data.get("title", ""))[:160], "columns": cols, "rows": rows}
    return data


def revise_slide(nid, note, index, feedback):
    """Redo one slide from the user's feedback; the result is saved as a new deck (the old one stays)."""
    deck = json.loads(note["body"])
    if not 0 <= index < len(deck["slides"]):
        raise ValueError("That slide doesn't exist.")
    text = material(nid)
    old = json.dumps(deck["slides"][index], ensure_ascii=False)
    msgs = [{"role": "system", "content": "You improve one slide of a deck, using only facts from the sources. " + untrusted.NOTICE},
            {"role": "user", "content": f"{untrusted.fence(text, 'notebook sources', max_chars=len(text) + 200)}\n\n"
                                        f"CURRENT SLIDE (JSON): {old}\n\nUSER FEEDBACK: {feedback[:600]}\n\n"
                                        'Rewrite this one slide to follow the feedback. Reply with JSON only, same fields: '
                                        '{"layout": "...", "title": "...", "bullets": [], "left": [], "right": [], "value": "", "label": "", "notes": ""}'}]
    new = _check_json("slides", {"slides": [ask(msgs, temperature=0.4, as_json=True), deck["slides"][index]]})["slides"][0]
    deck["slides"][index] = new
    base = re.sub(r" \(revised( \d+)?\)$", "", note["title"])
    return STORE.add_note(nid, "slides", f"{base} (revised)"[:200], json.dumps(deck, ensure_ascii=False))


def audio_answer(nid, question, hosts, recent):
    """Interactive Audio Overview: the hosts stop and answer the listener's question, then hand back to the show."""
    passages = retrieve(nid, question)
    block = "\n\n".join(f"(from \"{c['title']}\")\n{c['text']}" for c in passages)
    a, b = hosts.get("A", "Alex"), hosts.get("B", "Sam")
    msgs = [{"role": "system", "content": "You write short podcast dialogue grounded in sources. " + untrusted.NOTICE},
            {"role": "user", "content": f"{untrusted.fence(block, 'notebook sources', max_chars=len(block) + 200)}\n\n"
                                        f"Two podcast hosts, {a} (A) and {b} (B), were just saying: {recent[:800]}\n"
                                        f"A listener called in and asked: \"{question[:400]}\"\n"
                                        "Write 3-6 short lines where the hosts welcome the question, answer it from the sources "
                                        "(say so if the sources don't cover it), and then smoothly return to the show. "
                                        'Reply with JSON only: {"lines": [{"speaker": "A", "text": "..."}]}'}]
    data = ask(msgs, temperature=0.5, as_json=True)
    lines = [{"speaker": "B" if str(x.get("speaker", "A")).strip().upper().startswith("B") else "A",
              "text": str(x.get("text", "")).strip()[:600]} for x in data.get("lines", []) if isinstance(x, dict)]
    lines = [x for x in lines if x["text"]][:6]
    if not lines:
        raise ValueError("The hosts couldn't come up with an answer. Try asking another way.")
    return lines


def discover(query, max_results=8):
    """Find web pages about a topic so the user can pick which ones to add as sources."""
    dec = safety.authorize("search_web", None, "user", detail="notebook discover: " + query[:200], explicit=True)
    if dec["action"] != "allow":
        raise PermissionError(dec["reason"])
    results = web.search(query, max_results=max_results)
    safety.record_action("search_web", detail="notebook discover: " + query[:200])
    return [{"title": r.get("title", "")[:200], "url": r.get("url", ""), "snippet": r.get("snippet", "")[:300]}
            for r in results if r.get("url", "").startswith("http")]


def suggest_questions(nid):
    srcs = [s for s in STORE.sources(nid) if s["enabled"] and s["summary"] and not s["summary"].startswith("(Couldn't")]
    if not srcs:
        return []
    text = "\n\n".join(f"## {s['title']}\n{s['summary']}" for s in srcs)[:context_budget() - 2000]
    try:
        data = ask([{"role": "system", "content": "You suggest good questions. " + untrusted.NOTICE},
                    {"role": "user", "content": f"{untrusted.fence(text, 'source summaries', max_chars=len(text) + 100)}\n\n"
                                                'Suggest 3 short, interesting questions someone could ask about these '
                                                'sources. Reply with JSON only: {"questions": ["...", "...", "..."]}'}],
                   temperature=0.6, as_json=True)
        return [str(q)[:200] for q in data.get("questions", [])][:3]
    except (ModelError, ValueError, AttributeError):
        return []


def notebook_overview(nid):
    """A short overview of the whole notebook (shown at the top of the chat, like a cover page)."""
    srcs = [s for s in STORE.sources(nid) if s["enabled"] and s["summary"] and not s["summary"].startswith("(Couldn't")]
    if not srcs:
        return ""
    text = "\n\n".join(f"## {s['title']}\n{s['summary']}" for s in srcs)[:context_budget() - 2000]
    try:
        return ask([{"role": "system", "content": "You write short, accurate overviews. " + untrusted.NOTICE},
                    {"role": "user", "content": f"{untrusted.fence(text, 'source summaries', max_chars=len(text) + 100)}\n\n"
                                                "In one paragraph of 3-5 sentences, say what these sources are about "
                                                "together and the most important ideas. Bold 3-6 **key terms**. No intro line."}],
                   temperature=0.3)
    except ModelError:
        return ""


def export_markdown(nid):
    nb = STORE.get_notebook(nid)
    out = [f"# {nb['emoji']} {nb['name']}", ""]
    out.append("## Sources")
    for s in STORE.sources(nid):
        out.append(f"- **{s['title']}** ({s['kind']}{', ' + s['origin'] if s['origin'] else ''})")
    for n in STORE.notes(nid):
        out += ["", f"## {n['title']}", ""]
        out.append(note_to_markdown(n) if n["kind"] in JSON_TOOLS else n["body"])
    msgs = STORE.messages(nid)
    if msgs:
        out += ["", "## Chat", ""]
        for m in msgs:
            out.append(f"**{'You' if m['role'] == 'user' else 'Neural'}:** {m['content']}\n")
    return "\n".join(out)


def note_to_markdown(n):
    try:
        d = json.loads(n["body"])
    except ValueError:
        return n["body"]
    k = n["kind"]
    if k in ("flashcards", "games"):
        return "\n".join(f"- **{c['front']}** - {c['back']}" for c in d["cards"])
    if k == "quiz":
        out = []
        for i, q in enumerate(d["questions"], 1):
            out.append(f"{i}. {q['q']}")
            out += [f"   - {'**' if j == q['answer'] else ''}{o}{'**' if j == q['answer'] else ''}" for j, o in enumerate(q["options"])]
        return "\n".join(out)
    if k == "mindmap":
        out = []

        def walk(node, depth):
            out.append("  " * depth + f"- {node['title']}")
            for c in node.get("children", []):
                walk(c, depth + 1)
        walk(d, 0)
        return "\n".join(out)
    if k == "podcast":
        hosts = d.get("hosts", {"A": "A", "B": "B"})
        return "\n\n".join(f"**{hosts.get(x['speaker'], x['speaker'])}:** {x['text']}" for x in d["lines"])
    if k == "video":
        return "\n\n".join(f"### {i}. {s['heading']}\n" + "".join(f"- {b}\n" for b in s["bullets"]) + f"\n*Narration:* {s['narration']}"
                           for i, s in enumerate(d["scenes"], 1))
    if k == "slides":
        out = []
        for i, s in enumerate(d["slides"], 1):
            out.append(f"### Slide {i}: {s['title']}")
            out += [f"- {b}" for b in s["bullets"] + s["left"] + s["right"]]
            if s["value"]:
                out.append(f"**{s['value']}** {s['label']}")
            if s["notes"]:
                out.append(f"\n*Notes:* {s['notes']}")
            out.append("")
        return "\n".join(out)
    if k == "infographic":
        out = [f"**{d['title']}** - {d['subtitle']}", ""]
        out += [f"- **{s['value']}** {s['label']}" for s in d["stats"]]
        for s in d["sections"]:
            out += ["", f"**{s['icon']} {s['heading']}**"] + [f"- {p}" for p in s["points"]]
        if d["steps"]:
            out += [""] + [f"{i}. {s}" for i, s in enumerate(d["steps"], 1)]
        if d["takeaway"]:
            out += ["", f"> {d['takeaway']}"]
        return "\n".join(out)
    if k == "table":
        cells = lambda row: "| " + " | ".join(c.replace("|", "/").replace("\n", " ") for c in row) + " |"  # noqa: E731
        return "\n".join([cells(d["columns"]), "|" + "---|" * len(d["columns"])] + [cells(r) for r in d["rows"]])
    return n["body"]


def slides_pptx(note):
    """Build a PowerPoint file from a slide deck note (needs the python-pptx package)."""
    try:
        from pptx import Presentation
        from pptx.util import Inches, Pt
    except ImportError:
        raise ValueError("PowerPoint export needs the python-pptx package. Update Neural (it installs it), or run: pip install python-pptx")
    import io
    deck = json.loads(note["body"])
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    for s in deck["slides"]:
        if s["layout"] in ("title", "section"):
            slide = prs.slides.add_slide(prs.slide_layouts[0])
            slide.shapes.title.text = s["title"]
            if len(slide.placeholders) > 1:
                slide.placeholders[1].text = s["label"] or (s["bullets"][0] if s["bullets"] else deck.get("title", ""))
        else:
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = s["title"]
            body = slide.placeholders[1].text_frame
            items = list(s["bullets"])
            if s["layout"] == "two_column":
                items = s["left"] + s["right"] + items
            if s["layout"] in ("stat", "quote") and s["value"]:
                items = [f"{s['value']} - {s['label']}".strip(" -")] + items
            body.text = items[0] if items else ""
            for it in items[1:]:
                p = body.add_paragraph()
                p.text = it
            for p in body.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(22)
        if s["notes"]:
            slide.notes_slide.notes_text_frame.text = s["notes"]
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- web API
def _nb_or_404(nid):
    nb = STORE.get_notebook(nid)
    if not nb:
        return None, (jsonify(error="That notebook doesn't exist."), 404)
    return nb, None


def sse(obj):
    return f"data: {json.dumps(obj)}\n\n"


@bp.before_request
def only_your_notebooks():
    """Each browser sees only its own notebooks (matters when Neural is hosted online)."""
    nid = (request.view_args or {}).get("nid")
    if nid and nid != "status":
        nb = STORE.get_notebook(nid)
        if nb and nb.get("owner", "") != OWNER():
            return jsonify(error="That notebook doesn't exist."), 404
    return None


@bp.get("/notebooks")
def page():
    return send_from_directory(os.path.join(config.BASE_DIR, "static"), "notebooks.html")


@bp.get("/api/nb/status")
def api_status():
    installed = installed_models()
    if not installed and local_llm() is not None:  # running on Neural's own smart model
        return jsonify(ollama=True, local=True, strong=local_strong(), model="Neural Genius" if local_strong() else "Neural Smart model", model_installed=True, embed_model=None,
                       suggested_model=GOOD_MODELS[0], studio=STUDIO, reports={k: v[0] for k, v in REPORTS.items()},
                       audio_formats={k: v[0] for k, v in AUDIO_FORMATS.items()},
                       infographic_styles=INFOGRAPHIC_STYLES, version=config.VERSION)
    model = pick_model(installed)
    return jsonify(ollama=bool(installed), model=model, model_installed=_has(installed, model),
                   embed_model=embed_model(installed), suggested_model=GOOD_MODELS[0],
                   studio=STUDIO, reports={k: v[0] for k, v in REPORTS.items()},
                   audio_formats={k: v[0] for k, v in AUDIO_FORMATS.items()}, infographic_styles=INFOGRAPHIC_STYLES,
                   version=config.VERSION)


@bp.get("/api/nb")
def api_list():
    return jsonify(notebooks=STORE.list_notebooks(OWNER()))


@bp.post("/api/nb")
def api_create():
    d = request.get_json(silent=True) or {}
    return jsonify(STORE.create_notebook(str(d.get("name") or "Untitled notebook"), str(d.get("emoji") or "📓"), OWNER()))


@bp.get("/api/nb/<nid>")
def api_get(nid):
    nb, err = _nb_or_404(nid)
    if err:
        return err
    return jsonify(notebook=nb, sources=STORE.sources(nid), notes=STORE.notes(nid), messages=STORE.messages(nid),
                   settings=STORE.settings(nid))


@bp.put("/api/nb/<nid>")
def api_update(nid):
    nb, err = _nb_or_404(nid)
    if err:
        return err
    STORE.update_notebook(nid, **(request.get_json(silent=True) or {}))
    return jsonify(STORE.get_notebook(nid))


@bp.delete("/api/nb/<nid>")
def api_delete(nid):
    STORE.delete_notebook(nid)
    safety.log("notebook_deleted", notebook=nid)
    return jsonify(ok=True)


@bp.get("/api/nb/<nid>/export")
def api_export(nid):
    nb, err = _nb_or_404(nid)
    if err:
        return err
    name = re.sub(r"[^\w\- ]", "", nb["name"]).strip() or "notebook"
    return Response(export_markdown(nid), mimetype="text/markdown",
                    headers={"Content-Disposition": f'attachment; filename="{name}.md"'})


@bp.post("/api/nb/<nid>/sources")
def api_add_source(nid):
    nb, err = _nb_or_404(nid)
    if err:
        return err
    try:
        if request.files:
            added = []
            for f in request.files.getlist("file"):
                text = text_from_upload(f.filename, f.read())
                title = os.path.splitext(os.path.basename(f.filename or "file"))[0]
                sid = STORE.add_source(nid, title, "file", f.filename, text)
                start_processing(sid)
                added.append(sid)
            return jsonify(added=added, sources=STORE.sources(nid))
        d = request.get_json(silent=True) or {}
        kind = d.get("kind")
        if kind == "text":
            text = str(d.get("text") or "").strip()
            if not text:
                return jsonify(error="Paste some text first."), 400
            sid = STORE.add_source(nid, str(d.get("title") or text[:60]), "text", "", text)
        elif kind == "gdrive" or (kind == "url" and gdrive.is_drive_link(str(d.get("url") or ""))):
            # Google Drive / Docs / Sheets / Slides link
            title, text = gdrive.fetch_link(str(d.get("url") or ""), text_from_upload)
            if not text.strip():
                return jsonify(error="That Google file has no readable text."), 400
            sid = STORE.add_source(nid, title, "gdrive", str(d.get("url"))[:500], text)
        elif kind == "drivefile":
            # Files from the Google Drive folder on this computer (only for someone at this computer)
            if request.remote_addr not in ("127.0.0.1", "::1"):
                return jsonify(error="Your Google Drive folder can only be used on this computer."), 403
            added = []
            for path in (d.get("paths") or [])[:50]:
                title, text = gdrive.read_folder_file(str(path), text_from_upload)
                if text.strip():
                    sid = STORE.add_source(nid, title, "gdrive", os.path.basename(str(path)), text)
                    start_processing(sid)
                    added.append(sid)
            if not added:
                return jsonify(error="Those files had no readable text."), 400
            return jsonify(added=added, sources=STORE.sources(nid))
        elif kind == "url":
            url = str(d.get("url") or "").strip()
            if not re.match(r"https?://", url):
                url = "https://" + url
            dec = safety.authorize("search_web", None, "user", detail="notebook source: " + url[:200], explicit=True)
            if dec["action"] != "allow":
                return jsonify(error=dec["reason"]), 403
            page = web.fetch(url)
            if not page["text"].strip():
                return jsonify(error="That page has no readable text."), 400
            sid = STORE.add_source(nid, page["title"] or url, "web", page["url"], page["text"])
            safety.record_action("search_web", detail="notebook source: " + url[:200])
        elif kind == "note":
            n = STORE.note(str(d.get("note_id")))
            if not n or n["nb"] != nid:
                return jsonify(error="That note doesn't exist."), 404
            body = note_to_markdown(n) if n["kind"] in JSON_TOOLS else n["body"]
            sid = STORE.add_source(nid, n["title"], "note", "", body)
        else:
            return jsonify(error="Unknown source type."), 400
        start_processing(sid)
        return jsonify(added=[sid], sources=STORE.sources(nid))
    except (ValueError, web.WebError, gdrive.DriveError) as e:
        return jsonify(error=str(e)), 400


@bp.get("/api/nb-drive")
def api_drive_folder():
    """Browse the Google Drive folder on this computer (Google Drive for desktop)."""
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify(error="Your Google Drive folder can only be used on this computer.", roots=[]), 403
    try:
        return jsonify(gdrive.list_folder(request.args.get("path") or None))
    except gdrive.DriveError as e:
        return jsonify(error=str(e)), 400


@bp.get("/api/nb/<nid>/sources/<sid>")
def api_source(nid, sid):
    s = STORE.source(sid)
    if not s or s["nb"] != nid:
        return jsonify(error="That source doesn't exist."), 404
    s["chunks"] = [{"id": c["id"], "idx": c["idx"], "text": c["text"]} for c in STORE.chunks_for(sid)]
    s.pop("text", None)
    return jsonify(s)


@bp.put("/api/nb/<nid>/sources/<sid>")
def api_source_update(nid, sid):
    s = STORE.source(sid)
    if not s or s["nb"] != nid:
        return jsonify(error="That source doesn't exist."), 404
    d = request.get_json(silent=True) or {}
    if "enabled" in d:
        STORE.set_source(sid, enabled=1 if d["enabled"] else 0)
    if isinstance(d.get("title"), str) and d["title"].strip():
        STORE.set_source(sid, title=d["title"].strip()[:200])
    return jsonify(sources=STORE.sources(nid))


@bp.delete("/api/nb/<nid>/sources/<sid>")
def api_source_delete(nid, sid):
    s = STORE.source(sid)
    if s and s["nb"] == nid:
        STORE.delete_source(sid)
    return jsonify(sources=STORE.sources(nid))


@bp.post("/api/nb/<nid>/chat")
def api_chat(nid):
    nb, err = _nb_or_404(nid)
    if err:
        return err
    d = request.get_json(silent=True) or {}
    question = str(d.get("message") or "").strip()
    if not question:
        return jsonify(error="Type a question."), 400
    import smart
    import ultron
    care = smart.needs_care(question)
    big = None
    if d.get("ultron") and not care:
        try:
            big = ultron.get()
        except ultron.UltronError as e:
            return jsonify(error=f"{e} (Or turn Ultron off.)"), 503
    mode = "talk" if care else d.get("mode") if d.get("mode") in ("facts", "opinion", "talk") else detect_mode(question)
    passages = [] if mode == "talk" else retrieve(nid, question)
    epoch0, started = safety.epoch(), time.time()

    def generate():
        if mode == "facts" and not passages:
            yield sse({"mode": mode, "error": "Facts come only from your sources. Add a source and tick it, "
                                              "or just chat (Talk) or ask for an opinion."})
            return
        cites = [{"n": i, "source": c["source"], "title": c["title"], "chunk": c["id"], "text": c["text"]}
                 for i, c in enumerate(passages, 1)]
        msgs = build_chat(nid, question, passages, mode)
        STORE.add_message(nid, "user", question)
        yield sse({"cites": cites, "mode": mode})
        reply, thoughts, sent = "", [], 0
        steps = [{"title": {"facts": "📚 Answering with facts from your sources", "opinion": "💭 Giving an opinion",
                            "talk": "💬 Just talking (no sources needed)"}[mode], "detail": ""}]
        if passages:
            names = list(dict.fromkeys(c["title"] for c in passages))
            steps.append({"title": f"🔎 Found {len(passages)} matching parts in {len(names)} source{'s' if len(names) != 1 else ''}",
                          "detail": "\n\n".join(f"[{c['n']}] {c['title']}: {c['text'][:300]}" for c in cites)})
        if care:
            reply, steps = smart.CRISIS, []
            yield sse({"t": reply})
        for step in steps:
            yield sse({"p": step})
        try:
            with safety.work("notebook chat"):
                for chunk in () if care else stream(msgs, epoch0=epoch0, big=big, on_think=thoughts.append):
                    if len(thoughts) > sent:
                        yield sse({"k": "".join(thoughts[sent:])})
                        sent = len(thoughts)
                    if chunk:
                        reply += chunk
                        yield sse({"t": chunk})
        except ModelError as e:
            yield sse({"error": str(e)})
        used = sorted({int(n) for n in re.findall(r"\[(\d+)\]", reply) if 0 < int(n) <= len(cites)})
        kept = [c for c in cites if c["n"] in used]
        if mode == "talk":  # talking uses no sources, so no citation numbers either
            kept = []
            reply = re.sub(r"\s*\[\d+\]", "", reply)
        if thoughts:
            steps.append({"title": "🧠 Thought it through", "detail": "".join(thoughts).strip()[:12000], "thinking": True})
        if steps:
            steps.append({"title": f"✍️ Wrote the answer{' with Ultron' if big else ''}", "detail": ""})
        if reply.strip():
            secs = round(time.time() - started, 1)
            mid = STORE.add_message(nid, "assistant", reply.strip(), kept, mode, steps, secs)
            yield sse({"done": True, "id": mid, "used": used, "steps": steps, "secs": secs})
        else:
            yield sse({"done": True, "used": []})
        STORE.touch(nid)

    return Response(stream_with_context(generate()), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@bp.delete("/api/nb/<nid>/chat")
def api_chat_clear(nid):
    STORE.clear_messages(nid)
    return jsonify(ok=True)


@bp.get("/api/nb/<nid>/suggest")
def api_suggest(nid):
    return jsonify(questions=suggest_questions(nid))


@bp.post("/api/nb/<nid>/tools/<kind>")
def api_tool(nid, kind):
    nb, err = _nb_or_404(nid)
    if err:
        return err
    d = request.get_json(silent=True) or {}
    try:
        with safety.work("notebook " + kind):
            note = run_tool(nid, kind, str(d.get("focus") or ""), d.get("options") or {})
    except (ValueError, ModelError) as e:
        return jsonify(error=str(e)), 400
    safety.log("notebook_tool", tool=kind, notebook=nb["name"][:80])
    return jsonify(note=note)


@bp.post("/api/nb/<nid>/notes")
def api_note_add(nid):
    nb, err = _nb_or_404(nid)
    if err:
        return err
    d = request.get_json(silent=True) or {}
    body = str(d.get("body") or "")
    return jsonify(STORE.add_note(nid, "note", str(d.get("title") or body[:60] or "Note"), body))


@bp.put("/api/nb/<nid>/notes/<note_id>")
def api_note_update(nid, note_id):
    n = STORE.note(note_id)
    if not n or n["nb"] != nid:
        return jsonify(error="That note doesn't exist."), 404
    d = request.get_json(silent=True) or {}
    body = d.get("body")
    if body is not None and not isinstance(body, str):
        body = json.dumps(body, ensure_ascii=False)
    return jsonify(STORE.update_note(note_id, d.get("title"), body))


@bp.delete("/api/nb/<nid>/notes/<note_id>")
def api_note_delete(nid, note_id):
    n = STORE.note(note_id)
    if n and n["nb"] == nid:
        STORE.delete_note(note_id)
    return jsonify(ok=True)


@bp.put("/api/nb/<nid>/settings")
def api_settings(nid):
    nb, err = _nb_or_404(nid)
    if err:
        return err
    d = request.get_json(silent=True) or {}
    patch = {}
    if d.get("chat_style") in ("default", "guide", "analyst", "custom"):
        patch["chat_style"] = d["chat_style"]
    if d.get("chat_length") in CHAT_LENGTHS:
        patch["chat_length"] = d["chat_length"]
    if isinstance(d.get("chat_custom"), str):
        patch["chat_custom"] = d["chat_custom"][:1000]
    if isinstance(d.get("progress"), dict):  # flashcard / quiz progress, per note
        prog = STORE.settings(nid).get("progress", {})
        prog.update({str(k)[:20]: v for k, v in d["progress"].items()})
        patch["progress"] = prog
    return jsonify(STORE.save_settings(nid, patch))


@bp.get("/api/nb/<nid>/overview")
def api_overview(nid):
    nb, err = _nb_or_404(nid)
    if err:
        return err
    st = STORE.settings(nid)
    key = ",".join(sorted(s["id"] for s in STORE.sources(nid) if s["enabled"] and s["status"] == "ready"))
    if st.get("overview_key") == key and st.get("overview"):
        return jsonify(overview=st["overview"])
    text = notebook_overview(nid)
    if text:
        STORE.save_settings(nid, {"overview": text, "overview_key": key})
    return jsonify(overview=text)


@bp.post("/api/nb/<nid>/discover")
def api_discover(nid):
    nb, err = _nb_or_404(nid)
    if err:
        return err
    q = str((request.get_json(silent=True) or {}).get("query") or "").strip()
    if not q:
        return jsonify(error="Type what you want to find."), 400
    try:
        return jsonify(results=discover(q))
    except PermissionError as e:
        return jsonify(error=str(e)), 403
    except web.WebError as e:
        return jsonify(error=str(e)), 400


@bp.post("/api/nb/<nid>/audio/ask")
def api_audio_ask(nid):
    nb, err = _nb_or_404(nid)
    if err:
        return err
    d = request.get_json(silent=True) or {}
    q = str(d.get("question") or "").strip()
    if not q:
        return jsonify(error="Ask a question first."), 400
    hosts = d.get("hosts") if isinstance(d.get("hosts"), dict) else {}
    try:
        with safety.work("notebook audio question"):
            return jsonify(lines=audio_answer(nid, q, hosts, str(d.get("recent") or "")))
    except (ValueError, ModelError) as e:
        return jsonify(error=str(e)), 400


@bp.post("/api/nb/<nid>/notes/<note_id>/revise")
def api_revise(nid, note_id):
    n = STORE.note(note_id)
    if not n or n["nb"] != nid or n["kind"] != "slides":
        return jsonify(error="That slide deck doesn't exist."), 404
    d = request.get_json(silent=True) or {}
    fb = str(d.get("feedback") or "").strip()
    if not fb:
        return jsonify(error="Say what to change."), 400
    try:
        with safety.work("notebook slide revision"):
            return jsonify(note=revise_slide(nid, n, int(d.get("index", 0)), fb))
    except (ValueError, ModelError, KeyError) as e:
        return jsonify(error=str(e)), 400


@bp.get("/api/nb/<nid>/notes/<note_id>/pptx")
def api_pptx(nid, note_id):
    n = STORE.note(note_id)
    if not n or n["nb"] != nid or n["kind"] != "slides":
        return jsonify(error="That slide deck doesn't exist."), 404
    try:
        data = slides_pptx(n)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    name = re.sub(r"[^\w\- ]", "", n["title"]).strip()[:80] or "slides"
    return Response(data, mimetype="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    headers={"Content-Disposition": f'attachment; filename="{name}.pptx"'})


# ---------------------------------------------------------------- setup
def init(app, cfg, data_dir=None, owner=None):
    """Called once from app.py: open the notebook store and add the /notebooks page and its API."""
    global STORE, OWNER
    if owner:
        OWNER = owner
    CFG.clear()
    CFG.update(cfg)
    STORE = Store(data_dir or config.DATA_DIR)
    if "notebooks" not in app.blueprints:
        app.register_blueprint(bp)
    with STORE.db() as db:  # anything left half-processed when Neural closed
        pending = [r[0] for r in db.execute("SELECT id FROM sources WHERE status IN ('processing','summarizing')")]
    for sid in pending:
        start_processing(sid)
    return STORE
