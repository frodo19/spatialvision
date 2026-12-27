/* The page around its modules: its bar, its views, the board they are on and how it is changed, what is shown on the main
 * display, the settings, full screen. The modules themselves are drawn by the parts (page.js); the play bar is
 * transport.js; the places of the modules, board.js.
 *
 * Three views are there at first, « Audio », « HDR » and « Infos »; one makes others. Each is a list of modules with their
 * places, for a wide page and for a narrow one (a tablet upright), and an order for a phone, where they are one under the
 * other. What is changed of the first three is kept on this device; one's own are kept in Kodi (views.py), the same on all
 * pages, and may be shown over the video as well, from the view selector or from here.
 */
"use strict";
/** Small lists that a button opens: Menus.open(button, make), `make` giving [{name, on | check, act}], null for a line. */
const Menus = (() => {
  let now = null;
  function close() { if (now) { now.list.remove(); now.button.setAttribute("aria-expanded", "false"); now = null; } }
  function fill() {
    now.list.textContent = "";
    for (const each of now.make()) {
      if (!each) { if (now.list.lastChild && now.list.lastChild.tagName !== "HR") now.list.append(document.createElement("hr")); continue; }
      const b = document.createElement("button"), name = document.createElement("span");
      b.type = "button"; name.textContent = each.name; b.append(name); b.classList.toggle("on", Boolean(each.on || each.check));
      if (each.check !== undefined) { b.setAttribute("role", "menuitemcheckbox"); b.setAttribute("aria-checked", String(Boolean(each.check))); b.insertAdjacentHTML("beforeend", '<i class="sw' + (each.check ? " on" : "") + '"></i>'); }
      else { b.setAttribute("role", "menuitem"); if (each.on) b.insertAdjacentHTML("beforeend", Icons.svg("tick")); }
      b.addEventListener("click", () => { const stay = each.check !== undefined; if (!stay) close(); each.act(); if (stay && now) fill(); });
      now.list.append(b);
    }
  }
  function open(button, make) {
    const again = now && now.button === button;
    close();
    if (again) return;
    const list = document.createElement("div");
    list.className = "picks"; list.setAttribute("role", "menu");
    now = { button, make, list };
    button.setAttribute("aria-expanded", "true");
    document.getElementById("app").append(list);
    fill();
    const at = button.getBoundingClientRect(), wide = list.offsetWidth, high = list.offsetHeight;
    list.style.left = Math.round(Math.max(8, Math.min(at.left - 12, innerWidth - wide - 8))) + "px";
    list.style.top = Math.round(at.bottom + 8 + high > innerHeight - 8 ? Math.max(8, at.top - 8 - high) : at.bottom + 8) + "px";
  }
  document.addEventListener("pointerdown", (e) => { if (now && !now.list.contains(e.target) && !now.button.contains(e.target)) close(); }, true);
  return { open, close, refresh: () => { if (now) fill(); }, shown: () => Boolean(now) };
})();

(() => {
  const T = Lang.t, $ = (id) => document.getElementById(id), clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const app = $("app"), bar = $("bar"), stage = $("stage"), board = $("board"), foot = $("foot"), settings = $("settings");
  const el = (tag, kind, text) => { const e = document.createElement(tag); if (kind) e.className = kind; if (text !== undefined) e.textContent = text; return e; };
  const key = (kind, icon, word, act) => { // a button of the bar: its drawing, its word or only a title
    const b = el("button", "key" + (kind ? " " + kind : "")); b.type = "button";
    if (icon) b.innerHTML = Icons.svg(icon);
    if (kind.includes("icon")) { b.title = word; b.setAttribute("aria-label", word); } else b.append(el("span", "", word));
    if (act) b.addEventListener("click", act);
    return b;
  };
  const keep = (name, what) => { try { localStorage.setItem("spatialvision." + name, JSON.stringify(what)); } catch (e) { /* private browsing: for now only */ } };
  const kept = (name) => { try { return JSON.parse(localStorage.getItem("spatialvision." + name) || "null"); } catch (e) { return null; } };
  const part = (name) => Page.part(name) || null, audio = () => part("audio");

  // ---- the kinds of modules there are: whose they are; how large one is at first, and the least it may be, on a wide page
  const G = 8, FRAMED = { scene: 1, meters: 1, objects: 1, play: 1 };
  const KINDS = {
    scene: ["audio", [10, 9], [6, 5], "scene"], meters: ["audio", [6, 5], [4, 3], "meters"], objects: ["audio", [6, 6], [4, 3], "objects"],
    picture: ["hdr", [12, 9], [7, 6], "image"], wave: ["hdr", [8, 5], [4, 4], "wave"], cie: ["hdr", [5, 6], [4, 4], "cie"], histogram: ["hdr", [6, 5], [4, 4], "histogram"],
    time: ["hdr", [6, 5], [4, 4], "time"], parade: ["hdr", [6, 5], [4, 4], "parade"], vector: ["hdr", [5, 5], [4, 4], "vector"], facts: ["hdr", [5, 6], [4, 4], "info"], point: ["hdr", [5, 5], [4, 4], "point"],
    infos: ["infos", [16, 11], [10, 8], "info"], cell: ["infos", [5, 3], [4, 2], "info"], column: ["infos", [5, 6], [4, 3], "info"], rows: ["infos", [5, 4], [4, 2], "info"],
    play: ["", [12, 3], [7, 2], "play"],
  };
  const WIDE = { scene: 1, picture: 1, wave: 1, infos: 1, play: 1 }; // as wide as a tablet held upright
  const nameOf = (module) => { if (module.kind === "play") return T("play_bar"); const p = part(KINDS[module.kind][0]), m = p && p.modules[module.kind]; return m ? m.name(module) : module.kind; };
  const idOf = (module) => module.kind + (module.cell ? "-" + module.cell : module.column ? "-" + module.column : "");

  // ---- the views. Those there are at first: [module, its place on a wide page, on a narrow one]
  const cell = (name) => ({ kind: "cell", cell: name }), column = (name) => ({ kind: "column", column: name });
  const MADE = {
    audio: [["scene", [0, 0, 18, 16], [0, 0, 12, 9]], ["meters", [18, 0, 6, 6], [0, 9, 6, 6]], ["objects", [18, 6, 6, 10], [6, 9, 6, 6]]],
    hdr: [["picture", [0, 0, 14, 11], [0, 0, 12, 9]], ["wave", [14, 0, 10, 5], [0, 9, 12, 5]], ["cie", [14, 5, 5, 6], [0, 14, 6, 6]], ["facts", [19, 5, 5, 6], [6, 14, 6, 6]],
      ["histogram", [0, 11, 5, 5], [0, 20, 6, 5]], ["time", [5, 11, 5, 5], [6, 20, 6, 5]], ["parade", [10, 11, 5, 5], [0, 25, 6, 5]], ["vector", [15, 11, 4, 5], [6, 25, 6, 5]], ["point", [19, 11, 5, 5], [0, 30, 6, 5]]],
    infos: [["infos", null, [0, 0, 12, 18]]], // on a wide page: panel()
    mix: [["scene", [0, 0, 11, 10], [0, 9, 12, 8]], ["picture", [11, 0, 13, 11], [0, 0, 12, 9]], ["meters", [0, 10, 6, 6], [0, 17, 6, 5]], [cell("rate"), [6, 10, 5, 3], [0, 22, 6, 3]], [cell("goes"), [6, 13, 5, 3], [6, 22, 6, 3]],
      ["wave", [11, 11, 8, 5], [6, 17, 6, 5]], [column("box"), [19, 11, 5, 5], [0, 25, 12, 6]]],
  };
  /** The playback info by itself, in the middle: as large as it is at first in a view of one's own, but wide enough for its five columns
   * beside each other (infos.js), so all of a small page. */
  function panel() {
    const wide = 2 * clamp(Math.ceil(12 * 1274 / (innerWidth - 8)), 8, 12), high = clamp(Math.round(wide * 11 / 16), 11, 16);
    return [(24 - wide) / 2, Math.floor((16 - high) / 2), wide, high];
  }
  const FIRST = ["audio", "hdr", "infos"], TABS = { audio: "tab_audio", hdr: "tab_hdr", infos: "tab_infos" };
  function made(what) {
    const view = { modules: [], wide: {}, tablet: {}, tall: {} };
    for (const [module, wide, tablet] of MADE[what] || []) {
      const m = Object.assign({}, typeof module === "string" ? { kind: module } : module);
      m.id = idOf(m); view.modules.push(m); view.wide[m.id] = wide ? wide.slice() : panel(); view.tablet[m.id] = tablet.slice();
    }
    return view;
  }
  /** As kept, if it is one: what this page knows nothing of is left out. */
  function sane(view) {
    if (!view || !Array.isArray(view.modules)) return null;
    const out = { modules: [], wide: {}, tablet: {}, tall: {} }, ids = new Set(), whole = (p, cols) => Array.isArray(p) && p.length === 4 && p.every((v) => Number.isInteger(v) && v >= 0) && p[2] > 0 && p[3] > 0 && p[0] + p[2] <= cols && p[1] + p[3] < 200;
    for (const m of view.modules) if (m && KINDS[m.kind] && typeof m.id === "string" && !ids.has(m.id)) { ids.add(m.id); out.modules.push(m); }
    for (const [form, cols] of [["wide", 24], ["tablet", 12]]) for (const id in view[form] || {}) {
      const p = view[form][id];
      if (ids.has(id) && whole(p, cols) && !Object.values(out[form]).some((q) => Board.hit(p, q))) out[form][id] = p.slice();
    }
    for (const id in view.tall || {}) if (ids.has(id) && view.tall[id] > 60 && view.tall[id] < 4000) out.tall[id] = Math.round(view.tall[id]);
    if (Number.isInteger(view.deep) && view.deep > 0 && view.deep < 200) out.deep = view.deep;
    return out;
  }
  // One's own, as Kodi has them (views.py): the rows someone chose are "section-row" there, pairs here (infos.js).
  const MOST = 12, MODULES = 24, NAME = 24, line = (text) => String(text).replace(/[\u0000-\u001f\u007f\s]+/g, " ").trim().slice(0, NAME).trim();
  const forBox = (view) => Object.assign({ id: view.id, name: view.name, menu: Boolean(view.menu), modules: view.modules.slice(0, MODULES).map((m) => {
    const one = { id: m.id, kind: m.kind };
    for (const what of ["shows", "cell", "column"]) if (m[what]) one[what] = m[what];
    if (m.kind === "rows") { one.rows = (m.rows || []).map((row) => row.join("-")); if (line(m.name || "")) one.name = m.name.replace(/\s+/g, " ").trim(); }
    return one;
  }), wide: view.wide, tablet: view.tablet, tall: view.tall }, view.deep ? { deep: view.deep } : {});
  function fromBox(view) {
    const v = view && typeof view.id === "string" && typeof view.name === "string" && sane(view);
    if (!v) return null;
    v.modules = v.modules.map((m) => (m.kind === "rows" ? Object.assign({}, m, { name: m.name || "", rows: (m.rows || []).map((row) => (Array.isArray(row) ? row : [row.split("-")[0], row.slice(row.indexOf("-") + 1)])) }) : m));
    return Object.assign({ id: view.id, name: view.name, own: true, menu: view.menu !== false }, v);
  }
  const alike = (a, b) => JSON.stringify(forBox(a)) === JSON.stringify(forBox(b));

  // Here on this device: what was changed of the first three; of one's own, those Kodi has not got yet, and what it last told of
  // the others, to open on at once.
  const saved = kept("views") || {};
  const views = new Map(FIRST.map((id) => [id, Object.assign({ id }, sane((saved.made || {})[id]) || made(id))]));
  const unsent = new Set();
  for (const each of Array.isArray(saved.box) ? saved.box : []) { const v = fromBox(each); if (v) views.set(v.id, v); }
  for (const each of Array.isArray(saved.own) ? saved.own : []) { const v = fromBox(each); if (v) { views.set(v.id, v); unsent.add(v.id); } }
  const changed = new Set(Object.keys(saved.made || {}).filter((id) => FIRST.includes(id))); // of the first three, those no longer as made
  const mine = () => [...views.values()].filter((v) => v.own);
  function saveViews() {
    const of = {}, own = mine();
    for (const id of changed) of[id] = views.get(id);
    keep("views", { made: of, own: own.filter((v) => unsent.has(v.id)), box: own.filter((v) => !unsent.has(v.id)).map(forBox) });
  }
  const titleOf = (view) => (view.own ? view.name : T(TABS[view.id]));

  // It opens on the view that was open the last time, whatever the address; the first time, on the one of its address, if it has one.
  let at = kept("view");
  if (!views.has(at)) at = { picture: "hdr", infos: "infos" }[location.pathname.replace(/\/+$/, "").split("/").pop()] || "audio";
  let alone = null; // the one module enlarged, over all of the board
  let lent = null; // how the view was before one module was asked for in full screen: {full, alone, top: how far it was scrolled}
  const edit = { on: false, view: null, undo: [], held: null, drag: null, sheet: "list" };
  const current = () => (edit.on ? edit.view : views.get(at));
  /** The view that is open once `id` is taken away, of the tabs there were (`order`): the one that comes in its place, or the one before it. */
  function beside(id, order) { const n = order.indexOf(id); return [...order.slice(n + 1), ...order.slice(0, Math.max(n, 0)).reverse()].find((each) => views.has(each)) || "audio"; }

  // ---- how the page is held: a wide one, a narrow one, a phone
  const formNow = () => { const w = innerWidth, h = innerHeight; return w < 600 ? "phone" : w < 900 || (h < 480 && w < 1000) || (h > w && w < 1100) ? "tablet" : "wide"; };
  let form = formNow();
  const COLS = { wide: 24, tablet: 12 };
  const rowsOf = () => (form === "wide" ? 16 : innerHeight > innerWidth ? 18 : 9);
  function leastOf(id, on = form) {
    const m = current().modules.find((each) => each.id === id) || { kind: String(id).split("-")[0].replace(/\d+$/, "") }, least = (KINDS[m.kind] || KINDS.cell)[2];
    return on === "wide" ? least : [Math.max(3, Math.min(6, Math.ceil(least[0] / 1.7))), least[1]];
  }
  function sizeOf(module, on = form) {
    let [w, h] = KINDS[module.kind][1];
    if (module.kind === "rows") h = clamp(Math.ceil((module.rows.length + 1.6) / 1.7), 3, 9);
    return on === "wide" ? [w, h] : [WIDE[module.kind] ? 12 : 6, module.kind === "picture" ? 9 : module.kind === "scene" ? 8 : h];
  }
  /** Where each module is, on this kind of page: one never placed there yet finds its room now. */
  function placesOf(view, on = form) {
    if (view === views.get("infos") && !changed.has("infos")) view.wide.infos = panel(); // the page may have another size now
    const places = view[on], rows = on === "wide" ? 16 : rowsOf(), least = (id) => leastOf(id, on);
    for (const m of view.modules) if (!places[m.id]) view[on] = Object.assign(places, Board.add(places, m.id, sizeOf(m, on), COLS[on], rows, least));
    return view[on];
  }

  // ---- one's own views, kept in Kodi: all of them are sent each time, and told to all pages
  let pictures = {}; // {a view: which small picture there is of it}, by its name
  const sending = { list: "", timer: 0, news: null };
  /** What Kodi needs of one besides: what its 3D view and its picture show, and where all is on a wide page, as over the video. */
  function ready(view, now) {
    for (const m of view.modules) if ((m.kind === "scene" || m.kind === "picture") && (now || !m.shows)) { const p = part(KINDS[m.kind][0]); m.shows = p && p.shows ? p.shows() : m.kind === "scene" ? "scene" : "heat"; }
    placesOf(view, "wide");
    return view;
  }
  function send(said, back) {
    const all = mine().slice(0, MOST), list = all.map((v) => forBox(unsent.has(v.id) ? ready(v) : v));
    clearTimeout(sending.timer);
    Object.assign(sending, { list: JSON.stringify(list), news: null, timer: setTimeout(settled, 4000) });
    Page.post("views", { views: list }).then((taken) => {
      if (taken) { for (const v of all) if (views.get(v.id) === v) unsent.delete(v.id); saveViews(); if (said) Page.say(said, 3.6); return; }
      settled();
      if (back) { views.set(back.id, back); if (!edit.on && at === sending.next) { at = back.id; keep("view", at); } saveViews(); if (!edit.on) { makeBar(); layout(); } } // still there, and still open
      if (said || back) Page.say(T(back ? "no_kodi" : "view_here"), 4.5); // the next time Kodi is there, it gets it
    });
  }
  function settled() { clearTimeout(sending.timer); sending.timer = 0; const news = sending.news; sending.news = null; if (news) takeViews(news); }
  /** As Kodi has them now, whichever page saved them. The one that is being changed here stays as it is until it is saved or not. */
  function takeViews(news) {
    if (!news || !Array.isArray(news.views)) return;
    if (sending.timer) { // what it says until it has what was just sent is of before
      if (JSON.stringify(news.views) !== sending.list) { sending.news = news; return; }
      clearTimeout(sending.timer); Object.assign(sending, { timer: 0, news: null });
    }
    const tabs = () => JSON.stringify([...views.values()].map((v) => [v.id, titleOf(v)])), before = tabs(), had = new Map(mine().map((v) => [v.id, v])), order = [...views.keys()];
    pictures = news.pictures || {};
    for (const id of had.keys()) views.delete(id);
    for (const v of news.views.map(fromBox)) if (v) { const old = had.get(v.id); views.set(v.id, old && (unsent.has(v.id) || alike(old, v)) ? old : v); }
    for (const id of unsent) if (!views.has(id)) views.set(id, had.get(id));
    saveViews();
    if (edit.on && order.includes(at) && !views.has(at)) edit.next = beside(at, order);
    if (!edit.on) {
      if (!views.has(at)) { at = beside(at, order); alone = lent = null; keep("view", at); boardTo(0); makeBar(); } else if (tabs() !== before) makeBar();
      layout();
    }
    showCast();
    if (unsent.size && news.views.length < MOST) send();
  }

  // ---- the boxes, each kept as long as its module stays
  const boxes = new Map();
  function boxOf(module) {
    let box = boxes.get(module.id);
    if (box) return box;
    const root = el("section", "box"), host = el("div", "host"), head = FRAMED[module.kind] && module.kind !== "play" ? el("div", "head") : null, under = el("div", "under");
    root.dataset.id = module.id; root.dataset.kind = module.kind;
    if (head) root.append(head);
    root.append(host, under);
    board.append(root);
    box = { root, host, head, under };
    boxes.set(module.id, box);
    return box;
  }
  function dropBoxes(stay) { for (const [id, box] of boxes) if (!stay.has(id)) { box.root.remove(); boxes.delete(id); } }
  /** Which module has the play bar under it: the picture, else the 3D view; none when it is a module of its own. */
  function playerOf(view) {
    if (view.modules.some((m) => m.kind === "play")) return "play";
    if (audio() && !audio().playBar()) return null;
    return view.modules.some((m) => m.kind === "picture") ? "picture" : view.modules.some((m) => m.kind === "scene") ? "scene" : null;
  }
  const told = {}; // what each part was last told of its modules
  let unit = 1, density = 0;
  function layout() {
    const view = current(), full = app.classList.contains("full"), was = form;
    form = formNow();
    if (was !== form) { app.dataset.form = form; if (edit.on) edit.undo = []; makeBar(); board.querySelectorAll(":scope > .box > .cover").forEach((e) => e.remove()); }
    const only = alone && view.modules.find((m) => m.id === alone);
    if (alone && !only) alone = lent = null;
    const shown = only ? [only] : view.modules;
    const all = shown.length === 1 && (Boolean(only) || form !== "wide" || (([, , w, h]) => w === COLS.wide && h >= 16)(placesOf(view)[shown[0].id])); // one that has all of the board
    app.classList.toggle("single", all); // before the measures: the room there is depends on them (shell.css)
    app.classList.toggle("bare", all && shown[0].kind === "scene");
    const W = board.clientWidth, dots = window.devicePixelRatio || 1;
    unit = [1, 2, 4].find((u) => Math.abs(u * dots - Math.round(u * dots)) < 1e-3) || 1; // whole pixels of the page that are whole ones of the display too
    const snap = (v) => Math.round(v / unit) * unit, rects = new Map(), denser = density !== dots;
    density = dots;
    let high = 0;
    if (only) rects.set(only.id, [0, 0, snap(W), snap(board.clientHeight)]);
    else if (form === "phone") {
      for (const m of shown) { const h = snap(tallOf(view, m, W)); rects.set(m.id, [0, high, snap(W), h]); high += h + G; }
      high = Math.max(0, high - G);
    } else {
      const places = placesOf(view), rows = Math.max(rowsOf(), Board.foot(places)), fit = (board.clientHeight + G) / rowsOf();
      const whole = (board.clientHeight + G) / Math.max(1, deepOf(view)); // a tablet: all of the height, for a view that has room in it
      const row = Math.max(form === "wide" ? 40 : 34, form === "tablet" ? (whole > 62 ? Math.min(whole, 104) : Math.min(fit, 62)) : fit), col = (W + G) / COLS[form];
      for (const m of shown) {
        const [x, y, w, h] = places[m.id], left = snap(x * col), top = snap(y * row);
        rects.set(m.id, [left, top, snap((x + w) * col - G) - left, snap((y + h) * row - G) - top]);
      }
      edit.grid = [col, row];
      board.style.setProperty("--col", col + "px"); board.style.setProperty("--row", row + "px");
      high = Math.round(Board.foot(places) * row - G);
      if (high <= board.clientHeight + 1) high = 0;
    }
    $("rest").style.height = high + "px"; // so that the board may be scrolled down to the last of them
    const player = playerOf(view), given = { audio: [], hdr: [], infos: [] };
    let playing = null;
    for (const m of shown) {
      if (edit.drag && edit.drag.id === m.id && edit.drag.fresh) continue; // it comes from the list: its place is marked, and it is there once let go
      const box = boxOf(m), [left, top, w, h] = rects.get(m.id), lifted = edit.drag && edit.drag.id === m.id && edit.drag.kind === "move";
      if (!lifted) Object.assign(box.root.style, { left: left + "px", top: top + "px", width: w + "px", height: h + "px" });
      const head = box.head ? (form === "phone" ? 34 : 38) : 0, has = m.kind === player, may = m.kind === "play" ? h >= 128 : m.kind === "picture" && (h >= 330 || form === "phone");
      const over = has && full && m.kind !== "play", long = over ? Math.min(980, w - 24) - 2 : w - 2, low = has ? Transport.tall(may, long) : 0, frame = box.head || m.kind === "play" ? 1 : 0;
      box.root.classList.toggle("framed", Boolean(frame)); box.root.classList.toggle("joined", has && !frame && !over); box.root.classList.toggle("over", over);
      const wide = w - 2 * frame, deep = Math.max(1, h - 2 * frame - head - (over || m.kind === "play" ? 0 : low));
      if (!lifted) Object.assign(box.host.style, { width: wide + "px", height: deep + "px" });
      if (has) playing = [box, long, may]; // over the picture it is no wider than shell.css has it
      const of = KINDS[m.kind][0];
      if (of && !lifted) given[of].push({ id: m.id, kind: m.kind, host: box.host, head: box.head, w: wide, h: deep, module: m });
      else if (of) given[of].push(told[of].find((i) => i.id === m.id) || { id: m.id, kind: m.kind, host: box.host, head: box.head, w: wide, h: deep, module: m });
    }
    if (playing) Transport.place(playing[0].under, playing[1], playing[2]); else Transport.place(null);
    for (const name in given) {
      const items = given[name], p = part(name), old = told[name] || [];
      if (!p || (!denser && items.length === old.length && items.every((i, n) => i.host === old[n].host && i.w === old[n].w && i.h === old[n].h && i.module === old[n].module))) continue;
      told[name] = items;
      p.place(items);
    }
    dropBoxes(new Set(shown.map((m) => m.id))); // once the parts have taken back what they had there
    notice();
  }
  /** The rows a tablet's height is shared among: `deep`, what they were before the lowest module was taken away, so that the others stay as large. */
  const deepOf = (view) => Math.max(Board.foot(view.tablet), view.deep || 0);
  function tallOf(view, m, w) {
    if (view.tall[m.id]) return view.tall[m.id];
    if (m.kind === "play") return Transport.tall(true, w - 2) + 2;
    const p = part(KINDS[m.kind][0]), kind = p && p.modules[m.kind], h = kind ? kind.tall(w, m) : 220, has = playerOf(view) === m.kind;
    return h + (has ? Transport.tall(m.kind === "picture", w - 2) : 0) + (FRAMED[m.kind] ? 36 : 0);
  }
  /** What stands in place of the modules when the view has none. */
  function notice() {
    const view = current(), box = $("notice"), what = view.modules.length ? "" : edit.on ? "blank" : "empty";
    if (box.dataset.what === what + Lang.now()) return;
    box.dataset.what = what + Lang.now(); box.hidden = !what; box.textContent = "";
    if (what === "empty") box.append(el("p", "", T("view_empty")), key("go", "edit", T("edit"), () => startEdit()));
    else if (what) box.append(el("p", "", T("view_blank")));
  }

  // ---- the bar: the views, what plays, what is on the main display
  let filmBox = null, castKey = null;
  function makeBar() {
    bar.textContent = ""; foot.textContent = "";
    filmBox = castKey = null;
    app.classList.toggle("editing", edit.on); app.classList.remove("two-rows");
    if (edit.on) { editBar(); foot.hidden = true; return; }
    const phone = form === "phone", right = el("div", "right"), all = [...views.values()];
    filmBox = el("div", "film");
    castKey = key(phone ? "icon" : "live", "cast", T("main_display"), () => (cast.box ? closeCast() : openCast()));
    if (!phone) castKey.append(el("u"));
    if (alone && (!lent || lent.full)) right.append(key(phone ? "icon" : "line", "less", T("smaller"), () => enlarge(null)));
    right.append(castKey);
    if (!phone) right.append(el("i"));
    right.append(key(phone || innerWidth < 1000 ? "icon" : "", "edit", T("edit"), () => startEdit()), key("icon", "gear", T("settings"), () => (settings.hidden ? openSettings() : closeSettings())));
    if (!phone) right.append(key("icon", full() ? "less" : "full", T(full() ? "leave_full" : "full_screen"), () => (full() ? leaveFull() : enterFull())));
    else if (document.documentElement.requestFullscreen || full()) right.append(key("icon", full() ? "less" : "full", T(full() ? "leave_full" : "full_screen"), () => (full() ? leaveFull() : enterFull())));
    const tabs = el("nav", "tabs"), ICON = { audio: "sound", hdr: "hdr", infos: "info" };
    all.forEach((v, n) => {
      if (v.own && !phone && !all[n - 1].own) tabs.append(el("i"));
      const b = el("button", v.id === at ? "on" : ""); b.type = "button"; b.dataset.view = v.id;
      if (phone) b.innerHTML = Icons.svg(ICON[v.id] || "edit");
      b.append(el("span", "", titleOf(v)));
      if (v.id === at) b.setAttribute("aria-current", "page");
      b.addEventListener("click", () => go(v.id));
      tabs.append(b);
    });
    const plus = el("button", "plus"); plus.type = "button"; plus.innerHTML = Icons.svg("plus"); plus.title = T("new_view"); plus.setAttribute("aria-label", plus.title); plus.addEventListener("click", newView);
    if (phone) plus.append(el("span", "", T("new_short")));
    tabs.append(plus);
    foot.hidden = !phone;
    if (phone) { bar.append(filmBox, right); foot.append(tabs); } else bar.append(tabs, filmBox, right);
    const on = tabs.querySelector(".on");
    if (on && tabs.scrollWidth > tabs.clientWidth) on.scrollIntoView({ block: "nearest", inline: "nearest" });
    showFilm(); showCast();
  }
  function showFilm() {
    const a = audio(), film = a && a.film();
    if (!film) return;
    Awake.plays(film.on && !film.held);
    if (!filmBox) return;
    const said = film.on ? film.title || T("no_title") : T(film.connected ? "idle" : "connecting"), key = JSON.stringify([said, film.picture, film.sound, film.on]);
    if (filmBox.dataset.key === key) { room(); return; }
    filmBox.dataset.key = key; filmBox.textContent = ""; filmBox.classList.toggle("none", !film.on);
    filmBox.append(el("b", "", said));
    filmBox.title = film.on ? said : "";
    if (form !== "phone") for (const each of [film.picture, film.sound]) if (each && film.on) filmBox.append(el("em", "", each));
    room();
  }
  /** What plays stands in the middle of the bar, as much of it as fits between the views and the buttons. */
  function room() {
    if (!filmBox || form === "phone" || !filmBox.parentNode) return;
    const tabs = bar.querySelector(".tabs").getBoundingClientRect(), right = bar.querySelector(".right").getBoundingClientRect(), W = bar.clientWidth;
    const from = tabs.right + 16, to = right.left - 16, half = Math.min(W / 2 - from, to - W / 2);
    filmBox.style.maxWidth = ""; filmBox.classList.remove("bare"); filmBox.hidden = false;
    const wants = filmBox.scrollWidth, centred = wants / 2 <= half;
    if (!centred && wants > to - from) filmBox.classList.add("bare"); // its title only
    const most = Math.max(0, to - from);
    filmBox.style.maxWidth = most + "px"; filmBox.hidden = most < 90;
    const wide = Math.min(filmBox.scrollWidth, most);
    filmBox.style.left = Math.round(centred ? W / 2 - wide / 2 : clamp(W / 2 - wide / 2, from, Math.max(from, to - wide))) + "px";
  }
  function go(id) {
    if (!views.has(id)) return;
    closeCast(); Menus.close();
    if (id === at && !alone) return;
    at = id; alone = lent = null; keep("view", at);
    boardTo(0); makeBar(); layout();
  }
  const boardTo = (top) => { board.scrollTop = top; };
  function enlarge(id) { if (edit.on) return; if (lent) { solo(id); return; } alone = alone === id ? null : id; makeBar(); boardTo(0); layout(); }
  /** One module alone in full screen, from the list after its name; then the view as it was before. */
  function solo(id) {
    if (edit.on) return;
    if (!Page.whole()) {
      lent = { full: full(), alone, top: board.scrollTop }; alone = id; boardTo(0);
      if (lent.full) { makeBar(); layout(); awake(false, true); } else enterFull();
    } else if (lent && lent.full) { const top = asBefore(); makeBar(); layout(); boardTo(top); awake(false, true); } else leaveFull();
  }
  const asBefore = () => { const { top } = lent; alone = lent.alone; lent = null; return top; };
  Page.on("whole", solo);
  // Twice on a module's top: over all of the board, then back.
  let tapped = { id: null, at: 0 };
  board.addEventListener("pointerup", (e) => {
    const box = e.target.closest("#board > .box");
    if (edit.on || !box || e.target.closest("button, input") || e.clientY - box.getBoundingClientRect().top > 38) return;
    const now = performance.now(), id = box.dataset.id;
    if (tapped.id === id && now - tapped.at < 380) { tapped.id = null; if (current().modules.length > 1) enlarge(id); } else tapped = { id, at: now };
  });

  // ---- what is over the video on the main display
  const cast = { box: null, asked: undefined, timer: 0 };
  const FAMILIES = [["tab_audio", ["scene", "heat"]], ["tab_hdr", ["hdr", "wide", "tools", "board"]], ["tab_infos", ["playback"]]];
  const PICTURES = { scene: () => (audio().option("binaural") ? "binaural" : "scene"), heat: () => "heat_fog" + (audio().option("binaural") ? "_binaural" : ""), hdr: () => "hdr", wide: () => "wide", tools: () => "tools", board: () => "board_heat", playback: () => "playback" };
  const shownNow = () => (cast.asked !== undefined ? cast.asked : audio() ? audio().shown().view : null);
  const isOwn = (view) => String(view).startsWith("own-"), ownOf = (view) => views.get(String(view).slice(4)); // "own-" and its id
  const showName = (view) => (isOwn(view) ? (ownOf(view) || { name: T("my_views") }).name : T("show_" + String(view).split("-")[0]));
  function showCast() {
    const view = shownNow(), can = Boolean(audio() && audio().connected());
    if (castKey) {
      castKey.classList.toggle("lit", Boolean(view)); castKey.classList.toggle("off", !can); castKey.classList.toggle("on", Boolean(cast.box));
      const words = view ? showName(view) : T("main_display"), said = castKey.querySelector("span");
      if (said) said.textContent = words;
      castKey.title = T("main_display_under"); castKey.setAttribute("aria-label", T("main_display") + (view ? ", " + showName(view) : ""));
      showFilm();
    }
    if (cast.box) fillCast();
  }
  function ask(view) {
    cast.asked = view; clearTimeout(cast.timer);
    cast.timer = setTimeout(() => { cast.asked = undefined; showCast(); }, 6000);
    Page.post("show", { view }).then((taken) => { if (!taken) { clearTimeout(cast.timer); cast.asked = undefined; showCast(); Page.say(T("no_kodi")); } });
    showCast();
  }
  function fillCast() {
    const view = shownNow(), a = audio(), there = a.shown().views, now = !view || isOwn(view) ? view : String(view).split("-")[0];
    const own = there.filter((v) => isOwn(v) && ownOf(v)), states = JSON.stringify([view, there, own.map((v) => [showName(v), pictures[v.slice(4)]]), a.connected(), a.film().on, a.option("binaural"), Lang.now()]);
    if (cast.box.dataset.key === states) return;
    cast.box.dataset.key = states; cast.box.textContent = "";
    cast.box.append(el("h2", "", T("main_display")), el("p", "", T(a.connected() ? (a.film().on ? "main_display_under" : "main_display_idle") : "no_kodi")));
    for (const [family, names] of [["my_views", own], ...FAMILIES]) {
      const some = names === own ? own : names.filter((name) => there.some((v) => String(v).split("-")[0] === name)), tiles = el("div", "tiles");
      if (!some.length) continue;
      for (const name of some) {
        const b = el("button", name === now ? "on" : ""), picture = el("span"), img = el("img");
        b.type = "button"; img.alt = ""; b.append(picture, showName(name)); b.disabled = !a.film().on;
        const file = names !== own ? "media/menu_" + PICTURES[name]() + ".png" : pictures[name.slice(4)] ? "views/" + name.slice(4) + ".png?" + pictures[name.slice(4)] : "";
        if (file) { img.src = file; picture.append(img); } // one's own may still be on its way
        b.setAttribute("aria-pressed", String(name === now));
        b.addEventListener("click", () => ask(name === now ? null : name));
        tiles.append(b);
      }
      cast.box.append(el("h3", "", T(family)), tiles);
    }
    const end = el("div", "foot"), more = key("", "gear", T("settings"), () => { closeCast(); openSettings("window"); });
    end.append(more);
    if (now) end.append(key("line", "", T("hide"), () => ask(null)));
    cast.box.append(end);
  }
  function openCast() {
    Menus.close(); closeSettings();
    cast.box = el("div", "pop cast"); cast.box.setAttribute("role", "dialog"); cast.box.setAttribute("aria-label", T("main_display"));
    app.append(cast.box);
    showCast();
    const from = castKey.getBoundingClientRect();
    if (form !== "phone") cast.box.style.left = clamp(Math.round(from.left + from.width / 2 - cast.box.offsetWidth / 2), 8, innerWidth - cast.box.offsetWidth - 8) + "px";
  }
  function closeCast() { if (!cast.box) return; cast.box.remove(); cast.box = null; showCast(); }
  document.addEventListener("pointerdown", (e) => { if (cast.box && !cast.box.contains(e.target) && !(castKey && castKey.contains(e.target))) closeCast(); }, true);

  // ---- a view of one's own
  function newView() {
    closeSettings(); closeCast();
    if (mine().length >= MOST) { Page.say(T("views_most"), 4.5); return; }
    const box = el("div", "pop fresh"), name = el("input"), names = [...views.values()].map(titleOf);
    let title = T("my_view");
    for (let n = 2; names.includes(title); n++) title = T("my_view") + " " + n;
    name.type = "text"; name.maxLength = NAME; name.value = title; name.setAttribute("aria-label", T("name"));
    box.append(el("h2", "", T("new_view")), name, el("h3", "", T("start_from")));
    const shut = () => { box.remove(); document.removeEventListener("pointerdown", out, true); document.removeEventListener("keydown", out, true); };
    const ways = el("div", "ways-of"), make = (from) => {
      shut();
      const view = Object.assign({ id: "v" + Date.now().toString(36), name: line(name.value) || title, own: true, menu: true }, from === "copy" ? sane(clone(views.get(at))) : made(from));
      view.modules.splice(MODULES);
      startEdit(view); // it is there once it is saved
    };
    for (const [from, icon, word, under] of [["mix", "edit", "from_mix", "from_mix_under"], ["copy", "strip", "from_copy", "from_copy_under"], ["none", "plus", "from_none", "from_none_under"]]) {
      const b = el("button"); b.type = "button"; b.innerHTML = Icons.svg(icon);
      const said = el("span"); said.append(el("b", "", T(word)), el("small", "", from === "copy" ? T(under, titleOf(views.get(at))) : T(under))); b.append(said);
      b.addEventListener("click", () => make(from)); ways.append(b);
    }
    box.append(ways);
    app.append(box);
    const plus = document.querySelector(".tabs .plus").getBoundingClientRect();
    if (form !== "phone") box.style.left = clamp(Math.round(plus.left - 20), 8, innerWidth - box.offsetWidth - 8) + "px";
    if (matchMedia("(hover: hover)").matches) { name.focus(); name.select(); }
    const out = (e) => { if (e.type === "keydown" ? e.key === "Escape" : !box.contains(e.target)) { shut(); e.stopPropagation(); } };
    document.addEventListener("pointerdown", out, true); document.addEventListener("keydown", out, true);
    name.addEventListener("keydown", (e) => { if (e.key === "Enter") make("mix"); });
  }

  // ---- « Modifier »: the modules moved, made larger or smaller, taken away, others added, all as it will be
  const clone = (view) => JSON.parse(JSON.stringify(view));
  function startEdit(fresh) {
    if (edit.on) return;
    closeSettings(); closeCast(); Menus.close(); alone = lent = null;
    if (fresh) boardTo(0);
    Object.assign(edit, { on: true, fresh: Boolean(fresh), view: fresh || clone(views.get(at)), undo: [], held: null, drag: null, sheet: "list" });
    makeBar(); openLibrary(); layout(); overlays();
  }
  function endEdit(yes) {
    if (!edit.on) return;
    const view = edit.view;
    if (yes) {
      if (view.own) { ready(view, true); unsent.add(view.id); if (edit.fresh) { at = view.id; keep("view", at); } } else changed.add(view.id);
      views.set(view.id, view); saveViews();
    }
    Object.assign(edit, { on: false, view: null, undo: [], held: null, drag: null });
    closeLibrary();
    board.querySelectorAll(".tool, .knob, .size, .spot, .cover").forEach((e) => e.remove());
    board.querySelectorAll(".held").forEach((e) => e.classList.remove("held"));
    if (!views.has(at)) { at = views.has(edit.next) ? edit.next : "audio"; keep("view", at); } // another page took it away meanwhile
    makeBar(); layout();
    if (yes && view.own) send(savedAs(view));
  }
  /** What there is to say of a view just saved: over the video, only what a wide page has at first is there. */
  function savedAs(view) {
    const over = view.modules.filter((m) => m.kind !== "play" && m.kind !== "point"), there = over.filter((m) => view.wide[m.id][1] < 16);
    return T(!view.menu || !there.length ? "view_saved" : there.length < over.length ? "view_saved_cut" : "view_saved_menu");
  }
  const mark = () => { edit.undo.push(clone(edit.view)); if (edit.undo.length > 60) edit.undo.shift(); };
  function undo() { if (!edit.undo.length) return; const { name, menu } = edit.view; edit.view = Object.assign(edit.undo.pop(), edit.view.own ? { name, menu } : {}); after(); }
  function after() { layout(); overlays(); makeBar(); Page.tell("modules"); if (edit.sheet === "list") fillLibrary(); }
  function editBar() {
    const phone = form === "phone", view = edit.view, right = el("div", "right"), low = el("div", "low"); // `low`: a phone's second row, for one's own
    if (view.own) {
      const name = el("input", "name"), before = view.name; name.type = "text"; name.maxLength = NAME; name.value = view.name; name.setAttribute("aria-label", T("name")); name.title = T("rename");
      name.addEventListener("input", () => { view.name = line(name.value) || before; });
      const short = !phone && innerWidth < 860, offer = key(short ? "offer icon" : "offer", short ? "menu" : "", T("in_menu"), () => { view.menu = !view.menu; told(); if (edit.sheet === "list") fillLibrary(); }), turn = el("i", "sw");
      const told = () => { turn.classList.toggle("on", view.menu); offer.setAttribute("aria-checked", String(view.menu)); offer.title = T("in_menu"); };
      offer.setAttribute("role", "switch"); offer.append(turn); told();
      bar.append(name); (phone ? low : bar).append(offer);
    } else {
      bar.append(el("b", "of", titleOf(view)));
      if (!phone && innerWidth >= 1180) bar.append(el("span", "hint", T("edit_hint")));
    }
    const back = key(phone || innerWidth < 1180 ? "icon" : "", "undo", T("undo"), undo); back.disabled = !edit.undo.length;
    const tools = phone && view.own ? low : right;
    tools.append(back);
    if (phone || innerWidth < 900) tools.append(key("icon", "plus", T("add_module"), () => { const side = $("library"); side.classList.toggle("up"); }));
    const icon = phone || innerWidth < 900;
    if (!view.own) right.append(key(icon ? "icon" : "", icon ? "reset" : "", T("original"), () => { mark(); edit.view = Object.assign({ id: view.id }, made(view.id)); after(); }));
    else if (!edit.fresh) {
      const away = key(icon ? "icon" : "", "trash", T("delete_view"), () => {
        if (!away.classList.contains("sure")) { away.classList.add("sure"); away.querySelector("span") ? (away.querySelector("span").textContent = T("sure")) : Page.say(T("sure_again")); setTimeout(() => { if (away.isConnected) { away.classList.remove("sure"); if (away.querySelector("span")) away.querySelector("span").textContent = T("delete_view"); } }, 3500); return; }
        endEdit(false);
        const was = views.get(view.id), order = [...views.keys()], kodi = !unsent.has(view.id); // else only this device has it
        if (!was) return;
        views.delete(view.id); unsent.delete(view.id); at = sending.next = beside(view.id, order); keep("view", at); boardTo(0); saveViews(); makeBar(); layout();
        if (kodi) send(null, was);
      });
      tools.append(away);
    }
    if (!phone) right.append(el("i"));
    right.append(phone ? key("icon", "close", T("cancel"), () => endEdit(false)) : key("line", "", T("cancel"), () => endEdit(false)), key("go", "", T(view.own ? "save" : "done"), () => endEdit(true)));
    bar.append(right);
    if (low.childElementCount) { bar.append(low); app.classList.add("two-rows"); }
  }
  /** Over each module while the view is changed: what holds it and takes it away; on the one held, its knobs. */
  function overlays() {
    if (!edit.on) return;
    for (const [id, box] of boxes) {
      let cover = box.root.querySelector(":scope > .cover");
      if (!cover) {
        cover = el("div", "cover");
        const tool = el("div", "tool"), grip = el("button", "grip"), close = el("button");
        grip.type = close.type = "button"; grip.innerHTML = Icons.svg("grip"); close.innerHTML = Icons.svg("close");
        const module = edit.view.modules.find((m) => m.id === id);
        if (module && module.kind === "rows") { const pen = el("button"); pen.type = "button"; pen.innerHTML = Icons.svg("pen"); pen.dataset.word = "change_rows"; pen.addEventListener("click", () => editRows(id)); tool.append(pen); }
        grip.dataset.word = "move"; close.dataset.word = "remove";
        close.addEventListener("click", () => remove(id));
        tool.append(grip, close);
        for (const side of form === "phone" ? ["d"] : ["lu", "u", "ru", "l", "r", "ld", "d", "rd"]) { const k = el("i", "knob " + side); k.dataset.side = side; cover.append(k); }
        cover.append(tool); box.root.append(cover);
      }
      cover.querySelectorAll("[data-word]").forEach((b) => { b.title = T(b.dataset.word); b.setAttribute("aria-label", b.title); });
      box.root.classList.toggle("held", edit.held === id);
    }
  }
  const EDGE = 9; // how near an edge the mouse takes it
  function sideOf(e, root) {
    const knob = e.target.closest(".knob");
    if (knob) return knob.dataset.side;
    if (e.pointerType !== "mouse" || form === "phone") return "";
    const r = root.getBoundingClientRect();
    return (e.clientX - r.left < EDGE ? "l" : r.right - e.clientX < EDGE ? "r" : "") + (e.clientY - r.top < EDGE ? "u" : r.bottom - e.clientY < EDGE ? "d" : "");
  }
  const CURSORS = { l: "ew-resize", r: "ew-resize", u: "ns-resize", d: "ns-resize", lu: "nwse-resize", rd: "nwse-resize", ru: "nesw-resize", ld: "nesw-resize" };
  board.addEventListener("pointermove", (e) => {
    if (!edit.on || edit.drag || e.pointerType !== "mouse") return;
    const box = e.target.closest("#board > .box"), cover = box && box.querySelector(":scope > .cover");
    if (cover) cover.style.cursor = CURSORS[sideOf(e, box)] || "grab";
  });
  board.addEventListener("pointerdown", (e) => {
    if (!edit.on || e.button > 0) return;
    const root = e.target.closest("#board > .box");
    if (!root) { edit.held = null; overlays(); return; }
    if (e.target.closest(".tool button:not(.grip)")) return;
    const id = root.dataset.id, side = sideOf(e, root), finger = e.pointerType !== "mouse";
    if (edit.held !== id) { edit.held = id; overlays(); }
    if (finger && !side && !e.target.closest(".grip")) return; // a finger elsewhere scrolls the board
    e.preventDefault();
    begin(e, { id, kind: side ? "pull" : "move", side, root });
  });
  /** The pointer's place on the board, in its own pixels. */
  function onBoard(e) { const r = board.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top + board.scrollTop]; }
  function begin(e, drag) {
    const [x, y] = onBoard(e), r = drag.root ? [drag.root.offsetLeft, drag.root.offsetTop, drag.root.offsetWidth, drag.root.offsetHeight] : null;
    Object.assign(drag, { x, y, rect: r, before: clone(edit.view), gone: false, pointer: e.pointerId, target: null, last: e });
    edit.drag = drag;
    const moved = (m) => { if (m.pointerId === drag.pointer) { drag.last = m; follow(m); } };
    const done = (m) => { if (m.pointerId !== drag.pointer) return; stop(); finish(m.type === "pointerup"); };
    const esc = (k) => { if (k.key === "Escape") { k.stopPropagation(); stop(); finish(false); } };
    const stop = () => { clearInterval(drag.timer); removeEventListener("pointermove", moved, true); removeEventListener("pointerup", done, true); removeEventListener("pointercancel", done, true); removeEventListener("keydown", esc, true); };
    addEventListener("pointermove", moved, true); addEventListener("pointerup", done, true); addEventListener("pointercancel", done, true); addEventListener("keydown", esc, true);
    drag.timer = setInterval(() => { // near the board's top or foot, it scrolls
      const b = board.getBoundingClientRect(), at = drag.last.clientY, by = at < b.top + 34 ? -14 : at > b.bottom - 34 ? 14 : 0;
      if (by && drag.gone && board.scrollHeight > board.clientHeight) { board.scrollTop += by; follow(drag.last); }
    }, 24);
  }
  function follow(e) {
    const drag = edit.drag, [x, y] = onBoard(e), dx = x - drag.x, dy = y - drag.y;
    if (!drag.gone) {
      if (Math.hypot(dx, dy) < 4) return;
      drag.gone = true; app.classList.add("dragging"); app.classList.toggle("pulling", drag.kind === "pull");
      if (drag.root) drag.root.classList.add("moving");
    }
    if (form === "phone") { followPhone(drag, x, y, dy); return; }
    const [col, row] = edit.grid, start = drag.before[form], cols = COLS[form], rows = rowsOf();
    let next;
    if (drag.kind === "pull") {
      next = Board.pull(start, drag.id, drag.side, Math.round(dx / col), Math.round(dy / row), cols, rows, leastOf);
    } else {
      const inside = drag.fresh ? over(e) : true;
      if (!inside) next = drag.fresh ? Board.copy(start) : start;
      else {
        const [w, h] = drag.fresh ? drag.size : start[drag.id].slice(2), left = drag.fresh ? x / col - w / 2 : (drag.rect[0] + dx) / col, top = drag.fresh ? y / row - 0.4 : (drag.rect[1] + dy) / row;
        next = Board.move(start, drag.id, [left, top, w, h], [x / col, y / row], cols, rows, leastOf);
      }
      if (drag.root) Object.assign(drag.root.style, { left: drag.rect[0] + dx + "px", top: drag.rect[1] + dy + "px" });
    }
    if (JSON.stringify(next) === JSON.stringify(edit.view[form])) { spot(); return; }
    edit.view[form] = next;
    layout(); spot();
  }
  const within = (e, root) => { const r = root.getBoundingClientRect(); return e.clientX > r.left && e.clientX < r.right && e.clientY > r.top && e.clientY < r.bottom; };
  const over = (e) => within(e, board) && !($("library") && within(e, $("library"))); // on a small page the list lies on it
  /** Where it will be once let go, or how large it is while it is pulled. */
  function spot() {
    const drag = edit.drag, p = drag && drag.gone && edit.view[form] && edit.view[form][drag.id];
    let mark = board.querySelector(":scope > .spot"), size = board.querySelector(":scope > .size");
    if (!p) { if (mark) mark.remove(); if (size) size.remove(); return; }
    const [col, row] = edit.grid, r = [p[0] * col, p[1] * row, p[2] * col - G, p[3] * row - G];
    if (drag.kind === "move") {
      if (!mark) { mark = el("div", "spot"); board.append(mark); }
      Object.assign(mark.style, { left: r[0] + "px", top: r[1] + "px", width: r[2] + "px", height: r[3] + "px" });
    } else if (mark) mark.remove();
    if (!size) { size = el("div", "size"); board.append(size); }
    size.textContent = p[2] + " × " + p[3];
    Object.assign(size.style, { left: r[0] + r[2] / 2 + "px", top: r[1] + 8 + "px" });
  }
  function finish(yes) {
    const drag = edit.drag;
    edit.drag = null;
    app.classList.remove("dragging", "pulling");
    if (drag.chip) drag.chip.remove();
    board.querySelectorAll(":scope > .spot, :scope > .size").forEach((e) => e.remove());
    if (drag.root) drag.root.classList.remove("moving");
    if (!drag.gone) { if (drag.fresh && drag.click) drag.click(); return; }
    const same = JSON.stringify(drag.before) === JSON.stringify(edit.view);
    if (!yes) edit.view = drag.before;
    else if (drag.fresh && form !== "phone" && !over(drag.last)) edit.view = drag.before; // let go beside the board
    else if (!same) { edit.undo.push(drag.before); }
    after();
  }
  // On a phone: up or down among the others; or its height, by its foot.
  function followPhone(drag, x, y, dy) {
    const id = drag.id, all = drag.before.modules;
    if (drag.kind === "pull") { edit.view.tall[id] = clamp(drag.rect[3] + dy, 90, 900); layout(); return; }
    drag.root.style.top = drag.rect[1] + dy + "px";
    const rest = all.filter((m) => m.id !== id), middle = drag.rect[1] + dy + drag.rect[3] / 2;
    let top = 0, n = 0;
    for (const m of rest) { const h = tallOf(edit.view, m, board.clientWidth); if (middle < top + h / 2) break; top += h + G; n++; }
    const order = rest.slice(0, n).concat(all.find((m) => m.id === id), rest.slice(n));
    if (order.map((m) => m.id).join() === edit.view.modules.map((m) => m.id).join()) return;
    edit.view.modules = order; layout();
  }
  function remove(id) {
    mark();
    const view = edit.view, deep = deepOf(view);
    view.modules = view.modules.filter((m) => m.id !== id);
    for (const each of ["wide", "tablet"]) view[each] = Board.without(view[each], id);
    if (view.modules.length && Board.foot(view.tablet) < deep) view.deep = deep; else delete view.deep;
    delete view.tall[id];
    if (edit.held === id) edit.held = null;
    if (edit.sheet === id) openLibrary();
    after();
  }
  function fresh(module) { // with its number, and no other one like it
    const m = JSON.parse(JSON.stringify(module));
    m.id = idOf(m);
    if (m.kind === "rows") { let n = 1; while (edit.view.modules.some((each) => each.id === "rows" + n)) n++; m.id = "rows" + n; }
    return edit.view.modules.some((each) => each.id === m.id) ? null : m;
  }
  const whole = () => edit.view.own && edit.view.modules.length >= MODULES;
  function add(module) {
    const m = fresh(module);
    if (!m) return;
    if (whole()) { Page.say(T("modules_most")); return; }
    mark();
    edit.view.modules.push(m);
    if (form !== "phone") edit.view[form] = Board.add(placesBefore(m.id), m.id, sizeOf(m), COLS[form], rowsOf(), leastOf);
    edit.held = m.id;
    if (form === "phone" || innerWidth < 900) $("library").classList.remove("up");
    after();
    const box = boxes.get(m.id);
    if (box) box.root.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
  const placesBefore = (id) => { const p = edit.view[form]; delete p[id]; return p; };

  // ---- on the right: the modules there are, each added by a click or drawn to its place
  let library = null; // what the part "infos" has of it, closed with it
  const open = { audio: true, hdr: true, infos: false, video: false };
  const LIST = [["audio", "tab_audio", ["scene", "meters", "objects"]], ["hdr", "tab_hdr", ["picture", "wave", "parade", "cie", "vector", "histogram", "time", "point", "facts"]], ["infos", "tab_infos", null], ["video", "playback", ["play"]]];
  function openLibrary() {
    closeLibrary(true);
    edit.sheet = "list";
    let side = $("library");
    if (!side) { side = el("aside", "side"); side.id = "library"; stage.append(side); }
    side.textContent = "";
    side.append(el("h2", "", T("modules")), el("p", "", T(form === "phone" ? "modules_hint_tap" : "modules_hint")), el("div", "list"), el("div", "take-place"));
    fillLibrary();
  }
  function closeLibrary(stay) { if (library) { library.close(); library = null; } const side = $("library"); if (side && !stay) side.remove(); }
  const api = { modules: () => edit.view.modules, add, remove, foot: null };
  function fillLibrary() {
    const side = $("library"), list = side && side.querySelector(".list");
    if (!list) return;
    const there = new Set(edit.view.modules.map((m) => m.id)), offered = edit.view.own && edit.view.menu;
    for (const [family, word, kinds] of LIST) {
      let head = list.querySelector('.fam[data-family="' + family + '"]');
      if (!head) {
        head = el("button", "fam"); head.type = "button"; head.dataset.family = family;
        head.append(el("span", "", T(word)), el("small")); head.insertAdjacentHTML("afterbegin", Icons.svg("down"));
        head.addEventListener("click", () => { open[family] = !open[family]; fillLibrary(); });
        const box = el("div", "items"); box.dataset.family = family;
        list.append(head, box);
      }
      const box = list.querySelector('.items[data-family="' + family + '"]');
      head.classList.toggle("open", open[family]); head.setAttribute("aria-expanded", String(open[family])); box.hidden = !open[family];
      const mine = (m) => (family === "video" ? m.kind === "play" : KINDS[m.kind][0] === family);
      const count = edit.view.modules.filter(mine).length;
      head.querySelector("small").textContent = count ? String(count) : "";
      if (family === "infos") {
        if (open.infos && !library && part("infos")) { api.foot = side.querySelector(".take-place"); library = part("infos").library(box, api); }
        else if (!open.infos && library) { library.close(); library = null; box.textContent = ""; }
        continue;
      }
      if (!open[family]) { box.textContent = ""; continue; }
      const key = kinds.map((k) => k + there.has(k)).join() + offered + Lang.now();
      if (box.dataset.key === key && box.childElementCount) continue;
      box.dataset.key = key; box.textContent = "";
      for (const kind of kinds) {
        const b = el("button", "item" + (there.has(kind) ? " there" : "")), pic = el("span", "pic"), said = el("span"), under = T((kind === "play" || kind === "point") && offered ? "page_only" : "under_" + kind);
        b.type = "button"; b.dataset.module = JSON.stringify({ kind });
        pic.innerHTML = Icons.svg(KINDS[kind][3]); pic.style.setProperty("--n", String(ORDER.indexOf(kind))); pic.classList.toggle("shot", ORDER.includes(kind));
        said.append(el("b", "", nameOf({ kind }))); if (under !== "under_" + kind) said.append(el("small", "", under));
        const mark = el("span", "add"); mark.innerHTML = Icons.svg(there.has(kind) ? "tick" : "plus");
        b.append(pic, said, mark); b.title = T(there.has(kind) ? "remove" : "add_module");
        b.addEventListener("click", () => (edit.view.modules.some((m) => m.id === kind) ? remove(kind) : add({ kind })));
        box.append(b);
      }
    }
  }
  const ORDER = ["scene", "meters", "objects", "picture", "wave", "parade", "cie", "vector", "histogram", "time", "point", "facts", "play"]; // their small pictures, in modules.png
  /** A module of rows chosen by the user: its name, which rows, in what order (infos.js). */
  function editRows(id) {
    const side = $("library"), module = edit.view.modules.find((m) => m.id === id);
    if (!module || !part("infos")) return;
    closeLibrary(true);
    edit.sheet = id; side.textContent = ""; side.classList.add("up");
    const top = el("div", "back"), back = key("icon", "before", T("back"), () => { side.classList.remove("up"); openLibrary(); }), host = el("div", "list");
    top.append(back, el("h2", "", T("change_rows"))); side.append(top, host);
    let first = true;
    library = part("infos").edit(host, module, (next) => {
      if (first) { mark(); first = false; }
      const n = edit.view.modules.findIndex((m) => m.id === id);
      if (n < 0) return;
      edit.view.modules[n] = Object.assign({}, next, { id });
      layout(); overlays(); makeBar();
    });
  }
  // Drawn from the list with the mouse: to its place on the board. A finger adds it by a tap: it scrolls the list otherwise.
  stage.addEventListener("pointerdown", (e) => {
    const from = edit.on && e.pointerType === "mouse" && !e.button && form !== "phone" && e.target.closest("#library [data-module]");
    if (!from || e.target.closest("input")) return;
    const module = JSON.parse(from.dataset.module), m = module.kind === "rows" && !(module.rows || []).length ? null : fresh(module);
    if (!m || whole()) return;
    const drag = { id: m.id, kind: "move", fresh: m, size: null };
    const start = [e.clientX, e.clientY];
    const moved = (x) => {
      if (Math.hypot(x.clientX - start[0], x.clientY - start[1]) < 6) return;
      stop();
      edit.view.modules.push(m);
      drag.size = sizeOf(m);
      begin(x, drag);
      drag.before.modules = drag.before.modules.filter((each) => each.id !== m.id);
      drag.gone = true; app.classList.add("dragging");
      drag.chip = el("div", "chip", nameOf(m)); app.append(drag.chip);
      const at = (y) => { if (drag.chip.isConnected) Object.assign(drag.chip.style, { left: y.clientX + 14 + "px", top: y.clientY + 10 + "px" }); };
      at(x); addEventListener("pointermove", at, true);
      addEventListener("pointerup", () => removeEventListener("pointermove", at, true), { once: true, capture: true });
      const spent = (c) => { c.stopPropagation(); c.preventDefault(); }; // the click that ends it, if the browser gives one, adds nothing more
      addEventListener("click", spent, true);
      addEventListener("pointerup", () => setTimeout(() => removeEventListener("click", spent, true), 0), { once: true, capture: true });
      follow(x);
    };
    const stop = () => { removeEventListener("pointermove", moved, true); removeEventListener("pointerup", stop, true); };
    addEventListener("pointermove", moved, true); addEventListener("pointerup", stop, true);
  });

  // ---- the settings, beside the board: what they change is seen there
  const pages = [...settings.querySelectorAll(".page")].map((p) => p.dataset.page);
  let page = "scene";
  function openSettings(name) {
    closeCast(); Menus.close();
    if (edit.on) return;
    if (name && pages.includes(name)) page = name;
    const was = settings.hidden;
    settings.hidden = false;
    showPage();
    if (was) { layout(); if (form === "phone") see(); }
  }
  function closeSettings() { if (settings.hidden) return; settings.hidden = true; layout(); }
  /** On a phone, the module that the settings change is brought in sight above them. */
  function see() { const box = [...boxes.values()].find((b) => b.root.dataset.kind === "scene"); if (box) boardTo(box.root.offsetTop); }
  function showPage() {
    settings.querySelectorAll(".page").forEach((p) => { p.hidden = p.dataset.page !== page; });
    settings.querySelectorAll(".nav [data-open]").forEach((b) => { const on = b.dataset.open === page; b.classList.toggle("on", on); if (on) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); if (on && settings.clientWidth < 520) b.scrollIntoView({ block: "nearest", inline: "center" }); });
    $("settings-title").textContent = T("set_" + page);
    $("pages").scrollTop = 0;
    if (page === "video") { const host = $("page-video"), hdr = part("hdr"); if (hdr && hdr.settings && !host.dataset.made) { host.dataset.made = "1"; hdr.settings(host); } }
    if (page === "menu") showMenuPage();
    if (page === "versions") showVersions();
  }
  settings.querySelectorAll("[data-open]").forEach((b) => b.addEventListener("click", () => { page = b.dataset.open; if (page === "versions") seen = ""; showPage(); }));
  $("settings-close").addEventListener("click", closeSettings);
  $("settings-close").innerHTML = Icons.svg("close");
  settings.querySelectorAll("[data-icon]").forEach((b) => b.insertAdjacentHTML("afterbegin", Icons.svg(b.dataset.icon)));
  Page.on("settings", (name) => openSettings(name));

  // « Sélecteur de vues »: which views the remote's key offers, and the shape of its pictures
  const MENU = ["scene", "heat", "hdr", "wide", "tools", "board", "playback"];
  function showMenuPage() {
    const host = $("page-menu"), a = audio(), chosen = String(a.option("remote_menu") || "scene").split(" ").filter((n) => n), square = a.option("menu_square");
    host.textContent = "";
    const card = el("div", "card"), note = el("p", "note", T("menu_note"));
    card.append(el("h3", "", T("menu_views")), note);
    for (const name of MENU) {
      const row = el("div", "switch live" + (chosen.includes(name) ? " on" : "")); row.tabIndex = 0; row.setAttribute("role", "switch"); row.setAttribute("aria-checked", String(chosen.includes(name)));
      row.append(el("span", "", showName(name)), el("i"));
      const turn = () => {
        const next = MENU.filter((n) => (n === name ? !chosen.includes(name) : chosen.includes(n))), others = chosen.filter((n) => !MENU.includes(n));
        if (!next.length) { Page.say(T("menu_one")); return; }
        a.ask({ remote_menu: next.concat(others).join(" ") });
      };
      row.addEventListener("click", turn);
      row.addEventListener("keydown", (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); turn(); } });
      card.append(row);
    }
    const shape = el("div", "card"), pick = el("div", "row pick"), seg = el("div", "seg");
    for (const [value, word] of [[false, "rounded"], [true, "square"]]) { const b = el("button", square === value ? "on" : "", T(word)); b.type = "button"; b.addEventListener("click", () => a.ask({ menu_square: value })); seg.append(b); }
    pick.append(seg); shape.append(el("h3", "", T("menu_shape")), pick);
    host.append(card, shape);
  }

  // What each version brought, as the add-on tells it from its own file: a tab for each, the one here now first on show
  let versions = null, seen = "";
  async function showVersions() {
    const host = $("page-versions");
    if (!versions) { try { versions = await (await fetch("versions", { cache: "no-store" })).json(); } catch (e) { versions = null; } }
    host.textContent = "";
    if (!versions || !Array.isArray(versions.versions)) { host.append(el("p", "note", T("no_kodi"))); return; }
    const all = versions.versions, tabs = el("div", "versions"), card = el("div", "card version");
    tabs.setAttribute("role", "tablist"); tabs.setAttribute("aria-label", T("set_versions")); card.id = "version-notes"; card.setAttribute("role", "tabpanel");
    const pick = (version, focus) => {
      const each = all.find((v) => v.version === version) || all.find((v) => v.version === versions.now) || all[0], here = each.version === versions.now;
      seen = each.version;
      for (const b of tabs.children) { const on = b.dataset.version === seen; b.classList.toggle("on", on); b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1; if (on && focus) b.focus(); }
      const head = el("h3", "", each.version);
      if (here) head.append(el("em", "", T("version_now")));
      if (each.date) { const [y, m, d] = String(each.date).split("-").map(Number); head.append(el("small", "", new Date(y, m - 1, d).toLocaleDateString(Lang.now(), { day: "numeric", month: "long", year: "numeric" }))); }
      card.className = "card version" + (here ? " now" : ""); card.textContent = ""; card.append(head);
      for (const part of each.notes || []) { // general, sound, picture, interface, web, fixes: those there are
        const list = el("ul");
        for (const line of part[Lang.now()] || part.en || []) list.append(el("li", "", line));
        card.append(el("h4", "", T("news_" + part.section)), list);
      }
    };
    all.forEach((each, n) => {
      const b = el("button", each.version === versions.now ? "now" : "", each.version); b.type = "button"; b.dataset.version = each.version;
      b.setAttribute("role", "tab"); b.setAttribute("aria-controls", card.id); if (each.version === versions.now) b.title = T("version_now");
      b.addEventListener("click", () => pick(each.version));
      b.addEventListener("keydown", (e) => { const way = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!way) return; e.preventDefault(); e.stopPropagation(); pick(all[(n + way + all.length) % all.length].version, true); });
      tabs.append(b);
    });
    host.append(tabs, card); pick(seen);
  }
  const showVersion = () => { const v = audio() && audio().version(); $("version").textContent = v ? "Spatial Vision " + String(v).split("+")[0] : ""; };

  // ---- full screen: the view alone; the bar comes above it and the play bar over it as the mouse moves or at a touch, then go
  const full = () => app.classList.contains("full");
  const reallyFull = () => document.fullscreenElement || document.webkitFullscreenElement;
  const standalone = () => matchMedia("(display-mode: fullscreen), (display-mode: standalone)").matches || navigator.standalone;
  const wake = { timer: 0, at: 0 };
  /** The bar is there, or not: the modules leave it its room (shell.css), or their names and their keys would be under it. What one
   * has scrolled to stays where it is. */
  function barred(on) {
    if (app.classList.contains("top") === on) return;
    const top = () => board.getBoundingClientRect().top, was = top(), down = board.scrollTop;
    app.classList.toggle("top", on); layout();
    if (down) board.scrollTop = Math.max(0, down + top() - was);
  }
  function awake(touch, top) { // `top`: the bar too
    if (!full()) return;
    app.classList.add("awake"); if (top) barred(true);
    wake.at = performance.now();
    clearTimeout(wake.timer); wake.timer = setTimeout(sleep, touch ? 4000 : 3000);
  }
  function sleep() {
    const busy = cast.box || Menus.shown() || !settings.hidden || edit.on || document.querySelector(".play .held, .pop") || (matchMedia("(hover: hover)").matches && app.querySelector("#bar:hover, .play:hover, #board .head:hover"));
    if (busy) { wake.timer = setTimeout(sleep, 1000); return; }
    app.classList.remove("awake"); barred(false);
  }
  function enterFull() {
    const doc = document.documentElement, asks = doc.requestFullscreen ? () => doc.requestFullscreen({ navigationUI: "hide" }) : doc.webkitRequestFullscreen ? () => doc.webkitRequestFullscreen() : null;
    if (asks && !standalone()) try { const asked = asks(); if (asked && asked.catch) asked.catch(() => {}); } catch (e) { /* as far as it goes */ }
    closeSettings(); closeCast();
    app.classList.add("full"); Awake.full(true); makeBar(); layout(); awake(false, true); Page.tell("full");
    if (!asks && !standalone()) Page.say(T("safari_bar"), 7);
  }
  function leaveFull() {
    app.classList.remove("full", "awake", "top"); Awake.full(false); clearTimeout(wake.timer);
    const top = lent ? asBefore() : -1;
    if (reallyFull()) (document.exitFullscreen || document.webkitExitFullscreen).call(document);
    makeBar(); layout(); Page.tell("full");
    if (top >= 0) boardTo(top);
  }
  for (const kind of ["fullscreenchange", "webkitfullscreenchange"]) document.addEventListener(kind, () => { if (!reallyFull() && full() && !standalone()) leaveFull(); });
  document.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse" && full() && (e.clientY < 5 || performance.now() - wake.at > 200)) awake(false, e.clientY < 5 && !e.buttons); });
  // A finger's tap: on the modules, but not on their names nor on the play bar, the bar comes, or goes if it is there. Once the finger
  // is up and what it touched has had its click, as the modules move then; not for a finger that scrolls or turns the 3D view.
  let tap = null;
  document.addEventListener("pointerdown", (e) => {
    tap = null;
    if (!full()) return;
    const box = e.pointerType !== "mouse" && e.target.closest("#board > .box"), free = box && !e.target.closest(".under, button, input") && e.clientY - box.getBoundingClientRect().top > 45;
    if (free && !edit.on) tap = { id: e.pointerId, x: e.clientX, y: e.clientY };
    awake(e.pointerType !== "mouse", false);
  });
  document.addEventListener("pointerup", (e) => {
    const short = tap && tap.id === e.pointerId && Math.hypot(e.clientX - tap.x, e.clientY - tap.y) < 10, there = app.classList.contains("top");
    tap = null;
    if (short) setTimeout(() => { if (!full() || edit.on) return; if (there) { app.classList.remove("awake"); barred(false); } else awake(true, true); }, 80);
  }, true);
  document.addEventListener("pointercancel", () => { tap = null; }, true);

  // ---- the keyboard, but in a field, a list of the settings, or the speaker window, which has its own keys
  document.addEventListener("keydown", (e) => {
    if (!$("layout").hidden) return;
    const field = e.target.closest && e.target.closest("input, textarea, [role=slider], [role=switch]");
    if (e.key === "Escape") {
      if (Menus.shown()) Menus.close(); else if (cast.box) closeCast(); else if (edit.on) endEdit(false); else if (!settings.hidden) closeSettings(); else if (alone) enlarge(null); else if (full()) leaveFull();
      return;
    }
    if (full()) awake();
    if (e.ctrlKey || e.metaKey) { if (edit.on && e.key.toLowerCase() === "z") { e.preventDefault(); undo(); } return; }
    if (edit.on) { if ((e.key === "Delete" || e.key === "Backspace") && edit.held && !field) { e.preventDefault(); remove(edit.held); } return; }
    if (e.altKey || (field && !(e.target.closest(".track") && e.key.startsWith("Arrow")))) return;
    const act = { " ": () => Transport.pause(), k: () => Transport.pause(), ArrowLeft: () => Transport.jump(-1), ArrowRight: () => Transport.jump(1), ",": () => Transport.step(-1), ".": () => Transport.step(1), f: () => (full() ? leaveFull() : enterFull()), e: () => startEdit() }[e.key];
    if (!act || (e.key === " " && e.target.closest("button"))) return;
    e.preventDefault(); act();
  });

  // ---- off we go
  Page.on("views", takeViews);
  Page.on("film", showFilm);
  Page.on("named", (yes) => app.classList.toggle("named", yes));
  Page.on("film", () => { if (cast.box) fillCast(); showVersion(); });
  Page.on("shown", () => { if (cast.asked !== undefined && audio().shown().view === cast.asked) { clearTimeout(cast.timer); cast.asked = undefined; } showCast(); });
  Page.on("options", () => { showCast(); notice(); if (!settings.hidden && page === "menu") showMenuPage(); Menus.refresh(); });
  Page.on("look", () => { layout(); Menus.refresh(); });
  Page.on("modules", () => { if (form === "phone" && !edit.on) layout(); });
  Lang.onChange(() => { Menus.close(); closeCast(); $("notice").dataset.what = ""; makeBar(); showPage(); layout(); if (edit.on) { openLibrary(); overlays(); } });
  let sized = 0;
  new ResizeObserver(() => { cancelAnimationFrame(sized); sized = requestAnimationFrame(() => { layout(); if (edit.on) overlays(); if (filmBox) room(); }); }).observe(board);
  // Taken to another display, denser or not: nothing else tells, as the page stays as large.
  const denser = () => matchMedia(`(resolution: ${window.devicePixelRatio || 1}dppx)`).addEventListener("change", () => { layout(); if (edit.on) overlays(); denser(); }, { once: true });
  denser();
  app.dataset.form = form;
  if (Awake.comesBack) Awake.comesBack();
  makeBar(); layout(); showVersion();
  Page.tell("begun");
})();
