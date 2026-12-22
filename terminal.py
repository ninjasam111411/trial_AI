"""⌨️ Real terminals for the Terminal page: PowerShell on Windows, zsh or bash on Mac and Linux.

Only the person at this computer can use them (app.py checks that). Neural's AI never types here. It has
its own place for that, the test box (box.py).
"""

import atexit
import codecs
import os
import queue
import signal
import struct
import subprocess
import sys
import threading
import uuid

KEEP = 200_000   # characters of history a terminal shows again after a page reload
MOST = 8         # terminals open at once
sessions = {}
_lock = threading.Lock()


class TerminalError(Exception):
    pass


class _Posix:
    # A tiny helper gives the shell its own terminal, so Ctrl+C and full-screen programs work.
    HELPER = "import fcntl,os,sys,termios\nfcntl.ioctl(0,termios.TIOCSCTTY,0)\nos.execvp(sys.argv[1],sys.argv[1:])"

    def __init__(self, cmd, cols, rows, env, cwd):
        import pty
        self.fd, slave = pty.openpty()
        self.decode = codecs.getincrementaldecoder("utf-8")("replace").decode
        self.resize(cols, rows)
        self.proc = subprocess.Popen([sys.executable, "-I", "-c", self.HELPER, *cmd], stdin=slave, stdout=slave,
                                     stderr=slave, env=env, cwd=cwd, start_new_session=True, close_fds=True)
        os.close(slave)

    def read(self):
        try:
            data = os.read(self.fd, 65536)
        except OSError:          # Linux says this when the shell has closed
            return None
        return self.decode(data) if data else None

    def write(self, text):
        data = text.encode("utf-8")
        while data:
            data = data[os.write(self.fd, data):]

    def resize(self, cols, rows):
        import fcntl
        import termios
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def close(self):
        try:
            os.killpg(self.proc.pid, signal.SIGHUP)
        except OSError:
            pass
        try:
            self.proc.wait(2)
        except subprocess.TimeoutExpired:
            self.proc.kill()


class _Windows:
    def __init__(self, cmd, cols, rows, env, cwd):
        try:
            from winpty import PtyProcess
        except ImportError:
            raise TerminalError("The terminal needs one more package. In Neural's folder, run: "
                                r".venv\Scripts\python -m pip install pywinpty") from None
        self.p = PtyProcess.spawn(cmd, dimensions=(rows, cols), env=env, cwd=cwd)

    def read(self):
        try:
            return self.p.read(65536)
        except (EOFError, OSError):
            return None

    def write(self, text):
        self.p.write(text)

    def resize(self, cols, rows):
        self.p.setwinsize(rows, cols)

    def close(self):
        self.p.terminate(force=True)


def pc_shell():
    if os.name == "nt":
        return ["powershell.exe", "-NoLogo"]
    shell = os.environ.get("SHELL") or ("/bin/zsh" if sys.platform == "darwin" else "/bin/bash")
    return [shell, "-l"]


class Session:
    def __init__(self, kind, cmd, cols, rows):
        self.id, self.kind = uuid.uuid4().hex, kind
        self.history, self.listeners, self.done, self.lock = "", [], False, threading.Lock()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("NEURAL_", "WERKZEUG_"))}
        env.update(TERM="xterm-256color", COLORTERM="truecolor")
        self.pty = (_Windows if os.name == "nt" else _Posix)(cmd, cols, rows, env, os.path.expanduser("~"))
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        while True:
            text = self.pty.read()
            with self.lock:
                if text is None:
                    self.done = True
                else:
                    self.history = (self.history + text)[-KEEP:]
                for q in self.listeners:
                    q.put(text)
            if text is None:
                sessions.pop(self.id, None)
                return

    def listen(self):
        """What's on the screen so far, then new text as it comes. "" means still here, None means closed."""
        q = queue.Queue()
        with self.lock:
            q.put(self.history)
            if self.done:
                q.put(None)
            self.listeners.append(q)
        try:
            while True:
                try:
                    text = q.get(timeout=10)
                except queue.Empty:
                    text = ""
                yield text
                if text is None:
                    return
        finally:
            with self.lock:
                self.listeners.remove(q)


def size(cols, rows):
    try:
        return max(20, min(int(cols), 400)), max(5, min(int(rows), 200))
    except (TypeError, ValueError):
        return 100, 30


def open_one(kind, cols=100, rows=30):
    with _lock:
        if len(sessions) >= MOST:
            raise TerminalError(f"{MOST} terminals are open already. Close one first.")
        if kind == "box":
            import box
            cmd = box.shell_command()
        else:
            kind, cmd = "pc", pc_shell()
        try:
            s = Session(kind, cmd, *size(cols, rows))
        except TerminalError:
            raise
        except Exception as e:  # noqa: BLE001  (Windows' terminal library has its own errors)
            raise TerminalError(f"The terminal couldn't start: {e}") from None
        sessions[s.id] = s
        return s


@atexit.register
def close_all():
    for s in list(sessions.values()):
        try:
            s.pty.close()
        except Exception:  # noqa: BLE001
            pass
