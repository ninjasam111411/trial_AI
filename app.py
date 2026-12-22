"""
Neural web app.

    python app.py            # opens http://127.0.0.1:5000 in your browser

Environment variables (optional, mainly for hosting it online):
    PORT                 port to listen on (default 5000)
    HOST                 address to listen on (default 127.0.0.1)
    NEURAL_ADMIN_KEY     if set, teaching and retraining need this password
    NEURAL_DATA_DIR      where chats, learned data and the model are saved
"""

import io
import os
import re
import subprocess
import sys
import threading
import time

import json
import uuid

if __name__ == "__main__" and os.name == "nt" and not sys.flags.utf8_mode:
    # Started without the UTF-8 setting (an older launcher does this right after an update): start again with it.
    sys.exit(subprocess.call([sys.executable, *sys.argv], env=dict(os.environ, PYTHONUTF8="1")))

from flask import Flask, Response, g, jsonify, render_template, request, send_file

import aboutme
import base_model
import box
import boxagent
import classes
import cloud
import files
import focus
import humanizer
import mcp_chat
import mcp_client
import memory
import neural_cli
import planner
import research
import screen
import slides
import smart
import terminal
import ultron
import updater
import window
try:  # Notebooks (NotebookLM-style research, runs on Ollama); Neural still works if it can't load
    import notebooks
except Exception as _nb_error:  # noqa: BLE001
    notebooks = None
    print(f"  Notebooks is off: {_nb_error}")
from agents import AGENTS
from brain import FORGET_RE, Brain
from config import BASE_DIR, MODEL_FILE, PRETRAIN_DIR, SAVE_DIR, TRAIN_INFO_FILE
from learning import Speller, _read_json

app = Flask(__name__)
brain = Brain()
ADMIN_KEY = os.environ.get("NEURAL_ADMIN_KEY", "")


AGENT_IDS = {a["id"] for a in AGENTS}
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024  # biggest attachment
if notebooks:
    try:
        def _local_llm():
            """Neural's own Smart model (Settings → Smart model), so Notebooks works without Ollama."""
            m = getattr(brain, "neural", None)
            return m.chat if hasattr(m, "chat") else None
        notebooks.init(app, {"ollama_url": os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"),
                             "local_llm": _local_llm, "local_strong": lambda: brain.strong}, owner=lambda: getattr(g, "uid", ""))
    except Exception as _nb_error:  # noqa: BLE001
        print(f"  Notebooks is off: {_nb_error}")
COOKIE = "neural_uid"
UID_RE = re.compile(r"^[a-f0-9]{32}$")


# ---- 📱 Use Neural on your phone (same Wi-Fi), protected by a PIN -----------------
PHONE_FILE = SAVE_DIR / "phone.json"
LOCAL_ADDRS = ("127.0.0.1", "::1")
_pin_fails = []


def phone_cfg():
    try:
        return json.loads(PHONE_FILE.read_text())
    except Exception:  # noqa: BLE001
        return {}


def _pair_token(cfg):
    import hashlib
    import hmac
    return hmac.new(cfg.get("secret", "").encode(), cfg.get("pin", "").encode(), hashlib.sha256).hexdigest()


def lan_ip():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # (no data is sent)
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


PAIR_PAGE = """<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Neural</title><style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0c10;color:#ececf1;
font:16px system-ui,-apple-system,sans-serif}form{display:grid;gap:14px;padding:28px;border-radius:20px;background:#15161d;
width:min(340px,86vw);text-align:center}img{width:64px;margin:0 auto}input{font:inherit;font-size:28px;letter-spacing:.4em;
text-align:center;padding:12px;border-radius:12px;border:1px solid #333;background:#0b0c10;color:#fff}button{font:inherit;
font-weight:700;padding:12px;border:0;border-radius:12px;background:#8AB4F8;color:#10141C}.e{color:#f87171}</style></head>
<body><form method="post"><img src="/static/icons/icon.svg" alt=""><b>Neural</b>
<span>Type the PIN shown on your computer<br><small>(Settings → Use on your phone)</small></span>
<input name="pin" inputmode="numeric" maxlength="6" autofocus autocomplete="one-time-code">{err}
<button>Connect</button></form></body></html>"""


@app.before_request
def phone_gate():
    """Phones on your Wi-Fi need the PIN once; then they see your chats too."""
    if request.remote_addr in LOCAL_ADDRS:
        return None
    cfg = phone_cfg()
    if not cfg.get("enabled"):
        return None
    if request.path == "/pair" or request.path.startswith("/static/") or request.path in ("/manifest.webmanifest", "/sw.js"):
        return None
    if request.cookies.get("neural_pair") == _pair_token(cfg):
        return None
    if request.path.startswith("/api/"):
        return jsonify({"error": "Type the PIN first."}), 401
    from flask import redirect
    return redirect("/pair")


@app.route("/pair", methods=["GET", "POST"])
def pair():
    cfg = phone_cfg()
    if not cfg.get("enabled"):
        return Response("Phone access is off. Turn it on in Neural's Settings on your computer.", 403)
    err = ""
    if request.method == "POST":
        now = time.time()
        _pin_fails[:] = [t for t in _pin_fails if now - t < 600]
        if len(_pin_fails) >= 8:
            err = '<span class="e">Too many tries. Wait 10 minutes.</span>'
        elif request.form.get("pin", "").strip() == cfg.get("pin"):
            from flask import redirect
            resp = redirect("/")
            year = 365 * 24 * 3600
            resp.set_cookie("neural_pair", _pair_token(cfg), max_age=year, httponly=True, samesite="Lax")
            if UID_RE.match(cfg.get("owner", "")):  # same chats, notes and notebooks as your computer
                g.uid, g.new_uid = cfg["owner"], True  # (the cookie is set on the way out)
            return resp
        else:
            _pin_fails.append(now)
            err = '<span class="e">That PIN isn\'t right.</span>'
    return Response(PAIR_PAGE.replace("{err}", err), mimetype="text/html")


@app.get("/api/phone")
def phone_status():
    cfg = phone_cfg()
    port = int(os.environ.get("PORT", 5000))
    url = f"http://{lan_ip()}:{port}"
    out = {"enabled": bool(cfg.get("enabled")), "url": url, "listening": os.environ.get("NEURAL_HOST_LAN") == "1"}
    if request.remote_addr in LOCAL_ADDRS and cfg.get("enabled"):
        out["pin"] = cfg.get("pin")
        try:
            import qrcode
            import qrcode.image.svg
            out["qr"] = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=8).to_string(encoding="unicode")
        except Exception:  # noqa: BLE001
            pass
    return jsonify(out)


@app.post("/api/phone")
def phone_set():
    if request.remote_addr not in LOCAL_ADDRS:
        return jsonify({"error": "Only from the computer Neural runs on."}), 403
    on = bool((request.get_json(silent=True) or {}).get("enable"))
    cfg = phone_cfg()
    if on:
        import secrets
        cfg.update(enabled=True, pin=f"{secrets.randbelow(900000) + 100000}", secret=secrets.token_hex(16), owner=g.uid)
        try:
            import qrcode  # noqa: F401
        except ImportError:  # for the scan-to-open code (optional)
            subprocess.Popen([sys.executable, "-m", "pip", "install", "-q", "qrcode"])
    else:
        cfg = {"enabled": False}
    PHONE_FILE.write_text(json.dumps(cfg))
    threading.Timer(0.8, restart).start()  # restart so it listens on Wi-Fi (or stops)
    return jsonify({"ok": True, "restarting": True})


@app.before_request
def identify_browser():
    """Give each browser its own id, remembered in a cookie for a year."""
    uid = request.cookies.get(COOKIE, "")
    g.new_uid = not UID_RE.match(uid)
    g.uid = uuid.uuid4().hex if g.new_uid else uid


@app.after_request
def save_cookie(resp):
    if not hasattr(g, "uid"):  # (stopped before we knew who it was, e.g. the phone PIN page)
        return resp
    if getattr(g, "new_uid", False) or request.path == "/":
        resp.set_cookie(COOKIE, g.uid, max_age=365 * 24 * 3600, httponly=True,
                        samesite="Lax", secure=request.is_secure)
    return resp


def is_admin():
    if ADMIN_KEY:
        return request.headers.get("X-Admin-Key") == ADMIN_KEY
    # With phone access on, only the computer itself can change training, updates and settings.
    return request.remote_addr in LOCAL_ADDRS or not phone_cfg().get("enabled")


# ---- Pages ---------------------------------------------------------------
@app.get("/manifest.webmanifest")
def manifest():
    """Lets you install Neural as an app (Chrome/Edge: the install icon in the address bar)."""
    return jsonify({
        "name": "Neural", "short_name": "Neural", "start_url": "/", "scope": "/",
        "display": "standalone", "background_color": "#0E0F11", "theme_color": "#0E0F11",
        "description": "A small AI trained from scratch that learns from your chats.",
        "icons": [{"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
                  {"src": "/static/icons/icon.svg", "sizes": "any", "type": "image/svg+xml"}],
    })


BOOT = uuid.uuid4().hex


@app.get("/api/here")
def here():
    """Open windows ask this, so they know when Neural was closed or started again."""
    return jsonify({"boot": BOOT})


@app.get("/sw.js")
def service_worker():
    return app.send_static_file("sw.js"), 200, {"Content-Type": "text/javascript",
                                                "Cache-Control": "no-cache"}



@app.route("/")
def home():
    return render_template("index.html")


# ---- Conversations -------------------------------------------------------
@app.get("/api/conversations")
def conversations():
    return jsonify(memory.list_conversations(g.uid))


@app.post("/api/conversations")
def new_conversation():
    return jsonify({"id": memory.create_conversation(g.uid)})


@app.get("/api/conversations/<cid>")
def get_conversation(cid):
    convo = memory.get_conversation(cid, g.uid)
    return (jsonify(convo), 200) if convo else (jsonify({"error": "Not found"}), 404)


@app.delete("/api/conversations/<cid>")
def delete_conversation(cid):
    memory.delete_conversation(cid, g.uid)
    return jsonify({"ok": True})


@app.patch("/api/conversations/<cid>")
def rename_conversation(cid):
    title = str((request.get_json(silent=True) or {}).get("title", "")).strip()
    memory.rename_conversation(cid, g.uid, title)
    return jsonify({"ok": True})


@app.get("/api/search")
def search_chats():
    return jsonify(memory.search(g.uid, request.args.get("q", "")))


@app.get("/api/export")
def export_chats():
    """Download all of this browser's chats as a file."""
    body = json.dumps(memory.all_conversations(g.uid), indent=2, ensure_ascii=False)
    return Response(body, mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=neural-chats.json"})


# ---- Chat ----------------------------------------------------------------
last_chat = [0.0]


@app.post("/api/chat")
def chat():
    data = request.get_json(silent=True) or {}
    if data.get("stream"):
        return _chat_stream(data)
    return _chat_core()


def _chat_stream(data):
    """Live typing: send the Smart model's words as they're written, then the full answer."""
    import queue
    import base_model
    q = queue.Queue()
    gone = threading.Event()  # you closed the page or pressed Stop
    uid, remote = g.uid, request.remote_addr
    body = {k: v for k, v in data.items() if k != "stream"}

    def work():
        with app.test_request_context("/api/chat", method="POST", json=body, environ_base={"REMOTE_ADDR": remote}):
            g.uid = uid
            base_model.STREAM.cb = lambda t: q.put(("t", t))
            base_model.STREAM.status = lambda t: q.put(("s", t))
            base_model.STREAM.think = lambda t: q.put(("k", t))
            base_model.STREAM.step = lambda step: q.put(("p", step))
            base_model.STREAM.stopped = gone.is_set
            try:
                resp = _chat_core()
                if isinstance(resp, tuple):
                    resp, code = resp
                else:
                    code = 200
                q.put(("final", resp.get_json(), code))
            except Exception as e:  # noqa: BLE001
                q.put(("final", {"error": f"Something went wrong: {e}"}, 500))
            finally:
                base_model.STREAM.cb = base_model.STREAM.status = base_model.STREAM.stopped = None
                base_model.STREAM.think = base_model.STREAM.step = None

    threading.Thread(target=work, daemon=True).start()

    def events():
        try:
            while True:
                try:
                    item = q.get(timeout=10)
                except queue.Empty:
                    yield ": still working\n\n"  # also notices if you left
                    continue
                if item[0] in ("t", "s", "k", "p"):
                    yield f"data: {json.dumps({item[0]: item[1]})}\n\n"
                else:
                    yield f"data: {json.dumps({'final': item[1], 'code': item[2]})}\n\n"
                    return
        finally:
            gone.set()

    return Response(events(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _chat_core():
    last_chat[0] = started = time.time()
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    cid = str(data.get("conversation_id") or "")
    if not cid or not memory.get_conversation(cid, g.uid):
        cid = memory.create_conversation(g.uid)

    if not message:
        return jsonify({"error": "Please enter a message."}), 400
    big = None  # 🤖 Ultron, if you turned it on for this browser
    if data.get("ultron"):
        try:
            big = ultron.get()
        except ultron.UltronError as e:
            return jsonify({"error": f"{e} (Or turn Ultron off in ➕.)"}), 503
    writer = big or (brain.neural if brain.strong else None)
    longest = 20000 if writer else 4000
    if len(message) > longest:
        return jsonify({"error": f"Message is too long ({longest:,} characters max)."}), 400

    style = data.get("style") if data.get("style") in ("plain", "focus") else "casual"
    # The step they're on, so "it won't fit" makes sense. (Set every time: this thread may have been used before.)
    at_step = data.get("step")
    base_model.STREAM.at_step = at_step.strip()[:200] if isinstance(at_step, str) else None
    agent = data.get("agent") if data.get("agent") in AGENT_IDS else None
    convo = memory.get_conversation(cid, g.uid) or {}
    docs = [d for d in (files.load_file(f, g.uid) for f in convo.get("files", [])) if d]
    tool_hit = None
    care = smart.needs_care(message)
    local = request.remote_addr in ("127.0.0.1", "::1")
    app_pick = data.get("app") if isinstance(data.get("app"), str) else None
    if not care and MCP_ON and local and (agent in (None, "tools") or app_pick):
        try:
            tool_hit = mcp_chat.respond(mcp, message, app=app_pick)
        except Exception as e:  # noqa: BLE001
            tool_hit = f"🔌 The tool hit a problem: {e}"
    if isinstance(tool_hit, tuple):
        class_hit = (tool_hit[0], {"agent": "tools", "source": "tool", **tool_hit[1]})
    else:
        class_hit = (tool_hit, {"agent": "tools", "source": "tool"}) if tool_hit else None
    if care:
        class_hit, app_pick = (smart.CRISIS, {"agent": "friend", "source": "care"}), None
    if not class_hit and app_pick and not (MCP_ON and local):
        class_hit = ("🔌 Apps can only be used from this computer.", {"agent": "tools", "source": "tool"})
    # 💡 Things about you: "my name is ...", "what's my favorite color?"
    if not class_hit and not app_pick and agent in (None, "memory", "friend"):
        about = aboutme.respond(g.uid, message)
        if about:
            class_hit = (about, {"agent": "memory", "source": "memory"})
    # ✍️ Humanizer: "humanize this: ..." or the Humanizer agent picked
    if not class_hit and not app_pick:
        class_hit = humanize_reply(message, agent)
    # 🎞️ "make slides about ..."
    if not class_hit and not app_pick:
        topic = slides.topic_of(message)
        if topic is None and agent == "slides":
            topic = re.sub(r"^(about|on)\s+", "", message.strip(" ?.!"), flags=re.I)
        if topic is not None:
            class_hit = slides_reply(topic, message)
    # 🖥️ Screen control: "open youtube", "take a screenshot" (this computer only)
    if not class_hit and local and not app_pick and agent in (None, "tools"):
        try:
            hit = screen.respond(message)
        except Exception as e:  # noqa: BLE001
            hit = (f"🖥️ That didn't work: {e}", {})
        if hit:
            class_hit = (hit[0], {"agent": "screen", "source": "tool", **hit[1]})
    if not class_hit and agent in (None, "classes") and not FORGET_RE.search(message):
        try:
            class_hit = classes.respond(class_store, g.uid, message, docs, picked=agent == "classes",
                                        model=writer)
        except Exception as e:  # noqa: BLE001
            print(f"[classes] {e}")
    if class_hit:
        answer, extra = class_hit
        result = {"answer": answer, "source": "classes", "agent": "classes", "corrected": None,
                  "consulted": [], **extra}
        if agent in ("classes", "tools"):
            result["route"] = None
    elif writer:
        result = brain.respond(message, memory.history(cid, 60), style=style, agent=agent, files=docs, context={
            "about": aboutme.load(g.uid), "classes_data": class_store.load(g.uid), "cid": cid,
            "model": big, "convos": memory.all_conversations(g.uid) if smart.RECALL_RE.search(message) else (),
            "examples": liked_examples(), "force": data.get("research") == "force",
            "online": research.ENABLED and data.get("research", True) is not False})
    else:
        result = brain.respond(message, memory.history(cid, 6), style=style, agent=agent, files=docs)
    # Doesn't know? Look it up in the background and get back to them.
    # For real questions, a lookup beats a guess from the small neural network.
    unsure = result["source"] == "fallback" or \
        (result["source"] == "neural" and research.is_question(message))
    # Greetings and short chat ("hi", "lol") are never looked up online.
    worth_looking_up = research.is_question(message) or len(research.keywords(message)) >= 2
    route = result.get("route") or [result["agent"]]
    forced = data.get("research") == "force"  # ➕ > Research: always look it up
    if result.get("smart") or care:
        pass  # it already looked up what it needed, before answering
    elif forced and research.should_research(message):
        knew = result["source"] == "knowledge"
        result["researching"] = researcher.add(g.uid, cid, result["corrected"] or message,
                                               teach=not knew)
        result["answer"] = (("Here's what I already know: " + result["answer"] + "\n\n") if knew else "") + \
            "🔎 I'm researching that now and I'll post what I find right here!"
        result.update(source="researching", agent="research",
                      route=([result["agent"]] if knew else []) + ["research"])
    elif forced:
        result["answer"] += "\n\n(I didn't look that up online because it sounds personal.)"
    elif unsure and worth_looking_up and data.get("research", True) is not False \
            and research.should_research(message):
        result["researching"] = researcher.add(g.uid, cid, result["corrected"] or message)
        # Nobody knew: the Researcher takes it from here.
        result.update(source="fallback", agent="research",
                      route=[r for r in route if r != "research"] + ["research"])
        result["answer"] = ("I don't know that one yet, but I'm looking it up now and I'll get back "
                            "to you right here! If you already know the answer, tell me and I'll "
                            "remember it.")
    entry_id = brain.chat_log.add(cid, message, result["answer"],
                                  result["source"], result["corrected"])

    memory.add_message(cid, "User", message, corrected=result["corrected"])
    you = aboutme.name(g.uid)
    if you and re.match(r"^(hi|hey|hello|yo|hiya|good (morning|afternoon|evening))\b", message.strip(), re.I) \
            and re.match(r"^(hi|hey|hello|hiya|yo)\b", result["answer"], re.I) and you not in result["answer"]:
        result["answer"] = re.sub(r"^(\w+)", rf"\1 {you}", result["answer"], count=1)  # "Hey Eleanor!"
    if style == "focus" and result.get("source") not in ("code", "file", "humanizer") \
            and not (result.get("smart") and result["source"] == "neural"):  # (it already wrote it that way)
        result["answer"] = focus.focus(result["answer"])  # ⚡ ADHD-friendly shape
    if big:
        result["ultron"] = True
    result["howto"] = not care and smart.is_howto(message) and bool(re.search(r"(?m)^\W*(?:step )?2[.):]", result["answer"], re.I))
    result["steps"] = [] if care else result.get("steps") or explain_steps(result)
    result["secs"] = round(time.time() - started, 1)
    memory.add_message(cid, "Bot", result["answer"], steps=result["steps"], secs=result["secs"], ultron=bool(big), source=result["source"],
                       id=entry_id, rating=None, agent=result.get("agent"), route=result.get("route"),
                       options=result.get("options"), file=result.get("file"),
                       quiz=result.get("quiz"), cards=result.get("cards"), ask=result.get("ask"),
                       slides=result.get("slides"), action=result.get("action"), image=result.get("image"),
                       howto=result["howto"])

    return jsonify({**result, "id": entry_id, "conversation_id": cid})


HOW = {"calculator": "🧮 Used the calculator", "tool": "🛠️ Used a built-in tool", "letters": "🔤 Counted the letters exactly",
       "spelling": "🔤 Checked the spelling", "knowledge": "📚 Matched something I already know",
       "memory": "💡 Checked what I remember about you", "learned": "💡 Saved what you taught me",
       "classes": "📓 Checked your class notes", "files": "📎 Searched your file", "wiki": "📖 Searched the offline encyclopedia",
       "encyclopedia": "📖 Searched the offline encyclopedia", "neural": "🧠 Wrote it with my own neural network",
       "code": "⌨️ Worked with your code", "file": "📄 Made a file", "humanizer": "✍️ Rewrote it to sound like you",
       "researching": "🔎 Started looking it up online", "fallback": "🤷 Nobody knew this one"}


def explain_steps(result):
    """The steps for answers that didn't need a big model."""
    steps = []
    if result.get("corrected"):
        steps.append({"title": "✎ Fixed the spelling", "detail": result["corrected"]})
    names = {a["id"]: a["name"] for a in AGENTS}
    asked = [f"{names.get(c['id'], c['id'])}: {round(c['score'] * 100)}% match" for c in result.get("consulted") or []
             if isinstance(c, dict) and "score" in c]
    if asked:
        steps.append({"title": "🧭 Asked my agents who knows this", "detail": "\n".join(asked)})
    steps.append({"title": HOW.get(result.get("source"), "✍️ Answered"), "detail": ""})
    who = names.get(result.get("agent"))
    if who:
        steps.append({"title": f"✍️ {who} answered", "detail": ""})
    return steps


@app.get("/api/ultron")
def ultron_status():
    return jsonify(ultron.status())


@app.post("/api/ultron")
def ultron_pick():
    """Choose which Ollama model Ultron uses."""
    if not is_admin():
        return jsonify({"error": "Only the computer running Neural can change this."}), 403
    name = str((request.get_json(silent=True) or {}).get("model", ""))
    if name not in [m["name"] for m in ultron.status()["models"]]:
        return jsonify({"error": "That model isn't in Ollama on this computer."}), 400
    ultron.pick(name)
    return jsonify(ultron.status())


_liked = {"at": 0.0, "rows": []}


def liked_examples():
    """Answers you gave a 👍 (or taught), so a Genius model learns from them right away."""
    if time.time() - _liked["at"] > 60:
        import personalize
        _liked.update(at=time.time(), rows=personalize.examples()[-400:])
    return _liked["rows"]


HUMANIZER_DIR = SAVE_DIR / "humanizer"


def _hz_store(uid):
    try:
        data = json.loads((HUMANIZER_DIR / f"{uid}.json").read_text())
    except Exception:  # noqa: BLE001
        data = {}
    if isinstance(data.get("samples"), list):  # older format: one list of samples
        data["samples"] = {"casual": data["samples"], "formal": []}
    data.setdefault("samples", {"casual": [], "formal": []})
    return data


def _hz_save(uid, data):
    HUMANIZER_DIR.mkdir(parents=True, exist_ok=True)
    (HUMANIZER_DIR / f"{uid}.json").write_text(json.dumps(data, indent=1))


def _hz_command(t):
    return any(r.match(t) for r in (humanizer.TRIGGER_RE, humanizer.SAMPLE_REG_RE, humanizer.RULE_RE,
                                    humanizer.CORRECT_RE, humanizer.CONFIRM_RE, humanizer.FORCE_RE))


def _my_writing(uid):
    """Your own messages - what "sounds like you" is learned from."""
    out = []
    for c in memory.all_conversations(uid):
        for m in c.get("messages", []):
            t = m.get("message", "")
            if m.get("role") == "User" and not t.startswith("🔌") and not _hz_command(t.strip()):
                out.append(t)
    return out[-400:]


def _hz_run(text, context, reg, reason, store):
    profs = humanizer.profiles(_my_writing(g.uid), store["samples"])
    gen = getattr(brain.neural, "chat", None)
    out, steps = humanizer.humanize(text[:6000], profs[reg], gen=gen)
    store["last"] = {"text": text[:6000], "context": context[:200], "register": reg, "time": time.time()}
    _hz_save(g.uid, store)
    trail = " → ".join(f"{s}%" for _, s in steps)
    label = "👔 Formal you" if reg == "formal" else "💬 Chat you"
    seen = profs[reg]["n"]
    tip = "" if seen >= (3 if reg == "formal" else 25) else (
        "\n\n_Tip: say \"here's how i write formally:\" and paste an email or essay you wrote, so formal-you sounds more like you._"
        if reg == "formal" else "\n\n_The more you chat, the more this sounds like you._")
    other = "casual" if reg == "formal" else "formal"
    return (f"✍️ **{label}** · sounds {steps[-1][1]}% like you ({trail})\n_I picked {reg} because {reason}._\n\n{out}{tip}"), \
        {"agent": "humanizer", "source": "humanizer", "ask": {
            "header": "Humanizer", "question": f"Was {reg} right for this?", "other": False, "options": [
                {"label": f"Make it {other} instead", "description": f"Redo it and remember this kind of thing is {other}",
                 "send": f"make it {other}"},
                {"label": f"{reg.title()} is right", "description": "I'll remember for next time", "send": f"{reg} is right"}]}}


def humanize_reply(message, agent):
    msg = message.strip()
    store = _hz_store(g.uid)
    hz = {"agent": "humanizer", "source": "humanizer"}
    m = humanizer.SAMPLE_REG_RE.match(msg)
    if m:  # "here's how i write formally: ..." -> a writing sample
        text = m.group("text").strip()[:4000]
        reg = (m.group("reg") or "").lower()
        reg = "formal" if reg.startswith("formal") else "casual" if reg else ("formal" if humanizer.looks_formal(text) else "casual")
        store["samples"][reg] = (store["samples"][reg] + [text])[-50:]
        _hz_save(g.uid, store)
        return (f"✍️ Got it, saved as how you write **{reg}ly**. "
                f"{len(store['samples'][reg])} {reg} sample{'s' if len(store['samples'][reg]) != 1 else ''} so far."), hz
    m = humanizer.CONFIRM_RE.match(msg)
    if m and store.get("last"):
        reg = m.group("reg").lower()
        humanizer.learn_words(store, f"{store['last']['context']} {store['last']['text']}", reg, 1)
        _hz_save(g.uid, store)
        return f"👍 Noted. I'll keep using {reg} for things like that.", hz
    m = humanizer.CORRECT_RE.match(msg)
    last = store.get("last")
    if m and last and time.time() - last.get("time", 0) < 3600 and (agent == "humanizer" or len(msg) < 40):
        r = m.group("reg").lower()
        reg = "formal" if r in ("formal", "professional") else "casual"
        humanizer.learn_words(store, f"{last['context']} {last['text']}", reg, 2)  # learn from the correction
        return _hz_run(last["text"], last["context"], reg, "you told me to", store)
    m = humanizer.RULE_RE.match(msg)
    if m and "?" not in msg and not re.match(r"^(what|how|why|is|are|does|do|can)\b", msg, re.I):
        reg, words = humanizer.learn_rule(store, m.group("what"), m.group("reg"))
        if words:
            _hz_save(g.uid, store)
            return (f"✍️ Got it: **{m.group('what').strip()}** = {'👔 formal' if reg == 'formal' else '💬 casual'}. "
                    "I'll use that whenever I humanize something like it."), hz
    m = humanizer.FORCE_RE.match(msg)
    if m:
        reg = "formal" if m.group("reg").lower().startswith("formal") else "casual"
        return _hz_run(m.group("text").strip(), "", reg, "you asked for it", store)
    m = humanizer.TRIGGER_RE.match(msg)
    text = m.group("text").strip() if m else (msg if agent == "humanizer" else None)
    if not text:
        return None
    if len(text) < 15:
        return "✍️ Paste the text you want to sound like you, like: humanize this: <your text>", hz
    context = msg[:msg.find(text)] if m else ""
    reg, reason = humanizer.pick_register(text, context, store)
    return _hz_run(text, context, reg, reason, store)


def slides_reply(topic, message):
    """Build a deck, or ask what it should be about."""
    data = class_store.load(g.uid)
    cls = None
    for cm in classes.CLASS_WORD_RE.finditer(message):
        cls = class_store.find_class(g.uid, cm.group("cls"))
        if cls:
            break
    if not topic and not cls:
        opts = [{"label": f"My {k} notes", "description": f"{len(v)} notes", "send": f"make slides from my {k.lower()} notes"}
                for k, v in list(data.items())[:2]]
        opts += [{"label": t, "description": "Example topic", "send": f"make slides about {t.lower()}"}
                 for t in ("Volcanoes", "The Roman Empire", "Photosynthesis")][:4 - len(opts)]
        return "Sure, I'll make you a slide deck 🎞️", {"agent": "slides", "source": "tool", "ask": {
            "header": "Slides", "question": "What should the slides be about?", "options": opts}}
    use_notes = cls and re.search(r"\bnotes?\b|\bclass\b", message, re.I)
    deck, where = slides.build(topic, brain=brain, ency=brain.encyclopedia,
                               class_notes=(cls, data[cls]) if use_notes else None)
    if not deck:
        return (f"I couldn't find enough about **{topic or cls}** to make slides. If you're offline, try "
                "again when you're online, or give me notes on it first."), {"agent": "slides", "source": "tool"}
    src = {"wikipedia": "from Wikipedia", "encyclopedia": "from the offline encyclopedia",
           "notes": "from your class notes", "brain": "from what I know"}[where]
    return (f"🎞️ Here's your deck on **{deck['title']}** ({len(deck['slides']) + 1} slides, {src}). Flip through it, "
            "present it full screen, pick a theme, or download it for PowerPoint."), \
        {"agent": "slides", "source": "tool", "slides": deck}


@app.post("/api/screen/do")
def screen_do():
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "Screen control only works on this computer."}), 403
    try:
        return jsonify({"ok": True, "message": screen.do((request.get_json(silent=True) or {}).get("id", ""))})
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e)}), 400


@app.get("/api/screenshots/<name>")
def screenshot_file(name):
    if request.remote_addr not in ("127.0.0.1", "::1") or not re.fullmatch(r"shot-[\d-]+\.png", name):
        return jsonify({"error": "Not found."}), 404
    path = screen.SHOTS_DIR / name
    return send_file(path) if path.exists() else (jsonify({"error": "Not found."}), 404)


@app.post("/api/slides/pptx")
def slides_pptx():
    deck = (request.get_json(silent=True) or {}).get("deck")
    if not isinstance(deck, dict) or not isinstance(deck.get("slides"), list):
        return jsonify({"error": "No slides."}), 400
    try:
        data = slides.to_pptx(deck)
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"Couldn't make the PowerPoint ({e})."}), 500
    name = re.sub(r"[^\w -]", "", deck.get("title", "slides"))[:50] or "slides"
    return send_file(io.BytesIO(data), as_attachment=True, download_name=f"{name}.pptx",
                     mimetype="application/vnd.openxmlformats-officedocument.presentationml.presentation")


# ---- 📅 Planner -----------------------------------------------------------------
@app.get("/api/planner")
def planner_list():
    return jsonify({"items": planner.items(g.uid, class_store.load(g.uid)), "classes": list(class_store.load(g.uid))})


@app.post("/api/planner")
def planner_add():
    data = request.get_json(silent=True) or {}
    if not str(data.get("title", "")).strip() or not data.get("date"):
        return jsonify({"error": "Give it a name and a date."}), 400
    try:
        item = planner.add(g.uid, str(data["title"]), str(data["date"]), str(data.get("class", "")))
    except ValueError:
        return jsonify({"error": "That date doesn't look right."}), 400
    return jsonify({"ok": True, "item": item})


@app.post("/api/planner/done")
def planner_done():
    data = request.get_json(silent=True) or {}
    planner.set_done(g.uid, str(data.get("key", "")), bool(data.get("done", True)))
    return jsonify({"ok": True})


@app.post("/api/planner/delete")
def planner_delete():
    planner.delete(g.uid, str((request.get_json(silent=True) or {}).get("key", "")))
    return jsonify({"ok": True})


@app.get("/api/planner.ics")
def planner_ics():
    ics = planner.to_ics(planner.items(g.uid, class_store.load(g.uid), past_days=0))
    return Response(ics, mimetype="text/calendar",
                    headers={"Content-Disposition": "attachment; filename=neural-planner.ics"})


# ---- 🏠 Home screen: what's coming up, and ideas made for you ---------------
@app.get("/api/home")
def home_screen():
    import datetime as dt
    import study
    data = class_store.load(g.uid)
    hour = dt.datetime.now().hour
    hello = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    if aboutme.name(g.uid):
        hello += f", {aboutme.name(g.uid)}"
    due = [d for d in planner.items(g.uid, data, past_days=0) if not d["done"]][:4]
    for d in due:
        d["label"] = classes.dt_label(d["date"])
        d.setdefault("task", d["title"].replace(d.get("class", ""), "", 1).strip() or d["title"])
    ideas = []
    if due:
        ideas.append({"emoji": "🎯", "icon": "quiz", "title": f"Study for {due[0]['class']}",
                      "ask": f"Quiz me on {due[0]['class'].lower()}"})
    for cls in sorted(data, key=lambda k: -data[k][-1]["time"]):
        if len(ideas) >= 2:
            break
        if not any(cls.lower() in i["ask"] for i in ideas):
            ideas.append({"emoji": "🃏", "icon": "cards", "title": f"{cls} flashcards", "ask": f"Flashcards for {cls.lower()}"})
    return jsonify({"hello": hello, "due": due, "ideas": ideas, "classes": len(data)})


# ---- 🔌 MCP tools -----------------------------------------------------------
MCP_ON = os.environ.get("NEURAL_MCP", "1") == "1"
mcp = mcp_client.MCPManager()
if MCP_ON and os.environ.get("NEURAL_MCP_AUTO", "1") == "1":
    # Find MCP servers on this computer (Roblox Studio, Claude Desktop's, ...) and keep them connected.
    def _mcp_start():
        try:
            added = mcp.auto_setup()
            if added:
                print(f"[mcp] Found and added: {', '.join(added)}")
        except Exception as e:  # noqa: BLE001
            print(f"[mcp] Couldn't look for servers: {e}")
        mcp.keep_connected()
    threading.Thread(target=_mcp_start, daemon=True).start()


def local_only():
    """Starting programs is only allowed for someone on this same computer."""
    if not MCP_ON or request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "Tools can only be set up on the computer running Neural."}), 403
    if not is_admin():
        return jsonify({"error": "Admin password needed."}), 403
    return None


@app.post("/api/mcp/discover")
def mcp_discover():
    if (blocked := local_only()):
        return blocked
    added = mcp.auto_setup()
    threading.Thread(target=mcp.connect_all, daemon=True).start()
    return jsonify({"ok": True, "added": added})


@app.get("/api/mcp")
def mcp_status():
    if (blocked := local_only()):
        return blocked
    return jsonify({"servers": mcp.status(connect=request.args.get("connect") == "1"),
                    "neural_server": {"mcpServers": {"neural": mcp_client.neural_server_spec()}}})


@app.post("/api/mcp/servers")
def mcp_add():
    if (blocked := local_only()):
        return blocked
    d = request.get_json(silent=True) or {}
    if not str(d.get("command", "")).strip():
        return jsonify({"error": "A command is needed (for example: npx)."}), 400
    name = mcp.add(str(d.get("name") or "server"), str(d["command"]), d.get("args", ""), d.get("env"))
    try:
        mcp.connect(name)
    except mcp_client.MCPError as e:
        return jsonify({"name": name, "ok": False, "error": str(e)})
    return jsonify({"name": name, "ok": True})


@app.delete("/api/mcp/servers/<name>")
def mcp_remove(name):
    if (blocked := local_only()):
        return blocked
    mcp.remove(name)
    return jsonify({"ok": True})


@app.post("/api/mcp/call")
def mcp_call():
    if (blocked := local_only()):
        return blocked
    d = request.get_json(silent=True) or {}
    server, tool = str(d.get("server", "")), str(d.get("tool", ""))
    try:
        text, is_error = mcp.call(server, tool, d.get("arguments") or {})
    except mcp_client.MCPError as e:
        text, is_error = str(e), True
    reply = f"🔌 **{server} › {tool}**{' (error)' if is_error else ''}\n\n{text}"
    cid = str(d.get("conversation_id") or "")
    if not cid or not memory.get_conversation(cid, g.uid):
        cid = memory.create_conversation(g.uid)
    memory.add_message(cid, "User", f"🔌 Ran {server} › {tool}")
    memory.add_message(cid, "Bot", reply, source="tool", agent="tools")
    return jsonify({"answer": reply, "error": is_error, "conversation_id": cid})


# ---- ▶ Run code ------------------------------------------------------------
RUN_CODE = os.environ.get("NEURAL_RUN_CODE", "1") == "1"


@app.post("/api/run")
def run_code():
    """Run a Python snippet from the chat. Only for someone using Neural on this
    same computer (never over the network), with a time limit."""
    if not RUN_CODE or request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "Running code is only allowed on the computer running Neural."}), 403
    code = str((request.get_json(silent=True) or {}).get("code", ""))
    if not code.strip() or len(code) > 20000:
        return jsonify({"error": "Nothing to run (or the code is too long)."}), 400
    if box.status()["state"] == "on":  # the test box is on: run it there, sealed off from your files
        try:
            out, code_ = box.run("", 20, code, ["python", "-I", "-"])
            return jsonify({"stdout": out, "stderr": "", "exit": code_, "where": "VM"})
        except box.BoxError as e:
            return jsonify({"error": str(e)}), 400
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        try:
            r = subprocess.run([sys.executable, "-I", "-c", code], cwd=tmp, capture_output=True,
                               text=True, timeout=10, encoding="utf-8", errors="replace",
                               stdin=subprocess.DEVNULL)
            out, err, code_ = r.stdout, r.stderr, r.returncode
        except subprocess.TimeoutExpired as e:
            out, err, code_ = (e.stdout or "") if isinstance(e.stdout, str) else "", \
                "Stopped: the code ran longer than 10 seconds.", -1
    return jsonify({"stdout": out[-20000:], "stderr": err[-8000:], "exit": code_})


# ---- ⌨️ Terminal and 🧪 test box ---------------------------------------------
BOX_AGENT = {"agent": None, "busy": threading.Lock(), "stop": threading.Event()}


def my_computer_only():
    """A terminal can do anything you can, so be strict: this computer, Neural's own page, nobody else.
    The custom header stops other websites, the Host check stops fake addresses that point here."""
    host = request.host.rsplit(":", 1)[0].strip("[]")
    ok = (RUN_CODE and request.remote_addr in LOCAL_ADDRS and host in ("127.0.0.1", "localhost", "::1")
          and request.headers.get("X-Neural") == "1" and is_admin()
          and not any(h in request.headers for h in ("X-Forwarded-For", "X-Forwarded-Host", "Forwarded")))
    return None if ok else (jsonify({"error": "The terminal only works on the computer running Neural."}), 403)


def _lines(gen):
    """Send things to the page one line at a time, as they happen."""
    return Response((json.dumps(x) + "\n" for x in gen), mimetype="application/x-ndjson",
                    headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.get("/terminal")
def terminal_page():
    resp = app.send_static_file("terminal.html")
    resp.headers["X-Frame-Options"] = "DENY"      # no other site can put your terminal inside its page
    return resp


@app.get("/api/term")
def term_list():
    if (no := my_computer_only()):
        return no
    return jsonify({"open": [{"id": s.id, "kind": s.kind} for s in list(terminal.sessions.values())], "box": box.status()})


@app.post("/api/term")
def term_open():
    if (no := my_computer_only()):
        return no
    d = request.get_json(silent=True) or {}
    try:
        s = terminal.open_one(d.get("kind"), d.get("cols"), d.get("rows"))
    except (terminal.TerminalError, box.BoxError) as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"id": s.id, "kind": s.kind})


@app.route("/api/term/<tid>", methods=["GET", "POST", "DELETE"])
def term_one(tid):
    if (no := my_computer_only()):
        return no
    s = terminal.sessions.get(tid)
    if not s:
        return jsonify({"error": "That terminal is closed."}), 404
    if request.method == "GET":
        return _lines(s.listen())
    if request.method == "DELETE":
        s.pty.close()
        return jsonify({"ok": True})
    d = request.get_json(silent=True) or {}
    try:
        if "cols" in d:
            s.pty.resize(*terminal.size(d["cols"], d.get("rows")))
        if d.get("text"):
            s.pty.write(str(d["text"]))
    except Exception:  # noqa: BLE001
        return jsonify({"error": "That terminal is closed."}), 404
    return jsonify({"ok": True})


@app.post("/api/box/<what>")
def box_do(what):
    if (no := my_computer_only()):
        return no
    try:
        if what in ("setup", "start", "stop", "reset"):
            getattr(box, what)()
    except box.BoxError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(box.status())


SCREENS = {}   # links to the VM's screen that are open now


@app.route("/api/box/screen/<sid>", methods=["GET", "POST"])
def box_screen(sid):
    """The VM's screen. The page reads one long answer, and sends the mouse and keys as small posts."""
    if (no := my_computer_only()):
        return no
    if request.method == "POST":
        p = SCREENS.get(sid)
        try:
            p.stdin.write(request.get_data())
            return "", 204
        except (AttributeError, OSError, ValueError):
            return jsonify({"error": "The screen is closed."}), 404
    try:
        p = box.screen()
    except box.BoxError as e:
        return jsonify({"error": str(e)}), 400
    SCREENS[sid] = p

    def out():
        try:
            while (part := p.stdout.read(65536)):
                yield part
        finally:
            SCREENS.pop(sid, None)
            p.kill()
            p.wait()
    r = Response(out(), mimetype="application/octet-stream", headers={"Cache-Control": "no-store"})
    r.call_on_close(p.kill)
    return r


@app.route("/api/box/files", methods=["GET", "POST"])
def box_files():
    """List the VM's files, get one (?name=), or put one in."""
    if (no := my_computer_only()):
        return no
    name = request.args.get("name", "")
    try:
        if request.method == "POST":
            data = request.get_data()
            if not name or len(data) > 500_000_000:
                return jsonify({"error": "Files can be up to 500 MB."}), 400
            box.put(name, data)
        elif name:
            return Response(box.fetch(name), mimetype="application/octet-stream",
                            headers={"X-Content-Type-Options": "nosniff", "Content-Disposition": "attachment"})
        return jsonify({"files": box.files()})
    except (box.BoxError, subprocess.TimeoutExpired) as e:
        return jsonify({"error": str(e)}), 400


@app.get("/api/box/models")
def box_models():
    if (no := my_computer_only()):
        return no
    try:
        return jsonify({"models": neural_cli.list_models(), "picked": neural_cli.saved_pick()})
    except neural_cli.ModelError as e:
        return jsonify({"models": [], "error": str(e)})


@app.post("/api/box/ask")
def box_ask():
    """The AI works in the test box. It never gets your own terminal."""
    if (no := my_computer_only()):
        return no
    d = request.get_json(silent=True) or {}
    text, name = str(d.get("text", "")).strip()[:20000], str(d.get("model", ""))
    if d.get("new"):
        BOX_AGENT["agent"] = None
    if not text:
        return jsonify({"ok": True})
    if not box.ready():
        return jsonify({"error": box.status()["help"] or "Turn on the test box first."}), 400
    try:
        model = next((m for m in neural_cli.list_models() if m["name"] == name), None)
    except neural_cli.ModelError as e:
        return jsonify({"error": str(e)}), 400
    if not model:
        return jsonify({"error": "Pick a model first."}), 400
    neural_cli.save_pick(name)

    def work():
        if not BOX_AGENT["busy"].acquire(blocking=False):
            yield {"error": "It's still working on the last thing. Press Stop first."}
            return
        BOX_AGENT["stop"].clear()
        try:
            agent = BOX_AGENT["agent"] = BOX_AGENT["agent"] or boxagent.BoxAgent(model)
            agent.model = model
            yield from agent.answer(text, BOX_AGENT["stop"].is_set)
        except Exception as e:  # noqa: BLE001
            yield {"error": f"Something broke: {type(e).__name__}: {e}"}
        finally:
            BOX_AGENT["busy"].release()
    return _lines(work())


@app.post("/api/box/halt")
def box_halt():
    if (no := my_computer_only()):
        return no
    BOX_AGENT["stop"].set()
    return jsonify({"ok": True})


# ---- Looking things up ---------------------------------------------------
def research_done(job):
    """A background lookup finished: answer in the chat and remember it."""
    q = job["question"]
    if job["status"] == "found":
        answer = f"{job['summary']} (From Wikipedia: {job['title']})"
        text = f"🔎 I looked it up! You asked \"{q}\":\n\n{answer}"
        if job.get("teach", True):
            brain.teach(q, answer)  # (skips greetings like "hi")  # next time it just knows
    elif job["status"] == "not_found":
        text = (f"🔎 I looked up \"{q}\" but couldn't find a good answer. "
                "If you know it, tell me and I'll remember it!")
    else:
        text = f"I couldn't get online to look up \"{q}\" for a few days, so I stopped trying."
    job["message"] = text
    job["entry_id"] = brain.chat_log.add(job["cid"], q, text, "researched", None)
    memory.add_message(job["cid"], "Bot", text, source="researched", agent="research",
                       id=job["entry_id"], rating=None)


researcher = research.Researcher(research_done)


@app.get("/api/research")
def research_status():
    pending, finished = researcher.for_owner(g.uid)
    return jsonify({
        "pending": [{"id": j["id"], "question": j["question"], "cid": j["cid"]} for j in pending],
        "finished": [{k: j.get(k) for k in ("id", "question", "cid", "message", "entry_id", "status")}
                     for j in finished],
    })


@app.post("/api/attach")
def attach():
    """➕ button: read a file and let the Files agent answer questions about it."""
    upload = request.files.get("file")
    if not upload or not upload.filename:
        return jsonify({"error": "No file was sent."}), 400
    cid = request.form.get("conversation_id") or ""
    if not cid or not memory.get_conversation(cid, g.uid):
        cid = memory.create_conversation(g.uid)
    try:
        doc = files.save_file(g.uid, upload.filename, upload.read())
    except files.FileError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:  # noqa: BLE001 - a broken PDF, etc.
        return jsonify({"error": f"I couldn't read that file ({type(e).__name__})."}), 400
    memory.attach_file(cid, g.uid, doc["id"], doc["name"])
    text = (f"📎 I read **{doc['name']}** ({doc['words']:,} words). Ask me anything about it, "
            "like \"what is the file about?\"")
    memory.add_message(cid, "Bot", text, source="file", agent="files")
    return jsonify({"conversation_id": cid, "answer": text, "agent": "files", "source": "file",
                    "file": {"id": doc["id"], "name": doc["name"], "words": doc["words"]}})


@app.post("/api/progress")
def progress():
    """Which steps of a how-to are done, so your place is kept (and is the same on your phone)."""
    data = request.get_json(silent=True) or {}
    done, at = data.get("done"), data.get("at")
    if not (isinstance(done, list) and len(done) <= 40 and all(type(i) is int and 0 <= i < 40 for i in [*done, at])):
        return jsonify({"error": "That isn't a place in the steps."}), 400
    ok = memory.set_progress(str(data.get("conversation_id")), g.uid, str(data.get("id")), {"done": sorted(set(done)), "at": at})
    return jsonify({"ok": True}) if ok else (jsonify({"error": "Message not found"}), 404)


@app.post("/api/feedback")
def feedback():
    data = request.get_json(silent=True) or {}
    rating = data.get("rating")
    if rating not in ("good", "bad", None):
        return jsonify({"error": "rating must be good or bad"}), 400
    entry = brain.chat_log.rate(str(data.get("id")), rating)
    if not entry:
        return jsonify({"error": "Message not found"}), 404
    memory.set_rating(entry["conversation"], entry["id"], rating)
    forgot = 0
    if rating == "bad" and entry.get("source") in ("knowledge", "researched"):
        # 👎 on something it remembered: that memory was wrong, so drop it.
        forgot = brain.forget(text=entry.get("bot", ""))
    return jsonify({"ok": True, "forgot": forgot})


# ---- 💡 What Neural remembers ----------------------------------------------
@app.get("/api/memories")
def memories():
    items = brain.taught.all()
    return jsonify({"memories": [{"i": i, **t} for i, t in enumerate(items)][::-1]})


@app.get("/api/aboutme")
def aboutme_get():
    return jsonify(aboutme.load(g.uid))


@app.post("/api/aboutme/delete")
def aboutme_delete():
    data = request.get_json(silent=True) or {}
    d = aboutme.load(g.uid)
    if data.get("fact"):
        d["facts"].pop(data["fact"], None)
    for k in ("likes", "dislikes"):
        if data.get(k) in d[k]:
            d[k].remove(data[k])
    aboutme.save(g.uid, d)
    return jsonify(d)


@app.post("/api/personalize")
def personalize_run():
    """🎯 Train the Smart model on your chats (or remove that training)."""
    import base_model
    import personalize
    if not is_admin():
        return jsonify({"error": "Admin password needed."}), 403
    mid = base_model.active()
    if not mid:
        return jsonify({"error": "Turn on a Smart model first (Smart model tab)."}), 400
    if base_model.is_strong(mid):
        return jsonify({"error": "Genius models learn from your 👍 and taught answers right away. No training needed."}), 400
    if (request.get_json(silent=True) or {}).get("action") == "remove":
        personalize.remove(mid)
        brain.reload_model()
        return jsonify({"ok": True, "status": personalize.status(mid)})
    st = personalize.status(mid)
    if st["examples"] < st["min"]:
        return jsonify({"error": f"I need at least {st['min']} examples to learn from (answers you taught me or chats "
                                 f"you gave a 👍). You have {st['examples']} so far."}), 400
    if training["running"]:
        return jsonify({"error": "Wait for the current training or download to finish."}), 409
    training.update(running=True, stage="Starting", progress=0, log=[], error=None, stopping=False, big=None, base=None)
    py = sys.executable
    steps = []
    try:
        import peft  # noqa: F401
    except ImportError:
        steps.append(("Installing what it needs", [py, "-m", "pip", "install", "peft"]))
    steps.append(("Learning from your chats", [py, "-u", "personalize.py", mid]))
    threading.Thread(target=run_steps, args=(steps,), daemon=True).start()
    return jsonify({"ok": True})


@app.post("/api/memories/delete")
def memories_delete():
    if not is_admin():
        return jsonify({"error": "Admin password needed."}), 403
    data = request.get_json(silent=True) or {}
    q, a, t = data.get("question"), data.get("answer"), data.get("time")
    n = brain.taught.remove(lambda m: not (m["question"] == q and m["answer"] == a and m.get("time") == t))
    brain.reload_knowledge()
    return jsonify({"ok": True, "removed": n})


# ---- 📓 Classes ----------------------------------------------------------
class_store = classes.Classes()


@app.get("/api/classes")
def classes_list():
    return jsonify({"classes": class_store.load(g.uid)})


@app.post("/api/classes/note")
def classes_add():
    data = request.get_json(silent=True) or {}
    name, text = str(data.get("class", "")).strip(), str(data.get("text", "")).strip()
    if not name or not text:
        return jsonify({"error": "Pick a class and write a note."}), 400
    if len(name) > 40 or len(text) > 20000:
        return jsonify({"error": "That's too long."}), 400
    cls, note = class_store.add_note(g.uid, name, text)
    return jsonify({"ok": True, "class": cls, "note": note})


@app.post("/api/classes/upload")
def classes_upload():
    upload = request.files.get("file")
    name = (request.form.get("class") or "").strip()
    if not upload or not upload.filename or not name:
        return jsonify({"error": "Pick a class and a file."}), 400
    try:
        text = files.extract_text(upload.filename, upload.read())
    except files.FileError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"I couldn't read that file ({type(e).__name__})."}), 400
    if not text.strip():
        return jsonify({"error": "I couldn't find any text in that file."}), 400
    cls, note = class_store.add_note(g.uid, name, text[:200000], source=upload.filename)
    return jsonify({"ok": True, "class": cls, "note": {**note, "text": note["text"][:300]}})


# ---- ✏️ Notes pages (type or draw) ----------------------------------------
import notepages


@app.get("/api/pages")
def pages_list():
    return jsonify({"pages": notepages.pages(g.uid), "classes": sorted(class_store.load(g.uid))})


@app.get("/api/pages/<page_id>")
def pages_get(page_id):
    try:
        page = notepages.load(g.uid, page_id)
    except ValueError:
        page = None
    if not page:
        return jsonify({"error": "That page is gone."}), 404
    return jsonify(page)


@app.post("/api/pages")
def pages_save():
    data = request.get_json(silent=True) or {}
    try:
        page = notepages.save(g.uid, class_store, data)
    except ValueError:
        return jsonify({"error": "Bad page."}), 400
    return jsonify({"ok": True, "id": page["id"], "updated": page["updated"], "title": page["title"],
                    "read": {d["id"]: d["text"] for d in page["drawings"]}})


@app.post("/api/pages/<page_id>/delete")
def pages_delete(page_id):
    try:
        notepages.delete(g.uid, class_store, page_id)
    except ValueError:
        return jsonify({"error": "Bad page."}), 400
    return jsonify({"ok": True})


@app.post("/api/classes/delete")
def classes_delete():
    data = request.get_json(silent=True) or {}
    if data.get("note"):
        class_store.delete_note(g.uid, data.get("class"), data["note"])
    else:
        class_store.delete_class(g.uid, data.get("class"))
    return jsonify({"ok": True})


@app.post("/api/teach")
def teach():
    if not is_admin():
        return jsonify({"error": "Admin password needed to teach."}), 403
    data = request.get_json(silent=True) or {}
    question = str(data.get("question", "")).strip()
    answer = str(data.get("answer", "")).strip()
    if not question or not answer:
        return jsonify({"error": "Both a question and an answer are needed."}), 400
    if len(question) > 300 or len(answer) > 1000:
        return jsonify({"error": "That's too long."}), 400
    brain.teach(question, answer)
    if data.get("id"):
        brain.chat_log.rate(str(data["id"]), "bad")
    return jsonify({"ok": True})


# ---- Brain stats + retraining --------------------------------------------
training = {"running": False, "stage": "", "progress": 0, "log": [], "error": None}


FRESH_STEPS = {"tiny": 800, "small": 3000, "medium": 5000}


def run_steps(steps, finish=None):
    """Run a list of (label, command) steps in the background, with progress."""
    try:
        for i, (label, cmd) in enumerate(steps):
            training.update(stage=label, step_num=i + 1, step_count=len(steps), progress=0)
            proc = subprocess.Popen(cmd, cwd=BASE_DIR, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, bufsize=1,
                                    encoding="utf-8", errors="replace")
            training["proc"] = proc
            for line in proc.stdout:
                line = line.strip()
                training["log"] = (training["log"] + [line])[-8:]
                m = re.match(r"Step (\d+)/(\d+)", line) or re.search(r"(\d+) / (\d+) MB", line)
                if m:
                    training["progress"] = min(1.0, int(m.group(1)) / max(1, int(m.group(2))))
                if "(saved)" in line and brain.neural is None and not training.get("big"):
                    brain.reload_model()  # chat with it while it keeps training
            if training.get("stopping"):
                return
            if proc.wait() != 0:
                last = training["log"][-1] if training["log"] else ""
                raise RuntimeError(f"{label} failed: {last}")
        if finish:
            finish()
        brain.speller = Speller()  # pick up newly learned words
        brain.reload_model()
        training["stage"] = "Done"
    except Exception as e:  # noqa: BLE001
        training["error"] = str(e)
        training["stage"] = "Failed"
    finally:
        training["running"] = False
        training.pop("proc", None)


def run_training(fresh, preset):
    py = sys.executable
    train = [py, "-u", "train.py", "--eval-every", "100"]
    if fresh:
        train += ["--preset", preset, "--steps", str(FRESH_STEPS[preset]), "--dropout", "0.1"]
    else:
        # Keep learning from where it left off, gently, so it doesn't forget.
        train += ["--resume", "--steps", "400", "--lr", "3e-4"]
    run_steps([("Building dataset", [py, "-u", "build_dataset.py"]), ("Training", train)])


# ---- Make Neural smarter: a much bigger model, trained on real text ---------
# Each plan trains on far more text than parameters (10-20 tokens per
# parameter), which is how small models get the most out of their size.
BIG_PLANS = {
    "small": dict(name="Smarter", preset="small", stories_mb=300, edu_mb=1000,
                  pretrain_steps=22000, chat_steps=3000, batch=32, accum=1),      # ~360M tokens
    "medium": dict(name="Much smarter", preset="medium", stories_mb=800, edu_mb=2500,
                   pretrain_steps=25000, chat_steps=4000, batch=16, accum=2),     # ~820M tokens
    "large": dict(name="Biggest", preset="large", stories_mb=1000, edu_mb=6000,
                  pretrain_steps=50000, chat_steps=6000, batch=8, accum=4),       # ~1.6B tokens
}
NEXT_PRETRAIN = SAVE_DIR / "next_pretrain.pt"
ENCYCLOPEDIA_DB = SAVE_DIR / "encyclopedia.db"
NEXT_MODEL = SAVE_DIR / "next_model.pt"


def pretrain_mb():
    return sum(f.stat().st_size for f in PRETRAIN_DIR.glob("*.txt")) / 1e6


def run_big(plan_id):
    plan, py = BIG_PLANS[plan_id], sys.executable
    steps = []
    if pretrain_mb() < 0.8 * (plan["stories_mb"] + plan["edu_mb"] + 150):
        steps.append(("Downloading training text", [py, "-u", "download_data.py", "--wiki-all",
                      "--stories-mb", str(plan["stories_mb"]), "--edu-mb", str(plan["edu_mb"])]))
    if not ENCYCLOPEDIA_DB.exists():
        steps.append(("Building the offline encyclopedia", [py, "-u", "encyclopedia.py", "build"]))
    steps += [
        ("Learning English (the long part)", [py, "-u", "train.py", "--stage", "pretrain",
         "--preset", plan["preset"], "--steps", str(plan["pretrain_steps"]),
         "--batch-size", str(plan["batch"]), "--grad-accum", str(plan["accum"]),
         "--eval-every", "250", "--continue-run", "--out", str(NEXT_PRETRAIN)]),
        ("Building chat data", [py, "-u", "build_dataset.py"]),
        ("Learning to chat", [py, "-u", "train.py", "--stage", "chat", "--init", str(NEXT_PRETRAIN),
         "--steps", str(plan["chat_steps"]), "--lr", "3e-4", "--batch-size", str(plan["batch"]),
         "--eval-every", "200", "--continue-run", "--out", str(NEXT_MODEL)]),
    ]

    def swap_in():
        # Keep the old model as a backup, then switch to the new one.
        if MODEL_FILE.exists():
            os.replace(MODEL_FILE, SAVE_DIR / "chatbot_previous.pt")
        os.replace(NEXT_MODEL, MODEL_FILE)
        if NEXT_PRETRAIN.exists():  # keep the English-trained base for later
            os.replace(NEXT_PRETRAIN, SAVE_DIR / "pretrained_base.pt")

    run_steps(steps, finish=swap_in)


def run_encyclopedia():
    py = sys.executable
    run_steps([("Downloading Simple English Wikipedia", [py, "-u", "download_data.py", "--only", "wiki",
                                                         "--wiki-all"]),
               ("Building the offline encyclopedia", [py, "-u", "encyclopedia.py", "build"])])


@app.post("/api/base")
def use_base():
    """Download and/or switch to a smart base model, or back to Neural's own (id null)."""
    import base_model
    if not is_admin():
        return jsonify({"error": "Admin password needed."}), 403
    mid = (request.get_json(silent=True) or {}).get("id")
    if mid is not None and mid not in base_model.MODELS:
        return jsonify({"error": "Unknown model."}), 400
    needs = [] if mid is None else base_model.needs_install(mid)
    if mid is None or (base_model.downloaded(mid) and not needs):
        base_model.set_active(mid)
        brain.reload_model()
        return jsonify({"ok": True, "active": base_model.active(), "error": brain.model_error})
    if training["running"]:
        return jsonify({"error": "Wait for the current training or download to finish."}), 409
    training.update(running=True, stage="Starting", progress=0, log=[], error=None, stopping=False,
                    big=None, base=mid)

    def finish():
        base_model.set_active(mid)
        if needs and not base_model.use_mlx():
            restart()  # so the newly installed packages are the ones in use

    py = sys.executable
    steps = []
    if needs:  # older installs: add the extra packages it needs
        steps.append(("Installing what it needs", [py, "-m", "pip", "install", "--upgrade", *needs]))
    if not base_model.downloaded(mid):
        steps.append((f"Downloading the {base_model.MODELS[mid]['name']} model",
                      [py, "-u", "base_model.py", "download", mid]))
    threading.Thread(target=run_steps, args=(steps,),
                     kwargs={"finish": finish}, daemon=True).start()
    return jsonify({"ok": True, "downloading": mid})


@app.post("/api/encyclopedia")
def get_encyclopedia():
    if not is_admin():
        return jsonify({"error": "Admin password needed."}), 403
    if training["running"]:
        return jsonify({"error": "Wait for the current training or download to finish."}), 409
    training.update(running=True, stage="Starting", progress=0, log=[], error=None, stopping=False,
                    big=None)
    threading.Thread(target=run_encyclopedia, daemon=True).start()
    return jsonify({"ok": True})


def _base_status():
    import base_model
    st = base_model.status()
    if st["active"]:
        try:
            import personalize
            st["personal"] = personalize.status(st["active"])
        except Exception:  # noqa: BLE001
            pass
    return st


def device_name():
    try:
        import torch
        if torch.cuda.is_available():
            return "gpu"
        if torch.backends.mps.is_available():
            return "mac-gpu"
    except Exception:  # noqa: BLE001
        pass
    return "cpu"


@app.post("/api/train-big")
def train_big():
    if not is_admin():
        return jsonify({"error": "Admin password needed to train."}), 403
    if training["running"]:
        return jsonify({"error": "Already training."}), 409
    plan = (request.get_json(silent=True) or {}).get("plan")
    if plan not in BIG_PLANS:
        return jsonify({"error": "Pick small, medium or large."}), 400
    training.update(running=True, stage="Starting", progress=0, log=[], error=None,
                    stopping=False, big=plan)
    threading.Thread(target=run_big, args=(plan,), daemon=True).start()
    return jsonify({"ok": True})


@app.post("/api/train-stop")
def train_stop():
    if not is_admin():
        return jsonify({"error": "Admin password needed."}), 403
    stop_training()
    training.update(stage="Paused - press the button again to continue", running=False)
    return jsonify({"ok": True})


@app.post("/api/retrain")
def retrain():
    if not is_admin():
        return jsonify({"error": "Admin password needed to retrain."}), 403
    if training["running"]:
        return jsonify({"error": "Already training."}), 409
    body = request.get_json(silent=True) or {}
    fresh = brain.neural is None or bool(body.get("fresh"))
    preset = body.get("preset") if body.get("preset") in FRESH_STEPS else "tiny"
    training.update(running=True, stage="Starting", progress=0, log=[], error=None, stopping=False,
                    big=None)
    threading.Thread(target=run_training, args=(fresh, preset), daemon=True).start()
    return jsonify({"ok": True, "fresh": fresh, "preset": preset})


@app.get("/api/stats")
def stats():
    return jsonify({
        **brain.stats(),
        "last_training": _read_json(TRAIN_INFO_FILE, None),
        "training": {k: v for k, v in training.items() if k != "proc"},
        "device": device_name(),
        "big_in_progress": NEXT_PRETRAIN.exists() or NEXT_MODEL.exists(),
        "base": _base_status(),
        "admin_required": bool(ADMIN_KEY),
    })


# ---- Updates from GitHub -------------------------------------------------
def stop_training():
    """Stop training (the best version so far is already saved)."""
    proc = training.get("proc")
    if proc and proc.poll() is None:
        training["stopping"] = True
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


@app.post("/api/quit")
def quit_neural():
    """The Quit button. Needed when Neural runs without a black window you could close."""
    if (no := my_computer_only()):
        return no
    stop_training()
    terminal.close_all()

    def bye():
        time.sleep(0.4)
        os._exit(0)
    threading.Thread(target=bye, daemon=True).start()
    return jsonify({"ok": True})


def restart():
    """Restart Neural so the update takes effect."""
    stop_training()
    if os.environ.get("NEURAL_LAUNCHER") == "1":
        os._exit(3)  # launcher.py starts us again
    os.execv(sys.executable, [sys.executable] + sys.argv)


@app.get("/api/update")
def update_status():
    return jsonify(updater.state)


@app.post("/api/update/check")
def update_check():
    return jsonify(updater.check())


@app.post("/api/update/apply")
def update_apply():
    if not is_admin():
        return jsonify({"error": "Admin password needed to update."}), 403
    if not updater.apply_async(restart):
        return jsonify({"error": "No update to apply."}), 409
    return jsonify({"ok": True})


@app.post("/api/update/auto")
def update_auto():
    if not is_admin():
        return jsonify({"error": "Admin password needed."}), 403
    updater.set_auto((request.get_json(silent=True) or {}).get("auto"))
    return jsonify(updater.state)


@app.post("/api/update/now")
def update_now():
    """Check GitHub and install right away (used by Claude through MCP)."""
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "Only from this computer."}), 403
    updater.check()
    if not updater.state["available"]:
        return jsonify({"ok": True, "updated": False, "message": "Already up to date."})
    if training["running"]:
        return jsonify({"error": "Neural is training. Try again when it's done."}), 409
    updater.apply_async(restart)
    return jsonify({"ok": True, "updated": True, "message": updater.state["message"]})


@app.post("/api/update/undo")
def update_undo():
    if not is_admin():
        return jsonify({"error": "Admin password needed."}), 403
    if not updater.undo_last(restart):
        return jsonify({"error": "Nothing to undo."}), 409
    return jsonify({"ok": True})


# ---- ☁️ Cloud backup (Supabase) ---------------------------------------------
def _cloud_guard():
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "Cloud backup can only be set up on this computer."}), 403
    if not is_admin():
        return jsonify({"error": "Admin password needed."}), 403
    return None


@app.get("/api/cloud")
def cloud_status():
    return jsonify(cloud.public_status())


@app.post("/api/cloud/connect")
def cloud_connect():
    if (blocked := _cloud_guard()):
        return blocked
    data = request.get_json(silent=True) or {}
    if not data.get("url") or not data.get("key"):
        return jsonify({"error": "Paste your Project URL and secret key."}), 400
    try:
        man = cloud.connect(data["url"], data["key"])
    except cloud.CloudError as e:
        return jsonify({"error": str(e)}), 400
    found = None
    if man:
        found = {"time": man["time"], "files": len(man["files"]),
                 "has_model": "chatbot.pt" in man["files"],
                 "size": sum(f["size"] for f in man["files"].values())}
    return jsonify({"ok": True, "backup": found, "status": cloud.public_status()})


def _cloud_run(kind):
    def job():
        try:
            if kind == "restore":
                stop_training()
                cloud.restore()
                brain.reload_model()
                brain.reload_knowledge()
                threading.Thread(target=mcp.connect_all, daemon=True).start()
                cloud.status["stage"] = "done-restore"
            else:
                cloud.backup(force=kind == "full")
                cloud.status["stage"] = "done-backup"
        except Exception as e:  # noqa: BLE001
            cloud.status["error"] = str(e)
    threading.Thread(target=job, daemon=True).start()


@app.post("/api/cloud/backup")
def cloud_backup():
    if (blocked := _cloud_guard()):
        return blocked
    if cloud.status["busy"]:
        return jsonify({"error": "Already working on it."}), 409
    _cloud_run("backup")
    return jsonify({"ok": True})


@app.post("/api/cloud/restore")
def cloud_restore():
    if (blocked := _cloud_guard()):
        return blocked
    if cloud.status["busy"]:
        return jsonify({"error": "Already working on it."}), 409
    _cloud_run("restore")
    return jsonify({"ok": True})


@app.post("/api/cloud/adopt")
def cloud_adopt():
    """After a restore: this browser becomes "you" from the old computer, so your chats
    and class notes show up here too."""
    if (blocked := _cloud_guard()):
        return blocked
    counts = {}
    for c in memory._load().values():
        if c.get("owner"):
            counts[c["owner"]] = counts.get(c["owner"], 0) + len(c.get("messages", []))
    for f in classes.CLASSES_DIR.glob("*.json"):
        counts[f.stem] = counts.get(f.stem, 0) + 50
    best = max(counts, key=counts.get) if counts else None
    if best and UID_RE.match(best) and best != g.uid:
        g.uid, g.new_uid = best, True  # the cookie gets set on the way out
        return jsonify({"ok": True, "switched": True})
    return jsonify({"ok": True, "switched": False})


@app.post("/api/cloud/settings")
def cloud_settings():
    if (blocked := _cloud_guard()):
        return blocked
    data = request.get_json(silent=True) or {}
    if data.get("disconnect"):
        cloud.CONFIG_FILE.unlink(missing_ok=True)
    elif "auto" in data:
        cloud.save_config({**cloud.load_config(), "auto": bool(data["auto"])})
    return jsonify(cloud.public_status())


def autotrain_if_needed():
    """First run with no model yet: train a tiny starter model in the background.
    Neural still answers from its knowledge while it trains."""
    # Only when there's no model file at all. If one exists (even from a
    # training run that was stopped early), use it instead of starting over.
    if not MODEL_FILE.exists() and cloud.configured():
        # A new computer with cloud backup set up: download the model instead of retraining.
        print("  No model here, but there's a cloud backup - restoring it...")
        _cloud_run("restore")
        return
    if not MODEL_FILE.exists() and not training["running"] \
            and os.environ.get("NEURAL_AUTOTRAIN", "1") == "1":
        print("  No neural network yet - training a starter model in the background...")
        training.update(running=True, stage="Starting", progress=0, log=[], error=None, stopping=False)
        threading.Thread(target=run_training, args=(True, "tiny"), daemon=True).start()


if __name__ == "__main__":
    updater.start_background_checks(restart, busy_fn=lambda: training["running"] or time.time() - last_chat[0] < 90)
    # 🩺 Just updated? Test it first; if it's broken, put the old version back and restart.
    if updater.CHECK_PENDING_FILE.exists():
        import selftest
        problems = selftest.run(app)
        if problems:
            print("  ⚠ The update broke something:", "; ".join(problems))
            if updater.rollback_broken(problems):
                print("  Put the previous version back. Restarting...")
                sys.exit(3)
        else:
            updater.check_passed()
            print("  🩺 Self-check passed.")
    autotrain_if_needed()
    cloud.start_auto_backup(is_busy=lambda: training["running"])
    host = os.environ.get("HOST", "127.0.0.1")
    if host == "127.0.0.1" and phone_cfg().get("enabled"):
        host = "0.0.0.0"  # 📱 phone access on: listen on your Wi-Fi too (the PIN protects it)
        os.environ["NEURAL_HOST_LAN"] = "1"
        print(f"  📱 Phones on your Wi-Fi can open http://{lan_ip()}:{os.environ.get('PORT', 5000)} (PIN in Settings)")
    port = int(os.environ.get("PORT", 5000))
    if not os.environ.get("HOST") and not os.environ.get("NO_BROWSER") and not os.environ.get("NEURAL_RESTARTED"):
        threading.Timer(1.2, lambda: window.open_window(f"http://127.0.0.1:{port}")).start()
    if not os.environ.get("HOST"):
        threading.Thread(target=window.make_shortcut, daemon=True).start()
    print(f"\n  Neural is running at http://127.0.0.1:{port}\n")
    app.run(host=host, port=port, debug=False, threaded=True)
