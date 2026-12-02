"""🖥️ Screen control: Neural can use this computer when you ask.

    "open youtube" / "go to github.com"     -> opens it in your browser
    "open roblox studio" / "open notepad"   -> opens the app
    "take a screenshot"                     -> shows your screen in the chat
    "type hello world"                      -> types it where your cursor is (3 second countdown)
    "press ctrl+c" / "press enter"          -> presses keys

Everything except screenshots asks first with a "Do it" button. Only works for
someone using Neural on this computer (never from another device).
"""

import os
import platform
import re
import subprocess
import sys
import threading
import time
import uuid
import webbrowser

from config import SAVE_DIR

SHOTS_DIR = SAVE_DIR / "screenshots"
SYSTEM = platform.system()  # Windows, Darwin (Mac), Linux

SITES = {"youtube": "https://www.youtube.com", "google": "https://www.google.com", "gmail": "https://mail.google.com",
         "google docs": "https://docs.google.com", "google drive": "https://drive.google.com",
         "google classroom": "https://classroom.google.com", "classroom": "https://classroom.google.com",
         "github": "https://github.com", "roblox": "https://www.roblox.com", "spotify": "https://open.spotify.com",
         "netflix": "https://www.netflix.com", "wikipedia": "https://en.wikipedia.org", "chatgpt": "https://chatgpt.com",
         "claude": "https://claude.ai", "gemini": "https://gemini.google.com", "reddit": "https://www.reddit.com",
         "amazon": "https://www.amazon.com", "maps": "https://maps.google.com", "google maps": "https://maps.google.com",
         "quizlet": "https://quizlet.com", "khan academy": "https://www.khanacademy.org", "canva": "https://www.canva.com",
         "discord": "https://discord.com/app", "twitch": "https://www.twitch.tv", "outlook": "https://outlook.live.com"}
# name -> (Windows command, Mac app name)
APPS = {"notepad": ("notepad", "TextEdit"), "textedit": ("notepad", "TextEdit"),
        "calculator": ("calc", "Calculator"), "paint": ("mspaint", "Preview"),
        "file explorer": ("explorer", "Finder"), "explorer": ("explorer", "Finder"), "finder": ("explorer", "Finder"),
        "files": ("explorer", "Finder"), "settings": ("ms-settings:", "System Settings"),
        "terminal": ("cmd", "Terminal"), "command prompt": ("cmd", "Terminal"),
        "task manager": ("taskmgr", "Activity Monitor"), "camera": ("microsoft.windows.camera:", "Photo Booth"),
        "roblox studio": ("roblox-studio:", "RobloxStudio"), "roblox player": ("roblox:", "Roblox"),
        "spotify app": ("spotify:", "Spotify"), "discord app": ("discord:", "Discord"),
        "minecraft": ("minecraft:", "Minecraft"), "blender": ("blender", "Blender"),
        "vs code": ("code", "Visual Studio Code"), "vscode": ("code", "Visual Studio Code"),
        "chrome": ("chrome", "Google Chrome"), "edge": ("msedge", "Microsoft Edge"), "safari": (None, "Safari"),
        "word": ("winword", "Microsoft Word"), "excel": ("excel", "Microsoft Excel"),
        "powerpoint": ("powerpnt", "Microsoft PowerPoint"), "claude app": ("claude:", "Claude")}
KEYS = {"enter", "return", "tab", "esc", "escape", "space", "backspace", "delete", "up", "down", "left", "right",
        "home", "end", "pageup", "pagedown", "ctrl", "control", "shift", "alt", "option", "cmd", "command", "win",
        "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12", "volumeup", "volumedown",
        "volumemute", "playpause", "printscreen"}

OPEN_RE = re.compile(r"^(?:can you |could you |please )?(?:open|launch|start|go to|pull up|bring up|load)\s+(?:up\s+)?"
                     r"(?:the |my )?(?P<what>.+?)(?:\s+(?:for me|please|app|website|site))*[.!?]*$", re.I)
SHOT_RE = re.compile(r"\b(take|grab|get|show me) (a |my )?(screenshot|screen ?shot|picture of my screen)\b|"
                     r"\bwhat'?s on my screen\b|\bscreenshot\b", re.I)
TYPE_RE = re.compile(r"^(?:please )?type(?: out| this)?[:\s]+(?P<text>.+)$", re.I | re.S)
PRESS_RE = re.compile(r"^(?:please )?(?:press|hit|push)\s+(?P<keys>[\w+ -]{1,40}?)(?:\s+key)?[.!]*$", re.I)

_pending = {}  # id -> action waiting for "Do it"


def _url_for(what):
    w = what.lower().strip()
    if w in SITES:
        return SITES[w]
    if re.match(r"^https?://\S+$", w):
        return what.strip()
    if re.match(r"^[\w-]+(\.[\w-]+)+(/\S*)?$", w):  # github.com, docs.google.com/...
        return "https://" + what.strip()
    return None


def _app_for(what):
    w = re.sub(r"\s+(app|application|program)$", "", what.lower().strip())
    return (w, APPS[w]) if w in APPS else (None, None)


def _ask(kind, label, detail, **data):
    aid = uuid.uuid4().hex[:10]
    _pending[aid] = {"kind": kind, "time": time.time(), **data}
    return {"id": aid, "kind": kind, "label": label, "detail": detail}


def respond(message):
    """(answer, extra) for screen requests, or None."""
    msg = message.strip()
    if SHOT_RE.search(msg) and len(msg) < 80:
        url = screenshot()
        return "📸 Here's your screen right now:", {"image": url}
    m = TYPE_RE.match(msg)
    if m:
        text = m.group("text").strip().strip('"')
        if len(text) > 1000:
            return "That's a lot to type. Keep it under 1,000 characters.", {}
        return ("I'll type that where your cursor is. Press **Do it**, then click into the box you want "
                "within 3 seconds ⌨️"), {"action": _ask("type", f'Type "{text[:60]}{"..." if len(text) > 60 else ""}"',
                                                     "Starts 3 seconds after you press Do it", text=text)}
    m = PRESS_RE.match(msg)
    if m:
        keys = [k.strip().lower() for k in re.split(r"[+\s]+", m.group("keys")) if k.strip()]
        if keys and all(k in KEYS or len(k) == 1 for k in keys):
            return "Want me to press that? ⌨️", {"action": _ask("press", f"Press {' + '.join(keys)}",
                                                               "Goes to whatever window is in front", keys=keys)}
    m = OPEN_RE.match(msg)
    if m:
        what = m.group("what").strip()
        name, cmds = _app_for(what)
        url = _url_for(what)
        if name:
            return f"Opening **{name.title()}** 🖥️", {"action": _ask("app", f"Open {name.title()}",
                                                                     "Opens the app on this computer", app=name)}
        if url:
            site = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
            return f"Opening **{site}** 🌐", {"action": _ask("url", f"Open {site}", url, url=url)}
    return None


def do(action_id):
    """Run an action after you pressed "Do it". Returns a short message."""
    a = _pending.pop(action_id, None)
    if not a or time.time() - a["time"] > 600:
        raise RuntimeError("That button expired. Ask me again.")
    if a["kind"] == "url":
        webbrowser.open(a["url"])
        return "Opened it in your browser 🌐"
    if a["kind"] == "app":
        win, mac = APPS[a["app"]]
        if SYSTEM == "Windows" and win:
            if win.endswith(":"):
                os.startfile(win)  # app links like roblox-studio:
            else:
                subprocess.Popen(f'start "" {win}', shell=True)
        elif SYSTEM == "Darwin" and mac:
            r = subprocess.run(["open", "-a", mac], capture_output=True, text=True)
            if r.returncode:
                raise RuntimeError(f"I couldn't find {mac} on this Mac.")
        else:
            raise RuntimeError("I can't open that app on this computer.")
        return f"Opened {a['app'].title()} 🖥️"
    gui = _pyautogui()
    if a["kind"] == "type":
        def go():
            time.sleep(3)
            gui.write(a["text"], interval=0.02)
        threading.Thread(target=go, daemon=True).start()
        return "Typing in 3 seconds... click where you want it ⌨️"
    if a["kind"] == "press":
        keys = [{"control": "ctrl", "command": "command", "cmd": "command", "return": "enter", "escape": "esc",
                 "option": "alt"}.get(k, k) for k in a["keys"]]
        gui.hotkey(*keys) if len(keys) > 1 else gui.press(keys[0])
        return f"Pressed {' + '.join(a['keys'])} ⌨️"
    raise RuntimeError("Unknown action.")


def _pyautogui():
    try:
        import pyautogui
    except ImportError:  # one-time install
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyautogui"], check=True)
        import pyautogui
    pyautogui.FAILSAFE = True  # slam the mouse into a corner to stop it
    return pyautogui


def screenshot():
    """Saves a screenshot and returns its URL."""
    try:
        from PIL import ImageGrab
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow"], check=True)
        from PIL import ImageGrab
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        img = ImageGrab.grab()
    except Exception as e:  # noqa: BLE001
        hint = " On a Mac, allow it in System Settings → Privacy & Security → Screen Recording." \
            if SYSTEM == "Darwin" else ""
        raise RuntimeError(f"I couldn't see the screen ({e}).{hint}")
    img.thumbnail((1600, 1600))
    name = time.strftime("shot-%Y%m%d-%H%M%S.png")
    img.save(SHOTS_DIR / name)
    for old in sorted(SHOTS_DIR.glob("shot-*.png"))[:-30]:  # keep the last 30
        old.unlink(missing_ok=True)
    return f"/api/screenshots/{name}"
