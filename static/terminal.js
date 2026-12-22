// The Terminal page: your own terminals and the VM as tabs, and Neural working in the VM.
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
const COLOR = { pc: "#7FA9E0", box: "#6FBF97", screen: "#6FBF97" };
const NAMES = { pc: "This computer", box: "VM terminal", screen: "VM screen" };
const ONLY = new URLSearchParams(location.search).has("screen");      // this window shows just the VM's screen
if (ONLY) { document.body.classList.add("only"); document.title = "Neural's VM"; }
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const inks = (kind) => ({ background: css("--k-desk"), foreground: css("--k-words"), cursor: COLOR[kind], cursorAccent: css("--k-desk"), selectionBackground: css("--k-raise2") });
addEventListener("neural-look", () => { for (const t of open) if (t.term) t.term.options.theme = inks(t.kind); });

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
    const name = NAMES[t.kind] + (n[t.kind] > 1 ? ` ${n[t.kind]}` : "");
    const tab = make("div", "bTab" + (t === current ? " on" : ""));
    tab.style.setProperty("--c", COLOR[t.kind]);
    const go = make("button", "open", name);
    go.type = "button";
    if (t === current) go.setAttribute("aria-current", "page");
    go.onclick = () => show(t);
    const x = make("button", "more");
    x.innerHTML = '<svg aria-hidden="true" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M5 5l8 8M13 5l-8 8"/></svg>';
    x.type = "button"; x.title = `Close ${name}`; x.setAttribute("aria-label", `Close ${name}`);
    x.onclick = () => shut(t);
    tab.append(go);
    if (t.kind !== "screen") tab.append(x);
    bar.append(tab);
  }
  $("where").textContent = !current ? "No terminal open. Press + Terminal." : current.kind === "pc"
    ? "This is your real computer. Only you type here, never the AI."
    : "The VM can't reach your files or the internet. Resetting it or turning it off deletes what's inside.";
  $("filesBtn").hidden = $("popBtn").hidden = !current || current.kind === "pc";
  $("popBtn").hidden = $("popBtn").hidden || current.kind !== "screen" || ONLY;
  if (!current || current.kind === "pc") $("files").hidden = true;
}
function show(t, focus = true) {
  current = t;
  for (const o of open) o.el.hidden = o !== t;
  drawTabs();
  if (t && t.term) { fit(t); if (focus) t.term.focus(); }
  if (t && t.kind === "screen") watch(t, focus);
}
function fit(t) {
  if (!t.term || t.el.hidden || !t.el.clientWidth) return;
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
  if (t.term) t.term.dispose();
  if (t.rfb) { t.rfb.disconnect(); t.rfb = null; }
  t.el.remove();
  if (current === t) show(open[i] || open[i - 1] || null); else drawTabs();
}
// ---------- the VM's screen ----------
const uid = () => [...crypto.getRandomValues(new Uint8Array(12))].map((b) => b.toString(16).padStart(2, "0")).join("");
class Pipe {                            // looks like a WebSocket to noVNC, but goes through Neural's own locked-down pages
  constructor() { Object.assign(this, { readyState: "connecting", binaryType: "arraybuffer", protocol: "", onopen: null, onmessage: null, onclose: null, onerror: null }); this.path = `/api/box/screen/${uid()}`; this.stop = new AbortController(); this.out = []; this.run(); }
  async run() {
    try {
      const r = await fetch(this.path, { headers: HEAD, signal: this.stop.signal });
      if (!r.ok) throw new Error();
      this.readyState = "open";
      this.onopen?.();
      const read = r.body.getReader();
      for (;;) {
        const { value, done } = await read.read();
        if (done) break;
        this.onmessage?.({ data: value.slice().buffer });
      }
    } catch (_) { /* closed */ }
    this.readyState = "closed";
    this.onclose?.({ code: 1000, reason: "", wasClean: true });
  }
  send(data) { this.out.push(new Uint8Array(data.buffer ? data.slice() : data)); this.flush(); }
  async flush() {                       // one at a time, so keys and clicks stay in order
    if (this.busy) return;
    this.busy = true;
    while (this.out.length && this.readyState === "open") {
      const all = new Blob(this.out);
      this.out = [];
      try { await fetch(this.path, { method: "POST", headers: { "X-Neural": "1", "Content-Type": "application/octet-stream" }, body: all }); } catch (_) { break; }
    }
    this.busy = false;
  }
  close() { this.readyState = "closing"; this.stop.abort(); }
}
let own = null;                         // the VM's own window, when it's open
async function watch(t, focus) {
  if (own && !own.closed) {
    t.el.replaceChildren(Object.assign(make("button", "go", "Bring the VM back here"), { type: "button", onclick: () => own.close() }));
    return;
  }
  if (t.rfb) { if (focus) t.rfb.focus(); return; }
  if (t.starting) return;
  t.starting = true;
  const { default: RFB } = await import("/static/vendor/novnc/core/rfb.js");
  t.starting = false;
  if (!open.includes(t) || t.rfb) return;
  t.el.replaceChildren();
  const rfb = t.rfb = new RFB(t.el, new Pipe(), { shared: true });
  rfb.scaleViewport = rfb.resizeSession = true;
  rfb.background = "transparent";
  rfb.addEventListener("connect", () => { t.tries = 0; if (focus) rfb.focus(); });
  rfb.addEventListener("disconnect", () => {
    if (t.rfb !== rfb) return;
    t.rfb = null;
    if (!open.includes(t)) return;
    t.tries = (t.tries || 0) + 1;
    if (t.tries > 4) return t.el.replaceChildren(make("p", "where", "The VM's screen isn't answering. Press Reset, or set the VM up again."));
    setTimeout(() => current === t && watch(t, false), 1500);
  });
}
function screenTab(on) {
  const t = open.find((o) => o.kind === "screen");
  if (on && !t) {
    const el = make("div", "vm");
    el.hidden = true;
    $("terms").append(el);
    open.push({ kind: "screen", el });
    if (ONLY || !current) show(open[open.length - 1]); else drawTabs();
  } else if (!on && t) drop(t);
}
$("popBtn").onclick = () => {
  const t = open.find((o) => o.kind === "screen");
  own = window.open("/terminal?screen", "neural-vm", "popup,width=1300,height=900");
  if (!own) { $("where").textContent = "Your browser blocked the new window. Allow pop-ups for Neural, then try again."; return; }
  if (t.rfb) { const r = t.rfb; t.rfb = null; r.disconnect(); }
  watch(t, false);
  const back = setInterval(() => { if (own.closed) { clearInterval(back); if (current === t) watch(t, false); else t.el.replaceChildren(); } }, 500);
};

// ---------- the VM's files ----------
const sizeText = (n) => n < 1000 ? `${n} bytes` : n < 1e6 ? `${(n / 1000).toFixed(1)} KB` : `${(n / 1e6).toFixed(1)} MB`;
function drawFiles(list) {
  const box = $("fileList");
  box.replaceChildren();
  if (!list.length) box.append(make("p", "where", "Nothing in the VM yet. Ask Neural to build something."));
  for (const f of list) {
    const row = make("div", "file"), save = make("button", "quiet", "Save to my computer");
    save.type = "button";
    save.onclick = async () => {
      const r = await fetch(`/api/box/files?name=${encodeURIComponent(f.name)}`, { headers: HEAD });
      if (!r.ok) return;
      const a = make("a");
      a.href = URL.createObjectURL(await r.blob());
      a.download = f.name.split("/").pop();
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    };
    row.append(make("span", "", f.name), make("small", "", sizeText(f.size)), save);
    box.append(row);
  }
}
async function openFiles() {
  $("files").hidden = false;
  try { drawFiles((await call("/api/box/files")).files); } catch (e) { $("fileList").textContent = e.message; }
}
$("filesBtn").onclick = () => $("files").hidden ? openFiles() : ($("files").hidden = true);
$("filesX").onclick = () => { $("files").hidden = true; $("filesBtn").focus(); };
$("putFile").onchange = async (e) => {
  for (const f of e.target.files) {
    const r = await fetch(`/api/box/files?name=${encodeURIComponent(f.name)}`, { method: "POST", headers: { "X-Neural": "1", "Content-Type": "application/octet-stream" }, body: f });
    const d = await r.json().catch(() => ({ error: "That didn't work." }));
    if (d.error) { $("fileList").textContent = d.error; break; }
    drawFiles(d.files);
  }
  e.target.value = "";
};

async function shut(t) { await call(`/api/term/${t.id}`, "DELETE").catch(() => {}); drop(t); }

function attach({ id, kind }) {
  const el = make("div", "term");
  $("terms").append(el);
  const term = new Terminal({ fontSize: 14, fontFamily: 'ui-monospace, "Cascadia Code", Consolas, Menlo, monospace', cursorBlink: true, scrollback: 5000,
    theme: inks(kind) });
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
  try { show(attach(await call("/api/term", "POST", { kind, cols: current?.cols || 100, rows: current?.rows || 30 }))); }
  catch (e) { $("where").textContent = e.message; }
}
$("newPc").onclick = () => start("pc");
$("newBox").onclick = () => start("box");
new ResizeObserver(() => current && fit(current)).observe($("terms"));

// ---------- turning the VM on and off ----------
let state = "";
function drawBox(s) {
  const was = state;
  state = s.state;
  const on = state === "on", ready = on || state === "off";
  $("boxState").textContent = { on: "VM is on", off: "VM is off", building: "Setting up" }[state] || "";
  $("boxState").className = "state" + (on ? " on" : "");
  $("boxOff").hidden = $("boxReset").hidden = !on;
  $("newBox").hidden = !ready;
  screenTab(on);
  $("go").disabled = !ready && !busy;
  const box = $("setup");
  box.hidden = on;
  box.innerHTML = "";
  if (on) return;
  const text = state === "off" ? "The VM is a sealed computer inside yours, with its own screen. Neural can run anything in it without touching your files." : s.help;
  box.append(make("p", s.failed ? "bad" : "", text));
  if (state === "building") {
    box.append(make("pre", "", (s.log || []).join("\n")));
    setTimeout(checkBox, 2000);
    return;
  }
  const b = make("button", "go", { not_built: s.failed ? "Try again" : "Set up the VM", off: "Turn on" }[state] || "Check again");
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
  if ((what === "reset" || what === "stop") && !confirm("This deletes everything in the VM. Your own files aren't touched. Go on?")) return;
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
  const vm = open.find((o) => o.kind === "screen");
  if (vm && current !== vm) show(vm, false);        // so you can watch it work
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
    if (ONLY) return;
    for (const t of d.open) attach(t);
    const first = open.find((t) => t.term);
    if (first) show(first); else await start("pc");
  } catch (e) { drawTabs(); $("where").textContent = e.message; $("setup").hidden = false; $("setup").textContent = e.message; $("go").disabled = true; }
})();
