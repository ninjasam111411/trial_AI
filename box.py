"""🧪 The VM (test box): a small sealed Linux computer inside this one, where Neural can try things.

It's a Docker container with its own desktop. Inside, Neural can write files, run code, open windows and break
things, and you can watch and use it from the Terminal page. It can't see your files, can't use the internet or
your home network, and can't use more than 3 GB of memory. Turning it off or pressing Reset wipes it.

It needs Docker Desktop (free for personal use), which you install once.
"""

import os
import platform
import shutil
import subprocess
import threading
import time

NAME, IMAGE, OLD = "neural-box", "neural-box:2", "neural-box:1"
OUTPUT_CHARS = 20000
QUIET = {"creationflags": 0x08000000} if os.name == "nt" else {}  # no black window popping up on Windows

DOCKERFILE = r"""
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      curl git nodejs npm gcc g++ make less nano procps unzip \
      tigervnc-standalone-server openbox xterm x11-xserver-utils fonts-dejavu-core tk
# Nice to have. One that's missing or renamed shouldn't stop the setup.
RUN for p in tint2 pcmanfm mousepad chromium; do apt-get install -y --no-install-recommends $p || echo "skipped $p"; done; \
    rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir numpy pandas matplotlib pillow flask requests beautifulsoup4 pytest pygame-ce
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
    "--memory", "3g", "--memory-swap", "3g", "--cpus", "2", "--pids-limit", "512",
    "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", "1000:1000",
    "--read-only",                             # only these three folders can be written, and they're memory
    "--tmpfs", "/work:rw,exec,size=1g,mode=1777", "--tmpfs", "/tmp:rw,exec,size=512m,mode=1777",
    "--tmpfs", "/home/neural:rw,exec,size=256m,mode=1777", "--shm-size", "256m",
    "--env", "HOME=/home/neural", "--env", "DISPLAY=:1", "--workdir", "/work", "--hostname", "vm", "--init"]

# What the VM does when it turns on: a desktop that only listens on a file inside the VM, never on a network.
DESKTOP = r"""
touch /tmp/ai.log; mkdir -p /tmp/.X11-unix "$HOME/.config/openbox"
if command -v Xvnc >/dev/null; then
  Xvnc :1 -geometry 1280x800 -depth 24 -rfbport -1 -rfbunixpath /tmp/screen.sock -SecurityTypes None \
       -AlwaysShared -AcceptSetDesktopSize >/tmp/screen.log 2>&1 &
  for i in $(seq 100); do [ -S /tmp/screen.sock ] && break; sleep 0.1; done
  cat > /tmp/web <<'W'
#!/bin/sh
exec chromium --no-sandbox --disable-gpu --no-first-run --user-data-dir=/tmp/webdata "${1:-http://localhost:5000}"
W
  chmod +x /tmp/web
  cat > "$HOME/.config/openbox/menu.xml" <<'M'
<openbox_menu xmlns="http://openbox.org/"><menu id="root-menu" label="VM">
<item label="Terminal"><action name="Execute"><command>/tmp/term</command></action></item>
<item label="Files"><action name="Execute"><command>pcmanfm /work</command></action></item>
<item label="Web browser"><action name="Execute"><command>/tmp/web</command></action></item>
</menu></openbox_menu>
M
  cat > /tmp/term <<'X'
#!/bin/sh
exec xterm -bg '#131417' -fg '#ECEDEE' -fa 'DejaVu Sans Mono' -fs 11 +sb "$@"
X
  chmod +x /tmp/term
  xsetroot -solid '#23262B' 2>/dev/null
  openbox >/dev/null 2>&1 &
  { for c in 0:131417 5:212327 5:3A3E45; do
      printf 'rounded = %s\nborder_width = 0\nbackground_color = #%s 100\n' "${c%%:*}" "${c#*:}"; done
    printf 'panel_items = PPPTC\npanel_size = 100%% 36\npanel_background_id = 1\npanel_position = bottom center horizontal\n'
    printf 'taskbar_mode = single_desktop\ntask_font = DejaVu Sans 10\ntask_maximum_size = 220 32\ntask_text = 1\ntask_icon = 0\n'
    printf 'task_padding = 10 2 6\ntask_font_color = #ECEDEE 100\ntask_background_id = 2\ntask_active_background_id = 3\n'
    printf 'time1_format = %%H:%%M\ntime1_font = DejaVu Sans 10\nclock_font_color = #A0A4AB 100\nclock_padding = 12 0\n'
    for b in 'Terminal|/tmp/term' 'Files|pcmanfm /work' 'Web|/tmp/web'; do
      printf 'button = new\nbutton_text = %s\nbutton_lclick_command = %s\nbutton_font = DejaVu Sans 10\n' "${b%%|*}" "${b#*|}"
      printf 'button_font_color = #ECEDEE 100\nbutton_padding = 12 4\nbutton_background_id = 2\n'; done; } > /tmp/tint2rc
  command -v tint2 >/dev/null && tint2 -c /tmp/tint2rc >/dev/null 2>&1 &
  sleep 0.5
  /tmp/term -T "What Neural is doing" -geometry 84x26+24+24 -e tail -n 200 -F /tmp/ai.log &
fi
exec sleep infinity
"""

# Carries the VM's screen out through Docker's own pipe, because the VM has no network.
BRIDGE = r"""
import os, socket, sys, threading, time
s = socket.socket(socket.AF_UNIX)
for i in range(100):
    try: s.connect('/tmp/screen.sock'); break
    except OSError: time.sleep(0.1)
else: sys.exit(1)
def up():
    while True:
        d = os.read(0, 65536)
        if not d: os._exit(0)
        s.sendall(d)
threading.Thread(target=up, daemon=True).start()
while True:
    d = s.recv(65536)
    if not d: break
    while d: d = d[os.write(1, d):]
"""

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
        return {"state": "building", "help": "Setting up the VM. This happens once.", "log": job["log"][-6:]}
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
            return {"state": "not_built", "help": job["error"] or (
                "The VM has its own screen now. Set it up once more to get it (about 1.5 GB)."
                if _docker("image", "inspect", OLD).returncode == 0 else "Docker is ready. Set up the VM (about 1.5 GB, once)."),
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
            _docker("rm", "-f", NAME)
            start()
            _docker("rmi", OLD, timeout=120)   # the version without a screen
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
        r = _docker("run", "-d", "--name", NAME, *RUN_FLAGS, IMAGE, "bash", "-c", DESKTOP, timeout=60)
        if r.returncode:
            raise BoxError("The VM didn't start: " + r.stderr.strip()[-300:])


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


def put(name, data):
    """Save a file from this computer into /work."""
    start()
    r = subprocess.run([engine(), "exec", "-i", NAME, "bash", "-c", 'cat > "/work/$1"', "_", os.path.basename(name)],
                       input=data, capture_output=True, timeout=120, env=_env(), **QUIET)
    if r.returncode:
        raise BoxError("The file didn't fit in the VM." if b"space" in r.stderr else "The file couldn't be saved in the VM.")


def files():
    """[{name, size}] in /work, newest first."""
    out = _docker("exec", NAME, "find", "/work", "-type", "f", "-not", "-path", "*/.*", "-not", "-path", "*/__pycache__/*",
                  "-printf", r"%T@\t%s\t%P\0").stdout
    rows = sorted((r.split("\t", 2) for r in out.split("\0") if r.count("\t") >= 2), key=lambda r: -float(r[0]))
    return [{"name": n, "size": int(s)} for _, s, n in rows[:200]]


def fetch(name, most=200_000_000):
    """A file's bytes, in pieces."""
    p = subprocess.Popen([engine(), "exec", NAME, "cat", "--", "/work/" + name.lstrip("/")], stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=_env(), **QUIET)
    try:
        while most > 0 and (part := p.stdout.read(65536)):
            most -= len(part)
            yield part
    finally:
        p.kill()
        p.wait()


def screen():
    """A running link to the VM's screen: bytes in on stdin, bytes out on stdout."""
    start()
    return subprocess.Popen([engine(), "exec", "-i", NAME, "python3", "-u", "-c", BRIDGE], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0, env=_env(), **QUIET)


def shell_command():
    """What the Terminal page starts to give you a prompt inside the VM."""
    start()
    return [engine(), "exec", "-it", "-e", "TERM=xterm-256color", NAME, "bash"]


# ---------- for AI models ----------

TOOLS = [
    {"name": "box_run", "description": "Run a bash command in the test box, a sealed Linux computer with Python, Node, gcc, git, "
     "pytest and luau. It has no internet. Files are in /work. Send servers to the background with their output in a file: "
     "python app.py > log.txt 2>&1 & . The VM has a desktop the person is watching: tkinter and pygame windows show up there "
     "when you start them in the background, and /tmp/web http://localhost:5000 & opens a page in its browser.",
     "inputSchema": {"type": "object", "properties": {
         "command": {"type": "string", "description": "The bash command."},
         "seconds": {"type": "integer", "description": "Stop it after this long. Default 60, most 300."}}, "required": ["command"]}},
    {"name": "box_write", "description": "Write a whole text file in the test box.",
     "inputSchema": {"type": "object", "properties": {
         "path": {"type": "string", "description": "Like app.py or tests/test_app.py"},
         "content": {"type": "string", "description": "The whole file."}}, "required": ["path", "content"]}}]


SHOW = r'''printf "\033[1;34m$\033[0m %s\n" "$1" >> /tmp/ai.log; bash -c "$1" 2>&1 | tee -a /tmp/ai.log; exit ${PIPESTATUS[0]}'''


def call_tool(name, args):
    """(text, is_error) for one of the tools above."""
    try:
        if name == "box_write":
            if not args.get("path"):
                return "path is missing.", True
            out, code = write(args["path"], str(args.get("content", "")))
            if not code:
                run("", 10, None, ["bash", "-c", r'printf "\033[1;32mwrote\033[0m %s\n" "$1" >> /tmp/ai.log', "_", str(args["path"])])
            return (out or f"Wrote {args['path']}"), code != 0
        if not str(args.get("command", "")).strip():
            return "command is missing.", True
        try:
            seconds = int(args.get("seconds") or 60)
        except (TypeError, ValueError):
            seconds = 60
        # What it types and gets back also shows in the "What Neural is doing" window on the VM's desktop.
        out, code = run("", seconds, None, ["bash", "-c", SHOW, "_", str(args["command"])])
        return f"{out.strip() or '(no output)'}\n(exit code {code})", code != 0
    except BoxError as e:
        return str(e), True
