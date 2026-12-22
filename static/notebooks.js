// Neural Notebooks: sources, cited chat and a full Studio (audio, video, mind map, reports, flashcards, quiz,
// infographic, slide deck, data table), all running on your own computer.
"use strict";

const $ = (id) => document.getElementById(id);
const S = {
  status: null, nb: null, sources: [], notes: [], messages: [], settings: {}, busy: false, poll: null,
  view: null, srcView: null, generating: [],
};
const EMOJIS = ["📓", "📚", "🧠", "🔬", "💼", "🏠", "🎮", "✈️", "🎓", "💡", "📈", "🧪", "🎨", "🌱", "⚽", "🤖", "🎵", "🍳", "🏛️", "🧬"];
const CARD_COLORS = ["#e8f0fe", "#fce8e6", "#e6f4ea", "#fef7e0", "#f3e8fd", "#e4f7fb", "#fde7f3", "#fff3e0"];
const CARD_COLORS_DARK = ["#1f2a3f", "#3a2321", "#1d2f25", "#352e1b", "#2c2236", "#183236", "#3a1f2e", "#392b1a"];

// ---------------------------------------------------------------- icons (simple line icons drawn for Neural)
const P = {
  drive: '<path d="M8.5 3.5h7l6 10.5-3.5 6h-12L2.5 14z"/><path d="M8.5 3.5l6 10.5h7M2.5 14h12l-3.5 6"/>', folder: '<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H10l2 2.5h7.5A1.5 1.5 0 0 1 21 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>', close: '<path d="M6 6l12 12M18 6L6 18"/>', back: '<path d="M19 12H5M11 18l-6-6 6-6"/>',
  more: '<circle cx="12" cy="5" r="1.6" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.6" fill="currentColor" stroke="none"/><circle cx="12" cy="19" r="1.6" fill="currentColor" stroke="none"/>',
  download: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>', grid: '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
  list: '<path d="M9 6h12M9 12h12M9 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
  file: '<path d="M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8z"/><path d="M14 3v5h5"/>',
  doc: '<path d="M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
  web: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18"/>',
  text: '<path d="M4 6h16M4 12h16M4 18h10"/>', note: '<path d="M5 4h14v11l-5 5H5z"/><path d="M14 20v-5h5"/>',
  book: '<path d="M5 4.5A1.5 1.5 0 016.5 3H19v15H6.5A1.5 1.5 0 005 19.5z"/><path d="M5 19.5A1.5 1.5 0 006.5 21H19"/>',
  spark: '<path d="M12 3l1.9 5.6L19.5 10.5l-5.6 1.9L12 18l-1.9-5.6L4.5 10.5l5.6-1.9z"/><path d="M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z"/>',
  panelLeft: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>', panelRight: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M15 4v16"/>',
  tune: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  send: '<path d="M5 12h14M13 6l6 6-6 6"/>', copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a1 1 0 011-1h9"/>',
  podcast: '<path d="M4 15v-3a8 8 0 0116 0v3"/><path d="M4 15h3v5H5.5A1.5 1.5 0 014 18.5zM20 15h-3v5h1.5a1.5 1.5 0 001.5-1.5z"/>',
  video: '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="M16 10.5l5-3v9l-5-3z"/>',
  mindmap: '<circle cx="5.5" cy="12" r="2.5"/><circle cx="18.5" cy="5.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/><path d="M8 12h3c2 0 2-6.5 5-6.5M11 12c2 0 2 6.5 5 6.5"/>',
  report: '<path d="M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8z"/><path d="M14 3v5h5M9 12h6M9 16h6"/>',
  flashcards: '<rect x="3" y="7" width="13" height="13" rx="2"/><path d="M8 4h11a2 2 0 012 2v11"/>',
  games: '<path d="M6 8h12a4 4 0 0 1 4 4v1a4 4 0 0 1-7 2.6l-.6-.6h-4.8l-.6.6A4 4 0 0 1 2 13v-1a4 4 0 0 1 4-4z"/><path d="M7 11v3M5.5 12.5h3"/><circle cx="16" cy="11.5" r=".8"/><circle cx="18" cy="13.5" r=".8"/>',
  quiz: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 114 2c-1 .7-1.5 1.2-1.5 2.5M12 17.2h.01"/>',
  infographic: '<path d="M4 20V11M10 20V5M16 20v-7M21 20H3"/>', slides: '<rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M12 16v4M8 20h8"/>',
  table: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M9 4v16"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M14 6l4 4"/>',
  play: '<path d="M8 5.5v13l11-6.5z" fill="currentColor"/>', pause: '<path d="M8 5h3v14H8zM13 5h3v14h-3z" fill="currentColor" stroke="none"/>',
  prev: '<path d="M18 6v12l-9-6z" fill="currentColor"/><path d="M6 6v12"/>', next: '<path d="M6 6v12l9-6z" fill="currentColor"/><path d="M18 6v12"/>',
  shuffle: '<path d="M16 4h4v4M4 20L20 4M20 16v4h-4M14.5 14.5L20 20M4 4l5 5"/>', mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3"/>',
  full: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>', trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>', check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  cc: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M10.5 10.2a2 2 0 100 3.6M17 10.2a2 2 0 100 3.6"/>',
  join: '<circle cx="9" cy="8" r="3.5"/><path d="M3 20a6 6 0 0112 0M18 8v6M15 11h6"/>', print: '<path d="M7 9V3h10v6"/><rect x="4" y="9" width="16" height="8" rx="2"/><path d="M7 14h10v7H7z"/>',
  hint: '<path d="M9 18h6M10 21h4M12 3a6 6 0 00-4 10.5c.6.6 1 1.4 1 2.5h6c0-1.1.4-1.9 1-2.5A6 6 0 0012 3z"/>',
  reload: '<path d="M20 12a8 8 0 11-2.3-5.7M20 4v5h-5"/>', zoomIn: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4M11 8v6M8 11h6"/>',
  zoomOut: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4M8 11h6"/>', link: '<path d="M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1-1"/>',
  upload: '<path d="M12 16V4M7 9l5-5 5 5M5 20h14"/>', expand: '<path d="M8 4H4v4M16 4h4v4M8 20H4v-4M16 20h4v-4"/>',
  pin: '<path d="M5 4h14v11l-5 5H5z"/><path d="M14 20v-5h5"/>',
  thumbUp: '<path d="M7 11v9H4v-9zM7 11l4-8a2 2 0 012 2v4h6a2 2 0 012 2.3l-1.2 6A2 2 0 0117.8 19H7"/>',
  thumbDown: '<path d="M7 13V4H4v9zM7 13l4 8a2 2 0 002-2v-4h6a2 2 0 002-2.3l-1.2-6A2 2 0 0017.8 5H7"/>',
};
P.custom = P.edit; P.briefing = P.report; P.study_guide = P.book; P.blog_post = P.text; P.summary = P.report; P.faq = P.quiz; P.timeline = P.list;
function ic(name, cls = "") {
  return `<i data-i="${name}" class="${cls}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${P[name] || P.file}</svg></i>`;
}
function hydrate(root = document) {
  root.querySelectorAll("i[data-i]:empty").forEach((i) => (i.outerHTML = ic(i.dataset.i, i.className)));
}

// ---------------------------------------------------------------- small helpers
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function el(tag, cls, html) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (html !== undefined) e.innerHTML = html;
  return e;
}
function btn(cls, html, onclick, title) {
  const b = el("button", cls, html);
  b.type = "button";
  if (title) b.title = title;
  if (onclick) b.onclick = (e) => Promise.resolve(onclick(e)).catch((err) => toast(err.message, true));
  return b;
}
async function api(path, opts = {}) {
  const o = { ...opts };
  if (o.json !== undefined) {
    o.method = o.method || "POST";
    o.headers = { "Content-Type": "application/json" };
    o.body = JSON.stringify(o.json);
    delete o.json;
  }
  const r = await fetch(path, o);
  let data = {};
  try { data = await r.json(); } catch (_) { /* not JSON */ }
  if (!r.ok) throw new Error(data.error || `Something went wrong (${r.status}).`);
  return data;
}
let toastTimer;
function toast(msg, err = false) {
  const t = $("toast");
  t.textContent = msg;
  t.className = err ? "err" : "";
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.hidden = true), err ? 6500 : 2800);
}
function ago(ts) {
  const s = Date.now() / 1000 - ts;
  if (s < 60) return "Just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return new Date(ts * 1000).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}
const dark = () => document.documentElement.dataset.theme !== "light";  // follows Neural's theme
const lsGet = (k, d) => { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (_) { return d; } };
const lsSet = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (_) { /* storage off */ } };

// Markdown, escaped first so nothing from a model or a source can inject HTML.
function inline(s) {
  return s
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
    .replace(/\[(\d+)\]/g, '<button class="cite" data-n="$1" type="button">$1</button>');
}
// Code gets a box with Copy and Save buttons, same as the main chat (splitCode is in code.js).
const CODE_EXT = { python: "py", py: "py", javascript: "js", js: "js", html: "html", css: "css", lua: "lua", luau: "lua", json: "json",
  bash: "sh", sh: "sh", java: "java", c: "c", cpp: "cpp", "c++": "cpp", arduino: "ino", ino: "ino", sql: "sql" };
function codeBox(lang, code) {
  return `<div class="codeBox"><div class="codeHead"><span>${esc(lang || "code")}</span>
    <button type="button" data-code="copy">⧉ Copy</button><button type="button" data-code="save" data-ext="${CODE_EXT[lang.toLowerCase()] || "txt"}">⬇ Save file</button></div>
    <pre><code>${esc(code.replace(/\n$/, ""))}</code></pre></div>`;
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-code]");
  if (b) {
    const code = b.closest(".codeBox").querySelector("code").textContent;
    if (b.dataset.code === "copy") return toast((await copyText(code)) ? "Code copied." : "Couldn't copy. Select it and press Ctrl+C.");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([code], { type: "text/plain" }));
    a.download = "neural-code." + b.dataset.ext;
    a.click();
    return;
  }
  const c = e.target.closest(".md code");
  if (c && !c.closest("pre") && !String(getSelection()) && (await copyText(c.textContent))) toast("Copied.");
});
function md(src) {
  return splitCode(src).map((p) => ("code" in p ? codeBox(p.lang, p.code) : mdText(p.text))).join("");
}
function mdText(src) {
  const lines = esc(src || "").split("\n");
  let out = "", list = null, para = [], code = null, table = null;
  const flushPara = () => { if (para.length) { out += `<p>${inline(para.join("<br>"))}</p>`; para = []; } };
  const flushList = () => { if (list) { out += `</${list}>`; list = null; } };
  const flushTable = () => {
    if (!table) return;
    const rows = table.filter((r) => !/^\s*\|?\s*:?-{2,}/.test(r)).map((r) => r.replace(/^\s*\||\|\s*$/g, "").split("|"));
    out += "<table>" + rows.map((r, i) => `<tr>${r.map((c) => `<${i ? "td" : "th"}>${inline(c.trim())}</${i ? "td" : "th"}>`).join("")}</tr>`).join("") + "</table>";
    table = null;
  };
  for (const raw of lines) {
    const line = raw.replace(/\s+$/, "");
    if (code !== null) {
      if (/^```/.test(line)) { out += `<pre><code>${code}</code></pre>`; code = null; } else code += line + "\n";
      continue;
    }
    if (/^```/.test(line)) { flushPara(); flushList(); flushTable(); code = ""; continue; }
    if (/^\s*\|.*\|\s*$/.test(line)) { flushPara(); flushList(); (table = table || []).push(line); continue; }
    flushTable();
    let m;
    if ((m = line.match(/^(#{1,4})\s+(.*)/))) {
      flushPara(); flushList();
      const n = Math.min(m[1].length + 1, 4);
      out += `<h${n}>${inline(m[2])}</h${n}>`;
    } else if ((m = line.match(/^\s*[-*•]\s+(.*)/))) {
      flushPara();
      if (list !== "ul") { flushList(); out += "<ul>"; list = "ul"; }
      out += `<li>${inline(m[1])}</li>`;
    } else if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) {
      flushPara();
      if (list !== "ol") { flushList(); out += "<ol>"; list = "ol"; }
      out += `<li>${inline(m[1])}</li>`;
    } else if ((m = line.match(/^&gt;\s?(.*)/))) {
      flushPara(); flushList();
      out += `<blockquote>${inline(m[1])}</blockquote>`;
    } else if (!line.trim()) {
      flushPara(); flushList();
    } else {
      flushList();
      para.push(line);
    }
  }
  if (code !== null) out += `<pre><code>${code}</code></pre>`;
  flushTable(); flushPara(); flushList();
  return out;
}

// ---------------------------------------------------------------- dialog + menu
function dialog({ title, html = "", ok = "OK", wide = false, onOpen = null, noButtons = false }) {
  return new Promise((resolve) => {
    $("dlgTitle").textContent = title;
    $("dlgBody").innerHTML = html;
    hydrate($("dlgBody"));
    $("dlgOk").textContent = ok;
    $("dlgBtns").hidden = noButtons;
    $("dlgBox").classList.toggle("wide", wide);
    $("dialog").hidden = false;
    const done = (val) => {
      $("dialog").hidden = true;
      $("dlgOk").onclick = $("dlgCancel").onclick = $("dlgX").onclick = $("dialog").onclick = null;
      document.removeEventListener("keydown", key);
      resolve(val);
    };
    const key = (e) => {
      if (e.key === "Escape") done(null);
      if (e.key === "Enter" && e.target.tagName === "INPUT" && !noButtons) { e.preventDefault(); done($("dlgBody")); }
    };
    document.addEventListener("keydown", key);
    $("dlgOk").onclick = () => done($("dlgBody"));
    $("dlgCancel").onclick = $("dlgX").onclick = () => done(null);
    $("dialog").onclick = (e) => { if (e.target === $("dialog")) done(null); };
    if (onOpen) onOpen($("dlgBody"), done);
    const first = $("dlgBody").querySelector("input:not([type=checkbox]), textarea");
    if (first) setTimeout(() => first.focus(), 40);
  });
}
function wireChoices(root) {
  // .segRow and .choiceGrid: one choice per group, stored on data-value of the group
  root.querySelectorAll(".segRow, .choiceGrid").forEach((g) => {
    g.querySelectorAll("button").forEach((b) => (b.onclick = () => {
      g.querySelectorAll("button").forEach((x) => x.classList.remove("on"));
      b.classList.add("on");
      g.dataset.value = b.dataset.v;
    }));
    const on = g.querySelector("button.on") || g.querySelector("button");
    if (on) { on.classList.add("on"); g.dataset.value = on.dataset.v; }
  });
}
const seg = (name, opts, current) =>
  `<div class="segRow" data-name="${name}">${opts.map(([v, l]) => `<button type="button" data-v="${v}" class="${v === current ? "on" : ""}">${l}</button>`).join("")}</div>`;
const choices = (name, opts, current, style = "") =>
  `<div class="choiceGrid" data-name="${name}" style="${style}">${opts.map(([v, l, d]) => `<button type="button" class="choice ${v === current ? "on" : ""}" data-v="${v}"><b>${l}</b>${d ? `<span>${d}</span>` : ""}</button>`).join("")}</div>`;
function readChoices(root) {
  const out = {};
  root.querySelectorAll("[data-name]").forEach((g) => (out[g.dataset.name] = g.dataset.value));
  return out;
}
function menu(anchor, items) {
  const m = $("menu");
  m.innerHTML = "";
  for (const [icon, label, fn, cls] of items) m.appendChild(btn(cls || "", `${ic(icon)}${esc(label)}`, () => { closeMenu(); return fn(); }));
  m.hidden = false;
  const r = anchor.getBoundingClientRect();
  const w = m.offsetWidth, h = m.offsetHeight;
  m.style.left = Math.max(8, Math.min(r.right - w, innerWidth - w - 8)) + "px";
  m.style.top = (r.bottom + h + 8 > innerHeight ? Math.max(8, r.top - h - 4) : r.bottom + 4) + "px";
  setTimeout(() => document.addEventListener("click", closeMenu, { once: true }), 0);
}
function closeMenu() { $("menu").hidden = true; }

// ---------------------------------------------------------------- status
// the banner under the top bar: ✕ hides it, and it stays hidden until the message changes
function showTip(html) {
  const tip = $("tip");
  if (!html || lsGet("nbTipHidden", []).includes(html)) { tip.hidden = true; return; }
  tip.innerHTML = `<span class="tipText">${html}</span>`;
  const x = btn("tipClose", "✕", () => { lsSet("nbTipHidden", [...lsGet("nbTipHidden", []).slice(-9), html]); tip.hidden = true; }, "Hide this");
  tip.appendChild(x);
  tip.hidden = false;
}
async function loadStatus() {
  try { S.status = await api("/api/nb/status"); } catch (_) { S.status = null; }
  const pill = $("modelPill"), tip = $("tip");
  if (!S.status || !S.status.ollama) {
    pill.textContent = "AI offline";
    pill.className = "pill warn";
    showTip("Notebooks needs a smart model. Easiest: in Neural, open <b>Settings → Smart model</b> and click <b>Download &amp; use</b> on Smart (no admin needed), then reload this page. Or install <b>Ollama</b> from ollama.com and run <code>ollama pull qwen3:8b</code> once.");
    return;
  }
  pill.textContent = S.status.model + (S.status.embed_model ? " · smart search" : "");
  pill.className = "pill" + (S.status.model_installed ? "" : " warn");
  if (S.status.local) {  // running on Neural's own Smart model, no Ollama
    showTip(S.status.strong ? "" : "Running on Neural's small model. For much better answers and Studio results, get a <b>Genius</b> model in Settings → Smart model.");
    return;
  }
  const tips = [];
  if (!S.status.model_installed) tips.push(`The model <b>${esc(S.status.model)}</b> isn't installed. Run <code>ollama pull ${esc(S.status.model)}</code>.`);
  else if (!/qwen|llama3\.1|gemma3:12|nemo|14b/i.test(S.status.model))
    tips.push(`For much better results run <code>ollama pull ${esc(S.status.suggested_model)}</code> once (free, about 5 GB). Neural switches to it automatically.`);
  if (!S.status.embed_model) tips.push("Run <code>ollama pull nomic-embed-text</code> (270 MB) so Notebooks finds passages by meaning.");
  showTip(tips.join(" &nbsp;·&nbsp; "));
}

// ---------------------------------------------------------------- home
let allNotebooks = [];
const emojiGrid = (cur) => choices("emoji", EMOJIS.map((e) => [e, e]), cur, "grid-template-columns:repeat(10,1fr)");
async function showHome() {
  // No home page any more: open your newest notebook (or start one), like the chat app.
  const list = (await api("/api/nb")).notebooks;
  if (list.length) return openNotebook(list[0].id);
  return newNotebook();
}
async function showHomeGrid() {
  stopPoll();
  stopAllSpeech();
  S.nb = null;
  history.replaceState(null, "", "/notebooks");
  document.title = "Notebooks - Neural";
  $("home").hidden = false;
  $("nbView").hidden = true;
  ["nbTitle", "exportBtn", "nbMenuBtn"].forEach((id) => ($(id).hidden = true));
  allNotebooks = (await api("/api/nb")).notebooks;
  renderHome();
}
function renderHome() {
  const grid = $("nbGrid");
  const q = $("homeSearch").value.trim().toLowerCase();
  const asList = lsGet("nbHomeView", "grid") === "list";
  grid.className = "grid" + (asList ? " list" : "");
  $("viewGrid").classList.toggle("on", !asList);
  $("viewList").classList.toggle("on", asList);
  grid.innerHTML = "";
  const add = el("div", "card new", `<div class="plusCircle">${ic("plus")}</div><span>Create new notebook</span>`);
  add.onclick = newNotebook;
  grid.appendChild(add);
  const colors = dark() ? CARD_COLORS_DARK : CARD_COLORS;
  allNotebooks.filter((n) => !q || n.name.toLowerCase().includes(q)).forEach((nb) => {
    const c = el("div", "card", `<div class="emoji">${esc(nb.emoji)}</div><h3>${esc(nb.name)}</h3>
      <div class="meta">${ago(nb.updated)} · ${nb.sources} source${nb.sources === 1 ? "" : "s"}</div>`);
    c.style.background = colors[[...nb.id].reduce((a, ch) => a + ch.charCodeAt(0), 0) % colors.length];
    const mb = btn("iconBtn cardMenu", ic("more"), (e) => {
      e.stopPropagation();
      menu(mb, [["edit", "Edit title", () => renameNotebook(nb)], ["trash", "Delete", () => deleteNotebook(nb), "danger"]]);
    }, "More");
    c.appendChild(mb);
    c.onclick = () => openNotebook(nb.id);
    grid.appendChild(c);
  });
  if (!allNotebooks.length) grid.insertAdjacentHTML("beforeend", '<div class="emptyHome">No notebooks yet. Create one to get started.</div>');
}
async function newNotebook() {
  // Like a new chat: opens right away. Click the title at the top to rename it.
  // (Reuses a blank "Untitled notebook" instead of making another empty one.)
  const blank = (await api("/api/nb")).notebooks.find((n) => n.name === "Untitled notebook" && !n.sources);
  if (blank) return openNotebook(blank.id);
  const nb = await api("/api/nb", { json: { name: "Untitled notebook", emoji: "📓" } });
  await openNotebook(nb.id);
}
async function renameNotebook(nb) {
  const body = await dialog({ title: "Edit title", html: `<input id="nn" value="${esc(nb.name)}"><label class="f">Icon</label>${emojiGrid(nb.emoji)}`, ok: "Save", onOpen: wireChoices });
  if (!body) return;
  const updated = await api(`/api/nb/${nb.id}`, { method: "PUT", json: { name: body.querySelector("#nn").value.trim() || nb.name, emoji: readChoices(body).emoji } });
  if (S.nb && S.nb.id === nb.id) { S.nb = updated; setTitle(); renderMessages(); } else showHome();
}
async function deleteNotebook(nb) {
  if (!confirm(`Delete "${nb.name}" with all its sources, notes and chat? This can't be undone.`)) return;
  await api(`/api/nb/${nb.id}`, { method: "DELETE" });
  toast("Notebook deleted.");
  showHome();
}

// ---------------------------------------------------------------- notebook
function setTitle() {
  $("nbTitle").textContent = `${S.nb.emoji} ${S.nb.name}`;
  document.title = `${S.nb.name} - Notebooks`;
}
async function openNotebook(id) {
  let data;
  try { data = await api(`/api/nb/${id}`); } catch (e) { toast(e.message, true); return showHome(); }
  stopAllSpeech();
  Object.assign(S, { nb: data.notebook, sources: data.sources, notes: data.notes, messages: data.messages, settings: data.settings || {},
    view: null, srcView: null, generating: [] });
  history.replaceState(null, "", `/notebooks#${id}`);
  $("home").hidden = true;
  $("nbView").hidden = false;
  ["nbTitle", "exportBtn", "nbMenuBtn"].forEach((x) => ($(x).hidden = false));
  setTitle();
  renderSide();
  closeSourceView();
  closeOutput();
  renderSources();
  renderStudio();
  renderMessages();
  maybePoll();
  $("input").focus();
}
function applyLayout() {
  const v = $("nbView");
  const col = lsGet("nbCollapsed", {});
  v.classList.toggle("srcCollapsed", !!col.sourcesPane);
  v.classList.toggle("studioCollapsed", !!col.studioPane);
  $("sourcesPane").classList.toggle("collapsed", !!col.sourcesPane);
  $("studioPane").classList.toggle("collapsed", !!col.studioPane);
  document.querySelectorAll(".collapse").forEach((b) => {
    const shut = !!col[b.dataset.pane];
    b.title = shut ? (b.dataset.pane === "sourcesPane" ? "Open sources" : "Open Studio") : "Close panel";
  });
  v.classList.toggle("srcOpen", !!S.srcView);
  v.classList.toggle("studioOpen", !!S.view);
}
function togglePane(id, collapsed) {
  const col = lsGet("nbCollapsed", {});
  col[id] = collapsed;
  lsSet("nbCollapsed", col);
  applyLayout();
}
async function refresh(part = "all") {
  if (!S.nb) return;
  const data = await api(`/api/nb/${S.nb.id}`);
  S.sources = data.sources;
  if (part === "all") { S.notes = data.notes; renderStudio(); }
  renderSources();
}
function stopPoll() { clearInterval(S.poll); S.poll = null; }
function maybePoll() {
  const pending = S.sources.some((s) => s.status !== "ready");
  if (pending && !S.poll) {
    S.poll = setInterval(async () => {
      await refresh("sources").catch(() => {});
      if (!S.sources.some((s) => s.status !== "ready")) {
        stopPoll();
        if (!S.messages.length) renderMessages();
        if (S.srcView) openSource(S.srcView.id, S.srcView.chunk, true);
      }
    }, 3000);
  } else if (!pending) stopPoll();
}

// ---------------------------------------------------------------- sources
function srcKind(s) {
  const o = (s.origin || "").toLowerCase();
  if (s.kind === "web") return ["web", "web"];
  if (s.kind === "gdrive") return ["web", "drive"];
  if (s.kind === "note") return ["note", "note"];
  if (s.kind === "text") return ["text", "text"];
  if (o.endsWith(".pdf")) return ["pdf", "file"];
  if (o.endsWith(".epub")) return ["book", "book"];
  return ["doc", "doc"];
}
function renderSources() {
  const list = $("srcList");
  list.innerHTML = "";
  const on = S.sources.filter((s) => s.enabled).length;
  $("srcBadge").textContent = S.sources.length ? `${on} source${on === 1 ? "" : "s"}` : "";
  $("selectAllRow").hidden = !S.sources.length;
  $("selectAll").checked = S.sources.length > 0 && S.sources.every((s) => s.enabled);
  if (!S.sources.length) {
    list.innerHTML = `<div class="emptyState"><div class="big">${ic("doc")}</div><b>Saved sources will appear here</b>
      Click Add to upload PDFs, Word files, EPUBs, text and websites, or drop files anywhere on the page.</div>`;
  }
  for (const s of S.sources) {
    const [cls, icon] = srcKind(s);
    const state = s.status === "ready" ? "" : s.status === "summarizing" ? "Reading..." : "Adding...";
    const row = el("div", "src" + (s.enabled ? "" : " off"),
      `<span class="ico ${cls}">${ic(icon)}</span><span class="name" title="${esc(s.title)}">${esc(s.title)}</span><span class="state">${state}</span>`);
    const mb = btn("iconBtn", ic("more"), (e) => {
      e.stopPropagation();
      menu(mb, [["edit", "Rename source", () => renameSource(s)], ["trash", "Remove source", () => removeSource(s), "danger"]]);
    }, "More");
    const box = el("input");
    box.type = "checkbox";
    box.checked = !!s.enabled;
    box.title = "Use this source";
    box.onclick = async (e) => {
      e.stopPropagation();
      S.sources = (await api(`/api/nb/${S.nb.id}/sources/${s.id}`, { method: "PUT", json: { enabled: box.checked } })).sources;
      renderSources();
    };
    row.append(mb, box);
    row.onclick = () => openSource(s.id);
    list.appendChild(row);
  }
  maybePoll();
}
async function renameSource(s) {
  const b = await dialog({ title: "Rename source", html: `<input id="nn" value="${esc(s.title)}">`, ok: "Save" });
  if (!b) return;
  S.sources = (await api(`/api/nb/${S.nb.id}/sources/${s.id}`, { method: "PUT", json: { title: b.querySelector("#nn").value } })).sources;
  renderSources();
}
async function removeSource(s) {
  if (!confirm(`Remove "${s.title}"?`)) return;
  S.sources = (await api(`/api/nb/${S.nb.id}/sources/${s.id}`, { method: "DELETE" })).sources;
  if (S.srcView && S.srcView.id === s.id) closeSourceView();
  renderSources();
}
async function uploadFiles(files) {
  if (!S.nb || !files.length) return;
  const fd = new FormData();
  for (const f of files) fd.append("file", f);
  toast(`Uploading ${files.length} file${files.length > 1 ? "s" : ""}...`);
  try {
    S.sources = (await api(`/api/nb/${S.nb.id}/sources`, { method: "POST", body: fd })).sources;
    renderSources();
    if (!S.messages.length) renderMessages();
    toast("Added. Neural is reading it now.");
  } catch (e) { toast(e.message, true); }
}
async function addSourceDialog() {
  const fileIn = el("input");
  fileIn.type = "file";
  fileIn.multiple = true;
  fileIn.accept = ".pdf,.docx,.epub,.txt,.md,.markdown,.csv,.tsv,.json,.html,.htm,.rtf,.tex,.xml,.yml,.yaml,.log,.png,.jpg,.jpeg,.heic,.webp,.gif";
  const r = await dialog({
    title: "Add sources", wide: true, noButtons: true,
    html: `<p class="muted" style="margin:0">Sources let Neural base its answers on what matters to you: course notes, research, reports, manuals, articles and more.</p>
      <div class="drop" id="dropZone"><div class="upIco">${ic("upload")}</div><b>Upload sources</b>
        <span>Drag and drop or <button type="button" class="textBtn" id="chooseFile" style="padding:2px 6px">choose files</button> to upload</span>
        <small>Supported: PDF, Word (.docx), EPUB, text, Markdown, CSV, HTML, and photos of notes or worksheets. No limit on how many.</small></div>
      <div class="addRow">
        <button type="button" class="addCard" data-a="drive">${ic("drive")}<b>Google Drive</b><span class="muted">Docs, Sheets, Slides, PDFs</span></button>
        <button type="button" class="addCard" data-a="web">${ic("link")}<b>Website</b><span class="muted">Paste a link</span></button>
        <button type="button" class="addCard" data-a="text">${ic("text")}<b>Copied text</b><span class="muted">Paste notes or an article</span></button>
        <button type="button" class="addCard" data-a="discover">${ic("spark")}<b>Discover</b><span class="muted">Search the web for sources</span></button>
      </div>`,
    onOpen: (body, done) => {
      const dz = body.querySelector("#dropZone");
      body.querySelector("#chooseFile").onclick = () => fileIn.click();
      fileIn.onchange = () => { done("files"); uploadFiles([...fileIn.files]); };
      dz.ondragover = (e) => { e.preventDefault(); dz.classList.add("over"); };
      dz.ondragleave = () => dz.classList.remove("over");
      dz.ondrop = (e) => { e.preventDefault(); e.stopPropagation(); done("files"); uploadFiles([...e.dataTransfer.files]); };
      body.querySelectorAll(".addCard").forEach((b) => (b.onclick = () => done(b.dataset.a)));
    },
  });
  if (r === "drive") driveDialog();
  else if (r === "web") addLink();
  else if (r === "text") addText();
  else if (r === "discover") discoverDialog();
}
async function addLink() {
  const body = await dialog({ title: "Website", html: `<label class="f">Paste a link</label><input id="url" placeholder="https://...">
    <span class="muted" style="font-size:13px">Neural reads the page's text once and keeps a copy in this notebook. Paywalled pages may not work.</span>`, ok: "Insert" });
  if (!body) return;
  const url = body.querySelector("#url").value.trim();
  if (!url) return;
  toast("Reading the page...");
  try {
    S.sources = (await api(`/api/nb/${S.nb.id}/sources`, { json: { kind: "url", url } })).sources;
    renderSources();
    if (!S.messages.length) renderMessages();
    toast("Added.");
  } catch (e) { toast(e.message, true); }
}
// ---- Google Drive: a share link, or files from the Google Drive folder on this computer
async function addDriveLink(url) {
  toast("Getting it from Google Drive...");
  try {
    S.sources = (await api(`/api/nb/${S.nb.id}/sources`, { json: { kind: "gdrive", url } })).sources;
    renderSources();
    if (!S.messages.length) renderMessages();
    toast("Added from Google Drive.");
  } catch (e) { toast(e.message, true); }
}
async function driveDialog() {
  let folder = { roots: [] };
  try { folder = await api("/api/nb-drive"); } catch (_) {}
  const picked = new Set();
  const body = await dialog({
    title: "Google Drive", wide: true, ok: "Add",
    html: `<label class="f">Paste a Google Docs, Sheets, Slides or Drive file link</label>
      <input id="gurl" placeholder="https://docs.google.com/document/d/...">
      <span class="muted" style="font-size:13px">The file needs to be shared as <b>Anyone with the link</b> (Share → General access).</span>
      <div class="driveOr"><span>or pick from your Google Drive folder</span></div>
      <div id="driveBox" class="driveBox"></div>`,
    onOpen: (b) => {
      const box = b.querySelector("#driveBox");
      const draw = async (path) => {
        let data = folder;
        if (path) { try { data = await api(`/api/nb-drive?path=${encodeURIComponent(path)}`); } catch (e) { toast(e.message, true); return; } }
        box.innerHTML = "";
        if (!data.roots.length) {
          box.innerHTML = `<div class="muted" style="padding:10px">Install <b>Google Drive for desktop</b> (free, from Google) to pick private files here without making them public. Then reopen this window.</div>`;
          return;
        }
        if (!data.path) {
          data.roots.forEach((r) => {
            const row = el("button", "driveRow", `${ic("drive")}<span>${esc(r.label)}</span>`);
            row.type = "button";
            row.onclick = () => draw(r.path);
            box.appendChild(row);
          });
          return;
        }
        const up = el("button", "driveRow up", `${ic("back")}<span>${esc(data.path.split(/[\\/]/).pop())}</span>`);
        up.type = "button";
        up.onclick = () => draw(data.parent || null);
        box.appendChild(up);
        if (!data.entries.length) box.appendChild(el("div", "muted", "Nothing Neural can read in this folder."));
        data.entries.forEach((e) => {
          if (e.type === "folder") {
            const row = el("button", "driveRow", `${ic("folder")}<span>${esc(e.name)}</span>`);
            row.type = "button";
            row.onclick = () => draw(e.path);
            box.appendChild(row);
          } else {
            const row = el("label", "driveRow file", `<input type="checkbox">${ic(e.type === "google" ? "drive" : "file")}<span>${esc(e.name)}</span>`);
            const cb = row.querySelector("input");
            cb.checked = picked.has(e.path);
            cb.onchange = () => (cb.checked ? picked.add(e.path) : picked.delete(e.path));
            box.appendChild(row);
          }
        });
      };
      draw(null);
    },
  });
  if (!body) return;
  const url = body.querySelector("#gurl").value.trim();
  if (url) await addDriveLink(url);
  if (picked.size) {
    toast(`Reading ${picked.size} file${picked.size === 1 ? "" : "s"} from Google Drive...`);
    try {
      S.sources = (await api(`/api/nb/${S.nb.id}/sources`, { json: { kind: "drivefile", paths: [...picked] } })).sources;
      renderSources();
      if (!S.messages.length) renderMessages();
      toast("Added from Google Drive.");
    } catch (e) { toast(e.message, true); }
  }
}
async function addText() {
  const body = await dialog({ title: "Paste copied text", html: `<input id="ttl" placeholder="Title (optional)"><textarea id="txt" style="min-height:240px" placeholder="Paste text here"></textarea>`, ok: "Insert" });
  if (!body) return;
  const text = body.querySelector("#txt").value.trim();
  if (!text) return;
  try {
    S.sources = (await api(`/api/nb/${S.nb.id}/sources`, { json: { kind: "text", title: body.querySelector("#ttl").value.trim(), text } })).sources;
    renderSources();
    if (!S.messages.length) renderMessages();
    toast("Added.");
  } catch (e) { toast(e.message, true); }
}
async function discoverDialog() {
  let results = [];
  const r = await dialog({
    title: "Discover sources", wide: true, ok: "Import selected",
    html: `<label class="f">What are you interested in?</label>
      <div style="display:flex;gap:8px"><input id="dq" style="flex:1" placeholder="e.g. how coral reefs recover after bleaching">
      <button type="button" class="primaryPill" id="dgo">${ic("search")}Search</button></div>
      <div id="dres" class="results"><span class="muted" style="font-size:13px">Neural searches the web and lists pages. Tick the ones you want, then import.</span></div>`,
    onOpen: (body) => {
      const go = async () => {
        const q = body.querySelector("#dq").value.trim();
        if (!q) return;
        const box = body.querySelector("#dres");
        box.innerHTML = '<div class="spinner"></div>';
        try {
          results = (await api(`/api/nb/${S.nb.id}/discover`, { json: { query: q } })).results;
          box.innerHTML = results.length ? "" : '<span class="muted">Nothing found. Try other words.</span>';
          results.forEach((x, i) => {
            box.appendChild(el("label", "result", `<input type="checkbox" data-i="${i}" ${i < 5 ? "checked" : ""}><div><b>${esc(x.title)}</b>
              <span class="url">${esc(x.url)}</span><small>${esc(x.snippet)}</small></div>`));
          });
        } catch (e) { box.innerHTML = `<span style="color:var(--danger)">${esc(e.message)}</span>`; }
      };
      body.querySelector("#dgo").onclick = go;
      body.querySelector("#dq").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); go(); } }, true);
    },
  });
  if (!r) return;
  const picked = [...r.querySelectorAll("input[type=checkbox]:checked")].map((b) => results[Number(b.dataset.i)]).filter(Boolean);
  if (!picked.length) return;
  toast(`Importing ${picked.length} page${picked.length > 1 ? "s" : ""}...`);
  let ok = 0;
  for (const p of picked) {
    try { S.sources = (await api(`/api/nb/${S.nb.id}/sources`, { json: { kind: "url", url: p.url } })).sources; ok++; renderSources(); }
    catch (_) { /* skip pages that won't load */ }
  }
  if (!S.messages.length) renderMessages();
  toast(ok === picked.length ? `Imported ${ok}.` : `Imported ${ok} of ${picked.length} (some pages couldn't be read).`, ok < picked.length);
}
async function openSource(sid, chunkId = null, quiet = false) {
  let s;
  try { s = await api(`/api/nb/${S.nb.id}/sources/${sid}`); } catch (e) { return toast(e.message, true); }
  S.srcView = { id: sid, chunk: chunkId };
  $("srcMain").hidden = true;
  $("srcBack").hidden = false;
  $("srcHeadTitle").textContent = s.title;
  const v = $("srcView");
  v.hidden = false;
  v.innerHTML = "";
  const where = s.origin && s.kind === "web" ? `<a href="${esc(s.origin)}" target="_blank" rel="noopener noreferrer">${esc(s.origin)}</a>` : esc(s.origin || "");
  const topics = [...new Set([...(s.summary || "").matchAll(/\*\*([^*]{2,40})\*\*/g)].map((m) => m[1].replace(/:$/, "")))].slice(0, 8);
  const guide = el("details", "guide");
  guide.open = !chunkId;
  guide.innerHTML = `<summary>${ic("spark")}Source guide</summary>
    <div class="md">${s.summary ? md(s.summary) : '<span class="muted">Neural is still reading this source...</span>'}</div>
    ${topics.length ? `<div class="topics">${topics.map((t) => `<button type="button" class="chip" data-t="${esc(t)}">${esc(t)}</button>`).join("")}</div>` : ""}
    <div class="srcMeta">${Number(s.chars).toLocaleString()} characters${where ? " · " + where : ""}</div>`;
  guide.querySelectorAll(".chip").forEach((c) => (c.onclick = () => send(`Tell me about ${c.dataset.t}.`)));
  v.appendChild(guide);
  for (const c of s.chunks) {
    const d = el("div", "chunk" + (c.id === chunkId ? " hl" : ""));
    d.textContent = c.text;
    d.id = `chunk-${c.id}`;
    v.appendChild(d);
  }
  if (lsGet("nbCollapsed", {}).sourcesPane) togglePane("sourcesPane", false);
  applyLayout();
  if (chunkId) setTimeout(() => $(`chunk-${chunkId}`)?.scrollIntoView({ block: "center", behavior: quiet ? "auto" : "smooth" }), 80);
}
function closeSourceView() {
  S.srcView = null;
  $("srcMain").hidden = false;
  $("srcView").hidden = true;
  $("srcBack").hidden = true;
  $("srcHeadTitle").textContent = "Sources";
  applyLayout();
}

// ---------------------------------------------------------------- chat
function renderMessages() {
  const box = $("messages");
  box.innerHTML = "";
  $("suggest").innerHTML = "";
  const hero = el("div", "chatHero");
  const n = S.sources.length;
  hero.innerHTML = `<div class="emoji">${esc(S.nb.emoji)}</div><h1>${esc(S.nb.name)}</h1><div class="count">${n} source${n === 1 ? "" : "s"}</div>`;
  if (!n) {
    hero.insertAdjacentHTML("beforeend", `<div class="ov muted">Add a source to get started. Every answer will point back to the exact passage it came from.</div>`);
    const a = el("div", "heroActions");
    a.appendChild(btn("primaryPill", `${ic("upload")}Upload a source`, addSourceDialog));
    hero.appendChild(a);
    box.appendChild(hero);
    return;
  }
  const ov = el("div", "ov md", '<span class="muted">Writing an overview of your sources...</span>');
  hero.appendChild(ov);
  const acts = el("div", "heroActions");
  acts.append(
    btn("chip", `${ic("pin")}Add note`, newNote),
    btn("chip", `${ic("podcast")}Audio Overview`, () => runTool("podcast")),
    btn("chip", `${ic("mindmap")}Mind Map`, () => runTool("mindmap")),
  );
  hero.appendChild(acts);
  box.appendChild(hero);
  loadOverview(ov);
  for (const m of S.messages) box.appendChild(messageEl(m));
  if (!S.messages.length) loadSuggestions();
  box.scrollTop = S.messages.length ? box.scrollHeight : 0;
}
async function loadOverview(target) {
  if (!S.sources.some((s) => s.status === "ready")) { target.innerHTML = '<span class="muted">Reading your sources... you can already ask questions.</span>'; return; }
  try {
    const { overview } = await api(`/api/nb/${S.nb.id}/overview`);
    target.innerHTML = overview ? md(overview) : "";
  } catch (_) { target.innerHTML = ""; }
}
let suggestFor = null;
async function loadSuggestions() {
  if (!S.nb || suggestFor === S.nb.id + S.sources.length) return;
  suggestFor = S.nb.id + S.sources.length;
  try {
    const { questions } = await api(`/api/nb/${S.nb.id}/suggest`);
    if (S.messages.length) return;
    $("suggest").innerHTML = "";
    for (const q of questions) $("suggest").appendChild(btn("chip", esc(q), () => send(q)));
  } catch (_) { /* optional */ }
}
// 🤖 Ultron is the same switch as in the main chat
const ultronOn = () => { try { return localStorage.getItem("neural-ultron") === "on"; } catch (_) { return false; } };
function showUltron() { const b = $("ultronBtn"); b.classList.toggle("on", ultronOn()); b.title = ultronOn() ? "Ultron is on. Click to turn it off." : "Enable Ultron: a thinking model from Ollama on this computer"; }
$("ultronBtn").onclick = async () => {
  const on = !ultronOn();
  if (on) {
    const st = await api("/api/ultron").catch((e) => ({ help: e.message }));
    if (!st.ready) return toast(st.help, true);
    let ok = false;
    try { ok = localStorage.getItem("neural-ultron-ok") === "1"; } catch (_) { /* storage off */ }
    if (!ok && !confirm(`Enable Ultron?\n\nIt uses ${st.model} from Ollama. It thinks before it answers, so it's smarter but slower.\n\nIts safety limits were removed by the people who made it, so it can say things that are wrong, offensive or unsafe. Double-check anything important.`)) return;
    try { localStorage.setItem("neural-ultron-ok", "1"); } catch (_) { /* storage off */ }
  }
  try { localStorage.setItem("neural-ultron", on ? "on" : "off"); } catch (_) { /* storage off */ }
  showUltron();
  toast(on ? "Ultron enabled." : "Ultron is off.");
};
showUltron();
const MODES = { facts: "📚 Facts · from your sources", opinion: "💭 Opinion", talk: "💬 Talking · no facts" };
function messageEl(m) {
  const d = el("div", `msg ${m.role}`);
  if (m.role === "user" && m.content.length <= 110 && !m.content.includes("\n")) d.classList.add("short");
  if (m.role === "user") {
    d.appendChild(el("div", "bubble")).textContent = m.content;
    return d;
  }
  if (m.mode && MODES[m.mode]) d.appendChild(el("div", `modeChip ${m.mode}`, MODES[m.mode]));
  const steps = StepsView.saved(m.steps, m.secs || 0);
  if (steps) d.appendChild(steps);
  const body = el("div", "md", md(m.content));
  d.appendChild(body);
  wireCites(body, m.cites || []);
  const acts = el("div", "msgActs");
  acts.append(
    btn("pillBtn", `${ic("pin")}Save to note`, async () => {
      const i = S.messages.indexOf(m);
      const q = i > 0 ? S.messages[i - 1].content : "Saved answer";
      const n = await api(`/api/nb/${S.nb.id}/notes`, { json: { title: q.slice(0, 80), body: m.content } });
      S.notes.unshift(n); renderStudio(); toast("Saved to notes.");
    }),
    btn("iconBtn", ic("copy"), () => { copyText(m.content); toast("Copied."); }, "Copy"),
    btn("iconBtn", ic("thumbUp"), () => toast("Thanks for the feedback."), "Good response"),
    btn("iconBtn", ic("thumbDown"), () => toast("Thanks. A bigger model or rephrasing usually helps."), "Bad response"),
  );
  d.appendChild(acts);
  return d;
}
function wireCites(container, cites) {
  const map = Object.fromEntries(cites.map((c) => [String(c.n), c]));
  container.querySelectorAll(".cite").forEach((b) => {
    const c = map[b.dataset.n];
    if (!c) { b.replaceWith(document.createTextNode(cites.length ? "" : `[${b.dataset.n}]`)); return; }
    b.title = `${c.title}\n\n${c.text.slice(0, 280)}${c.text.length > 280 ? "..." : ""}`;
    b.onclick = () => openSource(c.source, c.chunk);
  });
}
async function send(text) {
  text = (text ?? $("input").value).trim();
  if (!text || S.busy || !S.nb) return;
  S.busy = true;
  $("sendBtn").disabled = true;
  $("input").value = "";
  autosize();
  $("suggest").innerHTML = "";
  const userMsg = { role: "user", content: text };
  S.messages.push(userMsg);
  $("messages").appendChild(messageEl(userMsg));
  const bubble = el("div", "msg assistant");
  const inner = el("div", "md typing");
  const live = new StepsView(true);  // 💭 click to watch it think
  live.el.hidden = true;
  bubble.append(live.el, inner);
  $("messages").appendChild(bubble);
  const scroll = () => ($("messages").scrollTop = $("messages").scrollHeight);
  scroll();
  let reply = "", cites = [], failed = null, mode = null, steps = null, secs = 0;
  try {
    const pick = lsGet("nbMode", "auto");
    const r = await fetch(`/api/nb/${S.nb.id}/chat`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, mode: pick === "auto" ? null : pick, ultron: ultronOn() }) });
    if (!r.ok) { let e = {}; try { e = await r.json(); } catch (_) {} throw new Error(e.error || "Something went wrong."); }
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const block = buf.slice(0, i);
        buf = buf.slice(i + 2);
        if (!block.startsWith("data:")) continue;
        const ev = JSON.parse(block.slice(5));
        if (ev.cites) cites = ev.cites;
        if (ev.mode) { mode = ev.mode; bubble.dataset.mode = mode; }
        if (ev.t) { reply += ev.t; inner.innerHTML = md(reply); scroll(); }
        if (ev.p) { live.el.hidden = false; live.add(ev.p.title, ev.p.detail); scroll(); }
        if (ev.k) { live.el.hidden = false; live.think(ev.k); if (live.el.open) scroll(); }
        if (ev.steps) { steps = ev.steps; secs = ev.secs; }
        if (ev.error) failed = ev.error;
      }
    }
  } catch (e) { failed = e.message; }
  inner.classList.remove("typing");
  if (failed && !reply) {
    bubble.className = "msg assistant error";
    bubble.textContent = failed;
    S.messages.pop();
  } else {
    const used = new Set([...reply.matchAll(/\[(\d+)\]/g)].map((x) => Number(x[1])));
    if (mode === "talk") reply = reply.replace(/\s*\[\d+\]/g, "");
    const m = { role: "assistant", content: reply.trim(), cites: mode === "talk" ? [] : cites.filter((c) => used.has(c.n)), mode, steps, secs };
    S.messages.push(m);
    bubble.replaceWith(messageEl(m));
    if (failed) toast(failed, true);
  }
  scroll();
  S.busy = false;
  $("sendBtn").disabled = false;
  $("input").focus();
}
function autosize() {
  const t = $("input");
  t.style.height = "auto";
  t.style.height = Math.min(t.scrollHeight, 200) + "px";
}
async function chatSettings() {
  const st = S.settings;
  const body = await dialog({
    title: "Configure chat",
    html: `<p class="muted" style="margin:0">Customize how the chat answers: a learning guide, a sharp analyst, or your own style.</p>
      <label class="f">Conversational goal</label>
      ${choices("chat_style", [["default", "Default", "Best for general research"], ["guide", "Learning guide", "Teaches step by step"],
        ["analyst", "Analyst", "Bottom line first, finds gaps"], ["custom", "Custom", "Your own instructions"]], st.chat_style || "default")}
      <textarea id="custom" placeholder="e.g. Answer like a friendly tutor for a high-school senior, with examples." ${st.chat_style === "custom" ? "" : "hidden"}>${esc(st.chat_custom || "")}</textarea>
      <label class="f">Response length</label>
      ${seg("chat_length", [["default", "Default"], ["longer", "Longer"], ["shorter", "Shorter"]], st.chat_length || "default")}`,
    ok: "Save",
    onOpen: (b) => {
      wireChoices(b);
      b.querySelectorAll('[data-name="chat_style"] button').forEach((x) => x.addEventListener("click", () => (b.querySelector("#custom").hidden = x.dataset.v !== "custom")));
    },
  });
  if (!body) return;
  S.settings = await api(`/api/nb/${S.nb.id}/settings`, { method: "PUT", json: { ...readChoices(body), chat_custom: body.querySelector("#custom").value } });
  toast("Chat settings saved.");
}

// ---------------------------------------------------------------- studio
const STUDIO_TILES = [
  ["podcast", "Audio Overview"], ["video", "Video Overview"], ["mindmap", "Mind Map"], ["report", "Reports"],
  ["flashcards", "Flashcards"], ["quiz", "Quiz"], ["games", "Games"], ["infographic", "Infographic"], ["slides", "Slide Deck"], ["table", "Data Table"],
];
const REPORT_KINDS = ["briefing", "study_guide", "blog_post", "summary", "faq", "timeline", "custom"];
const KIND_TILE = (k) => (REPORT_KINDS.includes(k) ? "report" : k);
const KIND_NAME = { podcast: "Audio Overview", video: "Video Overview", mindmap: "Mind Map", flashcards: "Flashcards", quiz: "Quiz", games: "Games",
  infographic: "Infographic", slides: "Slide Deck", table: "Data Table", note: "Note", briefing: "Briefing doc", study_guide: "Study guide",
  blog_post: "Blog post", summary: "Summary", faq: "FAQ", timeline: "Timeline", custom: "Report" };

function renderStudio() {
  const tiles = $("tiles");
  if (!tiles.children.length) {
    for (const [kind, name] of STUDIO_TILES) {
      const t = el("div", `tile t-${kind}`, `${ic(kind, "ti")}<b>${name}</b>`);
      t.setAttribute("role", "button");
      t.tabIndex = 0;
      t.onclick = () => (kind === "report" ? reportPicker() : runTool(kind));
      t.onkeydown = (e) => { if (e.key === "Enter") t.click(); };
      if (kind !== "report") t.appendChild(btn("edit", ic("edit"), (ev) => { ev.stopPropagation(); return customize(kind); }, `Customize ${name}`));
      tiles.appendChild(t);
    }
  }
  const list = $("outList");
  list.innerHTML = "";
  for (const g of S.generating) {
    list.appendChild(el("div", "out busy", `<span class="oi"><span class="spinner"></span></span>
      <span class="ot"><b>Generating ${esc(KIND_NAME[g.kind] || "")}...</b><span>${g.kind === "podcast" || g.kind === "video" ? "This can take a few minutes. You can keep working." : "This can take a minute."}</span></span>`));
  }
  for (const n of S.notes) {
    const tile = KIND_TILE(n.kind);
    const isNote = n.kind === "note";
    const row = el("div", "out", `<span class="oi ${isNote ? "" : "t-" + tile}" style="${isNote ? "background:var(--soft2)" : ""}">${ic(isNote ? "note" : tile === "report" ? n.kind : tile, "ti")}</span>
      <span class="ot"><b>${esc(n.title)}</b><span>${esc(KIND_NAME[n.kind] || "Note")} · ${ago(n.created)}</span></span>`);
    if (n.kind === "podcast") row.appendChild(btn("iconBtn", ic("play"), (e) => { e.stopPropagation(); playAudio(n); }, "Play"));
    const mb = btn("iconBtn", ic("more"), (e) => { e.stopPropagation(); menu(mb, outputMenu(n)); }, "More");
    row.appendChild(mb);
    row.onclick = () => openOutput(n.id);
    list.appendChild(row);
  }
  if (!S.notes.length && !S.generating.length) {
    list.innerHTML = `<div class="studioEmpty">${ic("spark")}<div>Studio output will be saved here.</div>
      <div>After adding sources, click a tile to make an Audio Overview, study guide, mind map and more.</div></div>`;
  }
}
function outputMenu(n) {
  return [
    ["edit", "Rename", () => renameOutput(n)],
    n.kind === "slides" ? ["download", "Download PowerPoint (.pptx)", () => (window.location = `/api/nb/${S.nb.id}/notes/${n.id}/pptx`)] : null,
    ["slides", "infographic"].includes(n.kind) ? ["print", "Print / save as PDF", () => printOutput(n)] : null,
    n.kind === "table" ? ["download", "Download CSV", () => downloadCSV(JSON.parse(n.body))] : null,
    ["file", "Convert to source", () => noteToSource(n)],
    ["copy", "Copy text", () => { copyText(noteText(n)); toast("Copied."); }],
    ["trash", "Delete", () => deleteOutput(n), "danger"],
  ].filter(Boolean);
}
function noteText(n) {
  if (!(n.kind in VIEWS)) return n.body;
  const d = JSON.parse(n.body);
  if (n.kind === "podcast") return d.lines.map((l) => `${(d.hosts || {})[l.speaker] || l.speaker}: ${l.text}`).join("\n\n");
  if (n.kind === "video") return d.scenes.map((s) => `${s.heading}\n${s.narration}`).join("\n\n");
  if (n.kind === "slides") return d.slides.map((s, i) => `${i + 1}. ${s.title}\n${[...s.bullets, ...s.left, ...s.right].map((b) => "- " + b).join("\n")}`).join("\n\n");
  if (n.kind === "flashcards" || n.kind === "games") return d.cards.map((c) => `${c.front} - ${c.back}`).join("\n");
  if (n.kind === "quiz") return d.questions.map((q, i) => `${i + 1}. ${q.q}\n${q.options.map((o, j) => `${j === q.answer ? "*" : "-"} ${o}`).join("\n")}`).join("\n\n");
  if (n.kind === "table") return [d.columns, ...d.rows].map((r) => r.join("\t")).join("\n");
  if (n.kind === "mindmap") { const out = []; const w = (nd, k) => { out.push("  ".repeat(k) + "- " + nd.title); (nd.children || []).forEach((c) => w(c, k + 1)); }; w(d, 0); return out.join("\n"); }
  return JSON.stringify(d, null, 2);
}
async function renameOutput(n) {
  const b = await dialog({ title: "Rename", html: `<input id="nn" value="${esc(n.title)}">`, ok: "Save" });
  if (!b) return;
  await saveNote(n, { title: b.querySelector("#nn").value.trim() || n.title });
  if (S.view && S.view.id === n.id) $("studioHeadTitle").textContent = n.title;
}
async function deleteOutput(n) {
  if (!confirm(`Delete "${n.title}"?`)) return;
  await api(`/api/nb/${S.nb.id}/notes/${n.id}`, { method: "DELETE" });
  S.notes = S.notes.filter((x) => x.id !== n.id);
  if (S.view && S.view.id === n.id) closeOutput();
  if (Player.note && Player.note.id === n.id) Player.close();
  renderStudio();
}
async function noteToSource(n) {
  S.sources = (await api(`/api/nb/${S.nb.id}/sources`, { json: { kind: "note", note_id: n.id } })).sources;
  renderSources();
  toast("Converted to a source.");
}
async function saveNote(n, patch) {
  Object.assign(n, await api(`/api/nb/${S.nb.id}/notes/${n.id}`, { method: "PUT", json: patch }));
  renderStudio();
  return n;
}
async function newNote() {
  const n = await api(`/api/nb/${S.nb.id}/notes`, { json: { title: "New note", body: "" } });
  S.notes.unshift(n);
  renderStudio();
  openOutput(n.id, { edit: true });
}

// Customize dialogs (the pencil on each tile)
const CUSTOM = {
  podcast: () => ({
    title: "Customize Audio Overview",
    html: `<label class="f">Format</label>
      ${choices("format", [["deep_dive", "Deep Dive", "A lively conversation unpacking and connecting topics"], ["brief", "Brief", "A bite-sized overview of the core ideas"],
        ["critique", "Critique", "An expert review with constructive feedback"], ["debate", "Debate", "A thoughtful debate between two views"]], "deep_dive")}
      <label class="f">Length</label>${seg("length", [["short", "Shorter"], ["default", "Default"], ["long", "Longer"]], "default")}
      <label class="f">Host names</label><div style="display:flex;gap:8px"><input id="host_a" value="Alex" style="flex:1"><input id="host_b" value="Sam" style="flex:1"></div>
      <label class="f">What should the AI hosts focus on in this episode?</label>
      <textarea id="focus" placeholder="Things to try&#10;• Focus on just one source&#10;• Explain it for a 10th grader&#10;• Spend more time on the surprising parts"></textarea>`,
  }),
  video: () => ({
    title: "Customize Video Overview",
    html: `<label class="f">Format</label>
      ${choices("style", [["explainer", "Explainer", "A structured, comprehensive video"], ["brief", "Brief", "A bite-sized video of the core ideas"]], "explainer")}
      <label class="f">Visual style</label>
      ${choices("theme", [["classic", "Classic"], ["whiteboard", "Whiteboard"], ["paper", "Paper craft"], ["retro", "Retro"], ["anime", "Anime"], ["neon", "Neon"]], "classic")}
      <label class="f">What should the video focus on?</label><textarea id="focus" placeholder="e.g. Explain the main process step by step, for a beginner"></textarea>`,
  }),
  mindmap: () => ({ title: "Customize Mind Map", html: `<label class="f">Focus (optional)</label><textarea id="focus" placeholder="e.g. Only the parts about causes and effects"></textarea>` }),
  flashcards: () => ({
    title: "Customize Flashcards",
    html: `<label class="f">Number of cards</label>${seg("count", [["fewer", "Fewer"], ["default", "Standard"], ["more", "More"]], "default")}
      <label class="f">Level of difficulty</label>${seg("difficulty", [["easy", "Easy"], ["medium", "Medium"], ["hard", "Hard"]], "medium")}
      <label class="f">What should the topic be?</label><textarea id="focus" placeholder="e.g. Only chapter 3 vocabulary"></textarea>`,
  }),
  quiz: () => ({
    title: "Customize Quiz",
    html: `<label class="f">Number of questions</label>${seg("count", [["fewer", "Fewer"], ["default", "Standard"], ["more", "More"]], "default")}
      <label class="f">Level of difficulty</label>${seg("difficulty", [["easy", "Easy"], ["medium", "Medium"], ["hard", "Hard"]], "medium")}
      <label class="f">What should the topic be?</label><textarea id="focus" placeholder="e.g. Focus on dates and key people"></textarea>`,
  }),
  infographic: () => ({
    title: "Customize Infographic",
    html: `<label class="f">Orientation</label>${seg("orientation", [["portrait", "Portrait"], ["landscape", "Landscape"], ["square", "Square"]], "portrait")}
      <label class="f">Visual style</label>
      ${choices("style", (S.status?.infographic_styles || ["auto"]).map((s) => [s, s === "auto" ? "Auto-select" : s[0].toUpperCase() + s.slice(1)]), "auto")}
      <label class="f">Describe the infographic you want (optional)</label><textarea id="focus" placeholder="e.g. Highlight the key numbers and the 4-step process"></textarea>`,
  }),
  slides: () => ({
    title: "Customize Slide Deck",
    html: `<label class="f">Format</label>
      ${choices("style", [["detailed", "Detailed deck", "Full text, great to read on its own"], ["presenter", "Presenter slides", "Clean slides with talking points in notes"]], "detailed")}
      <label class="f">Theme</label>${seg("theme", [["light", "Light"], ["dark", "Dark"], ["bold", "Bold"], ["minimal", "Minimal"]], "light")}
      <label class="f">Describe the deck you want (optional)</label><textarea id="focus" placeholder="e.g. A 10-minute class presentation for beginners"></textarea>`,
  }),
  table: () => ({ title: "Customize Data Table", html: `<label class="f">Describe the table you want</label><textarea id="prompt" placeholder="e.g. Compare every product mentioned: price, size, pros, cons"></textarea>` }),
};
async function customize(kind) {
  const c = CUSTOM[kind]();
  const body = await dialog({ title: c.title, html: c.html, ok: "Generate", wide: true, onOpen: wireChoices });
  if (!body) return;
  const options = readChoices(body);
  ["host_a", "host_b", "prompt"].forEach((k) => { const i = body.querySelector("#" + k); if (i) options[k] = i.value.trim(); });
  const f = body.querySelector("#focus");
  runTool(kind, options, f ? f.value.trim() : "");
}
async function reportPicker() {
  const b = await dialog({
    title: "Create report", wide: true, noButtons: true,
    html: `<label class="f">Format</label>
      ${choices("type", [["custom", "Create your own", "Write any report you describe"], ["briefing", "Briefing doc", "Key insights, bottom line first"],
        ["study_guide", "Study guide", "Short quiz, essay questions and key terms"], ["blog_post", "Blog post", "An engaging, readable article"],
        ["summary", "Summary", "Overview and key points"], ["faq", "FAQ", "Questions and answers"], ["timeline", "Timeline", "Events in order, and who's who"]], "")}
      <div id="customBox" hidden><label class="f">Describe the report you want</label>
      <textarea id="rp" placeholder="e.g. A one-page memo for my manager comparing the three options, with a recommendation"></textarea>
      <div style="display:flex;justify-content:flex-end;margin-top:8px"><button type="button" class="primaryPill" id="rgo">Generate</button></div></div>`,
    onOpen: (body, done) => {
      body.querySelectorAll(".choice").forEach((c) => (c.onclick = () => {
        if (c.dataset.v === "custom") { c.classList.add("on"); body.querySelector("#customBox").hidden = false; body.querySelector("#rp").focus(); return; }
        done({ type: c.dataset.v });
      }));
      body.querySelector("#rgo").onclick = () => done({ type: "custom", prompt: body.querySelector("#rp").value.trim() });
    },
  });
  if (!b) return;
  if (b.type === "custom" && !b.prompt) return toast("Describe the report you want first.", true);
  runTool("report", b);
}
async function runTool(kind, options = {}, focus = "") {
  if (!S.sources.some((s) => s.enabled)) return toast("Add a source (and tick it) first.", true);
  const gen = { kind: kind === "report" ? options.type || "briefing" : kind };
  S.generating.unshift(gen);
  if (S.view) closeOutput();
  if (lsGet("nbCollapsed", {}).studioPane) togglePane("studioPane", false);
  renderStudio();
  const nbId = S.nb.id;
  try {
    const { note } = await api(`/api/nb/${nbId}/tools/${kind}`, { json: { focus, options } });
    if (!S.nb || S.nb.id !== nbId) return;
    S.notes.unshift(note);
    toast(`${KIND_NAME[note.kind] || "Output"} is ready.`);
    if (!S.view) openOutput(note.id);
  } catch (e) { toast(e.message, true); }
  S.generating = S.generating.filter((g) => g !== gen);
  renderStudio();
}

// ---------------------------------------------------------------- output viewer (inside the Studio panel)
function closeOutput() {
  if (S.view && S.view.cleanup) S.view.cleanup();
  S.view = null;
  $("studioMain").hidden = false;
  $("studioView").hidden = true;
  $("studioView").className = "panelBody";
  $("studioBack").hidden = true;
  $("studioActions").innerHTML = "";
  $("studioHeadTitle").textContent = "Studio";
  $("studioFoot").hidden = false;
  applyLayout();
}
function openOutput(id, opts = {}) {
  const n = S.notes.find((x) => x.id === id);
  if (!n) return;
  if (S.view && S.view.cleanup) S.view.cleanup();
  S.view = { id, cleanup: null };
  if (lsGet("nbCollapsed", {}).studioPane) togglePane("studioPane", false);
  $("studioMain").hidden = true;
  $("studioFoot").hidden = true;
  const v = $("studioView");
  v.hidden = false;
  v.className = "panelBody";
  v.innerHTML = "";
  $("studioBack").hidden = false;
  $("studioHeadTitle").textContent = n.title;
  const acts = $("studioActions");
  acts.innerHTML = "";
  const mb = btn("iconBtn", ic("more"), () => menu(mb, outputMenu(n)), "More");
  acts.appendChild(mb);
  let data = null;
  try { data = n.kind in VIEWS ? JSON.parse(n.body) : null; } catch (_) { data = null; }
  if (data && VIEWS[n.kind]) VIEWS[n.kind](v, n, data, acts);
  else textView(v, n, acts, opts.edit || (n.kind === "note" && !n.body));
  applyLayout();
}
function textView(v, n, acts, editing) {
  const show = (edit) => {
    v.innerHTML = "";
    if (edit) {
      const title = el("input", "noteTitle");
      title.value = n.title;
      const t = el("textarea", "noteEdit");
      t.value = n.body;
      t.placeholder = "Write your note (Markdown works)...";
      v.append(title, t);
      setTimeout(() => (n.title === "New note" ? title.select() : t.focus()), 40);
      let timer;
      const save = () => { clearTimeout(timer); timer = setTimeout(async () => { await saveNote(n, { title: title.value.trim() || "Note", body: t.value }); $("studioHeadTitle").textContent = n.title; }, 500); };
      title.oninput = t.oninput = save;
    } else {
      const d = el("div", "md", n.body ? md(n.body) : '<span class="muted">Empty note.</span>');
      wireCites(d, []);
      v.appendChild(d);
    }
  };
  let on = editing;
  acts.prepend(btn("iconBtn", ic("edit"), () => { on = !on; show(on); }, "Edit"),
    btn("iconBtn", ic("copy"), () => { copyText(n.body); toast("Copied."); }, "Copy"));
  show(editing);
}

const VIEWS = {};

// ---------------------------------------------------------------- 🎮 study games
VIEWS.games = (v, n, data) => {
  const cards = data.cards;
  const best = (g) => lsGet(`nbBest-${n.id}-${g}`, null);
  const shuffle = (a) => { a = a.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  const menu = () => {
    v.innerHTML = "";
    const wrap = el("div", "gameMenu");
    wrap.innerHTML = `<h3>Pick a game</h3><p class="muted">${cards.length} terms from your sources</p>`;
    const games = [
      ["match", "🧩 Match-up", "Pair each term with its answer. Fastest time wins.", best("match") ? `Best: ${best("match")}s` : ""],
      ["speed", "⚡ Speed round", "60 seconds. Answer as many as you can. Streaks count.", best("speed") !== null ? `Best: ${best("speed")} points` : ""],
    ];
    for (const [id, name, about, rec] of games) {
      const b = el("button", "gameCard", `<b>${name}</b><span>${about}</span>${rec ? `<small>🏆 ${rec}</small>` : ""}`);
      b.type = "button";
      b.onclick = () => (id === "match" ? match() : speed());
      wrap.appendChild(b);
    }
    v.appendChild(wrap);
  };
  const finish = (title, line, key, value, better) => {
    const prev = best(key);
    const record = prev === null || better(value, prev);
    if (record) lsSet(`nbBest-${n.id}-${key}`, value);
    v.innerHTML = "";
    const box = el("div", "gameEnd", `<div class="big">${record ? "🏆" : "🎉"}</div><h3>${title}</h3><p>${line}</p>
      ${record ? '<p class="rec">New best!</p>' : `<p class="muted">Best: ${prev}</p>`}`);
    box.append(btn("primaryPill", "Play again", () => (key === "match" ? match() : speed())), btn("textBtn", "Other games", menu));
    v.appendChild(box);
  };
  // 🧩 Match-up: 6 pairs per board, click a term then its answer
  const match = () => {
    const pick = shuffle(cards).slice(0, Math.min(6, cards.length));
    const tiles = shuffle(pick.flatMap((c, i) => [{ t: c.front, id: i }, { t: c.back, id: i }]));
    const start = Date.now();
    let first = null, left = pick.length, misses = 0;
    v.innerHTML = "";
    const head = el("div", "gameHead", `<b>🧩 Match-up</b><span id="gTime">0s</span>`);
    const grid = el("div", "matchGrid");
    const timer = setInterval(() => { const t = v.querySelector("#gTime"); if (!t) return clearInterval(timer); t.textContent = Math.round((Date.now() - start) / 1000) + "s"; }, 500);
    tiles.forEach((tile) => {
      const b = el("button", "matchTile", esc(tile.t));
      b.type = "button";
      b.onclick = () => {
        if (b.classList.contains("gone") || b === first) return;
        if (!first) { first = b; b.classList.add("sel"); b.dataset.id = tile.id; return; }
        if (+first.dataset.id === tile.id) {
          [first, b].forEach((x) => { x.classList.remove("sel"); x.classList.add("good"); setTimeout(() => x.classList.add("gone"), 350); });
          first = null;
          if (--left === 0) {
            clearInterval(timer);
            const secs = Math.round((Date.now() - start) / 1000) + misses * 2;
            setTimeout(() => finish("Board cleared!", `${secs}s (${misses} miss${misses === 1 ? "" : "es"}, +2s each)`, "match", secs, (a, b2) => a < b2), 500);
          }
        } else {
          misses++;
          [first, b].forEach((x) => { x.classList.add("bad"); setTimeout(() => x.classList.remove("bad", "sel"), 450); });
          first = null;
        }
      };
      grid.appendChild(b);
    });
    v.append(head, grid, btn("textBtn", "Quit", () => { clearInterval(timer); menu(); }));
  };
  // ⚡ Speed round: 60 seconds of quick multiple choice
  const speed = () => {
    let score = 0, streak = 0, best2 = 0, timeLeft = 60, q = null;
    v.innerHTML = "";
    const head = el("div", "gameHead", `<b>⚡ Speed round</b><span id="gScore">0 pts</span><span id="gClock" class="clock">60</span>`);
    const bar = el("div", "speedBar", "<div></div>");
    const ask = el("div", "speedQ");
    const opts = el("div", "speedOpts");
    const streakEl = el("div", "streak");
    v.append(head, bar, ask, opts, streakEl);
    const next = () => {
      q = cards[Math.floor(Math.random() * cards.length)];
      const wrong = shuffle(cards.filter((c) => c !== q)).slice(0, 3).map((c) => c.back);
      ask.textContent = q.front;
      opts.innerHTML = "";
      shuffle([q.back, ...wrong]).forEach((o) => {
        const b = el("button", "speedOpt", esc(o));
        b.type = "button";
        b.onclick = () => {
          if (o === q.back) { streak++; best2 = Math.max(best2, streak); score += 1 + Math.floor(streak / 3); b.classList.add("good"); }
          else { streak = 0; b.classList.add("bad"); opts.querySelectorAll("button").forEach((x) => { if (x.textContent === q.back) x.classList.add("good"); }); }
          v.querySelector("#gScore").textContent = `${score} pts`;
          streakEl.textContent = streak >= 3 ? `🔥 ${streak} in a row! (+${Math.floor(streak / 3)} bonus)` : "";
          opts.querySelectorAll("button").forEach((x) => (x.disabled = true));
          setTimeout(next, o === q.back ? 250 : 800);
        };
        opts.appendChild(b);
      });
    };
    const clock = setInterval(() => {
      const c = v.querySelector("#gClock");
      if (!c) return clearInterval(clock);
      timeLeft--;
      c.textContent = timeLeft;
      bar.firstChild.style.width = (timeLeft / 60) * 100 + "%";
      if (timeLeft <= 10) c.classList.add("low");
      if (timeLeft <= 0) { clearInterval(clock); finish("Time's up!", `${score} points · best streak ${best2}`, "speed", score, (a, b2) => a > b2); }
    }, 1000);
    next();
  };
  menu();
};
function saveProgress(key, val) {
  S.settings.progress = { ...(S.settings.progress || {}), [key]: val };
  api(`/api/nb/${S.nb.id}/settings`, { method: "PUT", json: { progress: { [key]: val } } }).catch(() => {});
}

// ---- flashcards (Got it / Missed it, results, rerun missed, explain, delete card, progress saved)
VIEWS.flashcards = (v, n, data, acts) => {
  const p = (S.settings.progress || {})[n.id] || {};
  const fresh = () => data.cards.map((_, i) => i);
  let deck = Array.isArray(p.deck) && p.deck.every((i) => i < data.cards.length) ? p.deck : fresh();
  let pos = Math.min(p.pos || 0, deck.length);
  let got = new Set(p.got || []), missed = new Set(p.missed || []);
  const persist = () => saveProgress(n.id, { deck, pos, got: [...got], missed: [...missed] });
  const restart = () => { deck = fresh(); pos = 0; got = new Set(); missed = new Set(); persist(); draw(); };
  acts.prepend(btn("iconBtn", ic("shuffle"), () => { deck = [...deck].sort(() => Math.random() - 0.5); pos = 0; persist(); draw(); }, "Shuffle"),
    btn("iconBtn", ic("reload"), restart, "Start over"));
  const draw = () => {
    v.innerHTML = "";
    const wrap = el("div", "fcWrap");
    const total = deck.length || 1;
    const g = deck.filter((i) => got.has(i)).length, m = deck.filter((i) => missed.has(i)).length;
    wrap.innerHTML = `<div class="fcProg"><span>${Math.min(pos + 1, deck.length)} / ${deck.length}</span><div class="bar"><span class="g" style="width:${(g / total) * 100}%"></span>
      <span class="m" style="width:${(m / total) * 100}%"></span></div><span>${g} got it · ${m} missed</span></div>`;
    if (pos >= deck.length) {
      const r = el("div", "resultsBox", `<div class="score">${g} / ${deck.length}</div><p class="muted">${m ? `You missed ${m}. Go through just those again to lock them in.` : "Perfect round!"}</p>`);
      const row = el("div", "fcBtns");
      if (m) row.appendChild(btn("primaryPill", "Review missed cards", () => { deck = deck.filter((i) => missed.has(i)); missed = new Set(); pos = 0; persist(); draw(); }));
      row.appendChild(btn("outlinePill", "Start over", restart));
      r.appendChild(row);
      wrap.appendChild(r);
      v.appendChild(wrap);
      return;
    }
    const idx = deck[pos], c = data.cards[idx];
    const fc = el("div", "fc", `<div class="fcInner"><div class="fcFace fcFront"><div></div><small>Click (or Space) to see the answer</small></div>
      <div class="fcFace fcBack"><div></div><small>Click to flip back</small></div></div>`);
    fc.querySelector(".fcFront div").textContent = c.front;
    fc.querySelector(".fcBack div").textContent = c.back;
    fc.onclick = () => fc.classList.toggle("flip");
    const mark = (ok) => { (ok ? got : missed).add(idx); (ok ? missed : got).delete(idx); pos++; persist(); draw(); };
    const row = el("div", "fcBtns");
    row.append(btn("outlinePill missBtn", `${ic("close")}Missed it`, () => mark(false)), btn("outlinePill gotBtn", `${ic("check")}Got it`, () => mark(true)));
    const row2 = el("div", "fcBtns");
    row2.append(
      btn("textBtn", "&larr; Previous", () => { if (pos > 0) { pos--; persist(); draw(); } }),
      btn("textBtn", `${ic("spark")}Explain`, () => send(`Explain this flashcard in more detail, with citations. Front: "${c.front}" Back: "${c.back}"`)),
      btn("textBtn", `${ic("trash")}Delete card`, async () => {
        if (!confirm("Delete this card?")) return;
        data.cards.splice(idx, 1);
        const shift = (i) => (i > idx ? i - 1 : i);
        deck = deck.filter((i) => i !== idx).map(shift);
        got = new Set([...got].filter((i) => i !== idx).map(shift));
        missed = new Set([...missed].filter((i) => i !== idx).map(shift));
        await saveNote(n, { body: JSON.stringify(data) });
        persist(); draw();
      }),
    );
    wrap.append(fc, row, row2);
    v.appendChild(wrap);
  };
  const keys = (e) => {
    if (/INPUT|TEXTAREA/.test(e.target.tagName) || !$("dialog").hidden) return;
    const fc = v.querySelector(".fc");
    if (!fc) return;
    if (e.key === " ") { e.preventDefault(); fc.classList.toggle("flip"); }
    if (e.key === "ArrowRight") v.querySelector(".gotBtn").click();
    if (e.key === "ArrowLeft") v.querySelector(".missBtn").click();
  };
  document.addEventListener("keydown", keys);
  S.view.cleanup = () => document.removeEventListener("keydown", keys);
  draw();
};

// ---- quiz (one question at a time, hint, explanation, explain in chat, results, progress saved, delete question)
VIEWS.quiz = (v, n, data, acts) => {
  const p = (S.settings.progress || {})[n.id] || {};
  let pos = p.pos || 0, answers = p.answers || {};
  const persist = () => saveProgress(n.id, { pos, answers });
  const retake = () => { pos = 0; answers = {}; persist(); draw(); };
  acts.prepend(btn("iconBtn", ic("reload"), retake, "Retake quiz"));
  const draw = () => {
    v.innerHTML = "";
    const qs = data.questions;
    const right = Object.entries(answers).filter(([i, a]) => qs[i] && qs[i].answer === a).length;
    if (pos >= qs.length) {
      const r = el("div", "resultsBox", `<div class="score">${right} / ${qs.length}</div><p class="muted">${right === qs.length ? "Perfect score!" : "Here's what to review:"}</p>`);
      r.appendChild(btn("primaryPill", "Retake quiz", retake));
      v.appendChild(r);
      qs.forEach((q, i) => {
        if (answers[i] === q.answer) return;
        v.appendChild(el("div", "why", `<b>${i + 1}. ${esc(q.q)}</b><br>Answer: ${esc(q.options[q.answer])}${q.why ? `<br><span class="muted">${esc(q.why)}</span>` : ""}`));
      });
      return;
    }
    const q = qs[pos], chosen = answers[pos];
    v.appendChild(el("div", "qProg", `Question ${pos + 1} of ${qs.length}<span class="grow"></span>${right} correct so far`));
    v.appendChild(el("p", "qText")).textContent = q.q;
    q.options.forEach((o, i) => {
      const b = btn("opt", `<span class="letter">${"ABCDEF"[i]}</span><span></span>`, () => {
        if (chosen !== undefined) return;
        answers[pos] = i; persist(); draw();
      });
      b.lastChild.textContent = o;
      if (chosen !== undefined) b.classList.add(i === q.answer ? "right" : i === chosen ? "wrong" : "x");
      v.appendChild(b);
    });
    if (chosen !== undefined) v.appendChild(el("div", "why", `<b>${chosen === q.answer ? "Right!" : "Not quite."}</b> ${esc(q.why || "")}`));
    const nav = el("div", "qNav");
    if (chosen === undefined && q.hint) nav.appendChild(btn("textBtn", `${ic("hint")}Hint`, (e) => { e.currentTarget.replaceWith(el("span", "muted", esc(q.hint))); }));
    if (chosen !== undefined) nav.appendChild(btn("textBtn", `${ic("spark")}Explain`, () => send(`Explain this quiz question and why the answer is "${q.options[q.answer]}", with citations: ${q.q}`)));
    nav.appendChild(btn("textBtn", `${ic("trash")}Delete`, async () => {
      if (!confirm("Delete this question?")) return;
      qs.splice(pos, 1);
      const shifted = {};
      Object.entries(answers).forEach(([i, a]) => { i = Number(i); if (i < pos) shifted[i] = a; else if (i > pos) shifted[i - 1] = a; });
      answers = shifted;
      await saveNote(n, { body: JSON.stringify(data) });
      persist(); draw();
    }));
    nav.appendChild(el("span", "grow"));
    if (pos > 0) nav.appendChild(btn("outlinePill", "Previous", () => { pos--; persist(); draw(); }));
    nav.appendChild(btn("primaryPill", pos === qs.length - 1 ? "See results" : "Next", () => { pos++; persist(); draw(); }));
    v.appendChild(nav);
  };
  draw();
};

// ---- mind map (visual tree; click a topic to ask about it; expand/collapse; rename, add, delete; zoom and pan)
VIEWS.mindmap = (v, n, root, acts) => {
  v.classList.add("fill");
  const wrap = el("div", "mmWrap");
  const stage = el("div", "mmStage");
  wrap.appendChild(stage);
  v.appendChild(wrap);
  wrap.insertAdjacentHTML("beforeend", '<div class="mmTip">Click a topic for options · double-click to rename · drag to move · scroll to zoom</div>');
  let scale = 1, tx = 30, ty = 30, timer;
  const apply = () => (stage.style.transform = `translate(${tx}px,${ty}px) scale(${scale})`);
  const strip = (nd) => ({ title: nd.title, children: (nd.children || []).map(strip) });
  const save = () => { clearTimeout(timer); timer = setTimeout(() => saveNote(n, { body: JSON.stringify(strip(root)) }), 500); };
  const opened = lsGet("mmOpen:" + n.id, null);
  const init = (nd, depth, path) => { nd._path = path; nd._open = opened ? opened.includes(path) : depth < 1; (nd.children || []).forEach((c, i) => init(c, depth + 1, path + "." + i)); };
  init(root, 0, "0");
  const saveOpen = () => { const o = []; const w = (nd) => { if (nd._open) o.push(nd._path); (nd.children || []).forEach(w); }; w(root); lsSet("mmOpen:" + n.id, o); };
  const W = 260, H = 50;
  let rows = 0;
  const layout = () => {
    stage.innerHTML = "";
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    stage.appendChild(svg);
    rows = 0;
    let maxX = 0;
    const place = (nd, depth, parent) => {
      const kids = nd._open ? nd.children || [] : [];
      let y;
      if (!kids.length) { y = rows * H; rows++; } else { const ys = kids.map((k) => place(k, depth + 1, nd)); y = (ys[0] + ys[ys.length - 1]) / 2; }
      Object.assign(nd, { _x: depth * W, _y: y, _parent: parent, _depth: depth });
      maxX = Math.max(maxX, nd._x);
      return y;
    };
    place(root, 0, null);
    const draw = (nd) => {
      const node = el("div", `mmNode${nd._depth === 0 ? " root" : nd._depth === 1 ? " d1" : ""}`);
      node.style.left = nd._x + "px";
      node.style.top = nd._y + "px";
      const lbl = el("span", "lbl");
      lbl.textContent = nd.title;
      lbl.title = nd.title;
      let ct;
      lbl.onclick = (e) => { e.stopPropagation(); if (lbl.isContentEditable) return; clearTimeout(ct); ct = setTimeout(() => showMenu(nd, node), 230); };
      lbl.ondblclick = (e) => { e.stopPropagation(); clearTimeout(ct); rename(nd, lbl); };
      node.appendChild(lbl);
      const kids = nd.children || [];
      if (kids.length) node.appendChild(btn("tog", nd._open ? "&lsaquo;" : String(kids.length), (e) => { e.stopPropagation(); nd._open = !nd._open; saveOpen(); layout(); }, nd._open ? "Collapse" : "Expand"));
      stage.appendChild(node);
      nd._el = node;
      if (nd._open) kids.forEach(draw);
    };
    draw(root);
    const paths = [];
    const curve = (nd) => {
      if (!nd._open) return;
      for (const k of nd.children || []) {
        const x1 = nd._x + nd._el.offsetWidth, y1 = nd._y + 18, x2 = k._x, y2 = k._y + 18, mx = (x1 + x2) / 2;
        paths.push(`<path d="M${x1} ${y1} C${mx} ${y1} ${mx} ${y2} ${x2} ${y2}" stroke="var(--faint)" stroke-opacity=".55" stroke-width="1.6" fill="none"/>`);
        curve(k);
      }
    };
    curve(root);
    svg.innerHTML = paths.join("");
    svg.setAttribute("width", maxX + W + 300);
    svg.setAttribute("height", rows * H + 60);
  };
  const rename = (nd, lbl) => {
    stage.querySelectorAll(".mmMenu").forEach((m) => m.remove());
    lbl.contentEditable = "true";
    lbl.focus();
    document.getSelection().selectAllChildren(lbl);
    lbl.onblur = () => { lbl.contentEditable = "false"; nd.title = lbl.textContent.trim() || nd.title; save(); layout(); };
    lbl.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); lbl.blur(); } if (e.key === "Escape") { lbl.textContent = nd.title; lbl.blur(); } };
  };
  const showMenu = (nd, node) => {
    stage.querySelectorAll(".mmMenu").forEach((m) => m.remove());
    const m = el("div", "mmMenu");
    m.style.left = nd._x + "px";
    m.style.top = nd._y - 34 + "px";
    m.append(
      btn("", "Ask about this", () => { m.remove(); send(`Tell me about "${nd.title}"${nd._parent ? ` (part of "${nd._parent.title}")` : ""}, based on my sources.`); }),
      btn("", "Rename", () => rename(nd, node.querySelector(".lbl"))),
      btn("", "+ Sub-topic", () => { (nd.children = nd.children || []).push({ title: "New topic", children: [], _path: nd._path + "." + nd.children.length }); nd._open = true; saveOpen(); save(); layout(); }),
    );
    if (nd._parent) m.appendChild(btn("", "Delete", () => { nd._parent.children.splice(nd._parent.children.indexOf(nd), 1); save(); layout(); }));
    stage.appendChild(m);
  };
  const zoom = (f, cx = wrap.clientWidth / 2, cy = wrap.clientHeight / 2) => {
    const ns = Math.min(2.5, Math.max(0.3, scale * f));
    tx = cx - ((cx - tx) * ns) / scale; ty = cy - ((cy - ty) * ns) / scale; scale = ns; apply();
  };
  const fit = () => {
    let w = 0;
    stage.querySelectorAll(".mmNode").forEach((x) => (w = Math.max(w, x.offsetLeft + x.offsetWidth)));
    const h = rows * H;
    scale = Math.min(1.2, Math.max(0.35, Math.min((wrap.clientWidth - 60) / (w || 600), (wrap.clientHeight - 60) / (h || 400))));
    tx = 30; ty = Math.max(20, (wrap.clientHeight - h * scale) / 2); apply();
  };
  const all = (open) => { const w = (nd) => { nd._open = open; (nd.children || []).forEach(w); }; w(root); root._open = true; saveOpen(); layout(); fit(); };
  const tools = el("div", "mmTools");
  tools.append(btn("iconBtn", ic("zoomIn"), () => zoom(1.2), "Zoom in"), btn("iconBtn", ic("zoomOut"), () => zoom(1 / 1.2), "Zoom out"), btn("iconBtn", ic("expand"), fit, "Fit"));
  wrap.appendChild(tools);
  acts.prepend(btn("pillBtn", "Expand all", () => all(true)), btn("pillBtn", "Collapse all", () => all(false)));
  let drag = null;
  wrap.onpointerdown = (e) => {
    if (e.target.closest(".mmNode, .mmTools, .mmMenu")) return;
    stage.querySelectorAll(".mmMenu").forEach((m) => m.remove());
    drag = { x: e.clientX - tx, y: e.clientY - ty };
    wrap.classList.add("dragging");
    wrap.setPointerCapture(e.pointerId);
  };
  wrap.onpointermove = (e) => { if (drag) { tx = e.clientX - drag.x; ty = e.clientY - drag.y; apply(); } };
  wrap.onpointerup = () => { drag = null; wrap.classList.remove("dragging"); };
  wrap.onwheel = (e) => { e.preventDefault(); const r = wrap.getBoundingClientRect(); zoom(e.deltaY < 0 ? 1.1 : 1 / 1.1, e.clientX - r.left, e.clientY - r.top); };
  layout();
  requestAnimationFrame(fit);
};

// ---- audio overview (transcript view; plays in the docked player so you can keep working)
VIEWS.podcast = (v, n, data, acts) => {
  const hosts = data.hosts || { A: "Alex", B: "Sam" };
  const fmt = { deep_dive: "Deep Dive", brief: "Brief", critique: "Critique", debate: "Debate" }[data.format] || "Deep Dive";
  const mins = Math.max(1, Math.round(data.lines.reduce((a, l) => a + l.text.split(/\s+/).length, 0) / 150));
  const hero = el("div", "audioHero", `<button type="button" class="playBig">${ic("play")}</button>
    <div style="flex:1;min-width:0"><b>${esc(data.title || n.title)}</b><div class="muted" style="font-size:13px">${fmt} · ${esc(hosts.A)} &amp; ${esc(hosts.B)} · about ${mins} min</div></div>
    <div class="wave">${"<span></span>".repeat(14)}</div>`);
  hero.querySelector(".playBig").onclick = () => (Player.note && Player.note.id === n.id ? Player.toggle() : playAudio(n));
  v.appendChild(hero);
  const tr = el("div", "transcript");
  data.lines.forEach((l, i) => {
    const d = el("div", `line ${l.speaker}${l.caller ? " caller" : ""}`, `<b>${esc(l.caller ? "You asked" : hosts[l.speaker] || l.speaker)}</b><div></div>`);
    d.lastChild.textContent = l.text;
    d.onclick = () => playAudio(n, i);
    tr.appendChild(d);
  });
  v.appendChild(tr);
  acts.prepend(btn("pillBtn", `${ic("join")}Join`, () => { if (!Player.note || Player.note.id !== n.id) playAudio(n); Player.join(); }, "Interactive mode: ask the hosts a question"));
  const sync = () => {
    if (!S.view || S.view.id !== n.id) return;
    tr.querySelectorAll(".now").forEach((x) => x.classList.remove("now"));
    const playingThis = Player.note && Player.note.id === n.id;
    if (playingThis && tr.children[Player.i]) { tr.children[Player.i].classList.add("now"); tr.children[Player.i].scrollIntoView({ block: "nearest", behavior: "smooth" }); }
    hero.querySelector(".wave").classList.toggle("on", playingThis && Player.playing);
    hero.querySelector(".playBig").innerHTML = ic(playingThis && Player.playing ? "pause" : "play");
  };
  Player.onLine = sync;
  sync();
  S.view.cleanup = () => { if (Player.onLine === sync) Player.onLine = null; };
};

// ---- video overview (narrated scenes; uses your computer's voices)
function sceneHTML(s, i) {
  const v = s.visual || {};
  let vis = "";
  if (v.kind === "stat" && v.value) vis = `<div class="big">${esc(v.value)}</div>${v.label ? `<div class="cap">${esc(v.label)}</div>` : ""}`;
  else if (v.kind === "quote" && v.value) vis = `<div class="quote">"${esc(v.value)}"</div>${v.label ? `<div class="cap">${esc(v.label)}</div>` : ""}`;
  else if (v.kind === "steps" && v.items?.length) vis = `<div class="steps">${v.items.map((x, k) => `<span>${k + 1}. ${esc(x)}</span>`).join("")}</div>`;
  else if (v.kind === "compare" && v.items?.length >= 2) {
    const h = Math.ceil(v.items.length / 2);
    vis = `<div class="cols"><div>${v.items.slice(0, h).map(esc).join("<br>")}</div><div>${v.items.slice(h).map(esc).join("<br>")}</div></div>`;
  } else if (v.value) vis = `<span class="kw">${esc(v.value)}</span>`;
  const first = i === 0;
  return `<div class="scene${first ? " titleScene" : ""}"><h2>${esc(s.heading)}</h2>${vis}${!first && s.bullets.length ? `<ul>${s.bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>` : ""}
    ${first && s.bullets.length ? `<div class="cap">${esc(s.bullets[0])}</div>` : ""}</div>`;
}
VIEWS.video = (v, n, data, acts) => {
  const stage = el("div", `stage th-${data.theme || "classic"}`);
  const ctl = el("div", "vControls");
  v.append(stage, ctl);
  let i = 0, playing = false, captions = lsGet("nbCaptions", true), token = 0;
  const dots = el("div", "vDots");
  const playB = btn("playBig", ic("play"), () => (playing ? pause() : play()), "Play / pause");
  ctl.append(playB, btn("iconBtn", ic("prev"), () => go(i - 1, playing), "Previous scene"), btn("iconBtn", ic("next"), () => go(i + 1, playing), "Next scene"), dots,
    btn("iconBtn", ic("cc"), () => { captions = !captions; lsSet("nbCaptions", captions); show(); }, "Captions"),
    voiceSelect("nbVideoVoice", "Narrator voice"),
    btn("iconBtn", ic("full"), () => (document.fullscreenElement ? document.exitFullscreen() : stage.requestFullscreen?.()), "Full screen"));
  const show = () => {
    stage.innerHTML = sceneHTML(data.scenes[i], i) + (captions && playing ? `<div class="caption"></div>` : "");
    dots.innerHTML = data.scenes.map((_, k) => `<span class="${k < i ? "done" : k === i ? "now" : ""}" data-k="${k}"></span>`).join("");
    dots.querySelectorAll("span").forEach((d) => (d.onclick = () => go(Number(d.dataset.k), playing)));
    playB.innerHTML = ic(playing ? "pause" : "play");
  };
  const speakScene = () => {
    const my = ++token;
    const sentences = data.scenes[i].narration.match(/[^.!?]+[.!?]*\s*/g) || [data.scenes[i].narration];
    let k = 0;
    const next = () => {
      if (my !== token || !playing) return;
      if (k >= sentences.length) { if (i < data.scenes.length - 1) { i++; show(); speakScene(); } else { playing = false; i = 0; show(); } return; }
      const cap = stage.querySelector(".caption");
      if (cap) cap.textContent = sentences[k].trim();
      speak(sentences[k], lsGet("nbVideoVoice", ""), Player.rate, next);
      k++;
    };
    next();
  };
  const play = () => { if (!window.speechSynthesis) return toast("This browser has no built-in voices. Try Edge or Chrome.", true); Player.pauseForOther(); playing = true; show(); speakScene(); };
  const pause = () => { playing = false; token++; if (window.speechSynthesis) speechSynthesis.cancel(); show(); };
  const go = (k, keep) => { if (k < 0 || k >= data.scenes.length) return; token++; if (window.speechSynthesis) speechSynthesis.cancel(); i = k; playing = keep; show(); if (keep) speakScene(); };
  show();
  acts.prepend(btn("iconBtn", ic("doc"), () => {
    const old = v.querySelector(".scriptBox");
    if (old) return old.remove();
    v.appendChild(el("div", "md scriptBox notesBox", data.scenes.map((s, k) => `<h4>${k + 1}. ${esc(s.heading)}</h4><p>${esc(s.narration)}</p>`).join("")));
  }, "Show script"));
  S.view.cleanup = () => { token++; if (playing && window.speechSynthesis) speechSynthesis.cancel(); playing = false; };
};

// ---- slide deck (thumbnails, present full screen, speaker notes, revise a slide, PPTX / PDF)
function slideHTML(s, deckTitle) {
  const t = esc(s.title);
  const ul = (xs) => (xs.length ? `<ul>${xs.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>` : "");
  if (s.layout === "title") return `<div class="scene titleScene"><h2>${t}</h2><div class="cap">${esc(s.label || s.bullets[0] || deckTitle || "")}</div></div>`;
  if (s.layout === "section") return `<div class="scene titleScene" style="justify-content:flex-end"><h2>${t}</h2></div>`;
  if (s.layout === "stat") return `<div class="scene"><h2>${t}</h2><div class="big">${esc(s.value)}</div><div class="cap">${esc(s.label)}</div>${ul(s.bullets)}</div>`;
  if (s.layout === "quote") return `<div class="scene"><h2>${t}</h2><div class="quote">"${esc(s.value || s.bullets[0] || "")}"</div><div class="cap">${esc(s.label)}</div></div>`;
  if (s.layout === "two_column") return `<div class="scene"><h2>${t}</h2><div class="cols"><div>${s.left.map((x) => "• " + esc(x)).join("<br>")}</div><div>${s.right.map((x) => "• " + esc(x)).join("<br>")}</div></div></div>`;
  return `<div class="scene"><h2>${t}</h2>${ul(s.bullets)}</div>`;
}
VIEWS.slides = (v, n, data, acts) => {
  let i = 0;
  const theme = data.theme || "light";
  const stage = el("div", `stage th-${theme}`);
  const thumbs = el("div", "thumbs");
  const notes = el("div", "notesBox");
  v.append(stage, thumbs, notes);
  const show = () => {
    stage.innerHTML = slideHTML(data.slides[i], data.title);
    notes.innerHTML = `<b>Speaker notes · slide ${i + 1} of ${data.slides.length}</b>${esc(data.slides[i].notes || "No notes for this slide.")}`;
    thumbs.querySelectorAll(".thumb").forEach((t, k) => t.classList.toggle("on", k === i));
    thumbs.children[i]?.scrollIntoView({ block: "nearest", inline: "nearest" });
  };
  data.slides.forEach((s, k) => {
    const t = el("div", "thumb", `<div class="stage th-${theme}">${slideHTML(s, data.title)}</div><small>${k + 1}. ${esc(s.title)}</small>`);
    t.onclick = () => { i = k; show(); };
    thumbs.appendChild(t);
  });
  const keys = (e) => {
    if (/INPUT|TEXTAREA/.test(e.target.tagName) || !$("dialog").hidden) return;
    if (e.key === "ArrowRight" || e.key === "PageDown" || (e.key === " " && document.fullscreenElement)) { e.preventDefault(); i = Math.min(i + 1, data.slides.length - 1); show(); }
    if (e.key === "ArrowLeft" || e.key === "PageUp") { i = Math.max(i - 1, 0); show(); }
  };
  document.addEventListener("keydown", keys);
  S.view.cleanup = () => document.removeEventListener("keydown", keys);
  stage.onclick = () => { if (document.fullscreenElement) { i = Math.min(i + 1, data.slides.length - 1); show(); } };
  acts.prepend(
    btn("pillBtn", `${ic("full")}Present`, () => stage.requestFullscreen?.()),
    btn("pillBtn", `${ic("edit")}Revise`, async () => {
      const b = await dialog({ title: `Revise slide ${i + 1}`, html: `<p class="muted" style="margin:0">Say what to change: facts, wording, style or layout. A new deck is made with this slide redone, and the original stays.</p>
        <textarea id="fb" placeholder="e.g. Make this a comparison of the two methods, with fewer words"></textarea>`, ok: "Revise" });
      if (!b) return;
      const fb = b.querySelector("#fb").value.trim();
      if (!fb) return;
      toast("Revising the slide...");
      const { note } = await api(`/api/nb/${S.nb.id}/notes/${n.id}/revise`, { json: { index: i, feedback: fb } });
      S.notes.unshift(note);
      renderStudio();
      openOutput(note.id);
      toast("New deck ready.");
    }),
  );
  show();
};

// ---- infographic
VIEWS.infographic = (v, n, d, acts) => {
  v.appendChild(infographicEl(d));
  acts.prepend(btn("pillBtn", `${ic("print")}Save PDF`, () => printOutput(n)));
};
function infographicEl(d) {
  const styles = ["professional", "bento", "instructional", "scientific", "editorial"];
  const style = d.style && d.style !== "auto" ? d.style : styles[[...(d.title || "x")].reduce((a, c) => a + c.charCodeAt(0), 0) % styles.length];
  const g = el("div", `ig ig-${style} ${d.orientation || "portrait"}`);
  g.innerHTML = `<h1>${esc(d.title)}</h1>${d.subtitle ? `<div class="sub">${esc(d.subtitle)}</div>` : ""}
    ${d.stats.length ? `<div class="stats">${d.stats.map((s) => `<div class="stat"><b>${esc(s.value)}</b><span>${esc(s.label)}</span></div>`).join("")}</div>` : ""}
    <div class="secs">${d.sections.map((s) => `<div class="sec"><h3>${esc(s.icon)} ${esc(s.heading)}</h3><ul>${s.points.map((p) => `<li>${esc(p)}</li>`).join("")}</ul></div>`).join("")}</div>
    ${d.steps.length ? `<div class="igSteps">${d.steps.map((s) => `<span>${esc(s)}</span>`).join("")}</div>` : ""}
    ${d.takeaway ? `<div class="take">${esc(d.takeaway)}</div>` : ""}`;
  return g;
}

// ---- data table
VIEWS.table = (v, n, d) => {
  let sortCol = -1, asc = true;
  const bar = el("div", "tblBar");
  const filter = el("input");
  filter.placeholder = "Filter rows...";
  bar.append(filter, btn("pillBtn", `${ic("download")}CSV`, () => downloadCSV(d)), btn("pillBtn", `${ic("copy")}Copy`, () => {
    copyText([d.columns, ...d.rows].map((r) => r.join("\t")).join("\n"));
    toast("Copied. Paste it into Excel or Sheets.");
  }));
  const wrap = el("div", "tblWrap");
  v.append(bar, wrap);
  const draw = () => {
    const f = filter.value.trim().toLowerCase();
    let rows = d.rows.filter((r) => !f || r.join(" ").toLowerCase().includes(f));
    if (sortCol >= 0) {
      rows = [...rows].sort((a, b) => {
        const x = a[sortCol], y = b[sortCol];
        const nx = parseFloat(String(x).replace(/[^\d.-]/g, "")), ny = parseFloat(String(y).replace(/[^\d.-]/g, ""));
        const c = !isNaN(nx) && !isNaN(ny) ? nx - ny : String(x).localeCompare(String(y));
        return asc ? c : -c;
      });
    }
    wrap.innerHTML = `<table class="dt"><thead><tr>${d.columns.map((c, i) => `<th data-i="${i}">${esc(c)}${i === sortCol ? (asc ? " ▲" : " ▼") : ""}</th>`).join("")}</tr></thead>
      <tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
    wrap.querySelectorAll("th").forEach((th) => (th.onclick = () => { const i = Number(th.dataset.i); asc = sortCol === i ? !asc : true; sortCol = i; draw(); }));
  };
  filter.oninput = draw;
  draw();
};
function downloadCSV(d) {
  const q = (c) => `"${String(c).replace(/"/g, '""')}"`;
  const a = el("a");
  a.href = URL.createObjectURL(new Blob(["﻿" + [d.columns, ...d.rows].map((r) => r.map(q).join(",")).join("\r\n")], { type: "text/csv" }));
  a.download = (d.title || "table").replace(/[^\w\- ]/g, "").slice(0, 60) + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
function printOutput(n) {
  const d = JSON.parse(n.body);
  let area = $("printArea");
  if (!area) { area = el("div"); area.id = "printArea"; document.body.appendChild(area); }
  area.innerHTML = "";
  if (n.kind === "slides") d.slides.forEach((s) => area.appendChild(el("div", `stage th-${d.theme || "light"}`, slideHTML(s, d.title))));
  else area.appendChild(infographicEl(d));
  setTimeout(() => window.print(), 100);
}

// ---------------------------------------------------------------- speech (your computer's own voices, free)
let voicesCache = [];
function voices() {
  if (!window.speechSynthesis) return [];
  const all = speechSynthesis.getVoices();
  const en = all.filter((x) => /^en/i.test(x.lang));
  const natural = (x) => (/(natural|online|neural|premium|enhanced)/i.test(x.name) ? 1 : 0);
  voicesCache = (en.length ? en : all).slice().sort((a, b) => natural(b) - natural(a));
  return voicesCache;
}
function voiceSelect(key, label = "Voice") {
  const sel = el("select", "speedSel");
  sel.title = label;
  const fill = () => {
    const vs = voices();
    sel.innerHTML = vs.map((x) => `<option value="${esc(x.name)}">${esc(x.name.replace(/^Microsoft |^Google /, "").replace(/ Online \(Natural\)/, " (natural)"))}</option>`).join("") || "<option>No voices</option>";
    const saved = lsGet(key, "");
    if (saved && vs.some((x) => x.name === saved)) sel.value = saved;
    else if (vs[0]) lsSet(key, vs[0].name);
  };
  fill();
  if (window.speechSynthesis) speechSynthesis.addEventListener("voiceschanged", fill);
  sel.onchange = () => lsSet(key, sel.value);
  return sel;
}
function speak(text, voiceName, rate, onend, pitch = 1) {
  if (!window.speechSynthesis) { setTimeout(onend, 50); return; }
  const u = new SpeechSynthesisUtterance(text);
  const voice = (voicesCache.length ? voicesCache : voices()).find((x) => x.name === voiceName);
  if (voice) u.voice = voice;
  u.rate = rate || 1;
  u.pitch = pitch;
  u.onend = onend;
  u.onerror = (e) => { if (e.error !== "interrupted" && e.error !== "canceled") onend(); };
  speechSynthesis.speak(u);
}
function stopAllSpeech() {
  Player.close();
  if (S.view && S.view.cleanup) S.view.cleanup();
  if (window.speechSynthesis) speechSynthesis.cancel();
}

// The docked Audio Overview player: keeps playing while you browse other outputs.
const Player = {
  note: null, data: null, i: 0, playing: false, token: 0, rate: lsGet("nbRate", 1.05), onLine: null, joining: false,
  open(n, start = 0) { this.note = n; this.data = JSON.parse(n.body); this.i = start; this.play(); },
  render() {
    const p = $("player");
    if (!this.note) { p.hidden = true; if (this.onLine) this.onLine(); return; }
    const d = this.data, hosts = d.hosts || { A: "Alex", B: "Sam" };
    p.hidden = false;
    p.innerHTML = "";
    const row = el("div", "pRow");
    row.append(btn("playBig", ic(this.playing ? "pause" : "play"), () => this.toggle(), "Play / pause"),
      el("div", "grow", `<div class="pTitle">${esc(d.title || this.note.title)}</div><div class="pSub">${esc(hosts.A)} &amp; ${esc(hosts.B)} · ${this.i + 1} / ${d.lines.length}</div>`));
    const speed = el("select", "speedSel");
    speed.title = "Speed";
    speed.innerHTML = [0.8, 0.9, 1, 1.05, 1.15, 1.25, 1.5].map((r) => `<option value="${r}" ${r === this.rate ? "selected" : ""}>${r}x</option>`).join("");
    speed.onchange = () => { this.rate = Number(speed.value); lsSet("nbRate", this.rate); };
    row.append(btn("iconBtn", ic("prev"), () => this.seek(this.i - 1), "Back"), btn("iconBtn", ic("next"), () => this.seek(this.i + 1), "Forward"), speed,
      btn("iconBtn", ic("join"), () => this.join(), "Join: ask the hosts a question"),
      btn("iconBtn", ic("tune"), () => this.voiceSettings(), "Host voices"),
      btn("iconBtn", ic("close"), () => this.close(), "Close player"));
    p.appendChild(row);
    const bar = el("div", "pBar", `<span style="width:${(this.i / Math.max(1, d.lines.length - 1)) * 100}%"></span>`);
    bar.onclick = (e) => { const r = bar.getBoundingClientRect(); this.seek(Math.floor(((e.clientX - r.left) / r.width) * d.lines.length)); };
    p.appendChild(bar);
    if (this.joining) {
      const jb = el("div", "joinBox");
      const inp = el("input");
      inp.placeholder = "Ask the hosts a question...";
      const go = () => this.ask(inp.value.trim());
      inp.onkeydown = (e) => { if (e.key === "Enter") go(); if (e.key === "Escape") { this.joining = false; this.render(); } };
      jb.append(inp);
      const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (SR) jb.append(btn("iconBtn", ic("mic"), () => {
        const rec = new SR();
        rec.lang = "en-US";
        rec.onresult = (e) => { inp.value = e.results[0][0].transcript; go(); };
        rec.onerror = () => toast("Couldn't hear you. Type your question instead.", true);
        rec.start();
        toast("Listening...");
      }, "Speak your question"));
      jb.append(btn("primaryPill", "Ask", go));
      p.appendChild(jb);
      setTimeout(() => inp.focus(), 30);
    }
    if (this.onLine) this.onLine();
  },
  pauseForOther() { if (this.playing) this.pause(); },
  play() { if (!this.note) return; this.playing = true; this.render(); this.step(); },
  step() {
    const my = ++this.token;
    const d = this.data;
    if (this.i >= d.lines.length) { this.playing = false; this.i = 0; this.render(); return; }
    const l = d.lines[this.i];
    const va = lsGet("nbVoiceA", ""), vb = lsGet("nbVoiceB", "");
    speak(l.text, l.speaker === "B" ? vb : va, this.rate, () => {
      if (my !== this.token || !this.playing) return;
      this.i++;
      this.render();
      this.step();
    }, l.speaker === "B" && (!vb || va === vb) ? 1.2 : 1);
  },
  pause() { this.playing = false; this.token++; if (window.speechSynthesis) speechSynthesis.cancel(); this.render(); },
  toggle() { this.playing ? this.pause() : this.play(); },
  seek(i) {
    if (!this.data) return;
    this.i = Math.max(0, Math.min(i, this.data.lines.length - 1));
    this.token++;
    if (window.speechSynthesis) speechSynthesis.cancel();
    this.render();
    if (this.playing) this.step();
  },
  close() { this.playing = false; this.token++; this.joining = false; if (window.speechSynthesis) speechSynthesis.cancel(); this.note = null; this.render(); },
  join() { if (!this.note) return; this.pause(); this.joining = true; this.render(); },
  async ask(q) {
    if (!q) return;
    this.joining = false;
    const d = this.data;
    const recent = d.lines.slice(Math.max(0, this.i - 3), this.i + 1).map((l) => `${l.speaker}: ${l.text}`).join(" ");
    toast("The hosts are thinking about your question...");
    this.render();
    try {
      const { lines } = await api(`/api/nb/${S.nb.id}/audio/ask`, { json: { question: q, hosts: d.hosts, recent } });
      d.lines.splice(this.i + 1, 0, { speaker: "A", text: q, caller: true }, ...lines);
      this.note.body = JSON.stringify(d);
      saveNote(this.note, { body: this.note.body }).catch(() => {});
      this.i += 2; // skip reading the question aloud; go straight to the hosts' answer
      if (S.view && S.view.id === this.note.id) openOutput(this.note.id);
      this.play();
    } catch (e) { toast(e.message, true); this.render(); }
  },
  async voiceSettings() {
    const hosts = this.data.hosts || { A: "Alex", B: "Sam" };
    const was = this.playing;
    this.pause();
    await dialog({ title: "Host voices", ok: "Done",
      html: `<p class="muted" style="margin:0">These are the voices installed on your computer. On Windows, voices with "Natural" in the name sound the most human
        (Settings › Time &amp; language › Speech › Add voices). In Edge they're built in.</p>
        <label class="f">${esc(hosts.A)}</label><div id="va"></div><label class="f">${esc(hosts.B)}</label><div id="vb"></div>`,
      onOpen: (b) => {
        const a = voiceSelect("nbVoiceA", hosts.A), bb = voiceSelect("nbVoiceB", hosts.B);
        a.style.width = bb.style.width = "100%";
        b.querySelector("#va").appendChild(a);
        b.querySelector("#vb").appendChild(bb);
      } });
    if (was) this.play();
  },
};
function playAudio(n, start = 0) {
  if (!window.speechSynthesis) return toast("This browser has no built-in voices. Try Edge or Chrome.", true);
  const viewing = S.view && S.notes.find((x) => x.id === S.view.id);
  if (viewing && viewing.kind === "video" && S.view.cleanup) S.view.cleanup();
  if (!lsGet("nbVoiceB", "")) { const vs = voices(); if (vs[0]) lsSet("nbVoiceA", vs[0].name); if (vs[1]) lsSet("nbVoiceB", vs[1].name); }
  if (Player.note && Player.note.id === n.id) { Player.seek(start); if (!Player.playing) Player.play(); return; }
  Player.open(n, start);
}

// ---------------------------------------------------------------- wiring
hydrate();
$("homeBtn").onclick = showHome;
$("createBtn").onclick = newNotebook;
$("homeSearch").oninput = renderHome;
$("viewGrid").onclick = () => { lsSet("nbHomeView", "grid"); renderHome(); };
$("viewList").onclick = () => { lsSet("nbHomeView", "list"); renderHome(); };
$("addSrcBtn").onclick = addSourceDialog;
$("railAdd").onclick = addSourceDialog;
$("discoverBtn").onclick = discoverDialog;
$("srcBack").onclick = closeSourceView;
$("studioBack").onclick = closeOutput;
$("addNoteBtn").onclick = newNote;
$("chatSettingsBtn").onclick = chatSettings;
$("chatMenuBtn").onclick = () => menu($("chatMenuBtn"), [
  ["tune", "Configure chat", chatSettings],
  ["trash", "Delete chat history", async () => {
    if (!S.messages.length || !confirm("Delete this notebook's chat history? Sources and notes stay.")) return;
    await api(`/api/nb/${S.nb.id}/chat`, { method: "DELETE" });
    S.messages = []; suggestFor = null; renderMessages();
  }, "danger"],
]);
// the panel buttons open AND close their panel
document.querySelectorAll(".collapse").forEach((b) => (b.onclick = () => togglePane(b.dataset.pane, !lsGet("nbCollapsed", {})[b.dataset.pane])));
// "All" opens the full list of notebooks, with search
function setSide(open) {
  $("nbApp").classList.toggle("sideShown", open);
  if (open) $("sideSearch").focus(); else if ($("nbSide").contains(document.activeElement)) $("tabAll").focus();
}
$("tabAll").onclick = () => setSide(true);
$("sideX").onclick = () => setSide(false);
$("tabNew").onclick = () => newNotebook();
$("sideList").addEventListener("click", (e) => { if (!e.target.closest(".iconBtn")) setSide(false); });
document.addEventListener("pointerdown", (e) => {
  if ($("nbApp").classList.contains("sideShown") && !$("nbSide").contains(e.target) && !$("menu").contains(e.target) && $("dialog").hidden) setSide(false);
});
document.querySelectorAll("[data-expand]").forEach((b) => (b.onclick = () => togglePane(b.dataset.expand, false)));
$("selectAll").onchange = async (e) => {
  const on = e.target.checked;
  for (const s of S.sources) if (!!s.enabled !== on) await api(`/api/nb/${S.nb.id}/sources/${s.id}`, { method: "PUT", json: { enabled: on } });
  await refresh("sources");
};
$("composer").onsubmit = (e) => { e.preventDefault(); send(); };
$("input").oninput = autosize;
$("input").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } };
$("exportBtn").onclick = () => { if (S.nb) window.location = `/api/nb/${S.nb.id}/export`; };
$("nbMenuBtn").onclick = () => menu($("nbMenuBtn"), [
  ["edit", "Edit title and icon", () => renameNotebook(S.nb)],
  ["download", "Export as Markdown", () => (window.location = `/api/nb/${S.nb.id}/export`)],
  ["trash", "Delete notebook", () => deleteNotebook(S.nb), "danger"],
]);
$("nbTitle").onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); e.target.blur(); } };
$("nbTitle").addEventListener("blur", () => setTimeout(renderSide, 400));
$("nbTitle").onblur = async () => {
  if (!S.nb) return;
  let text = $("nbTitle").textContent.trim();
  if (text.startsWith(S.nb.emoji)) text = text.slice(S.nb.emoji.length).trim();
  if (text && text !== S.nb.name) S.nb = await api(`/api/nb/${S.nb.id}`, { method: "PUT", json: { name: text } });
  setTitle();
};
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || !$("dialog").hidden || document.fullscreenElement) return;
  if (!$("menu").hidden) return closeMenu();
  if ($("nbApp").classList.contains("sideShown")) return setSide(false);
  if (/INPUT|TEXTAREA/.test(e.target.tagName) || e.target.isContentEditable) return;
  if (S.view) closeOutput(); else if (S.srcView) closeSourceView();
});
let dragDepth = 0;
document.addEventListener("dragenter", (e) => { if (S.nb && $("dialog").hidden && e.dataTransfer?.types.includes("Files")) { dragDepth++; document.body.classList.add("dragging"); } });
document.addEventListener("dragleave", () => { dragDepth = Math.max(0, dragDepth - 1); if (!dragDepth) document.body.classList.remove("dragging"); });
document.addEventListener("dragover", (e) => { if (S.nb) e.preventDefault(); });
document.addEventListener("drop", (e) => {
  dragDepth = 0;
  document.body.classList.remove("dragging");
  if (!S.nb || !e.dataTransfer?.files.length || !$("dialog").hidden) return;
  e.preventDefault();
  uploadFiles([...e.dataTransfer.files]);
});
matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", () => { if (!S.nb) renderHome(); });

loadStatus();
const startId = location.hash.slice(1);
if (startId === "new") newNotebook(); else if (startId) openNotebook(startId); else showHome();

// ---------------------------------------------------------------- the tabs on top (one per notebook)
const TAB_COLORS = ["#4CC38A", "#DDD04A", "#6AA5F8", "#F08FB0", "#4FC7CF", "#F39A5B", "#A9CF5E", "#E58A8A"];
// A notebook keeps its color: it gets the least used one the first time it's seen.
function tabColors(list) {
  const known = lsGet("nbColors", {}), out = {};
  for (const n of list) if (known[n.id] !== undefined) out[n.id] = known[n.id];
  for (const n of list) {
    if (out[n.id] !== undefined) continue;
    const used = TAB_COLORS.map((_, i) => Object.values(out).filter((v) => v === i).length);
    out[n.id] = used.indexOf(Math.min(...used));
  }
  lsSet("nbColors", out);
  return (id) => TAB_COLORS[out[id]] || TAB_COLORS[0];
}
const nbMenu = (anchor, nb) => menu(anchor, [["edit", "Rename", () => renameNotebook(nb)], ["trash", "Delete", () => deleteNotebook(nb), "danger"]]);
async function renderSide() {
  let list = [];
  try { list = (await api("/api/nb")).notebooks; } catch (_) { return; }
  list.sort((a, b) => a.created - b.created || (a.id < b.id ? -1 : 1));   // tabs stay where they are
  const color = tabColors(list), here = S.nb && S.nb.id;
  const tabs = $("nbTabs"), at = tabs.scrollLeft;
  tabs.innerHTML = "";
  const chat = el("div", "bTab grad", '<a class="open" href="/">Chat</a>');
  tabs.appendChild(chat);
  let mine = null;
  for (const nb of list) {
    const on = nb.id === here;
    const t = el("div", "bTab" + (on ? " on" : ""));
    t.style.setProperty("--c", color(nb.id));
    const open = btn("open", esc(nb.name), () => { if (!S.nb || S.nb.id !== nb.id) openNotebook(nb.id); });
    open.title = `${nb.name} · ${nb.sources} source${nb.sources === 1 ? "" : "s"}`;
    t.appendChild(open);
    if (on) {
      open.setAttribute("aria-current", "page");
      const more = btn("more", ic("more"), (e) => { e.stopPropagation(); nbMenu(more, nb); }, "Rename or delete");
      t.appendChild(more);
      mine = t;
    }
    tabs.appendChild(t);
  }
  tabs.scrollLeft = at;
  if (mine) {
    document.documentElement.style.setProperty("--tab", color(here));
    const a = mine.getBoundingClientRect(), b = tabs.getBoundingClientRect();
    if (a.left < b.left) tabs.scrollLeft += a.left - b.left - 40;
    else if (a.right > b.right) tabs.scrollLeft += a.right - b.right + 40;
  }
  const q = $("sideSearch").value.trim().toLowerCase();
  const nav = $("sideList");
  nav.innerHTML = "";
  const shown = list.filter((n) => !q || n.name.toLowerCase().includes(q));
  if (!shown.length) nav.appendChild(el("div", "sideEmpty", q ? "No matches." : "No notebooks yet."));
  shown.forEach((nb) => {
    const item = el("div", "sideItem" + (nb.id === here ? " on" : ""), '<span class="dot"></span>');
    item.style.setProperty("--c", color(nb.id));
    const open = btn("nm", esc(nb.name), () => openNotebook(nb.id));
    open.style.textAlign = "left";
    const mb = btn("iconBtn", ic("more"), (e) => { e.stopPropagation(); nbMenu(mb, nb); }, "Rename or delete");
    item.append(open, mb);
    nav.appendChild(item);
  });
}
// The mouse wheel moves through the tabs when there are more than fit.
$("nbTabs").addEventListener("wheel", (e) => {
  if (!e.deltaX && $("nbTabs").scrollWidth > $("nbTabs").clientWidth) { $("nbTabs").scrollLeft += e.deltaY; e.preventDefault(); }
}, { passive: false });
{
  const _rename = renameNotebook;
  renameNotebook = async (nb) => { await _rename(nb); renderSide(); };
}
// 📚 Facts / 💭 Opinion / 💬 Talk switch (Auto picks for each message)
function setMode(m) {
  lsSet("nbMode", m);
  document.querySelectorAll("#modeBar [data-mode]").forEach((b) => b.classList.toggle("on", b.dataset.mode === m));
  $("input").placeholder = { auto: "Ask, chat, or ask for an opinion...", facts: "Ask about your sources...",
    opinion: "Ask for an opinion, essay or argument...", talk: "Just chat (no facts)..." }[m];
}
document.querySelectorAll("#modeBar [data-mode]").forEach((b) => (b.onclick = () => setMode(b.dataset.mode)));
setMode(lsGet("nbMode", "auto"));
$("sideSearch").oninput = () => renderSide();
hydrate($("nbSide"));
renderSide();
