"""🤖 Ultron: a thinking model from Ollama on this computer (for example Qwen3.5 9B abliterated).

Turn it on with ➕ → Enable Ultron. Neural still does its part (your notes, files, lookups, exact
math); Ultron does the thinking and writing. Off by default, and it never leaves this computer.

"Abliterated" means its built-in refusals were removed, so it can say things other models won't,
including things that are wrong or unsafe. Neural says so when you turn it on.
"""

import json
import os
import threading
import time

import requests

from base_model import STREAM, ThinkFilter
from config import SAVE_DIR

URL = os.environ.get("OLLAMA_HOST_URL", "http://127.0.0.1:11434").rstrip("/")
PICK_FILE = SAVE_DIR / "ultron.json"
SUGGESTED = "huihui_ai/qwen3.5-abliterated:9b"


class UltronError(Exception):
    """Something the person can fix. The message says how."""


def installed():
    """[(name, GB)] of the models in Ollama, or None when Ollama isn't running."""
    try:
        r = requests.get(f"{URL}/api/tags", timeout=2)
        r.raise_for_status()
        return [(m["name"], round((m.get("size") or 0) / 1e9, 1)) for m in r.json().get("models", [])]
    except (requests.RequestException, ValueError, KeyError):
        return None


def _picked():
    try:
        return json.loads(PICK_FILE.read_text()).get("model")
    except (OSError, ValueError):
        return None


def choose(names):
    """The model you picked, else an abliterated Qwen (the 9B one first)."""
    if _picked() in names:
        return _picked()
    found = [n for n in names if "ablit" in n.lower()]
    found.sort(key=lambda n: ("qwen" not in n.lower(), "9b" not in n.lower(), len(n)))
    return found[0] if found else None


def pick(name):
    PICK_FILE.parent.mkdir(parents=True, exist_ok=True)
    PICK_FILE.write_text(json.dumps({"model": name}))


def status():
    models = installed()
    names = [n for n, _ in models or []]
    model = choose(names)
    help_ = ("" if model else
             "Ollama isn't running. Open the Ollama app on this computer, then try again." if models is None else
             f"I didn't find that model. In a terminal, run: ollama pull {SUGGESTED}")
    return {"ollama": models is not None, "model": model, "ready": bool(model), "help": help_,
            "models": [{"name": n, "gb": gb} for n, gb in models or [] if "embed" not in n.lower()]}


def get():
    """The model, ready to use. Raises UltronError with what to do."""
    st = status()
    if not st["ready"]:
        raise UltronError(st["help"])
    return Ultron(st["model"])


class Ultron:
    strong = always_think = True
    name = "Ultron"
    _no_think = set()  # models that can't think out loud
    _lock = threading.Lock()

    def __init__(self, model):
        self.model = model
        self.info = {"base": "Ultron", "repo": model, "strong": True, "context": 16384}

    def write(self, messages, think=False, temperature=0.7, max_tokens=1200, cb=None, stopped=None, presence=0):
        """Same as base_model.MLXModel.write: (answer, thinking notes, why it stopped)."""
        body = {"model": self.model, "messages": list(messages), "stream": True, "keep_alive": "15m",
                "options": {"temperature": temperature, "top_p": 0.95 if think else 0.8, "top_k": 20,
                            "num_predict": max_tokens, "num_ctx": self.info["context"]}}
        if self.model not in self._no_think:
            body["think"] = think
        on_think = getattr(STREAM, "think", None) if think else None
        filt, notes, why = ThinkFilter(False), "", "stop"
        try:
            with self._lock, requests.post(f"{URL}/api/chat", json=body, stream=True, timeout=(5, 600)) as r:
                if r.status_code == 400 and "think" in body and "think" in r.text.lower():
                    self._no_think.add(self.model)
                    retry = True
                else:
                    retry = False
                    if r.status_code != 200:
                        try:
                            err = r.json().get("error", "")
                        except ValueError:
                            err = r.text[:200]
                        raise UltronError(f"Ollama said: {err or r.status_code}")
                    for line in r.iter_lines():
                        if stopped and stopped():  # closing the connection makes Ollama stop too
                            why = "cancelled"
                            break
                        if not line:
                            continue
                        d = json.loads(line)
                        if d.get("error"):
                            raise UltronError(f"Ollama said: {d['error']}")
                        msg = d.get("message") or {}
                        before = len(filt.notes)
                        new = filt.feed(msg.get("content") or "")
                        thought = (msg.get("thinking") or "") + filt.notes[before:]
                        if thought:
                            notes += thought
                            if on_think:
                                on_think(thought)
                        if new and cb:
                            cb(new)
                        if d.get("done"):
                            why = d.get("done_reason") or "stop"
                            break
        except requests.ConnectionError:
            raise UltronError("Ollama isn't running. Open the Ollama app on this computer, then try again.") from None
        except requests.RequestException as e:
            raise UltronError(f"Ollama stopped answering ({type(e).__name__}). Try again.") from None
        if retry:
            return self.write(messages, think, temperature, max_tokens, cb, stopped, presence)
        tail = filt.end()
        if tail and cb:
            cb(tail)
        return filt.answer.strip(), notes.strip(), why

    def chat(self, messages, temperature=0.3, max_tokens=600, cb=None, stopped=None):
        return self.write(messages, temperature=temperature, max_tokens=max_tokens, cb=cb, stopped=stopped)[0]


if __name__ == "__main__":  # python ultron.py "question"
    import sys
    print(json.dumps(status(), indent=1))
    if len(sys.argv) > 1:
        t = time.time()
        STREAM.think = lambda x: print(x, end="", flush=True)
        a, _, _ = get().write([{"role": "user", "content": sys.argv[1]}], think=True, max_tokens=4000)
        print(f"\n\n--- answer ({time.time() - t:.0f}s)\n{a}")
