"""⚡ Focus mode: ADHD-friendly answers.

Based on the rules in "i-have-adhd" by Ayoub Ghriss (MIT License,
https://github.com/ayghri/i-have-adhd):
lead with the answer, number steps, no tangents, no preamble or closers,
one idea per line, plain matter-of-fact wording.

focus(text) reshapes any answer; SYSTEM is the instruction for the smart base model.
"""

import re

SYSTEM = ("You are Neural. The reader has ADHD. Rules: 1) The first line is the answer or the next action, "
          "never an intro. 2) If there are steps, write a numbered list, one action per step. 3) No 'great question', "
          "no 'I hope this helps', no recap. 4) Keep lists to 5 items or fewer. 5) Give time estimates in minutes or "
          "hours, not 'a bit'. 6) If there's something to do next, end with one line starting 'Next:'. "
          "7) If you don't know, say \"I don't know\". Keep it short.")

OPENER_RE = re.compile(
    r"^\s*(?:(?:great|good|nice|excellent|awesome|fun|interesting|cool) question[!.]*|sure(?: thing)?[!.,]*|"
    r"ok(?:ay)?[!.,]+|of course[!.,]*|absolutely[!.,]*|ooh+[!.,]*|oh+[!.,]+|hmm+[!.,]*|well[!.,]+|so[,!]+|"
    r"alright[!.,]*|happy to help[!.,]*|let me (?:think|explain|help|see)[^.!?\n]*[.!:]|"
    r"i'?d be happy to[^.!?\n]*[.!:]|here'?s (?:the thing|what i (?:know|found))[:.!]?)\s*", re.I)
CLOSER_RE = re.compile(
    r"\s*(?:i )?hope (?:this|that) helps[!.]*|\s*let me know if[^.!?\n]*[.!?]|\s*feel free to[^.!?\n]*[.!?]|"
    r"\s*happy to (?:help|clarify)[^.!?\n]*[.!?]|\s*(?:want|wanna|would you like) (?:to know|me to tell you|more)[^.!?\n]*\?|"
    r"\s*anything else\?|\s*cool,? right\?|\s*pretty (?:neat|cool),? (?:right|huh)\?|\s*isn'?t that (?:cool|neat)\?|"
    r"\s*(?:does that|that) make sense\?", re.I)
STEP_START = re.compile(r"^(?:first(?:ly)?|to start|start by|begin by|second(?:ly)?|third(?:ly)?|then|next|after "
                        r"(?:that|this)|afterwards|finally|lastly|last)\b[,:]?\s*", re.I)
HEDGES = re.compile(r"\b(?:basically|actually|essentially|kind of|sort of|pretty much|just) ", re.I)
SENT_SPLIT = re.compile(r"(?<! [A-Z]\.)(?<=[.!?])\s+(?=[A-Z0-9\"'(])")
MAX_ITEMS = 5


def _sentences(text):
    return [s.strip() for s in SENT_SPLIT.split(text.strip()) if s.strip()]


def _shape_prose(par):
    """One paragraph: strip filler, turn first/then/finally into numbered steps,
    and split a long paragraph into the answer + a short list."""
    par = OPENER_RE.sub("", par, count=1)
    par = OPENER_RE.sub("", par, count=1)  # "Ooh, great question!"
    par = CLOSER_RE.sub("", par).strip()
    par = HEDGES.sub("", par)
    if not par:
        return ""
    par = par[0].upper() + par[1:]
    sents = _sentences(par)
    steps = [i for i, s in enumerate(sents) if STEP_START.match(s)]
    if len(steps) >= 2:
        lead = sents[:steps[0]]
        items = []
        for s in sents[steps[0]:]:
            if STEP_START.match(s) or not items:
                items.append(STEP_START.sub("", s).strip())
            else:
                items[-1] += " " + s
        items = [i[0].upper() + i[1:] for i in items if i]
        body = "\n".join(f"{n}. {i}" for n, i in enumerate(items, 1))
        return (" ".join(lead) + "\n" + body).strip()
    if len(sents) >= 4:
        lead, rest = sents[0], sents[1:]
        return lead + "\n" + "\n".join(f"- {s}" for s in rest)
    return " ".join(sents)


def focus(text):
    """Reshape an answer to be ADHD-friendly. Code blocks are left alone."""
    if not text or not text.strip():
        return text
    parts = re.split(r"(```.*?```)", text, flags=re.S)
    out = []
    for part in parts:
        if part.startswith("```"):
            out.append(part)
            continue
        paras = re.split(r"\n\s*\n", part)
        shaped = []
        for par in paras:
            lines = par.strip().splitlines()
            if lines and all(re.match(r"^\s*([-*•]|\d+[.)])\s", ln) for ln in lines if ln.strip()) \
                    or (len(lines) > 1 and re.match(r"^\s*([-*•]|\d+[.)])\s", lines[-1])):
                # Already a list: strip a filler first line, cap how many show.
                if lines and not re.match(r"^\s*([-*•]|\d+[.)])\s", lines[0]):
                    lines[0] = OPENER_RE.sub("", lines[0]).strip() or lines[0]
                items = [ln for ln in lines if re.match(r"^\s*([-*•]|\d+[.)])\s", ln)]
                head = [ln for ln in lines if ln not in items]
                shaped.append("\n".join(head + items))
            else:
                s = _shape_prose(par)
                if s:
                    shaped.append(s)
        out.append("\n\n".join(shaped))
    result = "\n\n".join(p.strip() for p in out if p.strip())
    return result or text
