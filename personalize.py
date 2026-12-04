"""🎯 Personalize the Smart model on YOUR chats (a small LoRA fine-tune).

Teaches the Smart base model (SmolLM2) from:
  - answers you taught Neural ("no, the answer is ...")
  - chats you gave a 👍
  - the formal/casual writing samples you gave the Humanizer (as style examples)

LoRA only trains a tiny add-on (about 1% of the weights), so it takes minutes on a laptop
(faster on an Apple M-chip). The add-on is saved next to the model and loaded automatically.
Run it again any time you've taught Neural more. "Undo" just deletes the add-on.

    python personalize.py smart          (prints "Step X/Y" for the progress bar)
"""

import json
import random
import shutil
import sys
import time

import base_model
from config import SAVE_DIR
from learning import ChatLog, TaughtStore

MIN_EXAMPLES = 8


def adapter_dir(model_id):
    return base_model.folder(model_id) / "personal"


def has_adapter(model_id):
    return (adapter_dir(model_id) / "adapter_config.json").exists()


def examples():
    """(question, answer) pairs that show how you want Neural to answer."""
    out = []
    for t in TaughtStore().all():
        if t.get("question") and t.get("answer"):
            out.append((t["question"], t["answer"]))
    for e in ChatLog().entries():
        if e.get("rating") == "good" and e.get("user") and e.get("bot"):
            out.append((e.get("corrected") or e["user"], e["bot"]))
    seen, uniq = set(), []
    for q, a in out:
        k = q.strip().lower()
        if k not in seen and len(a) < 2000:
            seen.add(k)
            uniq.append((q.strip(), a.strip()))
    return uniq


def status(model_id):
    info = {"examples": len(examples()), "min": MIN_EXAMPLES, "personalized": has_adapter(model_id)}
    meta = adapter_dir(model_id) / "neural.json"
    if meta.exists():
        info.update(json.loads(meta.read_text()))
    return info


def train(model_id, epochs=3, lr=2e-4):
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    pairs = examples()
    if len(pairs) < MIN_EXAMPLES:
        sys.exit(f"Need at least {MIN_EXAMPLES} examples (taught answers or 👍 chats); you have {len(pairs)}.")
    path = base_model.folder(model_id)
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
    if not getattr(tok, "chat_template", None):
        tok.chat_template = base_model.CHATML
    device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    model = AutoModelForCausalLM.from_pretrained(path, local_files_only=True, dtype=torch.float32).to(device)
    model = get_peft_model(model, LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05, task_type="CAUSAL_LM",
                                             target_modules=["q_proj", "k_proj", "v_proj", "o_proj"]))
    model.train()
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=lr)

    def encode(q, a):
        msgs = [{"role": "system", "content": base_model.SYSTEM}, {"role": "user", "content": q}]
        prompt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
        a_ids = tok(a + (tok.eos_token or ""), add_special_tokens=False)["input_ids"]
        ids = (p_ids + a_ids)[:768]
        labels = ([-100] * len(p_ids) + a_ids)[:768]  # only learn the answers
        return torch.tensor([ids], device=device), torch.tensor([labels], device=device)

    data = [encode(q, a) for q, a in pairs]
    total = epochs * len(data)
    step = 0
    print(f"Personalizing {model_id} on {len(data)} examples ({device})", flush=True)
    start = time.time()
    for _ in range(epochs):
        random.shuffle(data)
        for ids, labels in data:
            loss = model(input_ids=ids, labels=labels).loss
            loss.backward()
            opt.step()
            opt.zero_grad()
            step += 1
            print(f"Step {step}/{total}  loss {loss.item():.3f}", flush=True)
    out = adapter_dir(model_id)
    if out.exists():
        shutil.rmtree(out)
    model.save_pretrained(out)
    (out / "neural.json").write_text(json.dumps({"trained_on": len(data), "time": int(time.time()),
                                                 "minutes": round((time.time() - start) / 60, 1)}))
    print("Personalized (saved)", flush=True)


def remove(model_id):
    shutil.rmtree(adapter_dir(model_id), ignore_errors=True)


if __name__ == "__main__":
    mid = sys.argv[1] if len(sys.argv) > 1 else "smart"
    if mid not in base_model.MODELS:
        sys.exit(f"Pick one of: {', '.join(base_model.MODELS)}")
    train(mid)
