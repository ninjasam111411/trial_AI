"""One terminal runs everything: this starts the programs Neural needs with no windows, and ends them afterwards.

  - Ollama (the models). Started here only if it isn't running.
  - Docker (the VM). Same.

A small watcher waits for Neural's terminal to end, in any way: /exit, Quit, the X on the window, or a crash.
Then it stops what Neural started, and nothing else. Standard library only.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAVE = Path(os.environ.get("NEURAL_DATA_DIR", HERE / "saved"))
OLLAMA = os.environ.get("OLLAMA_HOST_URL", "http://127.0.0.1:11434").rstrip("/")
WIN = os.name == "nt"
QUIET = {"creationflags": 0x08000000} if WIN else {}
APART = {"creationflags": 0x08000000 | 0x200} if WIN else {"start_new_session": True}   # Ctrl+C here doesn't reach it


def _find(name, *places):
    return shutil.which(name) or next((p for p in map(os.path.expandvars, places) if os.path.isfile(p)), None)


def ollama_exe():
    return _find("ollama", r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe", r"%ProgramFiles%\Ollama\ollama.exe",
                 "/Applications/Ollama.app/Contents/Resources/ollama", "/usr/local/bin/ollama")


def docker_exe():
    return _find("docker", r"%ProgramFiles%\Docker\Docker\resources\bin\docker.exe",
                 r"%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin\docker.exe",
                 "/Applications/Docker.app/Contents/Resources/bin/docker")


def ollama_up():
    try:
        with urllib.request.urlopen(OLLAMA + "/api/version", timeout=2):
            return True
    except OSError:
        return False


def _docker(*args, timeout=30):
    exe = docker_exe()
    env = {**os.environ, "PATH": os.path.dirname(exe) + os.pathsep + os.environ.get("PATH", "")}
    try:
        return subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, env=env, stdin=subprocess.DEVNULL, **QUIET)
    except (OSError, subprocess.TimeoutExpired):
        return subprocess.CompletedProcess(args, 1, "", "")


def docker_up():
    return _docker("version", "--format", "{{.Server.Version}}", timeout=10).returncode == 0


class Services:
    """What this run started. Written down, so the watcher can end it."""

    def __init__(self):
        self.note = SAVE / f"running-{os.getpid()}.json"
        self.mine, self.procs = {"pids": [], "docker": False}, []
        SAVE.mkdir(parents=True, exist_ok=True)
        self._write()
        # Its own hidden console, so closing the terminal can't take it down. (Not "detached": a venv's python
        # would then open a black window of its own.)
        # The watcher reads from this pipe. It ends the moment this program does, however that happens.
        self.watcher = subprocess.Popen([sys.executable, str(HERE / "services.py"), "--after", str(self.note)],
                         stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=HERE, **APART)

    def _write(self):
        tmp = self.note.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.mine), encoding="utf-8")
        os.replace(tmp, self.note)

    def own(self, proc):
        self.procs = [p for p in self.procs if p.poll() is None] + [proc]     # (ones that ended are forgotten)
        self.mine["pids"] = [p.pid for p in self.procs]
        self._write()

    def start_ollama(self, wait=20):
        """Says how it went, in a few words."""
        if ollama_up():
            return "already on"
        exe = ollama_exe()
        if not exe:
            return "not installed (ollama.com)"
        with open(SAVE / "ollama.log", "w", encoding="utf-8") as log:
            p = subprocess.Popen([exe, "serve"], stdin=subprocess.DEVNULL, stdout=log, stderr=log, **APART)
        self.own(p)
        end = time.time() + wait
        while time.time() < end:
            if ollama_up():
                return "on"
            if p.poll() is not None:
                return "didn't start. Look in saved/ollama.log"
            time.sleep(0.3)
        return "still starting"

    def start_docker(self):
        if not docker_exe() or os.environ.get("NEURAL_DOCKER") == "0":
            return "Docker isn't installed, so there's no VM"
        if docker_up():
            return "ready"
        if not (WIN or sys.platform == "darwin"):
            return "Docker is off"
        self.mine["docker"] = True          # before it starts, in case the window is closed meanwhile
        self._write()
        import threading
        up = threading.Event()

        def tidy():                         # no Docker window in the way
            import window
            end = time.time() + 90
            while time.time() < end and not window.close_docker_window():
                time.sleep(0.5)
                if up.is_set():
                    end = min(end, time.time() + 15)
                    up.clear()
        if WIN:
            threading.Thread(target=tidy, daemon=True).start()
        r = _docker("desktop", "start", timeout=240)
        up.set()
        return "ready" if r.returncode == 0 or docker_up() else "Docker didn't start. Open Docker Desktop once to see why"


# ---------- the watcher ----------

def end_all(note):
    try:
        mine = json.loads(Path(note).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if WIN:
        import window
        window.close_windows()
    for pid in mine.get("pids", []):
        if WIN:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, **QUIET)
        else:
            try:
                os.killpg(pid, signal.SIGTERM)
            except OSError:
                pass
    if docker_exe():
        _docker("rm", "-f", "neural-box", timeout=60)
        # Leave Docker on when we didn't start it, or when something else is using it now.
        if mine.get("docker") and not _docker("ps", "-q").stdout.strip():
            _docker("desktop", "stop", timeout=120)
    Path(note).unlink(missing_ok=True)


if __name__ == "__main__" and sys.argv[1:2] == ["--after"]:
    sys.stdin.buffer.read()             # waits here until Neural's terminal is gone
    end_all(sys.argv[2])
