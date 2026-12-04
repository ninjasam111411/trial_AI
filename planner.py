"""📅 Homework planner: tests and due dates from your class notes, plus anything you add yourself.

Notes like "test on friday" show up automatically. Tick things off when they're done,
download them into Apple/Google Calendar (.ics), and get a reminder the day before.
"""

import datetime as dt
import json
import re
import threading
import time
import uuid

import study
from config import SAVE_DIR

DIR = SAVE_DIR / "planner"
_lock = threading.Lock()


def _path(uid):
    return DIR / f"{re.sub(r'[^a-f0-9]', '', uid or 'anon')[:32] or 'anon'}.json"


def _load(uid):
    try:
        return json.loads(_path(uid).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"items": [], "done": []}


def _save(uid, data):
    with _lock:
        DIR.mkdir(parents=True, exist_ok=True)
        _path(uid).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def items(uid, classes_data, past_days=14):
    """Everything on your planner, soonest first."""
    data = _load(uid)
    today = dt.date.today()
    out = []
    for d in study.due_dates(classes_data, include_past=True):
        key = f"auto|{d['class']}|{d['task']}|{d['date']}"
        out.append({"key": key, "title": f"{d['class']} {d['task']}", "class": d["class"], "date": d["date"],
                    "auto": True, "note": d.get("context", "")})
    for it in data["items"]:
        out.append({"key": it["id"], "title": it["title"], "class": it.get("class", ""), "date": it["date"],
                    "auto": False, "note": it.get("note", "")})
    keep = []
    for it in out:
        day = dt.date.fromisoformat(it["date"])
        if (day - today).days < -past_days:
            continue
        it["days"] = (day - today).days
        it["when"] = study.when_text(it["days"])
        it["done"] = it["key"] in data["done"]
        keep.append(it)
    return sorted(keep, key=lambda x: (x["date"], x["title"]))


def add(uid, title, date, cls="", note=""):
    dt.date.fromisoformat(date)  # check it's a real date
    data = _load(uid)
    item = {"id": uuid.uuid4().hex[:10], "title": title.strip()[:120], "date": date, "class": cls.strip()[:40],
            "note": note.strip()[:300], "added": int(time.time())}
    data["items"].append(item)
    _save(uid, data)
    return item


def set_done(uid, key, done=True):
    data = _load(uid)
    data["done"] = [k for k in data["done"] if k != key] + ([key] if done else [])
    data["done"] = data["done"][-500:]
    _save(uid, data)


def delete(uid, key):
    data = _load(uid)
    data["items"] = [i for i in data["items"] if i["id"] != key]
    _save(uid, data)


def to_ics(entries):
    """A calendar file (Apple Calendar, Google Calendar, Outlook can all import it)."""
    stamp = dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Neural//Planner//EN", "CALSCALE:GREGORIAN"]
    for e in entries:
        if e["done"]:
            continue
        day = e["date"].replace("-", "")
        nxt = (dt.date.fromisoformat(e["date"]) + dt.timedelta(days=1)).strftime("%Y%m%d")
        text = re.sub(r"[,;\\]", lambda m: "\\" + m.group(0), e["title"])
        uid = re.sub(r"[^A-Za-z0-9-]", "", e["key"]) or "item"
        lines += ["BEGIN:VEVENT", f"UID:{uid}@neural", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{day}", f"DTEND;VALUE=DATE:{nxt}", f"SUMMARY:{text}",
                  "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{text}", "TRIGGER:-PT15H", "END:VALARM",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
