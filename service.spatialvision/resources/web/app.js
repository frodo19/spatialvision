/* Spatial Vision in a web browser: the room of the TV, in true 3D, turned with a finger.
 *
 * The add-on tells this page, several times a second and a little ahead of the film, where all is
 * (see web.py). The page keeps a clock in step with the box, and draws each moment when its time
 * comes, with what is in between. Nothing comes from the internet: all is drawn here.
 */
"use strict";
(function () {
  // The page's own words in the language of this device (lang.js); Kodi's come in both from Kodi (localize).
  const T = Lang.t, TN = Lang.n;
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
  // bar, STAND_WIDTH of its shadow's width, darker at its sides, as the TV's stand.png; its shadow black, that
  // opaque), "light" (as below one up high) or "none"
  const STANDS = ["dark", "light", "none"], STAND_WIDTH = 0.16, STAND_SHADOW = 0.69;
  const STAND_EDGE = [34, 37, 44], STAND_MIDDLE = [86, 93, 108];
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
  let LOUDNESS = LOUDNESS_MADE, BALLS = BALLS_MADE;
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
    if (known("ball_colours", "string")) {
      const [own, chosen] = coloursOf(option("ball_colours")), colours = rgbs(chosen);
      look.balls = own && colours.length ? colours : fixed.balls;
    }
    if (known("speaker_colours", "string")) {
      const [own, chosen] = coloursOf(option("speaker_colours")), colours = rgbs(chosen);
      look.loudness = own && colours.length > 1 ? ownLoudness(colours, fixed.loudness) : fixed.loudness;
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
    return Object.assign({}, info, { layout: set.layout, room, cubes: CUBES[style] ? style : info.cubes,
      lines: marks, wave: wave !== false, bass: true }); // all the subwoofers there are, unlit
  }
  let lookNow = {}; // the news with the settings over them, made again whenever either changes
  function takeLook() {
    lookNow = lookOf(newsNow());
    takeColours(lookNow);
  }
  function takeColours(info) {
    const balls = info && info.balls, loud = info && info.loudness;
    BALLS = Array.isArray(balls) && balls.length && balls.every(isColour) ? balls : BALLS_MADE;
    LOUDNESS = Array.isArray(loud) && loud.length === LOUDNESS_MADE.length && loud.every((s) => Array.isArray(s) && isColour(s[2]))
      ? loud.map((s, k) => [k ? s[0] : SILENT, s[1], s[2]]) : LOUDNESS_MADE;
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
  const VIEWS = { tv: CAMERAS.tight.slice(), face: [0, 0.30], top: [0, Math.PI / 2], side: [-Math.PI / 2, 0.12] };
  const QUERY = new URLSearchParams(location.search);
  const LEAD = Number(QUERY.get("lead") || 0.03); // seconds from drawing to being seen
  // What may stay over the room in full screen. The box at the top left holds two of them: the
  // format's logo, and the words beside it (so many objects, or the layout of the channels).
  // Their names: lang.js's "part_" and theirs.
  const PARTS = ["mode", "meters", "format", "channels", "film", "views", "list"];

  const $ = (id) => document.getElementById(id);
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const mix = (a, b, t) => a.map((v, k) => Math.round(v + (b[k] - v) * t));
  const rgba = (c, a) => "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + a.toFixed(3) + ")";
  const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

  function heard(db) {
    if (db == null || db <= SILENT) return [0, LOUDNESS[0][2]];
    let k = 0;
    while (k < LOUDNESS.length - 2 && db > LOUDNESS[k + 1][0]) k++;
    const [low, faint, dull] = LOUDNESS[k], [high, strong, bright] = LOUDNESS[k + 1];
    const part = Math.min(1, (db - low) / (high - low));
    return [faint + (strong - faint) * part, mix(dull, bright, part)];
  }
  const tint = (z) => blend(BALLS, z);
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
  /** That room drawn from now on; what was worked out for another is worked out again, its heat tables asked
   * (those of each room in each frame: another frame is another room for them). */
  function useRoom(told) {
    const r = roomOf(told), key = JSON.stringify(r);
    if (key === roomKey) return;
    const other = r.name !== ROOM.name || r.frame !== ROOM.frame || r.tall !== ROOM.tall;
    ROOM = r; roomKey = key;
    HEIGHT = r.height; BASE = r.base; FLOATING = r.floating; WALLS = r.walls;
    if (r.camera[0] !== VIEWS.tv[0] || r.camera[1] !== VIEWS.tv[1]) { // the TV's view of this frame; seen from it, the page goes there
      VIEWS.tv = r.camera.slice();
      if (cam.view === "tv") cam.glide = { start: performance.now(), from: [cam.yaw, cam.pitch, cam.zoom], to: [VIEWS.tv[0], VIEWS.tv[1], 1] };
    }
    frame();
    heatAir = null; fans = null;
    heatRun.map = null; heatRun.changed = true; heatField.madeAt = -1e9;
    if (other) { heatRun.tables = null; heatRun.cells = null; heatRun.askedAt = -1e9; }
    roomLayer.key = ""; layoutView.room.key = ""; seat.key = "";
  }
  // The page's room: as the viewer tells it, else as the settings have it (while no film plays).
  const pageRoom = () => lookNow.room || (net.speakers && net.speakers.now && net.speakers.now.room) || null;

  // ---- what the add-on tells
  const net = { connected: false, version: null, era: null, idle: true, info: {}, clock: null, moments: [], samples: [],
    objects: false, source: null, want: "", // whether the film has objects; the events, and the heat maps asked with them
    speakers: null }; // what the speaker layout window needs, as Kodi tells it (web.speakers_told)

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
        net.samples.push({ offset: answer.now - (t0 + t1) / 2000, rtt: t1 - t0 });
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
  // moments (see heatWant). Another choice, another address.
  function listen() {
    const want = heatWant(), source = new EventSource("events" + (want ? "?heat=" + want : ""));
    net.source = source; net.want = want;
    const on = (kind, act) => source.addEventListener(kind, (e) => { if (net.source === source) act(JSON.parse(e.data)); });
    on("hello", (d) => {
      if (net.version && d.version && d.version !== net.version) { location.reload(); return; }
      net.version = d.version; net.connected = true;
      net.era = d.era; net.idle = d.idle; net.info = d.info || {}; net.clock = d.clock; net.moments = []; drawn.t = null;
      takeLook();
      net.objects = !!d.objects; net.heatRoom = d.heatroom || null;
      heatForget(); heatFeed(d.m || []);
      take(d.m || [], d.clock && d.clock.held);
      showSpeakers(d.speakers || null); // before the heat map's choices: "Mixage d'origine" is in there
      showOptionsTold(d.options || null);
      showInfo();
      showTv(d.tv === undefined ? null : d.tv);
      showRemember(d.remember === undefined ? null : d.remember);
    });
    on("info", (d) => { net.info = d; takeLook(); showInfo(); });
    on("options", (d) => showOptionsTold(d));
    on("tv", (d) => showTv(d.on));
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
    source.onerror = () => { if (net.source === source) { net.connected = false; showTv(); showRemember(); showSpeakers(); } };
    source.onopen = () => { if (net.source === source) { net.connected = true; showTv(); showRemember(); showSpeakers(); } };
  }
  function listenAgain() {
    if (net.source) net.source.close();
    listen();
  }

  function lerpLevels(a, b, w) {
    if (!a || (b && b.length !== a.length)) return b; if (!b) return a; // another room of speakers since
    return a.map((v, k) => v + (b[k] - v) * w);
  }
  /** What is in the room at that film time: {objects: [[index, x, y, z, light, stir]], levels, late}. */
  function at(time) {
    const m = net.moments;
    if (!m.length || time == null) return null;
    let k = m.length - 1;
    while (k > 0 && m[k].t > time) k--;
    const a = m[k], b = m[k + 1];
    if (!b || time <= a.t) return { objects: a.o, levels: a.s, late: time - a.t > 0.12 };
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
    return { objects, levels: lerpLevels(a.s, b.s, w), late: false };
  }

  // ---- where one looks from
  const cam = { yaw: VIEWS.tv[0], pitch: VIEWS.tv[1], zoom: 1, view: "tv", moved: 0, glide: null };
  function basis(yaw, pitch) {
    const sy = Math.sin(yaw), cy = Math.cos(yaw), sp = Math.sin(pitch), cp = Math.cos(pitch);
    const r = [cy, -sy, 0], f = [sy * cp, cy * cp, -sp], u = [sy * sp, cy * sp, cp];
    return { r, f, u, c: [-DISTANCE * f[0], -DISTANCE * f[1], LOOK_Z - DISTANCE * f[2]], yaw, pitch };
  }
  function toEye(b, p) { // (right, up, depth)
    const x = p[0], y = p[1], z = p[2] - LOOK_Z;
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
  function lens(b, w, h, zoom = cam.zoom) {
    let u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity;
    for (const p of FRAME) {
      const [right, up, depth] = toEye(b, p);
      const u = right / depth, v = -up / depth;
      u0 = Math.min(u0, u); u1 = Math.max(u1, u); v0 = Math.min(v0, v); v1 = Math.max(v1, v);
    }
    const margin = Math.min(w, h) * 0.04;
    const F = Math.min((w - 2 * margin) / (u1 - u0), (h - 2 * margin) / (v1 - v0)) * zoom;
    return { b, F, cx: w / 2 - F * (u0 + u1) / 2, cy: h / 2 - F * (v0 + v1) / 2, lw: Math.max(0.6, F / FOCAL * 1.15) };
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
  function cubeFaces(L, centre, half) {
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
  function fillFace(g, points, fill) {
    g.beginPath(); points.forEach((p, k) => (k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); g.closePath();
    g.fillStyle = fill; g.fill();
  }
  // Rounded at the corners, as the TV's pictures are: a sharp corner seen at a slant would otherwise
  // shoot out past the box.
  function strokeFace(g, points, stroke, width) {
    g.beginPath(); points.forEach((p, k) => (k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); g.closePath();
    g.strokeStyle = stroke; g.lineWidth = width; g.lineJoin = "round"; g.stroke();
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
  function seatReady() {
    if (seat.program || seat.failed) return !!seat.program;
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
  // box paints nothing for it); it is drawn here in 3D, so that it is seen from any side.
  const HEATS = { objects: ["fog", "dots"], flat: ["sheet", "balls"], colours: ["green", "weather", "custom", "neon"] };
  // The choices: the TV's (info.heat, and "Mixage d'origine" as Kodi's settings have it), followed, until
  // one is changed on this device; from then on this device's own, kept here, never sent anywhere, until
  // "Resynchroniser". Without "Mixage d'origine", the sound as the listener's speakers play it.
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
    const from = heatOwn || { render: tv.on ? "heat" : "classic", objects: tv.objects, flat: tv.flat, colours: tv.colours, original };
    const first = { objects: "fog", flat: "sheet", colours: "weather" }; // as Kodi's settings have them at first
    const pick = (name, value) => (HEATS[name].includes(value) && (value !== "custom" || Heat.COLOURS.custom) ? value : first[name]);
    return { render: from.render === "heat" ? "heat" : "classic", objects: pick("objects", from.objects),
      flat: pick("flat", from.flat), colours: pick("colours", from.colours),
      original: typeof from.original === "boolean" ? from.original : original };
  }
  // Without a graphics card, dots in place of the fog, balls in place of the sheet.
  const drawable = (look) => (look === "fog" || look === "sheet") && !heatReady() ? (look === "fog" ? "dots" : "balls") : look;
  /** What this page asks web.py for in its address: its heat maps with objects and without, and whether
   * as the listener's speakers play the film ("room") or the original mix ("mix"); "" for none. */
  function heatWant() {
    const c = heatChoice();
    return c.render === "heat" && typeof Heat !== "undefined"
      ? drawable(c.objects) + "," + drawable(c.flat) + "," + (c.original ? "mix" : "room") : "";
  }
  /** The heat map's look now, null for the classic view. */
  function heatLook() {
    const c = heatChoice();
    if (c.render !== "heat" || net.idle || typeof Heat === "undefined" || !net.want) return null;
    return drawable(net.objects ? c.objects : c.flat);
  }

  // -- brought from moment to moment, as web.py tells them
  const heatRun = { grid: typeof Heat !== "undefined" ? new Heat.Grid() : null, roomGrid: typeof Heat !== "undefined" ? new Heat.Grid() : null,
    map: null, era: null, changed: false, tables: null, asking: false, askedAt: -1e9, cells: null, grow: 1, told: null, room: null };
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
  function heatTables() { // what each place along the walls does to each ball: the room drawn's, in its frame
    if (heatRun.tables || heatRun.asking || performance.now() - heatRun.askedAt < 5000) return heatRun.tables;
    heatRun.asking = true; heatRun.askedAt = performance.now();
    const room = ROOM.name, framed = ROOM.frame, tall = ROOM.tall;
    fetch("heat?v=" + encodeURIComponent(net.version || "") + "&room=" + encodeURIComponent(room) + "&frame=" + encodeURIComponent(framed)
          + (tall ? "&tall=1" : ""))
      .then((r) => r.json()).then((t) => {
        if (room !== ROOM.name || framed !== ROOM.frame || tall !== ROOM.tall) return; // another room since: its own are asked for
        heatRun.tables = t;
        heatRun.cells = Heat.ballCells(t.depth, tvNear, WALLS); // up to the walls, in the TV's order, as its table has them
        heatRun.grow = Heat.ballCell(WALLS) / Heat.BALL_CELL; // the balls as large as the squares are
      }).catch(() => { /* asked again a little later */ }).finally(() => { heatRun.asking = false; });
    return null;
  }
  function tvNear(x, y) { // scene.project's nearness, of a place on the floor
    const [yaw, pitch] = VIEWS.tv;
    const ahead = x * Math.sin(yaw) + y * DEPTH * Math.cos(yaw);
    return DISTANCE / (DISTANCE + ahead * Math.cos(pitch) + LOOK_Z * Math.sin(pitch));
  }
  function heatAdvance(look, now) {
    const run = heatRun, original = heatChoice().original, room = original ? Heat.TODAY : heatRoom();
    if (!room) return null; // not told yet
    if (!run.map || run.map.look !== look || run.era !== net.era || run.map.room !== room) {
      const tables = look === "balls" ? heatTables() : null;
      if (look === "balls" && !tables) return null;
      run.map = new Heat.Map(look, tables, original ? run.grid : run.roomGrid, room); run.era = net.era; run.changed = true;
    }
    const map = run.map;
    if (map.t !== null && now < map.t - 0.5) map.restart(); // back in the film
    for (const m of net.moments) {
      if (m.t > now + 1e-6) break;
      if (map.t !== null && m.t <= map.t + 1e-6) continue;
      if (map.step(m)) run.changed = true;
    }
    return map;
  }

  // -- the fog's air and the sheet's floor, from what heat.js has
  const VOL_LOW = -90, VOL_STEP = 0.375; // dB of the first byte of the grid's picture, and from one to the next
  let heatAir = null; // the fog's, of the room drawn: made when first seen (useRoom)
  function fan(x, y, fx, fy) { // make_heat.fan, in power; y in the room's units
    const far = Math.hypot(fx, fy), along = (x * fx + y * fy) / far, off = Math.abs(x * fy - y * fx) / far;
    const part = clamp(along / far, 0, 1), width = 0.10 + 0.32 * part * Math.min(1, far);
    const over = along > far ? along - far : along < 0 ? -along : 0;
    return Math.exp(-(off * off + over * over) / (width * width)) * 10 ** (-14 * (1 - part) ** 1.5 / 10);
  }
  const SHEET = [64, 80]; // the sheet's grid on the floor, up to the walls drawn (WALLS)
  let fans = null; // of each place along the walls, on that grid: made again for other walls (useRoom)
  function makeFans() {
    const [nx, ny] = SHEET, cells = nx * ny, [wide, deep] = WALLS;
    fans = new Float32Array(Heat.WALL * cells);
    for (let w = 0; w < Heat.WALL; w++) {
      const [fx, fy] = Heat.wall(w); // where the speakers are, whatever the frame
      for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
        fans[w * cells + j * nx + i] = fan(-wide + (i + 0.5) * 2 * wide / nx, -deep + (j + 0.5) * 2 * deep / ny, fx, fy * DEPTH);
      }
    }
  }
  const heatField = { air: null, floor: null, madeAt: -1e9, stamp: 0 };
  function heatFields(L, look, map) { // as often as the moments come, at most, or as one looks from elsewhere
    const wall = performance.now();
    if (look === "fog") {
      // What is at ear height is half a cube high (scene.lifted), at the head's height in the high room.
      if (!heatAir) heatAir = new Heat.Air(DEPTH, HEIGHT, BASE === null ? CUBES.glass.half / HEIGHT : BASE, ROOM.ear, WALLS);
      if (heatAir.seenFrom(L.b.c)) { heatRun.changed = true; heatField.madeAt = -1e9; }
    }
    if (!heatRun.changed || wall - heatField.madeAt < 30) return;
    heatRun.changed = false; heatField.madeAt = wall; heatField.stamp++;
    if (look === "fog") {
      heatField.air = heatAir.fill(map.levels, heatField.air || new Float32Array(Heat.GRID[0] * Heat.GRID[1] * Heat.GRID[2]));
    } else if (look === "sheet" && map.weights) {
      if (!fans) makeFans();
      const cells = SHEET[0] * SHEET[1], out = heatField.floor || (heatField.floor = new Float32Array(cells));
      out.fill(0);
      map.weights.forEach((w, n) => { if (w > 1e-8) for (let c = 0; c < cells; c++) out[c] += w * fans[n * cells + c]; });
    }
  }

  // -- drawn by the graphics card: the fog through the room, the sheet on its floor
  const HEAT_VERTEX = "attribute vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }";
  const HEAT_COMMON = `
precision highp float;
uniform vec3 uC, uR, uU, uF, uBox;
uniform vec2 uCentre;
uniform float uScale, uFocal, uHigh, uMargin, uLow, uStep;
uniform vec4 uInk[7];
uniform float uSeen[7];
vec3 rayOf() {
  vec2 page = vec2(gl_FragCoord.x, uHigh - gl_FragCoord.y) / uScale;
  return normalize(uF + uR * (page.x - uCentre.x) / uFocal - uU * (page.y - uCentre.y) / uFocal);
}
float decode(float code) { return code < 0.5 / 255.0 ? -200.0 : uLow + code * 255.0 * uStep; }
vec4 ink(float db) {
  for (int k = 0; k < 6; k++) {
    if (db <= uInk[k + 1].a || k == 5) {
      float part = clamp((db - uInk[k].a) / (uInk[k + 1].a - uInk[k].a), 0.0, 1.0);
      return vec4(mix(uInk[k].rgb, uInk[k + 1].rgb, part), mix(uSeen[k], uSeen[k + 1], part));
    }
  }
  return vec4(0.0);
}`;
  const told = (v) => v.toFixed(4); // a number as the graphics card's language has it
  const fogShader = () => HEAT_COMMON + `
uniform sampler2D uVol;
uniform vec3 uGrid;
uniform float uCross, uTime;
float seenAt(float db) { // how opaque the fog is, by how loud (fog.SEEN)
${Heat.FOG.SEEN.slice(1).map(([high, more], k) => { const [low, less] = Heat.FOG.SEEN[k]; return `  if (db <= ${told(high)}) return mix(${told(less)}, ${told(more)}, clamp((db - (${told(low)})) / ${told(high - low)}, 0.0, 1.0));`; }).join("\n")}
  return ${told(Heat.FOG.SEEN[Heat.FOG.SEEN.length - 1][1])};
}
float hash(vec3 p) {
  p = fract(p * vec3(0.1031, 0.1030, 0.0973));
  p += dot(p, p.yxz + 33.33);
  return fract((p.x + p.y) * p.z) * 2.0 - 1.0;
}
float noise(vec3 x) {
  vec3 i = floor(x), f = fract(x);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1.0, 0.0, 0.0)), f.x), mix(hash(i + vec3(0.0, 1.0, 0.0)), hash(i + vec3(1.0, 1.0, 0.0)), f.x), f.y),
             mix(mix(hash(i + vec3(0.0, 0.0, 1.0)), hash(i + vec3(1.0, 0.0, 1.0)), f.x), mix(hash(i + vec3(0.0, 1.0, 1.0)), hash(i + vec3(1.0, 1.0, 1.0)), f.x), f.y), f.z);
}
float smoke(vec3 p) { return noise(p) + 0.7 * noise(p * 2.03 + 11.0) + 0.45 * noise(p * 4.01 + 23.0); }
float power(vec3 q) {
  vec3 g = clamp((q + vec3(uBox.x, uBox.y, 0.0)) / vec3(2.0 * uBox.x, 2.0 * uBox.y, uBox.z) * uGrid - 0.5, vec3(0.0), uGrid - 1.0);
  float k0 = floor(g.z), k1 = min(k0 + 1.0, uGrid.z - 1.0), wide = uGrid.x * uGrid.z, v = (g.y + 0.5) / uGrid.y;
  float a = texture2D(uVol, vec2((k0 * uGrid.x + g.x + 0.5) / wide, v)).r;
  float b = texture2D(uVol, vec2((k1 * uGrid.x + g.x + 0.5) / wide, v)).r;
  float db = decode(mix(a, b, g.z - k0));
  return db < -150.0 ? 0.0 : exp2(db * 0.33219281);
}
void main() {
  vec3 ray = rayOf(), lo = vec3(-uBox.x, -uBox.y, 0.0), hi = uBox;
  vec3 d = vec3(abs(ray.x) < 1e-6 ? 1e-6 : ray.x, abs(ray.y) < 1e-6 ? 1e-6 : ray.y, abs(ray.z) < 1e-6 ? 1e-6 : ray.z);
  vec3 t0 = (lo - uMargin - uC) / d, t1 = (hi + uMargin - uC) / d;
  vec3 near = min(t0, t1), far = max(t0, t1);
  float enter = max(max(max(near.x, near.y), near.z), 0.0), leave = min(min(far.x, far.y), far.z);
  if (leave <= enter) { gl_FragColor = vec4(0.0); return; }
  float step = (leave - enter) / 28.0, sum = 0.0;
  vec3 middle = vec3(0.0);
  for (int k = 0; k < 28; k++) {
    vec3 q = clamp(uC + ray * (enter + (float(k) + 0.5) * step), lo, hi);
    float p = power(q);
    sum += p; middle += p * q;
  }
  if (sum <= 0.0) { gl_FragColor = vec4(0.0); return; }
  middle /= sum;
  // How loud it is there (fog.Fog._fog), under a soft smoke that drifts and some tints: the louder,
  // the thicker and the hotter, up the whole palette.
  float level = min(3.0103 * log2(sum * step / uCross), -2.0);
  float a = smoke(middle * 2.85 - vec3(0.23 * uTime, 0.0, 0.0));
  float b = smoke(middle * 3.9 + vec3(0.21 * uTime, 5.0, 3.0) + 31.0);
  float c = noise(middle * 8.0 + 47.0);
  level += clamp(1.6 * a + 3.0, 0.0, 6.0) + clamp(1.6 * b + 3.0, 0.0, 6.0) + clamp(1.8 * c + 2.0, 0.0, 4.9) - 8.0;
  level = ${told(Heat.FOG.CAP[0])} - ${told(Heat.FOG.CAP[1])} * log(1.0 + exp((${told(Heat.FOG.CAP[0])} - level) / ${told(Heat.FOG.CAP[1])}));
  float alpha = seenAt(level);
  alpha = alpha < ${told(Heat.FOG.CLEAR)} ? 0.0 : min(alpha, 0.88);
  gl_FragColor = vec4(ink(level).rgb * alpha, alpha);
}`;
  const SHEET_SHADER = HEAT_COMMON + `
uniform sampler2D uFloor;
uniform vec2 uGrid;
uniform float uLevel; // the height it lies at (scene.room_told's floor): the room's floor
void main() {
  vec3 ray = rayOf();
  if (ray.z > -1e-4) { gl_FragColor = vec4(0.0); return; }
  vec3 q = uC + ray * ((uLevel - uC.z) / ray.z);
  if (abs(q.x) > uBox.x + uMargin || abs(q.y) > uBox.y + uMargin) { gl_FragColor = vec4(0.0); return; }
  vec2 g = clamp((q.xy + uBox.xy) / (2.0 * uBox.xy) * uGrid, vec2(0.5), uGrid - 0.5);
  float db = decode(texture2D(uFloor, g / uGrid).r);
  if (db < uInk[0].a + 0.35) { gl_FragColor = vec4(0.0); return; }
  vec4 seen = ink(min(db, uInk[6].a));
  gl_FragColor = vec4(seen.rgb * seen.a, seen.a);
}`;
  const heatGl = { canvas: document.createElement("canvas"), gl: null, fog: null, sheet: null, failed: false, sent: -1 };
  function heatReady() {
    if (heatGl.gl || heatGl.failed) return !!heatGl.gl;
    try {
      const gl = heatGl.canvas.getContext("webgl", { premultipliedAlpha: true, preserveDrawingBuffer: true, antialias: false });
      if (!gl) throw new Error("no WebGL");
      const make = (kind, text) => {
        const s = gl.createShader(kind); gl.shaderSource(s, text); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        return s;
      };
      const program = (text) => {
        const p = gl.createProgram(), places = new Map();
        gl.attachShader(p, make(gl.VERTEX_SHADER, HEAT_VERTEX)); gl.attachShader(p, make(gl.FRAGMENT_SHADER, text));
        gl.bindAttribLocation(p, 0, "a");
        gl.linkProgram(p);
        if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
        const where = (name) => places.get(name) || places.set(name, gl.getUniformLocation(p, name)).get(name);
        return { p, set: (name, ...v) => gl["uniform" + v.length + "f"](where(name), ...v), where };
      };
      const texture = () => {
        const t = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, t);
        for (const [what, how] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
          [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, what, how);
        return t;
      };
      heatGl.fog = program(fogShader()); heatGl.sheet = program(SHEET_SHADER);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      heatGl.vol = texture(); heatGl.floor = texture();
      heatGl.gl = gl;
      return true;
    } catch (e) {
      console.warn("heat map:", e);
      heatGl.failed = true;
      return false;
    }
  }
  function encoded(values, count) { // dB, a byte each, 0 being nothing
    const bytes = new Uint8Array(count);
    for (let c = 0; c < count; c++) {
      const v = values[c];
      if (v > 0) bytes[c] = clamp(Math.round((10 * Math.log10(v) - VOL_LOW) / VOL_STEP), 1, 255);
    }
    return bytes;
  }
  /** The fog or the sheet over the whole room, on a buffer smaller than the screen: they are soft. */
  function heatPicture(L, w, h, look, colours, time) {
    const gl = heatGl.gl, prog = look === "fog" ? heatGl.fog : heatGl.sheet;
    const k = clamp(320 / Math.max(w, h), 0.2, 0.5), wide = Math.max(1, Math.round(w * k)), high = Math.max(1, Math.round(h * k));
    if (heatGl.canvas.width !== wide || heatGl.canvas.height !== high) { heatGl.canvas.width = wide; heatGl.canvas.height = high; }
    gl.viewport(0, 0, wide, high);
    gl.useProgram(prog.p);
    gl.activeTexture(gl.TEXTURE0);
    const sent = look + heatField.stamp;
    if (look === "fog") {
      gl.bindTexture(gl.TEXTURE_2D, heatGl.vol);
      const [nx, ny, nz] = Heat.GRID;
      if (heatGl.sent !== sent) gl.texImage2D(gl.TEXTURE_2D, 0, gl.LUMINANCE, nx * nz, ny, 0, gl.LUMINANCE, gl.UNSIGNED_BYTE, encoded(heatField.air, nx * ny * nz));
      prog.set("uGrid", nx, ny, nz); prog.set("uCross", Heat.crossing); prog.set("uTime", time);
      gl.uniform1i(prog.where("uVol"), 0);
    } else {
      gl.bindTexture(gl.TEXTURE_2D, heatGl.floor);
      if (heatGl.sent !== sent) gl.texImage2D(gl.TEXTURE_2D, 0, gl.LUMINANCE, SHEET[0], SHEET[1], 0, gl.LUMINANCE, gl.UNSIGNED_BYTE, encoded(heatField.floor, SHEET[0] * SHEET[1]));
      prog.set("uGrid", ...SHEET); prog.set("uLevel", ROOM.floor);
      gl.uniform1i(prog.where("uFloor"), 0);
    }
    heatGl.sent = sent;
    const b = L.b, stops = look === "sheet" ? Heat.flatStops(colours) : Heat.COLOURS[colours].slice();
    while (stops.length < 7) { const [db, seen, c] = stops[stops.length - 1]; stops.push([db + 1, seen, c]); } // as many as uInk
    prog.set("uC", ...b.c); prog.set("uR", ...b.r); prog.set("uU", ...b.u); prog.set("uF", ...b.f);
    prog.set("uBox", ...WALLS); prog.set("uCentre", L.cx, L.cy); // the fog and the sheet up to the walls
    prog.set("uScale", k); prog.set("uFocal", L.F); prog.set("uHigh", high);
    prog.set("uMargin", 1.5 * DISTANCE / (L.F * k)); prog.set("uLow", VOL_LOW); prog.set("uStep", VOL_STEP);
    gl.uniform4fv(prog.where("uInk"), stops.flatMap(([db, , c]) => [c[0] / 255, c[1] / 255, c[2] / 255, db]));
    gl.uniform1fv(prog.where("uSeen"), stops.map(([, seen]) => seen));
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }
  function hull(points) { // the outline of these, round the outside
    const p = points.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]), cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const lower = [], upper = [];
    for (const q of p) { while (lower.length > 1 && cross(lower[lower.length - 2], lower[lower.length - 1], q) <= 0) lower.pop(); lower.push(q); }
    for (const q of p.reverse()) { while (upper.length > 1 && cross(upper[upper.length - 2], upper[upper.length - 1], q) <= 0) upper.pop(); upper.push(q); }
    return lower.slice(0, -1).concat(upper.slice(0, -1));
  }

  // -- the balls, as the TV draws them: a few pictures of each colour, made once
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
  const stepLooks = new Map(); // made once: [colour, opacity, lit, radius in the room] of a step of a ball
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
    const radius = (SIZES[j][1] + (SIZES[j + 1][1] - SIZES[j][1]) * clamp((level - SIZES[j][0]) / (SIZES[j + 1][0] - SIZES[j][0]), 0, 1)) * Heat.BALL_CELL / 2;
    found = [colour, opacity, lit, radius];
    stepLooks.set(key, found);
    return found;
  }
  function spriteAt(g, L, centre, radius, sprite, opacity) {
    const [x, y, depth] = project(L, centre), r = L.F * radius / depth;
    g.globalAlpha = opacity;
    g.drawImage(sprite, x - r, y - r, 2 * r, 2 * r);
  }
  // -- the comets (heat.Comets), as the TV draws them: of each object a layer of its own, where the brighter of
  // two spots shows (as the TV's palette has it), then given to the room as light
  const cometLayers = new Map(); // by object: [canvas, its context]
  function drawComets(L, comets, colours, things) {
    const C = Heat.COMETS, inks = new Map(), seen = new Set(), whole = (x) => Math.max(0, Math.round(x));
    const ink = (colour, bright) => { // as light: the colour of the TV's palette, as much as it is opaque
      const key = colour * 64 + bright;
      let found = inks.get(key);
      if (!found) {
        const [rgb, opacity] = Heat.cometInk(colours, colour, bright);
        inks.set(key, found = "rgb(" + rgb.map((v) => Math.round(v * opacity)).join() + ")");
      }
      return found;
    };
    for (const [index, chain] of comets.chains()) {
      const spots = chain.map(([x, y, z, wide, bright, colour, head]) => {
        const [px, py, depth] = project(L, world(x, y, z, C.CUBE));
        return { x: px, y: py, r: L.F * wide / depth, bright, colour, head, depth };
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
      things.push({ depth: last.depth, draw: () => {
        ctx.save();
        ctx.globalCompositeOperation = "screen";
        ctx.drawImage(canvas, 0, 0, cw, ch, x0, y0, cw / scale, ch / scale);
        ctx.restore();
      } });
    }
    for (const index of [...cometLayers.keys()]) if (!seen.has(index)) cometLayers.delete(index);
  }
  const pyRoundHalf = (x) => Math.max(0, Math.round(x));
  /** The heat map instead of the speakers and objects: its layer now, under the seat; what stands in
   * the room among the things, to be drawn as far back as each is. */
  function drawHeat(L, look, now, state, things) {
    if (now == null) return;
    const map = heatAdvance(look, now);
    if (!map || map.t === null) return;
    const colours = heatChoice().colours;
    if (look === "fog" || look === "sheet") {
      if (look === "fog" ? !map.levels : !map.weights) return;
      heatFields(L, look, map);
      if (look === "fog" ? !heatField.air : !heatField.floor) return;
      heatPicture(L, W, H, look, colours, now);
      const corners = [], [wide, deep, high] = WALLS; // within the walls
      for (const x of [-wide, wide]) for (const y of [-deep, deep]) for (const z of look === "fog" ? [0, high] : [ROOM.floor]) corners.push(project(L, [x, y, z]));
      ctx.save();
      ctx.beginPath();
      hull(corners).forEach((p, k) => (k ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])));
      ctx.closePath(); ctx.clip();
      ctx.drawImage(heatGl.canvas, 0, 0, W, H);
      ctx.restore();
    } else if (look === "dots") { // the comets: the setting's name is from before them
      if (map.comets.at !== null) drawComets(L, map.comets, colours, things);
    } else if (map.steps && heatRun.cells) {
      heatRun.cells.forEach(([x, y], b) => {
        const [colour, opacity, lit, made] = stepLook("ball", map.steps[b], colours), radius = made * heatRun.grow, centre = [x, y, ROOM.floor + radius];
        things.push({ depth: toEye(L.b, centre)[2], draw: () => { spriteAt(ctx, L, centre, radius, heatSprite("ball", colour, 1, lit), opacity); ctx.globalAlpha = 1; } });
      });
    }
  }

  // ---- drawing, every frame
  // What the cubes, subwoofers and lines draw on: the room's canvas, or for a moment the speaker
  // layout window's (drawLayout).
  const canvas = $("room"), roomCtx = canvas.getContext("2d");
  let ctx = roomCtx;
  let W = 0, H = 0, scale = 1;
  function resize() {
    const box = canvas.getBoundingClientRect();
    W = Math.max(1, box.width); H = Math.max(1, box.height);
    scale = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(W * scale); canvas.height = Math.round(H * scale);
    roomLayer.key = ""; seat.key = "";
    centreWords(); // the logo may have another size now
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

  function draw(time) {
    // While the speaker layout window is over it, the room waits: nothing of it is seen.
    if (layoutShown()) { requestAnimationFrame(draw); return; }
    glide(time);
    if (!W) resize();
    useRoom(pageRoom()); // another since the last frame: drawn so from now on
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
    const seatKind = info.seat_kind in SEATS || info.seat_kind === "none" ? info.seat_kind : "armchair";
    const seatLight = seatKind === "none" ? 0 : info.seat ?? 1, seatDepth = toEye(L.b, [0, 0.05, 0.2 - seatSink(seatKind)])[2];
    // A wide seat hides what is below a speaker in front of the listener: that is drawn before it.
    const hides = seatLight > 0 && seatKind in SEAT_HIDES ? SEAT_HIDES[seatKind] : null;
    // The heat map, in place of the objects and the speakers.
    const look = heatLook(info);
    if (look) drawHeat(L, look, now, state, things);

    // The speakers, unless only the objects are wanted: where the listener has them.
    if (!info.alone && !look) {
      layout.names.forEach((name, n) => {
        if (layout.kinds[n] === "sub") return;
        const [x, y, z] = layout.places[n], centre = world(x, y, z, half);
        let [light, colour] = heard(state && state.levels ? state.levels[n] : null);
        if (!state) { light = net.idle ? 0.15 : 0; colour = DARK; }
        const depth = toEye(L.b, centre)[2];
        // « Pieds des enceintes »: in the high room, its stand, as the TV has it: always there, silent or not
        if (FLOATING && z <= EAR && (state || net.idle)) {
          stand(things, floor, L, centre, half, size, info.stands, hides !== null && y > hides ? Math.max(depth + 0.031, seatDepth + 0.01) : depth + 0.031);
        }
        if (light <= 0) return;
        const faces = cubeFaces(L, centre, half);
        things.push({ depth: depth + 0.03, draw: () => cubeBack(faces, colour, light, info.cubes === "solid") });
        things.push({ depth: depth - 0.03, draw: () => cubeFront(L, faces, colour, light, info.cubes === "solid") });
        if (info.lines !== false && z > EAR && state) {
          stem(things, L, centre, half, GREY, 1, hides !== null && y > hides ? Math.max(depth + 0.031, seatDepth + 0.01) : depth + 0.031);
          floor.push(() => shadow(L, centre, size, GREY, 1));
        }
      });
      // The subwoofers, each as loud as the bass: those at the back see-through, their driver toward the room.
      // Silent, one is not seen, as a speaker is not; when nothing plays, the room shows it unlit.
      if (info.bass) for (const n of layout.subs) {
        const [x, y] = layout.places[n], centre = world(x, y, 0, half, true), rear = y < 0;
        const [light, colour] = heard(state && state.levels ? state.levels[n] : null);
        if (light <= 0 && !(net.idle && !state)) continue;
        const faces = cubeFaces(L, centre, half);
        // on the floor in every room, its wave around it, unless « Onde des caissons » hides it
        if (info.wave !== false) floor.push(() => waves(L, centre, half, colour, light, rear));
        things.push({ depth: toEye(L.b, centre)[2], draw: () => subwoofer(L, faces, centre, half, colour, light, rear, info.cubes !== "solid") });
      }
    }
    // The objects; with the heat map, only for their list.
    const listed = [];
    if (state) {
      for (const [index, x, y, z, light, stir] of state.objects) {
        if (light <= 0.004) continue;
        const centre = world(x, y, z, half), colour = tint(Math.round(z * 40) / 40), depth = toEye(L.b, centre)[2];
        // Moving: a step from where it was last seen still, or Kodi says it is on its way.
        const still = stillAt.get(index);
        if (!still || Math.hypot(x - still[0], y - still[1], z - still[2]) > 0.01 || (stir || 0) > 0.05) {
          if (still) movedAt.set(index, time);
          stillAt.set(index, [x, y, z]);
        }
        listed.push([index, x, y, z, light, colour, time - (movedAt.get(index) ?? -1e9) < MOVING_FOR]);
        if (look) continue;
        things.push({ depth, draw: () => sphere(L, centre, size, colour, light) });
        // Its line to the floor and its shadow there: for all, for those on their way, or none. In the high
        // room those at ear height are up in the air too: each has its own.
        const marks = info.marks || "all", strong = marks === "all" ? 1 : marks === "moving" ? stir || 0 : 0;
        if ((z > EAR || FLOATING) && strong > 0.01) {
          stem(things, L, centre, 0.34 * size, colour, strong, depth + 0.001);
          floor.push(() => shadow(L, centre, size, colour, strong));
        }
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
  function stem(things, L, centre, below, colour, strong, depth) {
    things.push({ depth, draw: () => {
      const top = project(L, [centre[0], centre[1], centre[2] - below]), foot = project(L, [centre[0], centre[1], 0]);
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
      const top = project(L, [centre[0], centre[1], centre[2] - below]), foot = project(L, [centre[0], centre[1], 0]);
      const dx = foot[0] - top[0], dy = foot[1] - top[1], long = Math.hypot(dx, dy);
      if (dy <= 1) return;
      const half = (end) => L.F * size * 0.8 * STAND_WIDTH / end[2] / 2, a = half(top), b = half(foot);
      const nx = dy / long, ny = -dx / long; // across it, to the right
      const mx = (top[0] + foot[0]) / 2, my = (top[1] + foot[1]) / 2, m = (a + b) / 2;
      const g = ctx.createLinearGradient(mx - nx * m, my - ny * m, mx + nx * m, my + ny * m);
      for (const [at, colour] of STAND_STOPS) g.addColorStop(at, colour);
      ctx.beginPath();
      ctx.moveTo(top[0] - nx * a, top[1] - ny * a); ctx.lineTo(top[0] + nx * a, top[1] + ny * a);
      ctx.lineTo(foot[0] + nx * b, foot[1] + ny * b); ctx.lineTo(foot[0] - nx * b, foot[1] - ny * b);
      ctx.closePath(); ctx.fillStyle = g; ctx.fill();
    } });
  }
  // A speaker's stand (« Pieds des enceintes »): dark, a thin bar, its shadow black; light, as the line below one up
  // high; none. From an add-on before the choice, true is "dark" and false "none".
  function stand(things, floor, L, centre, half, size, chosen, depth) {
    const style = chosen === false ? "none" : STANDS.includes(chosen) ? chosen : "dark";
    if (style === "none") return;
    const dark = style === "dark";
    if (dark) bar(things, L, centre, half, size, depth);
    else stem(things, L, centre, half, GREY, 1, depth);
    floor.push(() => shadow(L, centre, size, dark ? [0, 0, 0] : GREY, dark ? STAND_SHADOW / SHADOW_LIGHT : 1));
  }
  // The light below a line on the floor, as the TV's shadow.png: 0.8 of the ball across, as bright as
  // (1 - r) ^ 1.2 from its middle out.
  const SHADOW_STOPS = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1].map((r) => [r, Math.pow(1 - r, 1.2)]);
  function shadow(L, centre, size, colour, strong) {
    const r = size * 0.4, c = project(L, [centre[0], centre[1], 0]);
    const ex = project(L, [centre[0] + r, centre[1], 0]), ey = project(L, [centre[0], centre[1] + r, 0]);
    ctx.save();
    ctx.transform(ex[0] - c[0], ex[1] - c[1], ey[0] - c[0], ey[1] - c[1], c[0], c[1]);
    const g = ctx.createRadialGradient(0, 0, 0, 0, 0, 1), a = SHADOW_LIGHT * strong;
    for (const [at, part] of SHADOW_STOPS) g.addColorStop(at, rgba(colour, a * part));
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(0, 0, 1, 0, 2 * Math.PI); ctx.fill();
    ctx.restore();
  }
  function circle(L, centre, half, radius, y) { // on the face of the box towards the seat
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
  function subwoofer(L, faces, centre, half, colour, light, rear, glass) {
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
      if (light <= 0) return;
      for (const k of FAR) if (!faces[k].facing) strokeFace(ctx, faces[k].points, rgba(colour, 0.22 * light), 0.45 * L.lw);
      for (const k of NEAR) {
        if (!faces[k].facing) continue;
        fillFace(ctx, faces[k].points, rgba(colour.map((v) => v * GLASS_LIGHT[FACES[k][0]]), 0.10 * light));
        strokeFace(ctx, faces[k].points, rgba(colour, 0.9 * light), 0.5 * L.lw);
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
      ctx.beginPath();
      for (let k = 0; k <= 48; k++) {
        const a = (rear ? 0 : Math.PI) + (Math.PI * k) / 48;
        const p = project(L, [centre[0] + radius * Math.cos(a), centre[1] + radius * Math.sin(a), 0.002]);
        k ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]);
      }
      ctx.strokeStyle = rgba(colour, strong * light * 0.16); ctx.lineWidth = 2.6 * width * L.lw; ctx.stroke();
      ctx.strokeStyle = rgba(colour, strong * light); ctx.lineWidth = width * L.lw; ctx.stroke();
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
  // Their title: Kodi's word for speakers, in its language (web.speakers_fixed), then the 7.1.4.
  let metersText = "";
  function titleMeters() {
    const word = net.speakers ? net.speakers.words.meters || "" : "";
    $("meters-title").textContent = [word, metersText].filter(Boolean).join(" ") || " ";
  }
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
  // The meters' box is as wide as its bars need: never wider bars than when twelve fill it; with fewer
  // it gets narrower and stays against the room (the screen's edge over the room), with more they get
  // narrower. Their names get a little smaller, should they not fit under them (as on the TV).
  const NAME_FILL = 0.88; // of the room from one bar to the next: a little space is left between two names
  function fitMeters() {
    const box = $("meters"), section = box.parentNode, count = meterOf.length;
    const names = [...box.querySelectorAll(".meter .name")];
    box.style.width = ""; section.style.width = "";
    names.forEach((n) => { n.style.fontSize = ""; n.style.lineHeight = ""; });
    const wide = box.clientWidth;
    if (!count || !wide) return; // not shown: done again when it is
    const gap = parseFloat(getComputedStyle(box).columnGap) || 0, scale = meterScale.offsetWidth;
    const most = (wide - scale - 12 * gap) / 12; // a bar, when twelve fill the box
    if (count < 12) {
      const need = scale + count * (most + gap), less = wide - need;
      box.style.width = need.toFixed(2) + "px";
      // Over the room the box is a box of its own: narrower too. On the page it shares its column.
      if ($("app").classList.contains("full")) section.style.width = (section.offsetWidth - less).toFixed(2) + "px";
    }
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
  const barWatch = new ResizeObserver(() => notch());
  addEventListener("resize", notch); // the screen's pixels change with the zoom
  addEventListener("scroll", notch, { capture: true, passive: true }); // and the bars may then stand between two
  // Their box is fitted again when what holds it changes size (another screen, full screen or not).
  new ResizeObserver(() => { fitMeters(); notch(); }).observe($("side"));
  // The loudest of late: up at once with the sound, a second there, then down 15 dB a second.
  const PEAK_HOLD = 1, PEAK_FALL = 15;
  let peaks = [];
  let peaksAt = 0;
  function showPeaks(levels) {
    const wall = performance.now() / 1000, gone = clamp(wall - peaksAt, 0, 0.25);
    peaksAt = wall;
    for (let n = 0; n < meterOf.length; n++) {
      const level = levels && levels[meterOf[n]] != null ? levels[meterOf[n]] : -100, p = peaks[n];
      if (level >= p.db) { p.db = level; p.at = wall; }
      else if (wall - p.at > PEAK_HOLD) p.db = Math.max(level, p.db - PEAK_FALL * gone);
      const top = p.db > FOOT ? (clamp(1 - p.db / FOOT, 0, 1) * 100).toFixed(2) : null;
      const shade = top ? rgba(heard(p.db)[1], 0.28) : "";
      if (p.shown === top + shade) continue;
      p.shown = top + shade;
      meterShades[n].style.height = top ? top + "%" : "0";
      meterShades[n].style.background = shade;
      meterPeaks[n].style.display = top ? "block" : "none";
      if (top) meterPeaks[n].style.bottom = "calc(" + top + "% - 2px)";
    }
  }
  // Choices kept on this device, all on at first but the notches: for the meters the notches, the loudest of
  // late and, over the room, the channels' names; the room locked, which then turns only with the view
  // buttons; and the play bar under the room.
  const options = { notches: false, peaks: true, names: true, lock: true, play: true };
  for (const name in options) {
    try { const kept = localStorage.getItem("spatialvision." + name); if (kept !== null) options[name] = kept !== "0"; } catch (e) { /* as by default */ }
    document.querySelectorAll(".switch.option-" + name).forEach((s) => s.addEventListener("click", () => {
      options[name] = !options[name];
      try { localStorage.setItem("spatialvision." + name, options[name] ? "1" : "0"); } catch (e) { /* for now only */ }
      showOptions();
    }));
  }
  function showOptions() {
    for (const name in options) {
      document.documentElement.classList.toggle("no-" + name, !options[name]);
      document.querySelectorAll(".switch.option-" + name).forEach((s) => s.classList.toggle("on", options[name]));
    }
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
    $("heat-choices").hidden = c.render !== "heat";
    $("heat-off").hidden = c.render === "heat";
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
    $("heat-own").hidden = !heatOwn;
    $("heat-tv-hint").hidden = !!heatOwn;
    if (net.source && heatWant() !== net.want) listenAgain(); // web.py then works out what the new ones need
  }
  function chooseHeat(name, value) { // from now on this device's own choices
    heatOwn = Object.assign(heatChoice(), { [name]: value });
    try { localStorage.setItem("spatialvision.heat", JSON.stringify(heatOwn)); } catch (e) { /* for now only */ }
    showHeat();
  }
  document.querySelectorAll("[data-heat]").forEach((b) => b.addEventListener("click", () => chooseHeat(b.dataset.heat, b.dataset.value)));
  onSwitch($("heat-original"), () => chooseHeat("original", !heatChoice().original));
  function heatAsTv() { // this device's own choices are forgotten: the TV's again
    heatOwn = null;
    try { localStorage.removeItem("spatialvision.heat"); } catch (e) { /* for now only */ }
    showHeat();
  }
  holdToConfirm($("heat-tv"), heatAsTv);
  $("heat-show").addEventListener("click", () => chooseHeat("render", "heat"));
  // "Appliquer partout": the other way round, this device's choices become the TV's, and every page's.
  holdToConfirm($("heat-all"), () => {
    const c = heatChoice(), fixed = optionsFixed();
    if (!fixed) { noKodi(); return; }
    askOptions({ heatmap: c.render === "heat", heat_objects: HEATS.objects.indexOf(c.objects), heat_flat: HEATS.flat.indexOf(c.flat),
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
  // The room on the TV, or not, as with the remote: Kodi decides, and tells every page what it did.
  const tvSwitch = $("tv");
  let tvOn = null, tvAsked = null; // as Kodi last told (null: not yet), and what was just asked
  const tvButtons = [$("cast"), $("menu-cast")]; // the same, as a button at the top (in full screen: in the menu)
  function showTv(on) {
    if (on !== undefined) { tvOn = on; tvAsked = null; }
    showKodi(tvSwitch, tvOn, tvAsked);
    const known = net.connected && tvOn !== null, shown = known && (tvAsked !== null ? tvAsked : tvOn);
    const words = Lang.t(shown ? "cast_hide" : "cast_show");
    for (const b of tvButtons) {
      b.setAttribute("aria-pressed", String(shown));
      b.setAttribute("aria-disabled", String(!known));
      b.title = words;
      b.setAttribute("aria-label", words);
    }
  }
  function askTv() {
    if (!net.connected || tvOn === null) return;
    const want = !(tvAsked !== null ? tvAsked : tvOn);
    tvAsked = want;
    showTv();
    askKodi("tv", want, () => { if (tvAsked === want) { tvAsked = null; showTv(); } }); // back to what Kodi last told
  }
  onSwitch(tvSwitch, askTv);
  for (const b of tvButtons) b.addEventListener("click", () => {
    if (!net.connected || tvOn === null) return;
    askTv();
    say(Lang.t(tvAsked ? "cast_shown" : "cast_hidden"), 2);
  });
  Lang.onChange(() => showTv());
  showTv();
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
    showHeat();
    // The number of objects beside the logo is the one of the list, at the same moment: in the words of the
    // language chosen ({"en": [...], "fr": [...], "hu": [...]}; a list alone from an add-on before them).
    const counts = Array.isArray(info.counts) ? info.counts : info.counts ? info.counts[Lang.now()] || info.counts.en : null;
    const counted = counts && ballsSeen != null
      ? counts[Math.min(ballsSeen, 2)].replace("%d", String(ballsSeen)) : info.words;
    const logo = $("logo"), words = $("words"), said = net.idle ? "" : counted || "";
    let moved = false;
    if (info.logo && !net.idle) {
      // with the add-on's version: a browser keeps a logo a day, not that of another version
      const source = "logo/logo_" + info.logo + ".png?v=" + encodeURIComponent(net.version || "");
      if (logo.getAttribute("src") !== source) logo.src = source;
      moved = logo.hidden; logo.hidden = false;
    } else { moved = !logo.hidden; logo.hidden = true; }
    if (words.textContent !== said) { words.textContent = said; moved = true; }
    const title = net.idle ? "" : info.title || "";
    if ($("title").textContent !== title) { $("title").textContent = title; moved = true; }
    if (moved) centreWords();
  }

  // The words next to the logo stand on the line of its big word, "Dolby" or "DTS", as on the TV
  // (panel.LOGO_LINE): in every logo that line is 64 of its 108 rows down.
  // Over the room, the film's title and time, in their box on the same row, stand on that line too.
  const LOGO_LINE = 64 / 108;
  const measure = document.createElement("canvas").getContext("2d");
  function baselineOf(element) { // where the words of a line stand now, null if it is not shown
    const line = element.getBoundingClientRect(), style = getComputedStyle(element);
    if (!line.height || !element.textContent) return null;
    measure.font = style.fontWeight + " " + style.fontSize + " " + style.fontFamily;
    const m = measure.measureText("0O"), ascent = m.fontBoundingBoxAscent, descent = m.fontBoundingBoxDescent;
    const baseline = line.top + (line.height - ascent - descent) / 2 + ascent;
    return isFinite(baseline) ? baseline : null; // an old browser: as the layout has it
  }
  function centreWords() {
    const logo = $("logo"), words = $("words"), film = $("film"), full = $("app").classList.contains("full");
    words.style.transform = "";
    film.style.setProperty("--shift", "0px");
    if (logo.hidden || !logo.complete || !logo.naturalHeight) return;
    const box = logo.getBoundingClientRect();
    if (!box.height) return; // not shown: done again when it is (see the watch below)
    const line = box.top + box.height * LOGO_LINE, said = baselineOf(words);
    if (said != null) words.style.transform = "translateY(" + (line - said).toFixed(1) + "px)";
    const badge = $("badge").getBoundingClientRect(), there = film.getBoundingClientRect(), title = baselineOf($("title"));
    if (full && title != null && there.height && Math.abs(there.top - badge.top) < 2) {
      film.style.setProperty("--shift", (line - title).toFixed(1) + "px");
    }
  }
  $("logo").addEventListener("load", centreWords);
  if (document.fonts) document.fonts.ready.then(centreWords);
  // Again whenever the top boxes come, go or change size: shown again over the room, another
  // title, another screen.
  new ResizeObserver(() => centreWords()).observe($("badge"));
  new ResizeObserver(() => centreWords()).observe($("film"));
  function where(x, y, z) {
    const high = T(z > 0.75 ? "at_ceiling" : z < 0.2 ? "at_ear" : "at_mid");
    const ahead = y > 0.4 ? T("at_front") : y < -0.4 ? T("at_rear") : "";
    const side = x < -0.4 ? T("at_left") : x > 0.4 ? T("at_right") : "";
    return ([ahead, side].filter(Boolean).join(" ") || T("at_middle")) + " · " + high;
  }
  const clockText = (t) => {
    t = Math.max(0, Math.floor(t));
    const s = t % 60, m = Math.floor(t / 60) % 60, h = Math.floor(t / 3600);
    return h + ":" + String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
  };
  let listedAt = 0;
  // When each object last moved: one that has for MOVING_FOR ms is listed with the dynamic ones, so that
  // none goes from one group to the other at each pause.
  const movedAt = new Map(), stillAt = new Map(), MOVING_FOR = 2500;
  let meterShown = []; // what each meter shows, so that only what changes is given again
  // The static objects keep the room of the most of them listed in the last ROOM_FOR ms, the empty lines
  // left empty: the dynamic ones' title stays where it is when one static object more or less is heard.
  // It moves down at once when more are, up only once that room has not been needed for that long.
  const ROOM_FOR = 30000;
  let staticRoom = [], roomEra = null; // [when, how many static, how many dynamic] at each writing of the list
  // The list of objects: open or closed, the first eight or all of them, kept on this device.
  const listShown = { open: true, all: false };
  try {
    listShown.open = localStorage.getItem("spatialvision.list-open") !== "0";
    listShown.all = localStorage.getItem("spatialvision.list-all") === "1";
  } catch (e) { /* as by default */ }
  function showList() {
    const section = document.querySelector('section[data-part="list"]');
    section.classList.toggle("closed", !listShown.open);
    $("fold").setAttribute("aria-expanded", String(listShown.open));
    $("all").setAttribute("aria-pressed", String(listShown.all));
    listedAt = 0; // written again at once
  }
  for (const [button, name] of [["fold", "open"], ["all", "all"]]) {
    $(button).addEventListener("click", () => {
      listShown[name] = !listShown[name];
      try { localStorage.setItem("spatialvision.list-" + name, listShown[name] ? "1" : "0"); } catch (e) { /* for now only */ }
      showList();
    });
  }
  showList();
  // A ball's picture, as it is drawn in the room, for the list: one per colour.
  const ballPictures = new Map();
  function ballPicture(colour) {
    const key = colour.join();
    let url = ballPictures.get(key);
    if (!url) {
      url = 'url("' + ball(colour).toDataURL() + '")';
      if (ballPictures.size > 60) ballPictures.delete(ballPictures.keys().next().value);
      ballPictures.set(key, url);
    }
    return url;
  }
  // Only what changed: the browser would lay the page out again at every frame.
  const setText = (element, text, kind) => {
    if (element.textContent !== text) element.textContent = text;
    if (kind !== undefined && element.className !== kind) element.className = kind;
  };
  function showState(now, state, listed, time) {
    showPlay();
    setText($("waiting"), !net.connected ? T("connecting") : net.idle ? T("idle") : !state ? T("preparing") : "");
    setText($("clock"), !net.idle && now != null ? clockText(now) : "");
    const sync = $("sync");
    if (!state) setText(sync, "", "");
    else if (net.clock && net.clock.held) setText(sync, T("paused"), "");
    else setText(sync, state.late ? T("late") : T("in_sync"), state.late ? "late" : "good");
    // The meters go with every frame, as the room does.
    for (let n = 0; n < meterOf.length; n++) {
      const db = state && state.levels ? state.levels[meterOf[n]] ?? null : null;
      const height = (db == null ? 0 : clamp(1 - db / FOOT, 0, 1)).toFixed(3), colour = rgba(heard(db)[1], 1);
      if (meterShown[n] === height + colour) continue;
      meterShown[n] = height + colour;
      meterFills[n].style.transform = "scaleY(" + height + ")";
      meterFills[n].style.background = colour;
    }
    if (options.peaks) showPeaks(state && state.levels);
    if (time - listedAt > 250) {
      listedAt = time;
      const list = $("objects");
      setText($("count"), listed.length ? String(listed.length) : "");
      const seen = state ? listed.length : null;
      if (seen !== ballsSeen) { ballsSeen = seen; showInfo(); }
      // How many of each: after the name of each group, or beside the list's title while it is closed.
      const dynamic = listed.filter((o) => o[6]).length;
      setText($("tally"), listed.length && !listShown.open ? TN("n_static", listed.length - dynamic) + " · " + TN("n_moving", dynamic) : "");
      if (!listShown.open) return; // closed: nothing to write
      list.innerHTML = "";
      // One list: the static objects, then the dynamic ones (the other way round in full screen), each after
      // a line with its name; the loudest first in each. The static ones in the room they keep (staticRoom).
      if (net.idle || net.era !== roomEra) { staticRoom = []; roomEra = net.era; }
      const loudest = (a, b) => b[4] - a[4], limit = listShown.all ? Infinity : 8;
      const still = listed.filter((o) => !o[6]).sort(loudest), moving = listed.filter((o) => o[6]).sort(loudest);
      staticRoom = staticRoom.filter(([when]) => time - when < ROOM_FOR);
      staticRoom.push([time, still.length, moving.length]);
      // With the first eight only, three lines at least stay for the dynamic ones, when there were some.
      const most = (k) => Math.max(...staticRoom.map((seen) => seen[k]));
      const room = Math.min(most(1), limit - Math.min(3, most(2)));
      const group = (name, objects, lines) => {
        const split = document.createElement("li"), words = document.createElement("span"), many = document.createElement("b");
        split.className = "split";
        words.textContent = name;
        many.textContent = String(objects.length); // all of them, also when only the first ones are listed
        split.append(words, many);
        if (lines < objects.length) { // the others are hidden: said on the title, where nothing moves for it
          const shown = document.createElement("em");
          shown.textContent = TN("n_shown", lines);
          split.appendChild(shown);
        }
        list.appendChild(split);
        for (let n = 0; n < lines; n++) {
          const li = document.createElement("li"), dot = document.createElement("i"), words = document.createElement("span");
          if (n < objects.length) {
            const [index, x, y, z, light, colour] = objects[n];
            // As its ball in the room, never so faint that it is not seen in the list.
            dot.style.setProperty("--ball", ballPicture(colour));
            dot.style.opacity = clamp(light, 0.35, 1).toFixed(2);
            words.textContent = T("object_n", index + 1) + " · " + where(x, y, z);
          } else if (n === 0) { // none of them heard now: said so on the first line kept for them
            li.className = "none";
            words.textContent = T("no_static");
          } else { // kept for a static object: as high as one, empty
            li.className = "kept";
            words.textContent = "\u00a0";
          }
          li.append(dot, words);
          list.appendChild(li);
        }
      };
      if (listed.length) {
        // Eight objects, the lines kept empty not counted; counted in full screen, where the list is over the room.
        const full = $("app").classList.contains("full"), taken = full ? room : Math.min(still.length, room);
        const groups = [[T("static_objects"), still, room], [T("moving_objects"), moving, Math.min(moving.length, limit - taken)]];
        // In full screen the list stands on its bar at the bottom: the dynamic ones above, the static ones
        // under them, next to the bar, their title kept steady by their room.
        if (full) groups.reverse();
        for (const [name, objects, lines] of groups) group(name, objects, lines);
      } else {
        const none = element("li", "none", state ? T("no_objects") : "–");
        list.textContent = ""; list.appendChild(none);
      }
    }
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
    document.querySelectorAll("#views .pill[data-view]").forEach((b) => b.classList.toggle("on", b.dataset.view === cam.view));
  }
  document.querySelectorAll("#views .pill[data-view]").forEach((b) => b.addEventListener("click", () => choose(b.dataset.view)));
  // The padlock after them: locked, the room turns with them only.
  const padlock = $("lock");
  function showLock() {
    padlock.classList.toggle("locked", options.lock);
    padlock.setAttribute("aria-pressed", String(options.lock));
    padlock.title = T(options.lock ? "room_locked" : "room_unlocked");
  }
  padlock.addEventListener("click", () => {
    options.lock = !options.lock;
    try { localStorage.setItem("spatialvision.lock", options.lock ? "1" : "0"); } catch (e) { /* for now only */ }
    showOptions(); showLock();
  });
  showLock();

  const pointers = new Map();
  let gesture = null, lastTap = 0, menuClosedAt = 0; // a tap that closes the settings does not open them again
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
        else { // in full screen: the play bar first, if it is not there (playWake), then the settings
          lastTap = now;
          if (isFull() && now - menuClosedAt > 400) setTimeout(() => { if (lastTap === now && !playWake(true, true)) openMenu(); }, 330);
        }
      }
      gesture = null;
    } else if (gesture) { // one finger left after two: nothing more till it is lifted
      Object.assign(gesture, { spread: 0, many: true });
    }
  };
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);

  // ---- The play bar: the video paused, played on or moved through from here, as with the remote (web.py
  // /player). Its time is the film's, as the room's; Kodi tells how long the video is and whether it is paused
  // (net.info). What was asked is shown at once, until Kodi's time and pause show it too. In full screen it
  // floats over the room and comes only when wanted: as the mouse moves, at a touch of the room (a second
  // one then opens the settings), at a key; it goes after a while, unless the mouse is on it or a hand moves
  // its knob. Taken away in « Interface » (options.play).
  const playBar = $("play"), playTrack = $("play-track"), playMain = $("play-pause");
  const PLAY_STEP = 10; // seconds, back or forward
  const PLAY_SLEEP = 3000, PLAY_SLEEP_TOUCH = 4000; // ms it stays in full screen once nothing is done
  const PLAY_TOLD = 2500, PLAY_SOUGHT = 6000; // ms what was asked is shown at most, Kodi not having told it
  const playing = { aim: null, aimAt: 0, pause: null, pauseAt: 0, drag: null, awake: false, timer: 0, over: false, wokenAt: 0 };
  const playLength = () => (net.info && net.info.length > 0 ? net.info.length : 0);
  function playAt() {
    if (playing.drag != null) return playing.drag;
    const now = filmNow();
    if (playing.aim != null) {
      if ((now == null || Math.abs(now - playing.aim) > 2.5) && performance.now() - playing.aimAt < PLAY_SOUGHT) return playing.aim;
      playing.aim = null; // Kodi's time is there
    }
    return now;
  }
  function playHeld() {
    const told = !!(net.info && net.info.paused);
    if (playing.pause != null) {
      if (playing.pause !== told && performance.now() - playing.pauseAt < PLAY_TOLD) return playing.pause;
      playing.pause = null;
    }
    return told;
  }
  const playClock = (t, length) => {
    t = Math.max(0, Math.floor(t));
    const s = String(t % 60).padStart(2, "0"), m = Math.floor(t / 60);
    return Math.max(length, t) >= 3600 ? Math.floor(m / 60) + ":" + String(m % 60).padStart(2, "0") + ":" + s : m + ":" + s;
  };
  function showPlay() {
    const on = net.connected && !net.idle && !!net.clock;
    if (playBar.hidden === on) playBar.hidden = !on;
    if (!on) { if (playing.awake) playSleep(); return; }
    const length = playLength(), at = playAt(), held = playHeld();
    setText($("play-at"), at == null ? "" : playClock(at, length));
    setText($("play-length"), length ? playClock(length, length) : "");
    playBar.classList.toggle("endless", !length);
    const part = (length && at != null ? clamp(at / length, 0, 1) : 0).toFixed(4);
    if (playTrack.dataset.at !== part) {
      playTrack.dataset.at = part;
      playTrack.style.setProperty("--at", part);
      playTrack.setAttribute("aria-valuemax", String(Math.round(length)));
      playTrack.setAttribute("aria-valuenow", String(Math.round(at || 0)));
      playTrack.setAttribute("aria-valuetext", at == null ? "" : playClock(at, length));
    }
    playMain.classList.toggle("held", held);
    const label = T(held ? "play" : "pause"); // in the language shown now
    if (playMain.getAttribute("aria-label") !== label) { playMain.setAttribute("aria-label", label); playMain.title = label; }
  }
  function playSend(wish) {
    fetch("player", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(wish) }).catch(() => {});
  }
  function playSeek(t) {
    const length = playLength();
    t = clamp(t, 0, length > 1 ? length - 1 : Infinity);
    playing.aim = t; playing.aimAt = performance.now();
    playSend({ seek: Math.round(t * 10) / 10 });
    showPlay();
  }
  const playStep = (way) => { const t = playAt(); if (t != null) playSeek(t + way * PLAY_STEP); };
  $("play-back").addEventListener("click", () => playStep(-1));
  $("play-fwd").addEventListener("click", () => playStep(1));
  playMain.addEventListener("click", () => {
    const pause = !playHeld();
    playing.pause = pause; playing.pauseAt = performance.now();
    playSend({ pause });
    showPlay();
  });
  const trackTime = (e) => {
    const box = playTrack.getBoundingClientRect();
    return clamp((e.clientX - box.left) / Math.max(1, box.width), 0, 1) * playLength();
  };
  playTrack.addEventListener("pointerdown", (e) => {
    if (!playLength() || e.button > 0) return;
    e.preventDefault();
    playTrack.setPointerCapture(e.pointerId);
    playing.drag = trackTime(e);
    showPlay();
  });
  playTrack.addEventListener("pointermove", (e) => {
    if (playing.drag == null || !playTrack.hasPointerCapture(e.pointerId)) return;
    playing.drag = trackTime(e);
    showPlay();
  });
  const dropKnob = (e, go) => {
    if (playing.drag == null) return;
    const t = trackTime(e);
    playing.drag = null;
    if (go) playSeek(t); else showPlay();
    playWake(e.pointerType !== "mouse");
  };
  playTrack.addEventListener("pointerup", (e) => dropKnob(e, true));
  playTrack.addEventListener("pointercancel", (e) => dropKnob(e, false));
  playTrack.addEventListener("keydown", (e) => {
    const way = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 6, PageDown: -6 }[e.key];
    if (!way || !playLength()) return;
    e.preventDefault();
    playStep(way);
  });
  // Coming and going, in full screen only. `touch`: it stays a little longer, a finger being slower than a
  // mouse; `first`: only if it is not there (a touch of the room), else nothing. Whether it came.
  function playWake(touch, first) {
    if (!isFull() || playBar.hidden || !options.play || !$("menu").hidden) return false;
    if (first && playing.awake) return false;
    playing.awake = true; playing.wokenAt = performance.now();
    playBar.classList.add("awake");
    clearTimeout(playing.timer);
    playing.timer = setTimeout(playSleepSoon, touch ? PLAY_SLEEP_TOUCH : PLAY_SLEEP);
    return true;
  }
  function playSleepSoon() {
    let keyed = false;
    try { keyed = !!playBar.querySelector(":focus-visible"); } catch (e) { /* an older browser: by time only */ }
    if (playing.over || playing.drag != null || keyed) { playing.timer = setTimeout(playSleepSoon, 1000); return; }
    playSleep();
  }
  function playSleep() {
    clearTimeout(playing.timer);
    playing.awake = false;
    playBar.classList.remove("awake");
  }
  document.addEventListener("pointermove", (e) => { // a mouse that moves; not more often than needed
    if (e.pointerType === "mouse" && isFull() && performance.now() - playing.wokenAt > 200) playWake(false);
  });
  playBar.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") playing.over = true; });
  playBar.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") playing.over = false; });
  playBar.addEventListener("pointerdown", (e) => playWake(e.pointerType !== "mouse"));
  document.addEventListener("keydown", (e) => { if (e.key !== "Escape" && isFull()) playWake(false); });
  canvas.addEventListener("wheel", (e) => {
    if (options.lock) return;
    e.preventDefault();
    steer();
    const step = e.deltaY * (e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1); // in lines or pages too
    aim.zoom = clamp(aim.zoom * Math.exp(-step * 0.0009), ...ZOOMS);
  }, { passive: false });

  // ---- full screen, and what stays on it
  const app = $("app");
  let chosen = {};
  try { chosen = JSON.parse(localStorage.getItem("spatialvision.parts") || "{}"); } catch (e) { chosen = {}; }
  if ("badge" in chosen) { // as chosen before the box was two choices
    if (!("format" in chosen)) chosen.format = chosen.badge;
    if (!("channels" in chosen)) chosen.channels = chosen.badge;
    delete chosen.badge;
  }
  const isFull = () => app.classList.contains("full");
  const realFull = () => document.fullscreenElement || document.webkitFullscreenElement;
  const standalone = () => matchMedia("(display-mode: fullscreen), (display-mode: standalone)").matches || navigator.standalone;
  function showParts() {
    const shown = Object.assign({}, chosen, { badge: chosen.format || chosen.channels });
    document.querySelectorAll(".part").forEach((p) => p.classList.toggle("shown", !!shown[p.dataset.part]));
    app.classList.toggle("no-format", !chosen.format);
    app.classList.toggle("no-channels", !chosen.channels);
    app.classList.toggle("with-views", !!chosen.views); // the meters then stand above the view buttons
    centreWords();
    fitMeters(); // their box is one of its own over the room
    notch(); // the meters may stand elsewhere now
    placeMode();
  }
  // Over the room the choice of what it shows stands on the meters' box, whatever its size; without it, on
  // the view buttons, or at the bottom.
  function placeMode() {
    if (!isFull()) return;
    const under = [document.querySelector('#side section[data-part="meters"]'), $("views")].find((e) => e.offsetHeight);
    const at = under ? Math.round(innerHeight - under.getBoundingClientRect().top + 10) + "px" : "";
    document.querySelector('#side section[data-part="mode"]').style.setProperty("--mode-foot", at);
  }
  new ResizeObserver(placeMode).observe(document.querySelector('#side section[data-part="meters"]'));
  addEventListener("resize", placeMode);
  (function makeChoices() {
    for (const name of PARTS) {
      const row = document.createElement("div"), words = element("span", "", T("part_" + name));
      row.className = "switch" + (chosen[name] ? " on" : "");
      words.dataset.i18n = "part_" + name; // in the language chosen, again when it changes (Lang.apply)
      row.append(words, element("i"));
      row.addEventListener("click", () => {
        chosen[name] = !chosen[name];
        row.classList.toggle("on", chosen[name]);
        try { localStorage.setItem("spatialvision.parts", JSON.stringify(chosen)); } catch (e) { /* kept for now only */ }
        showParts();
      });
      $("choices").appendChild(row);
    }
  })();
  // Two in black, each kept on this device, both at first (index.html has them so before anything is drawn):
  // the room's background with the bars of the meters, and the box of the meters. The rest of the page stays
  // as it is.
  const blacks = { room: true, meters: true };
  for (const name in blacks) {
    blacks[name] = document.documentElement.classList.contains("black-" + name);
    document.querySelectorAll(".switch.black-" + name).forEach((s) => s.addEventListener("click", () => {
      blacks[name] = !blacks[name];
      try { localStorage.setItem("spatialvision.black-" + name, blacks[name] ? "1" : "0"); } catch (e) { /* for now only */ }
      showBlacks();
    }));
  }
  function showBlacks() {
    for (const name in blacks) {
      document.documentElement.classList.toggle("black-" + name, blacks[name]);
      document.querySelectorAll(".switch.black-" + name).forEach((s) => s.classList.toggle("on", blacks[name]));
    }
  }
  showBlacks();
  // How big the meters stand over the room, kept on this device: 50 to 200 %.
  const size = $("meters-size");
  function showSize(percent) {
    percent = clamp(Math.round(Number(percent) / 10) * 10 || 100, 50, 200);
    size.value = percent;
    $("meters-size-value").textContent = Lang.percent(percent);
    document.documentElement.style.setProperty("--meters-size", String(percent / 100));
    notch(); // bigger or smaller: on other pixels of the screen
    placeMode();
    return percent;
  }
  try { showSize(localStorage.getItem("spatialvision.meters-size") || 100); } catch (e) { showSize(100); }
  size.addEventListener("input", () => {
    const percent = showSize(size.value);
    try { localStorage.setItem("spatialvision.meters-size", String(percent)); } catch (e) { /* for now only */ }
  });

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
  function say(words, seconds) {
    const t = $("toast");
    t.textContent = words; t.hidden = false;
    clearTimeout(say.timer);
    say.timer = setTimeout(() => { t.hidden = true; }, seconds * 1000);
  }
  function enterFull() {
    const page = document.documentElement;
    const ask = page.requestFullscreen ? () => page.requestFullscreen({ navigationUI: "hide" })
      : page.webkitRequestFullscreen ? () => page.webkitRequestFullscreen() : null;
    if (ask && !standalone()) {
      try { const asked = ask(); if (asked && asked.catch) asked.catch(() => {}); } catch (e) { /* as far as it goes */ }
    }
    app.classList.add("full");
    playSleep(); // over the room it comes only when wanted
    showParts(); resize();
    if (!realFull() && !standalone() && /iPhone|iPod/.test(navigator.userAgent)) {
      say(T("safari_bar"), 7);
    } else say(T(matchMedia("(pointer: coarse)").matches ? "tap_settings" : "click_settings"), 3);
  }
  function leaveFull() {
    $("menu").hidden = true;
    app.classList.remove("full");
    playSleep(); // under the room, always there
    if (realFull()) (document.exitFullscreen || document.webkitExitFullscreen).call(document);
    resize();
  }
  // The settings' tabs: "Scène" when the page has just been opened, then the one last seen, until the page
  // is closed (kept in memory only, never on the device).
  let tabShown = "scene";
  function showTab(name, take) {
    tabShown = name;
    document.querySelectorAll("#tabs [data-tab]").forEach((b) => {
      const on = b.dataset.tab === name;
      b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1;
      if (on && take) b.focus({ preventScroll: true });
    });
    document.querySelectorAll("#pages > .page").forEach((p) => { p.hidden = p.dataset.tab !== name; });
    $("pages").scrollTop = 0;
  }
  const tabNames = [...document.querySelectorAll("#tabs [data-tab]")].map((b) => b.dataset.tab);
  document.querySelectorAll("#tabs [data-tab]").forEach((b) => {
    b.addEventListener("click", () => showTab(b.dataset.tab));
    b.addEventListener("keydown", (e) => {
      const way = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (way) { e.preventDefault(); showTab(tabNames[(tabNames.indexOf(tabShown) + way + tabNames.length) % tabNames.length], true); }
    });
  });
  showTab(tabShown);
  function openMenu(tab) {
    if (tab) showTab(tab);
    $("menu").hidden = false; $("toast").hidden = true;
    playSleep(); // the play bar goes, the settings in its place
    if (!isFull()) app.scrollTo({ top: 0 }); // on a phone, the room above the settings: what they change is seen
  }
  const closeMenu = () => { $("menu").hidden = true; menuClosedAt = performance.now(); };
  $("full").addEventListener("click", enterFull);
  $("settings").addEventListener("click", () => { if ($("menu").hidden) openMenu(); else closeMenu(); });
 $("close").addEventListener("click", closeMenu);
  // A click anywhere else closes the settings; over the room a tap opens them again (see release).
  document.addEventListener("pointerdown", (e) => {
    if ($("menu").hidden || $("menu").contains(e.target) || e.target.closest("#settings")) return;
    // The room may be turned, and another view chosen, with the settings open: what they change is looked at.
    if (!isFull() && e.target.closest("#stage, .modes")) return;
    closeMenu();
  });
  $("leave").addEventListener("click", leaveFull);
  const changed = () => { if (!realFull() && isFull() && !standalone()) leaveFull(); };
  document.addEventListener("fullscreenchange", changed);
  document.addEventListener("webkitfullscreenchange", changed);
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || layoutShown()) return; // the speaker layout window has its own keys
    if (!$("menu").hidden) closeMenu(); else if (isFull()) leaveFull();
  });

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
    const L = lens(basis(VIEWS.tv[0], VIEWS.tv[1]), w, h, 1);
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
      for (const name of namesOf(c)) {
        const [x, y, z] = t.places[name], is = t.kinds[name];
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
          stem(things, L, centre, half, GREY, 1, below);
          floor.push(() => shadow(L, centre, size, GREY, 1));
        } else if (FLOATING && z <= EAR) stand(things, floor, L, centre, half, size, lookNow.stands, below);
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
    const known = !!(net.connected && net.speakers);
    for (const b of [$("speakers"), $("menu-speakers")]) b.setAttribute("aria-disabled", String(!known));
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
    closeMenu();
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
  for (const b of [$("speakers"), $("menu-speakers")]) b.addEventListener("click", () => openLayout(b));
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
  function showChanged() { takeLook(); showHeat(); refreshOptions(); }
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
      if (pictures) { said.appendChild(element("b", "", word(words[k]))); said.appendChild(element("small", "", line1(word(unders[k])))); }
      else said.textContent = word(words[k]);
      b.appendChild(said);
      b.addEventListener("click", () => { if (option(key) !== value) askOption(key, value); });
      box.appendChild(b);
      return b;
    });
    row.appendChild(box);
    if (!pictures && unders) row.appendChild(under);
    return { row, fresh() {
      const at = values.indexOf(option(key));
      buttons.forEach((b, k) => { b.classList.toggle("on", k === at); b.setAttribute("aria-pressed", String(k === at)); });
      if (!pictures && unders) under.textContent = line1(word(unders[at]));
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
  // A slider shows what it does while it is moved, and is sent once let go.
  function slideRow({ name, option: key, least, most, step, lowest, text, under, fine }) {
    const row = element("div", "slide"), input = element("input"), out = element("output");
    const title = line1(word(name)).replace(/\s*\(ms\)$/, "");
    input.type = "range"; input.min = least; input.max = most; input.step = step; input.setAttribute("aria-label", title);
    const value = () => Math.max(lowest === undefined ? least : lowest, Number(input.value));
    row.appendChild(element("span", "name", title)); row.appendChild(out);
    input.addEventListener("input", () => tryOption(key, value()));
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
      out.textContent = text(now);
      extra.forEach((f) => f());
    } };
  }
  // One's own colours, or those made: a bar of them all, one round button each, and the sixteen for the one chosen.
  function colourRow({ name, option: key, made, least, first, ends, between, box }) {
    const row = box || optionRow("colours", word(name)), plain = !made; // the heat map's: chosen by its palette, always one's own
    const seg = element("div", "seg"), bar = element("i", "bar"), feet = element("div", "feet"), own = element("div", "own-colours");
    const slots = element("div", "slots"), grid = element("div", "grid"), said = element("p", "under");
    let at = 0, key1 = "";
    const read = () => { // none chosen yet: those to begin with
      const [custom, chosen] = coloursOf(option(key));
      return chosen.length >= least ? [custom, chosen] : [plain, first.slice()];
    };
    const put = (custom, chosen) => askOption(key, (plain ? "" : (custom ? "custom" : "default") + ";") + chosen.join());
    const buttons = plain ? [] : [[false, 32322], [true, 32018]].map(([custom, words]) => {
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
  function buttonRow(name, act) {
    const row = element("button", "wide", word(name));
    row.type = "button";
    row.addEventListener("click", () => act(row));
    return { row, fresh() {} };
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
    sketch('<path class="walls" d="M5 4h46v32H5z"/><path class="walls" d="M17 8h22v10H17z"/>' + speakersAt([[6, 22], [44, 22], [17, 5], [33, 5]]) + listener(28, 24)), // front view: seen straight on, the picture surface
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
        choiceRow({ name: 32413, option: "room_frame", values: [0, 1, 2, 3], words: [32414, 32415, 32416, 32454], unders: [32419, 32420, 32421, 32455], pictures: FRAME_PICTURES }),
        shownWhen("speaker_stands", choiceRow({ name: 32441, option: "speaker_stands", values: [0, 1, 2], words: [32446, 32447, 32049], unders: [32442, 32445, 32443] })),
        choiceRow({ name: 32213, option: "seat", values: [0, 1, 2, 3], words: [32243, 32244, 32245, 32246], unders: [32247, 32248, 32249, 32250] }),
        slideRow({ name: 32027, option: "seat_opacity", least: 0, lowest: 1, most: 100, step: 5, text: percent }), // never 0: "Aucun" hides it
        switchRow({ name: 32019, option: "screen", unders: [32399, 32398] }),
        slideRow({ name: 32020, option: "screen_opacity", least: 0, lowest: 1, most: 100, step: 5, text: percent }),
      ]],
      [32361, [
        colourRow({ name: 32321, option: "ball_colours", made: (fixed) => fixed.balls, least: 1, first: [9, 1],
          ends: [32327, 32328], between: [32327, 32328, 32329, 32330] }),
        choiceRow({ name: 32212, option: "object_marks", values: [2, 1, 0], words: [32051, 32376, 32049], unders: [32333, 32332, 32331] }),
      ]],
      [32362, [
        colourRow({ name: 32367, option: "speaker_colours", made: (fixed) => fixed.loudness.slice(1).map((s) => s[2]), least: 2, first: [5, 3, 0],
          ends: [32334, 32335], between: [32311, 32312, 32313] }),
        switchRow({ name: 32032, option: "only_objects", unders: [32372, 32373] }),
        buttonRow(32085, openLayout),
      ]],
    ],
    window: () => [
      [32030, [
        cornerRow(),
        slideRow({ name: 32007, option: "size", least: 60, most: 200, step: 10, text: percent, under: 32389 }),
        slideRow({ name: 32023, option: "opacity", least: 0, most: 100, step: 5, text: percent, under: 32390 }),
        slideRow({ name: 32410, option: "room_opacity", least: 0, most: 100, step: 5, text: percent, under: 32412 }),
        choiceRow({ name: 32383, option: "rounded", values: [true, false], words: [32384, 32385] }),
      ]],
      [32088, [
        switchRow({ name: 32047, option: "count", under: 32394 }),
        switchRow({ name: 32046, option: "logo", under: 32393 }),
        switchRow({ name: 32048, option: "channels", under: 32440 }),
      ]],
    ],
    audio: () => [
      [32082, [
        slideRow({ name: 32008, option: "offset_ms", least: -500, most: 500, step: 5, under: 32108, fine: true,
          text: (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v) + " ms" }),
      ]],
      [32009, [
        switchRow({ name: 32011, option: "streamed", under: 32111 }),
        switchRow({ name: 32010, option: "prefer_truehd", under: 32110 }),
      ]],
    ],
  };
  // Those that only count with another setting as it is: the seat's opacity without a seat, the surface's hidden,
  // the stands but in the high room (« Sur pieds »).
  const OPTION_WHEN = { seat_opacity: () => option("seat") !== 3, screen_opacity: () => option("screen") !== false,
    speaker_stands: () => option("room") === 2 };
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
      const sliders = document.querySelectorAll('[data-cards="scene"] .slide');
      if (sliders.length) { sliders[0].dataset.when = "seat_opacity"; sliders[1].dataset.when = "screen_opacity"; }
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
    showInfo(); // the number of objects beside the logo
    showLock();
    showSize(size.value);
    listedAt = 0; // the list, at once
    if (layoutShown()) { layoutWin.keys = ""; renderLayout(); } // its rows made again, in Kodi's words
  });

  // ---- off we go
  refreshOptions();
  markView();
  showInfo();
  keepTime(6).then(() => setInterval(() => keepTime(2), 10000));
  listen();
  requestAnimationFrame(draw);
})();
