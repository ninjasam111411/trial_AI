"""Starts Neural and starts it again after an update (start.bat / start.sh use this)."""

import os
import subprocess
import sys
import time
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
env = dict(os.environ, NEURAL_LAUNCHER="1", PYTHONUTF8="1")  # (UTF-8: emoji and accents work on Windows too)

SAVE = Path(os.environ.get("NEURAL_DATA_DIR", Path("saved")))


def rollback_if_update_broke_startup():
    """An update so broken Neural can't start: put the previous files back (no project code needed)."""
    pending = SAVE / "update_check_pending.json"
    if not pending.exists():
        return False
    import json
    import shutil
    try:
        info_p = json.loads(pending.read_text())
        backup = SAVE / "backups" / info_p["backup"]
        info = json.loads((backup / "info.json").read_text())
        for path in info["replaced"] + info["deleted"]:
            if (backup / path).exists():
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(backup / path, path)
        for path in info["added"]:
            Path(path).unlink(missing_ok=True)
        if info.get("manifest"):
            (SAVE / "update_manifest.json").write_text(json.dumps(info["manifest"]))
        shutil.move(str(backup), str(backup) + "-undone")
        (SAVE / "update_skip.json").write_text(json.dumps({"commit": info_p.get("commit", "")}))
        (SAVE / "rolled_back.json").write_text(json.dumps({"commit": info_p.get("commit", "")[:7],
                                                           "problems": ["Neural couldn't start"]}))
        pending.unlink()
        print("\n  The update stopped Neural from starting, so I put the previous version back.\n")
        return True
    except Exception as e:  # noqa: BLE001
        print(f"\n  Couldn't undo the update automatically ({e}). Re-download Neural from GitHub.\n")
        pending.unlink(missing_ok=True)
        return False


PORT = int(os.environ.get("PORT", 5000))
URL = f"http://127.0.0.1:{PORT}"
APART = {"creationflags": 0x200} if os.name == "nt" else {"start_new_session": True}  # Ctrl+C stops an answer, not the app


def app_is_up():
    import urllib.request
    try:
        with urllib.request.urlopen(URL + "/manifest.webmanifest", timeout=2) as r:
            return b'"Neural"' in r.read()
    except OSError:
        return False


def tail(path, lines=12):
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except OSError:
        return ""


def quiet_run():
    """No terminal to type in (the desktop icon, or a server): just the app."""
    while True:
        p = subprocess.Popen([sys.executable, "app.py"], env=env)
        if services:
            services.own(p)
        code = p.wait()
        if code not in (0, 3) and rollback_if_update_broke_startup():
            env["NEURAL_RESTARTED"] = "1"
            continue
        if code != 3:          # 3 means "restart me" (after an update)
            return code
        print("\n  Neural updated - restarting...\n")
        env["NEURAL_RESTARTED"] = "1"  # don't open a second browser tab


def one_terminal():
    """The app runs behind this terminal, and you can talk to Neural right here. Closing it ends everything."""
    import signal
    import threading
    log_file = SAVE / "neural.log"
    signal.signal(signal.SIGINT, lambda *a: None)   # Ctrl+C belongs to the chat below
    print("\n  Neural is starting. This one window runs everything.\n")
    say = lambda name, text: print(f"  {name:<8}{text}", flush=True)
    vm = []
    if services:
        say("Models", services.start_ollama())
        threading.Thread(target=lambda: vm.append(services.start_docker()), daemon=True).start()
    env["PYTHONUNBUFFERED"] = "1"
    while True:
        with open(log_file, "w", encoding="utf-8") as log:
            app = subprocess.Popen([sys.executable, "app.py"], env=env, stdin=subprocess.DEVNULL, stdout=log,
                                   stderr=subprocess.STDOUT, **APART)
        if services:
            services.own(app)
        while app.poll() is None and not app_is_up():
            time.sleep(0.4)
        if app.poll() is None:
            say("App", URL)
            say("VM", vm[0] if vm else "starting")
            print("\n  Type here, or use the window. /exit ends all of it.\n", flush=True)
            chat = subprocess.Popen([sys.executable, "neural_cli.py"], env={**env, "NEURAL_ONE_TERMINAL": "1"})
            while app.poll() is None and chat.poll() is None:
                time.sleep(0.3)
            if app.poll() is None:      # you typed /exit
                app.kill()
                print("\n  Closing Neural, the VM, and what they started.")
                return 0
            chat.kill()
            chat.wait()
        code = app.wait()
        if code == 0:
            print("\n  Neural is closed.")
            return 0
        if code == 3 or rollback_if_update_broke_startup():
            print("\n\n  Neural updated. Starting it again.\n")
            env["NEURAL_RESTARTED"] = "1"
            continue
        print("\n\n  Neural stopped because of a problem. The last lines:\n\n" + tail(log_file))
        return code


services = None
if __name__ == "__main__":
    if not os.environ.get("HOST") and app_is_up():      # opened twice: one Neural is enough
        import window
        print("\n  Neural is already running, so I'm showing you its window.")
        print("  To run it from this terminal instead, click Quit Neural in the app, then open start again.\n")
        window.open_window(URL)
        time.sleep(6)
        sys.exit(0)
    try:
        if not os.environ.get("HOST"):      # (a hosted server looks after its own programs)
            import services as _services
            services = _services.Services()
    except Exception as e:  # noqa: BLE001
        print(f"  Couldn't start the helper programs ({e}). Neural still works.")
    if sys.stdin and sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("NEURAL_TERMINAL") != "0":
        sys.exit(one_terminal())
    if services:
        import threading
        threading.Thread(target=lambda: (services.start_ollama(), services.start_docker()), daemon=True).start()
    sys.exit(quiet_run())
