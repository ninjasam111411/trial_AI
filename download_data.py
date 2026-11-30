"""
Download free, public training text for Neural. This is text only, never a
pretrained model: Neural still learns everything itself.

    python download_data.py                         # recommended starter set
    python download_data.py --only wiki --wiki-all  # all of Simple English Wikipedia (encyclopedia)
    python download_data.py --edu-mb 2000           # more = smarter, but slower to train

What it gets:
  data/pretrain/tinystories.txt   simple English stories        (grammar, storytelling)
  data/pretrain/wikipedia.txt     Simple English Wikipedia      (facts; also the offline encyclopedia)
  data/pretrain/fineweb_edu.txt   high-quality educational web  (knowledge, explaining things)
  data/chats/smoltalk.txt         chat conversations for small models (answering well)
  data/chats/dolly.txt            15k human-written Q&A
  data/chats/alpaca.txt           52k instruction answers

Licenses: TinyStories CDLA-Sharing-1.0, Wikipedia CC BY-SA, FineWeb-Edu ODC-By,
SmolTalk Apache-2.0, Dolly CC BY-SA 3.0, Alpaca-cleaned CC BY-NC 4.0 (fine for
personal use; skip with --no-alpaca if you ever sell this).
"""

import argparse
import re

from config import CHAT_DATA_DIR, PRETRAIN_DIR

p = argparse.ArgumentParser()
p.add_argument("--only", help="comma list of: stories,wiki,edu,chats")
p.add_argument("--stories-mb", type=int, default=200)
p.add_argument("--wiki-mb", type=int, default=200)
p.add_argument("--wiki-all", action="store_true", help="all of Simple English Wikipedia")
p.add_argument("--edu-mb", type=int, default=300)
p.add_argument("--chats-max", type=int, default=60000, help="most SmolTalk conversations to keep")
p.add_argument("--max-answer", type=int, default=1500, help="skip answers longer than this (characters)")
p.add_argument("--no-alpaca", action="store_true")
args = p.parse_args()
only = set(args.only.split(",")) if args.only else {"stories", "wiki", "edu", "chats"}

try:
    from datasets import load_dataset
except ImportError:
    raise SystemExit("Run: pip install datasets")

PRETRAIN_DIR.mkdir(parents=True, exist_ok=True)
CHAT_DATA_DIR.mkdir(parents=True, exist_ok=True)
failed = []


def clean(text):
    text = text.replace("\r", "").strip()
    return re.sub(r"\n{3,}", "\n\n", text)


def write_docs(name, rows, field, limit_mb, title_field=None):
    path = PRETRAIN_DIR / f"{name}.txt"
    limit = limit_mb * 1_000_000 if limit_mb else float("inf")
    size = n = 0
    shown = f"{limit_mb}" if limit_mb else "all"
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            text = clean(row[field])
            if len(text) < 100:
                continue
            if title_field and row.get(title_field):
                text = row[title_field].strip() + "\n" + text  # first line = title
            f.write(text + "\n<|end|>\n")
            size += len(text)
            n += 1
            if n % 20000 == 0:
                print(f"  {name}: {size / 1e6:.0f} / {shown} MB", flush=True)
            if size >= limit:
                break
    print(f"  saved {n:,} documents to {path}", flush=True)


def one_line(text):
    # Chat files use blank lines between conversations, so no blank lines inside.
    return re.sub(r"\n\s*\n+", "\n", clean(text))


def write_chats(name, rows, to_turns, limit=None):
    path = CHAT_DATA_DIR / f"{name}.txt"
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            turns = to_turns(row)
            if not turns or any(not t for _, t in turns) or turns[0][0] != "user":
                continue
            if any(len(t) > args.max_answer for r, t in turns if r == "bot"):
                continue
            f.write("\n".join(f"{'User' if r == 'user' else 'Bot'}: {one_line(t)}" for r, t in turns) + "\n\n")
            n += 1
            if limit and n >= limit:
                break
    print(f"  saved {n:,} conversations to {path}", flush=True)


def step(label, fn):
    print(label, flush=True)
    try:
        fn()
    except Exception as e:  # noqa: BLE001 - one source failing shouldn't stop the rest
        failed.append(label)
        print(f"  skipped ({type(e).__name__}: {e})", flush=True)


def with_context(instruction, context):
    return f"{instruction}\n{context}" if context and context.strip() else instruction


def smoltalk_turns(row):
    turns = []
    for m in row.get("messages", []):
        role = {"user": "user", "assistant": "bot"}.get(m.get("role"))
        if role:
            turns.append((role, m.get("content", "")))
    return turns[:6]


if "stories" in only and args.stories_mb:
    step("Downloading TinyStories...", lambda: write_docs(
        "tinystories", load_dataset("roneneldan/TinyStories", split="train", streaming=True),
        "text", args.stories_mb))

if "wiki" in only and (args.wiki_mb or args.wiki_all):
    step("Downloading Simple English Wikipedia...", lambda: write_docs(
        "wikipedia", load_dataset("wikimedia/wikipedia", "20231101.simple", split="train", streaming=True),
        "text", 0 if args.wiki_all else args.wiki_mb, title_field="title"))

if "edu" in only and args.edu_mb:
    step("Downloading FineWeb-Edu (educational text)...", lambda: write_docs(
        "fineweb_edu", load_dataset("HuggingFaceFW/fineweb-edu", name="sample-10BT", split="train",
                                    streaming=True), "text", args.edu_mb))

if "chats" in only:
    step("Downloading SmolTalk (chat conversations)...", lambda: write_chats(
        "smoltalk", load_dataset("HuggingFaceTB/smol-smoltalk", split="train", streaming=True),
        smoltalk_turns, args.chats_max))
    step("Downloading Dolly 15k...", lambda: write_chats(
        "dolly", load_dataset("databricks/databricks-dolly-15k", split="train"),
        lambda r: [("user", with_context(r["instruction"], r["context"])), ("bot", r["response"])]))
    if not args.no_alpaca:
        step("Downloading Alpaca (cleaned)...", lambda: write_chats(
            "alpaca", load_dataset("yahma/alpaca-cleaned", split="train"),
            lambda r: [("user", with_context(r["instruction"], r["input"])), ("bot", r["output"])]))

if failed:
    print(f"\nSome downloads were skipped: {', '.join(failed)}. Training still works with the rest.")
print("\nDone!")
if (PRETRAIN_DIR / "wikipedia.txt").exists() and ("wiki" in only):
    print("  Build the offline encyclopedia: python encyclopedia.py build")
