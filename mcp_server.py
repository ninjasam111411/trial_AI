"""
Neural as an MCP server (Model Context Protocol), so other AI apps such as
Claude Desktop can use Neural as a tool.

Run by an MCP client over stdio:  python mcp_server.py

Tools:
  ask_neural        ask Neural a question (it picks the right agent)
  teach_neural      teach Neural an answer
  search_knowledge  search Neural's built-in and taught knowledge
  list_agents       list Neural's subject agents

Example Claude Desktop config (use your own paths):
  {"mcpServers": {"neural": {"command": "/path/to/trial_AI/.venv/bin/python",
                             "args": ["/path/to/trial_AI/mcp_server.py"]}}}
"""

import json
import urllib.error
import os
import sys

# MCP talks JSON over stdout, so anything else Neural prints goes to stderr.
PROTOCOL_OUT = sys.stdout
sys.stdout = sys.stderr
os.chdir(os.path.dirname(os.path.abspath(__file__)))

from brain import Brain  # noqa: E402

SUPPORTED_VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]
brain = None

TOOLS = [
    {"name": "ask_neural",
     "description": "Ask Neural, a small self-trained study chatbot, a question. It answers from its "
                    "built-in knowledge (English, history, science, geography, math, coding), its "
                    "calculator and letter tools, or things people taught it.",
     "inputSchema": {"type": "object", "properties": {
         "question": {"type": "string", "description": "The question to ask"},
         "agent": {"type": "string", "description": "Optional: english, history, science, geography, "
                                                    "math, tech, life or friend"}},
         "required": ["question"]}},
    {"name": "teach_neural",
     "description": "Teach Neural the answer to a question. It will use this answer from now on.",
     "inputSchema": {"type": "object", "properties": {
         "question": {"type": "string"}, "answer": {"type": "string"}},
         "required": ["question", "answer"]}},
    {"name": "search_knowledge",
     "description": "Search Neural's knowledge and return the closest matching topics.",
     "inputSchema": {"type": "object", "properties": {
         "query": {"type": "string"},
         "limit": {"type": "integer", "description": "How many results (default 5)"}},
         "required": ["query"]}},
    {"name": "update_neural",
     "description": "Make Neural check GitHub and install the newest version right now (it restarts "
                    "itself). Use after pushing changes to the trial_AI repo.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "list_agents",
     "description": "List Neural's subject agents and how many topics each one knows.",
     "inputSchema": {"type": "object", "properties": {}}},
]


def get_brain():
    global brain
    if brain is None:
        brain = Brain()
    return brain


def text(result, error=False):
    return {"content": [{"type": "text", "text": result}], "isError": error}


def call_tool(name, args):
    b = get_brain()
    if name == "ask_neural":
        q = str(args.get("question", "")).strip()
        if not q:
            return text("Please give a question.", True)
        r = b.respond(q, learn=False, agent=args.get("agent") or None)
        return text(f"{r['answer']}\n\n(answered by the {r.get('agent', 'neural')} agent, source: {r['source']})")
    if name == "teach_neural":
        q, a = str(args.get("question", "")).strip(), str(args.get("answer", "")).strip()
        if not q or not a:
            return text("Both question and answer are needed.", True)
        b.teach(q, a)
        return text(f"Learned it. Neural will now answer \"{q}\" with that.")
    if name == "search_knowledge":
        q = str(args.get("query", ""))
        limit = max(1, min(20, int(args.get("limit") or 5)))
        found = []
        for agent, (score, intent) in sorted(b.knowledge.match_agents(q).items(),
                                             key=lambda kv: kv[1][0], reverse=True)[:limit]:
            found.append(f"- [{agent}] {intent['patterns'][0]} -> {intent['responses'][0]} "
                         f"(match {min(score, 1):.0%})")
        return text("\n".join(found) or "Nothing found.")
    if name == "update_neural":
        import os
        import urllib.request
        port = os.environ.get("PORT", "5000")
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/update/now", data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                res = json.loads(r.read())
        except urllib.error.HTTPError as e:
            res = json.loads(e.read() or b"{}")
        except OSError:
            return "Neural isn't running. Start it (start.bat / start.command) and it will update by itself."
        if res.get("error"):
            return res["error"]
        return (f"Updating Neural to: {res['message']}. It restarts in a few seconds." if res.get("updated")
                else "Neural is already up to date.")
    if name == "list_agents":
        lines = [f"- {a['emoji']} {a['name']} ({a['id']}): {a['about']} [{a['topics']} topics]"
                 for a in b.stats()["agents"]]
        return text("\n".join(lines))
    return text(f"Unknown tool: {name}", True)


def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None  # a notification (e.g. notifications/initialized): no reply
    if method == "initialize":
        asked = (msg.get("params") or {}).get("protocolVersion")
        return {"protocolVersion": asked if asked in SUPPORTED_VERSIONS else SUPPORTED_VERSIONS[0],
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "neural", "title": "Neural", "version": "1.0.0"},
                "instructions": "Neural is a small, self-trained study chatbot. Use ask_neural for "
                                "questions and teach_neural to give it new answers."}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        p = msg.get("params") or {}
        try:
            return call_tool(p.get("name"), p.get("arguments") or {})
        except Exception as e:  # noqa: BLE001
            return text(f"Error: {e}", True)
    raise LookupError(method)


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            try:
                result = handle(msg)
                if result is None:
                    continue
                reply = {"jsonrpc": "2.0", "id": msg.get("id"), "result": result}
            except LookupError:
                reply = {"jsonrpc": "2.0", "id": msg.get("id"),
                         "error": {"code": -32601, "message": f"Method not found: {msg.get('method')}"}}
        PROTOCOL_OUT.write(json.dumps(reply) + "\n")
        PROTOCOL_OUT.flush()


if __name__ == "__main__":
    main()
