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


STOP = set("a an the to of in on for with and or is are was be it this that my me you your i do can "
           "please show get what whats how use run make tell give from at by about".split())


def _words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower().replace("_", " ")) if w not in STOP and len(w) > 2}


def rank_tools(conn, message):
    """Tools that fit what you said, best first: [(score, tool)]."""
    want = _words(message)
    out = []
    for t in conn.tools:
        name_words = _words(t["name"])
        desc_words = _words(t.get("description", ""))
        score = 2 * len(want & name_words) + 0.5 * len(want & desc_words)
        if score:
            out.append((score, t))
    return sorted(out, key=lambda x: -x[0])


def _ask_which(server, conn, message):
    """Not sure which tool: a question card with the best guesses."""
    picks = [t for _, t in rank_tools(conn, message)[:3]] or conn.tools[:3]
    code_tool, _ = _code_tool(conn)
    options = []
    for t in picks:
        needs = (t.get("inputSchema") or {}).get("required") or []
        desc = (t.get("description") or "").split(".")[0][:90]
        if needs:
            options.append({"label": t["name"].replace("_", " "), "description": desc,
                            "fill": f"use {t['name']} " + ("{" + ", ".join(f'"{n}": ""' for n in needs) + "}"
                                                           if t["name"] != code_tool else "")})
        else:
            options.append({"label": t["name"].replace("_", " "), "description": desc, "send": f"use {t['name']}"})
    if code_tool and code_tool not in [t["name"] for t in picks]:
        options.append({"label": "Run code", "description": f"Send code and I'll run it in {server}",
                        "fill": f"run in {server.split('_')[0].lower()}: "})
    return (f"Which {server} tool do you want?",
            {"ask": {"header": server, "question": f"Which {server} tool should I use?", "options": options[:4],
                     "other": True}})


def respond(manager, message, app=None):
    """Answer with an MCP tool: a string, (string, extra) or None. app = an app you picked."""
    conns = manager.connected()
    msg = message.strip()
    if app:
        if app not in conns:
            try:
                manager.connect(app)
                conns = manager.connected()
            except Exception as e:  # noqa: BLE001
                return f"🔌 I couldn't connect to **{app}**: {e}"
        if app not in conns:
            return f"🔌 **{app}** isn't connected right now. Is the app open?"
        conns = {app: conns[app]}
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
    server = app or _server_for(conns, msg)
    if server:
        block = CODE_BLOCK_RE.search(msg)
        code = block.group(1).strip() if block else None
        if not code:
            rm = RUN_RE.match(msg)
            if rm and _server_for(conns, rm.group("server")) == server:
                code = rm.group("code").strip()
            elif app and re.search(r"[()=]|\b(local|game|workspace|print)\b", msg) and "\n" in msg or \
                    (app and re.match(r"^(local |game[.:]|workspace[.:]|print\(|for |if )", msg)):
                code = msg  # you picked the app and sent code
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
        # Normal words: pick the tool that fits best ("open roblox studio" is for screen control).
        if not app and re.match(r"^(can you |please )?(open|launch|start|go to|close)\b", msg, re.I):
            return None
        ranked = rank_tools(conns[server], msg)
        if ranked and (ranked[0][0] >= 2 or app) and (len(ranked) == 1 or ranked[0][0] > ranked[1][0]):
            tool = ranked[0][1]
            if _no_required(tool):
                text, err = manager.call(server, tool["name"], {})
                return _show(server, tool["name"], text, err)
            needs = (tool.get("inputSchema") or {}).get("required") or []
            props = (tool.get("inputSchema") or {}).get("properties") or {}
            if len(needs) == 1 and props.get(needs[0], {}).get("type") == "string" and needs[0] not in CODE_ARGS:
                value = re.sub(rf"\b({'|'.join(map(re.escape, re.split(r'[_ ]', server.lower())))})\b", "", msg, flags=re.I)
                value = re.sub(r"^(please |can you |could you )?(search|find|look up|get|show|use)\s+(for\s+)?",
                               "", value.strip(), flags=re.I).strip(" ?.")
                if value:
                    text, err = manager.call(server, tool["name"], {needs[0]: value})
                    return _show(server, tool["name"], text, err)
        if app:
            return _ask_which(server, conns[server], msg)
    return None
