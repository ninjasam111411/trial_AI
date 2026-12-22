"""Checks neural_cli.py with a pretend Ollama and a pretend Roblox Studio. No downloads:  python test_cli.py"""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FAKE_STUDIO = r'''
import json, sys
scripts, playing, log = {}, False, ["old: ServerScriptService.Old:3: attempt to index nil"]
def tool(name, props, req): return {"name": name, "description": name, "inputSchema": {"type": "object", "properties": {**props, "studio_id": {"type": "string"}}, "required": req + ["studio_id"]}}
S, DM = {"type": "string"}, {"type": "string", "enum": ["Edit", "Client", "Server"]}
TOOLS = [{"name": "list_roblox_studios", "inputSchema": {"type": "object", "properties": {}}},
  tool("search_game_tree", {"datamodel_type": DM}, ["datamodel_type"]),
  tool("multi_edit", {"file_path": S, "className": S, "edits": {"type": "array"}, "datamodel_type": {"type": "string", "enum": ["Edit"]}}, ["file_path", "edits", "datamodel_type"]),
  tool("execute_luau", {"code": S, "datamodel_type": DM}, ["code", "datamodel_type"]),
  tool("start_stop_play", {"is_start": {"type": "boolean"}}, ["is_start"]), tool("get_console_output", {}, []), tool("save_place", {}, [])]
def run(n, a):
    global playing
    if n == "list_roblox_studios": return json.dumps({"studios": [{"id": "s1", "name": "Coin Game"}]}), False
    if a.get("studio_id") != "s1": return "bad studio_id", True
    if n == "multi_edit":
        if playing: return "can't edit while playing", True
        assert a["datamodel_type"] == "Edit"
        for e in a["edits"]: scripts[a["file_path"]] = scripts.get(a["file_path"], "").replace(e["old_string"], e["new_string"]) if e["old_string"] else e["new_string"]
        return "edited", False
    if n == "start_stop_play":
        playing = a["is_start"]
        if playing: log.append("ServerScriptService.Coin:1: attempt to call a nil value" if any("BUG" in s for s in scripts.values()) else "Coin ready")
        return "ok", False
    if n == "get_console_output": return "\n".join(log), False
    if n == "execute_luau": open(sys.argv[1], "a").write(a["code"] + "\n"); return "ran", False
    return json.dumps(sorted(scripts)), False
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    if m["method"] == "tools/list": r = {"tools": TOOLS}
    elif m["method"] == "tools/call":
        t, e = run(m["params"]["name"], m["params"]["arguments"]); r = {"content": [{"type": "text", "text": t}], "isError": e}
    else: r = {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "fake"}}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
'''

REPLIES, SENT = [], []


class FakeOllama(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _json(self, d):
        self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(d).encode())

    def do_GET(self):
        self._json({"models": [{"name": "old-chat:1b", "size": 1e9}, {"name": "qwen3.5:9b", "size": 6e9}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            return self._json({"capabilities": ["completion"] + (["tools", "thinking"] if "qwen3" in body["model"] else [])})
        SENT.append(body)
        rep = REPLIES.pop(0) if REPLIES else {"content": "Done."}
        self.send_response(200); self.end_headers()
        for d in ({"message": {"role": "assistant", "content": "", **rep}}, {"message": {"content": ""}, "done": True, "done_reason": rep.get("why", "stop")}):
            self.wfile.write((json.dumps(d) + "\n").encode()); self.wfile.flush()


web = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
threading.Thread(target=web.serve_forever, daemon=True).start()
os.environ["OLLAMA_HOST_URL"] = f"http://127.0.0.1:{web.server_port}"
os.environ["NEURAL_PLAYTEST_SECONDS"] = "0.3"

import mcp_client  # noqa: E402
import neural_cli as cli  # noqa: E402

tmp = pathlib.Path(tempfile.mkdtemp())
(tmp / "studio.py").write_text(FAKE_STUDIO)
mcp_client.CONFIG_FILE, cli.PICK_FILE = tmp / "mcp.json", tmp / "terminal.json"
mcp_client.discover = lambda: {"Roblox_Studio": ({"command": sys.executable, "args": [str(tmp / "studio.py"), str(tmp / "ran.txt")]}, "test")}
bad = []


def check(what, ok, got=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else f"  {str(got)[:600]}"))
    if not ok:
        bad.append(what)


def call(name, **args):
    return {"function": {"name": name, "arguments": args}}


def go(agent, text, replies, answers=()):
    REPLIES[:], SENT[:] = replies, []
    answers = list(answers)
    asked = []
    cli.ask_line = lambda p: (asked.append(p), answers.pop(0) if answers else "n")[1]
    agent.run(text)
    return asked


model = cli.pick_model()
check("only models that can use tools", model["name"] == "qwen3.5:9b", model)
box = cli.Toolbox(mcp_client.MCPManager())
check("connects to Studio", box.connect() == [("Roblox_Studio", "")])
check("finds the open game", box.find_studio() == "s1")
sch = {t["function"]["name"]: t["function"]["parameters"] for t in box.schemas()}
check("hides studio_id from the model", all("studio_id" not in p["properties"] and "studio_id" not in p["required"] for p in sch.values()), sch)
check("leaves the rare tools out", "save_place" not in sch and "multi_edit" in sch, list(sch))

a = cli.Agent(box, model)
new = lambda code: call("multi_edit", file_path="game.ServerScriptService.Coin", className="Script", edits=[{"old_string": "", "new_string": code}])
asked = go(a, "make a coin", [{"thinking": "look first", "tool_calls": [call("search_game_tree")]},
                             {"tool_calls": [new("BUG()")]}, {"content": "Made it."},
                             {"tool_calls": [new("print('ok')")]}, {"content": "Fixed it."}])
said = json.dumps(SENT)
check("playtests, sees the error, fixes it", len(SENT) == 5 and "attempt to call a nil value" in said, len(SENT))
check("old errors aren't blamed on it", "attempt to index nil" not in said)
check("gives thinking back with the tool call", SENT[1]["messages"][2].get("thinking") == "look first", SENT[1]["messages"])
check("tool results carry the tool's name", SENT[1]["messages"][3]["tool_name"] == "search_game_tree")
check("everyday building doesn't ask", not asked, asked)
check("goes back to editing", not a.playing)

ran = lambda: (tmp / "ran.txt").read_text() if (tmp / "ran.txt").exists() else ""
asked = go(a, "clear it", [{"tool_calls": [call("execute_luau", code="workspace.Map:Destroy()")]}])
check("asks before deleting, and no means no", len(asked) == 1 and "Destroy" not in ran() and "said no" in json.dumps(SENT), asked)
asked = go(a, "clear it", [{"tool_calls": [call("execute_luau", code="workspace.Map:Destroy()", datamodel_type="Edit")]}], ["y"])
check("yes runs it", "Destroy" in ran())
check("table.remove isn't deleting", not cli.why_ask("Roblox_Studio", "execute_luau", {"code": "table.remove(t, 1)"}))
check("store assets ask", bool(cli.why_ask("Roblox_Studio", "insert_asset", {})))
check("other servers ask", bool(cli.why_ask("files", "write", {})))

go(a, "text call", [{"content": '```json\n{"name": "search_game_tree", "arguments": {}}\n```'}])
check("reads a tool call written as text", len(SENT) == 2 and SENT[1]["messages"][-1]["role"] == "tool")
check("a normal JSON answer isn't a call", not cli.calls_in_text('{"name": "Bob", "arguments": {}}', {"multi_edit"}))
go(a, "x", [{"tool_calls": [call("nope")]}])
check("unknown tool gets a clear answer", "There is no tool called nope" in json.dumps(SENT[-1]["messages"][-1]))
go(a, "loop", [{"tool_calls": [call("search_game_tree")]}] * 6)
check("stops repeating itself", "exact call 3 times" in json.dumps(SENT))
go(a, "i want to die", [{"content": "bad"}])
check("care message, no model", not SENT and "988" in a.messages[-1]["content"])

for i in range(40):
    a.messages += [{"role": "user", "content": f"job {i}"}, {"role": "assistant", "content": "", "tool_calls": [call("x", code="y" * 3000)]},
                   {"role": "tool", "tool_name": "x", "content": "z" * 5000}]
a.messages.append({"role": "user", "content": "last job"})
sent = a.fit(box.schemas())
check("long chats fit", len(json.dumps(sent)) < 40000 and sent[-1]["content"] == "last job" and sent[1]["role"] == "user", len(json.dumps(sent)))
a.messages = [{"role": "user", "content": "one big job"}]
for i in range(40):
    a.messages += [{"role": "assistant", "content": "", "tool_calls": [call("x", code="y" * 3000)]}, {"role": "tool", "tool_name": "x", "content": "z" * 5000}]
sent = a.fit(box.schemas())
check("one long job keeps the request", sent[1]["content"] == "one big job" and sent[2]["role"] == "assistant" and len(json.dumps(sent)) < 60000, [m["role"] for m in sent])

a.messages = []
real, n = cli.Toolbox.raw, []


def stop(self, server, tool, args):
    n.append(tool)
    if len(n) == 1:
        raise KeyboardInterrupt
    return real(self, server, tool, args)


cli.Toolbox.raw = stop
go(a, "stop me", [{"tool_calls": [call("search_game_tree"), call("search_game_tree")]}])
cli.Toolbox.raw = real
check("Ctrl+C leaves a tidy chat", [m["role"] for m in a.messages] == ["user", "assistant", "tool", "tool", "assistant"], a.messages)
check("Studio stays connected after Ctrl+C", box.roblox() == "Roblox_Studio")
web.shutdown(); web.server_close()
go(a, "hello", [])
check("says when Ollama is off", "cut off" in a.messages[-1]["content"])
box.m.disconnect("Roblox_Studio")
print("\nAll good!" if not bad else f"\n{len(bad)} failed: {bad}")
sys.exit(bool(bad))
