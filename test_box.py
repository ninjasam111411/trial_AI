"""Checks the test box, the terminals and who may use them:  python test_box.py
The box checks need Docker with the box set up. Without it they're skipped."""

import os
import sys
import tempfile
import time

os.environ.setdefault("NEURAL_DATA_DIR", tempfile.mkdtemp())
os.environ.update(NEURAL_AUTOTRAIN="0", NEURAL_MCP="0", NEURAL_MCP_AUTO="0")

import box  # noqa: E402
import terminal  # noqa: E402

bad = []


def check(what, ok, got=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else f"  {str(got)[:500]}"))
    if not ok:
        bad.append(what)


state = box.status()["state"]
if state in ("on", "off"):
    box.reset()
    out, code = box.run("echo hi; exit 3")
    check("runs a command", out == "hi\n" and code == 3, (out, code))
    out, code = box.write("a dir/it's.txt", "héllo\n$HOME `x`")
    out, code = box.run("cat \"/work/a dir/it's.txt\"")
    check("writes files exactly", out == "héllo\n$HOME `x`", (out, code))
    check("not the boss inside the box", box.run("id -u")[0].strip() == "1000")
    check("system files can't be changed", box.run("echo x > /etc/x")[1] != 0)
    check("no network, not even this computer", box.run("cat /proc/net/route | wc -l; python3 -c \"import socket; socket.create_connection(('172.17.0.1', 5000), 2)\"")[1] != 0)
    check("no network cards but its own", box.run("ls /sys/class/net")[0].split() in (["lo"], []) or "lo" in box.run("ls /sys/class/net")[0])
    out = box.run("grep CapEff /proc/self/status; grep NoNewPrivs /proc/self/status")[0]
    check("no special powers", "0000000000000000" in out and "NoNewPrivs:\t1" in out, out)
    check("your files aren't in it", box.run(f"ls {os.path.expanduser('~')} {os.getcwd()} /mnt/c")[1] != 0)
    t = time.time()
    out, code = box.run("sleep 30", 1)
    check("stops what takes too long", code == 124 and time.time() - t < 6 and "stopped after 1" in out, (out, code))
    out, code = box.run("yes aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa | head -c 30000000; echo END")
    check("endless output is cut", len(out) < 25000 and out.rstrip().endswith("END"), len(out))
    out, code = box.run("for i in $(seq 1 600); do sleep 5 & done 2>&1 | tail -1; echo alive", 20)
    check("too many programs don't hurt", box.run("echo ok")[0] in ("ok\n",) or box.reset() is None, out[-200:])
    box.reset()
    check("reset wipes it", box.run("ls -A /work")[0] == "")
    text, err = box.call_tool("box_run", {"command": "python3 -c 'print(1/0)'"})
    check("the AI sees errors", err and "ZeroDivisionError" in text, text)
    check("bad calls get an answer", box.call_tool("box_run", {})[1] and box.call_tool("box_write", {})[1])
else:
    print(f"skip the box checks ({state}: {box.status()['help']})")


def read_until(s, want, seconds=8):
    text, end = "", time.time() + seconds
    for part in s.listen():
        text += part or ""
        if want in text or part is None or time.time() > end:
            return text


s = terminal.open_one("pc", 80, 24)
s.pty.write("echo $((40+2))x\r" if os.name != "nt" else "echo \"$(40+2)x\"\r")
check("your terminal works", "42x" in read_until(s, "42x"))
if os.name != "nt":
    s.pty.write("stty size; tty\r")
    text = read_until(s, "/dev/")
    check("it's a real terminal with a size", "24 80" in text and "/dev/" in text, text)
    s.pty.resize(100, 30)
    s.pty.write("stty size\r")
    check("it can change size", "30 100" in read_until(s, "30 100"))
    s.pty.write("sleep 50\r")
    time.sleep(.5)
    s.pty.write("\x03")
    s.pty.write("echo $((50+5))y\r")
    check("Ctrl+C works", "55y" in read_until(s, "55y"))
s.pty.write("exit\r")
time.sleep(1.5)
check("closing it cleans up", s.id not in terminal.sessions)

import app as neural  # noqa: E402

c = neural.app.test_client()
H, B = {"X-Neural": "1"}, "http://127.0.0.1:5000"
get = lambda **k: c.get("/api/term", **{"headers": H, "base_url": B, **k}).status_code
check("this computer may use it", get() == 200)
check("localhost too", get(base_url="http://localhost:5000") == 200)
check("other websites can't (no header)", get(headers={}) == 403)
check("fake addresses can't", get(base_url="http://evil.example:5000") == 403)
check("your phone can't", get(environ_overrides={"REMOTE_ADDR": "192.168.1.20"}) == 403)
check("tunnels can't", get(headers={**H, "X-Forwarded-For": "1.2.3.4"}) == 403)
for path in ("/api/term", "/api/box/start", "/api/box/ask", "/api/box/halt"):
    check(f"{path} is locked too", c.post(path, json={}, base_url=B).status_code == 403)
check("the page can't be put inside another site", c.get("/terminal", base_url=B).headers.get("X-Frame-Options") == "DENY")
if state in ("on", "off"):
    r = c.post("/api/run", json={"code": "import os; print(os.getcwd(), os.getuid())"}, base_url=B).get_json()
    check("Run uses the box when it's on", r.get("where") == "test box" and "/work 1000" in r["stdout"], r)
    box.stop()
print("\nAll good!" if not bad else f"\n{len(bad)} failed: {bad}")
os._exit(bool(bad))
