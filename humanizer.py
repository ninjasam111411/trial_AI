"""✍️ Humanizer: rewrites text so it sounds like YOU, and keeps going until it does.

It learns your style from the messages you've sent Neural (and any writing samples you
give it): how long your sentences are, whether you start with capitals, use periods,
contractions, slang like "idk" or "gonna", exclamation marks and emoji. Then it:

1. Removes "AI-sounding" writing (delve, furthermore, it's important to note, em dashes...).
2. Rewrites round after round, scoring each version on how much it sounds like you
   (0-100%), and keeps the best one. It stops at 90%+ or when it can't get closer.
   If the Smart model is on, it also tries its own rewrites using your messages as examples.
3. Never adds typos. Your spelling mistakes aren't part of your style.

    "humanize this: <text>"   "make this sound like me: <text>"   or pick the Humanizer agent.
"""

import re
import statistics

TRIGGER_RE = re.compile(r"^(?:please |can you |could you )?(?:humani[sz]e|rewrite|redo|make)\b.{0,40}?"
                        r"(?:like me|sound like me|in my (?:voice|style|words)|sound more human|human|this)?\s*[:\-]\s*(?P<text>.+)$",
                        re.I | re.S)
SAMPLE_RE = re.compile(r"^(?:here'?s|this is) (?:a sample of )?(?:how i write|my writing)(?: style)?\s*[:\-]\s*(?P<text>.+)$",
                       re.I | re.S)
NO_APOS = ["dont", "doesnt", "didnt", "isnt", "arent", "wasnt", "werent", "cant", "wont", "wouldnt", "shouldnt",
           "couldnt", "havent", "hasnt", "im", "ive", "youre", "theyre", "thats", "whats", "theres", "lets", "ill", "id"]
AI_PHRASES = [
    (r"^(?:certainly|absolutely|of course|sure|great question|good question)[!,.]*\s*", ""),
    (r"\b(it'?s|it is) (important|worth|crucial|essential) to (note|remember|mention) that\s*", ""),
    (r"\b(in conclusion|to summarize|in summary|overall),?\s*", ""), (r"\bfurthermore,?\s*", "also, "),
    (r"\bmoreover,?\s*", "also, "), (r"\badditionally,?\s*", "also, "), (r"\bhowever,\s*", "but "),
    (r"\btherefore,?\s*", "so "), (r"\bthus,?\s*", "so "), (r"\bconsequently,?\s*", "so "),
    (r"\butili[sz]e\b", "use"), (r"\bleverage\b", "use"), (r"\bdelve into\b", "get into"), (r"\bdelve\b", "dig"),
    (r"\bin order to\b", "to"), (r"\ba (?:wide )?(?:variety|range|plethora|myriad) of\b", "lots of"),
    (r"\bnumerous\b", "lots of"), (r"\bcommence\b", "start"), (r"\bendeavou?r\b", "try"),
    (r"\bfacilitate\b", "help"), (r"\bsubsequently\b", "then"), (r"\bprior to\b", "before"),
    (r"\bapproximately\b", "about"), (r"\bindividuals\b", "people"), (r"\bpurchase\b", "buy"),
    (r"\bassist\b", "help"), (r"\bnevertheless\b", "still"), (r"\bin today'?s (?:fast-paced )?world,?\s*", ""),
    (r"\b(?:a )?testament to\b", "proof of"), (r"\b(?:plays?|played|playing) a (?:crucial|vital|key|pivotal|significant) role in\b", "was a big part of"),
    (r"\ba (?:pivotal|crucial|significant|defining) moment\b", "a huge moment"),
    (r"\bnavigat(e|ing) the (?:complexities|landscape) of\b", r"deal\1 with"), (r"\btapestry\b", "mix"),
    (r"\bseamless(ly)?\b", "smooth\\1"), (r"\brobust\b", "strong"), (r"\bcomprehensive\b", "full"),
    (r"\s*[—–]\s*", ", "), (r";\s*", ". "),
]
CONTRACTIONS = [("do not", "don't"), ("does not", "doesn't"), ("did not", "didn't"), ("is not", "isn't"),
                ("are not", "aren't"), ("was not", "wasn't"), ("were not", "weren't"), ("cannot", "can't"),
                ("can not", "can't"), ("will not", "won't"), ("would not", "wouldn't"), ("should not", "shouldn't"),
                ("could not", "couldn't"), ("have not", "haven't"), ("has not", "hasn't"), ("I am", "I'm"),
                ("I will", "I'll"), ("I would", "I'd"), ("you are", "you're"), ("they are", "they're"),
                ("we are", "we're"), ("it is", "it's"), ("that is", "that's"), ("there is", "there's"),
                ("what is", "what's"), ("let us", "let's"), ("you will", "you'll"), ("we will", "we'll")]
# Shortcuts people use, and the long form they replace (only used if YOU use them).
SLANG = {"idk": r"\bI don'?t know\b", "gonna": r"\bgoing to\b", "wanna": r"\bwant to\b", "gotta": r"\bgot to\b|\bhave to\b",
         "bc": r"\bbecause\b", "cuz": r"\bbecause\b", "rn": r"\bright now\b", "tbh": r"\bto be honest\b",
         "u": r"\byou\b", "ur": r"\byour\b", "r": r"\bare\b", "pls": r"\bplease\b", "thx": r"\bthanks\b",
         "ok": r"\bokay\b", "kinda": r"\bkind of\b", "sorta": r"\bsort of\b", "lots": r"\ba lot of\b",
         "btw": r"\bby the way\b", "imo": r"\bin my opinion\b"}
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF☀-➿]")
SENT_SPLIT = re.compile(r"(?<!\bMr\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSt\.)(?<!\bMrs\.)(?<=[.!?])\s+")


def _sentences(text):
    return [s for s in SENT_SPLIT.split(text.strip()) if s.strip()]


def _words(text):
    return re.findall(r"[A-Za-z']+", text)


# ---- your style ------------------------------------------------------------
def profile(samples):
    """A style profile from your own messages."""
    samples = [s.strip() for s in samples if s and len(s.strip()) > 2 and not s.strip().startswith(("```", "http"))]
    text = "\n".join(samples)
    words = _words(text)
    nw = max(1, len(words))
    lens = [len(_words(s)) for s in samples for s in _sentences(s) if _words(s)] or [12]
    starts = [s.strip()[0] for s in samples if s.strip() and s.strip()[0].isalpha()]
    slang = {k: len(re.findall(rf"\b{re.escape(k)}\b", text, re.I)) / nw * 1000 for k in SLANG}
    contr = len(re.findall(r"\b\w+'(t|m|re|ve|ll|d|s)\b", text, re.I))
    no_apos = sum(len(re.findall(rf"\b{w}\b", text, re.I)) for w in NO_APOS if w not in ("ill", "id", "lets"))
    contr += no_apos
    longf = sum(len(re.findall(rf"\b{a}\b", text, re.I)) for a, _ in CONTRACTIONS)
    return {
        "n": len(samples),
        "sent_len": statistics.median(lens),
        "lower_start": (sum(c.islower() for c in starts) / len(starts)) if starts else 0.0,
        "end_period": (sum(s.rstrip().endswith(".") for s in samples) / len(samples)) if samples else 0.5,
        "exclaim": text.count("!") / max(1, len(samples)),
        "question": text.count("?") / max(1, len(samples)),
        "emoji": len(EMOJI_RE.findall(text)) / max(1, len(samples)),
        "lower_i": (len(re.findall(r"\bi\b", text)) / max(1, len(re.findall(r"\b[iI]\b", text)))),
        "contractions": contr / max(1, contr + longf),
        "no_apostrophe": no_apos / max(1, contr) > 0.5,  # writes "dont", "im" instead of "don't", "I'm"
        "comma": text.count(",") / nw * 100,
        "slang": {k: v for k, v in slang.items() if v >= 1.5},  # used at least ~1.5 times per 1000 words
        "examples": sorted(samples, key=len, reverse=True)[:6],
    }


DEFAULT = {"no_apostrophe": False, "n": 0, "sent_len": 11, "lower_start": 0.2, "end_period": 0.4, "exclaim": 0.15, "question": 0.2, "emoji": 0.05,
           "lower_i": 0.1, "contractions": 0.9, "comma": 5, "slang": {}, "examples": []}


def features(text):
    p = profile([text]) if text.strip() else DEFAULT
    sents = _sentences(text)
    p["lower_start"] = (sum(s[0].islower() for s in sents if s[0].isalpha()) / max(1, len(sents)))
    p["end_period"] = (sum(s.rstrip().endswith(".") for s in sents) / max(1, len(sents)))
    p["exclaim"] = text.count("!") / max(1, len(sents))
    p["emoji"] = len(EMOJI_RE.findall(text)) / max(1, len(sents))
    p["ai"] = sum(len(re.findall(pat, text, re.I)) for pat, _ in AI_PHRASES[:-2]) + text.count("—") + text.count(";")
    return p


def score(text, prof):
    """How much text sounds like you, 0-100."""
    f = features(text)
    pen = 0.0
    pen += min(25, abs(f["sent_len"] - prof["sent_len"]) * 1.6)
    pen += abs(f["lower_start"] - prof["lower_start"]) * 14
    pen += abs(f["end_period"] - prof["end_period"]) * 10
    pen += min(8, abs(f["exclaim"] - prof["exclaim"]) * 8)
    pen += min(6, abs(f["emoji"] - prof["emoji"]) * 10)
    pen += abs(f["contractions"] - prof["contractions"]) * 10
    pen += min(6, abs(f["comma"] - prof["comma"]) * 0.4)
    pen += min(20, f["ai"] * 5)
    if prof.get("no_apostrophe"):
        pen += min(8, len(re.findall(r"\b(?:don|doesn|didn|isn|aren|wasn|can|won|wouldn|i)'(?:t|m)\b", text, re.I)) * 2)
    missing = [k for k in prof["slang"] if re.search(SLANG[k], text, re.I)]  # long forms you'd normally shorten
    pen += min(12, len(missing) * 4)
    return max(0, round(100 - pen))


# ---- rewriting moves ---------------------------------------------------------
def _cap_first(s, lower):
    if not s:
        return s
    return (s[0].lower() if lower else s[0].upper()) + s[1:]


def de_ai(t, prof):
    for pat, rep in AI_PHRASES:
        t = re.sub(pat, rep, t, flags=re.I)
    t = re.sub(r"\s+,", ",", t)
    t = re.sub(r",\s*,", ",", t)
    return re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)


def contract(t, prof):
    if prof["contractions"] < 0.4:
        return t
    for a, b in CONTRACTIONS:
        t = re.sub(rf"\b{a}\b", lambda m, b=b: b if m.group(0)[0].islower() or a[0] == "I" else b[0].upper() + b[1:], t,
                   flags=re.I)
    return t


def apostrophes(t, prof):
    """You write "dont" and "im": drop the apostrophe in those words (not in names like Lincoln's)."""
    if not prof.get("no_apostrophe"):
        return t
    for w in NO_APOS:
        if w in ("ill", "id", "lets"):
            continue
        apos = w[:-1] + "'" + w[-1] if w.endswith("t") else {"im": "i'm", "ive": "i've", "youre": "you're",
               "theyre": "they're", "thats": "that's", "whats": "what's", "theres": "there's"}.get(w)
        if apos:
            t = re.sub(rf"\b{re.escape(apos)}\b", lambda m, w=w: w if m.group(0)[0].islower() else w.capitalize(), t, flags=re.I)
    return t


def slangify(t, prof):
    used = set()
    for k in sorted(prof["slang"], key=lambda k: -prof["slang"][k]):
        if k in ("cuz",) and "bc" in used:
            continue
        new = re.sub(SLANG[k], k, t, flags=re.I)
        if new != t:
            used.add(k)
            t = new
    return t


def sentence_shape(t, prof):
    """Split long sentences at "and/but/so" or commas toward your usual length."""
    out = []
    for s in _sentences(t):
        words = s.split()
        if len(words) > prof["sent_len"] * 1.8:
            parts = re.split(r",\s+(?=(?:and|but|so|which|because)\b)|\s+(?=(?:but|so)\s)", s, maxsplit=1)
            if len(parts) == 2 and len(parts[0].split()) >= 4:
                a = parts[0].rstrip(",") + "."
                b = re.sub(r"^(and|which)\s+", "", parts[1])
                out += [a, b[0].upper() + b[1:]]
                continue
        out.append(s)
    return " ".join(out)


def casing(t, prof):
    lower = prof["lower_start"] > 0.6
    sents = _sentences(t)
    sents = [_cap_first(s, lower) for s in sents]
    t = " ".join(sents)
    if prof["lower_i"] > 0.6:
        t = re.sub(r"\bI\b", "i", t)
        t = re.sub(r"\bI'", "i'", t)
        t = re.sub(r"\bI(m|ve|ll|d)\b", r"i\1", t)
    return t


def endings(t, prof):
    if prof["end_period"] < 0.3:  # you usually don't end with a period
        t = re.sub(r"\.(\s*)$", r"\1", t.rstrip())
        if prof["end_period"] < 0.15:
            t = re.sub(r"\.\s+(?=[a-zA-Z])", lambda m: "\n" if False else ". ", t)
    if prof["exclaim"] > 0.6 and "!" not in t:
        t = re.sub(r"\.(\s*)$", r"!\1", t.rstrip()) if t.rstrip().endswith(".") else t + "!"
    elif prof["exclaim"] < 0.05:
        t = re.sub(r"!+", ".", t)
    return t


MOVES = [de_ai, contract, slangify, apostrophes, sentence_shape, casing, endings]


def llm_rewrite(text, prof, gen):
    """Ask the Smart model for a rewrite in your voice, using your messages as examples."""
    examples = "\n".join(f"- {e[:200]}" for e in prof["examples"][:5]) or "- (no examples yet)"
    msgs = [{"role": "system", "content": "You rewrite text so it sounds exactly like this person. Match their sentence "
             "length, casing, punctuation, slang and tone. Keep every fact and the meaning the same. Don't add new "
             "information. Don't add typos. Reply with only the rewritten text.\n\nHow this person writes:\n" + examples},
            {"role": "user", "content": text}]
    try:
        out = gen(msgs, temperature=0.7, max_tokens=min(900, len(text.split()) * 3 + 60))
    except Exception:  # noqa: BLE001
        return None
    out = (out or "").strip().strip('"')
    return out if 0.4 < len(out) / max(1, len(text)) < 2.2 else None


def humanize(text, prof, gen=None, target=90, max_rounds=8):
    """Keep rewriting until it scores target+ (or stops improving). Returns (best, steps)."""
    best, best_score = text, score(text, prof)
    steps = [("Your text", best_score)]
    for rnd in range(1, max_rounds + 1):
        if best_score >= target:
            break
        candidates = []
        t = best
        for move in MOVES:  # each move, one at a time, keeping whichever helps
            cand = move(t, prof)
            if cand != t and score(cand, prof) >= score(t, prof):
                t = cand
        candidates.append(t)
        if gen is not None and rnd <= 3:
            r = llm_rewrite(best, prof, gen)
            if r:
                for move in MOVES:
                    r = move(r, prof)
                candidates.append(r)
        cand = max(candidates, key=lambda c: score(c, prof))
        s = score(cand, prof)
        if s <= best_score:
            break
        best, best_score = cand, s
        steps.append((f"Round {rnd}", s))
    return best.strip(), steps


# ---- 👔 formal you vs 💬 chat you ------------------------------------------------
FORMAL_DEFAULT = {"no_apostrophe": False, "n": 0, "sent_len": 15, "lower_start": 0.0, "end_period": 1.0, "exclaim": 0.05,
                  "question": 0.1, "emoji": 0.0, "lower_i": 0.0, "contractions": 0.5, "comma": 6, "slang": {}, "examples": []}
SAMPLE_REG_RE = re.compile(r"^(?:here'?s|this is) (?:a sample of )?(?:how i write|my writing)\s*(?P<reg>formally|formal|casually|casual|"
                           r"when (?:i'?m )?(?:texting|chatting))?\s*[:\-]\s*(?P<text>.+)$", re.I | re.S)
FORCE_RE = re.compile(r"^(?:please )?humani[sz]e (?P<reg>formal(?:ly)?|casual(?:ly)?|chat)\s*[:\-]\s*(?P<text>.+)$", re.I | re.S)
# Teaching it: "emails to my teacher are formal", "anything for school is formal", "texts to friends are casual"
RULE_RE = re.compile(r"^(?:remember(?: that)?|from now on,?|fyi,?)?\s*(?:when (?:it'?s|i write|i'?m writing) |anything (?:for|to) |"
                     r"stuff (?:for|to) |things (?:for|to) |if it'?s )?(?P<what>[\w' ,.-]{3,60}?)\s+(?:is|are|should be|=|means)\s+"
                     r"(?:always |usually )?(?P<reg>formal|casual|chat ?speak|informal)\b", re.I)
CORRECT_RE = re.compile(r"^(?:no,? )?(?:that|this|it)? ?(?:should (?:be|sound)|needs to be|make it|was supposed to be|"
                        r"is|'s|do it|redo it|try it)? ?(?:more )?(?P<reg>formal|casual|chattier|informal|professional)"
                        r"(?: instead| please| is right| was right)?[.!]*$", re.I)
CONFIRM_RE = re.compile(r"^(?P<reg>formal|casual) is right[.!]*$", re.I)
FORMAL_CUES = re.compile(r"\b(dear|sincerely|regards|best wishes|to whom|i am writing|hi (?:mr|mrs|ms|dr|professor)\.?|"
                         r"(?:mr|mrs|ms|dr)\. [A-Z]|professor|teacher|principal|boss|manager|coworkers?|colleagues?|client|"
                         r"customer|interview|application|cover letter|resume|essay|report|thesis|paper|assignment|"
                         r"email|e-mail|letter|proposal|meeting|deadline|follow(?:ing)? up|please let me know|attached|"
                         r"thank you for (?:your|the)|i would like to|appreciate)\b", re.I)
CASUAL_CUES = re.compile(r"\b(lol|lmao|omg|bro|dude|bestie|haha+|hehe|text(?:ing)?|dm|group ?chat|snap(?:chat)?|caption|"
                         r"friends?|bff|mom|dad|sis|bro|gonna|wanna|idk|tbh|rn|u|ur|pls|ngl|fr)\b|[\U0001F300-\U0001FAFF]", re.I)
STOP = set("a an the to of in on for with and or is are was be it this that my me you your i do can my our when if "
           "its it's stuff things anything something always usually humanize rewrite make sound like going will would "
           "just really very right now today tonight tomorrow get got have has had not but so because about from "
           "there here they them what want need know think one all some more also then than out up".split())


def looks_formal(msg):
    """One of your own messages that's written formally (capitals, full stops, no slang)."""
    m = msg.strip()
    return (len(m.split()) >= 8 and m[:1].isupper() and m.rstrip().endswith((".", "?"))
            and not CASUAL_CUES.search(m) and m.count(".") >= 1)


def profiles(messages, samples):
    """-> {"casual": profile, "formal": profile} from your messages + samples you gave."""
    casual = [m for m in messages if not looks_formal(m)] + samples.get("casual", [])
    formal = [m for m in messages if looks_formal(m)] + samples.get("formal", [])
    out = {"casual": profile(casual) if len(casual) >= 5 else dict(DEFAULT)}
    out["formal"] = dict(FORMAL_DEFAULT)
    if len(formal) >= 2:  # your formal writing, but always capitals, full stops and no slang
        f = profile(formal)
        out["formal"].update(sent_len=f["sent_len"], contractions=f["contractions"], comma=f["comma"],
                             exclaim=min(f["exclaim"], .2), examples=f["examples"])
    out["formal"]["n"], out["casual"]["n"] = len(formal), len(casual)
    return out


def _stem(w):
    return re.sub(r"(ies|es|s)$", "", w) if len(w) > 4 else w


def _keywords(text):
    return [_stem(w) for w in re.findall(r"[a-z']{3,}", text.lower()) if w not in STOP][:8]


def learn_rule(store, what, reg):
    reg = "formal" if reg.lower().startswith("formal") else "casual"
    words = _keywords(what)
    if words:
        store.setdefault("rules", []).append({"words": words, "register": reg, "said": what.strip()[:80]})
        store["rules"] = store["rules"][-60:]
    return reg, words


def learn_words(store, text, reg, amount=1):
    w = store.setdefault("weights", {})
    for k in set(_keywords(text)):
        w.setdefault(k, {"formal": 0, "casual": 0})[reg] += amount


def pick_register(text, context, store):
    """-> (register, reason). context = what you said around the text ("email to my teacher")."""
    both = f"{context} {text}"
    have = {_stem(w) for w in re.findall(r"[a-z']{3,}", both.lower())}
    for rule in reversed(store.get("rules", [])):  # what you taught it wins
        if all(_stem(w) in have for w in rule["words"][:3]):
            return rule["register"], f"you said {rule['said']} is {rule['register']}"
    score = 0.0
    for k in set(_stem(w) for w in re.findall(r"[a-z']{3,}", both.lower()) if w not in STOP):
        wt = store.get("weights", {}).get(k)
        if wt:
            score += (wt["formal"] - wt["casual"]) * 0.8
    f, c = len(FORMAL_CUES.findall(both)), len(CASUAL_CUES.findall(both))
    score += f * 1.2 - c * 1.2
    if score > 0.5:
        cue = FORMAL_CUES.search(both)
        return "formal", (f'it has "{cue.group(0)}"' if cue else "it looks like formal writing")
    if score < -0.5:
        cue = CASUAL_CUES.search(both)
        return "casual", (f'it has "{cue.group(0)}"' if cue else "it looks casual")
    # No clues: go by the text itself.
    return ("formal", "it's written formally") if looks_formal(text) and len(_sentences(text)) >= 2 else \
        ("casual", "it reads like a chat message")
