/* The play bar: the video paused, played on, moved through, or gone through picture by picture, as with the remote (web.py
 * /player); and, over it, the pictures of the film around the one shown, each of which may be gone to.
 *
 * There is one of it, which shell.js puts under the module that has it. The film's time is told by the part "audio" (film());
 * the pictures come from the part "hdr" (frames). What was asked for is shown at once, until Kodi's time and pause show it too.
 */
"use strict";
const Transport = (() => {
  const T = Lang.t, clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const STEP = 10; // seconds, back or forward
  const TOLD = 2500, SOUGHT = 6000; // ms what was asked is shown at most, Kodi not having told it
  const make = (tag, kind, inside) => { const e = document.createElement(tag); if (kind) e.className = kind; if (inside) e.innerHTML = inside; return e; };
  const film = () => { const audio = Page.part("audio"); return audio ? audio.film() : { on: false, at: () => null }; };
  const frames = () => { const hdr = Page.part("hdr"); return (hdr && hdr.frames) || null; };
  const wish = { aim: null, aimAt: 0, pause: null, pauseAt: 0, drag: null };
  let strips = true;
  try { strips = localStorage.getItem("spatialvision.strip") !== "0"; } catch (e) { /* as by default */ }

  const root = make("div", "play"), strip = make("div", "strip"), track = make("div", "track", "<i></i><b></b><u></u>"), keys = make("div", "keys", "<div></div><div></div><div></div>");
  const [left, middle, right] = keys.children, now = make("time"), length = make("time", "all");
  track.setAttribute("role", "slider"); track.tabIndex = 0;
  const button = (icon, kind, word, act) => { const b = make("button", "k" + (kind ? " " + kind : ""), Icons.svg(icon)); b.type = "button"; b.dataset.word = word; if (act) b.addEventListener("click", act); return b; };
  const main = button("pause", "main", "pause", () => pause(!held()));
  const before = button("prev", "one", "frame_back"), after = button("next", "one", "frame_next");
  const images = make("button", "txt", Icons.svg("strip") + "<span></span>"); images.type = "button";
  left.append(now); middle.append(before, button("back", "", "back_10", () => jump(-1)), main, button("fwd", "", "forward_10", () => jump(1)), after); right.append(images, length);
  root.append(strip, track, keys);

  // ---- what plays, with what was just asked for
  function at() {
    if (wish.drag != null) return wish.drag;
    const t = film().at();
    if (wish.aim != null) {
      if ((t == null || Math.abs(t - wish.aim) > 2.5) && performance.now() - wish.aimAt < SOUGHT) return wish.aim;
      wish.aim = null; // Kodi's time is there
    }
    return t;
  }
  function held() {
    const told = film().held;
    if (wish.pause != null) {
      if (wish.pause !== told && performance.now() - wish.pauseAt < TOLD) return wish.pause;
      wish.pause = null;
    }
    return told;
  }
  function pause(yes) {
    if (!film().on) return;
    wish.pause = yes; wish.pauseAt = performance.now();
    Page.post("player", { pause: yes });
    show();
  }
  function seek(t) {
    const f = film();
    if (!f.on) return;
    t = clamp(t, 0, f.length > 1 ? f.length - 1 : Infinity);
    wish.aim = t; wish.aimAt = performance.now();
    Page.post("player", { seek: Math.round(t * 10) / 10 });
    show();
  }
  const jump = (way) => { const t = at(); if (t != null) seek(t + way * STEP); };
  // So many pictures of the film further or back: those asked for while Kodi goes there are sent together after.
  let owed = 0, sending = false;
  async function step(n) {
    if (!n || !film().on) return;
    owed += n; wish.aim = null; wish.pause = true; wish.pauseAt = performance.now();
    show();
    if (sending) return;
    sending = true;
    while (owed) { const part = clamp(owed, -240, 240); owed -= part; if (!await Page.post("player", { step: part })) owed = 0; }
    sending = false;
  }
  // A press goes one picture on; held, picture after picture.
  for (const [b, way] of [[before, -1], [after, 1]]) {
    let timer = 0, gone = false;
    const stop = () => { clearTimeout(timer); timer = 0; };
    const again = () => { gone = true; if (!sending) step(way); timer = setTimeout(again, 140); };
    b.addEventListener("pointerdown", (e) => { if (e.button) return; gone = false; stop(); timer = setTimeout(again, 420); });
    for (const kind of ["pointerup", "pointerleave", "pointercancel"]) b.addEventListener(kind, stop);
    b.addEventListener("contextmenu", (e) => e.preventDefault());
    b.addEventListener("click", () => { stop(); if (!gone) step(way); gone = false; });
  }

  // ---- the times
  const clock = (t, long) => {
    t = Math.max(0, Math.floor(t + 1e-6));
    const s = String(t % 60).padStart(2, "0"), m = Math.floor(t / 60);
    return Math.max(long || 0, t) >= 3600 ? Math.floor(m / 60) + ":" + String(m % 60).padStart(2, "0") + ":" + s : m + ":" + s;
  };
  function rate() { const f = film(), each = frames(); return f.fps || (each && each.every() ? 1000 / each.every() : 0); }
  /** [the time, the picture's number in its second], as an editing table has them. */
  function stamp(t, long) {
    const fps = rate();
    if (!fps) return [clock(t, long), ""];
    const n = Math.round(t * fps), whole = Math.floor(n / fps + 1e-6);
    return [clock(whole, long), String(clamp(Math.round(n - whole * fps), 0, Math.ceil(fps) - 1)).padStart(2, "0")];
  }
  const put = (e, text) => { if (e.textContent !== text) e.textContent = text; };
  let place = null; // {strip, w}: whether it may have the pictures, and how wide it is
  const withStrip = () => Boolean(place && place.strip && strips);
  function show() {
    if (!place) return;
    const f = film(), t = at(), stopped = held();
    root.classList.toggle("off", !f.on);
    root.classList.toggle("endless", !f.length);
    const exact = stopped && place.strip && wish.drag == null && wish.aim == null, each = exact && frames(), shown = each && each.at() != null ? each.at() : t;
    const [time, number] = !f.on || t == null ? ["–", ""] : exact ? stamp(shown, f.length) : [clock(t, f.length), ""];
    const text = number ? time + "<i>:" + number + "</i>" : time;
    if (now.dataset.text !== text) { now.dataset.text = text; now.innerHTML = text; }
    put(length, f.length ? clock(f.length, f.length) : "");
    const part = (f.length && t != null ? clamp(t / f.length, 0, 1) : 0).toFixed(4);
    if (track.dataset.at !== part) {
      track.dataset.at = part; track.style.setProperty("--at", part);
      track.setAttribute("aria-valuemax", String(Math.round(f.length || 0))); track.setAttribute("aria-valuenow", String(Math.round(t || 0)));
    }
    const word = stopped || !f.on ? "play" : "pause";
    if (main.dataset.word !== word) { main.dataset.word = word; main.innerHTML = Icons.svg(word); name(main); }
  }
  const name = (b) => { b.title = T(b.dataset.word); b.setAttribute("aria-label", b.title); };
  function words() {
    root.querySelectorAll("[data-word]").forEach(name);
    track.setAttribute("aria-label", T("position"));
    images.lastChild.textContent = T("frames"); images.title = T("frames_under");
    showStrip();
  }

  // ---- moved along with a finger or the mouse; the time under the mouse is said over it
  const timeAt = (e) => { const box = track.getBoundingClientRect(); return clamp((e.clientX - box.left) / Math.max(1, box.width), 0, 1) * film().length; };
  function tell(e) {
    const f = film(), box = track.getBoundingClientRect(), u = track.lastChild;
    if (!f.length) return;
    put(u, clock(timeAt(e), f.length));
    const half = u.offsetWidth / 2;
    u.style.left = clamp(e.clientX - box.left, half - 6, box.width - half + 6) + "px";
  }
  track.addEventListener("pointerdown", (e) => { if (!film().length || e.button > 0) return; e.preventDefault(); track.setPointerCapture(e.pointerId); wish.drag = timeAt(e); track.classList.add("held"); tell(e); show(); });
  track.addEventListener("pointermove", (e) => { tell(e); if (wish.drag == null || !track.hasPointerCapture(e.pointerId)) return; wish.drag = timeAt(e); show(); });
  const drop = (e, go) => { if (wish.drag == null) return; const t = timeAt(e); wish.drag = null; track.classList.remove("held"); if (go) seek(t); else show(); };
  track.addEventListener("pointerup", (e) => drop(e, true));
  track.addEventListener("pointercancel", (e) => drop(e, false));

  // ---- the pictures around the one shown
  let cells = [];
  /** A picture's size there, for a play bar so wide: five of them at least. */
  const sizeOf = (wide) => { const w = wide < 480 ? Math.min(74, Math.floor((wide - 24 - 10 - 16) / 5)) : 92; return [w, wide < 480 ? Math.round(w * 0.57) : 52]; };
  function makeCells(count, w, h) {
    const dots = Math.min(2, window.devicePixelRatio || 1), key = [count, w, h, dots].join();
    if (strip.dataset.key === key) return;
    strip.dataset.key = key; strip.textContent = "";
    const mid = count >> 1;
    cells = Array.from({ length: count }, (_, k) => {
      const b = make("button", k === mid ? "now" : ""), c = document.createElement("canvas"), said = make("span");
      b.type = "button"; c.width = Math.round(w * dots); c.height = Math.round(h * dots); b.style.width = w + "px"; b.style.height = h + "px";
      b.append(c, said); strip.append(b);
      if (k !== mid) b.addEventListener("click", () => {
        const each = frames(), entry = cells[k].entry;
        if (each && entry && entry.at != null) each.peek(entry.at); // at once here, while Kodi goes there
        step(k - mid);
      });
      return { b, c, said, off: k - mid, entry: null };
    });
  }
  function showStrip() {
    if (!withStrip()) return;
    const [w, h] = sizeOf(place.w), room = Math.floor((place.w - 24 - 10 + 4) / (w + 4));
    makeCells(Math.max(5, Math.min(21, room - (room % 2 ? 0 : 1))), w, h);
    const each = frames(), f = film(), list = f.on && each && each.every() ? each.list(cells.length) : [];
    cells.forEach((cell, k) => {
      const entry = list[k] || null, x = cell.c.getContext("2d");
      cell.entry = entry;
      const seen = Boolean(entry && entry.image);
      cell.b.classList.toggle("empty", !seen);
      cell.b.disabled = !f.on;
      if (seen) x.drawImage(entry.image, 0, 0, cell.c.width, cell.c.height); else x.clearRect(0, 0, cell.c.width, cell.c.height);
      const t = each && each.at() != null ? each.at() : f.at();
      put(cell.said, cell.off ? (cell.off > 0 ? "+" : "−") + Math.abs(cell.off) : f.on && t != null ? stamp(t, f.length).filter(Boolean).join(":") : "");
    });
  }
  images.addEventListener("click", () => {
    strips = !strips;
    try { localStorage.setItem("spatialvision.strip", strips ? "1" : "0"); } catch (e) { /* for now only */ }
    Page.tell("look");
  });

  Page.on("frames", () => { showStrip(); show(); });
  Page.on("film", () => { show(); showStrip(); });
  Lang.onChange(words);
  setInterval(show, 100);
  return {
    root, step, jump,
    pause: () => pause(!held()),
    /** How high it is, so wide: `may`, whether its module has room for the pictures. */
    tall: (may, wide) => (may && strips ? 74 + sizeOf(wide)[1] : 65),
    /** It in there, `w` wide, with the pictures or not; nowhere without `host`. */
    place(host, w, may) {
      if (!host) { place = null; root.remove(); return; }
      if (root.parentNode !== host) host.append(root);
      const first = !place;
      place = { w, strip: may };
      strip.hidden = !withStrip(); images.hidden = !may || w < 480; images.classList.toggle("on", strips);
      before.hidden = after.hidden = !may;
      if (first) words(); else showStrip();
      show();
    },
  };
})();
