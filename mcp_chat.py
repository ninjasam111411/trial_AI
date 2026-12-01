"""Use connected MCP tools (like Roblox Studio) right from the chat.

    "what tools do you have?"                  -> lists connected apps and tools
    "run in roblox: print(workspace.Name)"     -> runs Luau in Roblox Studio
    "roblox: make a red part"  + code block     -> runs the code block
    "what's open in roblox studio?"            -> calls the studio-state tool
    "use get_studio_state"                     -> calls any tool by name
    'use search_game_tree {"path": "Workspace"}'
"""

import json
import re

LIST_RE = re.compile(r"\b(what|which|list|show)\b.*\b(tools|mcp|apps|servers|connected|connections)\b|"
                     r"\bwhat can you do in (\w+)", re.I)
USE_RE = re.compile(r"^(?:/tool |use |run |call )(?:the )?(?:tool )?(?P<tool>[\w.-]+)(?:\s+(?P<args>.+))?$", re.I | re.S)
RUN_RE = re.compile(r"^(?:run|do|execute|try)?\s*(?:this |it |that )?(?:in|on|with)?\s*(?P<server>[\w ]{3,30}?)\s*[:\-]\s*(?P<code>.+)$",
                    re.I | re.S)
CODE_BLOCK_RE = re.compile(r"```[\w+-]*\n?(.*?)```", re.S)
STATE_RE = re.compile(r"\b(what'?s|what is|whats|show)\b.*\b(open|going on|happening|state|selected)\b", re.I)
CODE_ARGS = ("code", "luau", "source", "script", "command", "lua", "python", "query")


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _server_for(conns, text):
    """The connected server a message talks about ("roblox" -> Roblox_Studio)."""
    t = _norm(text)
    for name in conns:
        n = _norm(name)
        words = [w for w in re.split(r"[_\-\s]+", name.lower()) if len(w) > 2]
        if n and (n in t or any(_norm(w) in t for w in words[:1])):
            return name
    return None


def _code_tool(conn):
    """A tool that runs code, and the name of its code argument."""
    best = None
    for tool in conn.tools:
        props = (tool.get("inputSchema") or {}).get("properties") or {}
        arg = next((a for a in CODE_ARGS if a in props), None)
        if not arg:
            continue
        score = ("exec" in tool["name"]) * 3 + ("run" in tool["name"]) * 2 + ("luau" in tool["name"] or "code" in tool["name"])
        if not best or score > best[0]:
            best = (score, tool["name"], arg)
    return (best[1], best[2]) if best else (None, None)


def _no_required(tool):
    return not (tool.get("inputSchema") or {}).get("required")


def _find_tool(conns, name):
    for server, conn in conns.items():
        for tool in conn.tools:
            if tool["name"].lower() == name.lower():
                return server, tool
    return None, None


def _show(server, tool, text, is_error):
    head = f"🔌 **{server}** · `{tool}`" + (" hit an error" if is_error else "")
    body = text.strip()
    if len(body) > 3500:
        body = body[:3500] + "\n... (cut short)"
    return f"{head}\n```\n{body}\n```" if body else head + " · done ✅"


def respond(manager, message):
    """Answer with an MCP tool, or None."""
    conns = manager.connected()
    msg = message.strip()
    if not conns:
        if re.search(r"\b(mcp|roblox studio|blender)\b", msg, re.I) and LIST_RE.search(msg):
            return ("No apps are connected yet 🔌. Open 🔌 Tools (MCP) and press **Find my MCP servers**. For "
                    "Roblox, turn on Assistant settings → MCP Servers → **Enable Studio as MCP server** first.")
        return None

    if LIST_RE.search(msg):
        named = _server_for(conns, msg)
        lines = []
        for name, conn in conns.items():
            if named and name != named:
                continue
            tools = ", ".join(f"`{t['name']}`" for t in conn.tools[:12])
            more = f" +{len(conn.tools) - 12} more" if len(conn.tools) > 12 else ""
            lines.append(f"- **{name}** ({len(conn.tools)} tools): {tools}{more}")
        return ("🔌 Connected apps:\n" + "\n".join(lines) +
                "\n\nTry \"run in roblox: print(workspace.Name)\" or \"use <tool name>\".")

    # "use get_studio_state {json}" / "use search_game_tree Workspace"
    m = USE_RE.match(msg)
    if m:
        server, tool = _find_tool(conns, m.group("tool"))
        if tool:
            raw = (m.group("args") or "").strip()
            try:
                args = json.loads(raw) if raw.startswith("{") else {}
            except json.JSONDecodeError:
                return "Those arguments aren't valid JSON. Try `use tool_name {\"key\": \"value\"}`."
            if raw and not args:  # plain text goes into the first text argument
                props = (tool.get("inputSchema") or {}).get("properties") or {}
                first = next((k for k, v in props.items() if v.get("type") == "string"), None)
                if first:
                    args = {first: raw}
            text, err = manager.call(server, tool["name"], args)
            return _show(server, tool["name"], text, err)

    # "run in roblox: <code>" or a code block that mentions the app.
    server = _server_for(conns, msg)
    if server:
        block = CODE_BLOCK_RE.search(msg)
        code = block.group(1).strip() if block else None
        if not code:
            rm = RUN_RE.match(msg)
            if rm and _server_for(conns, rm.group("server")) == server:
                code = rm.group("code").strip()
        tool, arg = _code_tool(conns[server])
        if code and tool and not block and not re.search(r"[()=.\[\]{}]|\b(local|game|workspace|print|for|if)\b", code):
            return (f"I can run code in **{server}** for you, but I can't turn words into code yet. Send the code, "
                    f"like:\n```\nrun in {server.split('_')[0].lower()}: local p = Instance.new(\"Part\")\n"
                    f"p.BrickColor = BrickColor.new(\"Bright red\")\np.Parent = workspace\n```")
        if code and tool:
            text, err = manager.call(server, tool, {arg: code})
            return _show(server, tool, text, err)
        if STATE_RE.search(msg):
            for t in conns[server].tools:
                if ("state" in t["name"] or "mode" in t["name"]) and _no_required(t):
                    text, err = manager.call(server, t["name"], {})
                    return _show(server, t["name"], text, err)
    return None
