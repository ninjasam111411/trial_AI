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


def _find_windows(programs, title_ok):
    """Windows only: the open windows of these programs whose title fits."""
    if os.name != "nt":
        return []
    import ctypes
    from ctypes import wintypes as w
    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    proc = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    user.EnumWindows.argtypes = [proc, w.LPARAM]
    user.IsWindowVisible.argtypes = [w.HWND]
    user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    kernel.OpenProcess.argtypes, kernel.OpenProcess.restype = [w.DWORD, w.BOOL, w.DWORD], w.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    found = []

    def each(hwnd, _):
        text = ctypes.create_unicode_buffer(512)
        if user.IsWindowVisible(hwnd) and user.GetWindowTextW(hwnd, text, 512) and title_ok(text.value):
            pid = w.DWORD()
            user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            h = kernel.OpenProcess(0x1000, False, pid.value)      # (may only ask for the program's name)
            if h:
                path, size = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
                if kernel.QueryFullProcessImageNameW(h, 0, path, ctypes.byref(size)) and \
                        path.value.replace("/", "\\").rsplit("\\", 1)[-1].lower() in programs:
                    found.append(hwnd)
                kernel.CloseHandle(h)
        return True
    user.EnumWindows(proc(each), 0)
    return found


def _neural_windows():
    """Neural's own windows. A normal browser window ends in "- Google Chrome", so your tabs never match."""
    return _find_windows({"chrome.exe", "msedge.exe", "brave.exe"},
                         lambda t: t in ("Neural", "Neural's VM") or t.endswith(" - Neural"))


def show_open_window():
    """Bring Neural's window to the front if there is one, so a second one isn't opened."""
    try:
        found = _neural_windows()
        if not found:
            return False
        import ctypes
        from ctypes import wintypes as w
        user = ctypes.WinDLL("user32")
        for f in (user.IsIconic, user.SetForegroundWindow):
            f.argtypes = [w.HWND]
        user.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
        if user.IsIconic(found[0]):
            user.ShowWindow(found[0], 9)        # un-minimize
        user.SetForegroundWindow(found[0])
        return True
    except Exception:  # noqa: BLE001  (a nicety: it must never stop Neural from starting)
        return False


def _close(windows):
    import ctypes
    from ctypes import wintypes as w
    post = ctypes.WinDLL("user32").PostMessageW
    post.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    for h in windows:
        post(h, 0x0010, 0, 0)                   # the same as clicking its X
    return len(windows)


def close_windows():
    try:
        return _close(_neural_windows()) if os.name == "nt" else 0
    except Exception:  # noqa: BLE001  (a nicety: it must never stop Neural from starting)
        return 0


def close_docker_window():
    """Docker's big window, when it pops up because Neural started Docker. Docker itself keeps running."""
    try:
        return _close(_find_windows({"docker desktop.exe"}, lambda t: t.startswith("Docker Desktop"))) if os.name == "nt" else 0
    except Exception:  # noqa: BLE001  (a nicety: it must never stop Neural from starting)
        return 0


def open_window(url):
    if show_open_window():
        return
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
