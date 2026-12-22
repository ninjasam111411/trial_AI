// How-to answers as steps you work through: one big step at a time, with a progress bar.
// Needs splitCode + copyText (code.js), and renderMarkdown + inline + el + icon (app.js) for drawing.

const STEP_TIME = /\s*[([]\s*(?:~|≈|about\s+)?(\d+(?:\.\d+)?)(?:\s*(?:-|–|to)\s*(\d+(?:\.\d+)?))?\s*(sec|min|hour|hr)[a-z]*\.?\s*[)\]]/i;

function stepStart(line) {              // "2. Do this", "**2. Do this**", "### Step 2: Do this" -> [2, "Do this"]
  let m = line.match(/^ {0,3}(\d{1,2})[.)]\s+(\S.*)$/) || line.match(/^ {0,3}(?:#{1,6}\s+(?:\*\*)?|\*\*)(\d{1,2})[.)]\s+(\S.*)$/)
    || line.match(/^ {0,3}(?:#{1,6}\s+)?(?:\*\*)?\s*step\s+(\d{1,2})\s*[.):–—-]+\s*(.*)$/i);
  if (!m) return null;
  let text = m[2].trim();
  if ((text.match(/\*\*/g) || []).length % 2) text = /\*\*$/.test(text) ? text.slice(0, -2) : text.replace("**", "");
  return [+m[1], text.trim()];
}

function dedent(lines) {
  const by = Math.min(...lines.filter((l) => l.trim()).map((l) => l.match(/^ */)[0].length));
  return lines.map((l) => l.slice(Math.min(by, l.match(/^ */)[0].length))).join("\n").trim();
}

// {intro, steps: [{title, body, mins}], outro}, or null when the answer isn't a list of at least two steps.
function parseSteps(text) {
  const intro = [], items = [];
  let fence = null, base = 0;
  for (const line of String(text || "").replace(/\r\n?/g, "\n").replace(/\t/g, "    ").split("\n")) {
    const f = line.match(/^\s*(`{3,}|~{3,})/);
    const s = !fence && !f && stepStart(line), indent = line.match(/^ */)[0].length;
    if (s && s[0] === items.length + 1 && s[1] && (!items.length || Math.abs(indent - base) <= 1)) {   // (sub-steps are indented more)
      if (!items.length) base = indent;
      items.push({ first: s[1], lines: [] });
    }
else (items.length ? items[items.length - 1].lines : intro).push(line);
    if (f) fence = !fence ? f[1][0] : fence === f[1][0] ? null : fence;
  }
  if (items.length < 2) return null;

  // Words after the last step ("Next: ...", the sources) belong under the steps, not inside the last one.
  const loose = (lines) => {
    let inside = null, gap = false;
    for (let i = 0; i < lines.length; i++) {
      const l = lines[i], f = l.match(/^\s*(`{3,}|~{3,})/);
      if (f) { inside = !inside ? f[1][0] : inside === f[1][0] ? null : inside; gap = false; continue; }
      if (inside) continue;
      if (!l.trim()) { gap = true; continue; }
      if (/^\S/.test(l) && !/^[-*•]\s/.test(l) && (gap || /^(🔎|\*{0,2}(next|done when|tip)\b)/i.test(l))) return i;
      gap = false;
    }
    return -1;
  };
  const last = items[items.length - 1].lines;
  let cut = loose(last);
  if (cut >= 0 && items.slice(0, -1).some((it) => loose(it.lines) >= 0)) {   // here plain text is how every step is written
    cut = last.findIndex((l) => /^(🔎|_\(|\*{0,2}(next|done when)\b)/i.test(l));
  }
  const outro = cut >= 0 ? last.splice(cut) : [];

  const steps = items.map(({ first, lines }) => {
    let mins = null, rest = "";
    const t = first.match(STEP_TIME);
    if (t) {
      const n = +(t[2] || t[1]), unit = t[3].toLowerCase();
      mins = unit === "sec" ? n / 60 : unit === "min" ? n : n * 60;
      first = first.replace(STEP_TIME, "").trim();
    }
    const bold = first.match(/^\*\*(.+?)\*\*\s*[:.–—-]?\s*(.*)$/), sentence = first.match(/^(.{4,90}?[.!?:])\s+(\S.*)$/);
    if (bold) [first, rest] = [bold[1], bold[2]];
    else if (sentence && (sentence[1].match(/`/g) || []).length % 2 === 0) [first, rest] = [sentence[1], sentence[2]];
    return { title: first.replace(/[.:]\s*$/, "").trim(), mins, body: [rest, lines.some((l) => l.trim()) ? dedent(lines) : ""].filter(Boolean).join("\n") };
  });
  return { intro: intro.join("\n").trim(), steps, outro: outro.join("\n").trim() };
}

function timeLeft(mins) {
  if (mins < 1) return "Less than a minute left";
  const n = Math.round(mins), h = Math.round(mins / 30) / 2;
  return n < 90 ? `About ${n} minute${n === 1 ? "" : "s"} left` : `About ${h} hours left`;
}

// The card. `saved` is {done: [0, 1], at: 2}. onChange gets the same shape, so your place is kept.
class StepCard {
  constructor(text, parsed, { saved, onChange, onStuck } = {}) {
    Object.assign(this, { text, ...parsed, onChange, onStuck, full: false });
    const n = this.steps.length;
    this.done = new Set((saved?.done || []).filter((i) => i >= 0 && i < n));
    this.at = saved && saved.at >= 0 && saved.at < n ? saved.at : 0;
    if (this.done.has(this.at) && !this.finished) this.at = this.next();
    this.el = el("div", "todo");
    this.draw();
  }
  get finished() { return this.done.size === this.steps.length; }
  get now() { return this.finished ? null : { n: this.at + 1, of: this.steps.length, title: this.steps[this.at].title.replace(/[*`]/g, "") }; }
  next() {
    const left = this.steps.map((_, i) => i).filter((i) => !this.done.has(i));
    return left.find((i) => i > this.at) ?? left[0] ?? this.at;
  }
  go(i, change = true) {
    this.at = i;
    this.looking = this.finished;          // opened a step again after finishing
    this.draw();
    if (change) this.onChange?.({ done: [...this.done], at: this.at });
    const card = this.el.querySelector(".todo-now");
    card?.scrollIntoView({ block: "nearest" });
    card?.querySelector(".todo-done")?.focus({ preventScroll: true });
  }
  finishStep() {
    const before = this.finished;
    this.done.add(this.at);
    if (!this.finished) return this.go(this.next());
    this.looking = false;
    this.draw();
    this.onChange?.({ done: [...this.done], at: this.at });
    this.el.querySelector(".todo-again")?.focus({ preventScroll: true });
    if (!before && !matchMedia("(prefers-reduced-motion: reduce)").matches) confetti(this.el);
  }
  button(cls, text, onclick) {
    const b = el("button", cls, text);
    b.type = "button";
    b.onclick = onclick;
    return b;
  }
  md(text, cls = "bubble") { const d = el("div", cls); d.innerHTML = renderMarkdown(text); return d; }

  draw() {
    this.el.replaceChildren();
    if (this.full) {
      this.el.append(this.md(this.text), this.button("link todo-switch", "Back to one step at a time", () => { this.full = false; this.draw(); }));
      return;
    }
    if (this.intro) this.el.append(this.md(this.intro));

    const top = el("div", "todo-top"), bar = el("span", "todo-bar"), n = this.steps.length;
    const count = el("span", "", this.finished ? `All ${n} steps done` : `Step ${this.at + 1} of ${n}`);
    count.setAttribute("aria-live", "polite");
    bar.setAttribute("aria-hidden", "true");
    this.steps.forEach((_, i) => bar.append(el("i", this.done.has(i) ? "on" : "")));
    top.append(count, bar);
    const left = this.steps.filter((_, i) => !this.done.has(i));
    if (left.length && left.every((s) => s.mins)) top.append(el("span", "", timeLeft(left.reduce((a, s) => a + s.mins, 0))));
    this.el.append(top);

    const list = el("ol", "todo-list");
    this.steps.forEach((s, i) => list.append(i === this.at && (!this.finished || this.looking) ? this.open(s) : this.row(s, i)));
    this.el.append(list);
    if (this.finished) {
      this.el.append(this.button("todo-btn todo-again", "Start over", () => { this.done.clear(); this.go(0); }));
    }
    if (this.outro) this.el.append(this.md(this.outro, "bubble todo-outro"));
    this.el.append(this.button("link todo-switch", "Show it all at once", () => { this.full = true; this.draw(); }));
  }
  row(s, i) {
    const li = el("li"), done = this.done.has(i);
    const b = this.button("todo-row" + (done ? " done" : ""), "", () => this.go(i));
    const dot = el("span", "todo-dot"), name = el("span");
    if (done) dot.append(icon("check", 16));
    name.innerHTML = inline(escapeHtml(s.title));
    b.setAttribute("aria-label", `Step ${i + 1}, ${done ? "done" : "not done yet"}: ${s.title}`);
    b.append(dot, name);
    li.append(b);
    return li;
  }
  open(s) {
    const li = el("li", "todo-now"), h = el("h3");
    li.setAttribute("aria-current", "step");
    h.innerHTML = inline(escapeHtml(s.title));
    li.append(h);
    if (s.body) li.append(this.md(s.body));
    const codes = splitCode(s.body).filter((p) => "code" in p), row = el("div", "todo-actions");
    row.append(this.button("todo-btn todo-done", this.done.size >= this.steps.length - 1 ? "Done" : "Done, next step", () => this.finishStep()));
    if (codes.length === 1) {
      li.classList.add("one-code");       // the big button replaces the small Copy
      const copy = this.button("todo-btn", "Copy code", async () => {
        copy.textContent = (await copyText(codes[0].code.replace(/\n$/, ""))) ? "Copied" : "Couldn't copy";
        setTimeout(() => (copy.textContent = "Copy code"), 1500);
      });
      row.append(copy);
    }
    row.append(this.button("todo-btn", "I'm stuck", () => this.onStuck?.(this.now || { n: this.at + 1, title: s.title })));
    li.append(row);
    return li;
  }
}

if (typeof module !== "undefined") module.exports = { parseSteps, timeLeft };
