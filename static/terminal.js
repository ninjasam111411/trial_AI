// The Terminal page: your own terminals and the test box as tabs, and Neural working in the test box.
const $ = (id) => document.getElementById(id);
const make = (tag, cls = "", text = "") => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
const HEAD = { "X-Neural": "1", "Content-Type": "application/json" };

async function call(path, method = "GET", body) {
  let r;
  try { r = await fetch(path, { method, headers: HEAD, body: body ? JSON.stringify(body) : undefined }); }
  catch (_) { throw new Error("Neural isn't running. Start it again, then reload this page."); }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || "That didn't work.");
  return d;
}
async function* lines(r) {              // one JSON thing per line, as they arrive
  const read = r.body.getReader(), dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await read.read();
    if (done) return;
    buf += dec.decode(value, { stream: true });
    const parts = buf.split("\n");
    buf = parts.pop();
    for (const p of parts) if (p) yield JSON.parse(p);
  }
}

// ---------- tabs ----------
const open = [];                        // {id, kind, term, fit, box}
let current = null;
const COLOR = { pc: "#FFB648", box: "#4CC38A" };

function drawTabs() {
  const bar = $("tabs");
  bar.innerHTML = "";
  const chat = make("div", "bTab grad"), back = make("a", "open", "Chat");
  back.href = "/";
  chat.append(back);
  bar.append(chat);
  const n = {};
  for (const t of open) {
    n[t.kind] = (n[t.kind] || 0) + 1;
    const name = (t.kind === "box" ? "Test box" : "This computer") + (n[t.kind] > 1 ? ` ${n[t.kind]}` : "");
    const tab = make("div", "bTab" + (t === current ? " on" : ""));
    tab.style.setProperty("--c", COLOR[t.kind]);
    const go = make("button", "open", name);
    go.type = "button";
    if (t === current) go.setAttribute("aria-current", "page");
    go.onclick = () => show(t);
    const x = make("button", "more");
    x.innerHTML = '<svg aria-hidden="true" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M5 5l8 8M13 5l-8 8"/></svg>';
    x.type = "button"; x.title = `Close ${name}`; x.setAttribute("aria-label", `Close ${name}`);
    x.onclick = () => close(t);
    tab.append(go, x);
    bar.append(tab);
  }
  $("sheet").style.setProperty("--tab", current ? COLOR[current.kind] : "#8FA0B0");
  $("where").textContent = !current ? "No terminal open. Press + Terminal." : current.kind === "box"
    ? "Test box: sealed off from your files and the internet. Its files go away when you reset it or turn it off."
    : "This is your real computer. Only you type here, never the AI.";
}
function show(t) {
  current = t;
  for (const o of open) o.el.hidden = o !== t;
  drawTabs();
  if (t) { fit(t); t.term.focus(); }
}
function fit(t) {
  if (t.el.hidden || !t.el.clientWidth) return;
  t.fit.fit();
  if (t.cols !== t.term.cols || t.rows !== t.term.rows) {
    t.cols = t.term.cols; t.rows = t.term.rows;
    call(`/api/term/${t.id}`, "POST", { cols: t.cols, rows: t.rows }).catch(() => {});
  }
}
function drop(t) {
  const i = open.indexOf(t);
  if (i < 0) return;
  open.splice(i, 1);
  t.term.dispose(); t.el.remove();
  if (current === t) show(open[i] || open[i - 1] || null); else drawTabs();
}
async function close(t) { await call(`/api/term/${t.id}`, "DELETE").catch(() => {}); drop(t); }

function attach({ id, kind }) {
  const el = make("div", "term");
  $("terms").append(el);
  const term = new Terminal({ fontSize: 14, fontFamily: 'ui-monospace, "Cascadia Code", Consolas, Menlo, monospace', cursorBlink: true, scrollback: 5000,
    theme: { background: "#101316", foreground: "#E8EBEE", cursor: COLOR[kind], cursorAccent: "#101316", selectionBackground: "#4A535E" } });
  const fitter = new FitAddon.FitAddon();
  term.loadAddon(fitter);
  term.open(el);
  const t = { id, kind, term, fit: fitter, el };
  // Keys go one after another, in order, even when you type fast.
  let waiting = "", sending = false;
  const flush = async () => {
    if (sending) return;
    sending = true;
    while (waiting) {
      const text = waiting;
      waiting = "";
      try { await call(`/api/term/${id}`, "POST", { text }); } catch (e) { term.write(`\r\n${e.message}\r\n`); break; }
    }
    sending = false;
  };
  term.onData((d) => { if (!t.replay) { waiting += d; flush(); } });
  term.attachCustomKeyEventHandler((e) => {   // Ctrl+C copies when text is selected, Ctrl+V pastes
    if (e.type !== "keydown" || !e.ctrlKey || e.altKey || e.metaKey) return true;
    if (e.key.toLowerCase() === "c" && (term.hasSelection() || e.shiftKey)) { copyText(term.getSelection()); term.clearSelection(); e.preventDefault(); return false; }
    return e.key.toLowerCase() !== "v";
  });
  open.push(t);
  (async () => {
    try {
      const r = await fetch(`/api/term/${id}`, { headers: HEAD });
      if (!r.ok) return drop(t);
      let first = true;
      for await (const text of lines(r)) {
        if (text === null) return drop(t);
        if (first) { first = false; t.replay = true; term.write(text, () => { t.replay = false; }); }  // old output can't answer for you
        else if (text) term.write(text);
      }
      drop(t);
    } catch (_) { term.write("\r\nNeural stopped. Start it again, then reload this page.\r\n"); }
  })();
  return t;
}
async function start(kind) {
  try { show(attach(await call("/api/term", "POST", { kind, cols: current ? current.term.cols : 100, rows: current ? current.term.rows : 30 }))); }
  catch (e) { $("where").textContent = e.message; }
}
$("newPc").onclick = () => start("pc");
$("newBox").onclick = () => start("box");
new ResizeObserver(() => current && fit(current)).observe($("terms"));

// ---------- the test box ----------
let state = "";
function drawBox(s) {
  const was = state;
  state = s.state;
  const on = state === "on", ready = on || state === "off";
  $("boxState").textContent = { on: "Test box is on", off: "Test box is off", building: "Setting up" }[state] || "";
  $("boxState").className = "state" + (on ? " on" : "");
  $("boxOff").hidden = $("boxReset").hidden = !on;
  $("newBox").hidden = !ready;
  $("go").disabled = !ready && !busy;
  const box = $("setup");
  box.hidden = on;
  box.innerHTML = "";
  if (on) return;
  const text = state === "off" ? "The test box is a sealed computer inside yours. Neural can run anything in it without touching your files." : s.help;
  box.append(make("p", s.failed ? "bad" : "", text));
  if (state === "building") {
    box.append(make("pre", "", (s.log || []).join("\n")));
    setTimeout(checkBox, 2000);
    return;
  }
  const b = make("button", "go", { not_built: s.failed ? "Try again" : "Set up the test box", off: "Turn on" }[state] || "Check again");
  b.type = "button";
  b.onclick = () => state === "not_built" ? boxDo("setup") : state === "off" ? boxDo("start") : checkBox();
  if (state === "no_docker") {
    const a = make("a", "", "Get Docker Desktop");
    a.href = "https://www.docker.com/products/docker-desktop/"; a.target = "_blank"; a.rel = "noopener"; a.style.cssText = "color:inherit;font-weight:700;margin-left:12px";
    box.append(b, a);
  } else box.append(b);
  if (was === "building" && ready) b.focus();
}
async function checkBox() { try { drawBox(await call("/api/box/status", "POST")); } catch (e) { $("setup").hidden = false; $("setup").textContent = e.message; } }
async function boxDo(what) {
  if ((what === "reset" || what === "stop") && !confirm("This deletes everything in the test box. Your own files aren't touched. Go on?")) return;
  try { drawBox(await call(`/api/box/${what}`, "POST")); } catch (e) { $("setup").hidden = false; $("setup").textContent = e.message; }
}
$("boxOff").onclick = () => boxDo("stop");
$("boxReset").onclick = () => boxDo("reset");

async function loadModels() {
  const sel = $("model"), d = await call("/api/box/models").catch((e) => ({ models: [], error: e.message }));
  sel.innerHTML = "";
  for (const m of d.models) { const o = make("option", "", `${m.name}${m.cloud ? " (runs online)" : ` · ${m.gb} GB`}`); o.value = m.name; sel.append(o); }
  if (!d.models.length) { const o = make("option", "", d.error || "No Ollama model that can use tools"); o.value = ""; sel.append(o); }
  if (d.models.some((m) => m.name === d.picked)) sel.value = d.picked;
}
// Opened Ollama or Docker Desktop just now? Look again when you come back to this window.
window.addEventListener("focus", () => {
  if (busy) return;
  if (!$("model").value) loadModels();
  if (["no_docker", "docker_off"].includes(state)) checkBox();
});

// ---------- Neural at work ----------
let busy = false;
const log = $("log");
function put(node) {
  const near = log.scrollHeight - log.scrollTop - log.clientHeight < 80;
  if (node) log.append(node);
  if (near) log.scrollTop = log.scrollHeight;
}
function words(node, text) {             // `code` and **bold**
  for (const bit of text.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*)/)) {
    if (/^`.+`$/.test(bit)) node.append(make("code", "", bit.slice(1, -1)));
    else if (/^\*\*.+\*\*$/.test(bit)) node.append(make("b", "", bit.slice(2, -2)));
    else if (bit) node.append(bit);
  }
}
function finish(node, text) {           // code in its own box with Copy
  node.textContent = "";
  let last = 0;
  for (const m of text.matchAll(/```([\w+#-]*)[^\n]*\n([\s\S]*?)(?:```|$)/g)) {
    words(node, text.slice(last, m.index).trim());
    last = m.index + m[0].length;
    const box = make("div", "codeBox"), head = make("div", "codeHead"), copy = make("button", "", "Copy");
    copy.type = "button";
    copy.onclick = () => { copyText(m[2]); copy.textContent = "Copied"; setTimeout(() => (copy.textContent = "Copy"), 1500); };
    head.append(make("span", "", m[1] || "code"), copy);
    box.append(head, make("pre", "", m[2].replace(/\n$/, "")));
    node.append(box);
  }
  words(node, text.slice(last).trim());
}
async function ask(text) {
  busy = true;
  $("go").textContent = "Stop"; $("go").disabled = false;
  put(make("div", "you", text));
  log.scrollTop = log.scrollHeight;
  let say = null, said = "", think = null, tool = null;
  const wait = make("div", "state", "Thinking");
  put(wait);
  const done = () => { if (say) finish(say, said); say = null; said = ""; think = null; };
  try {
    const r = await fetch("/api/box/ask", { method: "POST", headers: HEAD, body: JSON.stringify({ text, model: $("model").value }) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "That didn't work.");
    for await (const e of lines(r)) {
      if (Object.keys(e).length) wait.remove();
      if (e.k) {
        if (!think) { done(); const d = make("details", "think"); d.append(make("summary", "", "Thinking"), think = make("div")); put(d); }
        think.textContent += e.k;
        think.scrollTop = think.scrollHeight;
      }
      if (e.t) { if (!say) { think = null; put(say = make("div", "say")); } said += e.t; say.textContent = said; put(); }
      if (e.tool) {
        done();
        tool = make("details");
        const s = make("summary");
        s.append(make("b", "", e.tool === "box_write" ? "Wrote " : "Ran "), make("code", "", e.what.slice(0, 300)));
        tool.append(s);
        if (e.code) tool.append(make("pre", "", e.code));
        put(tool);
      }
      if (e.out !== undefined && tool) {
        if (e.bad) { tool.open = true; tool.querySelector("summary").classList.add("bad"); }
        if (e.bad || !tool.querySelector("pre")) tool.append(make("pre", e.bad ? "bad" : "", e.out));
        put(wait);
      }
      if (e.error) { done(); put(make("div", "bad", e.error)); }
    }
  } catch (e) { put(make("div", "bad", e.message)); }
  done();
  wait.remove();
  busy = false;
  $("go").textContent = "Ask";
  checkBox();
}
$("ask").onsubmit = (e) => {
  e.preventDefault();
  if (busy) { call("/api/box/halt", "POST").catch(() => {}); return; }
  const text = $("what").value.trim();
  if (!text) return $("what").focus();
  $("what").value = "";
  ask(text);
};
$("what").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!busy && !$("go").disabled) $("ask").requestSubmit(); } };
$("fresh").onclick = async () => { if (busy) return; await call("/api/box/ask", "POST", { new: true }).catch(() => {}); log.innerHTML = ""; $("what").focus(); };

(async () => {
  loadModels();
  try {
    const d = await call("/api/term");
    drawBox(d.box);
    for (const t of d.open) attach(t);
    if (open.length) show(open[0]); else await start("pc");
  } catch (e) { drawTabs(); $("where").textContent = e.message; $("setup").hidden = false; $("setup").textContent = e.message; $("go").disabled = true; }
})();
