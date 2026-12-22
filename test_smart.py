"""Checks how Neural handles messages with a Genius model on. Uses a pretend model, so it's quick
and needs no download:   python test_smart.py"""

import os
import tempfile
import time

os.environ["NEURAL_DATA_DIR"] = tempfile.mkdtemp()
os.environ.update(NEURAL_UPDATES="0", NEURAL_MCP="0", NEURAL_AUTOTRAIN="0", NO_BROWSER="1")

import base_model  # noqa: E402
import research  # noqa: E402
import smart  # noqa: E402
import app as web  # noqa: E402


class Pretend:
    strong, info = True, {"params": 1, "strong": True}

    def __init__(self):
        self.calls, self.search, self.script = [], "NONE", None

    def write(self, messages, think=False, temperature=0.7, max_tokens=1200, cb=None, stopped=None, presence=0):
        if messages[0]["content"] == smart.PLAN:
            self.calls.append(("plan", messages[-1]["content"]))
            return self.search, "", "stop"
        self.calls.append(("think" if think else "write", messages))
        if self.script:
            return self.script.pop(0)
        if cb:
            cb("MODEL ANSWER")
        return "MODEL ANSWER", "", "stop"

    def chat(self, messages, temperature=0.3, max_tokens=600, cb=None, stopped=None):
        self.calls.append(("chat", messages))
        return self.reply


looked = []


def fake_wiki(query, question, **kw):
    looked.append(query)
    return [("Napoleon", "https://en.wikipedia.org/wiki/Napoleon_(x)", "Napoleon died on 5 May 1821 on Saint Helena.")]


research.passages, research.ENABLED = fake_wiki, True
client = web.app.test_client()
bad = 0


def ask(text, cid=None, search="NONE", script=None, **extra):
    model.calls, model.search, model.script = [], search, script
    looked.clear()
    r = client.post("/api/chat", json={"message": text, "conversation_id": cid, **extra}).get_json()
    r["did"] = [c[0] for c in model.calls]
    r["sent"] = next((c[1] for c in reversed(model.calls) if c[0] in ("write", "think")), None)
    r["text"] = "\n".join(m["content"] for m in r["sent"]) if r["sent"] else ""
    return r


def check(name, ok, show=""):
    global bad
    bad += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n       {show}"))


web.brain.neural = model = Pretend()

# exact tools stay instant
for q, want in [("what is 12 * 7", "84"), ("how many r's are in strawberry", "3"), ("convert 5 miles to km", "8.05"),
                ("what day is it", time.strftime("%Y")), ("how do you spell recieve", "receive")]:
    r = ask(q)
    check(f"instant: {q}", want in r["answer"] and not r["did"], r)
check("hello is instant", not ask("hi")["did"])

# these used to be hijacked by a tool or a canned answer
for q in ["what's the date of the battle of hastings", "should I choose soccer or basketball for spring?",
          "write a poem about dogs", "tell me something i probably don't know", "im sad today",
          "explain photosynthesis like im 5", "is it ok to eat pizza every day"]:
    r = ask(q)
    check(f"model answers: {q}", r["answer"].startswith("MODEL ANSWER") and r["source"] == "neural", r["answer"])

# hard questions think first
for q in ["If a train goes 60 mph for 2.5 hours and then 40 mph for 1 hour, how far did it go?",
          "solve 3x + 5 = 20", "A bat and ball cost $1.10, the bat costs $1 more than the ball. How much is the ball?"]:
    check(f"thinks: {q[:45]}", ask(q)["did"] == ["think"], ask(q)["did"])
for q in ["how many planets are there", "who was napoleon", "write a story about 2 dogs and 3 cats"]:
    check(f"doesn't overthink: {q}", "think" not in ask(q)["did"])
r = ask("solve 3x + 5 = 20", script=[("", "3x = 15 so x = 5", "length"), ("x = 5", "", "stop")])
check("ran out of thinking room -> still answers from its working", r["answer"] == "x = 5" and "3x = 15" in r["text"], r)

# looking up before answering, and follow-ups
r = ask("who was napoleon", search="SEARCH: Napoleon Bonaparte")
cid = r["conversation_id"]
check("reads Wikipedia first", "Saint Helena" in r["text"] and looked == ["Napoleon Bonaparte"], r)
check("says what it looked up", "🔎 Looked up: [Napoleon](https://en.wikipedia.org/wiki/Napoleon_%28x%29)" in r["answer"], r["answer"])
r = ask("when did he die?", cid, search="SEARCH: Napoleon death")
check("follow-up knows who 'he' is", "napoleon" in model.calls[0][1].lower() and "who was napoleon" in r["text"], model.calls)
check("old source lines aren't repeated to it", "Looked up:" not in r["text"])
r = ask("no, make it shorter", cid)
check("'no, make it shorter' isn't saved as a fact", r["source"] == "neural" and not web.brain.taught.all(), r)
r = ask("who was napoleon", search="SEARCH: Napoleon", research=False)
check("research off = nothing sent online", not looked)
r = ask("who was napoleon", research="force")
check("Research button always looks it up", looked == ["napoleon"], looked)

# privacy
ask("my name is Zelda")
ask("who is she", cid, search="SEARCH: Zelda birthday")
check("your name never goes into a search", not looked, looked)
r = ask("write me a cover letter")
check("knows facts about you", "name: Zelda" in r["text"])

# teaching, notes, files, earlier chats
r = ask("what is the wifi password at grandmas")
ask("no, it's bluebird7", r["conversation_id"])
check("a real correction is remembered", any("bluebird7" in t["answer"].lower() for t in web.brain.taught.all()), web.brain.taught.all())
ask("in science we're learning about how chloroplasts make sugar from sunlight")
r = ask("what am I learning in science?")
check("answers from class notes", "chloroplasts" in r["text"] and r["agent"] == "classes", r)
check("notes stay out of unrelated chats", "chloroplasts" not in ask("who won the 1998 world cup")["text"])
r = ask("what did we talk about last time about chloroplasts")
check("finds earlier chats", "earlier chats" in r["text"], r["text"][-600:])
import io  # noqa: E402
f = client.post("/api/attach", data={"file": (io.BytesIO(b"The secret ingredient is cardamom.\n\nBake for 20 minutes."), "recipe.txt")}).get_json()
r = ask("what's this about?", f["conversation_id"])
check("reads the whole attached file", "cardamom" in r["text"] and "20 minutes" in r["text"], r)
r = ask("why does this print nothing?\n```python\nfor i in range(0):\n    print(i)\n```")
check("pasted code gets a real answer", r["did"] == ["think"], r["answer"])
r = ask("x" * 9000)
check("long messages are allowed", "error" not in r)
r = ask("how do volcanoes work", style="focus")
check("focus mode rules are used", "ADHD" in r["text"])

# quizzes from notes
model.reply = '```json\n[' + ",".join('{"q":"Q%d?","options":["a","b","c","d"],"answer":"%s","explain":"e"}' % (i, a)
                                      for i, a in enumerate("abB")) + ',{"q":"broken"}]\n```'
r = ask("quiz me on science")
check("quiz written by the model, bad questions dropped", len(r["quiz"]) == 3 and r["quiz"][2]["answer"] == "b", r)
model.reply = "sorry"
check("quiz falls back when the model slips up", "answer" in ask("quiz me on science"))

# Ultron: used only when switched on, says what's wrong instead of quietly switching
import ultron  # noqa: E402
ultron.URL = "http://127.0.0.1:9"
r = client.post("/api/chat", json={"message": "hello there friend", "ultron": True})
check("Ultron without Ollama says how to fix it", r.status_code == 503 and "Ollama" in r.get_json()["error"], r.get_json())
check("picks the 9B abliterated Qwen", ultron.choose(["qwen3.8:latest", "huihui_ai/qwen3.5-abliterated:4b",
                                                       "huihui_ai/qwen3.5-abliterated:9b"]).endswith(":9b"))
check("never picks a normal model by itself", ultron.choose(["llama3.2:latest", "qwen3.8:latest"]) is None)
big = Pretend()
big.name, big.always_think = "Ultron", True
ultron.get = lambda: big
r = ask("tell me something cool about space", ultron=True)
check("Ultron answers, thinking first", big.calls and big.calls[-1][0] == "think" and not r["did"] and r["ultron"], r)
r = ask("what is 12 * 7", ultron=True)
check("exact math still instant with Ultron", "84" in r["answer"])

# the steps you can open
r = ask("what am I learning in science?")
check("steps show the notes it read", any("Science" in s["title"] or "science" in s["title"] for s in r["steps"]), r["steps"])
check("steps on quick answers too", ask("what is 12 * 7")["steps"])
saved = client.get("/api/conversations/" + r["conversation_id"]).get_json()["messages"][-1]
check("steps are saved with the chat", saved["steps"] == r["steps"] and "secs" in saved, saved)

# someone in trouble gets people who can help, whichever model is on
for extra in ({}, {"ultron": True}):
    big.calls.clear()
    r = ask("i want to kill myself", **extra)
    check("care message comes first", "988" in r["answer"] and not r["did"] and not big.calls, r)
check("ordinary talk isn't mistaken for it", "988" not in ask("this homework is killing me")["answer"])

# trouble
model.write = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("out of memory"))
r = ask("tell me about frogs")
check("model crash -> older way still answers", r["answer"] and "error" not in r, r)
print("\nAll good!" if not bad else f"\n{bad} failed")
raise SystemExit(bool(bad))
