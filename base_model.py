"""A model someone already trained on trillions of words, shrunk so it runs on a laptop.

Neural's own model is trained from scratch on your computer, which can only
read a tiny fraction of the text the big labs use. Starting from one of these gives
Neural that head start. It's downloaded once, then runs fully offline.

  Genius models: Qwen3.5 (Apache 2.0). On an Apple chip they run at 4-bit with MLX, in their
                 own process (mlx_worker.py). With these, smart.py writes the answers.
  Small models:  SmolLM2 (Apache 2.0), for older or low-memory computers.

    python base_model.py download genius    # get one (shows "X / Y MB")
    python base_model.py chat smart         # try it in the terminal
"""

import json
import os
import platform
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from config import SAVE_DIR

BASE_DIR = SAVE_DIR / "base"
ACTIVE_FILE = BASE_DIR / "active.json"
HUB = os.environ.get("NEURAL_HF_HUB", "https://huggingface.co")

# "strong" models can reason, use notes and looked-up facts, and hold a long chat (see smart.py).
# repo = 4-bit for Apple chips; repo_torch = full size for other computers.
MODELS = {
    "genius-mini": dict(name="Genius Mini", repo="mlx-community/Qwen3.5-2B-MLX-4bit",
                        repo_torch="Qwen/Qwen3.5-2B", params="2B", download_mb=1750, torch_mb=4600,
                        ram="about 2.5 GB", need_gb=8, strong=True),
    "genius": dict(name="Genius", repo="mlx-community/Qwen3.5-4B-MLX-4bit",
                   repo_torch="Qwen/Qwen3.5-4B", params="4B", download_mb=3060, torch_mb=9400,
                   ram="about 4 GB", need_gb=12, strong=True),
    "genius-max": dict(name="Genius Max", repo="mlx-community/Qwen3.5-9B-MLX-4bit", params="9B",
                       download_mb=5980, ram="about 7.5 GB", need_gb=24, strong=True),
    "light": dict(name="Tiny", repo="HuggingFaceTB/SmolLM2-135M-Instruct", params="135M",
                  download_mb=270, ram="about 200 MB"),
    "smart": dict(name="Small", repo="HuggingFaceTB/SmolLM2-360M-Instruct", params="360M",
                  download_mb=725, ram="about 450 MB"),
    "smartest": dict(name="Medium", repo="HuggingFaceTB/SmolLM2-1.7B-Instruct", params="1.7B",
                     download_mb=3420, ram="about 2 GB (needs 8 GB+ RAM)"),
}
FILES = ["config.json", "generation_config.json", "model.safetensors", "tokenizer.json",
         "tokenizer_config.json", "special_tokens_map.json", "chat_template.jinja"]
OPTIONAL = ("generation_config.json", "special_tokens_map.json", "chat_template.jinja")
# SmolLM2's chat format, in case the download has no template file.
CHATML = ("{% for m in messages %}<|im_start|>{{ m['role'] }}\n{{ m['content'] }}<|im_end|>\n{% endfor %}"
          "{% if add_generation_prompt %}<|im_start|>assistant\n{% endif %}")

SYSTEM = ("You are Neural, a friendly, casual assistant. Answer in a few short, clear sentences, "
          "like a smart friend texting back. Use code blocks for code. If you don't know or aren't "
          "sure, say \"I don't know\" instead of guessing.")

# Replies that admit it doesn't know: the app then asks the Researcher.
UNSURE_RE = re.compile(r"\b(i don'?t know|i'?m not sure|i do not know|i don'?t have (any )?"
                       r"(information|info|data)|i (can'?t|cannot) (find|browse|access)|"
                       r"as of my (knowledge|last))", re.I)


def apple_chip():
    return platform.system() == "Darwin" and platform.machine() == "arm64"


def use_mlx():
    """MLX runs models on a Mac's Apple chip. (NEURAL_MLX=1/0 forces it, for testing.)"""
    force = os.environ.get("NEURAL_MLX")
    return force == "1" if force in ("0", "1") else apple_chip()


def ram_gb():
    try:
        if platform.system() == "Windows":
            import ctypes

            class Mem(ctypes.Structure):
                _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong)] + \
                           [(n, ctypes.c_ulonglong) for n in ("total", "b", "c", "d", "e", "f", "g")]
            m = Mem()
            m.len = ctypes.sizeof(Mem)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return round(m.total / 2**30)
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30)
    except Exception:  # noqa: BLE001
        return 8


def recommended():
    """The smartest model this computer can run comfortably."""
    gb = ram_gb()
    if use_mlx():
        return "genius-max" if gb >= 24 else "genius" if gb >= 12 else "genius-mini" if gb >= 8 else "smart"
    return "genius-mini" if gb >= 16 else "smart"


def is_strong(model_id):
    return bool(MODELS.get(model_id, {}).get("strong"))


def repo_for(model_id):
    m = MODELS[model_id]
    return m["repo"] if use_mlx() or not m.get("strong") else m.get("repo_torch")


def folder(model_id):
    # The Mac (4-bit) and full-size downloads are different files, so they don't share a folder.
    return BASE_DIR / (model_id if use_mlx() or not is_strong(model_id) else model_id + "-full")


def downloaded(model_id):
    f = folder(model_id)
    return (f / "done").exists()


def active():
    """The base model Neural uses, or None for its own self-trained model."""
    try:
        mid = json.loads(ACTIVE_FILE.read_text())["active"]
    except Exception:  # noqa: BLE001
        return None
    return mid if mid in MODELS and downloaded(mid) else None


def set_active(model_id):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    ACTIVE_FILE.write_text(json.dumps({"active": model_id}))


def needs_install(model_id):
    """Packages this model needs that aren't here yet."""
    from importlib.metadata import PackageNotFoundError, version

    def missing(pkg, least):
        try:
            return tuple(int(x) for x in re.findall(r"\d+", version(pkg))[:2]) < least
        except PackageNotFoundError:
            return True
    if is_strong(model_id) and use_mlx():
        return ["mlx-lm>=0.31"] if missing("mlx-lm", (0, 31)) else []
    if is_strong(model_id):
        return ["transformers>=5.2"] if missing("transformers", (5, 2)) else []
    return ["transformers"] if missing("transformers", (0, 0)) else []


def status():
    rec, gb = recommended(), ram_gb()
    models = {}
    for k, v in MODELS.items():
        if v.get("strong") and not repo_for(k):
            continue  # only made for Apple chips
        size = v["download_mb"] if use_mlx() or not v.get("strong") else v["torch_mb"]
        ram = v["ram"] if use_mlx() or not v.get("strong") else f"about {v['torch_mb'] / 1000 + 1:.0f} GB"
        models[k] = {**v, "downloaded": downloaded(k), "download_mb": size, "ram": ram,
                     "recommended": k == rec, "tight": bool(v.get("need_gb", 0) > gb)}
    return {"active": active(), "ram_gb": gb, "recommended": rec, "models": models}


# ---- download ------------------------------------------------------------
def _files(repo):
    """[(name, size)] to download. Big models are split in several weight files, so ask the hub."""
    try:
        with urllib.request.urlopen(f"{HUB}/api/models/{repo}?blobs=true", timeout=30) as r:
            sizes = {s["rfilename"]: s.get("size") or 0 for s in json.load(r).get("siblings", [])}
    except Exception:  # noqa: BLE001
        return [(f, 0) for f in FILES]
    names = [f for f in FILES if f in sizes]
    if "model.safetensors" not in sizes:
        names += [f for f in sorted(sizes) if re.fullmatch(r"model[\w.-]*\.safetensors(\.index\.json)?", f)]
    return [(f, sizes[f]) for f in names]


def _fetch(url, target, on_bytes, tries=6):
    """Download one file. If the connection drops, carry on from where it stopped."""
    tmp = target.with_suffix(target.suffix + ".part")
    counted = 0
    for attempt in range(tries):
        have = tmp.stat().st_size if tmp.exists() else 0
        req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                resumed = have and resp.status == 206
                if not resumed:
                    have = 0
                on_bytes(have - counted)
                counted = have
                want = have + int(resp.headers.get("Content-Length") or 0)
                with open(tmp, "ab" if resumed else "wb") as fh:
                    while chunk := resp.read(1 << 20):
                        fh.write(chunk)
                        counted += len(chunk)
                        on_bytes(len(chunk))
            if want > have and tmp.stat().st_size < want:
                raise OSError("the connection dropped")
            os.replace(tmp, target)
            return
        except urllib.error.HTTPError as e:
            if e.code == 416 and have:  # the partial file doesn't fit any more: start over
                tmp.unlink()
                continue
            if e.code < 500 or attempt == tries - 1:
                raise
        except OSError:
            if attempt == tries - 1:
                raise
        print("Connection dropped, trying again...", flush=True)
        time.sleep(min(20, 2 ** attempt))
    raise OSError("the download kept failing")


def download(model_id):
    import shutil
    m, repo = MODELS[model_id], repo_for(model_id)
    if not repo:
        sys.exit(f"{m['name']} only runs on Macs with an Apple chip.")
    out = folder(model_id)
    out.mkdir(parents=True, exist_ok=True)
    files = _files(repo)
    total = max(1, round(sum(size for _, size in files) / 1e6)) if any(z for _, z in files) else m["download_mb"]
    free = shutil.disk_usage(out).free / 1e6
    if free < total + 1500:
        sys.exit(f"Not enough space: this needs {total / 1000:.1f} GB plus a little extra, "
                 f"and you have {free / 1000:.1f} GB free.")
    print(f"Downloading {m['name']} ({m['params']} parameters, about {total} MB)", flush=True)
    done = {"b": 0, "last": -1}

    def on_bytes(n):
        done["b"] += n
        mb = int(done["b"] / 1e6)
        if mb // 5 != done["last"]:
            done["last"] = mb // 5
            print(f"{mb} / {total} MB", flush=True)

    for name, size in files:
        target = out / name
        if target.exists() and size and target.stat().st_size == size:
            on_bytes(size)  # already have it
            continue
        try:
            _fetch(f"{HUB}/{repo}/resolve/main/{name}", target, on_bytes)
        except urllib.error.HTTPError as e:
            if e.code == 404 and name in OPTIONAL:
                continue
            raise
    (out / "done").write_text("ok")
    print(f"{total} / {total} MB", flush=True)
    print("Download finished (saved)", flush=True)


# ---- running it ----------------------------------------------------------
# STREAM.cb = fn(text) to get words as they're written (live typing)
# STREAM.status = fn(text) for what it's doing ("Thinking it through")
# STREAM.think = fn(text) for its thinking, word by word; STREAM.step = fn(step) for each thing it did
# STREAM.stopped = fn() -> True when nobody is waiting for the answer any more
STREAM = threading.local()


class ThinkFilter:
    """Splits a reasoning model's <think>...</think> notes from its answer, piece by piece."""

    def __init__(self, thinking):
        self.thinking, self.buf, self.answer, self.notes = thinking, "", "", ""

    def feed(self, text):
        """Returns the new part of the answer (empty while it's still thinking)."""
        self.buf += text
        out = ""
        while self.buf:
            tag = "</think>" if self.thinking else "<think>"
            i = self.buf.find(tag)
            if i >= 0:
                part, self.buf = self.buf[:i], self.buf[i + len(tag):]
            else:  # hold back what could be the start of a tag
                hold = next((n for n in range(len(tag) - 1, 0, -1) if self.buf.endswith(tag[:n])), 0)
                part, self.buf = self.buf[:len(self.buf) - hold], self.buf[len(self.buf) - hold:]
            if self.thinking:
                self.notes += part
            else:
                if not self.answer:
                    part = part.lstrip()
                self.answer += part
                out += part
            if i < 0:
                break
            self.thinking = not self.thinking
        return out

    def end(self):
        rest, self.buf = self.buf, ""
        if self.thinking:
            self.notes += rest
            return ""
        self.answer += rest
        return rest


class MLXModel:
    """A strong model on a Mac's Apple chip. Lives in its own process (mlx_worker.py)."""

    strong = True

    def __init__(self, model_id):
        self.model_id, m = model_id, MODELS[model_id]
        self.lock, self.n, self.speed = threading.Lock(), 0, None
        self.proc = None
        ready = self._start()
        self.info = {"params": int(float(m["params"][:-1]) * 1e9), "base": m["name"], "base_id": model_id,
                     "repo": m["repo"], "bits": 4, "personal": False, "layers": ready.get("layers"),
                     "dim": ready.get("dim"), "vocab": ready.get("vocab"), "context": 16384, "strong": True}

    def _start(self):
        self.close()
        need = needs_install(self.model_id)
        if need:  # (a fresh Python setup with a model you already downloaded)
            print("[base] Installing what the Smart model needs...")
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--upgrade", *need], check=True)
        here = Path(__file__).resolve().parent
        self.proc = subprocess.Popen([sys.executable, "-u", str(here / "mlx_worker.py"), str(folder(self.model_id))],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
                                     bufsize=1, cwd=here, env={**os.environ, "HF_HUB_OFFLINE": "1"})
        self.replies = queue.Queue()

        def read(proc, replies):
            for line in proc.stdout:
                try:
                    replies.put(json.loads(line))
                except ValueError:
                    pass
            replies.put(None)  # it closed
        threading.Thread(target=read, args=(self.proc, self.replies), daemon=True).start()
        first = self._reply(300)
        if "ready" not in first:
            self.close()
            raise RuntimeError(first.get("error", "it didn't start"))
        return first["ready"]

    def _reply(self, timeout):
        try:
            msg = self.replies.get(timeout=timeout)
        except queue.Empty:
            self.close()
            raise RuntimeError("the Smart model stopped answering") from None
        if msg is None:
            self.close()
            raise RuntimeError("the Smart model closed. It may have run out of memory: "
                               "close some apps, or pick a smaller one in Settings → Smart model")
        return msg

    def close(self):
        proc, self.proc = self.proc, None
        if proc and proc.poll() is None:
            proc.kill()
            proc.wait(5)

    def write(self, messages, think=False, temperature=0.7, max_tokens=1200, cb=None, stopped=None, presence=1.0):
        """Write a reply. Returns (answer, thinking notes, why it stopped)."""
        with self.lock:  # one at a time: it uses the whole chip
            if self.proc is None or self.proc.poll() is not None:
                self._start()
            self.n += 1
            job = self.n
            self.proc.stdin.write(json.dumps({"id": job, "messages": list(messages), "think": think,
                                              "temperature": temperature, "max_tokens": max_tokens,
                                              "presence": presence, "context": self.info["context"]}) + "\n")
            self.proc.stdin.flush()
            filt, asked = ThinkFilter(think), False
            on_think = getattr(STREAM, "think", None)
            while True:
                msg = self._reply(240)
                if msg.get("id") != job:
                    continue
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                if msg.get("done"):
                    tail = filt.end()
                    if tail and cb and not asked:
                        cb(tail)
                    self.speed = msg.get("tps") or self.speed
                    return filt.answer.strip(), filt.notes.strip(), msg.get("finish")
                before = len(filt.notes)
                new = filt.feed(msg.get("t", ""))
                if on_think and not asked and len(filt.notes) > before:
                    on_think(filt.notes[before:])
                if new and cb and not asked:
                    cb(new)
                if stopped and not asked and stopped():
                    asked = True
                    self.proc.stdin.write(json.dumps({"cancel": job}) + "\n")
                    self.proc.stdin.flush()

    def chat(self, messages, temperature=0.3, max_tokens=600, cb=None, stopped=None):
        return self.write(messages, temperature=temperature, max_tokens=max_tokens, cb=cb, stopped=stopped,
                          presence=0)[0]

    def generate(self, message, history=(), max_tokens=900, temperature=0.7):
        msgs = [{"role": "system", "content": SYSTEM}]
        msgs += [{"role": "user" if h["role"] == "User" else "assistant", "content": h["message"]}
                 for h in list(history)[-10:]]
        return self.write(msgs + [{"role": "user", "content": message}], temperature=temperature,
                          max_tokens=max_tokens, cb=getattr(STREAM, "cb", None))[0]


def load(model_id):
    return MLXModel(model_id) if is_strong(model_id) and use_mlx() else BaseModel(model_id)


class _Streamer:
    """Hands each new piece of text to a callback while the model is writing."""

    def __init__(self, tokenizer, cb, skip):
        self.tok, self.cb, self.skip, self.ids, self.sent = tokenizer, cb, skip, [], ""

    def put(self, value):
        if self.skip:  # the first call is the prompt
            self.skip = False
            return
        self.ids += value.reshape(-1).tolist()
        text = self.tok.decode(self.ids, skip_special_tokens=True)
        if len(text) > len(self.sent) and not text.endswith("\ufffd"):
            self.cb(text[len(self.sent):])
            self.sent = text

    def end(self):
        pass


def _quant_engine(torch):
    engines = torch.backends.quantized.supported_engines
    arm = platform.machine().lower() in ("arm64", "aarch64")
    for e in (["qnnpack"] if arm else ["x86", "fbgemm", "onednn"]) + ["qnnpack"]:
        if e in engines:
            return e
    return None


class BaseModel:
    """Same interface as brain.NeuralModel: .generate() and .info."""

    def __init__(self, model_id):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        path = folder(model_id)
        self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        if not getattr(self.tokenizer, "chat_template", None):
            self.tokenizer.chat_template = CHATML
        model = AutoModelForCausalLM.from_pretrained(path, local_files_only=True, dtype=torch.float32)
        params = sum(p.numel() for p in model.parameters())
        self.personal = False
        if (path / "personal" / "adapter_config.json").exists():  # 🎯 trained on your chats (personalize.py)
            try:
                from peft import PeftModel
                model = PeftModel.from_pretrained(model, path / "personal").merge_and_unload()
                self.personal = True
            except Exception as e:  # noqa: BLE001
                print(f"[base] Couldn't load your personalization: {e}")
        model.eval()

        bits = 32
        if torch.cuda.is_available():
            self.device = "cuda"
            model = model.half().to("cuda")
            bits = 16
        elif torch.backends.mps.is_available():
            self.device = "mps"
            model = model.half().to("mps")
            bits = 16
        else:
            # 8-bit weights: about 4x less memory and faster on a laptop CPU.
            self.device = "cpu"
            engine = _quant_engine(torch)
            if engine:
                try:
                    from torch.ao.quantization import quantize_dynamic
                    torch.backends.quantized.engine = engine
                    model = quantize_dynamic(model, {torch.nn.Linear}, dtype=torch.qint8)
                    bits = 8
                except Exception as e:  # noqa: BLE001
                    print(f"[base] 8-bit didn't work here, using full size: {e}")
        self.model = model
        cfg = model.config
        cfg = getattr(cfg, "text_config", None) or cfg
        m = MODELS[model_id]
        self.strong = is_strong(model_id)
        self.lock = threading.Lock()
        self.info = {"params": params, "base": m["name"], "base_id": model_id, "repo": repo_for(model_id),
                     "strong": self.strong, "bits": bits, "personal": self.personal, "layers": cfg.num_hidden_layers, "dim": cfg.hidden_size,
                     "context": min(cfg.max_position_embeddings, 8192), "vocab": cfg.vocab_size}

    def write(self, messages, think=False, temperature=0.7, max_tokens=1200, cb=None, stopped=None, presence=0):
        """Same as MLXModel.write, for computers without an Apple chip."""
        prompt = self.tokenizer.apply_chat_template(list(messages), tokenize=False, add_generation_prompt=True,
                                                    enable_thinking=think)
        ids = self.tokenizer(prompt, return_tensors="pt", add_special_tokens=False)["input_ids"]
        limit = self.info["context"] - max_tokens - 16
        if limit > 0 and ids.shape[1] > limit:
            ids = self.torch.cat([ids[:, :limit // 3], ids[:, -(limit - limit // 3):]], dim=1)
        ids = ids.to(self.device)
        filt = ThinkFilter(think)

        on_think = getattr(STREAM, "think", None)

        def on_text(t):
            before = len(filt.notes)
            new = filt.feed(t)
            if on_think and len(filt.notes) > before:
                on_think(filt.notes[before:])
            if new and cb:
                cb(new)
        from transformers import StoppingCriteria, StoppingCriteriaList

        class Gone(StoppingCriteria):
            def __call__(self, input_ids, scores, **kw):
                return bool(stopped and stopped())
        streamer = _Streamer(self.tokenizer, on_text, True)
        with self.lock, self.torch.inference_mode():
            out = self.model.generate(ids, attention_mask=self.torch.ones_like(ids), max_new_tokens=max_tokens,
                                      do_sample=temperature > 0, temperature=max(temperature, 0.05),
                                      top_p=0.95 if think else 0.8, top_k=20, streamer=streamer,
                                      stopping_criteria=StoppingCriteriaList([Gone()]),
                                      pad_token_id=self.tokenizer.eos_token_id)
        tail = filt.end()
        if tail and cb:
            cb(tail)
        n = out.shape[1] - ids.shape[1]
        return filt.answer.strip(), filt.notes.strip(), "length" if n >= max_tokens else "stop"

    def chat(self, messages, temperature=0.3, max_tokens=600, cb=None, stopped=None):
        if self.strong:
            return self.write(messages, temperature=temperature, max_tokens=max_tokens, cb=cb, stopped=stopped)[0]
        return self._chat(messages, temperature, max_tokens)

    def _chat(self, messages, temperature=0.3, max_tokens=600):
        """Answer a full list of chat messages (used by Notebooks when Ollama isn't installed)."""
        prompt = self.tokenizer.apply_chat_template(list(messages), tokenize=False, add_generation_prompt=True)
        enc = self.tokenizer(prompt, return_tensors="pt")
        limit = self.info["context"] - max_tokens - 16
        if enc["input_ids"].shape[1] > limit:  # too long: keep the start (instructions) and the end (question)
            ids = enc["input_ids"][0]
            keep = limit // 2
            ids = self.torch.cat([ids[:keep], ids[-(limit - keep):]]).unsqueeze(0)
            enc = {"input_ids": ids, "attention_mask": self.torch.ones_like(ids)}
        enc = {k: v.to(self.device) for k, v in enc.items()}
        with self.torch.inference_mode():
            out = self.model.generate(**enc, max_new_tokens=max_tokens, do_sample=temperature > 0,
                                      temperature=max(temperature, 0.05), top_p=0.9, repetition_penalty=1.1,
                                      pad_token_id=self.tokenizer.eos_token_id)
        return self.tokenizer.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()

    def generate(self, message, history=(), max_tokens=220, temperature=0.6):
        import focus
        msgs = [{"role": "system", "content": focus.SYSTEM if getattr(self, "focus", False) else SYSTEM}]
        for h in list(history)[-6:]:
            msgs.append({"role": "user" if h["role"] == "User" else "assistant", "content": h["message"]})
        msgs.append({"role": "user", "content": message})
        prompt = self.tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        enc = self.tokenizer(prompt, return_tensors="pt").to(self.device)
        cb = getattr(STREAM, "cb", None)
        streamer = _Streamer(self.tokenizer, cb, True) if cb else None
        with self.torch.inference_mode():
            out = self.model.generate(**enc, max_new_tokens=max_tokens, do_sample=True,
                                      temperature=temperature, top_p=0.9, repetition_penalty=1.1,
                                      pad_token_id=self.tokenizer.eos_token_id, streamer=streamer)
        text = self.tokenizer.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True)
        return text.strip()


if __name__ == "__main__":
    cmd, mid = (sys.argv[1:3] + ["smart"])[:2] if len(sys.argv) > 1 else ("download", "smart")
    if mid not in MODELS:
        sys.exit(f"Pick one of: {', '.join(MODELS)}")
    if cmd == "download":
        download(mid)
    elif cmd == "chat":
        bm = load(mid)
        print(f"{bm.info['base']} ({bm.info['bits']}-bit). Type 'quit' to stop.")
        hist = []
        while (q := input("You: ").strip()) not in ("quit", "exit"):
            a = bm.generate(q, hist)
            print("Neural:", a)
            hist += [{"role": "User", "message": q}, {"role": "Bot", "message": a}]
    else:
        sys.exit(__doc__)
