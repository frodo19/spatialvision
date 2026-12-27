/* The page's part "audio" (page.js): the room of the TV, in true 3D, turned with a finger, the level meters, the list of
 * the objects; the feed that tells them, and Kodi's settings in its words.
 *
 * The add-on tells this page, several times a second and a little ahead of the film, where all is
 * (see web.py). The page keeps a clock in step with the box, and draws each moment when its time
 * comes, with what is in between. Nothing comes from the internet: all is drawn here.
 */
"use strict";
(function () {
  // The page's own words in the language of this device (lang.js); Kodi's come in both from Kodi (localize).
  const T = Lang.t, TN = Lang.n;
  // As a part of the page (at the end): the modules on show, and what is written over each.
  const placed = new Map(); // kind -> its item in the view on show
  const heads = {}; // kind -> what is written in its head, made once
  // ---- the room, as scene.py has it; its height and what stands at ear height, those of the room drawn
  // (useRoom, below)
  const DEPTH = 1.25, LOOK_Z = 0.30, DISTANCE = 6.0, FOCAL = 1060;
  let HEIGHT = 0.95, BASE = null, FLOATING = false;
  // Where the room's walls and ceiling are drawn (« Position », scene.room_told's "walls"): half
  // its width, half its depth, its height. "tight" (« Dans les murs »): through the speakers' middles, [1, DEPTH,
  // HEIGHT]; "wide" (« Contre les murs »): the walls half a cube and a little beyond them (MARGIN), the ceiling
  // where it is in "tight"; "raised" (« Dans la pièce »): the ceiling as far above them too. The speakers and
  // objects are where they are in each.
  const MARGIN = 0.085; // scene._MARGINS["wide"] and ["raised"], for a frame told without its walls
  let WALLS = [1, DEPTH, HEIGHT];
  const UNIT = FOCAL / DISTANCE; // panel pixels a room unit takes at its centre, on the TV
  const SILENT = -70, EAR = 0.02, STEM_LIGHT = 0.31, SHADOW_LIGHT = 0.56;
  // « Pieds des enceintes » (scene.STANDS): in the high room, under each speaker at ear height, "dark" (a thin round
  // bar, STAND_WIDTH of the width of the shadow one up high has, darker at its sides, as the TV's stand.png), "light"
  // (as below one up high) or "none"; on a flat round base, of which the walls leave a half or a quarter (scene.BASE_ROUND,
  // BASE_THICK, BASE_RIM; tools/make_bases.py: how wide its rim is, and how much of its grey its side and its top have)
  const STANDS = ["dark", "light", "none"], STAND_WIDTH = 0.16;
  const STAND_EDGE = [34, 37, 44], STAND_MIDDLE = [86, 93, 108];
  const BASE_ROUND = 0.062, BASE_THICK = 0.012, BASE_RIM = { dark: [104, 112, 130], light: [150, 156, 165] };
  const RIM_WIDE = 0.0065, BASE_SIDE = 0.38, BASE_TOP = 0.70;
  // A line down to the floor stays that far from a wall, and a dark stand's bar: no side of it is in it or beyond
  // (scene.foot)
  const LINE_IN = 0.014, STAND_IN = 0.0175;
  // « Enceintes au repos » shown (scene.REST): a cube's grey while nothing is heard of it, and how opaque it
  // is; of glass, its front only, an empty cube that the sound fills
  const REST = { glass: [[158, 166, 180], 0.85], solid: [[96, 102, 114], 1] }, REST_EDGES = 0.55; // a glass subwoofer's
  const CUBES = { glass: { half: 0.075, ball: 31 }, solid: { half: 0.075, ball: 34 } }; // scene.CUBES
  // The listener's speakers, as the add-on tells them (info.layout, see viewer._layout_info): their
  // names, places as the room shows them, kinds, the meters' order (a number of null: the one meter of
  // all subwoofers, the level of the first) and which are subwoofers. The volumes of the moments ("s")
  // are in the order of the names. Without it, today's 7.1.4 (scene.STANDARD), its meters as today.
  const STANDARD = {
    text: "7.1.4", names: ["Lrs", "Ls", "L", "Rrs", "Rs", "R", "C", "Ltr", "Ltf", "Rtr", "Rtf", "Sfr"],
    places: [[-1, -1, 0], [-1, 0, 0], [-1, 1, 0], [1, -1, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
      [-0.6, -0.6, 1], [-0.6, 0.6, 1], [0.6, -0.6, 1], [0.6, 0.6, 1], [0.5, 1, 0]],
    kinds: ["floor", "floor", "floor", "floor", "floor", "floor", "floor", "top", "top", "top", "top", "sub"],
    meters: [["L", 2], ["C", 6], ["R", 5], ["LFE", null], ["Ls", 1], ["Rs", 4], ["Lrs", 0], ["Rrs", 3],
      ["Ltf", 8], ["Rtf", 10], ["Ltr", 7], ["Rtr", 9]],
    subs: [11],
  };
  function layoutOf(info) {
    const told = info && info.layout, names = told && (told.names || told.things);
    if (!told || !Array.isArray(names) || !Array.isArray(told.places) || told.places.length !== names.length) return STANDARD;
    const kinds = told.kinds || names.map((name) => (name[0] === "S" ? "sub" : "floor"));
    return { text: told.text || "", names, places: told.places, kinds, meters: told.meters || [],
      subs: told.subs || kinds.map((kind, n) => (kind === "sub" ? n : -1)).filter((n) => n >= 0) };
  }
  const SEAT_HIDES = { sofa: 0.3 }; // scene.SEAT_HIDES: from that y on, what is below a speaker is behind the seat
  const DARK = [44, 140, 72], GREEN = [120, 255, 110], YELLOW = [255, 214, 60], RED = [255, 64, 48];
  // How the speakers light up, and the objects' colours from ear height to the ceiling: as made, or the
  // colours chosen in Kodi's "Apparence de la scène" (info.loudness, info.balls; colourwindow.py).
  const LOUDNESS_MADE = [[SILENT, 0.15, DARK], [-44, 0.42, DARK], [-32, 0.82, GREEN], [-18, 0.92, YELLOW], [-6, 1.0, RED]];
  const BALLS_MADE = [[64, 196, 255], [255, 170, 48]];
  let LOUDNESS = LOUDNESS_MADE, BALLS = BALLS_MADE, LAYERS = {}; // the last: the binaural view's colours (colours.layers())
  function blend(colours, part) { // that far along them, 0 to 1, each blended into the next
    if (colours.length === 1) return colours[0].slice();
    const at = clamp(part, 0, 1) * (colours.length - 1), k = Math.min(Math.floor(at), colours.length - 2);
    return mix(colours[k], colours[k + 1], at - k);
  }
  const isColour = (c) => Array.isArray(c) && c.length === 3 && c.every((v) => typeof v === "number");
  // Kodi's settings that a page shows and changes (web.OPTIONS): as Kodi last told them, over them those just
  // asked for here, until Kodi tells them too. What never changes of them comes with the speakers' words
  // (web.options_fixed): Kodi's words, the colours one may choose, the rooms.
  const opt = { told: null, asked: {}, turn: {}, turns: 0 };
  const option = (name) => (name in opt.asked ? opt.asked[name] : opt.told ? opt.told[name] : undefined);
  const optionsFixed = () => (opt.told && net.speakers && net.speakers.words && net.speakers.options) || null;
  // « Couleur d'accentuation » (the setting accent, 0 to 3): style.css colours what is chosen by data-accent,
  // kept on this device too, so that the page opens in it (index.html) before Kodi has told it.
  const ACCENTS = ["indigo", "graphite", "bordeaux", "bleu-roi"];
  function applyAccent() {
    const k = option("accent");
    if (typeof k !== "number") return;
    const name = ACCENTS[k] || ACCENTS[0];
    if (document.documentElement.dataset.accent === name) return;
    document.documentElement.dataset.accent = name;
    try { localStorage.setItem("spatialvision.accent", name); } catch (e) { /* private browsing: Indigo next time */ }
  }
  const accentRgb = () => getComputedStyle(document.documentElement).getPropertyValue("--accent-rgb").split(",").map(Number);
  /** "custom;9,1": [whether one's own colours are wanted, their numbers]; "5,3,1,0" the same without the word. */
  function coloursOf(text) {
    const [mode, rest] = String(text || "").includes(";") ? String(text).split(";") : ["custom", String(text || "")];
    return [mode === "custom", rest.split(",").filter((n) => n !== "").map(Number)];
  }
  // One's own colours along the stops made, as colours.loudness() and colours.heat_palette() have them.
  const shaded = (c, shade) => c.map((v) => Math.round(v * shade));
  function ownLoudness(rgbs, stops) {
    const heard = stops.length - 1;
    return stops.map((s, k) => [s[0], s[1], shaded(blend(rgbs, Math.max(0, k - 1) / Math.max(1, heard - 1)), k <= 1 ? 0.5 : 1)]);
  }
  const ownPalette = (rgbs, stops) => stops.map((s, k) => {
    const part = k / (stops.length - 1);
    return [s[0], s[1], shaded(blend(rgbs, part), Math.min(1, 0.45 + 1.375 * part))];
  });
  /** What the film's news say of the look, with the settings as they are now over it: they come first, also
   * when no film plays. Whether only the objects are shown stays the viewer's word: it depends on the film. */
  function lookOf(info) {
    const fixed = optionsFixed();
    if (!fixed) return info;
    const look = Object.assign({}, info), known = (name, kind) => typeof option(name) === kind;
    const rgbs = (chosen) => chosen.map((n) => fixed.colours[n] && fixed.colours[n][0]).filter(isColour);
    if (known("seat", "number")) look.seat_kind = fixed.seats[option("seat")] || fixed.seats[0];
    if (known("seat_opacity", "number")) look.seat = Math.max(1, option("seat_opacity")) / 100;
    if (known("screen", "boolean")) look.screen = option("screen") ? Math.max(1, option("screen_opacity") || 100) / 100 : 0;
    if (known("object_marks", "number")) look.marks = ["none", "moving", "all"][option("object_marks")] || "moving";
    if (known("speaker_stands", "number")) look.stands = STANDS[option("speaker_stands")] || STANDS[0];
    if (known("room", "number")) { // rooms[room][room_frame], in the order of fixed.frames; a room alone from an add-on before them
      const each = fixed.rooms[option("room")] || fixed.rooms[0], frame = known("room_frame", "number") ? option("room_frame") : 0;
      // with the speakers as the TV has them: "tall" with « Height alignée » (scene.room_tall)
      look.room = tallRoom(Array.isArray(each) ? each[frame] || each[0] : each, Boolean(info.room && info.room.tall));
    }
    if (opt.asked.only_objects === false) look.alone = false;
    if (known("speakers_always", "boolean")) look.always = option("speakers_always");
    if (known("object_sizes", "boolean")) look.sizes = option("object_sizes");
    if (known("binaural", "boolean") && typeof Dome !== "undefined") {
      look.binaural = option("binaural") ? { view: Object.keys(Dome.VIEWS)[option("binaural_view")] || "centre",
        look: Dome.LOOKS[option("binaural_look")] || Dome.LOOK, listener: option("binaural_listener") / 100, headphones: option("binaural_headphones") !== false } : null;
    }
    if (known("ball_colours", "string")) {
      const [own, chosen] = coloursOf(option("ball_colours")), colours = rgbs(chosen);
      look.balls = own && colours.length ? colours : fixed.balls;
    }
    if (known("speaker_colours", "string")) {
      const [own, chosen] = coloursOf(option("speaker_colours")), colours = rgbs(chosen);
      look.loudness = own && colours.length > 1 ? ownLoudness(colours, fixed.loudness) : fixed.loudness;
    }
    if (look.binaural && known("binaural_base_colours", "string")) { // colours.layers()
      const own = (key, least = 2) => { const [custom, chosen] = coloursOf(option(key)), colours = rgbs(chosen); return custom && colours.length >= least ? ownLoudness(colours, fixed.loudness) : null; };
      const high = own("binaural_height_colours");
      look.binaural = Object.assign({}, look.binaural, { layers: { base: own("binaural_base_colours") || look.loudness, bass: own("binaural_bass_colours", 1) || look.loudness,
        phones: own("binaural_headphone_colours") || look.loudness, height: high ? high.map((s) => [s[0], s[2]]) : fixed.heights } });
    }
    if (known("heat_custom", "string")) {
      const colours = rgbs(coloursOf(option("heat_custom"))[1]);
      if (colours.length > 1) look.heat = Object.assign({}, info.heat, { custom: ownPalette(colours, fixed.heat) });
    }
    return look;
  }
  /** The news of the film, or while none plays those of the last one with the speakers as the settings have them
   * now: that film was played with those of its time, and before any film there is no news at all. */
  function newsNow() {
    const info = net.info || {}, set = net.speakers;
    if (!net.idle || !set || !set.layout) return info;
    const { style, marks, wave, room } = set.now;
    return Object.assign({}, info, { layout: option("binaural") ? null : set.layout, room, cubes: CUBES[style] ? style : info.cubes,
      lines: marks, wave: wave !== false, bass: true }); // all the subwoofers there are, unlit
  }
  let lookNow = {}; // the news with the settings over them, made again whenever either changes
  function takeLook() {
    lookNow = lookOf(newsNow());
    takeColours(lookNow);
  }
  let loudAge = 0; // how often that came: the levels that stand still take the new colours too
  function takeColours(info) {
    const balls = info && info.balls, { base, bass, phones, height } = (info && info.binaural && info.binaural.layers) || {};
    const along = (loud) => (Array.isArray(loud) && loud.length === LOUDNESS_MADE.length && loud.every((s) => Array.isArray(s) && isColour(s[2]))
      ? loud.map((s, k) => [k ? s[0] : SILENT, s[1], s[2]]) : null);
    BALLS = Array.isArray(balls) && balls.length && balls.every(isColour) ? balls : BALLS_MADE;
    LOUDNESS = along(info && info.loudness) || LOUDNESS_MADE; loudAge++;
    LAYERS = { base: along(base) || LOUDNESS, bass: along(bass) || LOUDNESS, phones: along(phones) || LOUDNESS,
      height: Array.isArray(height) && height.length > 1 && height.every((s) => Array.isArray(s) && isColour(s[1])) ? height : undefined };
    const custom = info && info.heat && info.heat.custom;
    if (typeof Heat !== "undefined" && Array.isArray(custom) && custom.length >= 2 && custom.every((s) => Array.isArray(s) && isColour(s[2]))) {
      if (JSON.stringify(Heat.COLOURS.custom) !== JSON.stringify(custom)) { Heat.COLOURS.custom = custom; stepLooks.clear(); }
    }
  }
  const GREY = [214, 222, 235];
  const BACKGROUNDS = { usual: "#111317", black: "#000" };
  // dB shown left of the meters, whose foot is where an object or a speaker starts to be seen in the room
  // (SILENT): whatever the room shows has its bar.
  const LEVELS = [0, -10, -20, -30, -40, -50, -60, -70], FOOT = -70;
  // Where one looks from: (turn, how far from above). The TV's own first: that of the frame drawn (CAMERAS,
  // the room's "camera" as Kodi tells it; useRoom).
  const CAMERAS = { tight: [-0.25, 0.34], wide: [-0.13, 0.34], raised: [-0.25, 0.34] }; // scene._CAMERAS
  const VIEWS = { tv: CAMERAS.tight.slice(), face: [0, 0.34], top: [0, Math.PI / 2], side: [-Math.PI / 2, 0.12] };
  const QUERY = new URLSearchParams(location.search);
  const LEAD = Number(QUERY.get("lead") || 0.03); // seconds from drawing to being seen

  const $ = (id) => document.getElementById(id);
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const mix = (a, b, t) => a.map((v, k) => Math.round(v + (b[k] - v) * t));
  const OPAQUE = Array.from({ length: 1001 }, (_, k) => (k / 1000).toFixed(3) + ")"); // written once: some 500 colours are asked for at every frame
  const rgba = (c, a) => "rgba(" + Math.round(c[0]) + "," + Math.round(c[1]) + "," + Math.round(c[2]) + "," + (a >= 0 && a <= 1 ? OPAQUE[Math.round(1000 * a)] : a.toFixed(3) + ")");
  const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

  const heard = (db) => lightOf(LOUDNESS, db); // of a speaker
  function lightOf(stops, db) {
    if (db == null || db <= SILENT) return [0, stops[0][2]];
    let k = 0;
    while (k < stops.length - 2 && db > stops[k + 1][0]) k++;
    const [low, faint, dull] = stops[k], [high, strong, bright] = stops[k + 1];
    const part = Math.min(1, (db - low) / (high - low));
    return [faint + (strong - faint) * part, mix(dull, bright, part)];
  }
  const tint = (z) => blend(BALLS, z);
  // A speaker's place, as the room drawn has it (scene.stood): on a wall up high, as high as fits under the
  // ceiling; where that is above the speakers' places ("raised", "tall"), as high as those on the ceiling.
  const onWall = (z) => z > 0.9 && z < 1; // scene.WALL_TOP
  const stood = ([x, y, z]) => [x, y, onWall(z) && WALLS[2] > HEIGHT + 1e-6 ? 1 : z];
  // The height an object at the ceiling is shown at, the least there is of it (scene.Layout.peak)
  const peakOf = (layout) => Math.min(1, ...layout.places.map((p) => stood(p)[2]).filter(onWall));
  function world(x, y, z, half, grounded) { // where it is drawn, its middle: what is at ear height stands on the floor
    // In the high room, at the head's height; a subwoofer (grounded) on the floor in every room (scene.lifted).
    const lift = BASE === null || grounded ? half / HEIGHT : BASE;
    return [x, y * DEPTH, (lift + (1 - lift) * z) * HEIGHT];
  }
  // ---- the room drawn, Kodi's « Hauteur » (scene.ROOMS), as the add-on tells it (scene.room_told:
  // info.room, and speakers.now.room for the speaker layout window). "classic"; "listening", the same room,
  // the armchair and the sofa sunk under the floor until the listener's head is at the speakers' level;
  // "high", a taller room whose speakers at ear height are up in the air, at the head's height (BASE),
  // each object with its line to the floor. In its frame, Kodi's « Position » (scene.FRAMES): its walls
  // (WALLS). Without it, the classic room in the first frame, as the settings have it at first.
  const FRAMES = ["tight", "wide", "raised"]; // scene.FRAMES
  const CLASSIC = { name: "classic", frame: FRAMES[0], height: 0.95, base: null, floating: false, sink: 0, fade: 0.12, floor: 0, ear: 0.323,
    walls: WALLS.slice(), camera: CAMERAS[FRAMES[0]].slice(), tall: false };
  let ROOM = CLASSIC, roomKey = JSON.stringify(CLASSIC);
  function roomOf(told) {
    if (!told || typeof told !== "object") return CLASSIC;
    const number = (v, low, high, or) => (typeof v === "number" && isFinite(v) && v >= low && v <= high ? v : or);
    const base = number(told.base, 0.01, 0.99, null), height = number(told.height, 0.5, 3, CLASSIC.height);
    // Told without a frame: an add-on from before them, whose walls were through the speakers.
    const frame = FRAMES.includes(told.frame) ? told.frame : "tight", w = told.walls;
    const walls = Array.isArray(w) && w.length === 3 && w.every((v) => typeof v === "number" && isFinite(v)) && w[0] >= 0.9 && w[0] <= 3
      && w[1] >= 1 && w[1] <= 4 && w[2] >= height - 0.01 && w[2] <= 2 * height + 1 ? w.slice()
      : frame === "wide" ? [1 + MARGIN, DEPTH + MARGIN, height] : frame === "raised" ? [1 + MARGIN, DEPTH + MARGIN, height + MARGIN]
        : [1, DEPTH, height];
    // Through the speakers, the very numbers the room was drawn with before the frames.
    const same = (v, to) => (Math.abs(v - to) < 1e-6 ? to : v);
    // Seen from: as told, else the frame's own (an add-on from before the cameras of the frames)
    const c = told.camera, camera = Array.isArray(c) && c.length === 2 && c.every((v) => typeof v === "number" && isFinite(v))
      && Math.abs(c[0]) <= Math.PI && c[1] > 0 && c[1] < Math.PI / 2 ? c.slice() : CAMERAS[frame].slice();
    return { name: typeof told.name === "string" && told.name ? told.name : CLASSIC.name, frame, height,
      base, floating: base !== null && told.floating !== false, sink: number(told.sink, 0, 1, 0), fade: number(told.fade, 0.01, 1, CLASSIC.fade),
      floor: number(told.floor, 0, 1, 0), ear: number(told.ear, 0, 3, CLASSIC.ear),
      walls: [same(walls[0], 1), same(walls[1], DEPTH), same(walls[2], height)], camera,
      tall: frame === "wide" && told.tall === true }; // its ceiling higher, with « Height alignée » (scene.room_tall)
  }
  /** The room `told`, "tall" or not: in "wide", its ceiling as far above the speakers' as its walls are beyond theirs. */
  function tallRoom(told, tall) {
    if (!told || told.frame !== "wide" || !Array.isArray(told.walls) || told.walls.length !== 3) return told;
    if (Boolean(told.tall) === tall) return told;
    const w = told.walls, raise = tall ? w[0] - 1 : 0;
    return Object.assign({}, told, { tall, walls: [w[0], w[1], Math.round((told.height + raise) * 1e5) / 1e5] });
  }
  /** That room drawn from now on; what was worked out for another is worked out again. */
  function useRoom(told) {
    const r = roomOf(told), key = JSON.stringify(r);
    if (key === roomKey) return;
    ROOM = r; roomKey = key;
    HEIGHT = r.height; BASE = r.base; FLOATING = r.floating; WALLS = r.walls;
    frame();
    heatRun.map = heatRun.places = null;
    roomLayer.key = ""; layoutView.room.key = ""; seat.key = "";
  }
  // The binaural view in place of the room (« Vue binaurale », dome.js): {view, look, listener}, null for the room
  const domeNow = () => (typeof Dome !== "undefined" && lookNow.binaural) || null;
  /** The views of what is shown, the room or the binaural view, the first of them the TV's own angle; seen from one, the page goes there. */
  function useHome() {
    const dome = domeNow(), all = Dome.VIEWS, was = VIEWS[cam.view];
    Object.assign(VIEWS, dome ? { tv: dome.view === "side" ? all.side : all.centre, face: all.front, top: all.top, side: all.profile }
      : { tv: ROOM.camera.slice(), face: [0, 0.34], top: [0, Math.PI / 2], side: [-Math.PI / 2, 0.12] });
    const home = VIEWS[cam.view];
    if (home && (home[0] !== was[0] || home[1] !== was[1])) cam.glide = { start: performance.now(), from: [cam.yaw, cam.pitch, cam.zoom], to: [home[0], home[1], 1] };
  }
  // The page's room: as the viewer tells it, else as the settings have it (while no film plays).
  const pageRoom = () => lookNow.room || (net.speakers && net.speakers.now && net.speakers.now.room) || null;

  // ---- what the add-on tells
  const net = { connected: false, version: null, era: null, idle: true, info: {}, clock: null, moments: [], samples: [],
    objects: false, source: null, want: "", // whether the film has objects; the events, and the heat maps asked with them
    speakers: null, // what the speaker layout window needs, as Kodi tells it (web.speakers_told)
    play: null, shown: null }; // the video that plays, whatever its sound is; what is over it on the main display

  function serverNow() {
    if (!net.samples.length) return null;
    const best = net.samples.reduce((a, b) => (b.rtt < a.rtt ? b : a));
    return performance.now() / 1000 + best.offset;
  }
  async function keepTime(count) {
    for (let k = 0; k < count; k++) {
      try {
        const t0 = performance.now();
        const answer = await (await fetch("clock", { cache: "no-store" })).json();
        const t1 = performance.now();
        const one = { offset: answer.now - (t0 + t1) / 2000, rtt: t1 - t0 };
        // Far from the ones before, the box's clock began anew, or this device's stood still as it slept: those count no more.
        if (net.samples.some((s) => Math.abs(one.offset - s.offset) > 0.1 + (one.rtt + s.rtt) / 2000)) net.samples = [];
        net.samples.push(one);
        if (net.samples.length > 24) net.samples.shift();
      } catch (e) { /* tried again later */ }
    }
  }
  function filmNow() {
    const c = net.clock;
    if (!c) return null;
    if (c.held) return c.seen;
    const now = serverNow();
    return now == null ? null : c.seen + (now - c.at) + LEAD;
  }
  // The film's time as drawn: it goes on evenly and follows the box's without a jump, unless far off.
  const EASE = 0.5, SNAP = 0.3; // seconds
  const drawn = { t: null, wall: 0 };
  function drawnNow() {
    const target = filmNow(), wall = performance.now() / 1000, gone = wall - drawn.wall;
    if (target == null || net.clock.held || drawn.t == null || gone < 0 || gone > 0.5) drawn.t = target;
    else {
      const going = drawn.t + gone, miss = target - going;
      drawn.t = Math.abs(miss) > SNAP ? target : going + miss * (1 - Math.exp(-gone / EASE));
    }
    drawn.wall = wall;
    return drawn.t;
  }
  function take(moments, held) {
    if (held) { net.moments = moments.slice(); return; }
    if (!moments.length) return;
    const first = moments[0].t;
    while (net.moments.length && net.moments[net.moments.length - 1].t >= first - 1e-4) net.moments.pop();
    net.moments.push(...moments);
    const now = filmNow();
    if (now != null) while (net.moments.length > 2 && net.moments[1].t < now - 1.0) net.moments.shift();
  }
  // The page's heat maps, if it shows one, are in its address: web.py then adds what they need to the
  // moments (see heatWant). Another choice, another address. While the view on show has nothing of the sound,
  // "light": all but the moments, for which Kodi's side then works out nothing.
  const wanted = () => { const heat = placed.size ? heatWant() : ""; return !placed.size ? "light" : heat ? "heat=" + heat : ""; };
  function listen() {
    const want = wanted(), source = new EventSource("events" + (want ? "?" + want : ""));
    net.source = source; net.want = want;
    const on = (kind, act) => source.addEventListener(kind, (e) => { if (net.source === source) { stir(); act(JSON.parse(e.data)); } });
    on("hello", (d) => {
      if (net.version && d.version && d.version !== net.version) { location.reload(); return; }
      net.version = d.version; net.connected = true;
      if (net.samples.length) keepTime(4); // it was away for a while
      if (typeof Dome !== "undefined") Dome.version(d.version);
      if (typeof HeatLight !== "undefined") HeatLight.version(d.version);
      net.era = d.era; net.idle = d.idle; net.info = d.info || {}; net.clock = d.clock; net.moments = []; drawn.t = null;
      takeLook();
      net.objects = !!d.objects; net.heatRoom = d.heatroom || null;
      heatForget(); heatFeed(d.m || []);
      take(d.m || [], d.clock && d.clock.held);
      showSpeakers(d.speakers || null); // before the heat map's choices: "Mixage d'origine" is in there
      showOptionsTold(d.options || null);
      showInfo();
      showRemember(d.remember === undefined ? null : d.remember);
      if (d.play !== undefined) net.play = d.play;
      if (d.shown !== undefined) net.shown = d.shown;
      Page.tell("film"); Page.tell("shown"); Page.tell("views", d.views);
    });
    on("views", (d) => Page.tell("views", d)); // one's own
    on("play", (d) => { net.play = d; Page.tell("film"); });
    on("shown", (d) => { net.shown = d; Page.tell("shown"); });
    on("info", (d) => { net.info = d; takeLook(); showInfo(); });
    on("options", (d) => showOptionsTold(d));
    on("remember", (d) => showRemember(d.on));
    on("speakers", (d) => showSpeakers(d));
    on("heatroom", (d) => { net.heatRoom = d; heatRun.map = null; }); // the heat maps' room, before its moments
    on("era", (d) => { net.era = d.era; net.idle = false; net.moments = []; drawn.t = null; heatForget(); takeLook(); showInfo(); });
    on("idle", () => { net.idle = true; net.clock = null; net.moments = []; drawn.t = null; heatForget(); takeLook(); showInfo(); });
    on("moments", (d) => {
      if (d.era !== net.era) return;
      net.idle = false; net.clock = d.clock;
      heatFeed(d.m);
      take(d.m, d.clock.held);
      if (d.objects !== undefined && !!d.objects !== net.objects) { net.objects = !!d.objects; showHeat(); }
    });
    const reached = (yes) => { if (net.source === source) { net.connected = yes; showRemember(); showSpeakers(); Page.tell("film"); Page.tell("shown"); } };
    source.onerror = () => reached(false);
    source.onopen = () => reached(true);
  }
  function listenAgain() {
    if (net.source) net.source.close();
    listen();
  }

  function lerpLevels(a, b, w) {
    if (!a || (b && b.length !== a.length)) return b; if (!b) return a; // another room of speakers since
    return a.map((v, k) => v + (b[k] - v) * w);
  }
  /** The sound that grows (web.py's "g"), between two moments: {dome: whether around the head, n: its numbers, parts: how much
   * of each object is in it}, null if there is none. */
  function largeOf(a, b, w) {
    if (!a && !b) return null;
    const one = a || b, both = a && b && a[0] === b[0], part = both ? 0 : a ? 1 - w : w; // alone, it comes or goes
    const n = one[1].map((v, k) => (both ? v + (b[1][k] - v) * w : k === 4 || k === 10 ? v * part : v)), parts = new Map();
    if (both) {
      for (const [index, v] of a[2]) parts.set(index, v * (1 - w));
      for (const [index, v] of b[2]) parts.set(index, (parts.get(index) || 0) + v * w);
    } else for (const [index, v] of one[2]) parts.set(index, v * part);
    return { dome: Boolean(one[0]), n, parts };
  }
  /** What is in the room at that film time: {objects: [[index, x, y, z, light, stir]], levels, ears: what headphones
   * give, for the binaural view (dome.told), large, late}. */
  function at(time) {
    const m = net.moments;
    if (!m.length || time == null) return null;
    let k = m.length - 1;
    while (k > 0 && m[k].t > time) k--;
    const a = m[k], b = m[k + 1];
    if (!b || time <= a.t) return { objects: a.o, levels: a.s, ears: a.h || null, large: largeOf(a.g, a.g, 0), late: time - a.t > 0.12 };
    const w = clamp((time - a.t) / (b.t - a.t), 0, 1);
    const later = new Map(b.o.map((o) => [o[0], o]));
    const jumps = a.j ? new Map(a.j) : null; // index: the film time at which it is put elsewhere
    const objects = [];
    for (const o of a.o) {
      const n = later.get(o[0]);
      const jump = jumps ? jumps.get(o[0]) : undefined;
      if (n && jump !== undefined) { // there at once, as on the TV: never on its way across the room
        later.delete(o[0]);
        const there = time < jump ? o : n;
        objects.push([o[0], there[1], there[2], there[3], o[4] + (n[4] - o[4]) * w, there[5]]);
      } else if (n) {
        later.delete(o[0]);
        objects.push(o.map((v, j) => (j ? v + ((n[j] ?? v) - v) * w : v)));
      } else objects.push([o[0], o[1], o[2], o[3], o[4] * (1 - w), o[5]]);
    }
    for (const n of later.values()) objects.push([n[0], n[1], n[2], n[3], n[4] * w, n[5]]);
    return { objects, levels: lerpLevels(a.s, b.s, w), ears: a.h || b.h ? Dome.between(a.h, b.h, w) : null, large: largeOf(a.g, b.g, w), late: false };
  }

  // ---- where one looks from
  const cam = { yaw: VIEWS.tv[0], pitch: VIEWS.tv[1], zoom: 1, view: "tv", moved: 0, glide: null };
  function basis(yaw, pitch, look = LOOK_Z) { // look: how high above the floor what it looks at is
    const sy = Math.sin(yaw), cy = Math.cos(yaw), sp = Math.sin(pitch), cp = Math.cos(pitch);
    const r = [cy, -sy, 0], f = [sy * cp, cy * cp, -sp], u = [sy * sp, cy * sp, cp];
    return { r, f, u, c: [-DISTANCE * f[0], -DISTANCE * f[1], look - DISTANCE * f[2]], yaw, pitch, look };
  }
  function toEye(b, p) { // (right, up, depth)
    const x = p[0], y = p[1], z = p[2] - b.look;
    return [x * b.r[0] + y * b.r[1], x * b.u[0] + y * b.u[1] + z * b.u[2], DISTANCE + x * b.f[0] + y * b.f[1] + z * b.f[2]];
  }
  // What is to be seen of the room from any side: a little more than it, above its ceiling as much more
  // of its height in a taller room. The same in both frames: the walls drawn beyond the speakers are within
  // it, and the room is not drawn smaller for them; larger only for walls that would not be.
  let FRAME = [];
  function frame() {
    FRAME = [];
    const [wide, deep, high] = WALLS, top = 1.04 * (HEIGHT / 0.95);
    const x = wide > 1.1 ? wide + 0.1 : 1.1, y = deep > 1.36 ? deep + 0.11 : 1.36, z = high > top ? high + 0.04 * (HEIGHT / 0.95) : top;
    for (const a of [-x, x]) for (const b of [-y, y]) for (const c of [0, z]) FRAME.push([a, b, c]);
  }
  frame();
  // While one looks from the same place at the same room, the same lens is given: what is worked out for things that stand still
  // (the cubes, their stands, the subwoofers' drivers) is kept on it, L.still.
  const lenses = [];
  function lens(b, w, h, zoom = cam.zoom, all = FRAME) { // all: what is to be seen
    const same = lenses.find((L) => L.b.yaw === b.yaw && L.b.pitch === b.pitch && L.b.look === b.look && L.w === w && L.h === h && L.zoom === zoom && L.all === all);
    if (same) return same;
    if (lenses.length > 2) lenses.shift();
    lenses.push(lensOf(b, w, h, zoom, all));
    return lenses[lenses.length - 1];
  }
  /** What `make` gives for a thing of that kind at that place and as large, the same as long as it is seen from there. */
  function still(L, kind, [x, y, z], size, make) {
    const key = kind + 16 * (x * 1009 + y * 1000003 + z * 31337 + size * 7); // told apart by a number: quicker than by its words
    let it = L.still.get(key);
    if (it && it.x === x && it.y === y && it.z === z && it.size === size) return it.made;
    if (L.still.size > 400) L.still.clear();
    it = { x, y, z, size, made: make() };
    L.still.set(key, it);
    return it.made;
  }
  function lensOf(b, w, h, zoom, all) {
    let u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity;
    for (const p of all) {
      const [right, up, depth] = toEye(b, p);
      const u = right / depth, v = -up / depth;
      u0 = Math.min(u0, u); u1 = Math.max(u1, u); v0 = Math.min(v0, v); v1 = Math.max(v1, v);
    }
    const margin = Math.min(w, h) * 0.04;
    const F = Math.min((w - 2 * margin) / (u1 - u0), (h - 2 * margin) / (v1 - v0)) * zoom;
    return { b, F, cx: w / 2 - F * (u0 + u1) / 2, cy: h / 2 - F * (v0 + v1) / 2, lw: Math.max(0.6, F / FOCAL * 1.15), w, h, zoom, all, still: new Map() };
  }
  function project(L, p) {
    const [right, up, depth] = toEye(L.b, p);
    return [L.cx + L.F * right / depth, L.cy - L.F * up / depth, depth];
  }
  // How much a wall is one seen from inside, at the back of the room: 0 when it is between.
  function walls(b) {
    const [x, y] = b.c, [wide, deep] = WALLS;
    return { left: smooth(-0.3, 0.6, x + wide), right: smooth(-0.3, 0.6, wide - x),
      front: smooth(-0.3, 0.6, deep - y), back: smooth(-0.3, 0.6, y + deep) };
  }

  // ---- the room itself: drawn again only when one looks from elsewhere (in a layer of its own for the
  // page's room, another for the speaker layout window's)
  const roomLayer = { canvas: document.createElement("canvas"), key: "" };
  function drawRoom(L, w, h, scale, layer = roomLayer) {
    // The picture surface on the front wall: how opaque, 0 when hidden (viewer.Settings.screen).
    const surface = typeof lookNow.screen === "number" ? lookNow.screen : 1;
    const key = [w, h, scale, L.F.toFixed(2), L.cx.toFixed(1), L.cy.toFixed(1), L.b.yaw.toFixed(4), L.b.pitch.toFixed(4), surface, HEIGHT, WALLS].join();
    if (key === layer.key) return;
    layer.key = key;
    layer.canvas.width = Math.round(w * scale); layer.canvas.height = Math.round(h * scale);
    const g = layer.canvas.getContext("2d");
    g.setTransform(scale, 0, 0, scale, 0, 0);
    g.clearRect(0, 0, w, h);
    // Its walls, floor and ceiling: x, y and z as parts of where they are (WALLS), -1 to 1 and 0 to 1.
    const [wide, deep, high] = WALLS, at = (x, y, z) => project(L, [x * wide, y * deep, z * high]);
    const poly = (points, fill) => {
      g.beginPath(); points.forEach((p, k) => (k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); g.closePath();
      g.fillStyle = fill; g.fill();
    };
    const line = (a, b, colour, alpha, width) => {
      if (alpha < 0.005) return;
      g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]);
      g.strokeStyle = rgba(colour, alpha); g.lineWidth = width * L.lw; g.stroke();
    };
    const THIN = [[190, 198, 210], 0.13], THICK = [[210, 218, 230], 0.32];
    const seen = walls(L.b);
    g.lineCap = "round";
    poly([at(-1, -1, 0), at(1, -1, 0), at(1, 1, 0), at(-1, 1, 0)], "rgba(255,255,255,0.045)");
    const sides = [ // the wall, its fill, and a point on it from two numbers
      [seen.left, 0.02, (a, b) => at(-1, a, b)], [seen.right, 0.02, (a, b) => at(1, a, b)],
      [seen.front, 0.03, (a, b) => at(a, 1, b)], [seen.back, 0.03, (a, b) => at(a, -1, b)],
    ];
    for (const [strong, fill, on] of sides) {
      if (strong < 0.01) continue;
      poly([on(-1, 0), on(1, 0), on(1, 1), on(-1, 1)], "rgba(255,255,255," + (fill * strong).toFixed(4) + ")");
      for (let i = -7; i <= 7; i++) {
        const [colour, alpha] = i % 4 ? THIN : THICK;
        line(on(i / 8, 0), on(i / 8, 1), colour, alpha * strong, 0.7);
      }
      for (let k = 1; k <= 3; k++) {
        const [colour, alpha] = k === 2 ? THICK : THIN;
        line(on(-1, k / 4), on(1, k / 4), colour, alpha * strong, 0.7);
      }
    }
    for (let i = -7; i <= 7; i++) {
      const [colour, alpha] = i % 4 ? THIN : THICK;
      line(at(i / 8, -1, 0), at(i / 8, 1, 0), colour, alpha, 0.7);
      line(at(-1, i / 8, 0), at(1, i / 8, 0), colour, alpha, 0.7);
    }
    const EDGE = [240, 243, 248];
    // The picture surface on the front wall: as wide and as high up as in the room through the speakers,
    // whatever the frame (from the room's height, not the walls').
    const surfaceAt = (x, z) => project(L, [x, deep, z * HEIGHT]);
    const screen = [surfaceAt(-0.72, 0.12), surfaceAt(0.72, 0.12), surfaceAt(0.72, 0.80), surfaceAt(-0.72, 0.80)];
    const shown = (0.25 + 0.75 * seen.front) * surface;
    if (shown > 0) {
      poly(screen, rgba([74, 79, 87], 0.8 * shown));
      screen.forEach((p, k) => line(p, screen[(k + 1) % 4], EDGE, 0.8 * shown, 1.2));
    }
    // What is near the eye, above the floor, is drawn faintly: it would hide the rest. x and y in the room's units.
    const near = (x, y) => {
      const ahead = x * Math.sin(L.b.yaw) + y * Math.cos(L.b.yaw);
      return 0.8 - 0.5 * (1 - smooth(-0.9, -0.4, ahead)) * Math.min(1, Math.cos(L.b.pitch) * 1.5);
    };
    const corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]];
    corners.forEach(([ax, ay], k) => {
      const [bx, by] = corners[(k + 1) % 4];
      line(at(ax, ay, 0), at(bx, by, 0), EDGE, 0.8, 1.1);
      line(at(ax, ay, 1), at(bx, by, 1), EDGE, near((ax + bx) / 2 * wide, (ay + by) / 2 * deep), 1.1);
      line(at(ax, ay, 0), at(ax, ay, 1), EDGE, near(ax * wide, ay * deep), 1.1);
    });
  }

  // ---- a ball, as the TV has it, in each colour it takes, made about as big as the screen shows it
  // (a few sizes only, so that each is made once): never enlarged, so as sharp as the cubes.
  const sprites = new Map();
  function ball(colour, shown = 0) {
    const n = shown <= 96 ? 96 : Math.min(512, 64 * Math.ceil(shown / 64));
    const key = colour.join() + "/" + n;
    let s = sprites.get(key);
    if (s) return s;
    const c = n / 2 - 0.5, radius = n * 0.36;
    s = document.createElement("canvas"); s.width = s.height = n;
    const g = s.getContext("2d"), image = g.createImageData(n, n), d = image.data;
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      const dx = (x - c) / radius, dy = (y - c) / radius, r = Math.hypot(dx, dy), o = 4 * (y * n + x);
      let shade, alpha;
      if (r < 1) {
        const z = Math.sqrt(1 - r * r), light = Math.max(0, -0.45 * dx - 0.6 * dy + 0.66 * z);
        shade = 120 + 135 * Math.min(1, 0.25 + 0.85 * light);
        const edge = Math.min(1, (1 - r) * radius);
        alpha = 255 * edge + 90 * (1 - edge);
      } else {
        const glow = Math.max(0, 1 - (r - 1) / 0.38);
        shade = 255; alpha = 90 * glow * glow;
      }
      d[o] = colour[0] * shade / 255; d[o + 1] = colour[1] * shade / 255; d[o + 2] = colour[2] * shade / 255; d[o + 3] = alpha;
    }
    g.putImageData(image, 0, 0);
    if (sprites.size > 200) sprites.delete(sprites.keys().next().value);
    sprites.set(key, s);
    return s;
  }

  // ---- a cube: its faces, each lit as on the TV
  const FACES = [[2, 1, 1.0], [2, -1, 0.86], [1, -1, 0.86], [1, 1, 0.62], [0, 1, 0], [0, -1, 0]];
  const cubeFaces = (L, centre, half) => still(L, 1, centre, half, () => facesOf(L, centre, half));
  function facesOf(L, centre, half) {
    const out = [];
    for (const [axis, sign, light] of FACES) {
      const a = (axis + 1) % 3, b = (axis + 2) % 3, middle = centre.slice();
      middle[axis] += sign * half;
      const points = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([s, t]) => {
        const p = middle.slice(); p[a] += s * half; p[b] += t * half; return project(L, p);
      });
      const facing = (L.b.c[axis] - middle[axis]) * sign > 0;
      out.push({ points, facing, light: axis === 0 ? (facing ? 0.60 : 0.74) : light });
    }
    return out;
  }
  /** The way round those points; kept with them, once they are drawn again. */
  function wayRound(points) {
    if (points.way) return points.way;
    const way = new Path2D();
    points.forEach((p, k) => (k ? way.lineTo(p[0], p[1]) : way.moveTo(p[0], p[1]))); way.closePath();
    return (points.way = way);
  }
  function fillFace(g, points, fill) { g.fillStyle = fill; g.fill(wayRound(points)); }
  // Rounded at the corners, as the TV's pictures are: a sharp corner seen at a slant would otherwise
  // shoot out past the box.
  function strokeFace(g, points, stroke, width) {
    g.strokeStyle = stroke; g.lineWidth = width; g.lineJoin = "round"; g.stroke(wayRound(points));
  }

  // ---- the seat and its listener, worked out as chairs.py does, by the graphics card. The armchair of
  // the TV, or its three-place sofa (seats.recliners: the armchair's back, cushion and foot rest for each
  // place, its arms at both ends), or the listening spot on the floor ("radar": a glowing dot, seats.py).
  const SEAT_SIZE = 0.370; // of the relax seat, in the room
  const SEATS = { // how the shader makes each, and what of the room its picture may cover
    armchair: { kind: 0, reach: 0, places: 0, bound: 1.25, box: [[-0.32, 0.45], [-0.36, 0.56], [0, 0.48]] },
    sofa: { kind: 1, reach: 0.64, places: 1, bound: 1.7, box: [[-0.55, 0.68], [-0.36, 0.56], [0, 0.48]] },
    radar: { kind: 2, reach: 0, places: 0, bound: 1.25, box: [[-0.4, 0.4], [-0.4, 0.4], [0, 0.01]] },
  };
  for (const seen of Object.values(SEATS)) {
    seen.corners = [];
    for (const x of seen.box[0]) for (const y of seen.box[1]) for (const z of seen.box[2]) seen.corners.push([x, y, z]);
  }
  const SHADER = `
precision highp float;
uniform vec3 uC, uR, uU, uF;
uniform vec2 uOrigin, uCentre;
uniform float uScale, uFocal, uHigh, uSub, uKind, uReach, uPlaces, uBound;
// Sunk under the floor ("listening", chairs.picture's sink and fade): all is worked out as the seat has it,
// its own floor at 0, the room's floor uUnder higher (0 for a seat that stands on it).
uniform float uUnder, uFade;
const vec3 KEY = vec3(-0.38658, -0.43578, 0.66771);
const vec3 FRONT = vec3(0.21693, 0.86772, 0.47725);
vec3 turned(vec3 p, vec3 c, float tilt) {
  vec3 q = p - c;
  float co = cos(tilt), si = sin(tilt);
  return vec3(q.x, co * q.y + si * q.z, -si * q.y + co * q.z);
}
float box(vec3 p, vec3 c, vec3 h, float r, float tilt) {
  vec3 q = abs(turned(p, c, tilt)) - h + r;
  return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}
float slab(vec3 p, vec3 c, vec3 h, float corner, float r, float tilt, float bend) {
  vec3 q = turned(p, c, tilt);
  q.y -= bend * q.x * q.x;
  vec2 f = vec2(abs(q.x) - h.x + corner, abs(q.z) - h.z + corner);
  float level = length(max(f, 0.0)) + min(max(f.x, f.y), 0.0) - corner;
  vec2 ab = vec2(level + r, abs(q.y) - h.y + r);
  return (length(max(ab, 0.0)) + min(max(ab.x, ab.y), 0.0) - r) * 0.9;
}
float rod(vec3 p, vec3 a, vec3 b, float r) {
  vec3 ab = b - a;
  float t = clamp(dot(p - a, ab) / dot(ab, ab), 0.0, 1.0);
  return length(p - a - t * ab) - r;
}
float egg(vec3 p, vec3 c, vec3 radii) {
  vec3 q = p - c;
  float k0 = length(q / radii), k1 = length(q / (radii * radii));
  return k0 * (k0 - 1.0) / max(k1, 1e-6);
}
float ring(vec3 p, vec3 c, float big, float r) {
  vec3 q = p - c;
  return length(vec2(length(q.xy) - big, q.z)) - r;
}
float join(float a, float b, float k) {
  float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
  return b + (a - b) * h - k * h * (1.0 - h);
}
// The places of a sofa, 0.64 apart: what is near one of them, as if it were at the middle one.
vec3 place(vec3 p) { return vec3(p.x - 0.64 * clamp(floor(p.x / 0.64 + 0.5), -uPlaces, uPlaces), p.y, p.z); }
float base(vec3 p) {
  float d = box(p, vec3(0.0, 0.02, 0.17), vec3(uReach + 0.46, 0.40, 0.10), 0.03, 0.0);
  d = min(d, box(p, vec3(-uReach - 0.42, 0.04, 0.35), vec3(0.11, 0.42, 0.25), 0.05, 0.0));
  return min(d, box(p, vec3(uReach + 0.42, 0.04, 0.35), vec3(0.11, 0.42, 0.25), 0.05, 0.0));
}
float back(vec3 p) {
  vec3 q = place(p);
  return join(slab(q, vec3(0.0, -0.42, 0.66), vec3(0.31, 0.10, 0.36), 0.09, 0.07, 0.42, 0.2),
              slab(q, vec3(0.0, -0.52, 0.96), vec3(0.25, 0.085, 0.12), 0.07, 0.06, 0.42, 0.2), 0.03);
}
float cushion(vec3 p) {
  vec3 q = place(p);
  return min(box(q, vec3(0.0, 0.08, 0.42), vec3(0.30, 0.38, 0.09), 0.06, 0.0),
             box(q, vec3(0.0, 0.68, 0.36), vec3(0.29, 0.24, 0.06), 0.05, 0.12));
}
float cups(vec3 p) {
  return min(ring(p, vec3(-uReach - 0.42, 0.30, 0.60), 0.055, 0.012), ring(p, vec3(uReach + 0.42, 0.30, 0.60), 0.055, 0.012));
}
// The listening spot (seats.py): sRGB colours laid one over the other, premultiplied, as Kodi blends them.
vec4 over(vec4 under, vec3 colour, float cover) {
  cover = clamp(cover, 0.0, 1.0);
  return vec4(colour * cover + under.rgb * (1.0 - cover), cover + under.a * (1.0 - cover));
}
vec4 radar(float r, float px) {
  const vec3 GLOW = vec3(72.0, 172.0, 255.0) / 255.0, LINE = vec3(190.0, 228.0, 255.0) / 255.0;
  vec4 seen = over(vec4(0.0), GLOW, 0.22 * exp(-(r / 0.11) * (r / 0.11)));
  seen = over(seen, GLOW, 0.55 * exp(-(r / 0.064) * (r / 0.064)));
  return over(seen, LINE, 0.95 * clamp((0.020 - r) / max(0.003, px) + 0.5, 0.0, 1.0));
}
float listener(vec3 p) {
  float body = egg(p, vec3(0.0, -0.34, 1.10), vec3(0.100, 0.112, 0.128));
  body = join(body, rod(p, vec3(0.0, -0.345, 1.00), vec3(0.0, -0.35, 0.86), 0.048), 0.03);
  float chest = join(rod(p, vec3(-0.145, -0.34, 0.815), vec3(0.145, -0.34, 0.815), 0.072),
                     egg(p, vec3(0.0, -0.32, 0.68), vec3(0.18, 0.11, 0.22)), 0.06);
  return join(body, chest, 0.05);
}
float shape(vec3 p) {
  return min(min(min(base(p), back(p)), min(cushion(p), cups(p))), listener(p));
}
float shadow(vec3 p) {
  float clear = 1.0, s = 0.02;
  for (int k = 0; k < 22; k++) {
    float d = shape(p + KEY * s);
    clear = min(clear, clamp(9.0 * d / s, 0.0, 1.0));
    s += clamp(d, 0.015, 0.14);
    if (s > 1.6) break;
  }
  return clear;
}
vec3 lin(vec3 c) { return pow(c / 255.0, vec3(2.2)); }
vec4 look(vec2 pixel) {
  vec2 page = uOrigin + pixel / uScale;
  vec3 ray = normalize(uF + uR * (page.x - uCentre.x) / uFocal - uU * (page.y - uCentre.y) / uFocal);
  vec4 none = vec4(0.0);
  if (uKind > 1.5) { // the radar, on the floor
    if (ray.z >= -1e-4) return none;
    float far = -uC.z / ray.z;
    vec2 q = (uC.xy + ray.xy * far) * ${SEAT_SIZE.toFixed(3)};
    float px = far * ${SEAT_SIZE.toFixed(3)} / (uFocal * uScale * uSub) / max(-ray.z, 0.15); // a pixel there
    vec4 seen = radar(length(q), px);
    return seen.a > 1e-4 ? vec4(pow(seen.rgb / seen.a, vec3(2.2)), seen.a) : none;
  }
  // Only where it may be: in a ball around the seat.
  vec3 o = uC - vec3(0.0, 0.1, 0.55);
  float b = dot(o, ray), c = dot(o, o) - uBound * uBound, h = b * b - c;
  float t = h > 0.0 ? max(0.0, -b - sqrt(h)) : 1e9, far = h > 0.0 ? -b + sqrt(h) : 0.0;
  bool hit = false;
  vec3 p;
  for (int k = 0; k < 110; k++) {
    if (t > far) break;
    p = uC + ray * t;
    if (p.z < -0.02) break;
    float d = shape(p);
    if (d < 0.0012) { hit = true; break; }
    t += max(d, 0.001) * 0.92;
  }
  if (!hit) { // the room's floor around it
    if (ray.z >= 0.0) return none;
    vec3 q = uC + ray * ((uUnder - uC.z) / ray.z);
    q.z = uUnder + 0.001;
    float away = max(shape(q + vec3(0.0, 0.0, 0.05)), 0.0);
    if (away > 1.2) return none;
    float a = clamp(0.55 * exp(-away / 0.10) + 0.42 * (1.0 - shadow(q)) * exp(-away / 0.55), 0.0, 0.72);
    return vec4(0.0, 0.0, 0.0, a);
  }
  vec2 e = vec2(0.0012, 0.0);
  vec3 n = normalize(vec3(shape(p + e.xyy) - shape(p - e.xyy), shape(p + e.yxy) - shape(p - e.yxy),
                          shape(p + e.yyx) - shape(p - e.yyx)) + 1e-9);
  float open = 1.0, reach = 0.02, weight = 0.75;
  for (int k = 0; k < 4; k++) {
    vec3 q = p + n * reach;
    open -= weight * clamp(reach - min(shape(q), max(q.z, 0.0)), 0.0, 1e9) / reach;
    reach = k == 0 ? 0.05 : k == 1 ? 0.10 : 0.18;
    weight *= 0.62;
  }
  open = clamp(open, 0.12, 1.0);
  float lit = shadow(p + n * 0.006);
  vec3 w = -ray, mirror = 2.0 * dot(n, w) * n - w;
  float which = 0.0, best = min(base(p), min(back(p), cushion(p)));
  if (cups(p) < best) { best = cups(p); which = 1.0; }
  if (listener(p) < best) which = 2.0;
  vec3 colour;
  float straight = clamp(dot(KEY, n), 0.0, 1.0) * lit;
  if (which == 1.0) {
    float sky = 0.5 + 0.5 * mirror.z;
    float shine = pow(clamp(dot(KEY, mirror), 0.0, 1.0), 50.0) * lit;
    colour = lin(vec3(190.0, 196.0, 206.0)) * (0.10 + 0.95 * pow(clamp(sky * 1.5 - 0.45, 0.0, 1.0), 1.6)) * open + shine * 0.9;
  } else {
    vec3 made = which == 2.0 ? vec3(226.0, 232.0, 242.0) : vec3(82.0, 86.0, 96.0);
    float gloss = which == 2.0 ? 0.30 : 0.55, sharp = which == 2.0 ? 20.0 : 30.0, rim = which == 2.0 ? 0.2 : 0.55;
    float shine = gloss * pow(clamp(dot(KEY, mirror), 0.0, 1.0), sharp) * lit;
    float edge = rim * pow(1.0 - clamp(dot(n, w), 0.0, 1.0), 3.0) * (0.35 + 0.65 * clamp(dot(FRONT, n) + 0.3, 0.0, 1.0));
    float ambient = (0.20 + 0.11 * n.z + 0.11) * open;
    colour = lin(made) * (ambient + 0.95 * straight + 0.12 * clamp(dot(FRONT, n), 0.0, 1.0)) + shine * 0.35 + edge * 0.20 * open;
  }
  colour = max(colour, 0.0);
  float a = 1.0;
  if (uUnder > 0.0) { // sunk: what is under the floor fades out the deeper it is, seen through the floor,
    a = clamp(1.0 + (p.z - uUnder) / uFade, 0.0, 1.0);
    if (p.z < uUnder && ray.z < 0.0) { // which is a little darker where the seat goes through it
      vec3 q = uC + ray * ((uUnder - uC.z) / ray.z);
      q.z = uUnder + 0.001;
      float dark = clamp(0.35 * exp(-max(shape(q + vec3(0.0, 0.0, 0.05)), 0.0) / 0.08), 0.0, 0.35);
      float seen = dark + a * (1.0 - dark);
      colour *= a * (1.0 - dark) / max(seen, 1e-6);
      a = seen;
    }
  }
  colour = colour / (1.0 + 0.12 * colour);
  return vec4(clamp(colour, 0.0, 1.0), a);
}
void main() {
  vec2 pixel = vec2(gl_FragCoord.x, uHigh - gl_FragCoord.y);
  vec4 sum = vec4(0.0);
  for (int i = 0; i < 2; i++) for (int j = 0; j < 2; j++) {
    if (float(i) >= uSub || float(j) >= uSub) continue;
    vec2 at = pixel - 0.5 + (vec2(float(i), float(j)) + 0.5) / uSub;
    vec4 seen = look(at);
    sum += vec4(seen.rgb * seen.a, seen.a);
  }
  sum /= uSub * uSub;
  vec3 rgb = sum.a > 1e-4 ? pow(sum.rgb / sum.a, vec3(1.0 / 2.2)) : vec3(0.0);
  gl_FragColor = vec4(rgb * sum.a, sum.a);
}`;
  const seat = { canvas: document.createElement("canvas"), gl: null, program: null, key: "", place: null, failed: false };
  seat.canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); seat.program = null; seat.key = ""; seat.lost = true; });
  seat.canvas.addEventListener("webglcontextrestored", () => { seat.lost = false; });
  function seatReady() {
    if (seat.program || seat.failed || seat.lost) return !!seat.program;
    try {
      const gl = seat.canvas.getContext("webgl", { premultipliedAlpha: true, preserveDrawingBuffer: true, antialias: false });
      if (!gl) throw new Error("no WebGL");
      const make = (kind, text) => {
        const s = gl.createShader(kind); gl.shaderSource(s, text); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        return s;
      };
      const p = gl.createProgram();
      gl.attachShader(p, make(gl.VERTEX_SHADER, "attribute vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }"));
      gl.attachShader(p, make(gl.FRAGMENT_SHADER, SHADER));
      gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
      gl.useProgram(p);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      const a = gl.getAttribLocation(p, "a");
      gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
      seat.gl = gl; seat.program = p;
      return true;
    } catch (e) {
      console.warn("seat:", e);
      seat.failed = true;
      return false;
    }
  }
  /** How far the seat of that kind is sunk under the floor in the room drawn: in "listening", the armchair
   * and the sofa, until the listener's head is at the speakers' level (scene.SINK); the radar never. */
  const seatSink = (kind) => (kind === "radar" ? 0 : ROOM.sink);
  /** The seat's picture, worked out again when one looks from elsewhere; coarse while it turns. */
  function seatPicture(L, w, h, scale, fine, kind) {
    const made = SEATS[kind] || SEATS.armchair, sink = seatSink(kind);
    let corners = made.corners;
    if (sink) { // that much lower; what is deeper under the floor than ROOM.fade is not seen
      const [low, high] = made.box[2], zs = [low - Math.min(sink, ROOM.fade), Math.max(low, high - sink)];
      corners = [];
      for (const x of made.box[0]) for (const y of made.box[1]) for (const z of zs) corners.push([x, y, z]);
    }
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const p of corners) {
      const [x, y] = project(L, p);
      x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    }
    x0 = Math.max(0, Math.floor(x0)); y0 = Math.max(0, Math.floor(y0));
    x1 = Math.min(w, Math.ceil(x1)); y1 = Math.min(h, Math.ceil(y1));
    if (x1 <= x0 || y1 <= y0) return null;
    const k = scale * (fine ? 1 : 0.6);
    const key = [kind, x0, y0, x1, y1, k, L.F.toFixed(2), L.cx.toFixed(1), L.cy.toFixed(1), L.b.yaw.toFixed(4), L.b.pitch.toFixed(4), sink, ROOM.fade].join();
    const place = [x0, y0, x1 - x0, y1 - y0];
    if (key === seat.key) return place;
    if (!seatReady()) return null;
    const gl = seat.gl, p = seat.program, wide = Math.max(1, Math.round((x1 - x0) * k)), high = Math.max(1, Math.round((y1 - y0) * k));
    seat.canvas.width = wide; seat.canvas.height = high;
    gl.viewport(0, 0, wide, high);
    const set = (name, ...v) => gl["uniform" + v.length + "f"](gl.getUniformLocation(p, name), ...v);
    const b = L.b, under = sink / SEAT_SIZE, c = b.c.map((v, n) => v / SEAT_SIZE + (n === 2 ? under : 0));
    set("uC", ...c); set("uR", ...b.r); set("uU", ...b.u); set("uF", ...b.f);
    set("uUnder", under); set("uFade", ROOM.fade / SEAT_SIZE);
    set("uOrigin", x0, y0); set("uCentre", L.cx, L.cy); set("uScale", k); set("uFocal", L.F);
    set("uHigh", high); set("uSub", fine ? 2 : 1);
    set("uKind", made.kind); set("uReach", made.reach); set("uPlaces", made.places); set("uBound", made.bound);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    seat.key = key;
    return place;
  }
  function plainSeat(g, L, kind) { // without a graphics card: its shape only
    if (kind === "radar") {
      for (const [radius, colour, alpha] of [[0.02, [190, 228, 255], 0.95]]) { // its dot
        const c = project(L, [0, 0, 0]), ex = project(L, [radius, 0, 0]), ey = project(L, [0, radius, 0]);
        g.save(); g.transform(ex[0] - c[0], ex[1] - c[1], ey[0] - c[0], ey[1] - c[1], c[0], c[1]);
        g.beginPath(); g.arc(0, 0, 1, 0, 2 * Math.PI); g.restore();
        if (radius > 0.1) { g.strokeStyle = rgba(colour, alpha); g.lineWidth = L.lw; g.stroke(); } else { g.fillStyle = rgba(colour, alpha); g.fill(); }
      }
      return;
    }
    const xs = kind === "sofa" ? [-0.24, 0, 0.24] : [0];
    for (const x of xs) {
      const parts = [[[x - 0.11, -0.16, 0], [x + 0.11, 0.16, 0.15]], [[x - 0.1, -0.2, 0.15], [x + 0.1, -0.12, 0.42]]];
      for (const [a, b] of parts) {
        const centre = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2], half = (b[0] - a[0]) / 2;
        for (const face of cubeFaces(L, centre, half)) if (face.facing) fillFace(g, face.points, rgba([82, 86, 96].map((v) => v * face.light), 1));
      }
    }
  }

  // ---- the heat map, as on the TV (heat.py, fog.py): in place of the balls, cubes and subwoofers, how
  // loud it is all over the room and where it comes from, phantom images between two speakers included.
  // In a film with objects a fog fills the room, or dots; in one without, a sheet or balls on the floor.
  // heat.js works it out exactly as the TV does, from what web.py adds to the moments for this page (the
  // box paints nothing for it); it is drawn here in 3D, so that it is seen from any side, by the graphics
  // card as the box draws it (heatlight.js). In the binaural view it is around the listener's head.
  const HEATS = { objects: ["fog", "dots"], flat: ["sheet", "balls"], colours: ["green", "weather", "custom", "neon"] };
  // The choices: the TV's (info.heat, and "Mixage d'origine" as Kodi's settings have it), followed, until
  // one is changed on this device; from then on this device's own, kept here, never sent anywhere, until
  // "Resynchroniser". Without "Mixage d'origine", the sound as the listener's speakers play it.
  // Whether it is shown in place of the objects (render) goes by itself: chosen by the view's own menu (sceneMenu()).
  function tvHeat() { // the TV's: its settings as they are now, else as the film's news last had them
    const fixed = optionsFixed();
    if (!fixed || typeof option("heatmap") !== "boolean") return (net.info && net.info.heat) || {};
    return { on: option("heatmap"), objects: HEATS.objects[option("heat_objects")], flat: HEATS.flat[option("heat_flat")],
      colours: fixed.palettes[option("heat_colours")], original: option("heat_original") };
  }
  let heatOwn = null;
  try { heatOwn = JSON.parse(localStorage.getItem("spatialvision.heat") || "null"); } catch (e) { heatOwn = null; }
  function heatChoice() {
    const tv = tvHeat();
    const original = typeof tv.original === "boolean" ? tv.original : !!(net.speakers && net.speakers.heat_original);
    const from = Object.assign({ render: tv.on ? "heat" : "classic", objects: tv.objects, flat: tv.flat, colours: tv.colours, original }, heatOwn);
    const first = { objects: "fog", flat: "sheet", colours: "weather" }; // as Kodi's settings have them at first
    const pick = (name, value) => (HEATS[name].includes(value) && (value !== "custom" || Heat.COLOURS.custom) ? value : first[name]);
    return { render: from.render === "heat" ? "heat" : "classic", objects: pick("objects", from.objects),
      flat: pick("flat", from.flat), colours: pick("colours", from.colours),
      original: typeof from.original === "boolean" ? from.original : original };
  }
  // Without a graphics card, dots in place of the fog, balls in place of the sheet.
  const drawable = (look) => (look === "fog" || look === "sheet") && HeatLight.failed() ? (look === "fog" ? "dots" : "balls") : look;
  /** What this page asks web.py for in its address: its heat maps with objects and without, and whether
   * as the listener's speakers play the film ("room") or the original mix ("mix"), as headphones do; "" for none. */
  function heatWant() {
    const c = heatChoice();
    return c.render === "heat" && typeof Heat !== "undefined"
      ? drawable(c.objects) + "," + drawable(c.flat) + "," + (c.original || domeNow() ? "mix" : "room") : "";
  }
  /** The heat map's look now, null for the classic view. */
  function heatLook() {
    const c = heatChoice();
    if (c.render !== "heat" || net.idle || typeof Heat === "undefined" || !net.want) return null;
    if (heatRun.failed !== HeatLight.failed()) { heatRun.failed = HeatLight.failed(); showHeat(); } // other looks are asked for then
    return drawable(net.objects ? c.objects : c.flat);
  }

  // -- brought from moment to moment, as web.py tells them
  const heatRun = { grid: typeof Heat !== "undefined" ? new Heat.Grid() : null, roomGrid: typeof Heat !== "undefined" ? new Heat.Grid() : null,
    map: null, era: null, told: null, room: null, failed: false,
    places: null }; // in the room drawn: where each of the fog's sounds is, and the balls' squares
  function heatFeed(moments) { // the volumes they bring, for the floor: of today's speakers, of the listener's
    if (!heatRun.grid) return;
    for (const m of moments) { if (m.v) heatRun.grid.add(m.v); if (m.rv) heatRun.roomGrid.add(m.rv); }
  }
  function heatForget() {
    if (heatRun.grid) { heatRun.grid.clear(); heatRun.roomGrid.clear(); }
    heatRun.map = null;
  }
  /** The listener's room as web.py told it (net.heatRoom), as heat.js knows it. */
  function heatRoom() {
    if (!net.heatRoom) return null;
    if (heatRun.told !== net.heatRoom) { heatRun.told = net.heatRoom; heatRun.room = Heat.roomOf(net.heatRoom); }
    return heatRun.room;
  }
  function heatAdvance(look, now, domed) {
    const run = heatRun, original = heatChoice().original, room = domed ? Heat.AROUND : original ? Heat.TODAY : heatRoom();
    if (!room) return null; // not told yet
    if (!run.map || run.map.look !== look || run.era !== net.era || run.map.room !== room) {
      run.map = new Heat.Map(look, room.listener ? run.roomGrid : run.grid, room); run.era = net.era;
    }
    const map = run.map;
    if (map.t !== null && now < map.t - 0.5) map.restart(); // back in the film
    for (const m of net.moments) {
      if (m.t > now + 1e-6) break;
      if (map.t !== null && m.t <= map.t + 1e-6) continue;
      map.step(m, !!(net.clock && net.clock.held));
    }
    return map;
  }

  function fan(x, y, fx, fy) { // make_heat.fan, in power; y in the room's units
    const far = Math.hypot(fx, fy);
    if (far < 0.01) return Math.exp(-(x * x + y * y) / 0.10); // the bass in headphones (heat.glsl)
    const along = (x * fx + y * fy) / far, off = Math.abs(x * fy - y * fx) / far;
    const part = clamp(along / far, 0, 1), width = 0.10 + 0.32 * part * Math.min(1, far);
    const over = along > far ? along - far : along < 0 ? -along : 0;
    return Math.exp(-(off * off + over * over) / (width * width)) * 10 ** (-14 * (1 - part) ** 1.5 / 10);
  }
  function hull(points) { // the outline of these, round the outside
    const p = points.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]), cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const lower = [], upper = [];
    for (const q of p) { while (lower.length > 1 && cross(lower[lower.length - 2], lower[lower.length - 1], q) <= 0) lower.pop(); lower.push(q); }
    for (const q of p.reverse()) { while (upper.length > 1 && cross(upper[upper.length - 2], upper[upper.length - 1], q) <= 0) upper.pop(); upper.push(q); }
    return lower.slice(0, -1).concat(upper.slice(0, -1));
  }

  // -- without a graphics card: the balls, a few pictures of each colour, made once
  const heatSprites = new Map();
  function heatSprite(kind, colour, bright, lit) {
    const key = [kind, colour.map(Math.round).join(), bright.toFixed(2), lit.toFixed(2)].join("/");
    let s = heatSprites.get(key);
    if (s) return s;
    const n = kind === "ball" ? 72 : 48, c = n / 2, radius = n / 2 - 1.5;
    s = document.createElement("canvas"); s.width = s.height = n;
    const g = s.getContext("2d"), image = g.createImageData(n, n), d = image.data;
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      const dx = (x + 0.5 - c) / radius, dy = (y + 0.5 - c) / radius, r = Math.hypot(dx, dy), o = 4 * (y * n + x);
      const cover = clamp((1 - r) * radius + 0.5, 0, 1);
      if (!cover) continue;
      const z = Math.sqrt(Math.max(0, 1 - r * r));
      let shade, white;
      if (kind === "ball") { // make_heat.ball: lit from the upper left
        const lean = clamp(-0.42 * dx - 0.62 * dy + 0.66 * z, 0, 1);
        shade = 0.42 + 0.58 * lean ** 0.8;
        const spot = Math.exp(-((dx + 0.36) ** 2 + (dy + 0.44) ** 2) / 0.10);
        white = (spot > 0.8 ? 0.4 : spot > 0.45 ? 0.16 : 0) * lit;
      } else { // make_heat.circle
        shade = 0.62 + 0.38 * z;
        const spot = Math.exp(-((dx + 0.35) ** 2 + (dy + 0.4) ** 2) / 0.12);
        white = (spot > 0.8 ? 0.4 : spot > 0.45 ? 0.16 : 0) * lit;
      }
      const rim = r > 1 - 2.2 / radius ? (kind === "ball" ? 0.85 : 0.5) : 1; // the edge: a dot's darker, a ball's hardly (heat.Balls.RIM)
      for (let k = 0; k < 3; k++) {
        const v = colour[k] * Math.max(0.4, shade * bright) * rim;
        d[o + k] = v + (255 - v) * white;
      }
      d[o + 3] = 255 * cover;
    }
    g.putImageData(image, 0, 0);
    if (heatSprites.size > 400) heatSprites.delete(heatSprites.keys().next().value);
    heatSprites.set(key, s);
    return s;
  }
  const stepLooks = new Map(); // made once: [colour, opacity, lit, how much of its square] of a step of a ball
  function stepLook(kind, step, colours) {
    const key = kind + step + colours;
    let found = stepLooks.get(key);
    if (found) return found;
    const [colour, opacity, lit] = Heat.stepLook(kind, step, colours);
    // make_heat.ball's size
    const B = Heat.BALLS, level = B.COLD + (B.HOT - B.COLD) * step / (B.STEPS - 1);
    const SIZES = [[-70, 0.17], [-52, 0.24], [-38, 0.34], [-30, 0.48], [-24, 0.68], [-15, 0.90], [-7, 1.0]];
    let j = 0;
    while (j < SIZES.length - 2 && level > SIZES[j + 1][0]) j++;
    const radius = (SIZES[j][1] + (SIZES[j + 1][1] - SIZES[j][1]) * clamp((level - SIZES[j][0]) / (SIZES[j + 1][0] - SIZES[j][0]), 0, 1)) / 2;
    found = [colour, opacity, lit, radius];
    stepLooks.set(key, found);
    return found;
  }
  function spriteAt(g, L, centre, radius, sprite, opacity) {
    const [x, y, depth] = project(L, centre), r = L.F * radius / depth;
    g.globalAlpha = opacity;
    g.drawImage(sprite, x - r, y - r, 2 * r, 2 * r);
  }
  // -- and the comets (heat.Comets): of each object a layer of its own, where the brighter of two spots
  // shows, then given to the room as light: [[how far beyond the listener, what draws it]]
  const cometLayers = new Map(); // by object: [canvas, its context]
  function plainComets(chains, colours, see) {
    const C = Heat.COMETS, inks = new Map(), seen = new Set(), found = [], whole = (x) => Math.max(0, Math.round(x));
    const ink = (colour, bright) => { // as light: the colour of the TV's palette, as much as it is opaque
      const key = colour * 64 + bright;
      let made = inks.get(key);
      if (!made) {
        const [rgb, opacity] = Heat.cometInk(colours, colour, bright);
        inks.set(key, made = "rgb(" + rgb.map((v) => Math.round(v * opacity)).join() + ")");
      }
      return made;
    };
    for (const [index, chain] of chains) {
      const spots = chain.map(([x, y, z, wide, bright, level, head]) => {
        const [px, py, near, deep] = see(x, y, z);
        return { x: px, y: py, r: near * wide, bright: C.LEVELS * bright, colour: Heat.stepOf(level), head, deep };
      });
      const last = spots[spots.length - 1];
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (const s of spots) {
        const reach = (s.head ? s.r : C.HALO * Math.max(0.75, s.r)) + 2;
        x0 = Math.min(x0, s.x - reach); y0 = Math.min(y0, s.y - reach); x1 = Math.max(x1, s.x + reach); y1 = Math.max(y1, s.y + reach);
      }
      x0 = Math.max(Math.floor(x0), -W); y0 = Math.max(Math.floor(y0), -H); x1 = Math.min(Math.ceil(x1), 2 * W); y1 = Math.min(Math.ceil(y1), 2 * H);
      if (x1 <= x0 || y1 <= y0) continue;
      seen.add(index);
      let layer = cometLayers.get(index);
      if (!layer) { const canvas = document.createElement("canvas"); layer = [canvas, canvas.getContext("2d")]; cometLayers.set(index, layer); }
      const [canvas, g] = layer, cw = Math.ceil((x1 - x0) * scale), ch = Math.ceil((y1 - y0) * scale);
      if (canvas.width < cw || canvas.height < ch) { canvas.width = Math.max(canvas.width, cw); canvas.height = Math.max(canvas.height, ch); }
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.globalCompositeOperation = "source-over";
      g.clearRect(0, 0, cw, ch);
      g.setTransform(scale, 0, 0, scale, -x0 * scale, -y0 * scale);
      g.globalCompositeOperation = "lighten";
      g.lineCap = "round";
      const segment = (a, b, width, style) => {
        g.strokeStyle = style; g.lineWidth = width;
        g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke();
      };
      const tail = spots.filter((s) => !s.head);
      if (tail.length && last.head) tail.push(last);
      // The glow round the young part of the tail, then the tail: from one look to the next.
      for (let k = 1; k < tail.length; k++) {
        const a = tail[k - 1], b = tail[k], bright = whole((a.bright + (b.head ? C.LEVELS * C.BRIGHT : b.bright)) / 2);
        const r = Math.max(0.75, (a.r + (b.head ? b.r * C.BODY[0] / C.HEAD : b.r)) / 2), colour = Math.round((a.colour + b.colour) / 2);
        if (bright >= C.HAZY) segment(a, b, 2 * C.HALO * r, ink(colour, Math.max(1, Heat.pyRound(bright * C.HAZE))));
      }
      if (last.head) { // its glow: as bright as the TV's at each distance
        const glow = g.createRadialGradient(last.x, last.y, 0, last.x, last.y, last.r);
        for (let k = 0; k <= 8; k++) {
          const far = (k / 8) ** 2, bright = Heat.pyRound(C.LEVELS * C.GLOW * (1 - far) * (1 - far));
          glow.addColorStop(k / 8, bright >= 1 ? ink(last.colour, bright) : "rgb(0,0,0)");
        }
        g.fillStyle = glow;
        g.beginPath(); g.arc(last.x, last.y, last.r, 0, 2 * Math.PI); g.fill();
      }
      for (let k = 1; k < tail.length; k++) {
        const a = tail[k - 1], b = tail[k], bright = whole((a.bright + (b.head ? C.LEVELS * C.BRIGHT : b.bright)) / 2);
        const r = Math.max(0.75, (a.r + (b.head ? b.r * C.BODY[0] / C.HEAD : b.r)) / 2), colour = Math.round((a.colour + b.colour) / 2);
        if (bright >= 1) segment(a, b, 2 * r, ink(colour, bright));
      }
      if (last.head) { // its bright middle
        g.fillStyle = ink(last.colour, C.LEVELS);
        g.beginPath(); g.arc(last.x, last.y, Math.max(0.75, last.r * C.CORE), 0, 2 * Math.PI); g.fill();
      }
      found.push([last.deep, (light) => {
        ctx.save();
        ctx.globalCompositeOperation = "screen"; ctx.globalAlpha = light;
        ctx.drawImage(canvas, 0, 0, cw, ch, x0, y0, cw / scale, ch / scale);
        ctx.restore();
      }]);
    }
    for (const index of [...cometLayers.keys()]) if (!seen.has(index)) cometLayers.delete(index);
    return found;
  }
  /** The comets' heads at that film time: on their way from this moment to the next. */
  function cometHeads(map, now) {
    const next = net.moments.find((m) => m.t > now + 1e-6), told = next && next.t - map.t < 0.2 && next[map.key("d")], here = map.comets.heads;
    if (!told || told.n) return here;
    const w = clamp((now - map.t) / (next.t - map.t), 0, 1), later = new Map(told.h.map(([index, ...head]) => [index, head]));
    return new Map([...here].map(([index, head]) => {
      const to = later.get(index);
      return [index, to && Math.hypot(to[0] - head[0], to[1] - head[1], to[2] - head[2]) <= Heat.COMETS.BREAK ? head.map((v, k) => v + (to[k] - v) * w) : head];
    }));
  }
  /** The heat map instead of the speakers and objects, at that film time, in the room or in the binaural view (`domed`): what
   * draws it in the page, as opaque as told, all of it or one of its halves: 0, what is beyond `middle` (how far from the eye
   * that is), 1, what is before. null if there is nothing to be shown. `ears`: what headphones give then (dome.told). */
  function heatDrawn(L, look, now, domed, middle, ears) {
    const map = now == null ? null : heatAdvance(look, now, domed);
    if (!map || map.t === null) return null;
    const colours = heatChoice().colours, told = { look, when: now, stops: look === "sheet" || look === "balls" ? Heat.flatStops(colours) : Heat.COLOURS[colours] };
    const deep = (p) => toEye(L.b, p)[2] - middle, B = heatRun.places || (heatRun.places = {
      homes: Heat.FOG_PLACES.map((p) => world(...p, Heat.COMETS.CUBE)), cells: Heat.ballCells(DEPTH, () => 0, WALLS), square: Heat.ballCell(WALLS) });
    if (look === "sheet" || look === "balls") {
      if (!map.sources) return null;
      const turns = ears && ears.r; // where the film's own channels are, if not at the usual places
      told.sources = map.sources.map(([[x, y], power]) => { // on the walls, where the fans begin; or on the disc's edge
        if (domed && !x && !y) return [0, 0, power]; // the bass
        const [a, b] = domed ? Dome.heard(x, y, 0, turns) : [x, y], reach = (domed ? Math.hypot(a, b) : Math.max(Math.abs(a), Math.abs(b))) || 1;
        return [a / reach, b / reach * (domed ? 1 : DEPTH), power];
      }).sort((a, b) => b[2] - a[2]);
      told.square = domed ? Dome.CELL : B.square;
      const cells = (domed ? Dome.CELLS : B.cells).map(([x, y]) => [x, y, deep([x, y, 0])]).sort((a, b) => b[2] - a[2]);
      told.cells = cells; told.half = cells.filter((cell) => cell[2] > 0).length;
    } else if (look === "fog") {
      if (!map.levels) return null;
      told.powers = map.levels.map((level) => (level > Heat.SILENT_DB ? Heat.power(level) : 0));
    } else if (map.comets.at === null) return null;
    const see = (x, y, z) => { const p = domed ? Dome.around(x, y, z) : world(x, y, z, Heat.COMETS.CUBE), [px, py, depth] = project(L, p); return [px, py, L.F / depth, depth - middle]; };
    const chains = look === "dots" ? map.comets.chains(now, cometHeads(map, now)) : null;
    if (chains) told.comets = HeatLight.comets(chains, see);
    const [wide, deepest, high] = WALLS, corners = [], ground = domed ? 0 : ROOM.floor; // within the walls
    for (const x of [-wide, wide]) for (const y of [-deepest, deepest]) for (const z of look === "fog" ? [0, high] : [ground]) corners.push(project(L, [x, y, z]));
    const at = { w: W, h: H, scale, L, domed, ground, box: domed ? [1, 1, 1] : WALLS, corners: domed ? null : hull(corners),
      homes: domed ? heatAround || (heatAround = Heat.FOG_PLACES.map((p) => Dome.around(...p))) : B.homes, ear: [0, 0, domed ? 0 : ROOM.ear] };
    if (HeatLight.begin(at, told)) return (half, light = 1) => HeatLight.draw(ctx, half, light);
    if (!HeatLight.failed() || look === "fog") return null; // it is on its way; or another look is, from now on (heatLook)
    if (look === "dots") {
      const found = plainComets(chains, colours, see).sort((a, b) => b[0] - a[0]);
      return (half, light = 1) => found.forEach(([beyond, paint]) => { if (beyond > 0 === !half) paint(light); });
    }
    return (half, light = 1) => (half ? told.cells.slice(told.half) : told.cells.slice(0, told.half)).forEach(([x, y]) => {
      const heard = told.sources.reduce((sum, [fx, fy, power]) => sum + power * fan(x, y, fx, fy), 1e-9);
      const [colour, opacity, lit, part] = stepLook("ball", Heat.stepOf(10 * Math.log10(heard)), colours), radius = part * told.square;
      spriteAt(ctx, L, [x, y, ground + radius], radius, heatSprite("ball", colour, 1, lit), opacity * light); ctx.globalAlpha = 1;
    });
  }
  let heatAround = null; // where each of the fog's sounds is, in the binaural view
  /** How the headphones light up beside it: in its own colours (heatstage.DomeHeat). */
  const heatHeard = (level) => {
    const [opacity, colour] = Heat.look(null, level, Heat.flatStops(heatChoice().colours).map(([db, seen, c]) => [db, Math.max(seen, db > Heat.SILENT_DB ? 0.3 : 0), c]));
    return [level > Heat.SILENT_DB ? opacity : 0, colour];
  };

  // ---- drawing, every frame
  // What the cubes, subwoofers and lines draw on: the room's canvas, or for a moment the speaker
  // layout window's (drawLayout).
  const canvas = $("room"), roomCtx = canvas.getContext("2d");
  let ctx = roomCtx;
  let W = 0, H = 0, scale = 1;
  function resize() {
    const box = canvas.getBoundingClientRect();
    if (!box.width) return; // not in the view
    W = Math.max(1, box.width); H = Math.max(1, box.height);
    scale = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(W * scale); canvas.height = Math.round(H * scale);
    roomLayer.key = ""; seat.key = "";
  }
  new ResizeObserver(resize).observe(canvas);

  // ---- the loading sign: while the room is made (« Préparation… »), the add-on's eye turns its ring over its
  // middle (#loading), as on the main display; then what is in the room comes in as it goes, LOADING_FADE ms.
  // Only after LOADING_AFTER ms of it: a moment without anything to show is not one.
  const LOADING_FADE = 300, LOADING_AFTER = 250;
  const loading = { since: null, shown: false, until: -1e9, place: "" };
  const fadeCanvas = document.createElement("canvas"), fadeCtx = fadeCanvas.getContext("2d");
  /** How much of what is in the room is seen, 0 to 1, as the sign is shown or goes. */
  function loadingLook(preparing, time, L) {
    const sign = $("loading");
    if (preparing) {
      if (loading.since === null) loading.since = time;
      if (!loading.shown && time - loading.since >= LOADING_AFTER) { loading.shown = true; sign.classList.add("on"); }
    } else {
      loading.since = null;
      if (loading.shown) { loading.shown = false; loading.until = time + LOADING_FADE; sign.classList.remove("on"); }
    }
    if (loading.shown || time < loading.until) {
      // Over the room's middle, a little higher, as large as on the main display: 188 of its 640 pixels.
      const [x, y] = project(L, [0, 0, 0.5 * HEIGHT]), size = clamp(0.3 * Math.min(W, 1.6 * H), 120, 340);
      const place = Math.round(x) + "," + Math.round(y - 0.21 * size) + "," + Math.round(size);
      if (place !== loading.place) {
        loading.place = place;
        const [left, top, wide] = place.split(",");
        sign.style.left = left + "px"; sign.style.top = top + "px"; sign.style.width = wide + "px";
      }
    }
    return loading.shown ? 0 : clamp(1 - (loading.until - time) / LOADING_FADE, 0, 1);
  }

  /** What is heard then, for the list, when the room is not drawn. */
  function heardAt(state, time) {
    if (!state) return [];
    const peak = domeNow() || lookNow.mixed ? 1 : peakOf(layoutOf(lookNow));
    return state.objects.filter((o) => o[4] > 0.004)
      .map(([index, x, y, z, light, stir]) => [index, x, y, z / peak, light, tint(Math.round(z / peak * 40) / 40), moves(index, x, y, z, stir, time)]);
  }
  // While the film is paused, or none plays, nothing moves: drawn ten times a second is then enough for what one changes,
  // and a tablet keeps its battery. As quick as ever as soon as anything is touched, told or turned.
  const REST_EVERY = 100, STIRRED = 700; // ms
  let stirred = 0, drawnLast = 0;
  const stir = () => { stirred = performance.now(); };
  for (const kind of ["pointerdown", "pointermove", "wheel", "keydown", "click", "resize", "focus"]) addEventListener(kind, stir, { capture: true, passive: true });
  function rests(time) {
    return (net.idle || !net.clock || net.clock.held) && !(options.peaks && falling) && !loading.shown && time > loading.until && !cam.glide && !aim.on
      && time - cam.moved > STIRRED && time - stirred > STIRRED;
  }
  function draw(time) {
    if (time - drawnLast < REST_EVERY && rests(time)) { requestAnimationFrame(draw); return; }
    drawnLast = time;
    // While the speaker layout window is over it, the room waits: nothing of it is seen. Nor does a view without any of it need it.
    if (layoutShown() || !placed.size) { requestAnimationFrame(draw); return; }
    if (Math.min(window.devicePixelRatio || 1, 2) !== scale) resize(); // on another display now
    if (!placed.has("scene")) {
      const now = drawnNow(), state = net.idle ? null : at(now);
      showState(now, state, heardAt(state, time), time);
      requestAnimationFrame(draw);
      return;
    }
    glide(time);
    if (!W) resize();
    useRoom(pageRoom()); // another since the last frame: drawn so from now on
    useHome();
    if (domeNow()) { drawDome(domeNow(), time); requestAnimationFrame(draw); return; }
    const L = lens(basis(cam.yaw, cam.pitch), W, H);
    drawRoom(L, W, H, scale);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = blacks.room ? BACKGROUNDS.black : BACKGROUNDS.usual; ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(roomLayer.canvas, 0, 0);
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.lineCap = "round";

    const info = lookNow, now = drawnNow(), state = net.idle ? null : at(now);
    // While the room is made, the loading sign; then what is in it comes in: drawn aside, see below.
    const appear = loadingLook(net.connected && !net.idle && !state, time, L);
    let seatPaint = null;
    if (appear < 1) {
      if (fadeCanvas.width !== canvas.width || fadeCanvas.height !== canvas.height) {
        fadeCanvas.width = canvas.width; fadeCanvas.height = canvas.height;
      }
      fadeCtx.setTransform(1, 0, 0, 1, 0, 0);
      fadeCtx.clearRect(0, 0, fadeCanvas.width, fadeCanvas.height);
      fadeCtx.setTransform(scale, 0, 0, scale, 0, 0);
      fadeCtx.lineCap = "round";
      ctx = fadeCtx;
    }
    const kind = CUBES[info.cubes] || CUBES.glass, half = kind.half, size = kind.ball / UNIT;
    const floor = [], things = [], layout = layoutOf(info);
    bases = [];
    const seatKind = info.seat_kind in SEATS || info.seat_kind === "none" ? info.seat_kind : "armchair";
    const seatLight = seatKind === "none" ? 0 : info.seat ?? 1, seatDepth = toEye(L.b, [0, 0.05, 0.2 - seatSink(seatKind)])[2];
    // A wide seat hides what is below a speaker in front of the listener: that is drawn before it.
    const hides = seatLight > 0 && seatKind in SEAT_HIDES ? SEAT_HIDES[seatKind] : null;
    // The heat map, in place of the objects and the speakers.
    const look = heatLook();
    const heat = look && heatDrawn(L, look, now, false, seatDepth);
    if (heat && (look === "fog" || look === "sheet")) heat(0);
    else if (heat) for (const half of [0, 1]) things.push({ depth: seatDepth + (half ? -0.002 : 0.002), draw: () => heat(half) });

    // The speakers, unless only the objects are wanted: where the listener has them.
    if (!info.alone && !look) {
      const always = Boolean(info.always) && !(net.idle && !state); // when nothing plays, all are there, unlit
      layout.names.forEach((name, n) => {
        if (layout.kinds[n] === "sub") return;
        const [x, y, z] = stood(layout.places[n]), centre = world(x, y, z, half);
        let [light, colour] = heard(state && state.levels ? state.levels[n] : null);
        if (!state) { light = net.idle ? 0.15 : 0; colour = DARK; }
        const depth = toEye(L.b, centre)[2];
        // « Enceintes au repos » shown: in grey, below its own colour, but one up high with multichannel sound
        const rests = always && (z <= EAR || info.high !== false);
        if (light <= 0 && !rests) return;
        // « Pieds des enceintes »: in the high room, its stand, as the TV has it: seen while it is
        if (FLOATING && z <= EAR && (state || net.idle)) {
          stand(things, L, centre, half, size, info.stands, hides !== null && y > hides ? Math.max(depth + 0.031, seatDepth + 0.01) : depth + 0.031);
        }
        const faces = cubeFaces(L, centre, half), solid = info.cubes === "solid", [grey, faint] = REST[solid ? "solid" : "glass"];
        if (light > 0) things.push({ depth: depth + 0.03, draw: () => cubeBack(faces, colour, light, solid) });
        things.push({ depth: depth - 0.03, draw: () => {
          if (rests) cubeFront(L, faces, grey, faint, solid);
          if (light > 0) cubeFront(L, faces, colour, light, solid);
        } });
        if (info.lines !== false && z > EAR && state) {
          stem(things, L, centre, half, GREY, 1, underStand(centre, hides !== null && y > hides ? Math.max(depth + 0.031, seatDepth + 0.01) : depth + 0.031));
          floor.push(() => shadow(L, centre, size, GREY, 1));
        }
      });
      // The subwoofers, each as loud as the bass: those at the back see-through, their driver toward the room.
      // Silent, one is not seen, as a speaker is not, unless always shown; when nothing plays, the room shows it unlit.
      if (info.bass || always) for (const n of layout.subs) {
        const [x, y] = layout.places[n], centre = world(x, y, 0, half, true), rear = y < 0;
        const [light, colour] = heard(state && state.levels ? state.levels[n] : null);
        if (light <= 0 && !(net.idle && !state) && !always) continue;
        const faces = cubeFaces(L, centre, half);
        // on the floor in every room, its wave around it, unless « Onde des caissons » hides it
        if (info.wave !== false) floor.push(() => waves(L, centre, half, colour, light, rear));
        things.push({ depth: toEye(L.b, centre)[2], draw: () => subwoofer(L, faces, centre, half, colour, light, rear, info.cubes !== "solid", always) });
      }
    }
    // The objects; with the heat map, only for their list.
    const listed = [], peak = lookNow.mixed ? 1 : peakOf(layout); // « Mixage d'origine »: as high as the film has them
    if (state) {
      const large = largeNow(state, info, look, false);
      const put = (x, y, z, light, stir, tone = z / peak, left = 1) => { // left: how much of it is not in a sound that grows
        const centre = world(x, y, z, half), colour = tint(Math.round(tone * 40) / 40), depth = toEye(L.b, centre)[2];
        if (light * left > 0.004) things.push({ depth, draw: () => sphere(L, centre, size, colour, light * left) });
        // Its line to the floor and its shadow there: for all, for those on their way, or none. In the high
        // room those at ear height are up in the air too: each has its own.
        const marks = info.marks || "all", strong = left * (marks === "all" ? 1 : marks === "moving" ? stir || 0 : 0);
        if (light > 0.004 && (z > EAR || FLOATING) && strong > 0.01) {
          stem(things, L, centre, 0.34 * size, colour, strong, depth + 0.001);
          floor.push(() => shadow(L, centre, size, colour, strong));
        }
        return [depth, colour];
      };
      for (const [index, x, y, z, light, stir] of state.objects) {
        if (light <= 0.004) continue;
        listed.push([index, x, y, z / peak, light, tint(Math.round(z / peak * 40) / 40), moves(index, x, y, z, stir, time)]);
        if (!look) put(x, y, z, light, stir, z / peak, large ? large.left(index) : 1);
      }
      if (large) { // its one ball, and its globe beyond all that is in it
        const { place: [x, y, z], tone, light, stir, middle, reach, strong } = large, [depth, colour] = put(x, y, z, light, stir, tone);
        things.push({ depth: Math.max(depth, toEye(L.b, middle)[2]) + 0.4, draw: () => globe(L, middle, reach, colour, strong) });
      }
    }
    // The seat, as far back as its middle; the radar on the floor, under all.
    if (seatLight > 0) {
      const fine = time - cam.moved > 180 && !cam.glide;
      const paint = () => {
        const place = seatPicture(L, W, H, scale, fine, seatKind);
        ctx.globalAlpha = seatLight;
        if (place) ctx.drawImage(seat.canvas, place[0], place[1], place[2], place[3]);
        else if (seat.failed) plainSeat(ctx, L, seatKind);
        ctx.globalAlpha = 1;
      };
      if (seatKind === "radar") floor.push(paint);
      else things.push({ depth: seatDepth, draw: paint });
      seatPaint = paint;
    }
    floor.forEach((f) => f());
    bases.forEach((each) => base(L, each));
    things.sort((a, b) => b.depth - a.depth).forEach((t) => t.draw());
    if (ctx === fadeCtx) {
      // The seat was there all along, as it was; all else over it, as much as it has come in.
      ctx = roomCtx;
      if (seatPaint) seatPaint();
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.globalAlpha = appear;
      ctx.drawImage(fadeCanvas, 0, 0);
      ctx.globalAlpha = 1;
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
    }

    showState(now, state, listed, time);
    requestAnimationFrame(draw);
  }

  /** Whether that object moves: a step from where it was last seen still, or Kodi says it is on its way. */
  function moves(index, x, y, z, stir, time) {
    const still = stillAt.get(index);
    if (!still || Math.hypot(x - still[0], y - still[1], z - still[2]) > 0.01 || (stir || 0) > 0.05) {
      if (still) movedAt.set(index, time);
      stillAt.set(index, [x, y, z]);
    }
    return time - (movedAt.get(index) ?? -1e9) < MOVING_FOR;
  }
  /** The binaural view (dome.js), as domestage.py has it: the objects around the listener, each with its shadow on the disc
   * and its line down to it, between the light of the channels. */
  function drawDome(dome, time) {
    const L = lens(basis(cam.yaw, cam.pitch, 0), W, H, cam.zoom, Dome.FRAME), info = lookNow;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = blacks.room ? BACKGROUNDS.black : BACKGROUNDS.usual; ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.lineCap = "round";
    const now = drawnNow(), state = net.idle ? null : at(now), appear = loadingLook(net.connected && !net.idle && !state, time, L);
    const look = heatLook(), ears = state && state.ears, heat = look && heatDrawn(L, look, now, true, Dome.DISTANCE, ears); // the heat map, in place of all that is heard
    const listed = [], beyond = [], before = [], shadows = [], marks = info.marks || "all";
    const large = state && largeNow(state, info, look, true);
    const put = (centre, z, light, stir, left = 1) => {
      const colour = tint(Math.round(z * 40) / 40), depth = Dome.ahead(L, centre);
      if (light <= 0.004) return colour;
      const strong = (marks === "all" ? 1 : marks === "moving" ? stir || 0 : 0) * left * appear * (1 - Dome.lying(L)), group = depth > 0 ? beyond : before;
      const [px, py, near] = project(L, centre), foot = project(L, [centre[0], centre[1], 0]), edge = L.F * Dome.EDGE / near;
      const across = foot[0] - px, down = foot[1] - py, long = Math.hypot(across, down); // its line, from wherever it is seen
      if (strong > 0.01 && long > 1.1 * edge) {
        shadows.push(() => shadow(L, centre, 2.5 * Dome.SHADOW, colour, strong));
        const hidden = edge / long, start = [px + hidden * across, py + hidden * down]; // what is behind the ball is not drawn
        const line = (from, to) => () => {
          ctx.strokeStyle = rgba(colour, 0.38 * strong); ctx.lineWidth = 2 * L.F / Dome.FOCAL; ctx.lineCap = "butt";
          ctx.beginPath(); ctx.moveTo(from[0], from[1]); ctx.lineTo(to[0], to[1]); ctx.stroke();
          ctx.lineCap = "round";
        };
        // What the listener hides of it is drawn beyond them: from where it goes into them on, or all of it behind them (domestage.py).
        const there = Dome.ahead(L, [centre[0], centre[1], 0]), crown = dome.listener > 0 ? Dome.crown(centre[0], centre[1], dome.headphones !== false) : 0;
        const enters = project(L, [centre[0], centre[1], crown]);
        if (depth > 0 || (there <= 0 && !crown)) group.push([depth + 1e-4, line(start, foot)]);
        else if (crown && (enters[0] - start[0]) * across + (enters[1] - start[1]) * down > 0) {
          before.push([depth + 1e-4, line(start, enters)]); beyond.push([there, line(enters, foot)]);
        } else beyond.push([there, line(start, foot)]);
      }
      group.push([depth, () => sphere(L, centre, Dome.BALL, colour, light * left * appear)]);
      return colour;
    };
    for (const [index, x, y, z, light, stir] of state ? state.objects : []) {
      if (light <= 0.004) continue;
      listed.push([index, x, y, z, light, tint(Math.round(z * 40) / 40), moves(index, x, y, z, stir, time)]);
      if (!look) put(Dome.around(x, y, z), z, light, stir, large ? large.left(index) : 1);
    }
    if (large) {
      const { place, tone, light, stir, middle, reach, strong } = large, colour = put(place, tone, light, stir);
      beyond.push([Infinity, () => globe(L, middle, reach, colour, strong * appear)]);
    }
    const all = (group) => () => group.sort((a, b) => b[0] - a[0]).forEach((each) => each[1]());
    const fine = time - cam.moved > 180 && !cam.glide, flat = look === "sheet";
    Dome.draw(ctx, L, W, H, scale, fine, { look: dome.look, listener: dome.listener, sounds: ears && !look ? ears.c : [], bass: ears && !look ? ears.b : -100,
      ears: ears ? ears.e : [-100, -100], heard: look ? heatHeard : (db) => lightOf(LAYERS.base, db), heardBass: (db) => lightOf(LAYERS.bass, db),
      heardEars: look ? heatHeard : (db) => lightOf(LAYERS.phones, db), heights: LAYERS.height, headphones: dome.headphones, when: now || 0, appear },
    { flat: () => (heat && flat ? heat(0, appear) : shadows.forEach((f) => f())), beyond: heat && !flat ? () => heat(0, appear) : all(beyond),
      before: heat && !flat ? () => heat(1, appear) : all(before) });
    showState(now, state, listed, time);
  }

  function cubeBack(faces, colour, light, solid) {
    if (solid) return;
    for (const f of faces) if (!f.facing) fillFace(ctx, f.points, rgba(colour.map((v) => v * f.light), 0.75 * light));
  }
  // Solid, its faces a little darker than its colour, so that its edges are seen all round it as the
  // glass cube's are (make_media.SOLID_FACES).
  const SOLID_FACES = 0.8;
  function cubeFront(L, faces, colour, light, solid) {
    for (const f of faces) {
      if (!f.facing) continue;
      fillFace(ctx, f.points, rgba(colour.map((v) => v * f.light * (solid ? SOLID_FACES : 1)), (solid ? 1.0 : 0.18) * light));
    }
    for (const f of faces) if (f.facing) strokeFace(ctx, f.points, rgba(colour, (solid ? 1.0 : 0.75) * light), 0.65 * L.lw);
  }
  function sphere(L, centre, size, colour, light) {
    const [x, y, depth] = project(L, centre), wide = L.F * size / depth;
    ctx.globalAlpha = clamp(light, 0, 1);
    ctx.drawImage(ball(colour, wide * scale), x - wide / 2, y - wide / 2, wide, wide);
    ctx.globalAlpha = 1;
  }
  /** The sound that grows, as it is drawn: null if there is none, « Taille des objets » is off, or a heat map is shown instead. */
  function largeNow(state, info, look, dome) {
    if (!state.large || !info.sizes || look || state.large.dome !== dome) return null;
    const { n, parts } = state.large;
    return { place: n.slice(0, 3), tone: n[3], light: n[4], stir: n[5], middle: n.slice(6, 9), reach: n[9], strong: n[10],
      left: (index) => 1 - (parts.get(index) || 0) ** 2 }; // what is left of an object's own ball
  }
  // The globe's lines (swell.py's CIRCLES and UPRIGHT) on a ball 1 wide: [how opaque, its points]
  const TURNS = 72, GLOBE_LINES = [-50, -25, 0, 25, 50].map((up) => [up ? 0.34 : 0.6, (a) => [Math.cos(up * Math.PI / 180) * Math.cos(a), Math.cos(up * Math.PI / 180) * Math.sin(a), Math.sin(up * Math.PI / 180)]])
    .concat([0, 1, 2, 3, 4, 5].map((k) => [0.34, (a) => [Math.cos(a) * Math.cos(k * Math.PI / 6), Math.cos(a) * Math.sin(k * Math.PI / 6), Math.sin(a)]]))
    .map(([light, of]) => [light, Array.from({ length: TURNS + 1 }, (_, k) => of(2 * Math.PI * k / TURNS))]);
  /** The globe around a sound that grows, as globe.py draws it: a light body, its lines, those on its far side fainter, its edge. */
  function globe(L, middle, reach, colour, strong) {
    if (strong <= 0.004) return;
    const eye = middle.map((v, k) => (L.b.c[k] - v) / reach), far = Math.hypot(...eye);
    if (far <= 1.001) return; // seen from inside
    const seen = (n) => project(L, n.map((v, k) => middle[k] + reach * v));
    // Its edge: where the ways from the eye only touch it
    const ahead = eye.map((v) => v / far), side = Math.hypot(ahead[0], ahead[1]) > 1e-6 ? [-ahead[1], ahead[0], 0] : [1, 0, 0], long = Math.hypot(...side);
    const a = side.map((v) => v / long), b = [ahead[1] * a[2] - ahead[2] * a[1], ahead[2] * a[0] - ahead[0] * a[2], ahead[0] * a[1] - ahead[1] * a[0]];
    const wide = Math.sqrt(1 - 1 / (far * far)), edge = Array.from({ length: TURNS }, (_, k) => {
      const c = Math.cos(2 * Math.PI * k / TURNS) * wide, s = Math.sin(2 * Math.PI * k / TURNS) * wide;
      return seen(ahead.map((v, i) => v / far + a[i] * c + b[i] * s));
    });
    const half = TURNS / 2, across = (k) => [0, 1].map((i) => (edge[k][i] - edge[k + half][i]) / 2), one = across(0), other = across(TURNS / 4);
    const centre = [0, 1].map((i) => edge.reduce((sum, p) => sum + p[i], 0) / TURNS);
    ctx.save();
    ctx.lineJoin = "round"; ctx.lineCap = "butt";
    const way = (points) => { ctx.beginPath(); points.forEach((p, k) => (k ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]))); ctx.closePath(); };
    way(edge);
    ctx.save();
    ctx.transform(one[0], one[1], other[0], other[1], centre[0], centre[1]);
    const body = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
    for (const [at, v] of [[0, 0.05], [0.8, 0.07], [1, 0.1]]) body.addColorStop(at, rgba(colour, v * strong));
    ctx.fillStyle = body; ctx.fill();
    ctx.restore();
    const paths = new Map(); // of the lines as opaque: all at once
    for (const [light, points] of GLOBE_LINES) {
      let last = null;
      const places = points.map(seen);
      for (let k = 0; k < TURNS; k++) {
        const [p, q] = [points[k], points[k + 1]], near = p.reduce((sum, v, i) => sum + (v + q[i]) / 2 * eye[i], 0) > 1;
        const v = light * (near ? 1 : 0.3);
        if (!paths.has(v)) paths.set(v, new Path2D());
        const path = paths.get(v);
        if (last !== v) path.moveTo(places[k][0], places[k][1]);
        path.lineTo(places[k + 1][0], places[k + 1][1]);
        last = v;
      }
    }
    ctx.lineWidth = 1.1 * L.lw;
    for (const [v, path] of [...paths].sort((x, y) => x[0] - y[0])) { ctx.strokeStyle = rgba(colour, v * strong); ctx.stroke(path); }
    way(edge);
    ctx.strokeStyle = rgba(colour, 0.5 * strong); ctx.lineWidth = L.lw; ctx.stroke();
    ctx.restore();
  }
  let bases = []; // of the stands in the frame being drawn: { x, y, rim, depth }
  const baseAt = ([x, y]) => bases.find((each) => Math.hypot(x - each.x, y - each.y) < BASE_ROUND);
  /** How far back the line of a speaker up high is drawn: behind the stand right below it. */
  const underStand = (centre, depth) => { const at = baseAt(centre); return at ? Math.max(depth, at.depth + 0.001) : depth; };
  /** The two ends of a line from `below` that middle down to the floor, or to the base there; within the walls. */
  function ends(L, centre, below, inside) {
    const x = clamp(centre[0], inside - WALLS[0], WALLS[0] - inside), y = clamp(centre[1], inside - WALLS[1], WALLS[1] - inside);
    return [project(L, [x, y, centre[2] - below]), project(L, [x, y, baseAt(centre) ? BASE_THICK : 0])];
  }
  function stem(things, L, centre, below, colour, strong, depth) {
    things.push({ depth, draw: () => {
      const [top, foot] = ends(L, centre, below, LINE_IN);
      if (top[1] >= foot[1] - 1) return;
      ctx.beginPath(); ctx.moveTo(top[0], top[1]); ctx.lineTo(foot[0], foot[1]);
      ctx.strokeStyle = rgba(colour, STEM_LIGHT * strong); ctx.lineWidth = 1.6 * L.lw; ctx.stroke();
    } });
  }
  // A dark stand: a bar from the floor up to its speaker, as wide at each end as it is seen from there.
  const STAND_STOPS = [0, 0.02, 0.06, 0.12, 0.2, 0.35, 0.5, 0.65, 0.8, 0.88, 0.94, 0.98, 1].map((at) => {
    const lit = Math.pow(1 - (2 * at - 1) * (2 * at - 1), 0.6);
    return [at, rgba(STAND_EDGE.map((e, i) => Math.round(e + (STAND_MIDDLE[i] - e) * lit)), 1)];
  });
  function bar(things, L, centre, below, size, depth) {
    things.push({ depth, draw: () => {
      const it = still(L, 2, centre, below + 100 * size, () => barOf(L, centre, below, size));
      if (it) { ctx.fillStyle = it.fill; ctx.fill(it.way); }
    } });
  }
  function barOf(L, centre, below, size) {
    const [top, foot] = ends(L, centre, below, STAND_IN);
    const dx = foot[0] - top[0], dy = foot[1] - top[1], long = Math.hypot(dx, dy);
    if (dy <= 1) return null;
    const half = (end) => L.F * size * 0.8 * STAND_WIDTH / end[2] / 2, a = half(top), b = half(foot);
    const nx = dy / long, ny = -dx / long; // across it, to the right
    const mx = (top[0] + foot[0]) / 2, my = (top[1] + foot[1]) / 2, m = (a + b) / 2;
    const fill = ctx.createLinearGradient(mx - nx * m, my - ny * m, mx + nx * m, my + ny * m), way = new Path2D();
    for (const [at, colour] of STAND_STOPS) fill.addColorStop(at, colour);
    way.moveTo(top[0] - nx * a, top[1] - ny * a); way.lineTo(top[0] + nx * a, top[1] + ny * a);
    way.lineTo(foot[0] + nx * b, foot[1] + ny * b); way.lineTo(foot[0] - nx * b, foot[1] - ny * b);
    way.closePath();
    return { fill, way };
  }
  // A speaker's stand (« Pieds des enceintes »): dark, a thin bar; light, as the line below one up high; none. On its
  // base, drawn over what else is on the floor. From an add-on before the choice, true is "dark" and false "none".
  function stand(things, L, centre, half, size, chosen, depth) {
    const style = chosen === false ? "none" : STANDS.includes(chosen) ? chosen : "dark";
    if (style === "none") return;
    bases.push({ x: centre[0], y: centre[1], rim: BASE_RIM[style], depth });
    if (style === "dark") bar(things, L, centre, half, size, depth);
    else stem(things, L, centre, half, GREY, 1, depth);
  }
  /** A stand's base: what the walls leave of a flat round plate. */
  function base(L, { x, y, rim }) {
    still(L, 3, [x, y, 0], 0, () => baseWay(L, x, y)).forEach(([way, part]) => { ctx.fillStyle = rgba(rim.map((c) => c * part), 1); ctx.fill(way); });
  }
  function baseWay(L, x, y) {
    const outline = (less, up) => DISC.map(([a, b]) => project(L, [
      clamp(x + (BASE_ROUND - less) * a, less - WALLS[0], WALLS[0] - less),
      clamp(y + (BASE_ROUND - less) * b, less - WALLS[1], WALLS[1] - less), up]));
    const face = outline(0, BASE_THICK);
    return [[hull(outline(0, 0).concat(face)), BASE_SIDE], [face, 1], [outline(RIM_WIDE, BASE_THICK), BASE_TOP]].map(([points, part]) => {
      const way = new Path2D();
      points.forEach((p, k) => { if (k) way.lineTo(p[0], p[1]); else way.moveTo(p[0], p[1]); });
      way.closePath();
      return [way, part];
    });
  }
  // The light below a line on the floor, as the TV's shadow.png: 0.8 of the ball across, as bright as
  // (1 - r) ^ 1.2 from its middle out.
  const DISC = Array.from({ length: 72 }, (_, k) => [Math.sin(k * Math.PI / 36), Math.cos(k * Math.PI / 36)]);
  const SHADOW_STOPS = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1].map((r) => [r, Math.pow(1 - r, 1.2)]);
  const shadowFills = new Map(), ROUND = new Path2D(); // the light of each colour, 1 wide; and what is within that
  ROUND.arc(0, 0, 1, 0, 2 * Math.PI);
  function shadowFill(colour) {
    const key = colour[0] * 65536 + colour[1] * 256 + colour[2];
    let fill = shadowFills.get(key);
    if (!fill) {
      fill = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
      for (const [at, part] of SHADOW_STOPS) fill.addColorStop(at, rgba(colour, SHADOW_LIGHT * part));
      if (shadowFills.size > 200) shadowFills.clear();
      shadowFills.set(key, fill);
    }
    return fill;
  }
  function shadow(L, centre, size, colour, strong) {
    const r = size * 0.4, c = project(L, [centre[0], centre[1], 0]);
    const ex = project(L, [centre[0] + r, centre[1], 0]), ey = project(L, [centre[0], centre[1] + r, 0]);
    ctx.save();
    const [wide, deep] = WALLS, dome = domeNow(); // it lies on the floor, or on the binaural view's disc: nothing of it beyond
    if (dome ? Math.hypot(centre[0], centre[1]) + r > 0.99 : Math.abs(centre[0]) + r > wide || Math.abs(centre[1]) + r > deep) {
      ctx.clip(wayRound(still(L, 4, [wide, deep, 0], dome ? 1 : 0, () => (dome ? DISC : [[-wide, -deep], [-wide, deep], [wide, deep], [wide, -deep]]).map(([x, y]) => project(L, [x, y, 0])))));
    }
    ctx.transform(ex[0] - c[0], ex[1] - c[1], ey[0] - c[0], ey[1] - c[1], c[0], c[1]);
    ctx.globalAlpha *= clamp(strong, 0, 1);
    ctx.fillStyle = shadowFill(colour); ctx.fill(ROUND);
    ctx.restore();
  }
  const circle = (L, centre, half, radius, y) => still(L, 5, [centre[0], y, centre[2]], half + 100 * radius, () => circleOf(L, centre, half, radius, y));
  function circleOf(L, centre, half, radius, y) { // on the face of the box towards the seat
    const out = [];
    for (let k = 0; k < 36; k++) {
      const a = (2 * Math.PI * k) / 36;
      out.push(project(L, [centre[0] + radius * half * Math.cos(a), y, centre[2] + radius * half * Math.sin(a)]));
    }
    return out;
  }
  // A subwoofer: a dark box whose driver, on the face toward the room, lights up as loud as the bass.
  // At the back of the room that face is seldom seen: the box is then see-through, VEIL opaque, and its
  // driver shows through it, a little veiled (as textures.seethrough draws it for the TV).
  // With glass cubes it is of glass too, as make_media.subwoofer's subglass_: faint faces, soft grey edges,
  // its driver seen through them; over them its edges again (subedge_), in the colour of how loud the bass is.
  const VEIL = 0.65, BOX_EDGE = [150, 157, 170], GLASS_EDGE = [176, 182, 194], GLASS_FAR = [170, 176, 188];
  const GLASS_LIGHT = { 2: 1, 1: 0.86, 0: 0.6 }; // of each face, as GLASS_SHADES
  const GLASS_SHADES = { 2: [150, 156, 168], 1: [129, 134, 144], 0: [90, 94, 101] };
  function subwoofer(L, faces, centre, half, colour, light, rear, glass, rests) {
    const shades = { 2: [74, 77, 83], 1: [50, 52, 56], 0: [34, 35, 38] };
    const room = rear ? 3 : 2, y = centre[1] + (rear ? half : -half); // the face toward the room
    const rings = [[0.78, [70, 74, 82]], [0.62, [20, 22, 27]], [0.56, [38, 40, 46]], [0.24, [66, 70, 78]]];
    const driver = (edge, opaque = 1, line = BOX_EDGE, strong = 0.5) => {
      for (const [radius, shade] of rings) fillFace(ctx, circle(L, centre, half, radius, y), rgba(shade, opaque));
      if (edge) strokeFace(ctx, circle(L, centre, half, 0.78, y), rgba(line, strong), 0.3 * L.lw);
    };
    const lit = (strong) => {
      if (light <= 0) return;
      fillFace(ctx, circle(L, centre, half, 0.98, y), rgba(colour, 0.3 * light * strong));
      for (const [radius, part] of [[0.78, 1], [0.62, 0.07], [0.56, 0.62], [0.24, 1]]) {
        fillFace(ctx, circle(L, centre, half, radius, y), rgba(colour.map((v) => v * part), light * strong));
      }
    };
    // In the TV's order (make_media.subwoofer): the side, the top, then the face toward the seat, each
    // with its edges; the far ones first: toward the room, the other side, the bottom.
    const NEAR = [4, 5, 0, 1, 2, 3], FAR = [2, 3, 4, 5, 0, 1]; // of FACES
    if (glass) {
      for (const k of FAR) if (!faces[k].facing) fillFace(ctx, faces[k].points, rgba([96, 101, 112], 0.10));
      if (!faces[room].facing) { driver(true, 0.45, GLASS_FAR, 0.28); lit(0.85); }
      for (const k of FAR) if (!faces[k].facing) strokeFace(ctx, faces[k].points, rgba(GLASS_FAR, 0.14), 0.45 * L.lw);
      for (const k of NEAR) if (faces[k].facing) fillFace(ctx, faces[k].points, rgba(GLASS_SHADES[FACES[k][0]], 0.10));
      if (faces[room].facing) { driver(true, 0.55, GLASS_EDGE, 0.35); lit(1); }
      for (const k of NEAR) if (faces[k].facing) strokeFace(ctx, faces[k].points, rgba(GLASS_EDGE, 0.45), 0.5 * L.lw);
      // « Enceintes au repos » shown: its edges in grey, below those of the bass
      for (const [tint, strong] of [[REST.glass[0], rests ? REST_EDGES : 0], [colour, light]]) {
        if (strong <= 0) continue;
        for (const k of FAR) if (!faces[k].facing) strokeFace(ctx, faces[k].points, rgba(tint, 0.22 * strong), 0.45 * L.lw);
        for (const k of NEAR) {
          if (!faces[k].facing) continue;
          fillFace(ctx, faces[k].points, rgba(tint.map((v) => v * GLASS_LIGHT[FACES[k][0]]), 0.10 * strong));
          strokeFace(ctx, faces[k].points, rgba(tint, 0.9 * strong), 0.5 * L.lw);
        }
      }
      return;
    }
    if (!rear) {
      for (const k of NEAR) {
        const f = faces[k];
        if (!f.facing) continue;
        fillFace(ctx, f.points, rgba(shades[FACES[k][0]], 1));
        strokeFace(ctx, f.points, rgba(BOX_EDGE, 0.75), 0.5 * L.lw);
      }
      if (faces[room].facing) { driver(false); lit(1); } // its driver looks at the seat
    } else {
      const behind = { 1: [30, 31, 35], 0: [26, 27, 30], 2: [22, 23, 26] }; // the faces away from here
      for (const k of FAR) if (!faces[k].facing) fillFace(ctx, faces[k].points, rgba(behind[FACES[k][0]], VEIL));
      if (!faces[room].facing) driver(true);
      for (const k of FAR) if (!faces[k].facing) strokeFace(ctx, faces[k].points, rgba(BOX_EDGE, 0.30), 0.5 * L.lw);
      for (const k of NEAR) {
        if (!faces[k].facing) continue;
        fillFace(ctx, faces[k].points, rgba(shades[FACES[k][0]], VEIL));
        strokeFace(ctx, faces[k].points, rgba(BOX_EDGE, 0.75), 0.5 * L.lw);
      }
      if (faces[room].facing) { driver(true); lit(1); } else lit(1 - VEIL / 2); // as through tinted glass
    }
    // Its edges in front, in the colour of how loud the bass is, as the glass box's (subrim_).
    if (light <= 0) return;
    for (const k of NEAR) {
      if (!faces[k].facing) continue;
      fillFace(ctx, faces[k].points, rgba(colour.map((v) => v * GLASS_LIGHT[FACES[k][0]]), 0.10 * light));
      strokeFace(ctx, faces[k].points, rgba(colour, 0.9 * light), 0.5 * L.lw);
    }
  }
  function waves(L, centre, half, colour, light, rear) { // on the floor, toward the room
    if (light <= 0) return;
    for (const [radius, strong, width] of [[0.135, 0.95, 1.2], [0.195, 0.68, 1.1], [0.255, 0.42, 1.0]]) {
      const way = still(L, 6, [centre[0], centre[1], radius], rear ? 1 : 0, () => {
        const made = new Path2D();
        for (let k = 0; k <= 48; k++) {
          const a = (rear ? 0 : Math.PI) + (Math.PI * k) / 48;
          const p = project(L, [centre[0] + radius * Math.cos(a), centre[1] + radius * Math.sin(a), 0.002]);
          k ? made.lineTo(p[0], p[1]) : made.moveTo(p[0], p[1]);
        }
        return made;
      });
      ctx.strokeStyle = rgba(colour, strong * light * 0.16); ctx.lineWidth = 2.6 * width * L.lw; ctx.stroke(way);
      ctx.strokeStyle = rgba(colour, strong * light); ctx.lineWidth = width * L.lw; ctx.stroke(way);
    }
  }

  // ---- what the page says besides the room
  // Each meter: its notched cells, with the level in them and, behind it, the shade of the loudest of
  // late; over them, not notched, the line of that loudest.
  // One meter for each of the listener's speakers, as the add-on lists them (info.layout.meters): the
  // floor, then one for all the subwoofers, then those up high. Made again when that list changes.
  let meterFills = [], meterShades = [], meterPeaks = [], meterOf = [], meterKey = "";
  const meterScale = document.createElement("div");
  meterScale.className = "scale";
  meterScale.innerHTML = '<div class="ticks">' + LEVELS.map((db) => '<span style="top:' + (db / FOOT * 100) + '%">'
    + String(db).replace("-", "−") + "</span>").join("") + '</div><div class="name">dB</div>';
  $("meters").appendChild(meterScale);
  // Beside their title, the 7.1.4.
  let metersText = "";
  function titleMeters() { if (heads.meters) setText(heads.meters.small, domeNow() ? "" : metersText); }
  function makeMeters(layout) {
    const key = JSON.stringify([layout.text, layout.meters, layout.subs]);
    if (key === meterKey) return;
    meterKey = key;
    const box = $("meters");
    box.querySelectorAll(".meter").forEach((m) => m.remove());
    meterFills = []; meterShades = []; meterPeaks = []; meterOf = [];
    for (const [name, number] of layout.meters) {
      const m = document.createElement("div"); m.className = "meter";
      m.innerHTML = '<div class="bar"><div class="cells"><div class="shade"></div><div class="fill"></div></div><div class="peak"></div></div>'
        + '<div class="name"></div>';
      m.querySelector(".name").textContent = name;
      box.appendChild(m);
      meterFills.push(m.querySelector(".fill"));
      meterShades.push(m.querySelector(".shade"));
      meterPeaks.push(m.querySelector(".peak"));
      // A number of null: the one meter of all the subwoofers, each as loud as the bass.
      meterOf.push(number == null ? (layout.subs.length ? layout.subs[0] : -1) : number);
    }
    box.style.gridTemplateColumns = "auto repeat(" + Math.max(1, meterOf.length) + ", minmax(0, 1fr))";
    peaks = meterOf.map(() => ({ db: -100, at: 0, shown: null }));
    meterShown = [];
    metersText = layout.text || "";
    titleMeters();
    barWatch.disconnect();
    const bar = box.querySelector(".meter .bar");
    if (bar) barWatch.observe(bar);
    notch.last = "";
    fitMeters();
    notch();
  }
  // The bars share the width of their module, none wider than BAR; fewer of them stand in its middle. Their names get a little
  // smaller, should they not fit under them (as on the TV).
  const NAME_FILL = 0.88, BAR = 56; // of the room from one bar to the next: a little space is left between two names
  const measure = document.createElement("canvas").getContext("2d");
  function fitMeters() {
    const box = $("meters"), count = meterOf.length, names = [...box.querySelectorAll(".meter .name")];
    box.style.width = "";
    names.forEach((n) => { n.style.fontSize = ""; n.style.lineHeight = ""; });
    const wide = box.clientWidth;
    if (!count || !wide) return; // not shown: done again when it is
    const gap = parseFloat(getComputedStyle(box).columnGap) || 0, need = meterScale.offsetWidth + count * (BAR + gap);
    if (need < wide) box.style.width = need + "px";
    const meter = box.querySelector(".meter");
    if (!meter || !names.length) return;
    const style = getComputedStyle(names[0]), size = parseFloat(style.fontSize);
    measure.font = style.fontWeight + " " + style.fontSize + " " + style.fontFamily;
    const widest = Math.max(...names.map((n) => measure.measureText(n.textContent).width));
    const room = NAME_FILL * (meter.offsetWidth + gap); // its own pixels, as the font's, whatever the zoom
    // As tall as before, as "dB" beside them: the bars keep their height, the marks of the levels theirs.
    const line = names[0].offsetHeight + "px";
    if (widest > room) names.forEach((n) => { n.style.fontSize = (size * room / widest).toFixed(2) + "px"; n.style.lineHeight = line; });
  }
  // The notches, one every 10 dB, all as wide: each put on whole pixels of the screen, which sevenths of
  // the bar do not keep (some came out a pixel thinner or thicker than the others). The marks of the
  // levels beside them take the same rows, as thick: right in front of them.
  const tickSpans = [...document.querySelectorAll("#meters .scale .ticks span")]; // 0 dB first, the foot last
  function notch() {
    const bar = document.querySelector("#meters .bar"), tall = bar && parseFloat(getComputedStyle(bar).height);
    if (!tall) return; // not shown
    const box = bar.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    const k = box.height / tall * dpr; // screen pixels to one of the page, the meters' own size in full screen included
    const high = Math.round(tall * k), gap = Math.max(1, Math.round(2 * k));
    if (notch.high !== high || notch.each !== k) { notch.high = high; notch.each = k; for (const p of peaks) p.shown = null; }
    // The browser paints the notches from the foot put on the nearest row of the screen, so each edge
    // counted from there falls between two rows.
    const foot = Math.round(box.bottom * dpr);
    const px = (d) => (d / k).toFixed(3) + "px";
    const stops = [], middles = [foot]; // where each mark stands, in rows of the screen, from the foot up
    const steps = LEVELS.length - 1;
    let from = 0;
    for (let n = 1; n < steps; n++) {
      const at = Math.round(high * n / steps - gap / 2); // from the foot, in screen pixels
      stops.push("#000 " + px(from) + " " + px(at), "transparent " + px(at) + " " + px(at + gap));
      middles.push(foot - at - gap / 2);
      from = at + gap;
    }
    stops.push("#000 " + px(from) + " 100%");
    middles.push(Math.round(box.top * dpr));
    const ticksTop = tickSpans[0].parentNode.getBoundingClientRect().top * dpr;
    const tops = middles.reverse().map((m) => ((m - ticksTop) / k).toFixed(3) + "px");
    const key = stops.join() + tops.join() + gap / k;
    if (key === notch.last) return;
    notch.last = key;
    $("meters").style.setProperty("--notches", "linear-gradient(to top, " + stops.join(", ") + ")");
    $("meters").style.setProperty("--mark", (gap / k).toFixed(3) + "px");
    tickSpans.forEach((s, i) => { s.style.top = tops[i]; });
  }
  notch.high = 0; notch.each = 1; // how many rows of the screen a bar has, and how many to a pixel of the page
  const barWatch = new ResizeObserver(() => notch());
  addEventListener("resize", notch); // the screen's pixels change with the zoom
  addEventListener("scroll", notch, { capture: true, passive: true }); // and the bars may then stand between two
  // The loudest of late: up at once with the sound, a second there, then down 15 dB a second.
  const PEAK_HOLD = 1, PEAK_FALL = 15;
  let peaks = [];
  let peaksAt = 0, falling = false; // whether one of them is above its level: it comes down, or is about to
  function showPeaks(levels) {
    const wall = performance.now() / 1000, gone = clamp(wall - peaksAt, 0, 0.25);
    peaksAt = wall; falling = false;
    for (let n = 0; n < meterOf.length; n++) {
      const level = levels && levels[meterOf[n]] != null ? levels[meterOf[n]] : -100, p = peaks[n];
      if (level >= p.db) { p.db = level; p.at = wall; }
      else if (wall - p.at > PEAK_HOLD) p.db = Math.max(level, p.db - PEAK_FALL * gone);
      const db = Math.max(FOOT, p.db);
      if (db > level && db > FOOT) falling = true;
      if (p.shown === db) continue;
      p.shown = db;
      const part = clamp(1 - db / FOOT, 0, 1), shade = meterShades[n].style;
      shade.transform = "scaleY(" + part.toFixed(4) + ")";
      if (part) shade.background = rgba(heard(db)[1], 0.28);
      meterPeaks[n].style.visibility = part ? "visible" : "hidden";
      if (part) meterPeaks[n].style.transform = "translateY(" + (Math.round((1 - part) * notch.high) / notch.each).toFixed(3) + "px)"; // on whole rows of the screen: else it is blurred
    }
  }
  // Choices kept on this device, all on at first but the notches: for the meters the notches and the loudest of late; the
  // room locked, which then turns only with its view buttons; and the play bar of the modules (transport.js).
  const options = { notches: false, peaks: true, lock: true, play: true };
  for (const name in options) {
    try { const kept = localStorage.getItem("spatialvision." + name); if (kept !== null) options[name] = kept !== "0"; } catch (e) { /* as by default */ }
    document.querySelectorAll(".switch.option-" + name).forEach((s) => s.addEventListener("click", () => turnOption(name)));
  }
  function turnOption(name) {
    options[name] = !options[name];
    try { localStorage.setItem("spatialvision." + name, options[name] ? "1" : "0"); } catch (e) { /* for now only */ }
    showOptions();
  }
  function showOptions() {
    for (const name in options) {
      document.documentElement.classList.toggle("no-" + name, !options[name]);
      document.querySelectorAll(".switch.option-" + name).forEach((s) => s.classList.toggle("on", options[name]));
    }
    Page.tell("look");
  }
  showOptions();
  // The heat map's choices (see heatChoice): changing one here makes all of them this device's own.
  function showHeat() {
    const c = heatChoice();
    document.querySelectorAll("[data-heat]").forEach((b) => {
      const on = c[b.dataset.heat] === b.dataset.value;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", String(on));
    });
    showPalettes(c);
    const kind = net.idle ? null : net.objects ? "objects" : "flat"; // the style of the film now playing
    document.querySelectorAll("#heat-choices .choice[data-for]").forEach((d) => d.classList.toggle("now", c.render === "heat" && d.dataset.for === kind));
    // "Mixage d'origine", in Kodi's words (its setting's name and line): shown once Kodi has told them.
    const said = net.speakers && net.speakers.words.heat_original, original = $("heat-original");
    if (said && said[0]) {
      const words = said[0] + "\n" + said[1];
      if (original.dataset.words !== words) {
        original.dataset.words = words;
        const name = original.querySelector("span"), line = document.createElement("small");
        name.textContent = said[0] + " ";
        line.textContent = line1(said[1]);
        if (said[1]) name.appendChild(line);
      }
      original.classList.toggle("on", c.original);
      original.setAttribute("aria-checked", String(c.original));
    }
    original.hidden = !(said && said[0]);
    const own = !!heatOwn && Object.keys(heatOwn).some((name) => name !== "render"); // its looks are this device's
    $("heat-own").hidden = !own;
    $("heat-tv-hint").hidden = own;
    if (net.source && wanted() !== net.want) listenAgain(); // web.py then works out what the new ones need
  }
  function keepHeat(own) {
    heatOwn = own;
    try { if (own) localStorage.setItem("spatialvision.heat", JSON.stringify(own)); else localStorage.removeItem("spatialvision.heat"); } catch (e) { /* for now only */ }
    showHeat();
  }
  const shownHere = () => (heatOwn && heatOwn.render ? { render: heatOwn.render } : null); // whether it is shown, if this device chose
  function chooseHeat(name, value) { // from now on this device's own choices: whether it is shown, or all of its looks
    if (name === "render") { keepHeat(Object.assign({}, heatOwn, { render: value })); return; }
    const { render, ...looks } = heatChoice();
    keepHeat(Object.assign(looks, { [name]: value }, shownHere()));
  }
  document.querySelectorAll("[data-heat]").forEach((b) => b.addEventListener("click", () => chooseHeat(b.dataset.heat, b.dataset.value)));
  onSwitch($("heat-original"), () => chooseHeat("original", !heatChoice().original));
  const heatAsTv = () => keepHeat(shownHere()); // this device's own looks are forgotten: the TV's again
  holdToConfirm($("heat-tv"), heatAsTv);
  // "Appliquer partout": the other way round, this device's choices become the TV's, and every page's.
  holdToConfirm($("heat-all"), () => {
    const c = heatChoice(), fixed = optionsFixed();
    if (!fixed) { noKodi(); return; }
    askOptions({ heat_objects: HEATS.objects.indexOf(c.objects), heat_flat: HEATS.flat.indexOf(c.flat),
      heat_colours: fixed.palettes.indexOf(c.colours), heat_original: c.original }, heatAsTv);
  });
  // Each palette's own colours, from a faint sound to a loud one, on its button.
  function showPalettes(c) {
    document.querySelectorAll(".palettes:not(.accents) button").forEach((b) => { // not the accent's colours
      const stops = typeof Heat !== "undefined" && Heat.COLOURS[b.dataset.value];
      b.disabled = !stops;
      if (stops) paintBar(b.querySelector("i"), stops.map((s) => s[2]));
    });
    $("heat-custom").hidden = c.colours !== "custom" || !optionsFixed();
  }
  // A switch of Kodi's: it shows what Kodi last told (null: not yet) or, for a moment, what was just asked.
  function showKodi(s, told, asked) {
    const known = net.connected && told !== null, shown = known && (asked !== null ? asked : told);
    s.classList.toggle("on", shown);
    s.classList.toggle("live", known);
    s.classList.toggle("off", !known);
    s.setAttribute("aria-checked", String(shown));
    s.setAttribute("aria-disabled", String(!known));
  }
  function askKodi(path, want, back) {
    fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: want }) })
      .then((r) => { if (!r.ok) back(); }, back);
    setTimeout(back, 3000); // Kodi answers within a moment
  }
  function onSwitch(s, act) {
    s.addEventListener("click", act);
    s.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); act(); } });
  }
  // Whether that stays as it is from one video to the next: a setting of the add-on, which Kodi writes
  // and tells every page of, be it changed here or in Kodi's own settings.
  const rememberSwitch = $("remember");
  let rememberOn = null, rememberAsked = null;
  function showRemember(on) {
    if (on !== undefined) { rememberOn = on; rememberAsked = null; }
    showKodi(rememberSwitch, rememberOn, rememberAsked);
  }
  function askRemember() {
    if (!net.connected || rememberOn === null) return;
    const want = !(rememberAsked !== null ? rememberAsked : rememberOn);
    rememberAsked = want;
    showRemember();
    askKodi("remember", want, () => { if (rememberAsked === want) { rememberAsked = null; showRemember(); } });
  }
  onSwitch(rememberSwitch, askRemember);
  showRemember();
  // How many balls this page draws, as its list says, null before it draws any scene.
  let ballsSeen = null;
  function showInfo() {
    const info = net.info || {};
    makeMeters(layoutOf(lookNow)); // the film's, else the settings' (newsNow)
    titleMeters();
    showHeat();
    // The number of objects beside the 3D view's name is the one of the list, at the same moment: in the words of the
    // language chosen ({"en": [...], "fr": [...]}; a list alone from an add-on before them).
    const counts = Array.isArray(info.counts) ? info.counts : info.counts ? info.counts[Lang.now()] || info.counts.en : null;
    const counted = counts && ballsSeen != null
      ? counts[Math.min(ballsSeen, 2)].replace("%d", String(ballsSeen)) : info.words;
    if (heads.scene) setText(heads.scene.small, net.idle ? "" : counted || "");
  }
  let listedAt = 0;
  // When each object last moved: one that has for MOVING_FOR ms counts as one on its way, so that none goes from one kind to
  // the other at each pause.
  const movedAt = new Map(), stillAt = new Map(), MOVING_FOR = 2500;
  const plan = Plan.make($("objects")); // the module "Objects": the room from above (plan.js)
  let planCounts = [0, 0];
  let meterAge = 0;
  let meterShown = []; // what each meter shows, so that only what changes is given again
  // Only what changed: the browser would lay the page out again at every frame.
  const setText = (element, text, kind) => {
    if (element.textContent !== text) element.textContent = text;
    if (kind !== undefined && element.className !== kind) element.className = kind;
  };
  let lateFrom = null; // since when the film is ahead of what is told of its sound
  function showState(now, state, listed, time) {
    setText($("waiting"), !net.connected ? T("connecting") : net.idle ? T("idle") : !state ? T("preparing") : "");
    const late = Boolean(state && state.late && !(net.clock && net.clock.held));
    if (!late) lateFrom = null; else if (lateFrom === null) lateFrom = time;
    if (heads.scene) setText(heads.scene.late, lateFrom !== null && time - lateFrom > 1000 ? T("late") : "");
    // The meters go with every frame, as the room does.
    if (meterAge !== loudAge) { meterAge = loudAge; meterShown = []; for (const p of peaks) p.shown = null; }
    for (let n = 0; n < meterOf.length; n++) {
      const db = state && state.levels ? state.levels[meterOf[n]] ?? null : null;
      if (meterShown[n] === db) continue;
      meterShown[n] = db;
      meterFills[n].style.transform = "scaleY(" + (db == null ? 0 : clamp(1 - db / FOOT, 0, 1)).toFixed(3) + ")";
      meterFills[n].style.background = rgba(heard(db)[1], 1);
    }
    if (options.peaks) showPeaks(state && state.levels);
    if (time - listedAt > 250) {
      listedAt = time;
      if (heads.objects) setText(heads.objects.small, listed.length ? String(listed.length) : "");
      const seen = state ? listed.length : null;
      if (seen !== ballsSeen) { ballsSeen = seen; showInfo(); }
      if (placed.has("objects")) {
        const moving = listed.filter((o) => o[6]).length;
        planCounts = [listed.length - moving, moving];
        fitPlan();
      }
    }
    if (placed.has("objects")) plan.show(listed, planCounts, time);
  }
  function fitPlan() {
    const box = $("objects");
    plan.words({ front: Plan.capital(T("at_front")), height: T("height"), moving: T("moving_objects"), still: T("static_objects") });
    plan.size(box.clientWidth, box.clientHeight);
  }

  // ---- turning it with a finger, or the mouse, unless it is locked: then with the view buttons only.
  // The same on every screen: a drag across the room turns it by some 140°, or tilts it from the side
  // to above; it turns or it tilts, both only when the drag starts clearly aslant. The room follows the
  // hand a little softly, never jerking.
  const TURN = 140 * Math.PI / 180, PITCHES = [0.03, Math.PI / 2], ZOOMS = [0.7, 2.5];
  const aim = { yaw: cam.yaw, pitch: cam.pitch, zoom: cam.zoom, on: false }; // where the hand sends it
  let lastFrame = 0;
  function glide(time) {
    const dt = lastFrame ? Math.min(100, time - lastFrame) : 16;
    lastFrame = time;
    const g = cam.glide;
    if (g) { // towards a view
      const t = clamp((time - g.start) / 600, 0, 1), e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
      cam.yaw = g.from[0] + (g.to[0] - g.from[0]) * e;
      cam.pitch = g.from[1] + (g.to[1] - g.from[1]) * e;
      cam.zoom = g.from[2] + (g.to[2] - g.from[2]) * e;
      cam.moved = time;
      if (t >= 1) cam.glide = null;
      return;
    }
    if (!aim.on) return;
    const k = 1 - Math.exp(-dt / 50); // after 50 ms, two thirds of the way
    cam.yaw += (aim.yaw - cam.yaw) * k; cam.pitch += (aim.pitch - cam.pitch) * k; cam.zoom += (aim.zoom - cam.zoom) * k;
    cam.moved = time;
    if (Math.abs(aim.yaw - cam.yaw) + Math.abs(aim.pitch - cam.pitch) + Math.abs(aim.zoom - cam.zoom) < 2e-4) {
      cam.yaw = aim.yaw; cam.pitch = aim.pitch; cam.zoom = aim.zoom; aim.on = false;
    }
  }
  function steer() { // the hand takes it, from where it is or from where it was going
    if (!aim.on) Object.assign(aim, { yaw: cam.yaw, pitch: cam.pitch, zoom: cam.zoom });
    aim.on = true; cam.glide = null;
  }
  function choose(view) {
    const [yaw, pitch] = VIEWS[view];
    let from = cam.yaw;
    while (from - yaw > Math.PI) from -= 2 * Math.PI;
    while (yaw - from > Math.PI) from += 2 * Math.PI;
    cam.glide = { start: performance.now(), from: [from, cam.pitch, cam.zoom], to: [yaw, pitch, 1] };
    aim.on = false;
    cam.view = view;
    markView();
  }
  function markView() {
    if (heads.scene) heads.scene.ways.querySelectorAll("[data-view]").forEach((b) => b.classList.toggle("on", b.dataset.view === cam.view));
  }
  // The padlock after them: locked, the room turns with them only.
  function showLock() {
    const padlock = heads.scene && heads.scene.lock;
    if (!padlock) return;
    padlock.innerHTML = Icons.svg(options.lock ? "lock" : "unlock");
    padlock.classList.toggle("on", !options.lock);
    padlock.setAttribute("aria-pressed", String(options.lock));
    padlock.title = T(options.lock ? "room_locked" : "room_unlocked");
    padlock.setAttribute("aria-label", padlock.title);
  }
  function turnLock() {
    options.lock = !options.lock;
    try { localStorage.setItem("spatialvision.lock", options.lock ? "1" : "0"); } catch (e) { /* for now only */ }
    showOptions(); showLock();
  }

  const pointers = new Map();
  let gesture = null, lastTap = 0;
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    const p = [...pointers.values()];
    // `from`: where the room was when the hand took it, once it moves enough (a tap leaves it be)
    gesture = { start: performance.now(), x: e.clientX, y: e.clientY, moved: 0, way: null, from: null,
      spread: p.length > 1 ? Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]) : 0, many: p.length > 1 };
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!pointers.has(e.pointerId) || !gesture) return;
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    const p = [...pointers.values()];
    if (p.length > 1 && gesture.spread) { // two fingers: nearer or farther
      gesture.moved = 99;
      if (options.lock) return;
      if (!gesture.from) { steer(); gesture.from = [aim.yaw, aim.pitch, aim.zoom]; }
      const spread = Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]);
      aim.zoom = clamp(gesture.from[2] * spread / gesture.spread, ...ZOOMS);
      aim.on = true; // followed again, if it had caught up
    } else if (!gesture.many) {
      let dx = e.clientX - gesture.x, dy = e.clientY - gesture.y;
      gesture.moved = Math.max(gesture.moved, Math.hypot(dx, dy));
      if (options.lock || gesture.moved < 8) return;
      if (!gesture.from) { // it starts here, without a jump, one way or both
        steer(); gesture.from = [aim.yaw, aim.pitch, aim.zoom];
        gesture.way = Math.abs(dx) > 1.7 * Math.abs(dy) ? "turn" : Math.abs(dy) > 1.7 * Math.abs(dx) ? "tilt" : "both";
        gesture.x = e.clientX; gesture.y = e.clientY; dx = dy = 0;
      }
      const wide = clamp(W, 320, 1100), high = clamp(H, 260, 800);
      if (gesture.way !== "tilt") aim.yaw = gesture.from[0] - dx * TURN / wide;
      if (gesture.way !== "turn") aim.pitch = clamp(gesture.from[1] + dy * (PITCHES[1] - PITCHES[0]) / high, ...PITCHES);
      aim.on = true;
    } else return;
    if (cam.view) { cam.view = null; markView(); }
  });
  const release = (e) => {
    if (!pointers.has(e.pointerId)) return;
    pointers.delete(e.pointerId);
    if (gesture && !pointers.size) {
      const now = performance.now();
      if (gesture.moved < 6 && now - gesture.start < 350) {
        if (now - lastTap < 320) { choose(cam.view || "tv"); lastTap = 0; } // a double tap: back to the view
        else lastTap = now;
      }
      gesture = null;
    } else if (gesture) { // one finger left after two: nothing more till it is lifted
      Object.assign(gesture, { spread: 0, many: true });
    }
  };
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);

  canvas.addEventListener("wheel", (e) => {
    if (options.lock) return;
    e.preventDefault();
    steer();
    const step = e.deltaY * (e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1); // in lines or pages too
    aim.zoom = clamp(aim.zoom * Math.exp(-step * 0.0009), ...ZOOMS);
  }, { passive: false });

  // The room's background, the bars of the meters and all of the page's windows (style.css): in black or not, kept on this device,
  // black at first (index.html has it so before anything is drawn).
  const blacks = { room: true };
  for (const name in blacks) {
    blacks[name] = document.documentElement.classList.contains("black-" + name);
    const turn = () => {
      blacks[name] = !blacks[name];
      try { localStorage.setItem("spatialvision.black-" + name, blacks[name] ? "1" : "0"); } catch (e) { /* for now only */ }
      showBlacks(); Page.tell("black");
    };
    document.querySelectorAll(".switch.black-" + name).forEach((s) => s.addEventListener("click", turn));
  }
  function showBlacks() {
    for (const name in blacks) {
      document.documentElement.classList.toggle("black-" + name, blacks[name]);
      document.querySelectorAll(".switch.black-" + name).forEach((s) => s.classList.toggle("on", blacks[name]));
    }
  }
  showBlacks();
  // A button that acts only once held for HOLD_FOR ms: with a finger, the mouse, Space or Enter. While it is
  // held, the accent colour fills it from the left and its ring goes round (style.css .hold, --hold from 0
  // to 1); let go before, it empties at once and nothing is done; a quick tap says it is to be held.
  function holdToConfirm(button, act) {
    const HOLD_FOR = 800, HOLD_TAP = 250;
    const NS = "http://www.w3.org/2000/svg", ring = document.createElementNS(NS, "svg");
    ring.setAttribute("viewBox", "0 0 16 16"); ring.setAttribute("aria-hidden", "true"); ring.classList.add("ring");
    for (const [kind, r] of [["track", 6], ["arc", 6], ["dot", 2.2]]) {
      const c = document.createElementNS(NS, "circle");
      c.setAttribute("cx", "8"); c.setAttribute("cy", "8"); c.setAttribute("r", String(r)); c.classList.add(kind);
      if (kind === "arc") c.setAttribute("pathLength", "1");
      ring.appendChild(c);
    }
    button.prepend(element("i", "fill"), ring);
    const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
    const hold = { from: 0, at: 0, part: 0, frame: 0, by: null, done: 0, nudge: 0 };
    const show = (part) => { hold.part = part; button.style.setProperty("--hold", part.toFixed(4)); };
    const titled = () => { // its title and what it does, then how: in the language chosen
      const what = button.dataset.title ? T(button.dataset.title) : "";
      button.title = what ? what + "\n" + T("hold") : T("hold");
      button.setAttribute("aria-description", T("hold"));
    };
    titled();
    Lang.onChange(titled);
    function step(time) {
      if (!hold.by) return;
      const part = clamp((time - hold.from) / HOLD_FOR, 0, 1);
      show(part);
      if (part < 1) { hold.frame = requestAnimationFrame(step); return; }
      hold.by = null; // done, once
      button.classList.remove("holding"); button.classList.add("done");
      clearTimeout(hold.done);
      hold.done = setTimeout(() => { button.classList.remove("done"); show(0); }, still() ? 250 : 520);
      act();
    }
    function press(by) {
      if (hold.by || button.disabled) return;
      clearTimeout(hold.done);
      if (button.classList.contains("done")) { button.classList.remove("done"); show(0); } // just done: held again from 0
      cancelAnimationFrame(hold.frame);
      hold.by = by; hold.at = performance.now(); hold.from = hold.at - hold.part * HOLD_FOR; // from where it was emptying
      button.classList.add("holding");
      hold.frame = requestAnimationFrame(step);
    }
    function release(by) {
      if (!hold.by || (by && hold.by !== by)) return;
      const quick = performance.now() - hold.at < HOLD_TAP;
      hold.by = null;
      cancelAnimationFrame(hold.frame);
      button.classList.remove("holding");
      if (quick) { // said, and its ring beats once: it is there to be held
        say(T("hold"), 2);
        button.classList.remove("nudge"); void button.offsetWidth; button.classList.add("nudge");
        clearTimeout(hold.nudge); hold.nudge = setTimeout(() => button.classList.remove("nudge"), 700);
      }
      if (still()) { show(0); return; }
      const from = hold.part, start = performance.now(); // back, quickly
      const back = (time) => {
        if (hold.by) return;
        const part = from * (1 - clamp((time - start) / 160, 0, 1));
        show(part);
        if (part > 0) hold.frame = requestAnimationFrame(back);
      };
      hold.frame = requestAnimationFrame(back);
    }
    const outside = (e) => { const r = button.getBoundingClientRect(); return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom; };
    button.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault(); // no text chosen, no focus moved by a finger
      if (button.hasPointerCapture && button.hasPointerCapture(e.pointerId)) button.releasePointerCapture(e.pointerId);
      press("pointer");
    });
    button.addEventListener("pointermove", (e) => { if (hold.by === "pointer" && outside(e)) release("pointer"); });
    for (const kind of ["pointerup", "pointerleave", "pointercancel"]) button.addEventListener(kind, () => release("pointer"));
    button.addEventListener("contextmenu", (e) => e.preventDefault()); // a long press is not a right click
    button.addEventListener("keydown", (e) => {
      if (e.key !== " " && e.key !== "Enter") return;
      e.preventDefault();
      if (!e.repeat) press("key");
    });
    button.addEventListener("keyup", (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); release("key"); } });
    button.addEventListener("blur", () => release("key"));
    button.addEventListener("click", (e) => e.preventDefault()); // only a hold does it
  }
  const say = Page.say;

  // ---- the speaker layout window: Kodi's "Disposition des enceintes" (layoutwindow.py), the same rows,
  // rules and words, as Kodi tells them (web.speakers_told). Enregistrer writes the add-on's settings as
  // Kodi's window does; the TV and every page then follow. The room on the left shows the speakers, the
  // subwoofers and the seat chosen, nothing else; on a pair's row, its two speakers glow.
  const KIND_RGB = { floor: [214, 222, 235], height: [178, 140, 255], top: [255, 205, 90], sub: [60, 63, 70] };
  const SEEN = { floor: 0.75, height: 0.85, top: 0.85 }; // how opaque a glass cube is; on the row chosen, or solid, 1
  const layoutBox = $("layout"), layoutRows = $("layout-rows");
  const layoutView = { canvas: $("layout-canvas"), room: { canvas: document.createElement("canvas"), key: "" }, w: 0, h: 0, scale: 1 };
  // What Kodi told, the choice as it is now and as it was, the row or button chosen ("row" or "button",
  // its number), and who opened the window.
  const layoutWin = { told: null, choice: null, before: null, focus: ["row", 0], button: 1, from: null, saving: false, keys: "" };
  function layoutShown() { return !layoutBox.hidden; }
  const fillIn = (text, n) => String(text || "").replace("%d", String(n)); // as layoutwindow._fill
  const pairKey = (pair) => pair[0] + "-" + pair[1];
  const copyChoice = (c) => Object.assign({}, c, { pairs: c.pairs.map((pair) => pair.slice()) });
  const sameValue = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  function nextOf(values, current, way) { // the value before or after, round and round
    const k = values.findIndex((v) => sameValue(v, current));
    return values[(((k < 0 ? 0 : k + way) % values.length) + values.length) % values.length];
  }
  // As the settings keep it: the pairs from front to back (Layout.chosen), whatever the order of the rows.
  function settled(c) {
    const spots = layoutWin.told.tables.values.map((v) => v[0]);
    return Object.assign(copyChoice(c), { pairs: c.pairs.slice().sort((a, b) => spots.indexOf(a[0]) - spots.indexOf(b[0])) });
  }
  // The seat is only shown, as the settings have it: it is chosen in "Apparence de la scène", on Kodi.
  // « Surrounds » only with speakers at the sides, « Onde des caissons » with a subwoofer, as Choice.rows has it.
  const behindOf = (name) => (layoutWin.told.tables.behind || {})[name]; // a speaker at the sides, a little behind
  const baseOf = (c) => layoutWin.told.tables.rooms[c.floor + "-" + c.subwoofers] || [];
  const layoutRowsOf = (c) => ["floor"].concat(baseOf(c).some(behindOf) ? ["behind"] : [],
    ["subwoofers", "heights"], c.pairs.map((_, n) => "pair" + (n + 1)), ["style", "marks"],
    c.subwoofers ? ["wave"] : []);
  function stepLayout(c, row, way) { // Choice.step
    const t = layoutWin.told.tables;
    if (row === "floor") c.floor = nextOf(t.floors, c.floor, way);
    else if (row === "behind") c.behind = !c.behind;
    else if (row === "subwoofers") c.subwoofers = nextOf(t.subwoofers, c.subwoofers, way);
    else if (row === "heights") { // where Dolby has them at first, those at a spot that stays keeping their kind
      const count = nextOf(t.heights, c.pairs.length, way), kinds = {};
      for (const [spot, kind] of c.pairs) kinds[spot] = kind;
      c.pairs = (t.first[count] || []).map(([spot, kind]) => [spot, kinds[spot] || kind]);
    } else if (row.startsWith("pair")) { // never at a spot another pair has
      const n = Number(row.slice(4)) - 1, taken = c.pairs.filter((_, k) => k !== n).map((pair) => pair[0]);
      c.pairs[n] = nextOf(t.values.filter((v) => !taken.includes(v[0])), c.pairs[n], way).slice();
    } else if (row === "style") c.style = nextOf(t.styles, c.style, way);
    else if (row === "marks") c.marks = !c.marks;
    else if (row === "wave") c.wave = c.wave === false;
  }
  function namesOf(c) { // the speakers on the floor and the subwoofers, then those up high
    const t = layoutWin.told.tables, names = baseOf(c).map((name) => (c.behind && behindOf(name)) || name);
    for (const pair of c.pairs) names.push(...(t.pairs[pairKey(pair)] || []));
    return names.filter((name) => t.places[name] && t.kinds[name]);
  }
  function rowWords(c, row) { // its name, its value, its second line
    const w = layoutWin.told.words, t = layoutWin.told.tables;
    if (row === "floor") return [w.rows.floor, String(t.counts[c.floor] != null ? t.counts[c.floor] : c.floor), w.floor_under[c.floor]];
    if (row === "behind") { const k = c.behind ? 1 : 0; return [w.rows.behind, w.behind[k], w.behind_under[k]]; }
    if (row === "subwoofers") return [w.rows.subwoofers, String(c.subwoofers), w.subs_under[c.subwoofers]];
    if (row === "heights") {
      const n = c.pairs.length;
      return [w.rows.heights, String(2 * n), n < 2 ? w.heights_under[n] : fillIn(w.heights_under[2], n)];
    }
    if (row.startsWith("pair")) {
      const n = Number(row.slice(4)), key = pairKey(c.pairs[n - 1]);
      return [fillIn(w.pair, n), w.values[key], w.pair_under[key]];
    }
    if (row === "style") return [w.rows.style, w.style[c.style], w.style_under[c.style]];
    if (row === "wave") { const on = c.wave !== false ? 1 : 0; return [w.rows.wave, w.wave[on], w.wave_under[on]]; }
    return [w.rows.marks, w.marks[c.marks ? 1 : 0], w.marks_under]; // "marks"
  }
  // A row of a few values has a small square for each, the one it has now filled, before its value, in the
  // order of layoutwindow.Choice.options: [the values, which one it has, the words of each]. None for a pair up
  // high (up to ten), as on Kodi.
  function optionsOf(c, row) {
    const t = layoutWin.told.tables, w = layoutWin.told.words;
    const at = (list, now) => [list, list.findIndex((v) => sameValue(v, now))];
    if (row === "floor") return [...at(t.floors, c.floor), t.floors.map((f) => String(t.counts[f] != null ? t.counts[f] : f))];
    if (row === "behind") return [[false, true], c.behind ? 1 : 0, w.behind];
    if (row === "subwoofers") return [...at(t.subwoofers, c.subwoofers), t.subwoofers.map(String)];
    if (row === "heights") return [...at(t.heights, c.pairs.length), t.heights.map((n) => String(2 * n))];
    if (row === "style") return [...at(t.styles, c.style), t.styles.map((s) => w.style[s])];
    if (row === "marks") return [[false, true], c.marks ? 1 : 0, w.marks];
    if (row === "wave") return [[false, true], c.wave !== false ? 1 : 0, w.wave];
    return null;
  }
  addEventListener("resize", () => { if (layoutShown() && layoutWin.told) fitPages(); });
  function fitPages() { // no room for them beside the row's whole name: none, as on Kodi
    layoutRows.querySelectorAll(".layout-row").forEach((box) => {
      const pages = box.querySelector(".layout-pages"), name = box.querySelector(".layout-name");
      if (!pages) return;
      pages.hidden = false;
      if (name.scrollWidth > name.clientWidth + 0.5) pages.hidden = true;
    });
  }
  const chosenRow = () => (layoutWin.focus[0] === "row" ? layoutRowsOf(layoutWin.choice)[layoutWin.focus[1]] : null);
  function element(tag, kind, text) {
    const e = document.createElement(tag);
    if (kind) e.className = kind;
    if (text != null) e.textContent = text;
    return e;
  }
  function buildRows(rows) { // the rows of the column: a pair's value as wide as the widest of them
    const told = layoutWin.told;
    layoutRows.textContent = "";
    rows.forEach((row, n) => {
      if (row === "style") {
        const group = element("div", "layout-group", told.words.appearance);
        layoutRows.appendChild(group);
      }
      const line = element("div", "layout-line"), value = element("span", "layout-value"), text = element("span", "layout-text");
      const prev = element("span", "layout-step prev", "‹"), next = element("span", "layout-step next", "›");
      prev.setAttribute("role", "button"); prev.setAttribute("aria-label", T("previous_value"));
      next.setAttribute("role", "button"); next.setAttribute("aria-label", T("next_value"));
      text.appendChild(element("span", "now"));
      value.appendChild(prev);
      if (row.startsWith("pair")) {
        value.appendChild(element("i", "chip"));
        for (const v of told.tables.values) text.appendChild(element("span", "all", told.words.values[pairKey(v)] || ""));
      }
      value.appendChild(text); value.appendChild(next);
      line.appendChild(element("span", "layout-name"));
      const options = optionsOf(layoutWin.choice, row);
      if (options) { // the squares, where the widest value would start: they never move
        const pages = element("span", "layout-pages");
        pages.setAttribute("aria-hidden", "true");
        options[0].forEach(() => pages.appendChild(element("i")));
        for (const said of options[2]) text.appendChild(element("span", "all", said || ""));
        line.appendChild(pages);
      }
      line.appendChild(value);
      const box = element("div", "layout-row" + (row.startsWith("pair") ? " pair" : ""));
      box.dataset.n = String(n);
      box.appendChild(line); box.appendChild(element("div", "layout-under"));
      layoutRows.appendChild(box);
    });
  }
  function renderLayout() {
    const told = layoutWin.told, c = layoutWin.choice, w = told.words, t = told.tables;
    const rows = layoutRowsOf(c), [where, at] = layoutWin.focus;
    if (rows.join() !== layoutWin.keys) { layoutWin.keys = rows.join(); buildRows(rows); }
    layoutRows.querySelectorAll(".layout-row").forEach((box) => {
      const n = Number(box.dataset.n), row = rows[n], [name, value, under] = rowWords(c, row);
      box.querySelector(".layout-name").textContent = name || "";
      box.querySelector(".layout-text .now").textContent = value || ""; // not the square shown, "now" too
      box.querySelector(".layout-under").textContent = under || "";
      const chip = box.querySelector(".chip");
      if (chip) chip.style.background = rgba(KIND_RGB[t.kinds[(t.pairs[pairKey(c.pairs[Number(row.slice(4)) - 1])] || [])[0]]] || KIND_RGB.top, 1);
      const pages = box.querySelector(".layout-pages");
      if (pages) {
        const now = optionsOf(c, row)[1];
        pages.querySelectorAll("i").forEach((square, k) => square.classList.toggle("now", k === now));
      }
      box.classList.toggle("on", where === "row" && at === n);
    });
    fitPages();
    // Above the room: the title, and the layout as it is written ("7.1.4") with what it has.
    const names = namesOf(c), subs = names.filter((name) => t.kinds[name] === "sub").length;
    const floor = t.counts[c.floor] != null ? t.counts[c.floor] : c.floor, high = names.length - subs - names.filter((name) => t.kinds[name] === "floor").length;
    $("layout-title").textContent = w.title || "";
    $("layout-setup").textContent = w.setup || "";
    $("layout-number").textContent = floor + "." + subs + "." + high;
    $("layout-summary").textContent = [fillIn(w.summary[0], floor), fillIn(w.summary[subs > 1 ? 2 : subs === 0 && w.summary[4] ? 4 : 1], subs), fillIn(w.summary[3], high)].join(" · ");
    const legend = $("layout-legend");
    if (!legend.childNodes.length || legend.dataset.words !== w.legend.join()) {
      legend.dataset.words = w.legend.join(); legend.textContent = "";
      ["floor", "height", "top", "sub"].forEach((kind, k) => {
        const item = element("span"), chip = element("i");
        chip.style.background = rgba(KIND_RGB[kind], 1);
        item.appendChild(chip); item.appendChild(document.createTextNode(w.legend[k] || ""));
        legend.appendChild(item);
      });
    }
    $("layout-cancel").textContent = w.cancel || ""; $("layout-save").textContent = w.save || "";
    $("layout-cancel").classList.toggle("on", where === "button" && at === 0);
    $("layout-save").classList.toggle("on", where === "button" && at === 1);
    drawLayout();
  }
  // The blue of the speakers of the pair chosen, behind them.
  function halo(L, centre, half) {
    const [x, y, depth] = project(L, centre), r = L.F * half * 2.5 / depth;
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    const accent = accentRgb(); // the colour chosen
    g.addColorStop(0, rgba(accent, 0.9)); g.addColorStop(0.42, rgba(accent, 0.5)); g.addColorStop(1, rgba(accent, 0));
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * Math.PI); ctx.fill();
  }
  /** The room `told` with the pairs up high chosen in the window: with « Height alignée » (a pair "inline"),
   * "tall" in "wide", its ceiling as far above the speakers' as its walls are beyond theirs (scene.room_tall). */
  function heightsRoom(told, pairs) {
    return tallRoom(told, Array.isArray(pairs) && pairs.some((p) => Array.isArray(p) && p[1] === "inline"));
  }
  const BASS_SEEN = 0.6; // layoutwindow.BASS_SEEN
  // The room of the window, seen as on the TV: drawn by the room's own means, on the window's canvas.
  function drawLayout() {
    const v = layoutView, c = layoutWin.choice, t = layoutWin.told && layoutWin.told.tables;
    if (!c || !t || !layoutShown()) return;
    const box = v.canvas.getBoundingClientRect(), k = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, box.width), h = Math.max(1, box.height);
    if (w !== v.w || h !== v.h || k !== v.scale) {
      Object.assign(v, { w, h, scale: k });
      v.canvas.width = Math.round(w * k); v.canvas.height = Math.round(h * k);
    }
    useRoom(heightsRoom((layoutWin.told.now && layoutWin.told.now.room) || pageRoom(), c.pairs)); // as Kodi's window has it
    const L = lens(basis(...ROOM.camera), w, h, 1);
    drawRoom(L, w, h, k, v.room);
    const keep = ctx;
    ctx = v.canvas.getContext("2d");
    try {
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, v.canvas.width, v.canvas.height);
      ctx.drawImage(v.room.canvas, 0, 0);
      ctx.setTransform(k, 0, 0, k, 0, 0);
      ctx.lineCap = "round";
      const solid = c.style === "solid", kind = solid ? CUBES.solid : CUBES.glass, half = kind.half, size = kind.ball / UNIT;
      const row = chosenRow(), glowing = row && row.startsWith("pair") ? t.pairs[pairKey(c.pairs[Number(row.slice(4)) - 1])] || [] : [];
      const seatDepth = toEye(L.b, [0, 0.05, 0.2 - seatSink(c.seat)])[2], hides = c.seat in SEAT_HIDES ? SEAT_HIDES[c.seat] : null;
      const floor = [], things = [];
      bases = [];
      for (const name of namesOf(c)) {
        const [x, y, z] = stood(t.places[name]), is = t.kinds[name];
        if (is === "sub") { // lit as while the bass is heard, with its rings on the floor if chosen (« Onde des
          // caissons »), as Kodi's window has them (BASS_SEEN); those at the back see-through
          // As in Kodi's window: under every line to the floor, those at the front behind the seat, those
          // at the back before it.
          const centre = world(x, y, 0, half, true), faces = cubeFaces(L, centre, half);
          if (c.wave !== false) floor.push(() => waves(L, centre, half, GREY, BASS_SEEN, y < 0));
          things.push({ depth: y > 0 ? Infinity : seatDepth - 0.001, draw: () => subwoofer(L, faces, centre, half, GREY, BASS_SEEN, y < 0, !solid) });
          continue;
        }
        const centre = world(x, y, z, half), depth = toEye(L.b, centre)[2], faces = cubeFaces(L, centre, half);
        const glow = glowing.includes(name), colour = KIND_RGB[is] || KIND_RGB.floor, light = solid || glow ? 1 : SEEN[is] || 1;
        if (glow) things.push({ depth: depth + 0.05, draw: () => halo(L, centre, half) });
        things.push({ depth: depth + 0.03, draw: () => cubeBack(faces, colour, light, solid) });
        things.push({ depth: depth - 0.03, draw: () => cubeFront(L, faces, colour, light, solid) });
        // as Kodi's window: below those up high (« Repères »), and in the high room the stands of those at
        // ear height (« Pieds des enceintes », chosen in the scene's settings)
        const below = hides !== null && y > hides ? Math.max(depth + 0.031, seatDepth + 0.01) : depth + 0.031;
        if (c.marks && z > EAR) {
          stem(things, L, centre, half, GREY, 1, underStand(centre, below));
          floor.push(() => shadow(L, centre, size, GREY, 1));
        } else if (FLOATING && z <= EAR) stand(things, L, centre, half, size, lookNow.stands, below);
      }
      if (c.seat !== "none") {
        const paint = () => {
          const place = seatPicture(L, w, h, k, true, c.seat);
          if (place) ctx.drawImage(seat.canvas, place[0], place[1], place[2], place[3]);
          else if (seat.failed) plainSeat(ctx, L, c.seat);
        };
        if (c.seat === "radar") floor.push(paint); else things.push({ depth: seatDepth, draw: paint });
      }
      floor.forEach((f) => f());
      bases.forEach((each) => base(L, each));
      things.sort((a, b) => b.depth - a.depth).forEach((thing) => thing.draw());
    } finally {
      ctx = keep;
    }
  }
  new ResizeObserver(() => drawLayout()).observe(layoutView.canvas);

  // Kodi's words, as Kodi tells them in each language (web.fixed_words: speakers.languages), put where the
  // rest of the page reads them: those of the speaker layout window (speakers.words), of the settings
  // (speakers.options.words) and the names of the colours (speakers.options.colours), in the language chosen
  // on this device. From an add-on that tells one language only, its words stay as told.
  function localize() {
    const s = net.speakers, each = s && s.languages;
    if (!each || typeof each !== "object") return;
    const own = each[Lang.now()] || each.en, english = each.en || own;
    if (!own) return;
    s.words = Object.assign({}, english.words, own.words);
    if (s.options) {
      s.options.words = Object.assign({}, english.option_words, own.option_words);
      const names = own.colour_names || [];
      if (Array.isArray(s.options.colours)) s.options.colours = s.options.colours.map(([rgb, name], k) => [rgb, names[k] || name]);
    }
  }
  // Whether the window may be opened: once Kodi has told what it needs.
  function showSpeakers(told) {
    if (told !== undefined) { net.speakers = told && told.tables && told.words && told.now ? told : null; localize(); }
    titleMeters();
    if (told !== undefined) { takeLook(); showInfo(); } // the speakers shown while no film plays; and showHeat(): the TV's "Mixage d'origine", Kodi's words for it
    if (told && net.speakers && layoutShown()) { // changed elsewhere: taken unless changed here already
      const untouched = sameValue(settled(layoutWin.choice), settled(layoutWin.before));
      layoutWin.told = net.speakers;
      if (untouched) { layoutWin.before = copyChoice(net.speakers.now); layoutWin.choice = copyChoice(net.speakers.now); }
      layoutWin.keys = ""; // its words may have changed
      renderLayout();
    }
  }
  function openLayout(from) {
    if (!net.speakers) {
      say(T(net.connected ? "no_layout_yet" : "no_kodi"), 4);
      return;
    }
    Object.assign(layoutWin, { told: net.speakers, before: copyChoice(net.speakers.now), choice: copyChoice(net.speakers.now),
      focus: ["row", 0], button: 1, from, saving: false, keys: "" });
    $("layout-said").hidden = true;
    layoutBox.hidden = false;
    renderLayout();
    layoutRows.scrollTop = 0; // the first row, chosen, in sight
    layoutBox.focus({ preventScroll: true });
  }
  function closeLayout() {
    layoutBox.hidden = true;
    layoutWin.saving = false;
    seat.key = ""; // the room's seat is drawn again
    if (layoutWin.from) layoutWin.from.focus({ preventScroll: true });
  }
  function layoutSays(words) { const p = $("layout-said"); p.textContent = words; p.hidden = false; }
  // Enregistrer: what changed is written by Kodi, then the window closes; nothing changed, it just closes.
  function saveLayout() {
    if (layoutWin.saving) return;
    const c = settled(layoutWin.choice);
    if (sameValue(c, settled(layoutWin.before))) { closeLayout(); return; }
    if (!net.connected) { layoutSays(T("not_saved")); return; }
    layoutWin.saving = true;
    const wish = { floor: c.floor, behind: !!c.behind, subwoofers: c.subwoofers, pairs: c.pairs, style: c.style, marks: c.marks, wave: c.wave !== false };
    const failed = () => { layoutWin.saving = false; layoutSays(T("save_failed")); };
    fetch("speakers", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(wish) })
      .then((r) => { if (r.ok) closeLayout(); else failed(); }, failed);
  }
  function chooseLayout(where, at) {
    if (layoutWin.focus[0] === where && layoutWin.focus[1] === at) return;
    layoutWin.focus = [where, at];
    if (where === "button") layoutWin.button = at; // the arrows come back to it from the rows
    renderLayout();
  }
  function stepRow(n, way) {
    const rows = layoutRowsOf(layoutWin.choice);
    stepLayout(layoutWin.choice, rows[n], way);
    layoutWin.focus = ["row", Math.min(n, layoutRowsOf(layoutWin.choice).length - 1)];
    $("layout-said").hidden = true;
    renderLayout();
  }
  function pressButton(at) { if (at === 1) saveLayout(); else closeLayout(); }
  // The mouse chooses a row by moving over it, as the remote's arrows do; a click then changes its value
  // (‹ the one before). A finger first chooses the row, then changes it. A mouse left where it is
  // chooses nothing, even when other rows come under it (the arrows of the keyboard are then used).
  let mouseAt = "";
  function moved(e) {
    const at = e.clientX + "," + e.clientY;
    if (e.pointerType !== "mouse" || at === mouseAt) return false;
    mouseAt = at;
    return true;
  }
  layoutRows.addEventListener("pointermove", (e) => {
    const box = e.target.closest && e.target.closest(".layout-row");
    if (moved(e) && box) chooseLayout("row", Number(box.dataset.n));
  });
  layoutRows.addEventListener("click", (e) => {
    const box = e.target.closest(".layout-row");
    if (!box) return;
    const n = Number(box.dataset.n);
    if (layoutWin.focus[0] !== "row" || layoutWin.focus[1] !== n) { chooseLayout("row", n); return; }
    stepRow(n, e.target.closest(".layout-step.prev") ? -1 : 1);
  });
  for (const b of [$("layout-cancel"), $("layout-save")]) {
    const at = Number(b.dataset.button);
    b.addEventListener("pointermove", (e) => { if (moved(e)) chooseLayout("button", at); });
    b.addEventListener("click", () => pressButton(at));
  }
  // The keys of a remote: the arrows, Enter, and Escape for Annuler.
  document.addEventListener("keydown", (e) => {
    if (!layoutShown()) return;
    const rows = layoutRowsOf(layoutWin.choice);
    let [where, at] = layoutWin.focus;
    const key = e.key === "Tab" ? (e.shiftKey ? "ArrowUp" : "ArrowDown") : e.key;
    if (key === "Escape") { e.preventDefault(); closeLayout(); return; }
    if (where === "row") {
      if (key === "ArrowUp") [where, at] = at > 0 ? ["row", at - 1] : ["button", layoutWin.button]; // round to the button last on
      else if (key === "ArrowDown") [where, at] = at + 1 < rows.length ? ["row", at + 1] : ["button", layoutWin.button];
      else if (key === "ArrowLeft" || key === "ArrowRight" || key === "Enter" || key === " ") {
        e.preventDefault(); stepRow(at, key === "ArrowLeft" ? -1 : 1); return;
      } else return;
    } else if (key === "ArrowUp") [where, at] = ["row", rows.length - 1];
    else if (key === "ArrowLeft" || key === "ArrowRight") at = key === "ArrowLeft" ? 0 : 1;
    else if (key === "Enter" || key === " ") { e.preventDefault(); pressButton(at); return; }
    else return;
    e.preventDefault();
    chooseLayout(where, at);
    const shown = where === "row" ? layoutRows.querySelector('.layout-row[data-n="' + at + '"]') : null;
    if (shown) shown.scrollIntoView({ block: "nearest" });
  });
  showSpeakers();

  // ---- the settings a page shares with Kodi (web.OPTIONS): the tabs "Scène", "Fenêtre" and "Audio", in
  // Kodi's words, and one's own colours of the heat map. What is changed here is seen at once in the room;
  // Kodi writes it, and the TV and every page follow.
  const word = (n) => { const fixed = optionsFixed(); return (fixed && fixed.words[n]) || ""; };
  function line1(text) { return String(text || "").split("[CR]")[0].replace(/\.$/, ""); } // without its full stop
  function noKodi() { say(T("no_kodi"), 4); }
  function paintBar(bar, colours) { // faint on the left, loud on the right; one colour alone all along
    const all = colours.length > 1 ? colours : [colours[0], colours[0]];
    bar.style.background = "linear-gradient(to right, " + all.map((c) => rgba(c, 1)).join(", ") + ")";
  }
  function showChanged() { takeLook(); titleMeters(); showHeat(); refreshOptions(); if (opt.told) showInfo(); }
  /** Shown as if Kodi had it, not sent: while a slider is moved. */
  function tryOption(name, value) { opt.asked[name] = value; opt.turn[name] = ++opt.turns; showChanged(); }
  function askOptions(changes, done) {
    const names = Object.keys(changes), turn = ++opt.turns;
    if (!net.connected || !opt.told) { for (const name of names) delete opt.asked[name]; showChanged(); noKodi(); return; }
    for (const name of names) { opt.asked[name] = changes[name]; opt.turn[name] = turn; }
    const back = () => { // to what Kodi last told, unless asked again since
      const mine = names.filter((name) => name in opt.asked && opt.turn[name] === turn);
      for (const name of mine) delete opt.asked[name];
      if (mine.length) showChanged();
    };
    const failed = () => { back(); say(T("save_failed"), 4); };
    fetch("options", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(changes) })
      .then((r) => { if (!r.ok) failed(); else if (done) done(); }, failed);
    setTimeout(back, 4000); // Kodi answers within a moment
    showChanged();
  }
  const askOption = (name, value) => askOptions({ [name]: value });
  function showOptionsTold(told) {
    opt.told = told;
    if (told) for (const name of Object.keys(opt.asked)) if (opt.asked[name] === told[name]) delete opt.asked[name];
    showChanged();
    Page.tell("options");
  }

  // Each kind of row: made once, then told again what it shows whenever a setting changes ("fresh").
  function optionRow(kind, name) {
    const row = element("div", "row " + kind), head = element("span", "name", name);
    row.appendChild(head);
    return row;
  }
  function choiceRow({ name, option: key, values, words, unders, lines, pictures }) { // one of a few, its line under them
    const row = optionRow("pick", word(name)), box = element("div", pictures ? "cardlets" : "seg" + (values.length > 3 ? " two" : ""));
    const under = element("p", "under");
    const buttons = values.map((value, k) => {
      const b = element("button");
      b.type = "button";
      if (pictures) b.insertAdjacentHTML("beforeend", pictures[k]);
      const said = element("span");
      said.textContent = word(words[k]);
      if (pictures) b.title = line1(word(unders[k]));
      b.appendChild(said);
      b.addEventListener("click", () => { if (option(key) !== value) askOption(key, value); });
      box.appendChild(b);
      return b;
    });
    row.appendChild(box);
    if (unders) row.appendChild(under);
    return { row, fresh() {
      const at = values.indexOf(option(key));
      buttons.forEach((b, k) => { b.classList.toggle("on", k === at); b.setAttribute("aria-pressed", String(k === at)); });
      if (unders) under.textContent = line1(word(unders[at]));
      if (lines) row.title = word(lines);
    } };
  }
  function switchRow({ name, option: key, under, unders }) {
    const row = element("div", "switch live"), said = element("span", "", word(name) + " "), small = element("small");
    row.setAttribute("role", "switch"); row.tabIndex = 0;
    said.appendChild(small); row.appendChild(said); row.appendChild(element("i"));
    onSwitch(row, () => askOption(key, !option(key)));
    return { row, fresh() {
      row.classList.toggle("on", !!option(key)); row.setAttribute("aria-checked", String(!!option(key)));
      small.textContent = line1(word(unders ? unders[option(key) ? 1 : 0] : under));
    } };
  }
  function saidRow(number) { return { row: element("p", "note", word(number)), fresh() {} }; } // a sentence, nothing to choose
  // A slider shows what it does while it is moved, and is sent once let go.
  function slideRow({ name, option: key, least, most, step, lowest, text, under, fine }) {
    const row = element("div", "slide"), input = element("input"), out = element("output");
    const title = line1(word(name)).replace(/\s*\(ms\)$/, "");
    input.type = "range"; input.min = least; input.max = most; input.step = step; input.setAttribute("aria-label", title);
    const value = () => Math.max(lowest === undefined ? least : lowest, Number(input.value)), fill = () => input.style.setProperty("--at", (input.value - least) / (most - least));
    row.appendChild(element("span", "name", title)); row.appendChild(out);
    input.addEventListener("input", () => { fill(); tryOption(key, value()); });
    input.addEventListener("change", () => askOption(key, value()));
    const extra = [];
    if (fine) { // by the smallest step, and back to nothing
      const bar = element("div", "fine");
      const less = element("button", "mini", "− " + step + " ms"), more = element("button", "mini", "+ " + step + " ms"), none = element("button", "mini", T("reset_zero"));
      for (const [b, act] of [[less, () => option(key) - step], [none, () => 0], [more, () => option(key) + step]]) {
        b.type = "button";
        b.addEventListener("click", () => askOption(key, clamp(act(), least, most)));
        bar.appendChild(b);
      }
      extra.push(() => { less.disabled = option(key) <= least; more.disabled = option(key) >= most; none.disabled = !option(key); });
      row.appendChild(input); row.appendChild(bar);
    } else row.appendChild(input);
    if (under) row.appendChild(element("p", "under", line1(word(under))));
    return { row, fresh() {
      const now = option(key);
      if (Number(input.value) !== now) input.value = now;
      fill();
      out.textContent = text(now);
      extra.forEach((f) => f());
    } };
  }
  // One's own colours, or those made: a bar of them all, one round button each, and the sixteen for the one chosen.
  function colourRow({ name, option: key, made, least, first, ends, between, box, mine = 32018, about }) {
    const row = box || optionRow("colours", word(name)), plain = !made; // the heat map's: chosen by its palette, always one's own
    const seg = element("div", "seg"), bar = element("i", "bar"), feet = element("div", "feet"), own = element("div", "own-colours");
    const slots = element("div", "slots"), grid = element("div", "grid"), said = element("p", "under");
    let at = 0, key1 = "";
    const read = () => { // none chosen yet: those to begin with
      const [custom, chosen] = coloursOf(option(key));
      return chosen.length >= least ? [custom, chosen] : [plain, first.slice()];
    };
    const put = (custom, chosen) => askOption(key, (plain ? "" : (custom ? "custom" : "default") + ";") + chosen.join());
    const buttons = plain ? [] : [[false, 32322], [true, mine]].map(([custom, words]) => {
      const b = element("button", "", word(words));
      b.type = "button";
      b.addEventListener("click", () => { if (read()[0] !== custom) put(custom, read()[1]); });
      seg.appendChild(b);
      return b;
    });
    if (!plain) row.appendChild(seg);
    feet.appendChild(element("span", "", word(ends[0]))); feet.appendChild(element("span", "", word(ends[1])));
    own.append(slots, grid, said);
    row.append(bar, feet, own);
    if (about) row.appendChild(element("p", "under", line1(word(about))));
    if (plain) own.appendChild(element("p", "under", T("shared_colours")));
    const small = (text, label, act, off) => {
      const b = element("button", "mini", text);
      b.type = "button"; b.title = label; b.setAttribute("aria-label", label); b.disabled = off;
      b.addEventListener("click", act);
      return b;
    };
    return { row, fresh() {
      const fixed = optionsFixed(), [custom, chosen] = read();
      buttons.forEach((b, k) => { b.classList.toggle("on", !!k === custom); b.setAttribute("aria-pressed", String(!!k === custom)); });
      paintBar(bar, custom ? chosen.map((n) => fixed.colours[n][0]) : made(fixed));
      own.hidden = !custom;
      at = Math.min(at, chosen.length - 1);
      const now = [custom, chosen.join(), at].join("|");
      if (!custom || now === key1) return;
      key1 = now;
      slots.textContent = ""; grid.textContent = "";
      chosen.forEach((n, k) => {
        const b = element("button", "slot" + (k === at ? " on" : ""));
        b.type = "button"; b.style.setProperty("--c", rgba(fixed.colours[n][0], 1));
        b.title = Lang.colon(word(32303).replace("%d", k + 1), fixed.colours[n][1]); b.setAttribute("aria-label", b.title);
        b.setAttribute("aria-pressed", String(k === at));
        b.addEventListener("click", () => { at = k; this.fresh(); });
        slots.appendChild(b);
      });
      slots.appendChild(element("span", "gap"));
      slots.appendChild(small("−", T("colour_less"), () => put(custom, chosen.slice(0, -1)), chosen.length <= least));
      slots.appendChild(small("+", T("colour_more"), () => { // the first not chosen yet, as Kodi's window
        const next = first.concat(fixed.colours.map((_, n) => n)).find((n) => !chosen.includes(n));
        at = chosen.length;
        put(custom, chosen.concat(next));
      }, chosen.length >= 4));
      fixed.colours.forEach(([rgb, colour], n) => {
        const b = element("button", n === chosen[at] ? "on" : "");
        b.type = "button"; b.style.setProperty("--c", rgba(rgb, 1)); b.title = colour; b.setAttribute("aria-label", colour);
        b.addEventListener("click", () => { if (n !== chosen[at]) put(custom, chosen.map((c, k) => (k === at ? n : c))); });
        grid.appendChild(b);
      });
      const where = chosen.length === 1 && between[3] ? between[3] : at === 0 ? between[0] : at === chosen.length - 1 ? between[1] : between[2];
      said.textContent = word(32303).replace("%d", at + 1) + " · " + fixed.colours[chosen[at]][1] + " · " + word(where);
    } };
  }
  // In which corner of the picture the 3D view is: the four of them, on a small picture.
  function cornerRow() {
    const row = optionRow("corner", word(32002)), box = element("div", "image"), under = element("p", "under");
    const buttons = [32003, 32004, 32005, 32006].map((words, k) => {
      const b = element("button", ["br", "bl", "tr", "tl"][k]);
      b.type = "button"; b.title = word(words); b.setAttribute("aria-label", word(words));
      b.addEventListener("click", () => { if (option("corner") !== k) askOption("corner", k); });
      box.appendChild(b);
      return b;
    });
    row.append(box, under);
    return { row, fresh() {
      buttons.forEach((b, k) => { b.classList.toggle("on", k === option("corner")); b.setAttribute("aria-pressed", String(k === option("corner"))); });
      under.textContent = word([32003, 32004, 32005, 32006][option("corner")]);
    } };
  }
  /** The speakers there are now, and what opens their window. */
  function layoutRow() {
    const row = element("div", "setup"), number = element("b"), words = element("p", "under"), open = element("button", "key line", T("change"));
    open.type = "button";
    open.addEventListener("click", () => openLayout(open));
    row.append(number, words, open);
    return { row, fresh() {
      const set = net.speakers, now = set && set.now;
      if (!now) return;
      const w = set.words, floor = set.tables.counts[now.floor] != null ? set.tables.counts[now.floor] : now.floor, subs = now.subwoofers, high = 2 * now.pairs.length;
      number.textContent = floor + "." + subs + "." + high;
      words.textContent = [fillIn(w.summary[0], floor), fillIn(w.summary[subs > 1 ? 2 : subs === 0 && w.summary[4] ? 4 : 1], subs), fillIn(w.summary[3], high)].join(" · ");
    } };
  }
  // The three rooms from the side: where the speakers at ear height and the listener's head are in each.
  const sketch = (inside) => '<svg class="sketch" viewBox="0 0 56 40" aria-hidden="true">' + inside + "</svg>";
  const listener = (x, y) => '<circle class="who" cx="' + x + '" cy="' + y + '" r="3.6"/><path class="who" d="M' + (x - 6) + " " + (y + 12) + 'c0-9 12-9 12 0z"/>';
  const ROOM_PICTURES = [
    sketch('<path class="walls" d="M5 8h46v26H5z"/><rect x="8" y="28" width="6" height="6"/><rect x="42" y="28" width="6" height="6"/>' + listener(28, 20)),
    sketch('<path class="walls" d="M5 8h46v22H5z"/><rect x="8" y="24" width="6" height="6"/><rect x="42" y="24" width="6" height="6"/>' + listener(28, 27)),
    sketch('<path class="walls" d="M5 3h46v32H5z"/><rect x="8" y="17" width="6" height="6"/><rect x="42" y="17" width="6" height="6"/>' + listener(28, 20)),
  ];
  // The three frames (« Position »), the room seen from the back, toward its front wall: the
  // walls and the ceiling through the speakers' middles ("tight", drawn over them), the speakers against the
  // walls and up to the ceiling ("wide"), or all inside, room above those up high ("raised").
  const speakersAt = (spots) => spots.map(([x, y]) => '<rect x="' + x + '" y="' + y + '" width="6" height="6"/>').join("");
  const FRAME_PICTURES = [
    sketch(speakersAt([[2, 22], [48, 22], [17, 1], [33, 1]]) + '<path class="walls" d="M5 4h46v32H5z"/>' + listener(28, 24)),
    sketch('<path class="walls" d="M5 4h46v32H5z"/>' + speakersAt([[6, 22], [44, 22], [17, 5], [33, 5]]) + listener(28, 24)),
    sketch('<path class="walls" d="M5 4h46v32H5z"/>' + speakersAt([[7, 22], [43, 22], [17, 10], [33, 10]]) + listener(28, 24)),
  ];
  // The three looks of the channels: curtains on the circle, the circle itself, the glass
  const DISC_PICTURE = '<ellipse class="walls" cx="28" cy="27" rx="22" ry="8"/><circle class="who" cx="28" cy="24" r="3.4"/>';
  const DOME_PICTURES = [ // Horizon, Lueurs, Aurore
    sketch(DISC_PICTURE + '<path class="lit" d="M10.5 22.1A22 8 0 0 1 20.5 19.5M36.5 19.6A22 8 0 0 1 42.5 21"/><circle class="spot" cx="15" cy="20.5" r="2.3"/><circle class="spot" cx="39.5" cy="20.1" r="2.3"/>'),
    sketch('<path class="walls" d="M6 27a22 20 0 0 1 44 0"/>' + DISC_PICTURE + '<circle class="glow" cx="13" cy="17" r="6.5"/><circle class="glow" cx="41" cy="14.5" r="5"/>'),
    sketch(DISC_PICTURE + '<path class="lit thin" d="M12 21.2v-7M15 20.3v-11M18 19.7v-8M21 19.4v-4M36 19.4v-3M39 20v-7M42 20.9v-5"/>'),
  ];
  const percent = (v) => Lang.percent(v);
  function accentRow() { // the four colours, each its name under it
    const row = element("div", "row"), box = element("div", "palettes accents");
    const buttons = ACCENTS.map((name, k) => {
      const b = element("button");
      b.type = "button"; b.dataset.accent = name;
      b.appendChild(element("i")); b.appendChild(element("span", "", word(32428 + k)));
      b.addEventListener("click", () => { if (option("accent") !== k) askOption("accent", k); });
      box.appendChild(b);
      return b;
    });
    row.appendChild(box);
    return { row, fresh() {
      const at = option("accent");
      buttons.forEach((b, k) => { b.classList.toggle("on", k === at); b.setAttribute("aria-pressed", String(k === at)); });
    } };
  }
  const shownWhen = (name, each) => { each.row.dataset.when = name; return each; }; // OPTION_WHEN
  // As in Kodi's windows, the choice of a fresh install comes first; of the switches of a card, those that are on.
  const OPTION_CARDS = {
    look: () => [[32426, [accentRow()]]],
    scene: () => [
      [32363, [
        choiceRow({ name: 32021, option: "room", values: [2, 1, 0], words: [32403, 32402, 32401], unders: [32406, 32405, 32404], pictures: [2, 1, 0].map((k) => ROOM_PICTURES[k]) }),
        choiceRow({ name: 32413, option: "room_frame", values: [0, 1, 2], words: [32414, 32415, 32416], unders: [32419, 32420, 32421], pictures: FRAME_PICTURES }),
        shownWhen("speaker_stands", choiceRow({ name: 32441, option: "speaker_stands", values: [0, 1, 2], words: [32446, 32447, 32049], unders: [32442, 32445, 32443] })),
        choiceRow({ name: 32213, option: "seat", values: [0, 1, 2, 3], words: [32243, 32244, 32245, 32246], unders: [32247, 32248, 32249, 32250] }),
        shownWhen("seat_opacity", slideRow({ name: 32027, option: "seat_opacity", least: 0, lowest: 1, most: 100, step: 5, text: percent })), // never 0: "Aucun" hides it
        switchRow({ name: 32019, option: "screen", unders: [32399, 32398] }),
        shownWhen("screen_opacity", slideRow({ name: 32020, option: "screen_opacity", least: 0, lowest: 1, most: 100, step: 5, text: percent })),
      ]],
      [32361, [
        switchRow({ name: 32041, option: "objects_original", under: 32534 }),
        colourRow({ name: 32321, option: "ball_colours", made: (fixed) => fixed.balls, least: 1, first: [9, 1],
          ends: [32327, 32328], between: [32327, 32328, 32329, 32330] }),
        choiceRow({ name: 32212, option: "object_marks", values: [2, 1, 0], words: [32051, 32376, 32049], unders: [32333, 32332, 32331] }),
        choiceRow({ name: 32598, option: "object_sizes", values: [true, false], words: [32601, 32600], unders: [32603, 32602] }),
      ]],
    ],
    speakers: () => [
      [32085, [layoutRow()]],
      [32362, [
        colourRow({ name: 32367, option: "speaker_colours", made: (fixed) => fixed.loudness.slice(1).map((s) => s[2]), least: 2, first: [5, 3, 0],
          ends: [32334, 32335], between: [32311, 32312, 32313] }),
        switchRow({ name: 32558, option: "speakers_always", unders: [32562, 32563] }),
        switchRow({ name: 32032, option: "only_objects", unders: [32372, 32373] }),
      ]],
    ],
    binaural: () => option("kodi_binaural") === false ? [] : [ // where Kodi has no such sound setting, nothing to choose
      [32567, [
        saidRow(32909), // nobody chooses it: it is there while Kodi plays for headphones
        choiceRow({ name: 32570, option: "binaural_look", values: [1, 2, 0], words: [32573, 32574, 32572], unders: [32576, 32577, 32575], pictures: DOME_PICTURES }),
        choiceRow({ name: 32578, option: "binaural_view", values: [0, 1, 2, 3, 4], words: [32580, 32581, 32536, 32537, 32538], unders: [32582, 32583, 32781, 32782, 32783] }),
        colourRow({ name: 32784, option: "binaural_base_colours", made: () => LOUDNESS.slice(1).map((s) => s[2]), least: 2, first: [5, 3, 0],
          ends: [32334, 32335], between: [32311, 32312, 32313], mine: 32786 }),
        colourRow({ name: 32785, option: "binaural_height_colours", made: (fixed) => fixed.heights.map((s) => s[1]), least: 2, first: [12, 14, 15],
          ends: [32334, 32335], between: [32311, 32312, 32313], mine: 32786 }),
        colourRow({ name: 32794, option: "binaural_bass_colours", made: () => LOUDNESS.slice(1).map((s) => s[2]), least: 1, first: [5, 3, 0],
          ends: [32334, 32335], between: [32311, 32312, 32313, 32802], mine: 32786, about: 32798 }),
        switchRow({ name: 32796, option: "binaural_headphones", unders: [32801, 32800] }),
        shownWhen("binaural_headphones", colourRow({ name: 32795, option: "binaural_headphone_colours", made: () => LOUDNESS.slice(1).map((s) => s[2]), least: 2, first: [5, 3, 0],
          ends: [32334, 32335], between: [32311, 32312, 32313], mine: 32786 })),
        slideRow({ name: 32584, option: "binaural_listener", least: 0, most: 100, step: 5, text: percent, under: 32585 }),
      ]],
    ],
    window: () => [
      [32030, [
        cornerRow(),
        slideRow({ name: 32007, option: "size", least: 60, most: 200, step: 10, text: percent, under: 32389 }),
        switchRow({ name: 32544, option: "room_edge", unders: [32547, 32548] }),
        choiceRow({ name: 32535, option: "room_view", values: [0, 1, 2, 3], words: [32322, 32536, 32537, 32538], unders: [32539, 32540, 32541, 32542] }),
        slideRow({ name: 32023, option: "opacity", least: 0, most: 100, step: 5, text: percent, under: 32390 }),
        slideRow({ name: 32410, option: "room_opacity", least: 0, most: 100, step: 5, text: percent, under: 32412 }),
        slideRow({ name: 32553, option: "grid_opacity", least: 0, most: 100, step: 5, text: percent, under: 32555 }),
        choiceRow({ name: 32383, option: "rounded", values: [false, true], words: [32385, 32384] }),
      ]],
      [32088, [
        switchRow({ name: 32047, option: "count", under: 32394 }),
        switchRow({ name: 32046, option: "logo", under: 32393 }),
        slideRow({ name: 32963, option: "logo_opacity", least: 0, most: 100, step: 5, text: percent, under: 32964 }),
        shownWhen("logo_inside", choiceRow({ name: 32557, option: "logo_inside", values: [false, true], words: [32549, 32550], unders: [32393, 32551] })),
        switchRow({ name: 32048, option: "channels", under: 32440 }),
        slideRow({ name: 32965, option: "channels_opacity", least: 0, most: 100, step: 5, text: percent, under: 32966 }),
      ]],
      [32667, [
        slideRow({ name: 32023, option: "infos_opacity", least: 0, most: 100, step: 5, text: percent, under: 32805 }),
      ]],
    ],
    audio: () => [
      [32082, [
        slideRow({ name: 32008, option: "offset_ms", least: -500, most: 500, step: 5, under: 32108, fine: true,
          text: (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v) + " ms" }),
      ]],
      [32009, [
        switchRow({ name: 32011, option: "streamed", under: 32111 }),
        switchRow({ name: 32885, option: "read_twice", under: 32886 }),
        switchRow({ name: 32010, option: "prefer_truehd", under: 32110 }),
      ]],
    ],
  };
  // Those that only count with another setting as it is: the seat's opacity without a seat, the surface's hidden,
  // the stands but in the high room (« Sur pieds »).
  const OPTION_WHEN = { seat_opacity: () => option("seat") !== 3, screen_opacity: () => option("screen") !== false,
    speaker_stands: () => option("room") === 2, logo_inside: () => option("logo") !== false,
    binaural_headphones: () => option("binaural_headphones") !== false };
  const optionRows = []; // [the row, what shows it again]
  let optionsMade = "";
  function refreshOptions() {
    applyAccent();
    const fixed = optionsFixed(), words = fixed ? JSON.stringify(fixed.words) : "";
    if (words !== optionsMade) { // made when Kodi has told its words, again should they change (another language)
      optionsMade = words; optionRows.length = 0;
      document.querySelectorAll("[data-cards]").forEach((place) => {
        place.textContent = "";
        if (!fixed) { place.appendChild(element("div", "card")).appendChild(element("p", "note", T("connecting"))); return; }
        for (const [title, rows] of OPTION_CARDS[place.dataset.cards]()) {
          const card = element("div", "card");
          card.appendChild(element("h3", "", word(title)));
          for (const each of rows) { card.appendChild(each.row); optionRows.push(each); }
          place.appendChild(card);
        }
      });
      $("heat-custom").textContent = "";
      if (fixed) optionRows.push(colourRow({ box: $("heat-custom"), option: "heat_custom", least: 2, first: [5, 3, 1, 0],
        ends: [32334, 32335], between: [32311, 32312, 32313] }));
    }
    if (!fixed) return;
    for (const each of optionRows) each.fresh();
    document.querySelectorAll("[data-when]").forEach((row) => { row.hidden = !OPTION_WHEN[row.dataset.when](); });
  }

  // ---- another language chosen on this device (lang.js: the words of index.html are already in it): Kodi's
  // words in it, and all that app.js wrote, written again
  Lang.onChange(() => {
    localize();
    optionsMade = null; // the settings' cards made again, also those that wait for Kodi
    titleMeters();
    showHeat(); // "Mixage d'origine", in Kodi's words
    refreshOptions();
    for (const kind in heads) nameHead(kind);
    showInfo(); // the number of objects
    listedAt = 0; // the list, at once
    if (layoutShown()) { layoutWin.keys = ""; renderLayout(); } // its rows made again, in Kodi's words
  });

  // ---- as a part of the page (page.js): its three modules, the settings, what plays
  const NAMES = { scene: "view_3d", meters: "levels", objects: "objects" }, BODY = { scene: "frame", meters: "meters", objects: "objects" };
  /** Its head: its name and the arrow of what it may show, then for the room the views and the padlock at the right. */
  function makeHead(kind) {
    const head = { name: element("span", "title"), small: element("small"), all: [] }, pick = head.pick = element("button", "pick");
    pick.type = "button"; pick.innerHTML = Icons.svg("down"); pick.setAttribute("aria-haspopup", "menu");
    pick.addEventListener("click", (e) => { e.stopPropagation(); Menus.open(pick, kind === "scene" ? sceneMenu : () => [...(kind === "meters" ? [{ name: T("notches"), check: options.notches, act: () => turnOption("notches") }, null] : []), Page.wholeItem(placed.get(kind).id)]); });
    head.name.addEventListener("click", () => pick.click()); head.name.classList.add("opens");
    if (kind === "scene") {
      const ways = element("div", "end ways");
      head.late = element("small", "late");
      for (const view of ["tv", "face", "top", "side"]) {
        const b = element("button", "", ""); b.type = "button"; b.dataset.view = view;
        b.addEventListener("click", () => choose(view));
        ways.append(b);
      }
      head.lock = element("button", "sq"); head.lock.type = "button"; head.lock.addEventListener("click", turnLock);
      ways.append(head.lock);
      head.ways = ways; head.all = [head.name, pick, head.small, head.late, ways];
    } else head.all = [head.name, pick, head.small];
    heads[kind] = head;
    nameHead(kind);
    if (kind === "scene") { markView(); showLock(); }
  }
  function nameHead(kind) {
    const head = heads[kind];
    head.name.textContent = T(NAMES[kind]);
    head.pick.title = T(kind === "scene" ? "view_choices" : "module_menu"); head.pick.setAttribute("aria-label", head.pick.title);
    if (kind === "scene") {
      for (const [view, key] of [["tv", "view_default"], ["face", "view_front"], ["top", "view_top"], ["side", "view_side"]])
        head.ways.querySelector('[data-view="' + view + '"]').textContent = T(key);
      showLock();
    }
  }
  /** What the arrow after its name opens (Menus, shell.js): its look on this page, and where to its settings. */
  function sceneMenu() {
    const heat = heatChoice().render === "heat";
    return [
      { name: T("scene_3d"), on: !heat, act: () => chooseHeat("render", "classic") },
      { name: T("heatmap"), on: heat, act: () => chooseHeat("render", "heat") },
      null,
      { name: T("play_bar"), check: options.play, act: () => turnOption("play") },
      null,
      { name: T("speaker_layout"), act: () => openLayout(heads.scene.pick) },
      { name: T("view_settings"), act: () => Page.tell("settings", heat ? "heat" : option("binaural") ? "binaural" : "scene") },
      null,
      Page.wholeItem(placed.get("scene").id),
    ].filter((each) => each !== undefined && each !== false);
  }
  function place(items) {
    const before = [...placed.keys()].join();
    for (const kind in BODY) {
      const item = items.find((i) => i.kind === kind), body = $(BODY[kind]);
      if (!item) {
        if (placed.delete(kind)) { document.getElementById("shelf").append(body); if (heads[kind]) heads[kind].all.forEach((e) => e.remove()); }
        continue;
      }
      placed.set(kind, item);
      if (!heads[kind]) makeHead(kind);
      if (body.parentNode !== item.host) item.host.append(body);
      if (heads[kind].name.parentNode !== item.head) item.head.append(...heads[kind].all);
      if (kind === "scene") { heads.scene.ways.classList.toggle("few", item.w < 470); heads.scene.small.hidden = item.w < 560; resize(); }
      if (kind === "meters") { fitMeters(); notch(); }
      if (kind === "objects") fitPlan();
    }
    if ([...placed.keys()].join() !== before) { meterShown = []; if (net.source && wanted() !== net.want) listenAgain(); showInfo(); }
  }
  /** What plays, for all the parts: also a video whose sound the 3D view has nothing of. */
  function film() {
    const p = net.connected && net.play && net.play.on ? net.play : null;
    if (!p) return { on: false, connected: net.connected, title: "", sound: "", picture: "", length: 0, held: false, fps: 0, at: () => null };
    return { on: true, connected: true, title: p.title || "", sound: p.sound || "", picture: p.picture || "", length: p.length || 0, held: Boolean(p.held), fps: p.fps || 0,
      at: () => { const now = p.held ? p.when : serverNow(); return now == null ? null : p.at + (now - p.when); } };
  }
  const NOTHING = { view: null, views: [] };
  Page.part("audio", { option, word: (n) => line1(word(n)), film, place, shown: () => (net.connected && net.shown) || NOTHING, version: () => net.version,
    connected: () => net.connected,
    ask: (changes) => askOptions(changes),
    playBar: () => options.play,
    shows: () => (heatChoice().render === "heat" ? "heat" : "scene"), // what a view that is saved has of it (views.py)
    modules: {
      scene: { name: () => T("view_3d"), tall: (w) => Math.round(Math.min(0.86 * w, 0.62 * innerHeight)) },
      meters: { name: () => T("levels"), tall: () => 196 },
      objects: { name: () => T("objects"), tall: (w) => Math.round(clamp(w - 62, 180, 360) + 110) },
    } });

  // ---- off we go
  refreshOptions();
  showInfo();
  keepTime(6).then(() => setInterval(() => keepTime(2), 10000));
  requestAnimationFrame(draw); // and listen() once the shell has said what the view on show has of it
  Page.on("begun", listen);
})();
