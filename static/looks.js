// Which colors Neural uses. Loaded first on every page, so nothing flashes. A change shows in every open window.
const LOOKS = [["graphite", "Graphite"], ["mono", "Mono"], ["ocean", "Ocean"], ["forest", "Forest"], ["rose", "Rose"], ["ember", "Ember"]];
const lookNow = () => { try { const v = localStorage.getItem("neural-look"); return LOOKS.some((l) => l[0] === v) ? v : "graphite"; } catch (_) { return "graphite"; } };
function useLook(name) {
  document.documentElement.dataset.look = name;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = getComputedStyle(document.documentElement).getPropertyValue("--k-desk").trim() || meta.content;
  dispatchEvent(new Event("neural-look"));
}
useLook(lookNow());
addEventListener("load", () => useLook(lookNow()));
addEventListener("storage", (e) => { if (e.key === "neural-look") useLook(lookNow()); });
// Neural closed? Say so, and carry on in this same window when it's started again.
(() => {
  let boot = null, missed = 0, bar = null;
  const typed = () => [...document.querySelectorAll("textarea")].some((t) => t.value.trim() && !t.closest("[hidden]"));
  async function look() {
    if (document.hidden) return;
    let now = null;
    try { const r = await fetch("/api/here", { cache: "no-store" }); now = r.ok ? (await r.json()).boot : boot || "?"; } catch (_) { /* it's closed */ }
    if (now === null) {
      if (++missed === 2 && !document.querySelector(".bye") && !window.neuralRestarting) {
        bar = document.createElement("div");
        bar.className = "gone-bar";
        bar.setAttribute("role", "status");
        bar.textContent = "Neural is closed. Open start.bat, and this window comes back by itself.";
        document.body.append(bar);
      }
      return;
    }
    const again = missed >= 2 || (boot && now !== boot);
    boot = now; missed = 0;
    bar?.remove(); bar = null;
    if (again && !typed()) location.reload();      // (never throws away what you're writing)
  }
  setInterval(look, 4000);
  addEventListener("visibilitychange", look);
  addEventListener("load", look);
})();
function lookPicker(box) {
  box.className = "looks";
  box.setAttribute("role", "radiogroup");
  box.setAttribute("aria-label", "Colors");
  const draw = () => {
    box.innerHTML = "";
    for (const [id, name] of LOOKS) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "look"; b.dataset.id = id;
      b.setAttribute("role", "radio");
      b.setAttribute("aria-checked", String(id === lookNow()));
      b.innerHTML = '<span class="pic"><i></i><b></b></span><span class="nm"></span>';
      b.querySelector(".nm").textContent = name;
      b.style.cssText = LOOK_VARS[id];
      b.onclick = () => { try { localStorage.setItem("neural-look", id); } catch (_) { /* storage off */ } useLook(id); draw(); box.querySelector(`[data-id=${id}]`).focus(); };
      box.append(b);
    }
  };
  draw();
}
const LOOK_VARS = {
 "graphite": "--k-desk: #0E0F11; --k-leaf: #131417; --k-sheet: #17181B; --k-raise: #212327; --k-raise2: #2D3035; --k-line: #2A2C31; --k-words: #ECEDEE; --k-quiet: #A0A4AB; --k-accent: #8AB4F8; --k-accent2: #8AB4F8; --k-ink: #10141C; --k-tint: 138, 180, 248",
 "mono": "--k-desk: #0A0A0A; --k-leaf: #101010; --k-sheet: #141414; --k-raise: #1F1F1F; --k-raise2: #2C2C2C; --k-line: #282828; --k-words: #EDEDED; --k-quiet: #A1A1A1; --k-accent: #EDEDED; --k-accent2: #EDEDED; --k-ink: #111111; --k-tint: 237, 237, 237",
 "ocean": "--k-desk: #0A1018; --k-leaf: #0E1621; --k-sheet: #121C29; --k-raise: #1B2838; --k-raise2: #27384C; --k-line: #223144; --k-words: #E6EDF5; --k-quiet: #93A5B8; --k-accent: #5CC8E8; --k-accent2: #5CC8E8; --k-ink: #07161D; --k-tint: 92, 200, 232",
 "forest": "--k-desk: #0C1110; --k-leaf: #101715; --k-sheet: #141D1A; --k-raise: #1E2A26; --k-raise2: #2B3A35; --k-line: #263430; --k-words: #E7EEEB; --k-quiet: #98A9A2; --k-accent: #7AD3A8; --k-accent2: #7AD3A8; --k-ink: #0A1A13; --k-tint: 122, 211, 168",
 "rose": "--k-desk: #121011; --k-leaf: #181517; --k-sheet: #1D1A1C; --k-raise: #2A2528; --k-raise2: #393337; --k-line: #332D31; --k-words: #F0EAEC; --k-quiet: #AEA2A7; --k-accent: #F2A7B5; --k-accent2: #F2A7B5; --k-ink: #211015; --k-tint: 242, 167, 181",
 "ember": "--k-desk: #101316; --k-leaf: #161A1E; --k-sheet: #1B1F24; --k-raise: #262B32; --k-raise2: #363D46; --k-line: #30363E; --k-words: #E8EBEE; --k-quiet: #A3ADB8; --k-accent: #FFB648; --k-accent2: #FF6B4A; --k-ink: #14181C; --k-tint: 255, 182, 72"
};
