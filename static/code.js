// Shared by the main chat and Notebooks: finding code in answers, copying, and the "steps" view.

// Copy works everywhere, including on your phone (where the newer clipboard needs https).
async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); return true; }
  } catch (_) { /* fall through to the older way */ }
  const t = document.createElement("textarea");
  t.value = text;
  t.style.cssText = "position:fixed;opacity:0;top:0;left:0";
  document.body.append(t);
  t.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (_) { /* not allowed */ }
  t.remove();
  return ok;
}

// ---- Which lines are code? For models that forget to put code in a ``` box.
// A sure sign (needed at least once) and lines that merely look like code.
const CODE_SURE = [
  /^\s*(async )?def \w+\(.*\).*:\s*(#.*)?$/, /^\s*class [A-Z]\w*(\(.*\))?:?\s*\{?$/, /^\s*from [\w.]+ import [\w*]/,
  /^\s*import [\w.]+( as \w+)?;?$/, /^\s*print\(.*\)\s*;?$/, /^\s*(const|let|var) \w+\s*=/, /^\s*(export |async )*function \w*\(/,
  /^\s*console\.\w+\(/, /^\s*local (function )?\w+/, /^\s*#include\s*[<"]/, /^\s*(public|private|protected) [\w<>[\] ]+\(?/,
  /^\s*<(!DOCTYPE|html|head|body|div|script|style|p|span|button|form|input|table|ul|h[1-6]|svg|img|a)\b[^>]*>/i,
  /^\s*for \w+(, ?\w+)* in .+:\s*$/, /^\s*(for|while|if) ?\(.*\)\s*\{\s*$/, /^\s*(SELECT .+ FROM|INSERT INTO|CREATE TABLE)\b/,
  /^\s*void \w+\(.*\)\s*\{?$/, /^\s*(digital|analog)(Write|Read)\(/,
];
const CODE_LIKE = [
  /[;{}]\s*$/, /^\s*[})\]]+[;,)]*\s*$/, /^\s*(if|elif|while|with|for|except)\b.*:\s*$/, /^\s*(else|try|finally):?\s*$/,
  /^\s*(return|break|continue|pass|end|yield|raise)\b[^.!?]*$/, /^\s*[A-Za-z_][\w.[\]"']*\s*[-+*/]?=\s*\S/,
  /^\s*[A-Za-z_][\w.:]*\(.*\)\s*;?$/, /^\s*<\/?[a-z][^>]*>/i, /^\s*(\/\/|#|--|\/\*|\*)\s?\S/, /^\s*@\w+/,
];
const matches = (list, line) => list.some((r) => r.test(line));

function findLooseCode(text) {
  const lines = text.split("\n"), out = [];
  let plain = [];
  for (let i = 0; i < lines.length;) {
    const starts = matches(CODE_SURE, lines[i]) || (matches(CODE_LIKE, lines[i]) && !/^\s*(#{1,6}\s|\*|--)/.test(lines[i]));
    if (!starts) { plain.push(lines[i++]); continue; }
    let j = i, last = i, count = 0, sure = 0;
    for (; j < lines.length; j++) {
      const l = lines[j];
      if (!l.trim()) continue;                       // a gap only counts if code goes on after it
      if (j - last > 3) break;
      const isSure = matches(CODE_SURE, l);
      const inside = /^( {2,}|\t)\S/.test(l) && !/^\s+([-*•]|\d+[.)])\s/.test(l) && count > 0;
      if (!isSure && !matches(CODE_LIKE, l) && !inside) break;
      last = j; count++; sure += isSure;
    }
    if (sure && count >= 2) {
      if (plain.length) { out.push({ text: plain.join("\n") }); plain = []; }
      out.push({ code: lines.slice(i, last + 1).join("\n"), lang: "" });
      i = last + 1;
    } else plain.push(lines[i++]);
  }
  if (plain.length) out.push({ text: plain.join("\n") });
  return out;
}

// Splits an answer into text and code. Handles ``` and ~~~ boxes, boxes inside lists, a missing
// closing ``` (or one that's still being typed), and code with no box at all.
function splitCode(src) {
  const out = [];
  let text = [], open = null, code = [];
  const flush = () => { if (text.length) { out.push(...findLooseCode(text.join("\n"))); text = []; } };
  const lines = String(src || "").replace(/\r\n?/g, "\n")
    .replace(/^([^`\n]*[^`\s][^`\n]*)(```[\w+#.-]*)$/gm, (all, before, fence) =>
      (fence.length > 3 && !/^\s*([-*•]|\d+[.)])\s*$/.test(before) ? `${before}\n${fence}` : all)).split("\n");
  for (const line of lines) {
    if (!open) {
      const one = line.match(/^\s*```([^`]+)```\s*$/);
      if (one) { flush(); out.push({ code: one[1].trim(), lang: "" }); continue; }
      const m = line.match(/^(\s*)(?:(?:[-*•]|\d+[.)])\s+)?(`{3,}|~{3,})\s*([\w+#.-]*)[^`]*$/);
      if (m) { flush(); open = { indent: m[1].length, mark: m[2], lang: m[3] }; code = []; } else text.push(line);
      continue;
    }
    const mark = open.mark[0].repeat(open.mark.length);
    const trimmed = line.trim();
    if (trimmed.startsWith(mark) && !trimmed.replace(new RegExp("\\" + mark[0], "g"), "")) {
      out.push({ code: code.join("\n"), lang: open.lang }); open = null;
    } else if (trimmed.endsWith(mark) && mark[0] === "`") {  // print("hi")```
      code.push(line.slice(open.indent && !line.slice(0, open.indent).trim() ? open.indent : 0).replace(/`{3,}\s*$/, ""));
      out.push({ code: code.join("\n"), lang: open.lang }); open = null;
    } else code.push(open.indent && !line.slice(0, open.indent).trim() ? line.slice(open.indent) : line);
  }
  if (open) out.push({ code: code.join("\n"), lang: open.lang });
  flush();
  return out;
}

// ---- 💭 The steps behind an answer: click to open. Used live and for saved chats.
class StepsView {
  constructor(live = false) {
    this.el = document.createElement("details");
    this.el.className = "steps" + (live ? " live" : "");
    this.sum = document.createElement("summary");
    this.list = document.createElement("ol");
    this.el.append(this.sum, this.list);
    this.thinking = null;
    this.any = false;
    this.start = Date.now();
    if (live) this.title("Thinking");
  }
  title(t) { this.sum.textContent = t; }
  add(title, detail = "", links = []) {
    this.any = true;
    this.thinking = null;
    const li = document.createElement("li");
    const b = document.createElement("div");
    b.className = "step-title";
    b.textContent = title;
    li.append(b);
    for (const l of links || []) {
      if (!/^https?:\/\//.test(l.url || "")) continue;
      const a = document.createElement("a");
      a.href = l.url; a.textContent = l.title; a.target = "_blank"; a.rel = "noopener noreferrer";
      li.append(a, " ");
    }
    if (detail) {
      const d = document.createElement("div");
      d.className = "step-detail";
      d.textContent = detail;
      li.append(d);
    }
    this.list.append(li);
    return li;
  }
  think(text) {  // its thoughts, word by word
    if (!this.thinking) this.thinking = this.add("🧠 Thinking it through", " ").querySelector(".step-detail");
    const d = this.thinking, stick = d.scrollHeight - d.scrollTop - d.clientHeight < 40;
    d.textContent = (d.textContent + text).trimStart();
    if (stick) d.scrollTop = d.scrollHeight;
  }
  static saved(steps, secs) {
    if (!steps || !steps.length) return null;
    const v = new StepsView();
    for (const s of steps) v.add(s.title, s.detail, s.links);
    const time = secs >= 60 ? `${Math.floor(secs / 60)}m ${Math.round(secs % 60)}s` : `${Math.round(secs)}s`;
    const thought = steps.some((s) => s.thinking);
    v.title(thought ? `Thought for ${time}` : secs >= 1 ? `How I got this · ${time}` : "How I got this");
    return v.el;
  }
}
