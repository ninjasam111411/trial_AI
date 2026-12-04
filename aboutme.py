"""💡 About you: Neural remembers things you tell it about yourself.

    "my name is Eleanor" / "call me El"         -> remembers your name (and greets you with it)
    "my favorite color is teal"                  -> "what's my favorite color?"
    "i love soccer" / "i hate mushrooms"         -> things you like / don't like
    "my birthday is march 3"                     -> "when is my birthday?" (+ a countdown)
    "my dog's name is Biscuit"                   -> "what's my dog's name?"
    "i live in waxhaw" / "i play the guitar"     -> "what do you know about me?"
    "forget my birthday"                         -> forgets it

Kept per browser in saved/aboutme/<id>.json, only on this computer.
"""

import datetime as dt
import json
import re
import threading

from config import SAVE_DIR

DIR = SAVE_DIR / "aboutme"
_lock = threading.Lock()

NAME_RE = re.compile(r"^(?:hi,? |hey,? )?(?:my name is|my name's|call me|you can call me|i go by)\s+(?P<v>[A-Za-z][\w'-]{0,20}(?: [A-Z][\w'-]{0,20})?)[.!]*$", re.I)
FAV_RE = re.compile(r"^my fav(?:ou?rite)? (?P<k>[a-z ]{2,30}?) (?:is|are) (?P<v>.{1,60}?)[.!]*$", re.I)
PET_RE = re.compile(r"^(?:my (?P<k1>dog|cat|pet|fish|hamster|bird|horse|rabbit|bunny)(?:'s| s)? name is (?P<v1>\w[\w ]{0,20})|"
                    r"i have an? (?P<k2>dog|cat|pet|fish|hamster|bird|horse|rabbit|bunny) (?:named|called) (?P<v2>\w[\w ]{0,20}))[.!]*$", re.I)
BDAY_RE = re.compile(r"^my birthday is (?:on )?(?P<v>(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.? \d{1,2}"
                     r"(?:st|nd|rd|th)?|\d{1,2}/\d{1,2})[.!]*$", re.I)
LIKE_RE = re.compile(r"^i (?:really )?(?P<how>love|like|enjoy|hate|don'?t like|can'?t stand|dislike) (?P<v>[\w' -]{2,40}?)[.!]*$", re.I)
WHERE_RE = re.compile(r"^i live in (?P<v>[\w' ,.-]{2,40}?)[.!]*$", re.I)
PLAY_RE = re.compile(r"^i play (?P<v>(?:the )?[\w' -]{2,30}?)[.!]*$", re.I)
OTHER_RE = re.compile(r"^my (?P<k>teacher|best friend|bff|mom|dad|sister|brother|school|team|coach)(?:'s name)? is (?P<v>[\w' .-]{2,30}?)[.!]*$", re.I)

ASK_NAME = re.compile(r"\b(what'?s|what is|do you know|say) my name\b|\bwho am i\b", re.I)
ASK_ALL = re.compile(r"\bwhat (do you know|have you learned|do you remember) about me\b|\btell me about myself\b", re.I)
ASK_FAV = re.compile(r"\bwhat'?s my fav(?:ou?rite)? (?P<k>[a-z ]{2,30}?)\??$", re.I)
ASK_PET = re.compile(r"\bwhat'?s my (?P<k>dog|cat|pet|fish|hamster|bird|horse|rabbit|bunny)(?:'s| s)? name\b", re.I)
ASK_BDAY = re.compile(r"\b(when'?s|when is|what'?s) my birthday\b|\bhow (long|many days) (until|till) my birthday\b", re.I)
ASK_OTHER = re.compile(r"\b(?:who|what)'?s? (?:is )?my (?P<k>teacher|best friend|bff|mom|dad|sister|brother|school|team|coach)\b", re.I)
FORGET_RE = re.compile(r"^forget (?:my |about my )?(?P<k>name|birthday|favou?rite [a-z ]+|dog|cat|pet|\w+'s name|teacher|"
                       r"best friend|school|team|coach|where i live|everything about me)[.!]*$", re.I)
NOT_NAMES = {"tired", "bored", "back", "here", "sad", "happy", "fine", "good", "ok", "okay", "sorry", "done"}


def _path(uid):
    return DIR / f"{re.sub(r'[^a-f0-9]', '', uid or 'anon')[:32] or 'anon'}.json"


def load(uid):
    try:
        return json.loads(_path(uid).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"facts": {}, "likes": [], "dislikes": []}


def save(uid, data):
    with _lock:
        DIR.mkdir(parents=True, exist_ok=True)
        _path(uid).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def name(uid):
    return load(uid)["facts"].get("name")


def _nice(v):
    return v.strip().rstrip(".!")


def respond(uid, message):
    """(answer) for things about you, or None."""
    m = message.strip()
    d = load(uid)
    f = d["facts"]

    def keep(key, value, reply):
        f[key] = _nice(value)
        save(uid, d)
        return reply

    if (x := NAME_RE.match(m)) and x.group("v").lower() not in NOT_NAMES:
        n = _nice(x.group("v"))
        n = n[0].upper() + n[1:]
        if f.get("name"):
            return keep("name", n, f"Okay, I'll call you {n} from now on 👋")
        return keep("name", n, f"Nice to meet you, {n}! 👋 I'll remember that.")
    if x := FAV_RE.match(m):
        k = x.group("k").strip().lower()
        return keep(f"favorite {k}", x.group("v"), f"Got it, your favorite {k} is {_nice(x.group('v'))}. I'll remember 💡")
    if x := PET_RE.match(m):
        k = (x.group("k1") or x.group("k2")).lower()
        v = _nice(x.group("v1") or x.group("v2")).title()
        return keep(f"{k}'s name", v, f"Aww, {v}! I'll remember your {k}'s name 🐾")
    if x := BDAY_RE.match(m):
        return keep("birthday", x.group("v"), f"Got it, your birthday is {_nice(x.group('v'))} 🎂 I'll remember.")
    if x := WHERE_RE.match(m):
        return keep("lives in", x.group("v"), f"Got it, you live in {_nice(x.group('v'))} 🏡")
    if x := PLAY_RE.match(m):
        return keep("plays", x.group("v"), f"Cool, you play {_nice(x.group('v'))}! I'll remember 🎵" )
    if x := OTHER_RE.match(m):
        k = x.group("k").lower()
        return keep(k, x.group("v"), f"Got it, your {k} is {_nice(x.group('v'))}. I'll remember 💡")
    if x := LIKE_RE.match(m):
        v = _nice(x.group("v")).lower()
        if len(v.split()) <= 5:
            neg = x.group("how").lower() in ("hate", "don't like", "dont like", "can't stand", "cant stand", "dislike")
            lst, other = (d["dislikes"], d["likes"]) if neg else (d["likes"], d["dislikes"])
            if v in other:
                other.remove(v)
            if v not in lst:
                lst.append(v)
            save(uid, d)
            return f"Noted, you {'don’t like' if neg else 'like'} {v} {'🙅' if neg else '💜'}"

    # Questions about you
    if ASK_NAME.search(m):
        return f"You're {f['name']}! 😊" if f.get("name") else "You haven't told me your name yet. What should I call you?"
    if x := ASK_FAV.search(m):
        k = f"favorite {x.group('k').strip().lower()}"
        return f"Your {k} is {f[k]}." if k in f else f"You haven't told me your {k} yet."
    if x := ASK_PET.search(m):
        k = f"{x.group('k').lower()}'s name"
        return f"Your {k.replace(chr(39) + 's name', '')}'s name is {f[k]} 🐾" if k in f else "You haven't told me yet!"
    if ASK_BDAY.search(m):
        if "birthday" not in f:
            return "You haven't told me your birthday yet. When is it?"
        days = _days_until(f["birthday"])
        extra = "" if days is None else (" That's today, happy birthday! 🎉" if days == 0 else f" That's in {days} days 🎂")
        return f"Your birthday is {f['birthday']}.{extra}"
    if x := ASK_OTHER.search(m):
        k = x.group("k").lower()
        return f"Your {k} is {f[k]}." if k in f else None
    if ASK_ALL.search(m):
        return summary(d) or "I don't know much about you yet! Tell me things like your name, what you like, or your birthday."
    if x := FORGET_RE.match(m):
        k = x.group("k").lower()
        if k == "everything about me":
            save(uid, {"facts": {}, "likes": [], "dislikes": []})
            return "Done, I forgot everything about you."
        key = {"where i live": "lives in", "dog": "dog's name", "cat": "cat's name", "pet": "pet's name"}.get(k, k)
        key = key.replace("favourite", "favorite")
        if key in f:
            del f[key]
            save(uid, d)
            return f"Done, I forgot your {k}."
    return None


def summary(d):
    f = d["facts"]
    lines = [f"- **{k[0].upper() + k[1:]}:** {v}" for k, v in f.items()]
    if d["likes"]:
        lines.append(f"- **Likes:** {', '.join(d['likes'][:12])}")
    if d["dislikes"]:
        lines.append(f"- **Doesn't like:** {', '.join(d['dislikes'][:12])}")
    return ("Here's what I know about you 💡\n" + "\n".join(lines)) if lines else ""


def _days_until(text):
    import study
    try:
        d = study._resolve(text, dt.datetime.now())
    except Exception:  # noqa: BLE001
        return None
    if not d:
        return None
    today = dt.date.today()
    if d < today:
        d = d.replace(year=d.year + 1)
    return (d - today).days
