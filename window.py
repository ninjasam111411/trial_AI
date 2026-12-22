"""Makes Neural feel like a normal app: its own window (no tabs or address bar) and a desktop icon.

The window is your own browser in app mode, so your chats, theme and notebooks are the same ones you had.
Standard library only: neural_app.pyw uses this before anything else is loaded.
"""

import json
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAVE = Path(os.environ.get("NEURAL_DATA_DIR", HERE / "saved"))
MADE = SAVE / "shortcut.json"
QUIET = {"creationflags": 0x08000000} if os.name == "nt" else {}

# name -> (what Windows calls it as the default browser, where it lives)
BROWSERS = {"chrome": ("ChromeHTML", r"Google\Chrome\Application\chrome.exe"),
            "edge": ("MSEdgeHTM", r"Microsoft\Edge\Application\msedge.exe"),
            "brave": ("BraveHTML", r"BraveSoftware\Brave-Browser\Application\brave.exe")}


def _windows_default():
    """The browser that opens links on this PC, so your chats are in the window too."""
    try:
        import winreg
        key = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            prog = winreg.QueryValueEx(k, "ProgId")[0]
    except (ImportError, OSError):
        return None
    return next((n for n, (p, _) in BROWSERS.items() if prog.startswith(p)), "other")


def _windows_exe(name):
    for root in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        p = os.path.join(os.environ.get(root) or "", BROWSERS[name][1])
        if os.environ.get(root) and os.path.isfile(p):
            return p
    return None


def app_command(url):
    """The command that opens url in a window of its own, or None if this browser can't."""
    if os.name == "nt":
        default = _windows_default()
        if default == "other":          # Firefox and others: a normal tab keeps your chats
            return None
        for name in ([default] if default else []) + ["chrome", "edge", "brave"]:
            exe = _windows_exe(name)
            if exe:
                return [exe, f"--app={url}"]
    elif sys.platform == "darwin":
        for app in ("Google Chrome", "Brave Browser", "Microsoft Edge"):
            if os.path.isdir(f"/Applications/{app}.app"):
                return ["open", "-na", app, "--args", f"--app={url}"]
    return None


def open_window(url):
    cmd = None if os.environ.get("NEURAL_WINDOW") == "0" else app_command(url)
    if cmd:
        try:
            subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError:
            pass
    webbrowser.open(url)


def shortcut_script():
    """PowerShell that puts a Neural icon on the desktop and in the Start menu."""
    q = lambda p: "'" + str(p).replace("'", "''") + "'"
    return f"""$ErrorActionPreference = 'Stop'
$sh = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {{
  $s = $sh.CreateShortcut((Join-Path $dir 'Neural.lnk'))
  $s.TargetPath = {q(HERE / '.venv' / 'Scripts' / 'pythonw.exe')}
  $s.Arguments = '"' + {q(HERE / 'neural_app.pyw')} + '"'
  $s.WorkingDirectory = {q(HERE)}
  $s.IconLocation = {q(HERE / 'static' / 'icons' / 'neural.ico')}
  $s.Description = 'Neural'
  $s.Save()
}}"""


def make_shortcut():
    """Once per folder. If you delete the icon, it stays deleted."""
    if os.name != "nt" or not (HERE / ".venv" / "Scripts" / "pythonw.exe").exists():
        return False
    try:
        if json.loads(MADE.read_text(encoding="utf-8")).get("folder") == str(HERE):
            return False
    except (OSError, ValueError):
        pass
    import base64
    code = base64.b64encode(shortcut_script().encode("utf-16-le")).decode()
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", code],
                           capture_output=True, timeout=60, **QUIET)
    except (OSError, subprocess.TimeoutExpired):
        return False
    if r.returncode:
        print("  Couldn't make the desktop icon. start.bat still works.")
        return False
    MADE.parent.mkdir(parents=True, exist_ok=True)
    MADE.write_text(json.dumps({"folder": str(HERE)}), encoding="utf-8")
    print("  There's a Neural icon on your desktop now.")
    return True
