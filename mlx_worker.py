"""Runs a Smart model on a Mac's Apple chip (MLX), in its own process.

Neural (base_model.MLXModel) starts this and talks to it with one JSON object per line:

    in   {"id": 1, "messages": [...], "think": false, "max_tokens": 900, "temperature": 0.7}
         {"cancel": 1}
    out  {"ready": {...}}            the model is loaded
         {"id": 1, "t": "Hel"}       new text (raw, including any <think> part)
         {"id": 1, "done": true, "tokens": 42, "tps": 31.5, "finish": "stop"}
         {"id": 1, "error": "..."}

A separate process means running out of memory can't take Neural down with it, and
switching models really frees the memory.
"""

import json
import os
import queue
import sys
import threading

OUT = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
os.dup2(2, 1)  # anything a library prints goes to stderr, never into the replies


def send(**obj):
    OUT.write(json.dumps(obj, ensure_ascii=False) + "\n")
    OUT.flush()


def main(path):
    jobs, cancelled = queue.Queue(), set()

    def read():
        for line in sys.stdin:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if "cancel" in msg:
                cancelled.add(msg["cancel"])
            else:
                jobs.put(msg)
        os._exit(0)  # Neural closed

    try:
        import mlx.core as mx
        from mlx.utils import tree_flatten
        from mlx_lm import load, stream_generate
        from mlx_lm.sample_utils import make_logits_processors, make_sampler
        model, tok, cfg = load(path, return_config=True)
    except Exception as e:  # noqa: BLE001
        send(error=f"{type(e).__name__}: {e}", fatal=True)
        return
    text_cfg = cfg.get("text_config", cfg)
    send(ready={"layers": text_cfg.get("num_hidden_layers"), "dim": text_cfg.get("hidden_size"),
                "vocab": text_cfg.get("vocab_size"),
                "weights": sum(v.size for _, v in tree_flatten(model.parameters()))})
    threading.Thread(target=read, daemon=True).start()

    while True:
        job = jobs.get()
        jid = job.get("id")
        try:
            think = bool(job.get("think"))
            ids = tok.apply_chat_template(job["messages"], add_generation_prompt=True, tokenize=True,
                                          enable_thinking=think)
            ids = list(ids["input_ids"] if hasattr(ids, "keys") else ids)
            limit = int(job.get("context", 16384)) - 64
            if len(ids) > limit:  # too long: keep the start (instructions) and the end (your question)
                ids = ids[:limit // 3] + ids[-(limit - limit // 3):]
            temp = float(job.get("temperature", 0.7))
            sampler = make_sampler(temp, top_p=0.95 if think else 0.8, top_k=20)
            extra = make_logits_processors(presence_penalty=job.get("presence"), presence_context_size=256) \
                if job.get("presence") else None
            last = None
            for last in stream_generate(model, tok, ids, max_tokens=int(job.get("max_tokens", 900)),
                                        sampler=sampler, logits_processors=extra):
                if last.text:
                    send(id=jid, t=last.text)
                if jid in cancelled:
                    break
            send(id=jid, done=True, tokens=getattr(last, "generation_tokens", 0),
                 tps=round(getattr(last, "generation_tps", 0) or 0, 1),
                 finish="cancelled" if jid in cancelled else getattr(last, "finish_reason", None) or "stop")
        except Exception as e:  # noqa: BLE001
            send(id=jid, error=f"{type(e).__name__}: {e}")
        cancelled.discard(jid)
        mx.clear_cache()


if __name__ == "__main__":
    main(sys.argv[1])
