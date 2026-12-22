"""🧪 The test box: a small sealed Linux computer inside this one, where Neural can try things.

It's a Docker container. Inside, Neural can write files, run code and break things. It can't see your
files, can't use the internet or your home network, and can't use more than 2 GB of memory. Everything
in it is wiped when you turn it off or press Reset.

It needs Docker Desktop (free for personal use), which you install once.
"""

import os
import platform
import shutil
import subprocess
import threading
import time

NAME, IMAGE = "neural-box", "neural-box:1"
OUTPUT_CHARS = 20000
QUIET = {"creationflags": 0x08000000} if os.name == "nt" else {}  # no black window popping up on Windows

DOCKERFILE = r"""
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      curl git nodejs npm gcc g++ make less nano procps unzip && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir numpy pandas matplotlib pillow flask requests beautifulsoup4 pytest
# Luau checks Roblox scripts for typing mistakes.
RUN if [ "$(uname -m)" = x86_64 ]; then \
      curl -fsSL https://github.com/luau-lang/luau/releases/latest/download/luau-ubuntu.zip -o /tmp/l.zip \
      && unzip -q /tmp/l.zip -d /usr/local/bin && chmod 755 /usr/local/bin/luau* ; rm -f /tmp/l.zip ; fi ; true
RUN useradd -m -u 1000 neural
USER neural
WORKDIR /work
"""

RUN_FLAGS = [
    "--network", "none",                       # no internet, no home network, no way back to this computer
    "--memory", "2g", "--memory-swap", "2g", "--cpus", "2", "--pids-limit", "256",
    "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", "1000:1000",
    "--read-only",                             # only these three folders can be written, and they're memory
    "--tmpfs", "/work:rw,exec,size=1g,mode=1777", "--tmpfs", "/tmp:rw,exec,size=256m,mode=1777",
    "--tmpfs", "/home/neural:rw,exec,size=256m,mode=1777",
    "--env", "HOME=/home/neural", "--workdir", "/work", "--hostname", "test-box", "--init"]

_lock = threading.Lock()
job = {"running": False, "log": [], "error": ""}


class BoxError(Exception):
    """Something the person can fix. The message says how."""


def engine():
    """The docker program, or None."""
    found = shutil.which("docker")
    if found:
        return found
    for p in (os.path.expandvars(r"%ProgramFiles%\Docker\Docker\resources\bin\docker.exe"),
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin\docker.exe"),
              "/Applications/Docker.app/Contents/Resources/bin/docker", "/usr/local/bin/docker"):
        if os.path.isfile(p):
            return p
    return None


def _env():
    """Docker's own helper programs (like docker-credential-desktop) sit next to it. Windows only tells programs
    started after the install where that is, so add the folder ourselves."""
    here = os.path.dirname(engine() or "")
    return {**os.environ, "PATH": here + os.pathsep + os.environ.get("PATH", "")} if here else dict(os.environ)


def _docker(*args, timeout=30, **kw):
    exe = engine()
    if not exe:
        raise BoxError("Docker isn't installed.")
    try:
        return subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, env=_env(), **QUIET, **kw)
    except subprocess.TimeoutExpired:
        raise BoxError("Docker didn't answer. Restart Docker Desktop, then try again.") from None
    except OSError as e:
        raise BoxError(f"Docker couldn't start: {e}") from None


def status():
    """{state, help}: no_docker, docker_off, building, not_built, off or on."""
    if job["running"]:
        return {"state": "building", "help": "Setting up the test box. This happens once.", "log": job["log"][-6:]}
    if not engine():
        how = {"Windows": "Install Docker Desktop from docker.com, restart the computer, open Docker Desktop once.",
               "Darwin": "Install Docker Desktop for Mac from docker.com, then open it once."}
        return {"state": "no_docker", "help": how.get(platform.system(), "Install Docker, then start it.")}
    try:
        if _docker("version", "--format", "{{.Server.Version}}", timeout=8).returncode:
            return {"state": "docker_off", "help": "Open Docker Desktop and wait until it says it's running."}
        on = _docker("inspect", "-f", "{{.State.Running}}", NAME).stdout.strip() == "true"
        if on:
            return {"state": "on", "help": ""}
        if _docker("image", "inspect", IMAGE).returncode:
            return {"state": "not_built", "help": job["error"] or "Docker is ready. Set up the test box (about 1 GB, once).",
                    "failed": bool(job["error"])}
        return {"state": "off", "help": ""}
    except BoxError as e:
        return {"state": "docker_off", "help": str(e)}


def setup():
    """Build the box in the background."""
    with _lock:
        if job["running"]:
            return
        job.update(running=True, log=["Starting"], error="")

    def work():
        try:
            p = subprocess.Popen([engine(), "build", "--progress", "plain", "-t", IMAGE, "-"], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                 errors="replace", env=_env(), **QUIET)
            p.stdin.write(DOCKERFILE)
            p.stdin.close()
            for line in p.stdout:
                if line.strip():
                    job["log"] = (job["log"] + [line.strip()[:200]])[-40:]
            if p.wait():
                raise BoxError("Setup didn't finish: " + " ".join(job["log"][-2:])[-300:])
            start()
        except (BoxError, OSError, TypeError) as e:
            job["error"] = str(e)
        finally:
            job["running"] = False
    threading.Thread(target=work, daemon=True).start()


def start():
    """Turn the box on. Does nothing when it's on already."""
    with _lock:
        st = _docker("inspect", "-f", "{{.State.Running}}", NAME)
        if st.stdout.strip() == "true":
            return
        if st.returncode == 0:
            _docker("rm", "-f", NAME)
        r = _docker("run", "-d", "--name", NAME, *RUN_FLAGS, IMAGE, "sleep", "infinity", timeout=60)
        if r.returncode:
            raise BoxError("The test box didn't start: " + r.stderr.strip()[-300:])


def stop():
    with _lock:
        _docker("rm", "-f", NAME, timeout=60)


def reset():
    stop()
    start()


def ready():
    """Turn it on if it's set up. True when it can be used."""
    s = status()["state"]
    if s == "off":
        try:
            start()
        except BoxError:
            return False
        return True
    return s == "on"


def run(command, seconds=60, stdin=None, argv=None):
    """Run a command in the box: (output, exit code). Long output keeps its start and end."""
    seconds = max(1, min(int(seconds or 60), 300))
    start()
    cmd = [engine(), "exec", "-i", NAME, "timeout", "-k", "2", str(seconds), *(argv or ["bash", "-c", command])]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=_env(), **QUIET)
    head, tail, size = bytearray(), bytearray(), [0]

    def feed():
        try:
            p.stdin.write((stdin or "").encode("utf-8"))
            p.stdin.close()
        except OSError:
            pass

    def read():
        while True:
            part = p.stdout.read1(65536)
            if not part:
                return
            size[0] += len(part)
            room = OUTPUT_CHARS // 2 - len(head)
            head.extend(part[:max(room, 0)])
            tail.extend(part[max(room, 0):])
            del tail[:-OUTPUT_CHARS // 2]
    threads = [threading.Thread(target=f, daemon=True) for f in (feed, read)]
    for t in threads:
        t.start()
    end = time.time() + seconds + 8
    try:
        while p.poll() is None and time.time() < end:
            time.sleep(0.05)
    finally:                                   # (also when Ctrl+C lands here)
        if p.poll() is None:
            p.kill()
    threads[1].join(2)
    text = head.decode("utf-8", "replace")
    if size[0] > OUTPUT_CHARS:
        text += "\n... (middle left out) ...\n"
    text += tail.decode("utf-8", "replace")
    code = p.poll()
    if code in (124, 137, None, -9):
        text += f"\n(stopped after {seconds} seconds)"
    return text, 124 if code is None else code


def write(path, content):
    """Write a text file in the box. Relative paths go in /work."""
    return run("", 30, content, ["bash", "-c", 'mkdir -p -- "$(dirname -- "$1")" && cat > "$1"', "_", str(path)])


def shell_command():
    """What the Terminal page starts to give you a prompt inside the box."""
    start()
    return [engine(), "exec", "-it", "-e", "TERM=xterm-256color", NAME, "bash"]


# ---------- for AI models ----------

TOOLS = [
    {"name": "box_run", "description": "Run a bash command in the test box, a sealed Linux computer with Python, Node, gcc, git, "
     "pytest and luau. It has no internet. Files are in /work. Send servers to the background with their output in a file: "
     "python app.py > log.txt 2>&1 &",
     "inputSchema": {"type": "object", "properties": {
         "command": {"type": "string", "description": "The bash command."},
         "seconds": {"type": "integer", "description": "Stop it after this long. Default 60, most 300."}}, "required": ["command"]}},
    {"name": "box_write", "description": "Write a whole text file in the test box.",
     "inputSchema": {"type": "object", "properties": {
         "path": {"type": "string", "description": "Like app.py or tests/test_app.py"},
         "content": {"type": "string", "description": "The whole file."}}, "required": ["path", "content"]}}]


def call_tool(name, args):
    """(text, is_error) for one of the tools above."""
    try:
        if name == "box_write":
            if not args.get("path"):
                return "path is missing.", True
            out, code = write(args["path"], str(args.get("content", "")))
            return (out or f"Wrote {args['path']}"), code != 0
        if not str(args.get("command", "")).strip():
            return "command is missing.", True
        try:
            seconds = int(args.get("seconds") or 60)
        except (TypeError, ValueError):
            seconds = 60
        out, code = run(str(args["command"]), seconds)
        return f"{out.strip() or '(no output)'}\n(exit code {code})", code != 0
    except BoxError as e:
        return str(e), True
