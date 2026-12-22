"""What the Neural desktop icon runs: starts Neural with no black window, then opens it as an app.
If Neural is already running, it just opens the window."""

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request

import window

PORT = int(os.environ.get("PORT", 5000))
URL = f"http://127.0.0.1:{PORT}"
LOG = window.SAVE / "neural.log"


def running():
    try:
        with urllib.request.urlopen(URL + "/manifest.webmanifest", timeout=2) as r:
            return json.loads(r.read()).get("name") == "Neural"
    except (OSError, ValueError):
        return False


def start():
    LOG.parent.mkdir(parents=True, exist_ok=True)
    python = os.path.join(os.path.dirname(sys.executable), "python.exe") if os.name == "nt" else sys.executable
    env = dict(os.environ, NO_BROWSER="1", PYTHONUTF8="1", PYTHONUNBUFFERED="1")
    with open(LOG, "w", encoding="utf-8") as log:
        return subprocess.Popen([python, "launcher.py"], cwd=window.HERE, env=env, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, **window.QUIET)


def wait(proc, seconds=300):
    """"" when it's up, or what went wrong."""
    end = time.time() + seconds
    while time.time() < end:
        if running():
            return ""
        if proc.poll() is not None:
            break
        time.sleep(0.4)
    tail = LOG.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-6:]
    return "Neural didn't start. Try start.bat, or send Claude a picture of this.\n\n" + "\n".join(tail)


def splash(proc):
    """A small window while it loads, so you can tell the click worked."""
    try:
        import tkinter as tk
        root = tk.Tk()
    except Exception:  # noqa: BLE001  (no tkinter here: wait without a picture)
        if not wait(proc):
            window.open_window(URL)
        return
    root.title("Neural")
    root.configure(bg="#14171B")
    root.resizable(False, False)
    w, h = 460, 230
    root.geometry(f"{w}x{h}+{(root.winfo_screenwidth() - w) // 2}+{(root.winfo_screenheight() - h) // 3}")
    try:
        root.iconbitmap(str(window.HERE / "static" / "icons" / "neural.ico"))
        root.logo = tk.PhotoImage(file=str(window.HERE / "static" / "icons" / "icon-64.png"))
        tk.Label(root, image=root.logo, bg="#14171B").pack(pady=(34, 10))
    except tk.TclError:
        pass
    text = tk.StringVar(value="Starting Neural")
    tk.Label(root, textvariable=text, bg="#14171B", fg="#E8EBEE", font=("Segoe UI", 12), wraplength=w - 40,
             justify="left").pack(padx=20)
    result = []
    threading.Thread(target=lambda: result.append(wait(proc)), daemon=True).start()
    began = time.time()

    def look():
        if not result:
            if time.time() - began > 25:
                text.set("Still starting. The first time takes a few minutes.")
            root.after(300, look)
        elif result[0]:
            root.geometry(f"{w + 120}x{h + 130}")
            text.set(result[0])
        else:
            window.open_window(URL)
            root.after(600, root.destroy)
    look()
    root.mainloop()


def main():
    if running():
        return window.open_window(URL)
    one = socket.socket()               # two quick clicks shouldn't start it twice
    try:
        one.bind(("127.0.0.1", 48231))
    except OSError:
        return None
    return splash(start())


if __name__ == "__main__":
    main()
