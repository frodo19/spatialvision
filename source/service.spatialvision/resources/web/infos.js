/* The playback info: the part "infos" of the page (page.js). All that is told of the video comes written, in the page's language
 * (infofacts.Text.page()), once a second: this lays it out and changes what has changed.
 *
 * A module of it is the whole panel ("infos"), one of its five large cells ("cell"), one of its columns ("column") or rows chosen
 * from them ("rows"), known by keys that are the same in every language (SECTIONS). Kodi looks at nothing while no module nor
 * library of it is on the page.
 */
(() => {
  "use strict";
  Object.assign(Lang.WORDS.en, {
    i_name: "Info", i_link: "Connecting to Kodi…", i_wait: "Preparing…", i_none: "Waiting for playback", i_ago: "%d s ago",
    i_whole: "Playback info", i_whole_under: "The full panel", i_large: "Large tiles", i_sections: "Sections", i_all: "All", i_lines: ["%d row", "%d rows"], i_of: "%d of %d selected",
    i_chosen: ["%d row selected", "%d rows selected"], i_add: "Add", i_title: "Name", i_order: "Rows", i_more: "Add rows", i_move: "Drag, or use the arrow keys", i_out: "Remove",
    // As Kodi's texts have them (infofacts.WORDS): for what the video that plays does not have, or without one.
    i_cell_kind: "Picture", i_cell_size: "Resolution", i_cell_sound: "Sound", i_cell_rate: "Video bitrate", i_cell_goes: "Playback",
    i_video: "Video", i_video_codec: "Codec", i_video_decoder: "Decoder", i_video_colours: "Colours", i_video_track: "Track", i_video_aspect: "Aspect ratio", i_video_bars: "Black bars",
    i_video_active: "Active area", i_video_detection: "L5 detection", i_video_deinterlacing: "Deinterlacing",
    i_output: "HDMI output", i_output_mode: "Mode", i_output_signal: "Signal", i_output_transport: "Transport", i_output_eotf: "EOTF and gamut", i_output_vp: "VP mode",
    i_output_raised: "CM v2.9 → v4.0", i_output_module: "Dolby module", i_output_target: "Target luminance",
    i_sound: "Sound", i_sound_content: "Content", i_sound_resolution: "Resolution", i_sound_rate: "Bitrate", i_sound_channels: "Channels", i_sound_way: "Output",
    i_sound_dialogue: "Dialogue", i_sound_dialogue_applied: "Dialogue, applied", i_sound_audio: "Audio", i_sound_subtitles: "Subtitles",
    i_light: "Metadata", i_light_l1: "Picture", i_light_l1_code: "Picture, PQ code", i_light_source: "Source", i_light_source_code: "Source, PQ code", i_light_l6: "Mastering",
    i_light_hdr10: "Mastering", i_light_layers: "Layers", i_light_curve: "Curve", i_light_primaries: "Primaries", i_light_range: "Range",
    i_box: "System", i_box_processor: "Processor", i_box_temperature: "Temperature", i_box_memory: "Memory", i_box_cache: "Cache", i_box_video_queue: "Video queue",
    i_box_video_data: "Video data", i_box_audio_queue: "Audio queue", i_box_audio_data: "Audio data", i_box_shown: "Frames shown",
  });
  Object.assign(Lang.WORDS.fr, {
    i_name: "Infos", i_link: "Connexion à Kodi…", i_wait: "Préparation…", i_none: "En attente d'une vidéo", i_ago: "il y a %d s",
    i_whole: "Infos de lecture", i_whole_under: "Le panneau complet", i_large: "Grandes cases", i_sections: "Sections", i_all: "Tout", i_lines: ["%d ligne", "%d lignes"], i_of: "%d sur %d choisies",
    i_chosen: ["%d ligne choisie", "%d lignes choisies"], i_add: "Ajouter", i_title: "Nom", i_order: "Lignes", i_more: "Ajouter des lignes", i_move: "Glissez, ou utilisez les flèches", i_out: "Retirer",
    i_cell_kind: "Image", i_cell_size: "Définition", i_cell_sound: "Son", i_cell_rate: "Débit vidéo", i_cell_goes: "Lecture",
    i_video: "Vidéo", i_video_codec: "Codec", i_video_decoder: "Décodeur", i_video_colours: "Couleurs", i_video_track: "Piste", i_video_aspect: "Format d'image", i_video_bars: "Bandes noires",
    i_video_active: "Zone active", i_video_detection: "Détection L5", i_video_deinterlacing: "Désentrelacement",
    i_output: "Sortie HDMI", i_output_mode: "Mode", i_output_signal: "Signal", i_output_transport: "Transport", i_output_eotf: "EOTF et gamut", i_output_vp: "Mode VP",
    i_output_raised: "CM v2.9 → v4.0", i_output_module: "Module Dolby", i_output_target: "Luminance cible",
    i_sound: "Son", i_sound_content: "Contenu", i_sound_resolution: "Résolution", i_sound_rate: "Débit", i_sound_channels: "Canaux", i_sound_way: "Sortie",
    i_sound_dialogue: "Dialogues", i_sound_dialogue_applied: "Dialogues, appliqué", i_sound_audio: "Audio", i_sound_subtitles: "Sous-titres",
    i_light: "Métadonnées", i_light_l1: "Image", i_light_l1_code: "Image, code PQ", i_light_source: "Source", i_light_source_code: "Source, code PQ", i_light_l6: "Mastering",
    i_light_hdr10: "Mastering", i_light_layers: "Couches", i_light_curve: "Courbe", i_light_primaries: "Primaires", i_light_range: "Plage",
    i_box: "Système", i_box_processor: "Processeur", i_box_temperature: "Température", i_box_memory: "Mémoire", i_box_cache: "Cache", i_box_video_queue: "File vidéo",
    i_box_video_data: "Données vidéo", i_box_audio_queue: "File son", i_box_audio_data: "Données son", i_box_shown: "Images affichées",
  });
  const T = Lang.t, N = Lang.n;
  const CELLS = ["kind", "size", "sound", "rate", "goes"]; // infofacts.CELLS
  // The columns and all the rows one may have, in infofacts.columns()'s order; the tags some have after their name, and the names that are the same everywhere.
  const SECTIONS = {
    video: ["codec", "decoder", "colours", "track", "aspect", "bars", "active", "detection", "deinterlacing"],
    output: ["mode", "signal", "transport", "eotf", "vs10", "vp", "raised", "module", "target"],
    sound: ["content", "resolution", "rate", "channels", "way", "dialogue", "dialogue_applied", "audio", "subtitles"],
    light: ["l1", "l1_code", "source", "source_code", "l6", "hdr10", "l6_cll", "hdr10_cll", "layers", "curve", "primaries", "range"],
    box: ["processor", "temperature", "memory", "cache", "video_queue", "video_data", "audio_queue", "audio_data", "shown"],
  };
  const TAGS = { "video active": "L5", "light l1": "L1", "light l6": "L6", "light hdr10": "HDR10", "light l6_cll": "L6", "light hdr10_cll": "HDR10" };
  const SAME = { "output vs10": "VS10", "light l6_cll": "MaxCLL · MaxFALL", "light hdr10_cll": "MaxCLL · MaxFALL" };
  const SIGNS = {
    video: '<path d="M7 5v14M17 5v14M2.5 9.5H7M2.5 14.5H7M17 9.5h4.5M17 14.5h4.5"/><rect x="2.5" y="5" width="19" height="14" rx="2.5"/>',
    output: '<rect x="2.5" y="4" width="19" height="13" rx="2"/><path d="M8 20.5h8M12 17v3.5"/>',
    sound: '<path d="M4 9.2v5.6h3.6L12.6 19V5L7.6 9.2zM16 9a4.2 4.2 0 0 1 0 6M18.7 6.3a8 8 0 0 1 0 11.4"/>',
    light: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.6M12 18.9v2.6M2.5 12h2.6M18.9 12h2.6M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8M18.7 5.3l-1.8 1.8M7.1 16.9l-1.8 1.8"/>',
    box: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9.5 2.5V6M14.5 2.5V6M9.5 18v3.5M14.5 18v3.5M2.5 9.5H6M2.5 14.5H6M18 9.5h3.5M18 14.5h3.5"/>',
    turns: '<path d="M2 12H22M14.5 4.5L22 12 14.5 19.5"/>',
    whole: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M9 10v9M15 10v9"/>',
    plus: '<path d="M12 5v14M5 12h14"/>', tick: '<path d="M5 12.5l4.5 4.5L19 7.5"/>', cross: '<path d="M6 6l12 12M18 6L6 18"/>', down: '<path d="M5 9l7 7 7-7"/>',
    grip: '<path d="M9 5v.01M9 12v.01M9 19v.01M15 5v.01M15 12v.01M15 19v.01"/>',
  };

  // ---- how each piece is written
  const safe = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const sign = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true">${SIGNS[name]}</svg>`;
  const tag = (words, kind = "") => `<span class="n-tag ${kind}">${safe(words)}</span>`;
  const meter = (part) => `<span class="n-meter"><u style="width:${part}%"></u></span>`;
  const titled = (name) => name.toLocaleUpperCase(Lang.now()); // not by the style: "ß", and what is read aloud

  /** The last minute of the video's bitrate; `at`: where the mouse or a finger is on it, 0 to 1, or null. */
  function graph(page, at) {
    const all = page.rates, x = (k) => 100 - (all.length - 1 - k) * 100 / page.past, most = 1.12 * Math.max(...all, page.mean), y = (v) => 98 - 92 * v / most;
    if (all.length < 2) return { drawn: "" };
    let spot = all.length - 1, value = null, side = null;
    if (at !== null) spot = Math.min(spot, Math.max(0, Math.round(spot - (1 - at) * page.past)));
    const last = spot === all.length - 1;
    if (!last) { value = all[spot].toLocaleString(Lang.comma() ? "fr" : "en", { minimumFractionDigits: 1, maximumFractionDigits: 1 }); side = T("i_ago", all.length - 1 - spot); }
    const line = all.map((v, k) => (k ? "L" : "M") + x(k).toFixed(2) + " " + y(v).toFixed(2)).join("");
    return { value, side, drawn: `<div class="n-graph"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path class="n-below" d="${line}L100 100L${x(0).toFixed(2)} 100Z"/>`
      + `<path class="n-mean" d="M0 ${page.mean ? y(page.mean).toFixed(2) : 200}H100"/><path class="n-line" d="${line}"/></svg><s style="left:${x(spot).toFixed(2)}%${last ? ";display:none" : ""}"></s><u style="left:${x(spot).toFixed(2)}%;top:${y(all[spot]).toFixed(2)}%"></u></div>` };
  }
  /** `part`: how much smaller its second and its third line are made to have room, if they are. */
  function cell([name, value, unit, under], kind, page, at, part, pick = "") {
    const more = kind === "rate" && page.rates ? graph(page, at) : { drawn: "" };
    let words = kind === "goes" && page.goes ? `<span class="n-dot ${page.goes}"></span>${safe(value)}` : safe(more.value || value);
    if (kind === "kind" && page.becomes) words = `<span>${safe(value)}</span>${sign("turns")}${safe(page.becomes)}`; // what the video is, then what the box makes of it
    else if (kind === "kind" && page.also) words += tag(page.also);
    if (unit) words += `<i>${safe(unit)}</i>`;
    return `<section class="n-cell ${kind}"${part ? ` style="--n-part:${part[0].toFixed(3)};--n-last:${part[1].toFixed(3)}"` : ""}><div><small>${safe(name)}${pick}</small><p class="${kind === "kind" && page.becomes ? "n-turns" : ""}">${words}</p><span>${safe(more.side || under) || "&nbsp;"}</span></div>${more.drawn}</section>`;
  }
  const three = (values) => `<div class="n-three">${values.map((v) => `<b>${safe(v)}</b>`).join("")}</div>`;
  function fact(r, kind = "") {
    let what = "";
    if (r.three) what = three(r.three);
    else {
      if (r.tags) what = r.tags.map(([name, there]) => tag(name, there ? "on" : "off")).join("");
      if (r.cores) what = `<span class="n-cores">${r.cores.map((busy) => `<u><i style="height:${busy}%"></i></u>`).join("")}</span>`;
      if (r.dot !== undefined) what += `<span class="n-dot ${r.dot ? "on" : ""}"></span>`;
      if (r.bar !== undefined) what += meter(r.bar);
      if (r.value) what += `<b>${safe(r.value)}</b>`;
      if (r.more) what += `<i>${safe(r.more)}</i>`;
      what = `<div>${what}</div>`;
    }
    return `<div class="n-fact ${kind}"><span>${safe(r.name)}${r.badge ? tag(r.badge) : ""}</span>${what}</div>`;
  }
  /** Its rows under its name; `cut`: how many before a second column of them. */
  function column(icon, name, rows, heads, cut = 0, pick = "") {
    const head = rows.some((r) => r.three) ? `<span class="n-three">${heads.map((each) => `<span>${safe(each)}</span>`).join("")}</span>` : "";
    return `<section class="n-column ${icon || ""}"${cut ? ` style="--n-cut:${cut}"` : ""}><h2 title="${safe(name)}">${icon ? sign(icon) : ""}<span class="n-name">${safe(titled(name))}</span>${pick}${head}</h2>${rows.map((r, k) => fact(r, cut && k === cut ? "top" : "")).join("")}</section>`;
  }

  // ---- what is chosen of it
  const nameOf = (section, key) => SAME[section + " " + key] || T(`i_${section}_${key}`);
  const known = (rows) => rows.filter(([section, key]) => SECTIONS[section] && SECTIONS[section].includes(key));
  /** That row as this video has it, else its name alone. */
  function rowOf(page, [section, key]) {
    const there = page && page.columns.find(([icon]) => icon === section), found = there && there[2].find((r) => r.key === key);
    return found || { name: nameOf(section, key), badge: TAGS[section + " " + key], more: "–" };
  }
  /** The one section all of those rows are from, or null. */
  const oneOf = (rows) => (rows.length && rows.every(([section]) => section === rows[0][0]) ? rows[0][0] : null);
  const chosenName = (module) => module.name || (oneOf(module.rows || []) ? T("i_" + oneOf(module.rows)) : T("i_name"));

  /** `there` made like `wanted`, by changing only what differs: what moves goes on from where it is. */
  function like(there, wanted) {
    if (there.nodeType !== wanted.nodeType || there.nodeName !== wanted.nodeName) { there.replaceWith(wanted.cloneNode(true)); return; }
    if (there.nodeType !== 1) { if (there.data !== wanted.data) there.data = wanted.data; return; }
    for (const { name, value } of [...wanted.attributes]) if (there.getAttribute(name) !== value) there.setAttribute(name, value);
    for (const { name } of [...there.attributes]) if (!wanted.hasAttribute(name)) there.removeAttribute(name);
    inside(there, wanted);
  }
  function inside(there, wanted) {
    const now = [...there.childNodes], next = [...wanted.childNodes];
    next.forEach((node, k) => { if (now[k]) like(now[k], node); else there.append(node.cloneNode(true)); });
    now.slice(next.length).forEach((node) => node.remove());
  }
  const mould = document.createElement("template");
  const element = (cls) => { const e = document.createElement("div"); e.className = cls; return e; };

  // ---- the modules on show
  const views = new Map(); // by the module's id: {kind, module, host, w, h, root, at, html, size, shrink}
  let told = { state: "link" };
  const page = () => (told.state === "ready" ? told.page : null);
  const within = (v, least, most) => Math.min(most, Math.max(least, v));
  const LEAST = 11; // pixels of the page: rows are not made smaller, they scroll

  /** The whole panel, in as many columns as there is room for: [its class, the size of its words]. Its place was the page's within 8
   * pixels, under a bar: by the same measures. */
  function wholeSize(w, h) {
    const wide = w + 16, tall = h + 70;
    if (wide >= 1280) return ["n-five", within(Math.min(0.0093 * wide, 0.0203 * tall), 12.6, 40)];
    if (wide >= 700) return [(wide >= 1000 ? "n-six" : "n-four") + (h && h < 460 ? " n-low" : ""), within(0.0142 * wide, 14, 16.5)];
    return ["n-one", Math.min(14.6, 14.6 * w / 344)];
  }
  /** A large cell, as large as its words may be: 17 of their size wide, 20 with the graph beside them, 6.6 high; the graph goes under
   * them in a high one. The third line goes before it is too small to be read, and the graph where there is no room for it. */
  function cellSize(w, h, rate) {
    const most = Math.max(20, (Page.whole() ? 0.045 : 0.02) * innerWidth), beside = Math.min(w / (rate ? 20 : 17), h / 6.6), under = rate ? Math.min(w / 13.5, h / 13.2) : 0;
    const best = Math.min(Math.max(beside, under), most);
    if (best >= 10) return [under > beside ? "n-high" : "", best];
    const short = h / 6.6 < Math.min(10, w / 14), u = Math.max(Math.min(beside, 10), Math.min(w / 13.5, h / (short ? 4.9 : 6.6), 11));
    return [(short ? "n-short " : "") + (w / u < 18 ? "n-bare" : ""), u];
  }
  /** Rows under a name, beside each other in two columns where that makes them larger: [how many before the second, the size of its words]. */
  function rowsSize(w, h, rows) {
    const n = Math.max(1, rows.length), cut = Math.ceil(n / 2), high = (many) => h / (3.6 + 1.85 * many), most = innerWidth < 700 ? 15.5 : Math.max(18, (Page.whole() ? 0.022 : 0.0135) * innerWidth);
    const one = Math.min(w / 21, high(n)), two = n > 2 && !rows.some((r) => r.three) ? Math.min(w / 42, high(cut)) : 0;
    const both = two > 1.12 * one, wide = both ? w / 36 : w / 18; // what then does not fit: fit()
    return [both ? cut : 0, Math.min(Math.max(both ? two : one, Math.min(LEAST, wide)), most)];
  }

  /** What makes other words of all of it: a video after another. */
  const film = (its) => (its ? its.cells.slice(0, 3).map((each) => each[1] + each[3]).join() + its.becomes : "");
  function write(view) {
    const its = page(), { kind, module, root } = view, w = view.w - 2, h = view.h - 2;
    const why = T("i_" + (told.state === "ready" ? "wait" : told.state)), word = safe(T("module_menu"));
    const pick = `<button type="button" class="n-pick" aria-haspopup="menu" title="${word}" aria-label="${word}">${sign("down")}</button>`; // after its name; the whole panel's: after its first
    let html, cls, u;
    if (kind === "infos") {
      [cls, u] = wholeSize(view.w, view.h); cls = "n-whole " + (its ? cls : "n-empty");
      html = its ? its.cells.map((each, k) => cell(each, CELLS[k], its, view.at, view.parts[k], k ? "" : pick)).join("") + its.columns.map(([icon, name, rows]) => column(icon, name, rows, its.heads)).join("") : `<p class="n-why">${safe(why)}</p>`;
    } else if (kind === "cell") {
      const k = Math.max(0, CELLS.indexOf(module.cell)), name = CELLS[k];
      [cls, u] = cellSize(w, h, name === "rate"); cls = "n-alone " + cls;
      html = its ? cell(its.cells[k], name, its, view.at, null, pick) : cell([T("i_cell_" + name), "–", "", why], name + " off", {}, null, null, pick);
    } else {
      const chosen = kind === "rows" ? known(module.rows || []) : null, there = its && !chosen ? its.columns.find(([icon]) => icon === module.column) : null;
      const rows = chosen ? chosen.map((each) => rowOf(its, each)) : there ? there[2] : [], icon = chosen ? oneOf(chosen) : module.column;
      let cut; [cut, u] = rowsSize(w, h, rows); cls = "n-alone" + (cut ? " n-two" : "");
      html = column(icon, chosen ? chosenName(module) : there ? there[1] : T("i_" + module.column), rows, its ? its.heads : [], cut, pick);
      if (!rows.length) html += `<p class="n-none">${its ? "–" : safe(why)}</p>`;
    }
    const size = [view.w, view.h, cls, Lang.now(), film(its)].join();
    if (size !== view.size) { // whatever it was made smaller for is gone
      view.size = size; view.shrink = 1; view.u = 0;
      if (view.parts.length) { view.parts = []; write(view); return; }
      root.className = "nfo " + cls;
    }
    if (view.u !== u * view.shrink) { view.u = u * view.shrink; root.style.setProperty("--u", view.u.toFixed(3) + "px"); root.style.setProperty("--n-tall", 0.01 * (view.h + 70) + "px"); }
    if (html === view.html && size === view.fitted) return;
    if (html !== view.html) { view.html = html; mould.innerHTML = html; inside(root, mould.content); }
    view.fitted = size;
    fit(view, u);
  }
  /** Made smaller, as long as it is of that size, if a word has no room: the value beside a long name, a video that becomes another
   * kind. Of the whole panel, only the large cell that needs it. */
  function fit(view, u) {
    const room = (box) => (box.scrollWidth > box.clientWidth + 1 ? box.clientWidth / box.scrollWidth : 1), all = (what) => [...view.root.querySelectorAll(what)].map(room);
    const lines = [all(".n-cell > div > p"), all(".n-cell > div > span")];
    let part = Math.min(1, ...all(".n-fact"));
    if (view.kind !== "infos") part = Math.min(part, ...lines.flat());
    else if (Math.min(1, ...lines.flat()) < 1 && !view.again) {
      for (const k of lines[0].keys()) view.parts[k] = lines.map((line, each) => (line[k] < 1 ? 0.985 * line[k] : 1) * (view.parts[k] ? view.parts[k][each] : 1));
      view.again = true; write(view); view.again = false;
    }
    if (part === 1) return;
    view.shrink *= 0.985 * part; view.u = u * view.shrink; view.root.style.setProperty("--u", view.u.toFixed(3) + "px");
  }

  // The graph, under the mouse or a finger.
  function watch(view) {
    const where = (e) => { const g = e.target.closest && e.target.closest(".n-graph"); if (!g) return null; const r = g.getBoundingClientRect(); return (e.clientX - r.left) / r.width; };
    const move = (at) => { if (at !== view.at) { view.at = at; write(view); } };
    for (const kind of ["pointermove", "pointerdown"]) view.root.addEventListener(kind, (e) => move(where(e)));
    for (const kind of ["pointerleave", "pointercancel"]) view.root.addEventListener(kind, () => move(null));
  }
  function place(items) {
    const left = new Set(views.keys());
    for (const { id, kind, host, w, h, module } of items) {
      let view = views.get(id);
      left.delete(id);
      if (view && (view.kind !== kind || view.host !== host)) { view.root.remove(); view = null; }
      if (!view) {
        view = { kind, host, root: element("nfo"), at: null, html: null, size: "", fitted: "", shrink: 1, parts: [], u: 0 };
        views.set(id, view); host.append(view.root); watch(view);
        view.root.addEventListener("click", (e) => { const b = e.target.closest(".n-pick"); if (b) Menus.open(b, () => [Page.wholeItem(id)]); });
      }
      Object.assign(view, { w, h, module: module || {} });
      write(view);
    }
    for (const id of left) { views.get(id).root.remove(); views.delete(id); }
    need();
  }

  // ---- what Kodi tells: asked for again as soon as it has come, as long as a module or a library shows it, and a little after
  const REST = 5000, BACK = 3000; // milliseconds: until no more is asked for; in which what was shown stays, though Kodi has to look again
  let asking = null, again = false, going = false, needed = false, resting = 0, begun = 0;
  function need() {
    clearTimeout(resting); resting = 0;
    if (views.size || [...shelves].some((each) => each.there())) { needed = true; if (!going) follow(); }
    else if (going) resting = setTimeout(() => { needed = false; if (asking) asking.abort(); }, REST);
  }
  async function follow() {
    going = true; begun = performance.now();
    while (needed) {
      asking = new AbortController();
      const late = setTimeout(() => asking.abort(), 6000);
      try {
        const answer = await fetch(`infos/next?after=${told.number || 0}&lang=${Lang.now()}`, { signal: asking.signal, cache: "no-store" });
        if (!answer.ok) throw new Error(String(answer.status));
        const news = await answer.json();
        if (news.state === "wait" && told.state === "ready" && performance.now() - begun < BACK) told.number = news.number;
        else told = news;
      } catch (e) {
        if (needed && !again) { told = { state: "link" }; show(); await new Promise((go) => setTimeout(go, 1000)); }
      }
      clearTimeout(late); again = false;
      show();
    }
    going = false; asking = null;
  }
  let many = ""; // how many rows each column has: on a phone, its height
  function show() {
    const now = page() ? page().columns.map(([, , rows]) => rows.length).join() : many;
    if (now !== many) { many = now; Page.tell("modules"); }
    for (const view of views.values()) try { write(view); } catch (e) { console.error(e); }
    for (const each of [...shelves]) { if (!each.there()) { shelves.delete(each); need(); } else each.show(); }
  }

  // ---- on a phone, one module under the other: how high each is
  const countOf = (section) => { const its = page(), there = its && its.columns.find(([icon]) => icon === section); return there ? there[2].length : SECTIONS[section] ? SECTIONS[section].length : 1; };
  const rowsHigh = (w, n) => Math.round(Math.min(w / 21, 15.5) * (3.8 + 2.3 * n));
  const modules = {
    infos: { name: () => T("i_whole"), tall: (w) => {
      const [, u] = wholeSize(w, 0);
      return w + 16 >= 700 ? Math.round(0.75 * w) : Math.ceil(4 * (6.9 * u + 8) + Object.keys(SECTIONS).reduce((all, each) => all + (3.3 + 2.2 * countOf(each)) * u + 8, 0));
    } },
    cell: { name: (module) => T("i_cell_" + module.cell), tall: (w) => Math.round(Math.min(112, 0.3 * w)) },
    column: { name: (module) => T("i_" + module.column), tall: (w, module) => rowsHigh(w, module ? countOf(module.column) : 9) },
    rows: { name: chosenName, tall: (w, module) => rowsHigh(w, module && module.rows ? module.rows.length : 5) },
  };

  // ---- the library: what may be put on the board, and one of its modules changed
  const shelves = new Set(); // those that are open
  const kept = { open: new Set(), picks: new Set() }; // of the library: the sections opened, and the rows ticked, as "video codec"
  const ordered = (set) => Object.entries(SECTIONS).flatMap(([section, rows]) => rows.filter((key) => set.has(section + " " + key)).map((key) => [section, key]));
  const valueOf = (r) => (r.three ? r.three.filter(Boolean).join(" · ") : r.tags ? r.tags.filter(([, there]) => there).map(([name]) => name).join(" · ") : [r.value, r.more].filter(Boolean).join(" "));
  const given = (module) => `data-module="${safe(JSON.stringify(module))}"`; // for who has it dragged to its place
  /** The sections, each with its rows to tick. `whole`(section): the button that takes all of it. */
  function sections(open, picks, whole) {
    return Object.entries(SECTIONS).map(([section, rows]) => {
      const many = rows.filter((key) => picks.has(section + " " + key)).length, is = open.has(section);
      return `<div class="n-sec ${is ? "open" : ""}"><div class="n-head"><button type="button" class="n-fold" data-act="open" data-of="${section}" aria-expanded="${is}"><span class="n-arrow">${sign("down")}</span>${sign(section)}`
        + `<span><b>${safe(T("i_" + section))}</b><small>${safe(many ? T("i_of", many, rows.length) : N("i_lines", rows.length))}</small></span></button>${whole(section)}</div>`
        + (is ? `<div class="n-rows">${rows.map((key) => {
          const r = rowOf(page(), [section, key]), on = picks.has(section + " " + key), name = nameOf(section, key), badge = TAGS[section + " " + key];
          return `<button type="button" class="${on ? "on" : ""}" role="checkbox" aria-checked="${on}" data-act="row" data-of="${section} ${key}"><i>${on ? sign("tick") : ""}</i><span>${safe(name)}${badge ? tag(badge) : ""}</span><em>${page() ? safe(valueOf(r)) : ""}</em></button>`;
        }).join("")}</div>` : "") + "</div>";
    }).join("");
  }
  /** One of them, made in `host`: `html` tells what is in it, `act` does what is asked there. Gone with what it is in, or once closed. */
  function shelf(host, cls, html, act, foot) {
    const root = element("nfo-lib " + cls), feet = foot && element("nfo-lib n-foot"), each = {
      busy: false, shown: "", there: () => root.isConnected,
      show() {
        if (each.busy) return;
        const [body, bar = ""] = html(), all = body + bar;
        if (all === each.shown) return;
        each.shown = all;
        for (const [place, words] of feet ? [[root, body], [feet, bar]] : [[root, all]]) { mould.innerHTML = words; inside(place, mould.content); }
        if (feet) feet.hidden = !bar;
      },
    };
    const click = (e) => { const b = e.target.closest("[data-act]"); if (b) { act(b.dataset.act, b.dataset.of, b, each, e); each.show(); } };
    host.append(root); root.addEventListener("click", click);
    if (feet) { foot.append(feet); feet.addEventListener("click", click); }
    shelves.add(each); each.show(); need();
    return { root, each, close() { root.remove(); if (feet) feet.remove(); shelves.delete(each); need(); } };
  }
  function library(host, api) {
    const same = (wanted) => (each) => each.kind === wanted.kind && (each.cell || "") === (wanted.cell || "") && (each.column || "") === (wanted.column || "");
    const there = (wanted) => api.modules().find(same(wanted));
    const turn = (wanted) => { const is = there(wanted); if (is) api.remove(is.id); else api.add(wanted); };
    const button = (cls, wanted, words) => { const is = !!there(wanted); return `<button type="button" class="${cls} ${is ? "on" : ""}" aria-pressed="${is}" data-act="turn" data-of="" ${given(wanted)}>${words(is)}</button>`; };
    const made = shelf(host, "", () => {
      const chosen = ordered(kept.picks);
      return [button("n-item", { kind: "infos" }, (is) => `<span class="n-pic">${sign("whole")}</span><span><b>${safe(T("i_whole"))}</b><small>${safe(T("i_whole_under"))}</small></span><span class="n-add">${sign(is ? "tick" : "plus")}</span>`)
        + `<h3>${safe(T("i_large"))}</h3><div class="n-chips">${CELLS.map((name) => button("", { kind: "cell", cell: name }, (is) => sign(is ? "tick" : "plus") + safe(T("i_cell_" + name)))).join("")}</div>`
        + `<h3>${safe(T("i_sections"))}</h3>` + sections(kept.open, kept.picks, (section) => button("n-all", { kind: "column", column: section }, (is) => sign(is ? "tick" : "plus") + safe(T("i_all")))),
      chosen.length ? `<div class="n-take"><span><b>${safe(N("i_chosen", chosen.length))}</b><small>${safe([...new Set(chosen.map(([section]) => T("i_" + section)))].join(", "))}</small></span>`
        + `<button type="button" data-act="add" data-of="" ${given({ kind: "rows", name: "", rows: chosen })}>${safe(T("i_add"))}</button></div>` : ""];
    }, (what, of, b) => {
      const flip = (set) => { if (!set.delete(of)) set.add(of); };
      if (what === "open") flip(kept.open);
      else if (what === "row") flip(kept.picks);
      else if (what === "turn") turn(JSON.parse(b.dataset.module));
      else if (what === "add") { const chosen = ordered(kept.picks); kept.picks.clear(); api.add({ kind: "rows", name: "", rows: chosen }); }
    }, api.foot);
    return { close: made.close };
  }
  function edit(host, module, change) {
    let mine = { ...module, rows: known(module.rows || []) };
    const open = new Set(), give = (what) => { mine = { ...mine, ...what }; change({ ...mine, rows: mine.rows.map((each) => [...each]) }); };
    const made = shelf(host, "n-edit", () => {
      const alone = oneOf(mine.rows);
      return [`<label><h3>${safe(T("i_title"))}</h3><input type="text" maxlength="40" spellcheck="false" autocomplete="off" placeholder="${safe(chosenName({ ...mine, name: "" }))}"></label><h3>${safe(T("i_order"))}</h3>`
        + `<div class="n-order">${mine.rows.map(([section, key], k) => { const badge = TAGS[section + " " + key];
          return `<div class="n-one-row"><button type="button" class="n-grip" data-k="${k}" title="${safe(T("i_move"))}" aria-label="${safe(nameOf(section, key) + ". " + T("i_move"))}">${sign("grip")}</button><span>${safe(nameOf(section, key))}${badge ? tag(badge) : ""}</span>`
            + `<small>${alone ? "" : safe(T("i_" + section))}</small><button type="button" class="n-out" data-act="out" data-of="${k}" title="${safe(T("i_out"))}" aria-label="${safe(T("i_out") + " " + nameOf(section, key))}"${mine.rows.length > 1 ? "" : " disabled"}>${sign("cross")}</button></div>`; }).join("")}</div>`
        + `<h3>${safe(T("i_more"))}</h3>` + sections(open, new Set(mine.rows.map((each) => each.join(" "))), () => "")];
    }, (what, of) => {
      if (what === "open") { if (!open.delete(of)) open.add(of); }
      else if (what === "out") give({ rows: mine.rows.filter((_, k) => k !== Number(of)) });
      else if (what === "row") {
        const is = mine.rows.some((each) => each.join(" ") === of);
        if (is && mine.rows.length < 2) return; // the last one stays
        give({ rows: is ? mine.rows.filter((each) => each.join(" ") !== of) : [...mine.rows, of.split(" ")] });
      }
    });
    const { root, each } = made, name = root.querySelector("input");
    name.value = mine.name || "";
    name.addEventListener("input", () => give({ name: name.value.trim() }));
    // The order: a row held by its grip goes with the hand, the others make room for it; or the arrows, on the grip.
    const move = (from, to) => { if (to < 0 || to >= mine.rows.length || to === from) return false; const rows = [...mine.rows]; rows.splice(to, 0, ...rows.splice(from, 1)); give({ rows }); return true; };
    root.addEventListener("keydown", (e) => {
      const grip = e.target.closest(".n-grip"), way = { ArrowUp: -1, ArrowDown: 1 }[e.key];
      if (!grip || !way) return;
      e.preventDefault();
      const to = Number(grip.dataset.k) + way;
      if (move(to - way, to)) { each.show(); root.querySelectorAll(".n-grip")[to].focus(); }
    });
    root.addEventListener("pointerdown", (e) => {
      const grip = e.target.closest(".n-grip");
      if (!grip || e.button > 0 || each.busy) return;
      e.preventDefault(); grip.focus({ preventScroll: true });
      const line = grip.parentNode, all = [...line.parentNode.children], from = all.indexOf(line), high = line.offsetHeight, start = e.clientY;
      let to = from;
      each.busy = true; grip.setPointerCapture(e.pointerId); line.classList.add("held"); line.parentNode.classList.add("moving");
      const goes = (now) => {
        const off = within(now.clientY - start, -from * high, (all.length - 1 - from) * high);
        to = Math.round(from + off / high);
        all.forEach((other, k) => { other.style.transform = other === line ? `translateY(${off}px)` : k > from && k <= to ? `translateY(${-high}px)` : k < from && k >= to ? `translateY(${high}px)` : ""; });
      };
      const ends = (last) => {
        for (const [kind, act] of [["pointermove", goes], ["pointerup", ends], ["pointercancel", ends]]) grip.removeEventListener(kind, act);
        line.classList.remove("held"); line.parentNode.classList.remove("moving"); all.forEach((other) => { other.style.transform = ""; });
        each.busy = false; each.shown = "";
        if (last.type === "pointerup") move(from, to);
        each.show();
      };
      for (const [kind, act] of [["pointermove", goes], ["pointerup", ends], ["pointercancel", ends]]) grip.addEventListener(kind, act);
    });
    return { close: made.close };
  }

  Page.on("modules", () => { for (const each of shelves) if (each.there()) each.show(); });
  Lang.onChange(() => { again = true; if (asking) asking.abort(); show(); });
  Page.part("infos", { modules, place, library, edit });
})();