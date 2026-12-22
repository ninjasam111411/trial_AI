// Neural chat app
const $ = (sel) => document.querySelector(sel);
const thread = $("#thread");
const messagesEl = $("#messages");
const input = $("#input");
const send = $("#send");

const SOURCES = {
  knowledge: "knowledge",
  neural: "neural net",
  calculator: "calculator",
  spelling: "spelling",
  letters: "letter counter",
  code: "your code",
  tool: "tool",
  classes: "your notes",
  encyclopedia: "offline encyclopedia",
  learned: "learned from you",
  researched: "looked it up",
  researching: "researching",
  fallback: "doesn't know yet",
};

let currentId = null;
let busy = false;

// ---------- small helpers ----------
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch {} },
};

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json" };
  const key = store.get("neural-admin-key");
  if (key) headers["X-Admin-Key"] = key;
  const res = await fetch(path, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (res.status === 403 && /password/i.test(data.error || "")) {
    const entered = prompt("This Neural is protected. Enter the admin password:");
    if (entered) { store.set("neural-admin-key", entered); return api(path, options); }
  }
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

// Safe, tiny markdown: paragraphs, lists, **bold**, `code`, ```blocks```.
function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function inline(s) {
  return s.replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|[\s(])[*_]([^*_\s][^*_]*)[*_](?=$|[\s.,!?;:)])/g, "$1<i>$2</i>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)"'<>]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
}
// Code blocks: language label, simple colors, Copy and Save-as-file buttons.
const CODE_EXT = { python: "py", py: "py", javascript: "js", js: "js", html: "html", css: "css",
  lua: "lua", luau: "lua", json: "json", bash: "sh", sh: "sh", bat: "bat", java: "java",
  c: "c", cpp: "cpp", sql: "sql", text: "txt", txt: "txt" };
const KEYWORDS = new Set(("def return if elif else for while in import from as class try except finally " +
  "with lambda pass break continue and or not is None True False print local function end then do " +
  "repeat until nil const let var new this async await switch case default typeof true false null " +
  "public private static void int float string bool").split(" "));

function guessLang(code) {
  if (/^\s*(def |import |print\()/m.test(code)) return "python";
  if (/\b(local |game:GetService|\bend\b)/.test(code)) return "lua";
  if (/<\/?[a-z][\s\S]*>/i.test(code)) return "html";
  if (/\b(const|let|function)\b/.test(code)) return "javascript";
  return "text";
}

function highlight(code, lang) {
  if (lang === "text" || lang === "html") return escapeHtml(code);
  const comment = lang === "lua" ? "--[^\\n]*" : lang === "python" ? "#[^\\n]*" : "\\/\\/[^\\n]*";
  const re = new RegExp(`(${comment}|^\\s*#(?:include|define|if\\w*|endif)\\b)|("(?:[^"\\\\\\n]|\\\\.)*"|'(?:[^'\\\\\\n]|\\\\.)*')|(\\b\\d+(?:\\.\\d+)?\\b)|([A-Za-z_]\\w*)`, "gm");
  let out = "", last = 0, m;
  while ((m = re.exec(code))) {
    out += escapeHtml(code.slice(last, m.index));
    const [tok, c, s, n, w] = m;
    if (c) out += `<span class="${lang !== "python" && /^\s*#/.test(c) ? "tk-k" : "tk-c"}">${escapeHtml(tok)}</span>`;
    else if (s) out += `<span class="tk-s">${escapeHtml(tok)}</span>`;
    else if (n) out += `<span class="tk-n">${tok}</span>`;
    else if (KEYWORDS.has(w)) out += `<span class="tk-k">${tok}</span>`;
    else out += escapeHtml(tok);
    last = re.lastIndex;
  }
  return out + escapeHtml(code.slice(last));
}

// Click `short code` in a sentence to copy it too.
document.addEventListener("click", (e) => {
  const c = e.target.closest(".bubble code");
  if (c && !c.closest("pre") && !String(getSelection())) copyText(c.textContent).then((ok) => ok && toast("Copied"));
});

const RUNNABLE = new Set(["python", "py", "javascript", "js", "html"]);

function codeBlock(lang, code) {
  code = code.replace(/\n$/, "");
  lang = (lang || guessLang(code)).toLowerCase();
  return `<div class="code"><div class="code-head"><span>${escapeHtml(lang)}</span>` +
    (RUNNABLE.has(lang) ? `<button type="button" data-code="run" data-lang="${lang}">▶ ${lang === "html" ? "Preview" : "Run"}</button>` : "") +
    `<button type="button" data-code="copy">⧉ Copy</button>` +
    `<button type="button" data-code="save" data-ext="${CODE_EXT[lang] || "txt"}">Save file</button></div>` +
    `<pre><code>${highlight(code, lang)}</code></pre></div>`;
}

function renderMarkdown(text) {  // (splitCode is in code.js)
  return splitCode(text).map((p) => ("code" in p ? codeBlock(p.lang, p.code) : renderText(p.text))).join("");
}

const TABLE_RULE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
function tableCells(line) { return line.trim().replace(/^\||\|$/g, "").split("|").map((c) => inline(c.trim())); }

function renderText(part) {
  let html = "", list = null;
  const lines = escapeHtml(part).split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const h = line.match(/^\s*#{1,6}\s+(.*)/);
    const isTable = line.includes("|") && TABLE_RULE.test(lines[i + 1] || "") && lines[i + 1].includes("-");
    if (h || isTable || /^\s*([-*_])\s*(\1\s*){2,}$/.test(line)) {
      if (list) { html += `</${list}>`; list = null; }
      if (h) html += `<h4>${inline(h[1])}</h4>`;
      else if (isTable) {
        html += `<div class="md-table"><table><tr>${tableCells(line).map((c) => `<th>${c}</th>`).join("")}</tr>`;
        for (i += 2; i < lines.length && lines[i].includes("|"); i++) html += `<tr>${tableCells(lines[i]).map((c) => `<td>${c}</td>`).join("")}</tr>`;
        i--;
        html += "</table></div>";
      } else html += "<hr>";
      continue;
    }
    const ul = line.match(/^\s*[-*•]\s+(.*)/), ol = line.match(/^\s*(\d+)[.)]\s+(.*)/);
    const kind = ul ? "ul" : ol ? "ol" : null;
    if (list && kind !== list) { html += `</${list}>`; list = null; }
    if (kind) {
      // (keeps counting 1, 2, 3 when there's text or bullets between the steps)
      if (!list) { html += ol && +ol[1] > 1 ? `<ol start="${+ol[1]}">` : `<${kind}>`; list = kind; }
      html += `<li>${inline(ul ? ul[1] : ol[2])}</li>`;
    } else if (line.trim()) html += `<p>${inline(line)}</p>`;
  }
  if (list) html += `</${list}>`;
  return html;
}

// ▶ Run: Python on this computer, JavaScript in a sandboxed worker, HTML as a preview.
function showRunOutput(block, text, isError) {
  let out = block.querySelector(".run-out");
  if (!out) { out = el("pre", "run-out"); block.append(out); }
  out.classList.toggle("error", !!isError);
  out.textContent = text || "(no output)";
  scrollDown();
}

function runJs(code) {
  return new Promise((resolve) => {
    const src = `const out=[];const fmt=(a)=>a.map(x=>typeof x==="object"?JSON.stringify(x):String(x)).join(" ");
      console.log=(...a)=>out.push(fmt(a));console.error=(...a)=>out.push("Error: "+fmt(a));
      onmessage=(e)=>{try{const r=(0,eval)(e.data);if(r!==undefined&&!out.length)out.push(fmt([r]));postMessage({out:out.join(String.fromCharCode(10))});}
      catch(err){postMessage({out:out.join(String.fromCharCode(10)),err:String(err)});}};`;
    const w = new Worker(URL.createObjectURL(new Blob([src], { type: "text/javascript" })));
    const timer = setTimeout(() => { w.terminate(); resolve({ out: "", err: "Stopped: ran longer than 5 seconds." }); }, 5000);
    w.onmessage = (e) => { clearTimeout(timer); w.terminate(); resolve(e.data); };
    w.postMessage(code);
  });
}

function previewHtml(code) {
  const m = el("div", "modal");
  const card = el("div", "modal-card wide");
  const head = el("div", "modal-head");
  head.append(el("h2", "", "▶ Preview"));
  const x = el("button", "icon-btn", "✕"); x.onclick = () => m.remove();
  head.append(x);
  const frame = el("iframe", "preview-frame");
  frame.setAttribute("sandbox", "allow-scripts");  // can't reach Neural or your files
  frame.srcdoc = code;
  card.append(head, frame);
  m.append(card);
  m.onclick = (e) => { if (e.target === m) m.remove(); };
  document.body.append(m);
}

async function runCode(block, lang, code, btn) {
  if (lang === "html") return previewHtml(code);
  btn.disabled = true;
  btn.textContent = "⏳ Running";
  try {
    if (lang === "javascript" || lang === "js") {
      const r = await runJs(code);
      showRunOutput(block, [r.out, r.err].filter(Boolean).join("\n"), !!r.err);
    } else {
      const r = await api("/api/run", { method: "POST", body: JSON.stringify({ language: "python", code }) });
      showRunOutput(block, [r.stdout, r.stderr].filter(Boolean).join("\n"), r.exit !== 0);
    }
  } catch (err) {
    showRunOutput(block, err.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "▶ Run";
  }
}

function downloadText(name, content) {
  const url = URL.createObjectURL(new Blob([content], { type: "text/plain" }));
  const a = el("a"); a.href = url; a.download = name;
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

document.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-code]");
  if (!btn) return;
  const block = btn.closest(".code");
  const code = block.querySelector("code").textContent;
  if (btn.dataset.code === "run") return runCode(block, btn.dataset.lang, code, btn);
  if (btn.dataset.code === "copy") {
    copyText(code);
    toast("Code copied");
  } else {
    downloadText(`neural-code.${btn.dataset.ext}`, code);
    toast(`Saved neural-code.${btn.dataset.ext}`, "good");
  }
});

// Little message that pops up at the bottom of the screen.
function toast(text, kind = "") {
  let holder = document.getElementById("toasts");
  if (!holder) { holder = el("div"); holder.id = "toasts"; document.body.append(holder); }
  const t = el("div", "toast " + kind, text);
  holder.append(t);
  setTimeout(() => t.classList.add("out"), 2600);
  setTimeout(() => t.remove(), 3000);
}

function scrollDown() { messagesEl.scrollTop = messagesEl.scrollHeight; }

// ---------- thinking orbs ----------
const orbs = new Set();
function makeOrb(canvas, state, size) {
  if (!window.ThinkingOrbs) return null;
  const orb = ThinkingOrbs.createOrb(canvas, {
    state, size, dark: document.documentElement.dataset.theme !== "light",
  });
  orbs.add(orb);
  return orb;
}
function dropOrb(orb) { if (orb) { orb.destroy(); orbs.delete(orb); } }

// ---------- theme ----------
function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  $("#theme").innerHTML = "";
  $("#theme").append(icon(t === "dark" ? "sun" : "moon", 15), t === "dark" ? " Light mode" : " Dark mode");
  store.set("neural-theme", t);
  orbs.forEach((o) => o.setDark(t !== "light"));
}
applyTheme(store.get("neural-theme") || "dark");
$("#theme").onclick = () =>
  applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");

// ---------- sidebar ----------
// The icons are always there. The chat list opens beside them, and stays how you left it.
const phone = matchMedia("(max-width: 800px)");
function showChats(on, keep = true) {
  document.body.classList.toggle("chats-open", on);
  $("#open-chats").setAttribute("aria-expanded", String(on));
  if (keep) store.set("neural-chats-open", on ? "yes" : "no");
}
showChats(store.get("neural-chats-open") === "yes", false);
$("#open-chats").onclick = () => showChats(!document.body.classList.contains("chats-open"));
$("#open-side").onclick = () => { showChats(true, false); document.body.classList.add("side-open"); };
$("#scrim").onclick = () => document.body.classList.remove("side-open");
$("#close-side").onclick = () => { if (phone.matches) document.body.classList.remove("side-open"); else { showChats(false); $("#open-chats").focus(); } };

function dayGroup(ts) {
  const d = new Date(ts * 1000), now = new Date();
  const days = Math.floor((new Date(now.toDateString()) - new Date(d.toDateString())) / 86400000);
  return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? "Previous 7 days" : "Older";
}

async function loadChatList() {
  const q = $("#chat-search").value.trim();
  const chats = await api(q ? `/api/search?q=${encodeURIComponent(q)}` : "/api/conversations");
  const list = $("#chat-list");
  list.innerHTML = "";
  if (!chats.length) list.append(el("div", "empty-list", q ? "No chats match that." : "No chats yet. Say hi!"));
  let group = null;
  for (const c of chats) {
    const g = q ? "Results" : dayGroup(c.updated);
    if (g !== group) { list.append(el("div", "side-label", g)); group = g; }
    const item = el("div", "chat-item" + (c.id === currentId ? " active" : ""));
    item.append(el("span", "", c.title));
    const ren = el("button", "item-act", "✎");
    ren.title = "Rename";
    ren.onclick = (e) => { e.stopPropagation(); renameChat(c.id, c.title); };
    const del = el("button", "item-act del", "🗑");
    del.title = "Delete chat";
    del.onclick = async (e) => {
      e.stopPropagation();
      if (!confirm("Delete this chat?")) return;
      await api(`/api/conversations/${c.id}`, { method: "DELETE" });
      if (c.id === currentId) newChat();
      loadChatList();
    };
    item.append(ren, del);
    item.onclick = () => openChat(c.id);
    list.append(item);
  }
  // Notebooks show up here too, like chats (they open in the Notebooks page).
  try {
    const nbs = (await api("/api/nb")).notebooks.filter((n) => !q || n.name.toLowerCase().includes(q.toLowerCase()));
    if (nbs.length) {
      list.append(el("div", "side-label", "Notebooks"));
      for (const n of nbs.slice(0, 8)) {
        const item = el("a", "chat-item nb-item");
        item.href = `/notebooks#${n.id}`;
        item.append(icon("notebooks", 14), el("span", "", n.name));
        list.append(item);
      }
    }
  } catch {}
  $("#rename-chat").hidden = $("#export-chat").hidden = !currentId;
}

async function renameChat(id, title) {
  const name = prompt("Rename chat:", title);
  if (!name || !name.trim()) return;
  await api(`/api/conversations/${id}`, { method: "PATCH", body: JSON.stringify({ title: name.trim() }) });
  if (id === currentId) $("#title").textContent = name.trim();
  loadChatList();
}

let searchTimer = null;
// Browsers sometimes fill a saved login name in here, which would hide every chat. Only you can type in it.
for (const ev of ["pointerdown", "focus"]) $("#chat-search").addEventListener(ev, (e) => { e.target.readOnly = false; });
$("#chat-search").addEventListener("blur", (e) => { e.target.readOnly = true; });
$("#chat-search").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(loadChatList, 200); });
$("#rename-chat").onclick = () => currentId && renameChat(currentId, $("#title").textContent);
$("#export-chat").onclick = async () => {
  if (!currentId) return;
  const c = await api(`/api/conversations/${currentId}`);
  const lines = [`# ${c.title}`, ""];
  for (const m of c.messages) lines.push(`**${m.role === "User" ? "You" : "Neural"}:** ${m.message}`, "");
  downloadText(`${c.title.replace(/[^\w -]+/g, "").trim() || "chat"}.md`, lines.join("\n"));
  toast("Chat downloaded", "good");
};

function newChat() {
  loadHome();
  currentId = null;
  thread.innerHTML = "";
  showAttached(null, true);
  $("#empty").hidden = false;
  $("#title").textContent = "New chat";
  nameInput();
  document.body.classList.remove("side-open");
  loadChatList();
  input.focus();
}
$("#new-chat").onclick = newChat;

async function openChat(id) {
  const convo = await api(`/api/conversations/${id}`);
  currentId = id;
  thread.innerHTML = "";
  showAttached(null, true);
  (convo.file_names || []).forEach((n) => showAttached(n));
  $("#empty").hidden = convo.messages.length > 0;
  $("#title").textContent = convo.title;
  let lastUser = "";
  for (const m of convo.messages) {
    if (m.role === "User") { addUser(m.message, m.corrected); lastUser = m.message; }
    else addBot(m.message, m.source, m.id, lastUser, m.rating, false,
                { agent: m.agent, options: m.options, file: m.file, route: m.route,
                  quiz: m.quiz, cards: m.cards, ask: m.ask, slides: m.slides, action: m.action, image: m.image,
                  steps: m.steps, secs: m.secs, ultron: m.ultron, howto: m.howto, progress: m.progress, cid: id, old: true });
  }
  nameInput();
  document.body.classList.remove("side-open");
  loadChatList();
  scrollDown();
}

// ---------- messages ----------
function addReadAs(msg, corrected) {
  if (!corrected) return;
  const note = el("div", "read-as", "✎ Read as: ");
  note.append(el("b", "", corrected));
  msg.append(note);
}

function addUser(text, corrected) {
  const msg = el("div", "msg user" + (text.length <= 110 && !text.includes("\n") ? " short" : ""));  // short questions read like headings
  msg.append(el("div", "bubble", text));
  addReadAs(msg, corrected);
  thread.append(msg);
  scrollDown();
  return msg;
}

function agentChip(agentId, consulted) {
  const a = agentsById[agentId];
  if (!a) return null;
  const chip = el("span", "chip agent");
  chip.append(icon(a.id, 13), a.name);
  chip.style.color = a.color;
  chip.style.borderColor = a.color + "66";
  const asked = (consulted || []).map((c) => agentsById[c.id] ?
    `${agentsById[c.id].name} ${Math.round(c.score * 100)}%` : "").filter(Boolean);
  chip.title = asked.length ? `Neural asked: ${asked.join(", ")}` : `${a.name} agent`;
  chip.onclick = () => openAgents(agentId);
  return chip;
}

function addBot(text, source, id, question, rating, animate = false, extra = {}) {
  const msg = el("div", "msg bot");
  const body = el("div", "body");
  const bubble = el("div", "bubble");
  const steps = StepsView.saved(extra.steps, extra.secs || 0);  // 💭 click to see how it got the answer
  if (steps) body.append(steps);
  body.append(bubble);
  msg.append(body);
  thread.append(msg);

  const meta = el("div", "meta");
  // The path the question took, e.g. 🧮 Math → 🧠 Neural → 🔎 Researcher
  const route = (extra.route || []).filter((id) => agentsById[id]);
  if (route.length > 1) {
    const r = el("span", "route");
    r.title = "The agent you picked didn't know, so it was handed on";
    route.forEach((id, i) => {
      if (i) r.append(el("span", "route-arrow", "→"));
      const c = agentChip(id, i === route.length - 1 ? extra.consulted : null);
      if (i < route.length - 1) c.classList.add("passed");
      r.append(c);
    });
    meta.append(r);
  } else {
    const chip = agentChip(extra.agent, extra.consulted);
    if (chip) meta.append(chip);
  }
  if (extra.ultron) meta.append(el("span", "chip ultron", "🤖 Ultron"));
  if (SOURCES[source]) meta.append(el("span", "chip " + source, SOURCES[source]));

  // Older "did you mean" choices use the same question card.
  if (extra.options && extra.options.length && !extra.ask) {
    body.append(askCard({ question: "Which one did you mean?", other: false,
      options: extra.options.map((o) => ({ label: o.label, send: o.send })) }, extra.old));
  }
  if (extra.ask) body.append(askCard(extra.ask, extra.old));
  if (extra.slides) body.append(slideDeck(extra.slides));
  if (extra.action) body.append(actionCard(extra.action, extra.old));
  if (extra.image) { const im = el("img", "shot"); im.src = extra.image; im.onclick = () => window.open(extra.image); body.append(im); }
  if (extra.quiz && extra.quiz.length) body.append(quizCard(extra.quiz));
  if (extra.cards && extra.cards.length) body.append(flashcardDeck(extra.cards));
  // A file Neural made for you.
  if (extra.file) {
    const f = el("div", "file-card");
    f.append(el("span", "file-icon", "📄"), el("span", "file-name", extra.file.name));
    const dl = el("button", "primary", "⬇ Download");
    dl.type = "button";
    dl.onclick = () => { downloadText(extra.file.name, extra.file.content); toast(`Saved ${extra.file.name}`, "good"); };
    f.append(dl);
    body.append(f);
  }

  if (id) {
    const up = el("button", "act good", "👍");
    const down = el("button", "act bad", "👎");
    up.title = "Good answer"; down.title = "Bad answer - teach me";
    const copy = el("button", "act", "⧉");
    copy.title = "Copy";

    const note = el("span", "rate-note");
    const setRating = (r) => {
      up.classList.toggle("on", r === "good");
      down.classList.toggle("on", r === "bad");
    };
    setRating(rating);
    const pop = (btn) => { btn.classList.remove("pop"); void btn.offsetWidth; btn.classList.add("pop"); };
    const flash = (text, cls) => {
      note.textContent = text;
      note.className = "rate-note show " + cls;
      clearTimeout(note._t);
      note._t = setTimeout(() => note.classList.remove("show"), 2500);
    };
    const send = async (r) => {
      try {
        const res = await api("/api/feedback", { method: "POST", body: JSON.stringify({ id, rating: r }) });
        if (res.forgot) toast("💡 That memory was wrong, so I forgot it.", "good");
        return true;
      } catch (err) { toast("Couldn't save that: " + err.message, "bad"); return false; }
    };

    up.onclick = async () => {
      const r = up.classList.contains("on") ? null : "good";
      setRating(r);
      pop(up);
      body.querySelector(".teach")?.remove();
      if (await send(r)) {
        if (r) { flash("Thanks! I'll learn from this one.", "good"); toast("👍 Saved. This answer goes into my next training.", "good"); }
        else flash("Rating removed", "");
      }
    };
    down.onclick = async () => {
      setRating("bad");
      pop(down);
      if (await send("bad")) {
        flash("Got it. Teach me the right answer below.", "bad");
        if (!body.querySelector(".teach")) showTeach(body, question, id);
        else body.querySelector(".teach textarea")?.focus();
      }
    };
    copy.onclick = () => {
      copyText(text);
      pop(copy);
      toast("Copied to clipboard");
    };
    const speak = el("button", "act", "🔊");
    speak.title = "Read out loud";
    speak.onclick = () => { pop(speak); readAloud(text); };
    meta.append(up, down, copy, speak, note);
  }
  body.append(meta);

  // A how-to turns into steps you tick off. Any other numbered list can too, if you want.
  const parsed = parseSteps(text);
  const useSteps = (now) => {
    msg.card = new StepCard(text, parsed, {
      saved: extra.progress,
      onChange: (p) => {
        nameInput();
        if (id) api("/api/progress", { method: "POST", body: JSON.stringify({ id, conversation_id: extra.cid || currentId, ...p }) }).catch(() => {});
      },
      onStuck: (s) => { if (!busy) sendMessage(`I'm stuck on step ${s.n}: ${s.title}`); },
    });
    msg.card.question = question;
    bubble.replaceWith(msg.card.el);
    nameInput();
    if (now) msg.card.go(0);
  };
  if (parsed && (extra.howto || extra.progress)) useSteps();
  else {
    if (animate) typeOut(bubble, text); else bubble.innerHTML = renderMarkdown(text);
    if (parsed && parsed.steps.length > 2) {
      const b = el("button", "act todo-make", "Do it step by step");
      b.type = "button";
      b.onclick = () => { b.remove(); useSteps(true); };
      meta.prepend(b);
    }
    const back = !extra.old && openCard();      // asked something in the middle of the steps: a way back to your place
    if (back) {
      const s = back.card.now, b = el("button", "todo-btn todo-back", `Back to step ${s.n}: ${s.title}`);
      b.type = "button";
      b.onclick = () => back.card.go(back.card.at, false);
      body.insertBefore(b, meta);
    }
  }
  if (store.get("neural-read-aloud") === "on" && animate) readAloud(text);
  if (msg.card && !extra.old) (msg.previousElementSibling || msg).scrollIntoView({ block: "start" });  // start at the question
  else scrollDown();
}

// The newest how-to you haven't finished.
function openCard() { return [...thread.children].reverse().slice(0, 8).find((m) => m.card && !m.card.finished); }
function nameInput() {
  const a = targetAgent && agentsById[targetAgent];
  input.placeholder = a ? `Ask the ${a.name} agent` : openCard() ? "Ask about this step" : "Message Neural";
}

function typeOut(node, text) {
  let i = 0;
  const step = Math.max(1, Math.round(text.length / 60));
  const tick = () => {
    i = Math.min(text.length, i + step);
    node.textContent = text.slice(0, i);
    scrollDown();
    if (i < text.length) requestAnimationFrame(tick);
    else node.innerHTML = renderMarkdown(text);
  };
  tick();
}

function showTeach(body, question, id) {
  const box = el("div", "teach");
  const label = el("label", "", `What should I have said to "${question}"? I'll learn it right away.`);
  const area = el("textarea");
  area.placeholder = "Type the right answer and I'll learn it...";
  const row = el("div", "row");
  const cancel = el("button", "ghost", "Cancel");
  const save = el("button", "primary", "Teach Neural");
  cancel.type = save.type = "button";
  cancel.onclick = () => box.remove();
  save.onclick = async () => {
    const answer = area.value.trim();
    if (!answer) return area.focus();
    save.disabled = true;
    try {
      await api("/api/teach", { method: "POST", body: JSON.stringify({ question, answer, id }) });
      box.innerHTML = "";
      box.classList.add("learned");
      box.append(el("div", "done", "✓ Learned! Ask me again and I'll give that answer."));
      toast("🧠 New answer learned!", "good");
    } catch (err) {
      save.disabled = false;
      alert(err.message);
    }
  };
  row.append(cancel, save);
  box.append(label, area, row);
  body.append(box);
  area.focus();
  scrollDown();
}

// While Neural thinks, an orb animates and changes as it works:
// searching its knowledge first, then composing a reply.
function showTyping(firstLabel) {
  const msg = el("div", "msg bot");
  const box = el("div", "thinking");
  const canvas = el("canvas");
  const a = targetAgent && agentsById[targetAgent];
  const label = el("span", "label", firstLabel ||
    (a ? `Asking the ${a.name} agent...` : "Neural is asking the agents..."));
  box.append(canvas, label);
  msg.append(box);
  thread.append(msg);
  const orb = makeOrb(canvas, "searching", 34);
  const steps = [[700, "composing", "Writing a reply..."], [2500, "weaving", "Thinking it through..."],
                 [6000, "breathing", "Almost there..."]];
  const timers = steps.map(([ms, state, text]) => setTimeout(() => {
    orb?.setState(state);
    label.textContent = text;
    label.style.animation = "none"; void label.offsetWidth; label.style.animation = "";
  }, ms));
  const trail = new StepsView(true);  // fills in as it works; click to watch
  trail.el.hidden = true;
  msg.append(trail.el);
  msg.step = (s) => { trail.el.hidden = false; trail.add(s.title, s.detail, s.links); scrollDown(); };
  msg.think = (t) => { trail.el.hidden = false; trail.think(t); if (trail.el.open) scrollDown(); };
  msg.say = (text) => {  // what Neural is really doing right now
    timers.forEach(clearTimeout);
    orb?.setState(text.startsWith("🧠") ? "weaving" : text.startsWith("🔎") ? "searching" : "composing");
    label.textContent = text + "...";
  };
  msg.stop = () => { timers.forEach(clearTimeout); dropOrb(orb); msg.remove(); };
  scrollDown();
  return msg;
}

// ---------- sending ----------
// Live typing: the answer streams in word by word while the Smart model writes it.
async function streamChat(body, onToken, onStatus, signal, extra = {}) {
  const r = await fetch("/api/chat", { method: "POST", signal, headers: { "Content-Type": "application/json" },
                                       body: JSON.stringify({ ...body, stream: true }) });
  if (!r.ok || !r.body) throw new Error("Could not reach Neural. Is it running?");
  const reader = r.body.getReader(), dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, i); buf = buf.slice(i + 2);
      if (!block.startsWith("data:")) continue;
      const ev = JSON.parse(block.slice(5));
      if (ev.t) onToken(ev.t);
      if (ev.s) onStatus?.(ev.s);
      if (ev.p) extra.step?.(ev.p);
      if (ev.k) extra.think?.(ev.k);
      if (ev.final) {
        if (ev.code >= 400 || ev.final.error) throw new Error(ev.final.error || "Something went wrong.");
        return ev.final;
      }
    }
  }
  throw new Error("The answer got cut off. Try again.");
}

let lastAnswer = "", stopper = null;
function setSending(on) {  // ➤ turns into ■ Stop while Neural is answering
  send.replaceChildren(icon(on ? "stop" : "up", 20));
  send.setAttribute("aria-label", on ? "Stop" : "Send");
  send.title = on ? "Stop" : "";
  send.disabled = on ? false : !input.value.trim();
}
async function sendMessage(text) {
  if (busy || !text.trim()) return;
  lastAnswer = "";
  busy = true;
  stopper = new AbortController();
  $("#empty").hidden = true;
  input.value = "";
  autoGrow();
  setSending(true);

  const where = openCard()?.card;
  const step = where && `Step ${where.now.n} of ${where.now.of}: ${where.now.title}. The question was: ${where.question || ""}`;
  const userMsg = addUser(text);  // show your message right away
  const wasResearch = researchNext;
  const typing = showTyping();
  const started = Date.now();

  let live = null, liveText = "", drawing = 0;
  try {
    const data = await streamChat({ message: text, step, conversation_id: currentId, agent: targetAgent, app: targetApp,
                             ultron: ultronOn, research: researchNext ? "force" : store.get("neural-research") !== "off",
                             style: ["plain", "focus"].includes(store.get("neural-style")) ? store.get("neural-style") : "casual" },
      (t) => {  // words arriving: show them under the thinking orb
        if (!live) { live = el("div", "live-text bubble"); typing.append(live); }
        liveText += t;
        if (!drawing) {  // code boxes and lists show up properly while it's still typing
          drawing = setTimeout(() => { drawing = 0; live.innerHTML = renderMarkdown(liveText); scrollDown(); }, 80);
        }
      }, (s) => typing.say(s), stopper.signal, { step: typing.step, think: typing.think });
    clearTimeout(drawing);
    if (!liveText) await new Promise((r) => setTimeout(r, Math.max(0, 650 - (Date.now() - started))));
    typing.stop();
    addReadAs(userMsg, data.corrected);
    addBot(data.answer, data.source, data.id, text, null, !liveText,
           { agent: data.agent, consulted: data.consulted, options: data.options, file: data.file,
             route: data.route, quiz: data.quiz, cards: data.cards, ask: data.ask, slides: data.slides,
             action: data.action, image: data.image, steps: data.steps, secs: data.secs, ultron: data.ultron,
             howto: data.howto, cid: data.conversation_id });
    pulseAgents(data.agent, data.consulted);
    lastAnswer = data.answer;
    if (data.researching) { toast("🔎 Looking that up for you..."); pollResearch(true); }
    if (wasResearch) setResearch(false);
    if (!currentId) { currentId = data.conversation_id; }
    loadChatList().then(() => {
      const active = document.querySelector(".chat-item.active span");
      if (active) $("#title").textContent = active.textContent;
    });
  } catch (err) {
    typing.stop();
    if (err.name === "AbortError") addBot(liveText || "Stopped.", "neural");
    else addBot("⚠ " + (err.message || "Could not reach Neural. Is app.py running?"), "fallback");
  } finally {
    busy = false;
    stopper = null;
    setSending(false);
    input.focus();
  }
}

function autoGrow() {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 180) + "px";
  send.disabled = !busy && !input.value.trim();
}
input.addEventListener("input", autoGrow);
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage(input.value);
  }
});
$("#composer").onsubmit = (e) => { e.preventDefault(); if (busy) return stopper?.abort(); sendMessage(input.value); };
document.querySelectorAll(".suggestions button").forEach((b) => {
  b.onclick = () => sendMessage(b.dataset.ask || b.textContent);
});
send.disabled = true;

// ---------- brain panel ----------
const modal = $("#brain-modal");
let trainOrb = null;
let pollTimer = null;

function fmt(n) { return typeof n === "number" ? n.toLocaleString() : n; }

async function refreshStats() {
  const s = await api("/api/stats");
  const stats = [
    [s.topics, "built-in topics"],
    [s.taught_answers, "answers taught"],
    [s.messages_logged, "messages seen"],
    [s.rated_good, "rated 👍"],
    [s.typos_learned, "typos learned"],
    [s.words_from_chats, "new words from chats"],
  ];
  $("#stats").innerHTML = "";
  for (const [n, label] of stats) {
    const box = el("div", "stat");
    box.append(el("b", "", fmt(n)), el("span", "", label));
    $("#stats").append(box);
  }

  const card = $("#model-card");
  card.innerHTML = "";
  if (s.model) {
    const n = s.model.params;
    const size = n >= 1e9 ? (n / 1e9).toFixed(1) + "B" : (n / 1e6).toFixed(1) + "M";
    const num = el("div", "big-num", size);
    const txt = el("div", "");
    txt.append(el("div", "", s.model.base
      ? `parameters · ${s.model.base} (${(s.model.repo || "").split("/").pop()}), ${s.model.bits}-bit${s.model.personal ? " · 🎯 trained on your chats" : ""}`
      : "parameters, trained from scratch"));
    txt.append(el("div", "muted", `${s.model.layers} layers · width ${s.model.dim} · reads ${s.model.context} tokens · vocab ${fmt(s.model.vocab)}`));
    card.append(num, txt);
  } else if (s.model_error) {
    card.append(el("div", "", "The neural network couldn't load: " + s.model_error +
                   ". Try Train a new model, or send this message to get it fixed."));
  } else if (s.training.running) {
    card.append(el("div", "", "Training your first neural network... You can keep chatting meanwhile."));
  } else {
    card.append(el("div", "", "No neural network yet. Train one below."));
  }

  const lt = s.last_training;
  $("#train-info").textContent = !s.model_ready
    ? "The neural network isn't trained yet. It still answers from its knowledge, but training it lets it handle new questions."
    : lt
      ? `Last trained ${new Date(lt.time * 1000).toLocaleString()} on ${fmt(lt.tokens || 0)} tokens${lt.examples ? ` from ${fmt(lt.examples)} chats` : ""} (loss ${lt.val_loss}, lower is better).`
      : "Neural network is trained and ready.";
  $("#retrain").textContent = s.model_ready ? "Retrain with what I've learned" : "Train the neural network";
  $("#fresh-box").hidden = !s.model_ready;

  renderBig(s);
  const t = s.training;
  const status = $("#model-status");
  status.className = "status " + (t.running ? "busy" : s.model_ready ? "ready" : "");
  status.textContent = t.running ? "Training..." : s.model_ready ? "Model ready" : "Knowledge only";

  $("#retrain").disabled = $("#fresh").disabled = t.running;
  $("#train-live").hidden = !t.running;
  if (t.running && !trainOrb) trainOrb = makeOrb($("#train-orb"), "weaving", 28);
  if (!t.running && trainOrb) { dropOrb(trainOrb); trainOrb = null; }
  $("#train-progress div").style.width = Math.round((t.progress || 0) * 100) + "%";
  $("#train-stage").textContent = t.error
    ? "Training failed: " + t.error
    : t.running ? `${t.stage}... ${t.log.at(-1) || ""}`
    : t.stage === "Done" ? "✓ Training finished. Neural just got smarter." : "";

  clearTimeout(pollTimer);
  if (t.running) pollTimer = setTimeout(refreshStats, 2000);
}

function showTab(tab) {
  if (tab === "settings") api("/api/ultron").then(fillUltron).catch(() => {});
  document.querySelectorAll("#brain-modal .tab-btn").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
  document.querySelectorAll("#brain-modal .tab-pane").forEach((p) => (p.hidden = p.dataset.pane !== tab));
  store.set("neural-brain-tab", tab);
  if (tab === "memory") renderMemories();
  if (tab === "backup") renderCloud();
  if (tab === "updates") refreshUpdate();
  if (tab === "apps") loadTools();
}
document.querySelectorAll("#brain-modal .tab-btn").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
function openBrain(tab) {
  modal.hidden = false;
  document.body.classList.remove("side-open");
  showTab(tab || "settings");
  refreshStats();
  refreshUpdate();
}
$("#open-settings").onclick = () => openBrain("settings");
modal.addEventListener("click", (e) => {
  if (e.target === modal || e.target.closest("[data-close]")) modal.hidden = true;
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { modal.hidden = true; $("#agents-modal").hidden = true; graph.running = false; }
});

async function startTraining(fresh) {
  const preset = $("#preset").value;
  if (fresh && !confirm(`Replace the current neural network with a new ${preset} one trained from scratch?`)) return;
  try {
    await api("/api/retrain", { method: "POST", body: JSON.stringify({ fresh, preset }) });
  } catch (err) { alert(err.message); }
  refreshStats();
}
$("#retrain").onclick = () => startTraining(false);
$("#fresh").onclick = () => startTraining(true);

// ---------- 🚀 make Neural smarter ----------
const BIG = {
  small: { name: "Smarter", params: "34M", time: { "mac-gpu": "about 4-8 hours", gpu: "about 2-4 hours",
           cpu: "1-2 days" }, disk: "about 4 GB" },
  medium: { name: "Much smarter", params: "119M", time: { "mac-gpu": "2-4 days", gpu: "about 8-16 hours (overnight)",
            cpu: "not recommended (weeks)" }, disk: "about 10 GB" },
  large: { name: "Biggest", params: "335M", time: { "mac-gpu": "a week or more", gpu: "2-4 days on a strong graphics card (12 GB+)",
           cpu: "not recommended" }, disk: "about 25 GB" },
};
function renderEncyclopedia(s) {
  const n = s.encyclopedia_articles || 0;
  $("#ency-info").textContent = n
    ? `${n.toLocaleString()} Wikipedia articles on this computer. Neural answers from them offline (📖 Encyclopedia agent).`
    : "Download all of Simple English Wikipedia (about 250 MB) so Neural can answer about almost anything, even offline. Takes a few minutes.";
  $("#ency-get").textContent = n ? "Update it" : "Download it";
  $("#ency-get").disabled = s.training.running;
}
$("#ency-get").onclick = async () => {
  try { await api("/api/encyclopedia", { method: "POST" }); toast("📖 Downloading the encyclopedia...", "good"); }
  catch (err) { return alert(err.message); }
  refreshStats();
};

function renderBase(s) {
  const b = s.base, box = $("#base-plans"), t = s.training;
  if (!b) return;
  box.innerHTML = "";
  const rank = (m) => (m.recommended ? 0 : m.strong ? 1 : 2);  // best pick first, small ones last
  for (const [id, m] of Object.entries(b.models).sort((x, y) => rank(x[1]) - rank(y[1]) || y[1].download_mb - x[1].download_mb)) {
    const using = b.active === id;
    const card = el("div", "big-card" + (using ? " using" : ""));
    card.append(el("b", "", `${m.name} · ${m.params} parameters`));
    if (m.recommended) card.append(el("span", "pill", "best for this computer"));
    card.append(el("div", "muted small", m.downloaded
      ? `On this computer. Uses ${m.ram} of memory.`
      : `About ${m.download_mb >= 1000 ? (m.download_mb / 1000).toFixed(1) + " GB" : m.download_mb + " MB"} download. Uses ${m.ram} of memory.`));
    if (m.strong) card.append(el("div", "small", "Reasons, reads your notes, and looks things up before answering."));
    if (m.tight) card.append(el("div", "small warn-text", `This computer has ${b.ram_gb} GB of memory, so this one could be slow.`));
    const busy = t.running && t.base === id;
    const go = el("button", !using && m.recommended ? "primary" : "ghost",
                  using ? "✓ Using this" : busy ? "Downloading..." : m.downloaded ? "Use this" : "Download & use");
    go.disabled = using || t.running;
    go.onclick = async () => {
      try {
        const r = await api("/api/base", { method: "POST", body: JSON.stringify({ id }) });
        if (r.error) alert("It downloaded, but couldn't load: " + r.error);
        toast(r.downloading ? `⚡ Downloading ${m.name}...` : `⚡ Neural now uses ${m.name}`, "good");
      } catch (err) { return alert(err.message); }
      refreshStats();
    };
    card.append(go);
    if (busy) {
      const bar = el("div", "progress"); const fill = el("div"); bar.append(fill);
      fill.style.width = Math.round((t.progress || 0) * 100) + "%";
      card.append(bar);
    }
    box.append(card);
  }
  $("#base-own").hidden = !b.active;
  // One-tap offer on the home screen until you have a Genius model
  const best = b.models[b.recommended], offer = $("#genius-offer");
  const has = b.active && b.models[b.active]?.strong;
  offer.hidden = !best?.strong || has || store.get("neural-ultron") === "on" || store.get("neural-genius-later") === "1";
  if (!offer.hidden) {
    const mine = t.running && t.base === b.recommended;
    $("#genius-text").textContent = mine ? `Downloading ${best.name}... ${Math.round((t.progress || 0) * 100)}%. You can keep chatting.`
      : t.error && t.base === b.recommended ? "That didn't finish: " + t.error
      : `${best.name} is far smarter and still runs on this computer. ${best.downloaded ? "It's already downloaded." : `One ${(best.download_mb / 1000).toFixed(1)} GB download.`}`;
    $("#genius-get").hidden = mine;
    $("#genius-get").disabled = t.running;
    $("#genius-get").onclick = async () => {
      try { await api("/api/base", { method: "POST", body: JSON.stringify({ id: b.recommended }) }); }
      catch (err) { return toast(err.message, "bad"); }
      refreshStats();
    };
  }
  // 🎯 personalize
  const pb = $("#personal-box"), pinfo = b.personal;
  pb.hidden = !b.active || has;  // Genius models learn from 👍 and taught answers right away
  if (b.active && pinfo) {
    const when = pinfo.time ? new Date(pinfo.time * 1000).toLocaleDateString() : "";
    $("#personal-info").textContent = (pinfo.personalized
      ? `🎯 Personalized on ${pinfo.trained_on} examples (${when}). ` : "") +
      (pinfo.examples < pinfo.min
        ? `I have ${pinfo.examples} of the ${pinfo.min} examples I need. Teach me answers or give 👍 to good ones.`
        : `${pinfo.examples} examples ready to learn from.`);
    $("#personal-train").disabled = pinfo.examples < pinfo.min || s.training.running;
    $("#personal-train").textContent = pinfo.personalized ? "Learn again" : "Learn from my chats";
    $("#personal-undo").hidden = !pinfo.personalized;
  }
}
$("#personal-train").onclick = async () => {
  try { await api("/api/personalize", { method: "POST", body: JSON.stringify({}) }); toast("🎯 Learning from your chats...", "good"); }
  catch (err) { toast(err.message, "bad"); }
  refreshStats();
};
$("#personal-undo").onclick = async () => {
  if (!confirm("Remove what the Smart model learned from your chats? (Your chats and taught answers stay.)")) return;
  try { await api("/api/personalize", { method: "POST", body: JSON.stringify({ action: "remove" }) }); toast("Personalization removed"); }
  catch (err) { toast(err.message, "bad"); }
  refreshStats();
};
$("#genius-later").onclick = () => { store.set("neural-genius-later", "1"); $("#genius-offer").hidden = true; };
$("#base-own").onclick = async () => {
  try { await api("/api/base", { method: "POST", body: JSON.stringify({ id: null }) }); toast("Using Neural's own model"); }
  catch (err) { return alert(err.message); }
  refreshStats();
};

function renderBig(s) {
  renderEncyclopedia(s);
  renderBase(s);
  const t = s.training, box = $("#big-plans"), status = $("#big-status");
  const now = s.model ? `${(s.model.params / 1e6).toFixed(1)}M` : "none yet";
  box.innerHTML = "";
  for (const [id, p] of Object.entries(BIG)) {
    const card = el("div", "big-card");
    card.append(el("b", "", `${p.name} · ${p.params} parameters`));
    card.append(el("div", "muted small", `Now: ${now}. Takes ${p.time[s.device] || p.time.cpu} on this computer. Uses ${p.disk}.`));
    const go = el("button", id === "small" ? "primary" : "ghost",
                  s.big_in_progress && !t.running ? "Continue" : "Start");
    go.disabled = t.running;
    go.onclick = async () => {
      if (!s.big_in_progress && !confirm(`Train a ${p.params}-parameter model? It takes ${p.time[s.device] || p.time.cpu}. ` +
          "Keep Neural open (you can keep chatting), and your computer awake.")) return;
      try { await api("/api/train-big", { method: "POST", body: JSON.stringify({ plan: id }) }); }
      catch (err) { return alert(err.message); }
      toast("🚀 Training a smarter Neural...", "good");
      refreshStats();
    };
    card.append(go);
    box.append(card);
  }
  status.hidden = !t.big || (!t.running && !t.error);
  if (t.big) {
    status.innerHTML = "";
    status.append(el("b", "", `${BIG[t.big].name}: step ${t.step_num || 1} of ${t.step_count || 4}, ${t.stage}`));
    status.append(el("div", "muted small", t.error ? "Stopped: " + t.error : (t.log.at(-1) || "")));
    if (t.running) {
      const pause = el("button", "link", "Pause (continue later)");
      pause.onclick = async () => { await api("/api/train-stop", { method: "POST" }); refreshStats(); };
      status.append(pause);
    }
  }
}

// ---------- updates from GitHub ----------
const updateBar = $("#update-bar");
let updateOrb = null;
let updateState = null;

function timeAgo(t) {
  const s = Math.round(Date.now() / 1000 - t);
  if (s < 60) return "just now";
  if (s < 3600) return Math.round(s / 60) + " min ago";
  if (s < 86400) return Math.round(s / 3600) + " hours ago";
  return Math.round(s / 86400) + " days ago";
}

function showUpdate(u) {
  updateState = u;
  const dismissed = store.get("neural-update-dismissed");
  updateBar.hidden = !(u.applying || (u.available && dismissed !== u.commit));
  const n = u.changed.length;
  $("#update-msg").textContent = u.message ? `"${u.message}" · ${n} file${n === 1 ? "" : "s"} changed` : "";
  $("#update-stage").textContent = u.applying ? `${u.stage}...` : (u.error && u.available ? u.error : "");
  $("#update-now").disabled = $("#update-later").disabled = u.applying;
  $("#update-icon").hidden = !!u.applying;
  $("#update-orb").hidden = !u.applying;
  if (u.applying && !updateOrb) updateOrb = makeOrb($("#update-orb"), "connecting", 28);

  // Brain panel
  let info;
  if (!u.enabled) info = u.is_git ? "This copy uses Git: update it with git pull." : "Automatic updates are turned off.";
  else if (u.checking) info = "Checking GitHub...";
  else if (u.available) info = `Update available: "${u.message}".`;
  else if (u.online === false) info = u.error || "Offline. Neural works fine without the internet.";
  else if (u.last_check) info = `Up to date. Checked ${timeAgo(u.last_check)}.`;
  else info = "Will check for updates when you're online.";
  if (u.installed) info += ` Installed version: ${u.installed}.`;
  $("#version-info").textContent = info;
  $("#check-updates").hidden = !u.enabled;
  $("#panel-update").hidden = !(u.available && !u.applying);
  $("#undo-update").hidden = !u.can_undo;
  for (const box of document.querySelectorAll(".auto-update")) box.checked = !!u.auto;
  document.querySelectorAll(".auto-update-row").forEach((r) => (r.hidden = !u.enabled));
}
document.querySelectorAll(".auto-update").forEach((box) => {
  box.onchange = async () => {
    try {
      showUpdate(await api("/api/update/auto", { method: "POST", body: JSON.stringify({ auto: box.checked }) }));
      toast(box.checked ? "✨ Neural will update itself from now on" : "Neural will ask before updating", "good");
      if (box.checked && updateState.available) applyUpdate();
    } catch (err) { toast(err.message, "bad"); box.checked = !box.checked; }
  };
});

async function refreshUpdate() {
  try {
    const u = await api("/api/update");
    showUpdate(u);
    if (u.applying && !followingUpdate) {  // it's updating itself
      followingUpdate = true;
      updateBar.hidden = false;
      followUpdate();
    }
    if (u.rolled_back && store.get("neural-rollback-toast") !== u.rolled_back.commit) {
      store.set("neural-rollback-toast", u.rolled_back.commit);
      toast("🩺 An update broke something, so I put the previous version back. I'll wait for a fixed one.", "bad");
    }
    if (u.just_updated && store.get("neural-updated-toast") !== u.just_updated.commit) {
      store.set("neural-updated-toast", u.just_updated.commit);
      toast(`✨ Neural updated: ${u.just_updated.message}`, "good");
    }
  } catch {}
}
let followingUpdate = false;
setInterval(refreshUpdate, 60000);  // new versions show up within a couple of minutes

async function waitForRestart(bootId) {
  window.neuralRestarting = true;
  $("#update-stage").textContent = "Restarting...";
  for (let i = 0; i < 120; i++) {
    await new Promise((r) => setTimeout(r, 1500));
    try {
      const u = await (await fetch("/api/update")).json();
      if (u.boot_id !== bootId) { location.reload(); return; }
    } catch {}  // server is restarting
  }
  $("#update-stage").textContent = "Neural didn't come back. Start it again with start.bat / start.sh.";
}

async function followUpdate() {
  const bootId = updateState.boot_id;
  while (true) {
    await new Promise((r) => setTimeout(r, 1000));
    let u;
    try { u = await (await fetch("/api/update")).json(); } catch { return waitForRestart(bootId); }
    showUpdate(u);
    if (u.boot_id !== bootId) return location.reload();
    if (u.stage === "Restarting") return waitForRestart(bootId);
    if (!u.applying) return;  // failed; message is shown
  }
}

async function applyUpdate() {
  try {
    await api("/api/update/apply", { method: "POST" });
    modal.hidden = true;
    store.set("neural-update-dismissed", "");
    updateBar.hidden = false;
    toast("Updating Neural...");
    followUpdate();
  } catch (err) {
    updateBar.hidden = false;
    $("#update-stage").textContent = err.message;
    toast("Update failed: " + err.message, "bad");
  }
}
$("#update-now").onclick = applyUpdate;
$("#panel-update").onclick = applyUpdate;
$("#update-later").onclick = () => {
  store.set("neural-update-dismissed", updateState.commit);
  updateBar.hidden = true;
};
$("#check-updates").onclick = async () => {
  $("#version-info").textContent = "Checking GitHub...";
  store.set("neural-update-dismissed", "");
  showUpdate(await api("/api/update/check", { method: "POST" }));
};
$("#undo-update").onclick = async () => {
  if (!confirm("Go back to the version from before the last update?")) return;
  try {
    await api("/api/update/undo", { method: "POST" });
    modal.hidden = true;
    updateBar.hidden = false;
    $("#update-msg").textContent = "Undoing the last update.";
    waitForRestart(updateState.boot_id);
  } catch (err) { alert(err.message); }
};

// ---------- answer style ----------
$("#casual").checked = !["plain", "focus"].includes(store.get("neural-style"));
$("#focus-mode").checked = store.get("neural-style") === "focus";
$("#focus-mode").onchange = (e) => {
  store.set("neural-style", e.target.checked ? "focus" : "casual");
  $("#casual").checked = !e.target.checked;
  toast(e.target.checked ? "⚡ Focus mode on: answer first, steps numbered, no filler" : "Focus mode off", "good");
};
$("#casual").onchange = (e) => {
  if (e.target.checked) $("#focus-mode").checked = false;
  store.set("neural-style", e.target.checked ? "casual" : "plain");
  toast(e.target.checked ? "Casual answers on" : "Textbook-style answers on");
};

// ---------- agents ----------
let agents = [];
let agentsById = {};
let targetAgent = null;  // null = Neural picks
let targetApp = null;    // a connected MCP app (like Roblox_Studio) you picked to use directly

async function loadAgents() {
  try {
    const s = await api("/api/stats");
    agents = s.agents || [];
    agentsById = Object.fromEntries(agents.map((a) => [a.id, a]));
  } catch {}
}

function setApp(name) {
  targetAgent = null;
  targetApp = name;
  const pill = $("#target");
  pill.innerHTML = "";
  pill.append(icon("app", 14), ` Using ${name} directly ✕`);
  pill.classList.add("set");
  pill.style.setProperty("--agent", "#22d3ee");
  input.placeholder = `Tell ${name} what to do, or paste code...`;
  $("#target-menu").hidden = true;
}

function setTarget(id) {
  targetApp = null;
  targetAgent = id && id !== "neural" ? id : null;
  const a = targetAgent && agentsById[targetAgent];
  const pill = $("#target");
  pill.innerHTML = "";
  if (targetApp) pill.append(icon("app", 14), ` Using ${targetApp} directly ✕`);
  else pill.append(icon(a ? a.id : "neural", 14), a ? ` Asking ${a.name} directly ✕` : " Neural · picks the best agent ▾");
  pill.classList.toggle("set", !!a);
  if (a) pill.style.setProperty("--agent", a.color); else pill.style.removeProperty("--agent");
  nameInput();
  $("#target-menu").hidden = true;
}

$("#target").onclick = async () => {
  if (targetAgent || targetApp) return setTarget(null);
  const menu = $("#target-menu");
  menu.innerHTML = "";
  for (const a of agents) {
    if (["files", "memory", "tools", "research", "screen"].includes(a.id)) continue;
    const b = el("button", "");
    b.append(iconBadge(a.id, a.color, 14), a.id === "neural" ? "Neural (picks for you)" : a.name);
    b.type = "button";
    b.title = a.about;
    b.onclick = () => { setTarget(a.id); input.focus(); };
    menu.append(b);
  }
  // Connected MCP apps (Roblox Studio, Blender, ...): pick one and just talk to it.
  try {
    const apps = (await api("/api/mcp")).servers.filter((x) => x.ok);
    if (apps.length) {
      menu.append(el("div", "menu-label", "Apps"));
      for (const x of apps) {
        const b = el("button", "");
        b.type = "button";
        b.append(iconBadge("app", "#22d3ee", 14), `${x.name}`, el("small", "muted", ` ${x.tools.length} tools`));
        b.onclick = () => { setApp(x.name); input.focus(); };
        menu.append(b);
      }
    }
  } catch {}
  menu.hidden = !menu.hidden;
};
document.addEventListener("click", (e) => {
  if (!e.target.closest("#target, #target-menu")) $("#target-menu").hidden = true;
});

// ---- Agent graph (bubbles, like Obsidian's graph view) ----
const graphModal = $("#agents-modal");
const graph = { nodes: [], running: false, drag: null, hover: null, pulse: null, selected: null };

function buildGraph() {
  const cv = $("#agent-graph");
  const w = cv.clientWidth, h = cv.clientHeight;
  const old = Object.fromEntries(graph.nodes.map((n) => [n.id, n]));
  graph.nodes = agents.map((a, i) => {
    const angle = (i / Math.max(1, agents.length - 1)) * Math.PI * 2;
    const prev = old[a.id];
    return {
      ...a,
      r: a.id === "neural" ? 34 : Math.min(44, 15 + 2.6 * Math.sqrt(a.topics || 1)),
      x: prev ? prev.x : a.id === "neural" ? w / 2 : w / 2 + Math.cos(angle) * 160,
      y: prev ? prev.y : a.id === "neural" ? h / 2 : h / 2 + Math.sin(angle) * 130,
      vx: 0, vy: 0,
    };
  });
}

function stepGraph(w, h) {
  const ns = graph.nodes;
  const center = ns.find((n) => n.id === "neural");
  for (const a of ns) {
    for (const b of ns) {
      if (a === b) continue;
      const dx = a.x - b.x, dy = a.y - b.y, d2 = dx * dx + dy * dy + 0.01, d = Math.sqrt(d2);
      const push = 2600 / d2 + (d < a.r + b.r + 18 ? (a.r + b.r + 18 - d) * 0.08 : 0);
      a.vx += (dx / d) * push; a.vy += (dy / d) * push;
    }
    if (center && a !== center) {  // spring to Neural
      const dx = center.x - a.x, dy = center.y - a.y, d = Math.hypot(dx, dy) || 1;
      const pull = (d - (110 + a.r * 1.5)) * 0.012;
      a.vx += (dx / d) * pull; a.vy += (dy / d) * pull;
    }
    a.vx += (w / 2 - a.x) * 0.002; a.vy += (h / 2 - a.y) * 0.002;  // stay centered
  }
  for (const n of ns) {
    if (n === graph.drag) { n.vx = n.vy = 0; continue; }
    n.vx *= 0.82; n.vy *= 0.82;
    n.x = Math.max(n.r + 4, Math.min(w - n.r - 4, n.x + n.vx));
    n.y = Math.max(n.r + 4, Math.min(h - n.r - 22, n.y + n.vy));
  }
}

function drawGraph() {
  const cv = $("#agent-graph");
  const dpr = Math.min(2, devicePixelRatio || 1);
  const w = cv.clientWidth, h = cv.clientHeight;
  if (cv.width !== Math.round(w * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  stepGraph(w, h);
  const css = getComputedStyle(document.documentElement);
  const text = css.getPropertyValue("--text").trim(), muted = css.getPropertyValue("--muted").trim();
  const center = graph.nodes.find((n) => n.id === "neural");
  const now = performance.now();
  const pulse = graph.pulse && now - graph.pulse.start < 2600 ? graph.pulse : null;

  for (const n of graph.nodes) {  // links
    if (!center || n === center) continue;
    const active = pulse && pulse.targets.includes(n.id);
    const focus = graph.hover === n || graph.selected === n.id;
    ctx.strokeStyle = active || focus ? n.color : muted;
    ctx.globalAlpha = active || focus ? 0.9 : 0.25;
    ctx.lineWidth = active ? 2.5 : 1.2;
    ctx.beginPath(); ctx.moveTo(center.x, center.y); ctx.lineTo(n.x, n.y); ctx.stroke();
    if (active) {  // a dot traveling from Neural to the agent it called
      const t = ((now - pulse.start) % 900) / 900;
      ctx.globalAlpha = 1; ctx.fillStyle = n.color;
      ctx.beginPath(); ctx.arc(center.x + (n.x - center.x) * t, center.y + (n.y - center.y) * t, 4, 0, 7); ctx.fill();
    }
  }
  ctx.globalAlpha = 1;
  for (const n of graph.nodes) {  // bubbles
    const glow = graph.hover === n || graph.selected === n.id || (pulse && pulse.answered === n.id);
    const breathe = n.id === "neural" ? Math.sin(now / 700) * 1.5 : 0;
    ctx.shadowColor = n.color; ctx.shadowBlur = glow ? 28 : 10;
    const grad = ctx.createRadialGradient(n.x - n.r / 3, n.y - n.r / 3, 2, n.x, n.y, n.r + breathe);
    grad.addColorStop(0, n.color + "ff"); grad.addColorStop(1, n.color + "88");
    ctx.fillStyle = grad;
    ctx.beginPath(); ctx.arc(n.x, n.y, n.r + breathe, 0, 7); ctx.fill();
    ctx.shadowBlur = 0;
    const img = iconImage(n.id), sz = Math.round(n.r * 0.95);
    if (img.complete) ctx.drawImage(img, n.x - sz / 2, n.y - sz / 2, sz, sz);
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = "600 12.5px system-ui, sans-serif"; ctx.fillStyle = glow ? text : muted;
    ctx.fillText(n.name, n.x, n.y + n.r + 12);
  }
  if (graph.running) requestAnimationFrame(drawGraph);
}

function nodeAt(e) {
  const r = $("#agent-graph").getBoundingClientRect();
  const x = e.clientX - r.left, y = e.clientY - r.top;
  return { x, y, node: [...graph.nodes].reverse().find((n) => Math.hypot(n.x - x, n.y - y) <= n.r + 4) };
}

(() => {
  const cv = $("#agent-graph");
  let moved = false, start = null;
  cv.addEventListener("pointerdown", (e) => {
    const hit = nodeAt(e);
    if (hit.node) { graph.drag = hit.node; moved = false; start = hit; cv.setPointerCapture(e.pointerId); }
  });
  cv.addEventListener("pointermove", (e) => {
    const hit = nodeAt(e);
    if (graph.drag) {
      if (Math.hypot(hit.x - start.x, hit.y - start.y) > 3) moved = true;
      graph.drag.x = hit.x; graph.drag.y = hit.y;
    }
    graph.hover = hit.node || null;
    cv.style.cursor = hit.node ? "pointer" : "default";
  });
  cv.addEventListener("pointerup", () => {
    if (graph.drag && !moved) showAgentInfo(graph.drag.id);
    graph.drag = null;
  });
  cv.addEventListener("pointerleave", () => { graph.hover = null; });
})();

function showAgentInfo(id) {
  const a = agentsById[id];
  if (!a) return;
  graph.selected = id;
  const box = $("#agent-info");
  box.innerHTML = "";
  box.style.borderColor = a.color + "88";
  const head = el("div", "agent-head");
  head.append(iconBadge(a.id, a.color, 22));
  const t = el("div");
  t.append(el("b", "", a.id === "neural" ? "Neural (main agent)" : `${a.name} agent`));
  t.append(el("div", "muted small", a.id === "neural" ? "Calls the other agents" :
    a.id === "files" ? "Knows the files you attach" :
    a.id === "memory" ? `${a.topics} things people taught it` : `${a.topics} topics`));
  head.append(t);
  box.append(head, el("p", "", a.about));
  if (!["files", "memory", "tools", "research"].includes(id)) {
    const ask = el("button", "primary", id === "neural" ? "Let Neural pick (default)" : `Ask ${a.name} directly`);
    ask.onclick = () => { setTarget(id); graphModal.hidden = true; graph.running = false; input.focus(); };
    box.append(ask);
  }
}

async function openAgents(focusId) {
  await loadAgents();
  graphModal.hidden = false;
  document.body.classList.remove("side-open");
  buildGraph();
  graph.selected = null;
  $("#agent-info").innerHTML = "<span class='muted small'>Click a bubble to learn about that agent.</span>";
  $("#agent-info").style.borderColor = "";
  if (focusId) showAgentInfo(focusId);
  if (!graph.running) { graph.running = true; requestAnimationFrame(drawGraph); }
}
$("#open-agents").onclick = () => openAgents();
graphModal.addEventListener("click", (e) => {
  if (e.target === graphModal || e.target.closest("[data-close]")) { graphModal.hidden = true; graph.running = false; }
});

function pulseAgents(answered, consulted) {
  graph.pulse = { start: performance.now(), answered,
                  targets: [...new Set([answered, ...(consulted || []).map((c) => c.id)])].filter(Boolean) };
}

// ---------- ➕ attach files ----------
$("#attach-input").onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  if (file.size > 20 * 1024 * 1024) return toast("That file is over 20 MB", "bad");
  $("#empty").hidden = true;
  addUser(`📎 ${file.name}`);
  const typing = showTyping("Reading your file...");
  const form = new FormData();
  form.append("file", file);
  if (currentId) form.append("conversation_id", currentId);
  try {
    const res = await fetch("/api/attach", { method: "POST", body: form });
    const data = await res.json().catch(() => ({}));
    typing.stop();
    if (!res.ok) throw new Error(data.error || "Couldn't read that file");
    currentId = data.conversation_id;
    addBot(data.answer, data.source, null, "", null, true, { agent: "files" });
    showAttached(data.file.name);
    loadChatList();
  } catch (err) {
    typing.stop();
    addBot("⚠ " + err.message, "fallback", null, "", null, false, { agent: "files" });
  }
};

function showAttached(name, reset = false) {
  const box = $("#attached");
  if (reset) box.innerHTML = "";
  if (name) box.append(el("span", "attached-chip", `📎 ${name}`));
  box.hidden = !box.children.length;
}

// ---------- 🎤 talk to text ----------
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let listening = null, micOrb = null;

function stopListening() {
  if (listening) { try { listening.stop(); } catch {} }
}
$("#mic-orb").onclick = stopListening;
$("#mic-btn").onclick = () => {
  if (!Recognition) {
    return toast("Talk-to-text needs Chrome or Edge.", "bad");
  }
  const rec = new Recognition();
  rec.lang = navigator.language || "en-US";
  rec.interimResults = true;
  rec.continuous = false;
  const before = input.value ? input.value.trim() + " " : "";
  let finalText = "";
  rec.onresult = (e) => {
    let interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      if (e.results[i].isFinal) finalText += e.results[i][0].transcript;
      else interim += e.results[i][0].transcript;
    }
    input.value = before + finalText + interim;
    autoGrow();
  };
  rec.onerror = (e) => {
    toast(e.error === "not-allowed" ? "Allow microphone access to talk to Neural." :
          e.error === "network" ? "Talk-to-text needs internet in this browser." :
          e.error === "no-speech" ? "I didn't hear anything." : "Talk-to-text stopped: " + e.error, "bad");
  };
  rec.onend = () => {
    listening = null;
    $("#mic-btn").hidden = false; $("#mic-orb").hidden = true;
    dropOrb(micOrb); micOrb = null;
    if (finalText.trim()) sendMessage(input.value);
  };
  listening = rec;
  $("#mic-btn").hidden = true; $("#mic-orb").hidden = false;
  micOrb = makeOrb($("#mic-orb"), "listening", 34);
  rec.start();
};

// ---------- 🔊 read out loud ----------
function readAloud(text) {
  if (!("speechSynthesis" in window)) return toast("This browser can't read out loud.", "bad");
  speechSynthesis.cancel();
  const plain = text.replace(/```[\s\S]*?```/g, " (code) ").replace(/[*`#>]/g, "").replace(/[\u{1F300}-\u{1FAFF}]/gu, "");
  const u = new SpeechSynthesisUtterance(plain);
  u.rate = 1.03;
  speechSynthesis.speak(u);
}
$("#read-aloud").checked = store.get("neural-read-aloud") === "on";
$("#read-aloud").onchange = (e) => {
  store.set("neural-read-aloud", e.target.checked ? "on" : "off");
  toast(e.target.checked ? "I'll read answers out loud" : "Read-aloud off");
  if (!e.target.checked) speechSynthesis?.cancel();
};

// ---------- 🔎 looking things up ----------
let researchTimer = null;
async function pollResearch(soon = false) {
  clearTimeout(researchTimer);
  if (soon) { researchTimer = setTimeout(() => pollResearch(), 3000); return; }
  let r;
  try { r = await api("/api/research"); } catch { r = { pending: [], finished: [] }; }
  for (const job of r.finished) {
    if (job.cid === currentId) {
      addBot(job.message, "researched", job.entry_id, job.question, null, true, { agent: "research" });
    }
    toast(job.status === "found" ? `🔎 I found out about "${job.question}"!` : `🔎 Finished looking up "${job.question}"`,
          job.status === "found" ? "good" : "");
    loadChatList();
  }
  // Check often while something is being looked up, otherwise once a minute.
  researchTimer = setTimeout(pollResearch, r.pending.length ? 4000 : 60000);
}
$("#research").checked = store.get("neural-research") !== "off";
$("#research").onchange = (e) => {
  store.set("neural-research", e.target.checked ? "on" : "off");
  toast(e.target.checked ? "I'll look things up when I don't know" : "Looking things up is off");
};

// ---------- ＋ menu ----------
const plusMenu = $("#plus-menu"), pmSub = $("#pm-sub");
const isMac = /Mac|iPhone|iPad/.test(navigator.platform);
$("#pm-upload-key").textContent = isMac ? "⌘U" : "Ctrl+U";
let researchNext = false;

function closePlus() {
  plusMenu.hidden = true; pmSub.hidden = true;
  $("#plus-btn").classList.remove("open");
}
$("#plus-btn").onclick = (e) => {
  e.stopPropagation();
  const open = plusMenu.hidden;
  closePlus();
  if (open) { plusMenu.hidden = false; $("#plus-btn").classList.add("open"); }
};
document.addEventListener("click", (e) => { if (!e.target.closest("#plus-menu, #plus-btn")) closePlus(); });
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closePlus();
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "u") {  // ⌘U / Ctrl+U: upload
    e.preventDefault();
    $("#attach-input").click();
  }
});
$("#pm-upload").onclick = () => { closePlus(); $("#attach-input").click(); };

function showSub(anchor, items) {
  pmSub.innerHTML = "";
  for (const it of items) {
    if (it === "-") { pmSub.append(el("div", "pm-sep")); continue; }
    const b = el("button", "pm-item");
    b.type = "button";
    const ic = ICON_PATHS[it.icon] ? icon(it.icon, 16) : el("span", "", it.icon);
    ic.classList.add("pm-icon");
    b.append(ic, el("span", "pm-label", it.label),
             el("span", "pm-key", it.on ? "✓" : ""));
    if (it.title) b.title = it.title;
    b.onclick = () => { it.run(); closePlus(); };
    pmSub.append(b);
  }
  pmSub.style.bottom = (plusMenu.offsetHeight - anchor.offsetTop - anchor.offsetHeight - 6) + "px";
  pmSub.hidden = false;
}
$("#pm-agents").onclick = $("#pm-agents").onmouseenter = (e) => {
  e.stopPropagation();
  showSub($("#pm-agents"), agents.filter((a) => !["files", "memory", "tools", "research", "screen"].includes(a.id)).map((a) => ({
    icon: a.id, label: a.id === "neural" ? "Neural picks (default)" : a.name, title: a.about,
    on: (targetAgent || "neural") === a.id, run: () => { setTarget(a.id); input.focus(); },
  })).concat(["-", { icon: "agents", label: "See all agents", run: () => openAgents() }]));
};
$("#pm-style").onclick = $("#pm-style").onmouseenter = (e) => {
  e.stopPropagation();
  const st = store.get("neural-style") || "casual";
  const loud = store.get("neural-read-aloud") === "on";
  showSub($("#pm-style"), [
    { icon: "💬", label: "Talk like a person", on: st === "casual", run: () => setStyle(true) },
    { icon: "📖", label: "Textbook style", on: st === "plain", run: () => setStyle(false) },
    { icon: "⚡", label: "Focus mode (ADHD-friendly)", on: st === "focus", run: () => {
      $("#focus-mode").checked = true; $("#focus-mode").onchange({ target: $("#focus-mode") }); } },
    "-",
    { icon: "🔊", label: "Read answers out loud", on: loud, run: () => {
      $("#read-aloud").checked = !loud; $("#read-aloud").onchange({ target: $("#read-aloud") }); } },
  ]);
};
[$("#pm-upload"), $("#pm-research")].forEach((b) => (b.onmouseenter = () => (pmSub.hidden = true)));
function setStyle(casual) {
  $("#focus-mode").checked = false;
  $("#casual").checked = casual;
  $("#casual").onchange({ target: $("#casual") });
}

function setResearch(on) {
  researchNext = on;
  $("#pm-research-on").textContent = on ? "✓" : "";
  document.querySelector(".research-chip")?.remove();
  if (on) {
    const chip = el("button", "attached-chip research-chip", "🔎 Research: I'll look up your next question ✕");
    chip.type = "button";
    chip.onclick = () => setResearch(false);
    $("#attached").prepend(chip);
  }
  $("#attached").hidden = !$("#attached").children.length;
  input.placeholder = on ? "What should I research?" :
    (targetAgent ? `Ask the ${agentsById[targetAgent].name} agent...` : "Message Neural...");
}
// ---------- 🤖 Ultron: the thinking model in Ollama on this computer ----------
let ultronOn = store.get("neural-ultron") === "on";
function showUltron() {
  document.body.classList.toggle("ultron", ultronOn);
  $("#pm-ultron-label").textContent = ultronOn ? "Turn off Ultron" : "Enable Ultron";
  $("#pm-ultron-on").textContent = ultronOn ? "✓" : "";
  $("#ultron-on").checked = ultronOn;
  $("#ultron-badge").hidden = !ultronOn;
}
async function setUltron(on) {
  if (on) {
    let st;
    try { st = await api("/api/ultron"); } catch (err) { toast(err.message, "bad"); return showUltron(); }
    fillUltron(st);
    if (!st.ready) { toast("🤖 " + st.help, "bad"); return showUltron(); }
    if (store.get("neural-ultron-ok") !== "1") {
      if (!confirm(`Enable Ultron?\n\nIt uses ${st.model} from Ollama. It thinks before it answers, so it's smarter but slower.\n\n` +
        "Its safety limits were removed by the people who made it, so it can say things that are wrong, offensive or unsafe. " +
        "Double-check anything important.")) return showUltron();
      store.set("neural-ultron-ok", "1");
    }
  }
  ultronOn = on;
  store.set("neural-ultron", on ? "on" : "off");
  showUltron();
  toast(on ? "🤖 Ultron enabled" : "Ultron is off. Back to normal Neural.", "good");
}
function fillUltron(st) {
  const sel = $("#ultron-model");
  sel.innerHTML = "";
  for (const m of st.models) {
    const o = el("option", "", `${m.name} (${m.gb} GB)`);
    o.value = m.name; o.selected = m.name === st.model;
    sel.append(o);
  }
  sel.hidden = !st.models.length;
  $("#ultron-info").textContent = st.ready ? `Ready: ${st.model}` : st.help;
}
$("#pm-ultron").onclick = () => { closePlus(); setUltron(!ultronOn); input.focus(); };
$("#pm-ultron").onmouseenter = () => (pmSub.hidden = true);
$("#ultron-badge").onclick = () => setUltron(false);
$("#ultron-on").onchange = (e) => setUltron(e.target.checked);
$("#ultron-model").onchange = async (e) => {
  try { fillUltron(await api("/api/ultron", { method: "POST", body: JSON.stringify({ model: e.target.value }) })); toast("🤖 Ultron now uses " + e.target.value, "good"); }
  catch (err) { toast(err.message, "bad"); }
};
showUltron();

$("#pm-research").onclick = () => { closePlus(); setResearch(!researchNext); input.focus(); };

// ---------- 🔌 Tools (MCP) ----------
// (Apps & tools now lives in a tab of the Settings window)

function toolForm(server, tool) {
  const card = el("div", "tool-card");
  card.append(el("b", "", tool.title || tool.name));
  if (tool.description) card.append(el("div", "muted small", tool.description));
  const props = (tool.inputSchema && tool.inputSchema.properties) || {};
  const required = new Set((tool.inputSchema && tool.inputSchema.required) || []);
  const fields = {};
  const ordered = Object.entries(props).sort((a, b) => required.has(b[0]) - required.has(a[0]));
  for (const [key, spec] of ordered) {
    const label = el("label", "tool-field");
    label.append(el("span", "", key + (required.has(key) ? " *" : "") + (spec.description ? ` · ${spec.description}` : "")));
    let field;
    if (spec.type === "boolean") { field = el("input"); field.type = "checkbox"; }
    else if (spec.type === "number" || spec.type === "integer") { field = el("input"); field.type = "number"; }
    else if (spec.type === "string" && !spec.enum) { field = el("input"); field.type = "text"; }
    else if (spec.enum) { field = el("select"); spec.enum.forEach((v) => field.append(new Option(v, v))); }
    else { field = el("textarea"); field.placeholder = "JSON"; }
    fields[key] = { field, spec };
    label.append(field);
    card.append(label);
  }
  const run = el("button", "primary", "▶ Run tool");
  const out = el("pre", "run-out"); out.hidden = true;
  run.onclick = async () => {
    const args = {};
    try {
      for (const [key, { field, spec }] of Object.entries(fields)) {
        if (spec.type === "boolean") args[key] = field.checked;
        else if (field.value === "") continue;
        else if (spec.type === "number" || spec.type === "integer") args[key] = Number(field.value);
        else if (field.tagName === "TEXTAREA") args[key] = JSON.parse(field.value);
        else args[key] = field.value;
      }
    } catch { return toast("One of the JSON fields isn't valid JSON.", "bad"); }
    run.disabled = true; run.textContent = "⏳ Running";
    try {
      const r = await api("/api/mcp/call", { method: "POST",
        body: JSON.stringify({ server, tool: tool.name, arguments: args, conversation_id: currentId }) });
      out.hidden = false; out.classList.toggle("error", r.error);
      out.textContent = r.answer.replace(/^🔌 \*\*.*?\*\*.*\n\n/, "");
      if (!currentId) currentId = r.conversation_id;
      await openChat(currentId);
    } catch (err) { out.hidden = false; out.classList.add("error"); out.textContent = err.message; }
    run.disabled = false; run.textContent = "▶ Run tool";
  };
  card.append(run, out);
  return card;
}

let toolsRender = 0;
function openTools() { openBrain("apps"); }
async function loadTools() {
  const list = $("#tools-list");
  const mine = ++toolsRender;  // only the newest refresh gets drawn
  if (!list.children.length) list.innerHTML = "<div class='muted small'>Connecting to your servers...</div>";
  let data;
  try { data = await api("/api/mcp?connect=1"); }
  catch (err) { list.innerHTML = ""; list.append(el("div", "muted", err.message)); return; }
  if (mine !== toolsRender) return;
  $("#neural-mcp-config").textContent = JSON.stringify(data.neural_server, null, 2);
  list.innerHTML = "";
  if (!data.servers.length) {
    list.append(el("div", "muted small", "No servers yet. Press 🔍 Find my MCP servers, or add one below. For Roblox, first turn on Assistant settings → MCP Servers → Enable Studio as MCP server in Roblox Studio."));
    $("#tools-add").open = true;
  }
  for (const s of data.servers) {
    const box = el("div", "server-box");
    const head = el("div", "server-head");
    head.append(el("span", "dot " + (s.ok ? "ok" : "bad")), el("b", "", s.name),
                el("span", "muted small", (s.ok ? `${s.tools.length} tools` : s.error) +
                   (s.spec.found_in ? ` · found in ${s.spec.found_in}` : "")));
    const rm = el("button", "link", "Remove");
    rm.onclick = async () => {
      if (!confirm(`Remove ${s.name}?`)) return;
      await api(`/api/mcp/servers/${encodeURIComponent(s.name)}`, { method: "DELETE" });
      openTools();
    };
    head.append(rm);
    box.append(head);
    s.tools.forEach((t) => box.append(toolForm(s.name, t)));
    list.append(box);
  }
}

async function addServer(name, command, args) {
  $("#mcp-add").disabled = true;
  try {
    const r = await api("/api/mcp/servers", { method: "POST", body: JSON.stringify({ name, command, args }) });
    toast(r.ok ? `🔌 Connected ${r.name}` : `Couldn't connect: ${r.error}`, r.ok ? "good" : "bad");
    openTools();
  } catch (err) { toast(err.message, "bad"); }
  $("#mcp-add").disabled = false;
}
$("#mcp-add").onclick = () => addServer($("#mcp-name").value, $("#mcp-command").value, $("#mcp-args").value);
$("#mcp-add-neural").onclick = async () => {
  const data = await api("/api/mcp");
  const spec = data.neural_server.mcpServers.neural;
  addServer("neural-self", spec.command, spec.args);
};


// ---------- keyboard shortcuts ----------
$("#kbd-new").textContent = (/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl ") + "⇧O";
document.addEventListener("keydown", (e) => {
  const mod = e.metaKey || e.ctrlKey;
  if (mod && e.shiftKey && e.key.toLowerCase() === "o") { e.preventDefault(); newChat(); }
  else if (mod && e.key.toLowerCase() === "k") { e.preventDefault(); document.body.classList.add("side-open"); $("#chat-search").focus(); }
  else if (e.key === "/" && document.activeElement === document.body) { e.preventDefault(); input.focus(); }
});

// ---------- installable app (works offline once installed) ----------
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

// ---------- start ----------
pollResearch();
loadChatList();
loadAgents();
refreshStats().catch(() => {});
refreshUpdate();
setInterval(refreshUpdate, 60 * 1000);


// ---------- 📓 Classes ----------
const classesModal = $("#classes-modal");
function classesTab(tab) {
  document.querySelectorAll("#classes-modal .ctab").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
  $("#class-notes-pane").hidden = tab !== "notes";
  $("#planner-pane").hidden = tab !== "planner";
  $("#write-pane").hidden = tab !== "write";
  classesModal.querySelector(".modal-card").classList.toggle("xwide", tab === "write");
  if (tab === "planner") renderPlanner();
  if (tab === "write") npOpenList();
}
document.querySelectorAll("#classes-modal .ctab").forEach((b) => (b.onclick = () => classesTab(b.dataset.tab)));
async function openClasses(tab) {
  classesModal.hidden = false;
  classesTab(typeof tab === "string" ? tab : "notes");
  document.body.classList.remove("side-open");
  let data;
  try { data = (await api("/api/classes")).classes; } catch (err) { return toast(err.message, "bad"); }
  const names = Object.keys(data);
  $("#class-names").innerHTML = "";
  for (const n of names) { const o = document.createElement("option"); o.value = n; $("#class-names").append(o); }
  const list = $("#classes-list");
  list.innerHTML = "";
  if (!names.length) list.append(el("div", "muted small", "No classes yet. Add a note below, or just tell me in chat, like \"in history we're learning about the civil war\"."));
  for (const name of names) {
    const box = el("details", "class-box");
    box.open = names.length <= 2;
    const sum = el("summary", "");
    sum.append(el("b", "", "📓 " + name), el("span", "muted small", ` · ${data[name].length} note${data[name].length === 1 ? "" : "s"}`));
    box.append(sum);
    for (const n of [...data[name]].reverse()) {
      const row = el("div", "class-note");
      const meta = el("div", "muted small", new Date(n.time * 1000).toLocaleDateString() + (n.source && n.source !== "chat" ? " · 📎 " + n.source : ""));
      const del = el("button", "link", "Delete");
      del.onclick = async () => { await api("/api/classes/delete", { method: "POST", body: JSON.stringify({ class: name, note: n.id }) }); openClasses(); };
      meta.append(" ", del);
      if (n.id.startsWith("page-")) {
        const open = el("button", "link", "Open page");
        open.onclick = () => { classesTab("write"); npLoad(n.id.slice(5)); };
        meta.append(" ", open);
      }
      row.append(meta, el("div", "", n.text.length > 400 ? n.text.slice(0, 400) + "..." : n.text));
      box.append(row);
    }
    list.append(box);
  }
}
$("#open-classes").onclick = () => openClasses();
classesModal.addEventListener("click", (e) => {
  if (e.target === classesModal || e.target.closest("[data-close]")) classesModal.hidden = true;
});
$("#class-save").onclick = async () => {
  const cls = $("#class-name").value.trim(), text = $("#class-text").value.trim();
  if (!cls || !text) return toast("Pick a class and write a note.", "bad");
  try { const r = await api("/api/classes/note", { method: "POST", body: JSON.stringify({ class: cls, text }) });
        toast(`📓 Saved to ${r.class}`, "good"); $("#class-text").value = ""; openClasses(); }
  catch (err) { toast(err.message, "bad"); }
};
$("#class-file").onchange = async (e) => {
  const f = e.target.files[0], cls = $("#class-name").value.trim();
  e.target.value = "";
  if (!f) return;
  if (!cls) return toast("Type the class name first.", "bad");
  const form = new FormData(); form.append("file", f); form.append("class", cls);
  try {
    const r = await fetch("/api/classes/upload", { method: "POST", body: form });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || "Upload failed");
    toast(`📓 Saved ${f.name} to ${d.class}`, "good"); openClasses();
  } catch (err) { toast(err.message, "bad"); }
};

// ---------- ✏️ Notes pages: type or write by hand ----------
const np = { id: null, timer: null, saving: false, again: false, dirty: false };
const npEd = $("#np-editor");
const npUid = () => Math.random().toString(36).slice(2, 10);
$("#np-cta").onclick = () => classesTab("write");

async function npOpenList(selectFirst = true) {
  let d;
  try { d = await api("/api/pages"); } catch (err) { return toast(err.message, "bad"); }
  const list = $("#np-pages");
  list.innerHTML = "";
  if (!d.pages.length) list.append(el("div", "muted small", "No pages yet."));
  for (const p of d.pages) {
    const b = el("button", "np-page" + (p.id === np.id ? " on" : ""));
    b.type = "button";
    b.append(el("b", "", p.title || "Untitled"), el("small", "muted", `${p.class || "No class"} · ${new Date(p.updated * 1000).toLocaleDateString(undefined, { month: "short", day: "numeric" })}`));
    b.onclick = () => npLoad(p.id);
    list.append(b);
  }
  if (selectFirst && !np.id && !np.fresh) d.pages.length ? npLoad(d.pages[0].id) : npBlank();
}

async function npFlush() {
  if (np.dirty) { clearTimeout(np.timer); await npSave(); }
}

function npBlank() {
  np.id = null; np.dirty = false; np.fresh = true;
  $("#np-title").value = ""; npEd.innerHTML = "";
  const last = store.get("neural-np-class") || "";
  $("#np-class").value = last;
  $("#np-status").textContent = "";
  npEd.focus();
}

async function npLoad(id) {
  await npFlush();
  let p;
  try { p = await api("/api/pages/" + id); } catch (err) { return toast(err.message, "bad"); }
  np.id = p.id; np.dirty = false; np.fresh = false;
  $("#np-title").value = p.title || "";
  $("#np-class").value = p.class || "";
  npEd.innerHTML = p.html || "";
  const draws = Object.fromEntries((p.drawings || []).map((d) => [d.id, d]));
  npEd.querySelectorAll("figure[data-draw]").forEach((f) => npDrawBlock(f, draws[f.dataset.draw]));
  npEd.querySelectorAll('input[type="checkbox"]').forEach(npHookCheck);
  $("#np-status").textContent = "Saved ✓";
  document.querySelectorAll(".np-page").forEach((b) => b.classList.remove("on"));
  npOpenList(false);
}

$("#np-new").onclick = async () => { await npFlush(); npBlank(); npOpenList(false); };

// what Neural reads: typed text in reading order ([x] / [ ] for to-dos), drawings read on the server
function npText(node) {
  let out = "";
  for (const c of node.childNodes) {
    if (c.nodeType === 3) out += c.textContent;
    else if (c.nodeType === 1) {
      if (c.matches("figure")) continue;
      if (c.matches('input[type="checkbox"]')) { out += c.checked ? "[x] " : "[ ] "; continue; }
      if (c.matches("br")) { out += "\n"; continue; }
      const block = /^(DIV|P|H1|H2|H3|LI|UL|OL)$/.test(c.tagName);
      if (c.tagName === "LI") out += "- ";
      out += npText(c);
      if (block && !out.endsWith("\n")) out += "\n";
    }
  }
  return out;
}

function npChanged(delay = 1200) {
  np.dirty = true;
  $("#np-status").textContent = "Editing...";
  clearTimeout(np.timer);
  np.timer = setTimeout(npSave, delay);
}

async function npSave() {
  if (np.saving) { np.again = true; return; }
  const title = $("#np-title").value.trim(), cls = $("#np-class").value.trim();
  const text = npText(npEd).replace(/\n{3,}/g, "\n\n").trim();
  const drawings = [...npEd.querySelectorAll("figure[data-draw]")].filter((f) => f._draw && !f._draw.empty())
    .map((f) => ({ id: f.dataset.draw, png: f._draw.png(), photo: f.dataset.photo === "1" }));
  if (!title && !text && !drawings.length) { np.dirty = false; $("#np-status").textContent = ""; return; }
  const copy = npEd.cloneNode(true);
  copy.querySelectorAll("figure[data-draw]").forEach((f) => (f.innerHTML = ""));
  np.saving = true; np.dirty = false;
  $("#np-status").textContent = drawings.length ? "Saving & reading your writing..." : "Saving...";
  try {
    const r = await api("/api/pages", { method: "POST", body: JSON.stringify({ id: np.id, title, class: cls, text, html: copy.innerHTML, drawings }) });
    const isNew = !np.id;
    np.id = r.id;
    if (cls) store.set("neural-np-class", cls);
    for (const [id, t] of Object.entries(r.read)) {
      const f = npEd.querySelector(`figure[data-draw="${id}"]`);
      if (f && f._draw) f._draw.setRead(t);
    }
    $("#np-status").textContent = cls ? "Saved ✓" : "Saved ✓ · add a class so Neural files it";
    if (!title && r.title) $("#np-title").value = r.title;
    if (isNew || (!title && r.title)) npOpenList(false);
  } catch (err) { np.dirty = true; $("#np-status").textContent = "Not saved: " + err.message; }
  np.saving = false;
  if (np.again) { np.again = false; npSave(); }
}

npEd.addEventListener("input", () => { npShortcuts(); npChanged(); });
$("#np-title").addEventListener("input", () => npChanged());
$("#np-class").addEventListener("change", () => npChanged(200));

function npBlockAtCaret() {
  const sel = getSelection();
  if (!sel.rangeCount) return null;
  let n = sel.anchorNode;
  while (n && n !== npEd && !(n.nodeType === 1 && /^(DIV|P|H1|H2|H3|LI)$/.test(n.tagName))) n = n.parentNode;
  return n === npEd ? null : n;
}
function npCaretToEnd(node) {
  const r = document.createRange(); r.selectNodeContents(node); r.collapse(false);
  const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r);
}
function npHookCheck(cb) {
  cb.onchange = () => { cb.toggleAttribute("checked", cb.checked); cb.parentElement.classList.toggle("done", cb.checked); npChanged(400); };
}
function npChecklist(block) {
  const row = document.createElement("div");
  row.className = "chk";
  const cb = document.createElement("input");
  cb.type = "checkbox"; npHookCheck(cb);
  const keep = block && block.textContent.replace(/\u00a0/g, " ").trim();
  row.append(cb, document.createTextNode(keep ? " " + keep : "\u00a0"));
  if (block && block.parentNode) block.replaceWith(row);
  else insertNodeAtCaret(row);
  npCaretToEnd(row);
  return row;
}
function insertNodeAtCaret(node) {
  const sel = getSelection();
  if (!sel.rangeCount || !npEd.contains(sel.anchorNode)) { npEd.append(node); return; }
  const blk = npBlockAtCaret();
  if (blk) blk.after(node); else { const r = sel.getRangeAt(0); r.collapse(false); r.insertNode(node); }
}
// markdown-style shortcuts: "# " heading, "## " small heading, "- " bullets, "[] " to-do
function npShortcuts() {
  const sel = getSelection(), tn = sel.anchorNode;
  if (!tn || tn.nodeType !== 3 || !npEd.contains(tn)) return;
  const blk = npBlockAtCaret();
  if (blk && blk.tagName === "LI" && /^[-*][ \u00a0]/.test(tn.textContent) && sel.anchorOffset === 2) {  // already a bullet
    tn.textContent = tn.textContent.slice(2); npCaretToEnd(blk); return;
  }
  if (blk && (blk.tagName === "LI" || /^H[123]$/.test(blk.tagName) || blk.classList.contains("chk"))) return;
  if (blk && blk.firstChild !== tn) return;
  const m = tn.textContent.replace(/\u00a0/g, " ").match(/^(##|#|[-*]|\[\s?\]) /);
  if (!m || sel.anchorOffset !== m[0].length) return;
  tn.textContent = tn.textContent.slice(m[0].length);
  let target = blk;
  if (!target) {  // text sitting right in the page: wrap it in its own line first
    target = document.createElement("div");
    tn.replaceWith(target); target.append(tn);
  }
  if (!tn.textContent) target.innerHTML = "<br>";
  const r = document.createRange(); r.setStart(target, 0); r.collapse(true); sel.removeAllRanges(); sel.addRange(r);
  if (m[1] === "#" || m[1] === "##") document.execCommand("formatBlock", false, m[1] === "#" ? "h1" : "h2");
  else if (m[1] === "-" || m[1] === "*") document.execCommand("insertUnorderedList");
  else npChecklist(target);
}
npEd.addEventListener("keydown", (e) => {
  if (e.key !== "Enter" || e.shiftKey) return;
  const blk = npBlockAtCaret();
  if (blk && blk.classList.contains("chk")) {
    e.preventDefault();
    if (!blk.textContent.replace(/\u00a0/g, "").trim()) { const d = document.createElement("div"); d.append(document.createElement("br")); blk.replaceWith(d); npCaretToEnd(d); }
    else { const row = npChecklist(null); blk.after(row); npCaretToEnd(row); }
    npChanged();
  } else if (blk && /^H[123]$/.test(blk.tagName)) {
    e.preventDefault();
    const d = document.createElement("div"); d.append(document.createElement("br")); blk.after(d); npCaretToEnd(d); npChanged();
  }
});

document.querySelectorAll("#np-tools button").forEach((b) => {
  b.onmousedown = (e) => e.preventDefault();  // keep the cursor in the page
  b.onclick = () => {
    const c = b.dataset.cmd;
    if (!npEd.contains(getSelection().anchorNode) && c !== "draw") npEd.focus();
    if (c === "h1" || c === "h2") { const blk = npBlockAtCaret(); document.execCommand("formatBlock", false, blk && blk.tagName === c.toUpperCase() ? "div" : c); }
    else if (c === "ul") document.execCommand("insertUnorderedList");
    else if (c === "chk") npChecklist(npBlockAtCaret());
    else if (c === "mark") document.execCommand("hiliteColor", false, "#fde68a");
    else if (c === "draw") {
      const f = document.createElement("figure");
      f.dataset.draw = npUid();
      f.className = "draw-block"; f.contentEditable = "false";
      insertNodeAtCaret(f);
      const after = document.createElement("div"); after.append(document.createElement("br")); f.after(after);
      npDrawBlock(f, null);
      f.scrollIntoView({ block: "nearest", behavior: "smooth" });
    } else document.execCommand(c);
    npChanged();
  };
});

// ✍️ a box to write or draw in (finger, stylus or trackpad)
function npDrawBlock(fig, saved) {
  fig.className = "draw-block"; fig.contentEditable = "false"; fig.innerHTML = "";
  const bar = el("div", "draw-bar");
  const colors = ["#1f2937", "#2563eb", "#dc2626", "#16a34a"];
  let color = colors[0], size = 3, erase = false;
  const canvas = document.createElement("canvas");
  const isPhoto = !!saved?.photo;
  fig.dataset.photo = isPhoto ? "1" : "";
  const read = el("div", "draw-read muted small", saved?.text ? "📖 Neural read: " + saved.text : isPhoto ? "📖 Reading your page..." : "Write here. Neural reads your handwriting when you pause.");
  const swatches = colors.map((c) => {
    const s = el("button", "swatch" + (c === color ? " on" : ""));
    s.type = "button"; s.style.background = c; s.title = "Pen color";
    s.onclick = () => { color = c; erase = false; bar.querySelectorAll(".swatch,.eraser").forEach((x) => x.classList.remove("on")); s.classList.add("on"); };
    return s;
  });
  const thick = el("button", "tool", "✒️"); thick.type = "button"; thick.title = "Pen size";
  thick.onclick = () => { size = size === 3 ? 6 : size === 6 ? 1.6 : 3; thick.textContent = size === 6 ? "🖊️" : size === 1.6 ? "✏️" : "✒️"; };
  const eraser = el("button", "tool eraser", "🧽"); eraser.type = "button"; eraser.title = "Eraser";
  eraser.onclick = () => { erase = true; bar.querySelectorAll(".swatch").forEach((x) => x.classList.remove("on")); eraser.classList.add("on"); };
  const undoB = el("button", "tool", "↶"); undoB.type = "button"; undoB.title = "Undo";
  const clear = el("button", "tool", "Clear"); clear.type = "button";
  const taller = el("button", "tool", "⇕"); taller.type = "button"; taller.title = "More room";
  const remove = el("button", "tool danger", "✕"); remove.type = "button"; remove.title = "Remove this box";
  bar.append(...swatches, thick, eraser, undoB, taller, clear, el("span", "grow"), remove);
  fig.append(bar, canvas, read);

  const ctx = canvas.getContext("2d");
  const dpr = Math.max(1, Math.min(2, window.devicePixelRatio || 1));
  let h = saved?.h || 300, inked = !!saved, history = [];
  function resize(keep) {
    const img = keep ? canvas.toDataURL() : null;
    const w = Math.max(280, npEd.clientWidth - 30);
    canvas.width = w * dpr; canvas.height = h * dpr;
    canvas.style.width = w + "px"; canvas.style.height = h + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.lineCap = ctx.lineJoin = "round";
    if (img) { const i = new Image(); i.onload = () => ctx.drawImage(i, 0, 0, i.width / dpr, i.height / dpr); i.src = img; }
  }
  resize(false);
  if (saved?.png) {
    const i = new Image();
    i.onload = () => {
      h = Math.max(h, Math.round(i.height / (i.width / (canvas.width / dpr))));
      resize(false);
      ctx.drawImage(i, 0, 0, canvas.width / dpr, (i.height * canvas.width) / i.width / dpr);
    };
    i.src = saved.png;
  }
  let drawing = false, last = null, penSeen = false, readTimer = null;
  const pos = (e) => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  canvas.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "pen") penSeen = true;
    if (penSeen && e.pointerType === "touch") return;  // resting your palm while using a stylus
    e.preventDefault();
    canvas.setPointerCapture(e.pointerId);
    history.push(ctx.getImageData(0, 0, canvas.width, canvas.height)); if (history.length > 25) history.shift();
    drawing = true; last = pos(e);
    clearTimeout(readTimer);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!drawing) return;
    const p = pos(e);
    const pressure = e.pointerType === "pen" && e.pressure ? 0.5 + e.pressure : 1;
    ctx.globalCompositeOperation = erase ? "destination-out" : "source-over";
    ctx.strokeStyle = color; ctx.lineWidth = erase ? 22 : size * pressure;
    ctx.beginPath(); ctx.moveTo(...last); ctx.lineTo(...p); ctx.stroke();
    last = p; inked = true;
  });
  const end = () => {
    if (!drawing) return;
    drawing = false;
    read.textContent = "✍️ ...";
    npChanged(1800);  // reads your writing once you pause
  };
  canvas.addEventListener("pointerup", end);
  canvas.addEventListener("pointercancel", end);
  undoB.onclick = () => { const s = history.pop(); if (s) { ctx.putImageData(s, 0, 0); npChanged(1800); } };
  clear.onclick = () => { history.push(ctx.getImageData(0, 0, canvas.width, canvas.height)); ctx.clearRect(0, 0, canvas.width, canvas.height); inked = false; read.textContent = "Write here. Neural reads your handwriting when you pause."; npChanged(600); };
  taller.onclick = () => { h += 200; resize(true); npChanged(1500); };
  remove.onclick = () => { if (!inked || confirmRemove()) { fig.remove(); npChanged(300); } };
  function confirmRemove() { return window.confirm("Remove this handwriting box?"); }
  fig._draw = {
    empty: () => !inked,
    png() {  // white background so the handwriting reader sees dark ink on paper
      const out = document.createElement("canvas");
      out.width = canvas.width; out.height = canvas.height;
      const o = out.getContext("2d");
      o.fillStyle = "#fff"; o.fillRect(0, 0, out.width, out.height); o.drawImage(canvas, 0, 0);
      return isPhoto ? out.toDataURL("image/jpeg", 0.85) : out.toDataURL("image/png");
    },
    markInked() { inked = true; },
    setRead(t) { read.textContent = t ? "📖 Neural read: " + t : "🤔 I couldn't read that yet. Try writing a bit bigger."; },
  };
}

// 📷 scan a notebook page: photo -> a box on the page -> Neural reads it and files it under your class
async function npScan(fileList) {
  const files = [...fileList].filter((f) => f.type.startsWith("image/") || /\.(heic|heif)$/i.test(f.name));
  if (!files.length) return;
  if (!$("#np-class").value.trim()) $("#np-class").value = store.get("neural-np-class") || "";
  if (!$("#np-class").value.trim()) {
    toast("Type the class first (like Science), then scan again.", "bad");
    $("#np-class").focus();
    return;
  }
  for (const f of files) {
    let url;
    try { url = await npShrink(f); } catch { toast(`I couldn't open ${f.name}. Try a JPG or PNG.`, "bad"); continue; }
    const fig = document.createElement("figure");
    fig.dataset.draw = npUid();
    npEd.append(fig);
    const after = document.createElement("div"); after.append(document.createElement("br")); fig.after(after);
    const img = await new Promise((ok) => { const i = new Image(); i.onload = () => ok(i); i.src = url; });
    const w = Math.max(280, npEd.clientWidth - 30);
    npDrawBlock(fig, { png: url, photo: true, h: Math.round((img.height * w) / img.width) });
    fig._draw.markInked();
  }
  npEd.lastElementChild?.scrollIntoView({ block: "end", behavior: "smooth" });
  $("#np-status").textContent = "Reading your page...";
  clearTimeout(np.timer);
  npChanged(150);
}
function npShrink(file) {  // phone photos are huge: shrink to a size that reads well and saves fast
  return new Promise((ok, bad) => {
    const u = URL.createObjectURL(file);
    const i = new Image();
    i.onload = () => {
      const scale = Math.min(1, 1600 / Math.max(i.width, i.height));
      const c = document.createElement("canvas");
      c.width = Math.round(i.width * scale); c.height = Math.round(i.height * scale);
      const x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.drawImage(i, 0, 0, c.width, c.height);
      URL.revokeObjectURL(u);
      ok(c.toDataURL("image/jpeg", 0.85));
    };
    i.onerror = () => { URL.revokeObjectURL(u); bad(); };
    i.src = u;
  });
}
$("#np-scan").onchange = (e) => { npScan(e.target.files); e.target.value = ""; };
$("#np-scan2").onchange = async (e) => {
  const fl = [...e.target.files]; e.target.value = "";
  classesTab("write");
  await npFlush();
  npBlank();
  npScan(fl);
};

$("#np-delete").onclick = async () => {
  if (!np.id) return npBlank();
  if (!window.confirm("Delete this page? Neural will forget what's on it.")) return;
  clearTimeout(np.timer);
  await api(`/api/pages/${np.id}/delete`, { method: "POST" });
  np.id = null; np.dirty = false;
  toast("🗑 Page deleted", "good");
  npOpenList(true);
};
$("#np-ask").onclick = async () => {
  await npFlush();
  const cls = $("#np-class").value.trim();
  classesModal.hidden = true;
  input.value = cls ? `In my ${cls} notes, ` : "In my notes, ";
  input.focus();
};
window.addEventListener("beforeunload", () => { if (np.dirty) npSave(); });

// ---------- 💡 What Neural remembers ----------
async function renderAbout() {
  const list = $("#about-list");
  let d;
  try { d = await api("/api/aboutme"); } catch { return; }
  list.innerHTML = "";
  const rows = Object.entries(d.facts).map(([k, v]) => [k[0].toUpperCase() + k.slice(1), v, { fact: k }])
    .concat(d.likes.map((v) => ["Likes", v, { likes: v }]), d.dislikes.map((v) => ["Doesn't like", v, { dislikes: v }]));
  if (!rows.length) list.append(el("div", "muted small", "Nothing yet. Try telling me your name."));
  for (const [k, v, del] of rows) {
    const row = el("div", "mem-row");
    const txt = el("div", "");
    txt.append(el("b", "", k), el("div", "muted small", v));
    const x = el("button", "icon-btn", "✕");
    x.title = "Forget this";
    x.onclick = async () => { await api("/api/aboutme/delete", { method: "POST", body: JSON.stringify(del) }); renderAbout(); };
    row.append(txt, x);
    list.append(row);
  }
}
async function renderMemories() {
  renderAbout();
  const list = $("#memory-list");
  let data;
  try { data = (await api("/api/memories")).memories; } catch { return; }
  list.innerHTML = "";
  $("#memory-count").textContent = data.length ? `(${data.length})` : "";
  if (!data.length) list.append(el("div", "muted small", "Nothing yet. Teach me in chat, or I'll remember things I look up."));
  for (const m of data.slice(0, 200)) {
    const row = el("div", "mem-row");
    const txt = el("div", "");
    txt.append(el("b", "", m.question), el("div", "muted small", m.answer.length > 160 ? m.answer.slice(0, 160) + "..." : m.answer));
    const del = el("button", "icon-btn", "✕");
    del.title = "Forget this";
    del.onclick = async () => {
      try { await api("/api/memories/delete", { method: "POST", body: JSON.stringify({ question: m.question, answer: m.answer, time: m.time }) });
            toast("💡 Forgotten"); renderMemories(); }
      catch (err) { toast(err.message, "bad"); }
    };
    row.append(txt, del);
    list.append(row);
  }
}
$("#memory-box").addEventListener("toggle", (e) => { if (e.target.open) renderMemories(); });


// ---------- 🎯 Quiz card ----------
function quizCard(quiz) {
  const card = el("div", "quiz");
  let i = 0, score = 0;
  const show = () => {
    card.innerHTML = "";
    if (i >= quiz.length) {
      const pct = Math.round((score / quiz.length) * 100);
      const msg = pct === 100 ? "Perfect score! 🏆" : pct >= 80 ? "Great job! 🌟" : pct >= 50 ? "Not bad, keep going! 💪" : "Keep studying, you've got this! 📚";
      card.append(el("div", "quiz-done", `${score} / ${quiz.length} · ${msg}`));
      const again = el("button", "ghost", "↻ Try again");
      again.type = "button";
      again.onclick = () => { i = 0; score = 0; show(); };
      card.append(again);
      if (pct === 100) confetti(card);
      return;
    }
    const q = quiz[i];
    const head = el("div", "quiz-head");
    head.append(el("span", "muted small", `Question ${i + 1} of ${quiz.length}`), el("span", "muted small", `Score ${score}`));
    const bar = el("div", "quiz-bar"); const fill = el("div"); fill.style.width = (i / quiz.length) * 100 + "%"; bar.append(fill);
    card.append(head, bar, el("div", "quiz-q", q.q));
    const opts = el("div", "quiz-opts");
    for (const o of q.options) {
      const b = el("button", "quiz-opt", o);
      b.type = "button";
      b.onclick = () => {
        opts.querySelectorAll("button").forEach((x) => {
          x.disabled = true;
          if (x.textContent === q.answer) x.classList.add("right");
        });
        if (o === q.answer) { score++; b.classList.add("right", "pop"); }
        else b.classList.add("wrong");
        card.append(el("div", "quiz-explain", (o === q.answer ? "✅ Correct! " : "❌ Not quite. ") + q.explain));
        const next = el("button", "primary", i + 1 < quiz.length ? "Next →" : "See score");
        next.type = "button";
        next.onclick = () => { i++; show(); };
        card.append(next);
        next.focus();
      };
      opts.append(b);
    }
    card.append(opts);
  };
  show();
  return card;
}

// ---------- 🃏 Flashcards ----------
function flashcardDeck(cards) {
  const deck = el("div", "flashdeck");
  let i = 0;
  const card = el("button", "flashcard");
  card.type = "button";
  const front = el("div", "face front"), back = el("div", "face back");
  card.append(front, back);
  const nav = el("div", "flash-nav");
  const prev = el("button", "ghost", "←"), next = el("button", "ghost", "→"), count = el("span", "muted small");
  prev.type = next.type = "button";
  const show = () => {
    card.classList.remove("flipped");
    front.textContent = cards[i].front;
    back.textContent = cards[i].back;
    count.textContent = `${i + 1} / ${cards.length} · tap to flip`;
  };
  card.onclick = () => card.classList.toggle("flipped");
  prev.onclick = () => { i = (i - 1 + cards.length) % cards.length; show(); };
  next.onclick = () => { i = (i + 1) % cards.length; show(); };
  nav.append(prev, count, next);
  deck.append(card, nav);
  show();
  return deck;
}

function confetti(parent) {
  const box = el("div", "confetti");
  const colors = ["#8AB4F8", "#38bdf8", "#4ade80", "#facc15", "#f472b6"];
  for (let k = 0; k < 40; k++) {
    const p = el("i");
    p.style.left = Math.random() * 100 + "%";
    p.style.background = colors[k % colors.length];
    p.style.animationDelay = Math.random() * 0.4 + "s";
    p.style.transform = `rotate(${Math.random() * 360}deg)`;
    box.append(p);
  }
  parent.append(box);
  setTimeout(() => box.remove(), 2500);
}

// ---------- 🏠 Home screen ----------
async function loadHome() {
  let h;
  try { h = await api("/api/home"); } catch { return; }
  $("#empty h1").textContent = `${h.hello}! I'm Neural.`;
  const up = $("#coming-up");
  up.innerHTML = "";
  up.hidden = !h.due.length;
  if (h.due.length) {
    up.append(el("div", "up-title", "📅 Coming up"));
    for (const d of h.due) {
      const row = el("button", "up-row");
      row.type = "button";
      row.append(el("b", "", d.title), el("span", d.days <= 2 ? "soon" : "muted", `${d.label} · ${d.when}`));
      row.onclick = () => (d.class ? sendMessage(`Quiz me on ${d.class.toLowerCase()}`) : openClasses("planner"));
      up.append(row);
    }
  }
  // Ideas made for you go first; the rest of the 6 slots are the usual suggestions.
  const box = $(".suggestions");
  box.querySelectorAll(".idea").forEach((b) => b.remove());
  const defaults = [...box.children];
  h.ideas.slice().reverse().forEach((idea) => {
    const b = el("button", "idea");
    b.type = "button";
    b.append(icon(idea.icon || "spark", 20), el("b", "", idea.title), el("small", "", idea.ask));
    b.onclick = () => sendMessage(idea.ask);
    box.prepend(b);
  });
  defaults.forEach((c, k) => (c.hidden = k >= 6 - h.ideas.length));
}
loadHome();

$("#mcp-discover").onclick = async () => {
  const b = $("#mcp-discover");
  b.disabled = true; b.textContent = "🔍 Looking...";
  try {
    const r = await api("/api/mcp/discover", { method: "POST" });
    toast(r.added.length ? `🔌 Found ${r.added.join(", ")}` : "No new MCP servers found", r.added.length ? "good" : undefined);
    setTimeout(openTools, r.added.length ? 2500 : 0);
  } catch (err) { toast(err.message, "bad"); }
  b.disabled = false; b.textContent = "🔍 Find my MCP servers";
};

hydrateIcons();
setTarget(null);


// ---------- ❓ Question card (multiple choice, like Claude's) ----------
function askCard(ask, old) {
  const card = el("div", "ask");
  if (ask.header) card.append(el("span", "ask-chip", ask.header));
  card.append(el("div", "ask-q", ask.question));
  const list = el("div", "ask-list");
  const done = (row) => {
    list.querySelectorAll("button, input").forEach((x) => (x.disabled = true));
    if (row) row.classList.add("picked");
    card.classList.add("answered");
  };
  ask.options.forEach((o, i) => {
    const row = el("button", "ask-opt");
    row.type = "button";
    const n = el("span", "ask-n", String(i + 1));
    const txt = el("span", "ask-txt");
    txt.append(el("b", "", o.label));
    if (o.description) txt.append(el("small", "", o.description));
    row.append(n, txt);
    row.onclick = () => {
      done(row);
      if (o.send) sendMessage(o.send);
      else if (o.fill) { input.value = o.fill; input.focus(); input.dispatchEvent(new Event("input")); }
    };
    list.append(row);
  });
  if (ask.other !== false) {
    const row = el("div", "ask-opt other");
    const n = el("span", "ask-n", String(ask.options.length + 1));
    const box = el("input");
    box.placeholder = "Something else...";
    box.onkeydown = (e) => {
      if (e.key === "Enter" && box.value.trim()) { done(row); sendMessage(box.value.trim()); }
    };
    row.append(n, box);
    list.append(row);
  }
  card.append(list);
  if (old) done();
  // Number keys pick an option, like Claude's questions.
  card.tabIndex = 0;
  card.onkeydown = (e) => {
    const k = +e.key;
    if (k >= 1 && k <= ask.options.length && !card.classList.contains("answered")) list.children[k - 1].click();
  };
  return card;
}

// ---------- 🎞️ Slide deck viewer ----------
const SLIDE_THEMES = ["midnight", "sunset", "ocean", "paper"];
function slideDeck(deck) {
  const wrap = el("div", "deck");
  const stage = el("div", "deck-stage theme-" + (deck.theme || "midnight"));
  const all = [{ cover: true, title: deck.title, sub: deck.subtitle, src: deck.source }].concat(deck.slides);
  let i = 0;
  const draw = () => {
    stage.innerHTML = "";
    const s = all[i];
    const slide = el("div", "deck-slide" + (s.cover ? " cover" : ""));
    slide.append(el("div", "deck-bar"));
    slide.append(el(s.cover ? "h1" : "h2", "", s.title));
    if (s.cover) {
      slide.append(el("p", "deck-sub", s.sub || ""));
      if (s.src) slide.append(el("small", "deck-src", s.src.replace(/^Wikipedia: .*/, "Source: Wikipedia")));
    } else {
      const ul = el("ul");
      s.bullets.forEach((b, k) => { const li = el("li", "", b); li.style.animationDelay = k * 0.08 + "s"; ul.append(li); });
      slide.append(ul);
    }
    slide.append(el("span", "deck-num", `${i + 1} / ${all.length}`));
    stage.append(slide);
    dots.querySelectorAll("i").forEach((d, k) => d.classList.toggle("on", k === i));
  };
  const go = (d) => { i = Math.max(0, Math.min(all.length - 1, i + d)); draw(); };
  stage.onclick = (e) => go(e.offsetX < stage.clientWidth / 3 ? -1 : 1);
  const bar = el("div", "deck-tools");
  const prev = el("button", "ghost", "←"), next = el("button", "ghost", "→");
  prev.onclick = () => go(-1); next.onclick = () => go(1);
  const dots = el("div", "deck-dots");
  all.forEach((_, k) => { const d = el("i"); d.onclick = () => { i = k; draw(); }; dots.append(d); });
  const themes = el("div", "deck-themes");
  SLIDE_THEMES.forEach((t) => {
    const b = el("button", "theme-dot theme-" + t);
    b.title = t[0].toUpperCase() + t.slice(1);
    b.onclick = () => { stage.className = "deck-stage theme-" + t; deck.theme = t; };
    themes.append(b);
  });
  const present = el("button", "ghost", "");
  present.append(icon("screen", 15), " Present");
  present.onclick = () => (stage.requestFullscreen || stage.webkitRequestFullscreen).call(stage);
  const dl = el("button", "primary", "");
  dl.append(icon("download", 15), " PowerPoint");
  dl.onclick = async () => {
    dl.disabled = true;
    try {
      const r = await fetch("/api/slides/pptx", { method: "POST", headers: { "Content-Type": "application/json" },
                                                  body: JSON.stringify({ deck }) });
      if (!r.ok) throw new Error((await r.json()).error);
      const a = el("a"); a.href = URL.createObjectURL(await r.blob()); a.download = (deck.title || "slides") + ".pptx"; a.click();
      toast("🎞️ Downloaded " + a.download, "good");
    } catch (err) { toast(err.message || "Download failed", "bad"); }
    dl.disabled = false;
  };
  [prev, next].forEach((b) => (b.type = "button"));
  bar.append(prev, dots, next, themes, present, dl);
  wrap.append(stage, bar);
  wrap.tabIndex = 0;
  wrap.onkeydown = (e) => { if (e.key === "ArrowRight" || e.key === " ") go(1); if (e.key === "ArrowLeft") go(-1); };
  stage.tabIndex = 0;
  stage.addEventListener("keydown", (e) => { e.stopPropagation(); wrap.onkeydown(e); });
  draw();
  return wrap;
}

// ---------- 🖥️ "Do it" card for screen control ----------
function actionCard(action, old) {
  const card = el("div", "action");
  const txt = el("div", "action-txt");
  txt.append(el("b", "", action.label), el("small", "muted", action.detail || ""));
  const go = el("button", "primary", "Do it"), no = el("button", "ghost", "Cancel");
  go.type = no.type = "button";
  const finish = (msg, cls) => { card.innerHTML = ""; card.append(el("div", "action-done " + (cls || ""), msg)); };
  go.onclick = async () => {
    go.disabled = no.disabled = true;
    try { finish("✅ " + (await api("/api/screen/do", { method: "POST", body: JSON.stringify({ id: action.id }) })).message); }
    catch (err) { finish("⚠️ " + err.message, "bad"); }
  };
  no.onclick = () => finish("Cancelled", "muted");
  card.append(iconBadge(action.kind === "url" ? "geography" : action.kind === "app" ? "app" : "screen", "#22d3ee", 16), txt, no, go);
  if (old) finish(action.label, "muted");
  return card;
}


// ---------- ☁️ Cloud backup ----------
function ago(t) {
  const m = Math.round((Date.now() / 1000 - t) / 60);
  return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`;
}
let cloudPoll = null;
async function renderCloud() {
  let c;
  try { c = await api("/api/cloud"); } catch { return; }
  $("#cloud-setup").hidden = c.configured;
  $("#cloud-ready").hidden = !c.configured;
  $("#cloud-auto").checked = c.auto !== false;
  const host = (c.url || "").replace(/^https?:\/\//, "");
  $("#cloud-info").textContent = c.configured
    ? `Connected to ${host}. ` + (c.last_backup ? `Last backup ${ago(c.last_backup)} (${(c.last_size / 1e6).toFixed(1)} MB).` : "No backup yet.")
    : "";
  $("#cloud-backup").disabled = $("#cloud-restore").disabled = c.busy;
  $("#cloud-stage").textContent = c.error ? "⚠️ " + c.error : c.busy ? "⏳ " + c.stage + "..." : "";
  if (c.busy && !cloudPoll) cloudPoll = setInterval(renderCloud, 1000);
  if (!c.busy && cloudPoll) {
    clearInterval(cloudPoll); cloudPoll = null;
    if (!c.error && (c.stage === "done-restore" || lastCloudJob === "restore")) {
      toast("☁️ Restored! Neural is back to normal.", "good");
      try {  // your old chats and class notes follow you to this browser
        const r = await api("/api/cloud/adopt", { method: "POST" });
        if (r.switched) setTimeout(() => location.reload(), 1200);
      } catch {}
    } else if (!c.error) toast("☁️ Backed up", "good");
    lastCloudJob = null;
    refreshStats();
  }
}
let lastCloudJob = null;
$("#cloud-connect").onclick = async () => {
  const b = $("#cloud-connect");
  b.disabled = true; b.textContent = "Connecting...";
  try {
    const r = await api("/api/cloud/connect", { method: "POST",
      body: JSON.stringify({ url: $("#cloud-url").value, key: $("#cloud-key").value }) });
    $("#cloud-key").value = "";
    if (r.backup && confirm(`Found a backup from ${ago(r.backup.time)} (${r.backup.files} files, ${(r.backup.size / 1e6).toFixed(0)} MB` +
                            `${r.backup.has_model ? ", with your trained model" : ""}). Restore it onto this computer now?`)) {
      lastCloudJob = "restore";
      await api("/api/cloud/restore", { method: "POST" });
    } else if (!r.backup) {
      lastCloudJob = "backup";
      await api("/api/cloud/backup", { method: "POST" });  // first backup right away
    }
    toast("☁️ Connected to Supabase", "good");
  } catch (err) { toast(err.message, "bad"); }
  b.disabled = false; b.textContent = "Connect";
  renderCloud();
};
$("#cloud-backup").onclick = async () => {
  try { lastCloudJob = "backup"; await api("/api/cloud/backup", { method: "POST" }); } catch (err) { toast(err.message, "bad"); }
  renderCloud();
};
$("#cloud-restore").onclick = async () => {
  if (!confirm("Download the cloud backup onto this computer? Files here that are different get replaced by the backup.")) return;
  try { lastCloudJob = "restore"; await api("/api/cloud/restore", { method: "POST" }); } catch (err) { toast(err.message, "bad"); }
  renderCloud();
};
$("#cloud-disconnect").onclick = async () => {
  if (!confirm("Disconnect cloud backup on this computer? Your backup stays in Supabase.")) return;
  await api("/api/cloud/settings", { method: "POST", body: JSON.stringify({ disconnect: true }) });
  renderCloud();
};
$("#cloud-auto").onchange = (e) => api("/api/cloud/settings", { method: "POST", body: JSON.stringify({ auto: e.target.checked }) });



// ---------- 📅 Planner ----------
let plannerMonth = null;
async function renderPlanner() {
  let data;
  try { data = await api("/api/planner"); } catch { return; }
  const items = data.items;
  $("#plan-class-list").innerHTML = data.classes.map((c) => `<option value="${c}">`).join("");
  // month calendar
  const now = new Date();
  plannerMonth = plannerMonth || new Date(now.getFullYear(), now.getMonth(), 1);
  const y = plannerMonth.getFullYear(), m = plannerMonth.getMonth();
  $("#plan-month").textContent = plannerMonth.toLocaleDateString(undefined, { month: "long", year: "numeric" });
  const grid = $("#plan-grid");
  grid.innerHTML = "";
  ["S", "M", "T", "W", "T", "F", "S"].forEach((d) => grid.append(el("div", "pg-head", d)));
  const first = new Date(y, m, 1).getDay(), days = new Date(y, m + 1, 0).getDate();
  for (let i = 0; i < first; i++) grid.append(el("div", "pg-day empty"));
  const iso = (d) => `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
  for (let d = 1; d <= days; d++) {
    const cell = el("div", "pg-day");
    if (y === now.getFullYear() && m === now.getMonth() && d === now.getDate()) cell.classList.add("today");
    cell.append(el("span", "pg-num", String(d)));
    items.filter((it) => it.date === iso(d)).forEach((it) => {
      const chip = el("span", "pg-item" + (it.done ? " done" : ""), it.title);
      chip.title = it.title + (it.note ? " - " + it.note : "");
      cell.append(chip);
    });
    cell.onclick = () => { $("#plan-date").value = iso(d); $("#plan-title").focus(); };
    grid.append(cell);
  }
  // list
  const list = $("#plan-list");
  list.innerHTML = "";
  const upcoming = items.filter((it) => it.days >= -1);
  if (!upcoming.length) list.append(el("div", "muted small", "Nothing coming up. Add something below, or tell me in chat like \"history test on friday\"."));
  for (const it of upcoming) {
    const row = el("label", "plan-row" + (it.done ? " done" : ""));
    const cb = el("input"); cb.type = "checkbox"; cb.checked = it.done;
    cb.onchange = async () => { await api("/api/planner/done", { method: "POST", body: JSON.stringify({ key: it.key, done: cb.checked }) });
                                if (cb.checked) toast("✅ Nice, one less thing!", "good"); renderPlanner(); loadHome(); };
    const txt = el("span", "plan-txt");
    txt.append(el("b", "", it.title), el("small", it.days <= 1 && !it.done ? "soon" : "muted", ` ${new Date(it.date + "T12:00").toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })} · ${it.when}${it.auto ? " · from your notes" : ""}`));
    row.append(cb, txt);
    if (!it.auto) {
      const del = el("button", "icon-btn", "✕"); del.type = "button"; del.title = "Remove";
      del.onclick = async (e) => { e.preventDefault(); await api("/api/planner/delete", { method: "POST", body: JSON.stringify({ key: it.key }) }); renderPlanner(); };
      row.append(del);
    }
    list.append(row);
  }
  $("#plan-remind").checked = store.get("neural-reminders") === "on" && "Notification" in window && Notification.permission === "granted";
}
$("#plan-prev").onclick = () => { plannerMonth = new Date(plannerMonth.getFullYear(), plannerMonth.getMonth() - 1, 1); renderPlanner(); };
$("#plan-next").onclick = () => { plannerMonth = new Date(plannerMonth.getFullYear(), plannerMonth.getMonth() + 1, 1); renderPlanner(); };
$("#plan-add").onclick = async () => {
  const title = $("#plan-title").value.trim(), date = $("#plan-date").value, cls = $("#plan-class").value.trim();
  if (!title || !date) return toast("Give it a name and a date.", "bad");
  try { await api("/api/planner", { method: "POST", body: JSON.stringify({ title, date, class: cls }) });
        $("#plan-title").value = ""; toast("📅 Added to your planner", "good"); renderPlanner(); loadHome(); }
  catch (err) { toast(err.message, "bad"); }
};
$("#plan-remind").onchange = async (e) => {
  if (e.target.checked) {
    if (!("Notification" in window)) { e.target.checked = false; return toast("This browser can't show reminders.", "bad"); }
    const p = await Notification.requestPermission();
    if (p !== "granted") { e.target.checked = false; return toast("Reminders need permission. Allow notifications for this page.", "bad"); }
    store.set("neural-reminders", "on"); toast("🔔 I'll remind you the day before and the morning of", "good"); checkReminders();
  } else store.set("neural-reminders", "off");
};
// 🔔 reminders while Neural is open: the day before (after 3pm) and the morning of
async function checkReminders() {
  if (store.get("neural-reminders") !== "on" || !("Notification" in window) || Notification.permission !== "granted") return;
  let data;
  try { data = await api("/api/planner"); } catch { return; }
  const hour = new Date().getHours();
  for (const it of data.items) {
    if (it.done) continue;
    const when = it.days === 1 && hour >= 15 ? "tomorrow" : it.days === 0 && hour >= 7 ? "today" : null;
    if (!when) continue;
    const key = `neural-reminded-${it.key}-${when}`;
    if (store.get(key)) continue;
    store.set(key, "1");
    new Notification(`📅 ${it.title} is ${when}`, { body: it.class ? `Want to study? Say "quiz me on ${it.class.toLowerCase()}".` : "From your Neural planner", icon: "/static/icons/icon-192.png" });
  }
}
setInterval(checkReminders, 30 * 60 * 1000);
setTimeout(checkReminders, 4000);


// ---------- 🗣️ Voice mode: talk hands-free, Neural talks back ----------
const voice = { on: false, rec: null, orb: null, quiet: 0 };
function voiceSay(state, text) {
  $("#voice-state").textContent = text;
  voice.orb?.setState(state);
}
function voiceSpeak(text) {
  return new Promise((done) => {
    if (!("speechSynthesis" in window) || !text) return done();
    speechSynthesis.cancel();
    const plain = text.replace(/```[\s\S]*?```/g, " (I put some code on the screen) ").replace(/[*`#>_]/g, "")
      .replace(/\[(\d+)\]/g, "").replace(/[\u{1F300}-\u{1FAFF}]/gu, "").slice(0, 1200);
    const u = new SpeechSynthesisUtterance(plain);
    u.rate = 1.04;
    u.onend = u.onerror = () => done();
    speechSynthesis.speak(u);
  });
}
function voiceListen() {
  if (!voice.on) return;
  const rec = new Recognition();
  voice.rec = rec;
  rec.lang = navigator.language || "en-US";
  rec.interimResults = true;
  let heard = "";
  voiceSay("listening", "Listening... just talk");
  $("#voice-heard").textContent = "";
  rec.onresult = (e) => {
    heard = [...e.results].map((r) => r[0].transcript).join(" ");
    $("#voice-heard").textContent = heard;
  };
  rec.onerror = (e) => { if (e.error === "not-allowed") { toast("Voice mode needs the microphone. Allow it for this page.", "bad"); voiceStop(); } };
  rec.onend = async () => {
    if (!voice.on) return;
    if (!heard.trim()) {
      if (++voice.quiet >= 3) { voiceSay("breathing", "Paused. Tap the orb to keep talking."); return; }
      return voiceListen();
    }
    voice.quiet = 0;
    voiceSay("composing", "Thinking...");
    await sendMessage(heard.trim());
    if (!voice.on) return;
    voiceSay("weaving", "Talking...");
    $("#voice-heard").textContent = lastAnswer.replace(/[*`#]/g, "").slice(0, 280);
    await voiceSpeak(lastAnswer);
    voiceListen();
  };
  try { rec.start(); } catch { setTimeout(voiceListen, 400); }
}
function voiceStart() {
  if (!Recognition) return toast("This browser can't do voice mode. Try Chrome or Safari.", "bad");
  voice.on = true; voice.quiet = 0;
  $("#voice-mode").hidden = false;
  voice.orb = makeOrb($("#voice-orb"), "listening", 180);
  voiceListen();
}
function voiceStop() {
  voice.on = false;
  try { voice.rec?.abort(); } catch {}
  speechSynthesis?.cancel();
  dropOrb(voice.orb); voice.orb = null;
  $("#voice-mode").hidden = true;
}
$("#voice-btn").onclick = () => { closePlus(); voiceStart(); };
$("#voice-end").onclick = voiceStop;
$("#voice-orb").onclick = () => { if (voice.on && voice.quiet >= 3) { voice.quiet = 0; voiceListen(); } else if (voice.on) { speechSynthesis.cancel(); } };


// ---------- 📱 phone access ----------
async function renderPhone() {
  let p;
  try { p = await api("/api/phone"); } catch { return; }
  $("#phone-toggle").textContent = p.enabled ? "Turn off" : "Turn on";
  $("#phone-box").hidden = !p.enabled;
  if (p.enabled) {
    $("#phone-url").textContent = p.url;
    $("#phone-pin").textContent = p.pin || "";
    $("#phone-qr").innerHTML = p.qr || "";
    $("#phone-qr").hidden = !p.qr;
  }
}
$("#phone-toggle").onclick = async () => {
  const on = $("#phone-toggle").textContent === "Turn on";
  try {
    await api("/api/phone", { method: "POST", body: JSON.stringify({ enable: on }) });
    toast(on ? "📱 Restarting so your phone can connect..." : "Phone access off. Restarting...", "good");
    $("#phone-toggle").disabled = true;
    // wait for Neural to come back
    for (let i = 0; i < 40; i++) {
      await new Promise((r) => setTimeout(r, 1500));
      try { const r = await fetch("/api/phone"); if (r.ok) break; } catch {}
    }
    $("#phone-toggle").disabled = false;
    renderPhone();
  } catch (err) { toast(err.message, "bad"); }
};
document.querySelector('#brain-modal .tab-btn[data-tab="settings"]')?.addEventListener("click", renderPhone);
$("#open-settings").addEventListener("click", renderPhone);

lookPicker($("#looks"));

// ---------- Quit: Neural keeps running when you close its window, so there's a button to stop it ----------
if (!["127.0.0.1", "localhost"].includes(location.hostname)) $("#quit-neural").hidden = true;
$("#quit-neural").onclick = async () => {
  if (!confirm("Quit Neural? Your chats are saved.")) return;
  try {
    const r = await fetch("/api/quit", { method: "POST", headers: { "X-Neural": "1" } });
    if (!r.ok) throw new Error((await r.json()).error);
  } catch (err) { return alert(err.message); }
  document.body.innerHTML = '<div class="bye"><h1>Neural is closed</h1><p>You can close this window. To start it again, open start.bat or the Neural icon on your desktop.</p></div>';
  setTimeout(() => window.close(), 1500);
};
