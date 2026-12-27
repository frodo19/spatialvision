/* What the parts of the page have in common, and how they reach one another.
 *
 * There is one page (index.html). shell.js has its bar, its views and their boards of modules, and its settings; it draws no
 * module itself. Those come from the parts, each in a script of its own:
 *
 *   "audio"  app.js      the 3D view of the sound, the level meters, the list of objects; and Kodi's feed, always open
 *   "hdr"    picture.js  the picture and the tools that measure it
 *   "infos"  infos.js    the playback info: whole, one of its large cells, one of its columns, or rows chosen from them
 *
 * A part tells what it is with Page.part(name, {...}):
 *
 *   modules    {kind: {name(module): its name in the language now, tall(w): how high it is on a phone, w wide}}
 *   place      place(items): what the view on show has of them, [{id, kind, host, w, h, module}]: `host` an element of w by h
 *              pixels of the page, empty the first time, the same one as long as its module stays. Told again whenever one
 *              comes, goes or changes size; [] when there is none: the part then asks Kodi for nothing.
 *   settings   settings(host): its page of the settings, if it has one, made in there
 *
 * And with Page.tell(kind, ...) and Page.on(kind, act) they say what changes: "film" what plays or how it goes on (audio),
 * "options" a setting (audio), "shown" what is over the video on the main display (audio), "frames" the pictures around the
 * one shown (hdr), "modules" a module's own name or list (any), "whole" a module asked for in full screen, or back (any), "black" the ground of all its windows (audio): Page.black(),
 * "full" full screen, or no more (shell): Page.full(), "named" whether what plays is told above its picture (hdr).
 */
"use strict";
const Page = (() => {
  const parts = {}, ears = {};
  let saying = 0;
  return {
    part(name, what) { if (what) parts[name] = what; return parts[name]; },
    on(kind, act) { (ears[kind] = ears[kind] || []).push(act); },
    tell(kind, ...what) { for (const act of ears[kind] || []) act(...what); },
    /** Asks Kodi's side for something; whether it was taken. */
    post(path, what) {
      return fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(what) }).then((r) => r.ok, () => false);
    },
    /** Whether the page's windows are black (style.css); "black" tells it has turned (audio). */
    black: () => document.documentElement.classList.contains("black-room"),
    /** Whether the page is in full screen; "full" tells it has turned (shell). */
    full: () => document.getElementById("app").classList.contains("full"),
    /** Whether one module alone has all of the display; and what the list after a module's name has for it: there, then back ("whole", shell). */
    whole: () => { const app = document.getElementById("app").classList; return app.contains("full") && app.contains("single"); },
    wholeItem: (id) => ({ name: Lang.t(Page.whole() ? "leave_full" : "full_screen"), act: () => Page.tell("whole", id) }),
    /** A few words at the bottom of the page, for a while. */
    say(words, seconds = 2.6) {
      const t = document.getElementById("toast");
      t.textContent = words; t.hidden = false;
      clearTimeout(saying); saying = setTimeout(() => { t.hidden = true; }, seconds * 1000);
    },
  };
})();

/* The drawings of the page's buttons, 24 by 24, of one line. */
const Icons = (() => {
  const P = {
    scene: '<path d="M12 3l8 4.5v9L12 21l-8-4.500v-9z"/><path d="M4 7.500l8 4.500 8-4.500M12 12v9"/>', meters: '<path d="M5 20V9M10 20V4M15 20v-8M20 20V7"/>',
    objects: '<circle cx="7" cy="8" r="3"/><circle cx="17" cy="6" r="2"/><circle cx="15" cy="16" r="4"/>',
    play: '<path d="M7 4.500v15l12.500-7.500z"/>', pause: '<rect x="6" y="4.500" width="4.200" height="15" rx="1"/><rect x="13.800" y="4.500" width="4.200" height="15" rx="1"/>',
    prev: '<path d="M17 6l-7 6 7 6M7 6v12"/>', next: '<path d="M7 6l7 6-7 6M17 6v12"/>',
    back: '<path d="M4.500 12a7.500 7.500 0 1 0 2.400-5.500L4.500 8.800M4.500 4.500v4.300h4.300"/><text x="12" y="14.800" text-anchor="middle">10</text>',
    fwd: '<path d="M19.500 12a7.500 7.500 0 1 1-2.400-5.500l2.400 2.300M19.500 4.500v4.300h-4.300"/><text x="12" y="14.800" text-anchor="middle">10</text>',
    cast: '<rect x="3" y="4.500" width="18" height="12.500" rx="2"/><path d="M8.500 20.500h7"/>',
    edit: '<rect x="3.500" y="3.500" width="7.500" height="9" rx="1.500"/><rect x="13" y="3.500" width="7.500" height="5" rx="1.500"/><rect x="3.500" y="14.500" width="7.500" height="6" rx="1.500"/><rect x="13" y="10.500" width="7.500" height="10" rx="1.500"/>',
    gear: '<path d="M19.050 10.110L21.900 10.610L21.900 13.390L19.050 13.890L18.320 15.650L19.990 18.020L18.020 19.990L15.650 18.320L13.890 19.050L13.390 21.900L10.610 21.900L10.110 19.050L8.350 18.320L5.980 19.990L4.010 18.020L5.680 15.650L4.950 13.890L2.100 13.390L2.100 10.610L4.950 10.110L5.680 8.350L4.010 5.980L5.980 4.010L8.350 5.680L10.110 4.950L10.610 2.100L13.390 2.100L13.890 4.950L15.650 5.680L18.020 4.010L19.990 5.980L18.320 8.350Z"/><circle cx="12" cy="12" r="3.300"/>',
    full: '<path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5"/>', less: '<path d="M4 9h5V4M20 9h-5V4M4 15h5v5M20 15h-5v5"/>',
    plus: '<path d="M12 5v14M5 12h14"/>', close: '<path d="M6 6l12 12M18 6L6 18"/>', tick: '<path d="M5 12.500l4.500 4.500L19 7.500"/>', pen: '<path d="M4 20l1-4.500L16.500 4l3.500 3.500L8.500 19z"/>',
    grip: '<path d="M9 5v.01M9 12v.01M9 19v.01M15 5v.01M15 12v.01M15 19v.01" stroke-width="3"/>', down: '<path d="M6 9l6 6 6-6"/>', before: '<path d="M15 5l-7 7 7 7"/>',
    lock: '<rect x="5.500" y="11" width="13" height="9" rx="2"/><path d="M8.500 11V8a3.500 3.500 0 0 1 7 0v3"/>', unlock: '<rect x="5.500" y="11" width="13" height="9" rx="2"/><path d="M8.500 11V8a3.500 3.500 0 0 1 6.700-1.500"/>',
    strip: '<rect x="2.500" y="6" width="19" height="12" rx="1.500"/><path d="M8.800 6v12M15.200 6v12"/>', wave: '<path d="M3 19h18M3 15c2.500 0 3-4 5-4s2.500 3 4 3 2.500-9 4.500-9S19 13 21 13"/>',
    parade: '<path d="M4 18v-6l2-4 1.500 5V18M10 18v-9l2-3 1.500 6v6M16 18v-5l2-5 1.500 4v6"/>', cie: '<path d="M6 19.500C4 12 6.500 4.500 9.500 4.500c4 0 8.500 7 10.500 11z"/>',
    vector: '<circle cx="12" cy="12" r="8.500"/><path d="M12 12l5-4M12 12l-3.500 4.500M12 12l-4-3"/>', histogram: '<path d="M4 19.500h16M6 16.500v-3M9 16.500v-7M12 16.500V5.500M15 16.500v-9M18 16.500v-4"/>',
    time: '<path d="M4 4.500v15h16M7 14l3.500-4 3 2.500L19 7"/>', point: '<circle cx="12" cy="12" r="6"/><path d="M12 3v4M12 17v4M3 12h4M17 12h4"/>',
    reset: '<path d="M4.500 12a7.500 7.500 0 1 0 2.400-5.500L4.500 8.800M4.500 4.500v4.300h4.300"/>', undo: '<path d="M8 5L4 9l4 4M4 9h10a5.500 5.500 0 0 1 0 11h-3"/>',
    speaker: '<rect x="6" y="3" width="12" height="18" rx="2"/><circle cx="12" cy="14" r="3.400"/><path d="M12 7v.01"/>',
    phones: '<path d="M4 15v-2a8 8 0 0 1 16 0v2"/><rect x="3.500" y="14" width="4" height="6.500" rx="1.600"/><rect x="16.500" y="14" width="4" height="6.500" rx="1.600"/>',
    flame: '<path d="M12 21c-3.700 0-6.200-2.500-6.200-5.800 0-4.400 4.400-6 3.900-11.700 3.900 1.700 5.300 4.900 5.300 7.600 1-.4 1.700-1.200 1.900-2.300 1.200 1.500 1.800 3.600 1.800 5.800 0 3.700-2.900 6.400-6.700 6.400z"/>',
    sound: '<path d="M4 10v4h3.500L12 18V6l-4.500 4zM15.500 9.500a3.600 3.600 0 0 1 0 5M18 7a7 7 0 0 1 0 10"/>',
    look: '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="8" cy="18" r="2"/>',
    globe: '<circle cx="12" cy="12" r="8.500"/><path d="M3.500 12h17M12 3.500c5 5 5 12 0 17c-5-5-5-12 0-17"/>',
    hdr: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.600 5.600L7 7M17 17l1.400 1.400M5.600 18.400L7 17M17 7l1.400-1.400"/>',
    info: '<circle cx="12" cy="12" r="8.500"/><path d="M12 11v5M12 8v.01"/>', menu: '<rect x="3.500" y="5" width="17" height="14" rx="2"/><path d="M7 9.500h5M7 12.500h5M7 15.500h5M16.500 9.500v6"/>',
    image: '<rect x="3" y="5" width="18" height="14" rx="1.500"/><path d="M4 16.500l5-5 4 4 2.500-2.500 4.500 4.500"/><circle cx="15.500" cy="9.500" r="1.400"/>', trash: '<path d="M4.500 7h15M9.500 7V4.500h5V7M6.500 7l1 13h9l1-13"/>',
  };
  return { svg: (name) => '<svg class="i" viewBox="0 0 24 24" aria-hidden="true">' + (P[name] || "") + "</svg>" };
})();
