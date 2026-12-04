"""A small model someone already trained on trillions of words (SmolLM2,
Apache 2.0), shrunk to 8-bit so it's light on a laptop.

Neural's own model is trained from scratch on your computer, which can only
read a tiny fraction of the text the big labs use. Starting from SmolLM2 gives
Neural that head start. It's downloaded once, then runs fully offline.

    python base_model.py download smart     # get one (shows "X / Y MB")
    python base_model.py chat smart         # try it in the terminal
"""

import json
import os
import platform
import re
import sys
import threading
import urllib.request
from pathlib import Path

from config import SAVE_DIR

BASE_DIR = SAVE_DIR / "base"
ACTIVE_FILE = BASE_DIR / "active.json"
HUB = os.environ.get("NEURAL_HF_HUB", "https://huggingface.co")

MODELS = {
    "light": dict(name="Light", repo="HuggingFaceTB/SmolLM2-135M-Instruct", params="135M",
                  download_mb=270, ram="about 200 MB"),
    "smart": dict(name="Smart", repo="HuggingFaceTB/SmolLM2-360M-Instruct", params="360M",
                  download_mb=725, ram="about 450 MB"),
    "smartest": dict(name="Smartest", repo="HuggingFaceTB/SmolLM2-1.7B-Instruct", params="1.7B",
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


def folder(model_id):
    return BASE_DIR / model_id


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


def status():
    return {"active": active(),
            "models": {k: {**v, "downloaded": downloaded(k)} for k, v in MODELS.items()}}


# ---- download ------------------------------------------------------------
def download(model_id):
    m = MODELS[model_id]
    out = folder(model_id)
    out.mkdir(parents=True, exist_ok=True)
    total = m["download_mb"]
    try:  # real sizes, so the progress bar is right
        with urllib.request.urlopen(f"{HUB}/api/models/{m['repo']}?blobs=true", timeout=30) as r:
            sizes = {s["rfilename"]: s.get("size", 0) for s in json.load(r).get("siblings", [])}
        total = max(1, round(sum(sizes.get(f, 0) for f in FILES) / 1e6))
    except Exception:  # noqa: BLE001
        pass
    print(f"Downloading {m['name']} ({m['params']} parameters, about {total} MB)", flush=True)
    done_mb = 0.0
    for name in FILES:
        target = out / name
        url = f"{HUB}/{m['repo']}/resolve/main/{name}"
        try:
            resp = urllib.request.urlopen(url, timeout=60)
        except urllib.error.HTTPError as e:
            if e.code == 404 and name in OPTIONAL:
                continue  # optional
            raise
        tmp = target.with_suffix(target.suffix + ".part")
        last = -1
        with resp, open(tmp, "wb") as fh:
            while chunk := resp.read(1 << 20):
                fh.write(chunk)
                done_mb += len(chunk) / 1e6
                if int(done_mb) // 5 != last:
                    last = int(done_mb) // 5
                    print(f"{int(done_mb)} / {total} MB", flush=True)
        os.replace(tmp, target)
    (out / "done").write_text("ok")
    print(f"{total} / {total} MB", flush=True)
    print("Download finished (saved)", flush=True)


# ---- running it ----------------------------------------------------------
STREAM = threading.local()  # STREAM.cb = fn(text) to get words as they're written (live typing)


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
        m = MODELS[model_id]
        self.info = {"params": params, "base": m["name"], "base_id": model_id, "repo": m["repo"],
                     "bits": bits, "personal": self.personal, "layers": cfg.num_hidden_layers, "dim": cfg.hidden_size,
                     "context": min(cfg.max_position_embeddings, 8192), "vocab": cfg.vocab_size}

    def chat(self, messages, temperature=0.3, max_tokens=600):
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
        bm = BaseModel(mid)
        print(f"{bm.info['base']} ({bm.info['bits']}-bit). Type 'quit' to stop.")
        hist = []
        while (q := input("You: ").strip()) not in ("quit", "exit"):
            a = bm.generate(q, hist)
            print("Neural:", a)
            hist += [{"role": "User", "message": q}, {"role": "Bot", "message": a}]
    else:
        sys.exit(__doc__)
