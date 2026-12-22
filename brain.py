"""
The chatbot's "brain", shared by main.py, app.py and test_chat.py.

Answering a message goes through these steps:
  0. Spelling    - fix typos first (and answer "how do you spell X?").
  1. Calculator  - exact answers for arithmetic like "12 * 7".
  2. Knowledge   - fuzzy-match the message against data/intents.json and
                   reply with a known answer when the match is strong.
  3. Neural net  - otherwise, the trained transformer writes a reply.

This hybrid approach makes a small model feel much smarter: it is reliable
on things it was taught, and still creative on everything else.
"""

import ast
import difflib
import json
import operator
import random
import re
from pathlib import Path

from config import MODEL_FILE, load_intents
from learning import ChatLog, Speller, TaughtStore, words_in
from style import FOLLOW_UPS, OPENERS, humanize, kind_for
from agents import AGENTS, agent_for, public_list
from files import search as search_files
from encyclopedia import Encyclopedia
import tools as quick_tools
from research import is_personal, is_question, keywords as research_keywords

MATCH_THRESHOLD = 0.72


# ---- 1. Calculator -------------------------------------------------------
_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub,
    ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.Pow: operator.pow, ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}


def _eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("exponent too large")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("unsupported")


def calculate(message):
    text = message.lower()
    for word, symbol in (("plus", "+"), ("minus", "-"), ("times", "*"),
                         ("multiplied by", "*"), ("divided by", "/"),
                         ("x", "*"), ("^", "**")):
        text = re.sub(rf"(?<=[\d\s]){re.escape(word)}(?=[\d\s])", f" {symbol} ", text)

    candidates = [
        c.strip() for c in re.findall(r"[\d\.\s\+\-\*/\(\)%]+", text)
        if re.search(r"\d\s*[\+\-\*/%]+\s*[\d\(]", c)
    ]
    if not candidates:
        return None
    expr = " ".join(max(candidates, key=len).split())

    try:
        value = _eval(ast.parse(expr, mode="eval").body)
    except (ValueError, SyntaxError, ZeroDivisionError, TypeError):
        return None

    if isinstance(value, float) and value.is_integer():
        value = int(value)
    elif isinstance(value, float):
        value = round(value, 6)
    return f"{expr} = {value}"


# ---- 1b. Letter tools (exact answers about spelling) ----------------------
_LETTER = r"(?:the\s+letter\s+)?['\"]?([a-z])['\"]?(?:'s|s)?"
_WORD = r"(?:the\s+word\s+)?['\"]?([a-z][a-z'-]*)['\"]?"
COUNT_LETTER_RE = re.compile(rf"how\s+many\s+{_LETTER}\s+(?:are\s+|is\s+)?(?:there\s+)?in\s+{_WORD}", re.I)
COUNT_TIMES_RE = re.compile(rf"how\s+many\s+times\s+(?:does|is)\s+{_LETTER}\s+(?:appear|show up|used)?\s*in\s+{_WORD}", re.I)
COUNT_ALL_RE = re.compile(rf"how\s+many\s+(letters|vowels|consonants)\s+(?:are\s+)?(?:there\s+)?(?:in|does)\s+{_WORD}", re.I)
REVERSE_RE = re.compile(rf"(?:spell|write|say)\s+{_WORD}\s+backwards?|reverse\s+(?:the\s+word\s+)?{_WORD}", re.I)
NTH_RE = re.compile(rf"what(?:'?s| is)\s+the\s+(first|last|second|third|fourth|fifth|\d+(?:st|nd|rd|th))\s+letter\s+(?:of|in)\s+{_WORD}", re.I)
ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}


def letter_tools(message):
    m = COUNT_LETTER_RE.search(message) or COUNT_TIMES_RE.search(message)
    if m:
        letter, word = m.group(1).lower(), m.group(2).strip("'-")
        n = word.lower().count(letter)
        marked = re.sub(f"({re.escape(letter)}+)", r"**\1**", word, flags=re.I)
        noun = f"{letter}'s" if n != 1 else letter
        if n == 0:
            return f"There are no {letter}'s in \"{word}\"."
        return f"There {'is' if n == 1 else 'are'} {n} {noun} in \"{word}\": {marked}"
    m = COUNT_ALL_RE.search(message)
    if m:
        kind, word = m.group(1).lower(), m.group(2).strip("'-")
        letters = [c for c in word.lower() if c.isalpha()]
        if kind == "letters":
            return f"\"{word}\" has {len(letters)} letters: {'-'.join(c.upper() for c in letters)}."
        vowels = [c for c in letters if c in "aeiou"]
        picked = vowels if kind == "vowels" else [c for c in letters if c not in "aeiou"]
        return f"\"{word}\" has {len(picked)} {kind}: {', '.join(picked) or 'none'}."
    m = REVERSE_RE.search(message)
    if m:
        word = (m.group(1) or m.group(2)).strip("'-")
        return f"\"{word}\" backwards is \"{word[::-1]}\"."
    m = NTH_RE.search(message)
    if m:
        which, word = m.group(1).lower(), m.group(2).strip("'-")
        n = len(word) if which == "last" else ORDINALS.get(which) or int(re.sub(r"\D", "", which))
        if 1 <= n <= len(word):
            return f"The {which} letter of \"{word}\" is \"{word[n - 1]}\"."
        return f"\"{word}\" only has {len(word)} letters."
    return None


# ---- 2. Knowledge base ---------------------------------------------------
def _normalize(text):
    text = text.lower().replace("what's", "what is").replace("i'm", "i am")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return " ".join(text.split())


STOPWORDS = set("""a an the is are was were am be do does did you your i me my we our it
its to of in on at for with about what whats who how why when where which can could would
should will tell give say please hey hi hello this that there and or so just some any
very really much many more most tell u ur r""".split())


KEY_STOPWORDS = STOPWORDS - {"you", "your", "u", "ur", "i", "me", "my"}


class KnowledgeBase:
    def __init__(self, extra_intents=()):
        self.entries = []  # (normalized pattern, word set, intent, agent)
        intents = load_intents()
        self.topic_count = len(intents)
        self.agent_topics = {}
        for intent in list(intents) + list(extra_intents):
            agent = agent_for(intent)
            self.agent_topics[agent] = self.agent_topics.get(agent, 0) + 1
            for pattern in intent["patterns"]:
                norm = _normalize(pattern)
                self.entries.append((norm, set(norm.split()), intent, agent))

    @staticmethod
    def _score(norm, words, pattern, pattern_words, intent):
        ratio = difflib.SequenceMatcher(None, norm, pattern).ratio()
        union = words | pattern_words
        overlap = len(words & pattern_words) / len(union) if union else 0
        score = max(ratio, 0.5 * ratio + 0.5 * overlap)
        # The important words must agree: "tell me about frogs" is not
        # "tell me about dogs", even though the sentences look alike.
        # "you"/"I" count here: "how smart are YOU" is not about octopuses.
        key_msg, key_pat = words - KEY_STOPWORDS, pattern_words - KEY_STOPWORDS
        shared = key_msg & key_pat
        if key_msg and key_pat and not shared:
            score *= 0.6
        elif key_msg - key_pat and key_pat - key_msg:
            score *= 0.7   # a key word was swapped (spain vs japan)
        elif key_msg - key_pat:
            # you mentioned something extra it doesn't cover
            score *= 0.85 if len(shared) < 2 else 0.95
        elif key_pat - key_msg:
            # the known question has an extra detail ("abraham" lincoln)
            score *= 0.9
        # One- or two-word topics ("macbeth", "ww1"): if every important
        # word is in the known question, that's a match.
        topic = words - STOPWORDS
        if len(words) <= 2 and topic and all(len(w) >= 3 for w in topic) \
                and topic <= (pattern_words - STOPWORDS):
            score = max(score, 0.8)
        if intent["tag"].startswith("taught_"):
            score += 0.06  # what people taught it beats the built-in answer
        return score

    def match_agents(self, message, only=None):
        """Ask every agent: what's your best answer, and how sure are you?
        Returns {agent_id: (score, intent)}."""
        norm = _normalize(message)
        words = set(norm.split())
        best = {}
        for pattern, pattern_words, intent, agent in self.entries:
            if only and agent != only:
                continue
            score = self._score(norm, words, pattern, pattern_words, intent)
            if score > best.get(agent, (0, None))[0]:
                best[agent] = (score, intent)
        return best

    def match(self, message, only=None):
        """Return (score, intent) for the closest known question."""
        best = self.match_agents(message, only)
        return max(best.values(), key=lambda v: v[0]) if best else (0.0, None)


# ---- 3. Neural network ---------------------------------------------------
from base_model import UNSURE_RE  # noqa: E402


class NeuralModel:
    """Neural's own self-trained language model (see model.py / train.py)."""

    def __init__(self, path=MODEL_FILE):
        import torch
        from model import NeuralLM
        from tokenizer import Tokenizer

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        ckpt = torch.load(path, map_location=self.device, weights_only=False)
        if ckpt.get("format") != 2:
            raise ValueError("old model format - press Train in the Brain panel to make a new one")

        self.tokenizer = Tokenizer.from_string(ckpt["tokenizer"])

        c = ckpt["config"]
        self.model = NeuralLM(c["vocab"], c["dim"], c["layers"], c["heads"], c["context"]).to(self.device)
        self.model.load_state_dict(ckpt["model"])
        self.model.eval()
        self.info = {"params": ckpt.get("params", self.model.num_params()),
                     "stage": ckpt.get("stage"), **c}
        self.stop = {self.tokenizer.end_id, self.tokenizer.user_id}

    def generate(self, message, history=(), max_tokens=200, temperature=0.7):
        turns = [("user" if m["role"] == "User" else "bot", m["message"]) for m in history]
        ids = self.tokenizer.chat_prompt(turns, message)
        out = self.model.generate(ids, max_tokens=max_tokens, temperature=temperature,
                                  stop_ids=self.stop)
        return self.tokenizer.decode(out).strip()


# ---- Agents, files and code ----------------------------------------------
AGENT_BY_ID = {a["id"]: a for a in AGENTS}
AGENT_NAMES = {**{a["id"]: a["id"] for a in AGENTS}, **{a["name"].lower(): a["id"] for a in AGENTS}}
FORGET_RE = re.compile(r"^(?!.*\b(don'?t|never|not|dont) forget\b)(?!.*\bforget to\b)"
                       r"(?:.*\b(forget|unlearn|erase)\b|.*\b(remove|delete|clear|get rid of|drop)\b.{0,25}"
                       r"\b(memory|memories|what you (learned|know|remember))\b)", re.I | re.S)
FORGET_ABOUT_RE = re.compile(r"\b(?:forget|remove|delete)\b.{0,30}?\b(?:about|for|when i say|"
                             r"the answer (?:to|for))\s+[\"']?(?P<what>[^\"'\n]{1,80})", re.I)


def worth_remembering(question, answer):
    """A memory that answers a greeting or short chat ("hi") with a looked-up
    article is a mistake (like "hi" -> the TV show Hi-de-Hi!)."""
    looked_up = "(From Wikipedia:" in answer
    return not looked_up or is_question(question) or len(research_keywords(question)) >= 2


MENTION_RE = re.compile(r"^@([a-z]+)\b[\s,:]*", re.I)
SAVE_FILE_RE = re.compile(r"\b(save|download|make|turn|put|export)\b.*\b(that|it|this|the code|code)\b.*\bfile\b", re.I)
FILE_SUMMARY_RE = re.compile(r"\b(summar|what('| i)?s (the|this|my) (file|document|doc|pdf)|what is (it|this) about|what('s| is) in (the|my|this) (file|document|doc|pdf))", re.I)
CODE_RE = re.compile(r"```(\w*)\n?(.*?)```", re.S)
USER_CODE_RE = re.compile(r"```(\w*)\n(.*?)(?:```|$)", re.S)
EXTENSIONS = {"python": ".py", "py": ".py", "javascript": ".js", "js": ".js", "html": ".html",
              "css": ".css", "lua": ".lua", "luau": ".lua", "json": ".json", "bash": ".sh",
              "sh": ".sh", "bat": ".bat", "java": ".java", "c": ".c", "cpp": ".cpp", "sql": ".sql"}


def guess_ext(code):
    if re.search(r"^\s*(def |import |print\()", code, re.M):
        return ".py"
    if re.search(r"\b(local |function\b.*\bend\b|game:GetService)", code, re.S):
        return ".lua"
    if "<html" in code.lower() or "<div" in code.lower():
        return ".html"
    if re.search(r"\b(const|let|function)\b.*[;{]", code):
        return ".js"
    return ".txt"


# ---- Learning from what people tell it ----------------------------------
TEACH_INVITE = "tell me and I'll remember"
QUESTION_STARTS = ("what", "who", "why", "how", "when", "where", "which", "whats", "whos",
                   "is", "are", "can", "could", "do", "does", "did", "will", "would",
                   "should", "tell", "explain", "give", "show", "say", "define")
CORRECTION_RE = re.compile(
    r"^(?:actually|no+|nope|wrong|that'?s (?:wrong|not right)|not quite)[\s,.!:-]+(?:it'?s\s+)?(.+)",
    re.I)


# With a Genius model, "no, make it shorter" is a request, not a fact to remember. Only
# "no, it's Paris" / "actually the answer is 12" teaches it something.
STRICT_CORRECTION_RE = re.compile(
    r"^(?:actually|no+|nope|wrong|that'?s (?:wrong|not right)|not quite)[\s,.!:-]+"
    r"(?:it'?s|it is|the (?:right |correct |real )?answer(?:'s| is))\s+(.+)", re.I | re.S)
RANDOM_RE = re.compile(r"\b(random|flip|toss|heads or tails|roll|dice|pick (one )?for me|pick a number)\b", re.I)
ONLY_MATH_RE = re.compile(r"^\s*(?:(?:hey|ok|so|and|please|what(?:'?s| is)|calculate|compute|solve|how much is)\s+)*"
                          r"(?=.*\d)(?:[\d\s.,+\-*/x×÷^()%=?]|plus|minus|times|multiplied by|divided by)+$", re.I)


def is_statement(text):
    t = text.strip().lower()
    words = t.split()
    return (len(words) >= 3 and not t.endswith("?")
            and words[0].strip(",.!") not in QUESTION_STARTS)


def tidy(text):
    text = text.strip()
    text = text[0].upper() + text[1:] if text else text
    return text if text.endswith((".", "!", "?")) else text + "."


# ---- Putting it together -------------------------------------------------
SPELL_RE = re.compile(r"(?:how|hw|hwo) (?:do you|do u|do i|to|would you) spell ([a-z']+)", re.I)


class Brain:
    def __init__(self, model_path=MODEL_FILE):
        self.model_path = model_path
        self.speller = Speller()
        self.chat_log = ChatLog()
        self.taught = TaughtStore()
        self.knowledge = None
        self.neural = None
        self.encyclopedia = Encyclopedia()
        self.last_reply = None
        self.clean_memory()
        self.reload_knowledge()
        self.reload_model()

    def clean_memory(self):
        """Neural checks its own memory and drops mistakes."""
        n = self.taught.remove(lambda t: worth_remembering(t["question"], t["answer"]))
        if n:
            print(f"[brain] Cleaned {n} bad memor{'y' if n == 1 else 'ies'} out of my memory.")
        return n

    def forget(self, text=None, question=None):
        """Forget memories whose answer matches text, or whose question matches question."""
        t = _normalize(text or "")
        q = _normalize(question or "")

        def keep(item):
            a, iq = _normalize(item["answer"]), _normalize(item["question"])
            if t and len(t) > 10 and (a in t or (len(a) > 10 and t in a)):
                return False
            if q and (iq == q or (len(q) > 3 and q in iq)):
                return False
            return True
        n = self.taught.remove(keep)
        if n:
            self.reload_knowledge()
        return n

    def forget_command(self, message, history):
        """"forget that", "remove this memory <pasted answer>", "forget about hi"."""
        if not FORGET_RE.search(message) or len(message) > 2000:
            return None
        about = FORGET_ABOUT_RE.search(message)
        # Pasted text after the command, else the last thing I said.
        pasted = re.split(r"\b(memory|memories|forget|that|this)\b[:\s]*", message, maxsplit=1, flags=re.I)
        pasted = pasted[-1].strip() if len(pasted) > 1 else ""
        last = next((h["message"] for h in reversed(list(history)) if h["role"] != "User"), "")
        n = 0
        if len(pasted) > 20:
            n = self.forget(text=pasted)
        if not n and about and len(about.group("what").split()) <= 8:
            n = self.forget(question=about.group("what").strip(" ?.!"))
        if not n and last:
            n = self.forget(text=last)
        if n:
            return (f"Done, I forgot that{f' ({n} memories)' if n > 1 else ''}. "
                    "If you ask again I'll answer fresh. You can see everything I remember in 🧠 Brain & training.")
        if pasted or about or re.search(r"\bmemor", message, re.I):
            return ("I couldn't find that in my memory. Open 🧠 Brain & training → 💡 What I remember "
                    "to see and delete memories.")
        return None

    def reload_knowledge(self):
        self.knowledge = KnowledgeBase(self.taught.as_intents())
        # Facts it knows, to spot when the neural net just pastes in a
        # memorized fact that doesn't fit the question.
        self.known_facts = [_normalize(r) for i in load_intents() if kind_for(i) == "fact"
                            for r in i["responses"] if len(r) > 25]

    def reload_model(self):
        self.encyclopedia = Encyclopedia()  # pick up a newly built encyclopedia too
        old, self.neural = self.neural, None
        if hasattr(old, "close"):
            old.close()  # free the old model's memory first
        self.model_error = None
        import base_model
        base = base_model.active()
        if base:
            try:
                self.neural = base_model.load(base)
                return
            except Exception as e:  # noqa: BLE001
                self.model_error = f"Smart base model: {type(e).__name__}: {e}"
                print(f"[brain] Could not load the base model, using my own: {self.model_error}")
        if Path(self.model_path).exists():
            try:
                self.neural = NeuralModel(self.model_path)
            except Exception as e:  # noqa: BLE001
                self.model_error = f"{type(e).__name__}: {e}"
                print(f"[brain] Could not load the model: {self.model_error}")
        else:
            print(f"[brain] No trained model at {self.model_path} yet. "
                  "Using knowledge base only until it is trained.")

    def teach(self, question, answer):
        if not worth_remembering(question, answer):
            return
        self.taught.add(question, answer)
        self.speller.base.update(words_in(question + " " + answer))
        self.reload_knowledge()

    @property
    def strong(self):
        """True when a Genius model is on: it writes the answers (see smart.py)."""
        return bool(getattr(self.neural, "strong", False))

    def respond(self, message, history=(), learn=True, style="casual", agent=None, files=(),
                _handoff=False, context=None):
        if self.strong or (context or {}).get("model"):
            result = self.respond_strong(message, history, learn, style, agent, files, context or {})
            if result:
                return result
            # it hit a problem: fall back to the older way of answering
        return self._respond(message, history, learn, style, agent, files, _handoff)

    def respond_strong(self, message, history, learn, style, agent, files, context):
        """With a Genius model: exact tools first, then it reads what fits and writes the answer."""
        import smart
        model = context.get("model") or self.neural  # Ultron, when it's on
        m = MENTION_RE.match(message)
        if m and m.group(1).lower() in AGENT_NAMES:
            agent, message = AGENT_NAMES[m.group(1).lower()], message[m.end():].strip() or message
        if learn:
            self.speller.observe(message)

        def done(answer, source, who, **extra):
            self.last_reply = answer
            return {"corrected": None, "consulted": [], "answer": answer, "source": source, "agent": who,
                    "smart": True, **extra}

        if learn:
            if forgot := self.forget_command(message, history):
                return done(forgot, "memory", "memory")
            fact = STRICT_CORRECTION_RE.match(message.strip())
            if fact and not message.rstrip().endswith("?") and not re.match(r"not\b", fact.group(1), re.I):
                if learned := self.learn_from_chat(message, message, history):
                    return done(learned, "learned", "memory")
        if len(message) < 80 and SAVE_FILE_RE.search(message):
            answer, source, who, extra = self.code_to_file(history)
            if source != "fallback":
                return done(answer, source, who, **extra)

        # Things a calculator does better than any AI.
        words = len(message.split())
        if agent in (None, "english"):
            spell = SPELL_RE.search(message)
            if spell and words <= 8:
                word = spell.group(1).lower()
                right = self.speller.correct_word(word)
                if right != word or self.speller.known(word):
                    return done(f"It's spelled {right}: {'-'.join(right.upper())}.", "spelling", "english")
            if words <= 14 and (hit := letter_tools(message)):
                return done(hit, "letters", "english")
        if agent in (None, "tools", "math"):
            hit = quick_tools.run(message) if words <= 10 else None
            if hit and (hit[1] not in ("date", "time") or words <= 6) \
                    and (hit[1] != "random" or RANDOM_RE.search(message)):
                return done(hit[0], "tool", "tools")
            if ONLY_MATH_RE.match(message) and (answer := calculate(message)):
                return done(answer, "calculator", "math")

        # Hellos, thanks, and exactly what you taught it: instant.
        if agent in (None, "friend", "memory") and not files:
            for who, (score, intent) in self.knowledge.match_agents(message).items():
                small_talk = who == "friend" and words <= 4 and not history and score >= 0.95
                if intent and (small_talk or (who == "memory" and score >= 0.97)):
                    options = [r for r in intent["responses"] if r != self.last_reply]
                    return done(random.choice(options or intent["responses"]), "knowledge", who)

        try:
            subject = AGENT_BY_ID.get(agent) if agent and agent != "neural" else None
            out = smart.answer(self, model, message, history, style=style, files=files, subject=subject,
                               force_lookup=context.get("force", False) or agent == "research",
                               **{k: v for k, v in context.items() if k not in ("force", "model")})
        except Exception as e:  # noqa: BLE001
            print(f"[brain] The Smart model hit an error: {e}")
            if context.get("model"):  # you chose Ultron, so say what went wrong instead of quietly switching
                return done(f"⚠️ {e}\n\nOr turn Ultron off in ➕ to use Neural's normal brain.", "fallback", "neural")
            self.model_error = f"Smart model: {e}"
            return None
        if not out["answer"]:
            return None
        self.model_error = None
        return done(out["answer"], "neural", out["agent"], consulted=out["consulted"], sources=out["sources"],
                    thought=out["thought"], steps=out["steps"])

    def _respond(self, message, history=(), learn=True, style="casual", agent=None, files=(),
                 _handoff=False):
        """Neural, the main agent, handles a message:
        teach-back -> spelling -> math -> your files -> ask every subject agent
        -> its own neural network -> admit it doesn't know.

        Returns a dict: answer, source, agent (who answered), consulted
        (agents it asked, with how sure each was), corrected, and sometimes
        options (a question card) or file (something to download).
        learn=False answers without saving anything (used by tests)."""
        # "@history who was napoleon" sends the question straight to one agent.
        m = MENTION_RE.match(message)
        if m and m.group(1).lower() in AGENT_NAMES:
            agent, message = AGENT_NAMES[m.group(1).lower()], message[m.end():].strip() or message

        corrected, changes = self.speller.correct(message)
        if learn and not _handoff:
            self.speller.observe(message)
        out = {"corrected": corrected if changes else None, "consulted": []}

        def done(answer, source, who, **extra):
            if source != "knowledge":
                self.last_reply = answer
            return {**out, "answer": answer, "source": source, "agent": who, **extra}

        # "forget that" / "remove this memory": Neural controls its own memory.
        forgot = self.forget_command(message, history) if learn else None
        if forgot:
            return done(forgot, "memory", "memory")

        # Did they just answer a question I couldn't, or correct me?
        learned = self.learn_from_chat(message, corrected, history) if learn else None
        if learned:
            return done(learned, "learned", "memory")

        # "save that as a file"
        if SAVE_FILE_RE.search(corrected):
            answer, source, who, extra = self.code_to_file(history)
            return done(answer, source, who, **extra)

        # Pasted code: show it back with a ▶ Run button.
        pasted = USER_CODE_RE.search(message)
        if pasted and agent in (None, "tech"):
            lang = (pasted.group(1) or "").lower() or guess_ext(pasted.group(2)).lstrip(".")
            lang = {"py": "python", "js": "javascript", "txt": ""}.get(lang, lang)
            return done(f"Here's your code. Press ▶ Run to try it:\n```{lang}\n{pasted.group(2).strip()}\n```",
                        "code", "tech")

        spell = SPELL_RE.search(message) or SPELL_RE.search(corrected)
        if spell and agent in (None, "english"):
            raw = SPELL_RE.search(message)  # the word as typed, not auto-corrected
            word = (raw or spell).group(1).lower()
            right = self.speller.correct_word(word)
            if right != word or self.speller.known(word):
                return done(f"It's spelled {right}: {'-'.join(right.upper())}.", "spelling", "english")
            return done(f"I don't know the word \"{word}\" yet.", "spelling", "english")

        if agent in (None, "english"):
            answer = letter_tools(message)
            if answer:
                return done(answer, "letters", "english")

        if agent in (None, "tools", "math"):
            hit = quick_tools.run(message)
            if hit:
                return done(hit[0], "tool", "tools")

        if agent in (None, "math"):
            answer = calculate(message)
            if answer:
                return done(answer, "calculator", "math")

        # Files you attached to this chat.
        if files and agent in (None, "files"):
            if FILE_SUMMARY_RE.search(corrected):
                doc = files[-1]
                intro = " ".join(doc["chunks"][:2])
                return done(f"Here's how **{doc['name']}** starts ({doc['words']:,} words):\n\n"
                            f"{intro[:900]}", "file", "files")
            score, name, passage = search_files(files, corrected)
            if passage and (score >= 0.6 or (agent == "files" and score > 0)):
                return done(f"From **{name}**:\n\n{passage}", "file", "files",
                            consulted=[{"id": "files", "score": round(score, 2)}])

        # Ask every subject agent how well it can answer.
        scores = self.knowledge.match_agents(message, agent)
        if changes:
            for who, val in self.knowledge.match_agents(corrected, agent).items():
                if val[0] > scores.get(who, (0, None))[0]:
                    scores[who] = val
        ranked = sorted(scores.items(), key=lambda kv: kv[1][0], reverse=True)
        out["consulted"] = [{"id": who, "score": round(min(s, 1.0), 2)} for who, (s, _) in ranked[:3]]

        if ranked and ranked[0][1][0] >= MATCH_THRESHOLD:
            who, (score, intent) = ranked[0]
            if changes and learn and intent:
                plain = self.knowledge.match(message, agent)[0]
                if score > plain:
                    self.speller.learn_typos(changes)  # the fix led to a confident answer
            # Two agents both think they know: ask instead of guessing.
            if len(ranked) > 1 and agent is None:
                who2, (score2, intent2) = ranked[1]
                if score2 >= MATCH_THRESHOLD and score - score2 < 0.03 and score < 0.95 \
                        and intent2["tag"] != intent["tag"]:
                    a1, a2 = AGENT_BY_ID[who], AGENT_BY_ID[who2]
                    return done("I've got two ideas. Which one did you mean?", "question", "neural",
                                options=[{"label": f"{a1['emoji']} {intent['patterns'][0]}",
                                          "send": f"@{who} {intent['patterns'][0]}"},
                                         {"label": f"{a2['emoji']} {intent2['patterns'][0]}",
                                          "send": f"@{who2} {intent2['patterns'][0]}"},
                                         {"label": "Something else", "send": ""}])
            options = [r for r in intent["responses"] if r != self.last_reply]
            answer = random.choice(options or intent["responses"])
            self.last_reply = answer
            if style == "casual" and not intent["tag"].startswith("taught_"):
                answer = humanize(answer, kind_for(intent))
            return done(answer, "knowledge", who)

        # The offline encyclopedia (all of Simple English Wikipedia, if downloaded).
        if agent in (None, "wiki") and self.encyclopedia.available() and is_question(message) \
                and not is_personal(message):
            hit = self.encyclopedia.search(corrected)
            if hit:
                title, text = hit
                return done(f"{text} (From my offline encyclopedia: {title})", "encyclopedia", "wiki")

        if self.neural and agent in (None, "neural"):
            try:
                self.neural.focus = style == "focus"  # ADHD-friendly instructions for the base model
                guess = self.neural.generate(corrected, history)
            except Exception as e:  # noqa: BLE001
                print(f"[brain] The neural network hit an error: {e}")
                guess = ""
            g = _normalize(guess)
            # A reply that's only an opener ("Good question!") or a word or two
            # says nothing: a model early in training does this a lot.
            content = g
            for opener in OPENERS + FOLLOW_UPS["fact"]:
                content = content.replace(_normalize(opener), " ")
            too_thin = len(content.split()) < 4
            # The question didn't match that fact, so a pasted-in memorized
            # fact is almost certainly the wrong answer. Admit it instead.
            # A base model that says "I don't know" hands it on to the Researcher.
            unsure = bool(UNSURE_RE.search(guess or ""))
            if guess and not too_thin and not unsure and not any(f in g for f in self.known_facts) \
                    and not self.garbled_fact(g):
                return done(guess, "neural", "neural")

        if agent and agent not in ("neural",):
            # The agent you picked doesn't know: hand it to Neural, who asks
            # everyone else (and if no one knows, the app sends it to the Researcher).
            result = self._respond(message, history, learn=learn, style=style, agent=None,
                                   files=files, _handoff=True)
            result["route"] = [agent] + result.get("route", [result["agent"]])
            return result
        if self.neural is None:
            answer = ("I don't know that one yet, and my neural network is still being "
                      f"trained (check the Brain panel). If you know the answer, {TEACH_INVITE} it!")
        else:
            answer = f"Hmm, I don't know that one yet. If you know the answer, {TEACH_INVITE} it!"
        return done(answer, "fallback", "neural")

    def garbled_fact(self, text):
        """True if text looks like a known fact with pieces swapped, like
        "the capital of Scotland is Riyadh" (Scotland's and Saudi Arabia's
        facts mixed together). A small model does this a lot."""
        for opener in OPENERS:
            text = text.replace(_normalize(opener), " ")
        text = " ".join(text.split())
        if len(text) < 15:
            return False
        for fact in self.known_facts:
            sm = difflib.SequenceMatcher(None, text, fact)
            if sm.real_quick_ratio() >= 0.6 and sm.quick_ratio() >= 0.6 and sm.ratio() >= 0.6:
                return True
        return False

    def code_to_file(self, history):
        """Turn the last code block in the chat into a downloadable file."""
        for msg in reversed(list(history)):
            if msg["role"] == "Bot" and "```" in msg["message"]:
                m = CODE_RE.search(msg["message"])
                if m:
                    lang = (m.group(1) or "").lower()
                    name = "neural-code" + EXTENSIONS.get(lang, guess_ext(m.group(2)))
                    return ("Here you go! I saved that code as a file.", "file", "tech",
                            {"file": {"name": name, "content": m.group(2)}})
        return ("There's no code in this chat yet to save. Ask me for some code first, like "
                "\"how do I make a list in Python\".", "fallback", "tech", {})

    def learn_from_chat(self, message, corrected, history):
        """Two natural ways to teach Neural just by chatting:
        1. It said it didn't know, and you reply with the answer.
        2. You correct it: "actually, it's ..." / "no, ..."
        Returns a reply if it learned something, else None."""
        history = list(history)
        bot = next((m for m in reversed(history) if m["role"] == "Bot"), None)
        if not bot:
            return None
        idx = len(history) - 1 - history[::-1].index(bot)
        question = next((m["message"] for m in reversed(history[:idx]) if m["role"] == "User"), None)
        if not question:
            return None

        fact = None
        m = CORRECTION_RE.match(corrected.strip())
        if TEACH_INVITE in bot["message"] and is_statement(message):
            fact = m.group(1) if m else corrected
        else:
            # Only correct guesses (neural/fallback); built-in answers are checked
            # facts, and 👎 + teach still works for those.
            if m and len(corrected.split()) >= 2 and bot.get("source") in ("neural", "fallback"):
                fact = m.group(1)
        if not fact:
            return None

        # Save the spelling-fixed question so it matches however it's typed later.
        self.teach(self.speller.correct(question)[0], tidy(fact))
        return (f"Ooh, got it, thanks for teaching me! Next time someone asks "
                f"\"{question}\", I'll tell them that.")

    def stats(self):
        return {
            "topics": self.knowledge.topic_count,
            "taught_answers": len(self.taught.all()),
            "model_ready": self.neural is not None,
            "model": self.neural.info if self.neural else None,
            "model_error": self.model_error,
            "agents": public_list({**self.knowledge.agent_topics,
                                   "wiki": self.encyclopedia.count() if self.encyclopedia.available() else 0}),
            "encyclopedia_articles": self.encyclopedia.count() if self.encyclopedia.available() else 0,
            **self.speller.stats(),
            **self.chat_log.stats(),
        }
