"""Quick built-in tools: today's date and time, countdowns, unit conversions,
coin flips, dice and random numbers. All offline."""

import datetime as dt
import random
import re

HOLIDAYS = {"christmas": (12, 25), "christmas eve": (12, 24), "new year": (1, 1), "new years": (1, 1),
            "new year's": (1, 1), "halloween": (10, 31), "valentine's day": (2, 14), "valentines day": (2, 14),
            "valentines": (2, 14), "independence day": (7, 4), "the fourth of july": (7, 4),
            "fourth of july": (7, 4), "4th of july": (7, 4), "st patrick's day": (3, 17),
            "st patricks day": (3, 17), "summer": (6, 21), "winter": (12, 21)}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
          "october", "november", "december"]

# unit -> (kind, factor to the base unit)
UNITS = {
    "mm": ("len", 0.001), "millimeter": ("len", 0.001), "cm": ("len", 0.01), "centimeter": ("len", 0.01),
    "m": ("len", 1), "meter": ("len", 1), "metre": ("len", 1), "km": ("len", 1000), "kilometer": ("len", 1000),
    "in": ("len", 0.0254), "inch": ("len", 0.0254), "inches": ("len", 0.0254), "ft": ("len", 0.3048),
    "foot": ("len", 0.3048), "feet": ("len", 0.3048), "yd": ("len", 0.9144), "yard": ("len", 0.9144),
    "mi": ("len", 1609.344), "mile": ("len", 1609.344),
    "mg": ("mass", 0.001), "g": ("mass", 1), "gram": ("mass", 1), "kg": ("mass", 1000), "kilogram": ("mass", 1000),
    "oz": ("mass", 28.3495), "ounce": ("mass", 28.3495), "lb": ("mass", 453.592), "lbs": ("mass", 453.592),
    "pound": ("mass", 453.592), "ton": ("mass", 907185), "stone": ("mass", 6350.29),
    "ml": ("vol", 0.001), "milliliter": ("vol", 0.001), "l": ("vol", 1), "liter": ("vol", 1), "litre": ("vol", 1),
    "cup": ("vol", 0.236588), "pint": ("vol", 0.473176), "quart": ("vol", 0.946353),
    "gallon": ("vol", 3.78541), "tbsp": ("vol", 0.0147868), "tablespoon": ("vol", 0.0147868),
    "tsp": ("vol", 0.00492892), "teaspoon": ("vol", 0.00492892), "fl oz": ("vol", 0.0295735),
    "mph": ("speed", 0.44704), "kph": ("speed", 0.277778), "km/h": ("speed", 0.277778), "m/s": ("speed", 1),
    "second": ("time", 1), "sec": ("time", 1), "minute": ("time", 60), "min": ("time", 60),
    "hour": ("time", 3600), "hr": ("time", 3600), "day": ("time", 86400), "week": ("time", 604800),
    "year": ("time", 31557600),
    "c": ("temp", None), "celsius": ("temp", None), "f": ("temp", None), "fahrenheit": ("temp", None),
    "k": ("temp", None), "kelvin": ("temp", None),
}
_U = "|".join(sorted((re.escape(u) for u in UNITS), key=len, reverse=True))
CONVERT_RE = re.compile(rf"(?:convert |what is |what's |whats |how much is |how many )?(?P<n>-?\d+(?:\.\d+)?)\s*"
                        rf"(?:°\s*)?(?P<a>{_U})(?:e?s)?\s+(?:to|in|into|=|is how many|in how many)\s+(?:°\s*)?"
                        rf"(?P<b>{_U})(?:e?s)?\b", re.I)
HOW_MANY_RE = re.compile(rf"how many (?P<b>{_U})(?:e?s)? (?:are )?(?:in|is) (?:a |an |one )?(?P<n>\d+(?:\.\d+)?)?\s*"
                         rf"(?P<a>{_U})(?:e?s)?\b", re.I)


def _unit(u):
    u = u.lower().rstrip(".")
    if u in UNITS:
        return u
    if u.endswith("es") and u[:-2] in UNITS:
        return u[:-2]
    if u.endswith("s") and u[:-1] in UNITS:
        return u[:-1]
    return None


def _temp(n, a, b):
    a, b = a[0], b[0]
    c = n if a == "c" else (n - 32) * 5 / 9 if a == "f" else n - 273.15
    return c if b == "c" else c * 9 / 5 + 32 if b == "f" else c + 273.15


def _fmt(x):
    if abs(x) >= 100:
        return f"{x:,.1f}".rstrip("0").rstrip(".")
    return f"{x:.3g}" if abs(x) < 0.01 else f"{x:,.2f}".rstrip("0").rstrip(".")


def convert(message):
    m = CONVERT_RE.search(message) or HOW_MANY_RE.search(message)
    if not m:
        return None
    a, b = _unit(m.group("a")), _unit(m.group("b"))
    n = float(m.group("n") or 1)
    if not a or not b or a == b or UNITS[a][0] != UNITS[b][0]:
        return None
    kind = UNITS[a][0]
    out = _temp(n, a, b) if kind == "temp" else n * UNITS[a][1] / UNITS[b][1]
    label = {"c": "°C", "celsius": "°C", "f": "°F", "fahrenheit": "°F", "k": "K", "kelvin": "K"}
    def name(u, x):
        if u in label:
            return label[u]
        u = {"feet": "foot", "inches": "inch", "lbs": "lb"}.get(u, u)
        abbrev = {"mm", "cm", "m", "km", "in", "ft", "yd", "mi", "mg", "g", "kg", "oz", "lb", "ml", "l", "mph",
                  "kph", "km/h", "m/s", "fl oz", "tbsp", "tsp", "sec", "min", "hr"}
        if u in abbrev:
            return {"lb": "lbs"}.get(u, u) if abs(x - 1) > 1e-9 else u
        if abs(x - 1) < 1e-9:
            return u
        return {"foot": "feet", "inch": "inches"}.get(u, u + "s")
    ua, ub = name(a, n), name(b, out)
    return f"{_fmt(n)} {ua} = **{_fmt(out)} {ub}** 📏"


def _target_date(text, today):
    t = text.lower().strip(" ?!.")
    t = re.sub(r"^(the |my )", "", t)
    if t in HOLIDAYS:
        mo, d = HOLIDAYS[t]
    elif t in ("thanksgiving",):
        nov1 = dt.date(today.year, 11, 1)
        d = 1 + (3 - nov1.weekday()) % 7 + 21
        mo = 11
    elif m := re.match(rf"({'|'.join(MONTHS)}|{'|'.join(x[:3] for x in MONTHS)})\.? (\d{{1,2}})", t):
        mo = [x[:3] for x in MONTHS].index(m.group(1)[:3]) + 1
        d = int(m.group(2))
    elif m := re.match(r"(\d{1,2})/(\d{1,2})", t):
        mo, d = int(m.group(1)), int(m.group(2))
    else:
        return None, None
    try:
        target = dt.date(today.year, mo, d)
        if t == "thanksgiving" and target < today:
            nov1 = dt.date(today.year + 1, 11, 1)
            target = dt.date(today.year + 1, 11, 1 + (3 - nov1.weekday()) % 7 + 21)
        elif target < today:
            target = dt.date(today.year + 1, mo, d)
    except ValueError:
        return None, None
    return target, t


def run(message, now=None):
    """Answer with a built-in tool, or None."""
    now = now or dt.datetime.now()
    today = now.date()
    msg = message.lower().strip()

    if re.search(r"\b(what'?s|what is|whats|tell me) (the )?(date|day)( is it)?( today)?\b|\bwhat day is (it|today)\b|"
                 r"\btoday'?s date\b", msg):
        return f"Today is **{now:%A, %B} {now.day}, {now.year}** 📅", "date"
    if re.search(r"\bwhat time is it\b|\b(what'?s|what is|whats) the time\b|\bcurrent time\b", msg):
        hour = now.hour % 12 or 12
        return f"It's **{hour}:{now:%M} {'AM' if now.hour < 12 else 'PM'}** ⏰", "time"
    if m := re.search(r"how (many|long) (days |weeks )?(until|till|til|to|before) (?P<what>.+)", msg):
        target, name = _target_date(m.group("what"), today)
        if target:
            days = (target - today).days
            nice = name.title() if name and not name[0].isdigit() and not any(name.startswith(x[:3]) for x in MONTHS) else f"{target:%B} {target.day}"
            if days == 0:
                return f"It's **{nice}** today! 🎉", "countdown"
            weeks = f" (about {days // 7} weeks)" if days >= 14 else ""
            return f"**{days} day{'s' * (days != 1)}** until {nice}{weeks} ⏳ That's {target:%A, %B} {target.day}, {target.year}.", "countdown"
    if re.search(r"\b(flip|toss) a coin\b|\bheads or tails\b|\bcoin flip\b", msg):
        return f"🪙 It's **{random.choice(['heads', 'tails'])}**!", "random"
    if m := re.search(r"\broll (a |an |two |2 |three |3 )?(d(\d+)|dice|die)\b", msg):
        count = {"two ": 2, "2 ": 2, "three ": 3, "3 ": 3}.get(m.group(1) or "", 1)
        sides = int(m.group(3)) if m.group(3) else 6
        if 2 <= sides <= 1000:
            rolls = [random.randint(1, sides) for _ in range(count)]
            extra = f" (total {sum(rolls)})" if count > 1 else ""
            return f"🎲 You rolled **{', '.join(map(str, rolls))}**{extra}", "random"
    if m := re.search(r"\b(random number|pick a number)\b.*?(?:between|from) (-?\d+) (?:and|to|-) (-?\d+)", msg):
        lo, hi = sorted((int(m.group(2)), int(m.group(3))))
        return f"🎰 **{random.randint(lo, hi)}**", "random"
    if m := re.search(r"\b(pick|choose|decide)\b.*?(?:between |from )?(?P<opts>[\w' ]+(?:, [\w' ]+)* or [\w' ]+)\??$", msg):
        opts = [o.strip() for o in re.split(r",| or ", m.group("opts")) if o.strip()]
        if 2 <= len(opts) <= 10:
            return f"🤔 I pick **{random.choice(opts)}**!", "random"
    answer = convert(message)
    if answer:
        return answer, "convert"
    return None
