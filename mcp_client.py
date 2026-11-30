"""
Neural as an MCP client: connect MCP servers (the same kind Claude Desktop
uses) and run their tools from Neural's 🔌 Tools panel.

Servers are saved in saved/mcp.json, in the same format as Claude Desktop:
  {"mcpServers": {"name": {"command": "npx", "args": ["-y", "some-mcp-server"], "env": {}}}}
"""

import json
import os
import shlex
import subprocess
import sys
import threading
import time

from config import BASE_DIR, SAVE_DIR

CONFIG_FILE = SAVE_DIR / "mcp.json"
PROTOCOL_VERSION = "2025-06-18"


class MCPError(Exception):
    pass


class Connection:
    """One running MCP server, talked to over stdin/stdout."""

    def __init__(self, name, spec):
        self.name, self.spec = name, spec
        self.proc, self.tools, self.error = None, [], None
        self.next_id, self.pending, self.lock = 1, {}, threading.Lock()
        self.stderr_tail = []

    def start(self):
        cmd = [self.spec["command"]] + list(self.spec.get("args", []))
        env = {**os.environ, **(self.spec.get("env") or {})}
        try:
            self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                         errors="replace", bufsize=1, cwd=BASE_DIR, env=env)
        except (OSError, ValueError) as e:
            raise MCPError(f"Couldn't start {cmd[0]}: {e}")
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._read_err, daemon=True).start()
        self.request("initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                    "clientInfo": {"name": "neural", "version": "1.0.0"}}, timeout=60)
        self.notify("notifications/initialized")
        self.tools = self.request("tools/list", {}).get("tools", [])

    def _read(self):
        for line in self.proc.stdout:
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "id" in msg and msg["id"] in self.pending:
                slot = self.pending[msg["id"]]
                slot["reply"] = msg
                slot["event"].set()
        for slot in list(self.pending.values()):  # server exited
            slot["event"].set()

    def _read_err(self):
        for line in self.proc.stderr:
            self.stderr_tail = (self.stderr_tail + [line.rstrip()])[-5:]

    def notify(self, method, params=None):
        self._send({"jsonrpc": "2.0", "method": method, **({"params": params} if params else {})})

    def request(self, method, params, timeout=120):
        with self.lock:
            mid, self.next_id = self.next_id, self.next_id + 1
        slot = {"event": threading.Event(), "reply": None}
        self.pending[mid] = slot
        self._send({"jsonrpc": "2.0", "id": mid, "method": method, "params": params})
        ok = slot["event"].wait(timeout)
        self.pending.pop(mid, None)
        reply = slot["reply"]
        if not ok:
            raise MCPError(f"{self.name} didn't answer in time.")
        if reply is None:
            raise MCPError(f"{self.name} stopped. " + " ".join(self.stderr_tail[-2:]))
        if "error" in reply:
            raise MCPError(reply["error"].get("message", "Tool error"))
        return reply.get("result", {})

    def _send(self, msg):
        if not self.proc or self.proc.poll() is not None:
            raise MCPError(f"{self.name} isn't running.")
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def stop(self):
        if self.alive():
            self.proc.terminate()


class MCPManager:
    def __init__(self):
        self.conns = {}

    def config(self):
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8")).get("mcpServers", {})
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def _save(self, servers):
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps({"mcpServers": servers}, indent=2), encoding="utf-8")

    def add(self, name, command, args="", env=None):
        name = "".join(c for c in name.strip() if c.isalnum() or c in "-_") or "server"
        servers = self.config()
        servers[name] = {"command": command.strip(),
                         "args": shlex.split(args) if isinstance(args, str) else list(args),
                         "env": env or {}}
        self._save(servers)
        self.disconnect(name)
        return name

    def remove(self, name):
        servers = self.config()
        servers.pop(name, None)
        self._save(servers)
        self.disconnect(name)

    def disconnect(self, name):
        conn = self.conns.pop(name, None)
        if conn:
            conn.stop()

    def connect(self, name):
        conn = self.conns.get(name)
        if conn and conn.alive():
            return conn
        spec = self.config().get(name)
        if not spec:
            raise MCPError(f"No server named {name}.")
        conn = Connection(name, spec)
        self.conns[name] = conn
        try:
            conn.start()
        except MCPError as e:
            conn.error = str(e)
            conn.stop()
            raise
        return conn

    def status(self):
        out = []
        for name, spec in self.config().items():
            try:
                conn = self.connect(name)
                out.append({"name": name, "ok": True, "tools": conn.tools, "spec": spec})
            except MCPError as e:
                out.append({"name": name, "ok": False, "error": str(e), "tools": [], "spec": spec})
        return out

    def call(self, server, tool, arguments):
        result = self.connect(server).request("tools/call", {"name": tool, "arguments": arguments or {}})
        parts = []
        for item in result.get("content", []):
            if item.get("type") == "text":
                parts.append(item["text"])
            elif item.get("type") == "image":
                parts.append("[image]")
            else:
                parts.append(json.dumps(item)[:2000])
        if not parts and "structuredContent" in result:
            parts.append(json.dumps(result["structuredContent"], indent=2)[:4000])
        return "\n".join(parts) or "(the tool returned nothing)", bool(result.get("isError"))


def neural_server_spec():
    """How other apps (like Claude Desktop) can start Neural as an MCP server."""
    return {"command": sys.executable, "args": [str(BASE_DIR / "mcp_server.py")]}
