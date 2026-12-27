/* Spatial Vision: the heat maps of the TV (heat.py, fog.py), worked out the same way in the page.
 *
 * Each page works out its own, from what the add-on tells of each moment (web.py): the box paints
 * nothing for it. What is heard, and from where, is worked out here as the TV does it, number for
 * number; app.js then draws it in the room, seen from any side. tests/heatport.mjs checks it against
 * the TV's own pictures.
 *
 * As the TV, it shows the sound as the listener's speakers play it (roomOf: the room web.py tells), or
 * the original mix in today's 7.1.4 (TODAY).
 */
"use strict";
(function (root) {
  const SILENT_DB = -70, MAX_OBJECTS = 24;
  /** The speakers a heat map knows: where each stands as shown ([x, y, z], the subwoofers among them),
   * which are heard on the floor, the pairs side by side whose phantom image is heard from in between
   * ([a, b, the one that stands there, or -1]), on the floor and all of them, and who plays the bass
   * ([speaker, part of the power]). `listener`: whether it is the listener's room. */
  function room(at, floor, sides, allPairs, lows, listener = false) {
    return { at, floor, sides, allPairs, lows, listener, heard: at.map(([x, y], n) => (floor[n] ? [x, y] : null)) };
  }
  // The channels of the original mix (scene.Mix), as the TV's heat maps have them: where the film has them, those up
  // high in the corners of the ceiling.
  const TODAY = room([[-1, -1, 0], [-1, 0, 0], [-1, 1, 0], [1, -1, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
    [-1, -1, 1], [-1, 1, 1], [1, -1, 1], [1, 1, 1], [0.5, 1, 0]],
  [true, true, true, true, true, true, true, false, false, false, false, true],
  [[2, 5, 6], [2, 6, -1], [6, 5, -1], [2, 1, -1], [5, 4, -1], [1, 0, -1], [4, 3, -1], [0, 3, -1]], // heat.NEIGHBOURS
  [[6, 5, -1], [5, 4, -1], [4, 3, -1], [3, 0, -1], [0, 1, -1], [1, 2, -1], [2, 6, -1], [2, 5, 6],
    [8, 7, -1], [10, 9, -1], [8, 10, -1], [7, 9, -1]], [[11, 1]]);
  // The same in headphones, the bass all around the head (heatstage.DomeHeat).
  const AROUND = room([...TODAY.at.slice(0, 11), [0, 0, 0]], TODAY.floor, TODAY.sides, TODAY.allPairs, TODAY.lows);
  /** The listener's room, as web.py tells it (heat_room_told). */
  const roomOf = (told) => room(told.places, told.floor, told.pairs, told.all_pairs, told.lows, true);
  // heat.COLOURS: (dB, opacity, colour); below the first one there is none.
  const COLOURS = {
    green: [[-50, 0, [20, 92, 50]], [-40, 0.23, [24, 112, 60]], [-30, 0.47, [86, 206, 92]],
      [-22, 0.72, [255, 214, 60]], [-14, 0.84, [255, 138, 30]], [-7, 0.9, [255, 42, 40]]],
    weather: [[-52, 0, [22, 44, 150]], [-44, 0.40, [30, 72, 205]], [-34, 0.58, [32, 190, 232]],
      [-25, 0.70, [70, 220, 92]], [-15, 0.81, [255, 226, 52]], [-6, 0.9, [255, 50, 40]]],
    neon: [[-52, 0, [40, 205, 235]], [-44, 0.50, [40, 205, 235]], [-34, 0.62, [80, 88, 225]],
      [-25, 0.72, [200, 92, 190]], [-15, 0.82, [226, 156, 214]], [-6, 0.9, [240, 244, 250]]], // heat.py's "Néon"
  };
  const GREY = [96, 108, 122], FAINT = 0.6; // heat.GREY, heat.FAINT
  const FAINTEST = [0.04, 0.16];
  /** heat._Flat._stops: the palette of a film without objects, down to the faintest sound the meters show. */
  function flatStops(colours) {
    const [[level], ...rest] = COLOURS[colours], colour = rest[0][2];
    return [[SILENT_DB, FAINTEST[0], colour], [level, FAINTEST[1], colour], ...rest];
  }

  // ---- Python's own arithmetic, where it is not JavaScript's
  /** round(x): to the nearest whole number, halves to the even one. */
  function pyRound(x) {
    const f = Math.floor(x), d = x - f;
    return d > 0.5 ? f + 1 : d < 0.5 ? f : f % 2 === 0 ? f : f + 1;
  }
  /** round(x, n): to n decimals of its exact value, halves to the even one. */
  function pyRoundTo(x, n) {
    if (!isFinite(x) || Math.abs(x) < 1e-12) return Math.abs(x) < 1e-12 ? 0 * x : x;
    const exact = Math.abs(x).toFixed(100), point = exact.indexOf("."), rest = exact.slice(point + 1 + n);
    let shown = Number(x.toFixed(n));
    if (/^50*$/.test(rest)) { // just between two: the even one
      const last = Number(exact[point + n]);
      if (last % 2 === 0) shown = Number((x < 0 ? "-" : "") + exact.slice(0, point + 1 + n));
    }
    return shown;
  }
  /** sum(values): Python 3.12 on adds floats with Neumaier's compensation. */
  function pySum(values) {
    let sum = 0, c = 0;
    for (const x of values) {
      const t = sum + x;
      c += Math.abs(sum) >= Math.abs(x) ? (sum - t) + x : (x - t) + sum;
      sum = t;
    }
    return c && isFinite(c) ? sum + c : sum;
  }
  // math.dist(p, q), as CPython works it out (vector_norm): scaled by a power of two, the squares
  // without loss, then a correction.
  const SPLIT = 134217729; // 2 ** 27 + 1
  function exactSquare(x) { // [x * x, what that misses]
    const z = x * x, t = SPLIT * x, hi = t - (t - x), lo = x - hi;
    return [z, (((hi * hi - z) + hi * lo) + lo * hi) + lo * lo];
  }
  const frexpView = new DataView(new ArrayBuffer(8));
  function exponentOf(x) { // frexp(x)[1], for a positive normal number
    frexpView.setFloat64(0, x);
    return ((frexpView.getUint16(0) >> 4) & 0x7ff) - 1022;
  }
  function pyDist(p, q) {
    const n = p.length, diffs = [];
    let most = 0;
    for (let i = 0; i < n; i++) { const x = Math.abs(p[i] - q[i]); diffs.push(x); if (x > most) most = x; }
    if (most === 0 || n <= 1 || !isFinite(most)) return most;
    const scale = Math.pow(2, -exponentOf(most));
    let csum = 1, frac1 = 0, frac2 = 0;
    for (let i = 0; i < n; i++) {
      const [hi, lo] = exactSquare(diffs[i] * scale), x = csum + hi;
      frac2 += hi - (x - csum); frac1 += lo; csum = x;
    }
    let h = Math.sqrt(csum - 1 + (frac1 + frac2));
    const [hi, lo] = exactSquare(h), x = csum - hi;
    frac2 += -hi - (x - csum); frac1 -= lo;
    h += (x - 1 + (frac1 + frac2)) / (2 * h);
    return h / scale;
  }
  const power = (db) => Math.pow(10, db / 10);

  // ---- the floor of a film without objects (heat.Sources, heat._Flat)
  const MOMENTS = 20, FALL = 120; // scene.FALL: dB a second
  const SPREAD = [2.2, 1.2], BOTH = [-60, 8], TOGETHER = [0.3, 0.6], MOVES = 0.5, SIDE = 0.5, EASE = 3;
  /** heat._same: 0 to 1, whether two speakers play the same sound, by their levels moment by moment. */
  function same(one, other) {
    let seen = [];
    one.forEach((a, k) => { if (a > BOTH[0] && other[k] > BOTH[0]) seen.push([a, other[k]]); });
    const count = seen.length;
    if (count < BOTH[1]) return 0;
    const mean = pySum(seen.map(([a]) => a)) / count, means = pySum(seen.map(([, b]) => b)) / count;
    seen = seen.map(([a, b]) => [a - mean, b - means]);
    const spread = Math.sqrt(pySum(seen.map(([a, b]) => (a - b) * (a - b))) / count);
    let part = Math.min(1, Math.max(0, (SPREAD[0] - spread) / (SPREAD[0] - SPREAD[1])));
    const square = pySum(seen.map(([a]) => a * a)) / count, squares = pySum(seen.map(([, b]) => b * b)) / count;
    if (part && Math.min(square, squares) > MOVES * MOVES) {
      const alike = pySum(seen.map(([a, b]) => a * b)) / count / Math.sqrt(square * squares);
      part *= Math.min(1, Math.max(0, (alike - TOGETHER[0]) / (TOGETHER[1] - TOGETHER[0])));
    }
    return part;
  }
  /** heat._shared, of the speakers that have a place: Map(speaker or pair: [place, dB]).
   * parts: how much two play alike, by pair, kept from one time to the next; it changes by `change` at most. */
  function shared(looks, spots, pairs, parts, change) {
    const found = new Map(), powers = looks[looks.length - 1].map(power);
    const alike = [], whole = powers.map(() => 0), left = powers.slice();
    for (const [a, b, between] of pairs) {
      const least = Math.min(powers[a], powers[b]), key = a + "," + b, was = parts.get(key) || 0;
      let part = 0;
      if (least >= 1e-6 && (between < 0 || powers[between] <= least / 2)) { // else that one is heard from there
        part = same(looks.map((look) => look[a]), looks.map((look) => look[b]));
      }
      part = Math.min(was + change, Math.max(was - change, part));
      parts.set(key, part);
      if (part > 0.05 && least > 1e-7) { alike.push([a, b, part]); whole[a] += part; whole[b] += part; }
    }
    for (let [a, b, part] of alike) {
      part /= Math.max(1, whole[a], whole[b]);
      if (spots[a][1] !== spots[b][1]) part *= SIDE;
      const pa = part * powers[a], pb = part * powers[b];
      left[a] -= pa; left[b] -= pb;
      const way = Math.atan(Math.sqrt(pb / pa)) * 2 / Math.PI;
      const place = spots[a].map((from, k) => from + (spots[b][k] - from) * way);
      found.set(a + "," + b, [place, 10 * Math.log10(pa + pb)]);
    }
    spots.forEach((place, number) => {
      if (place && left[number] > 1e-7) found.set(number, [place, 10 * Math.log10(left[number])]);
    });
    return found;
  }
  /** The same on the floor of that room (heat._heard, heat._heard_room). */
  const heardFrom = (looks, r = TODAY, parts = new Map(), change = Infinity) => shared(looks, r.heard, r.sides, parts, change);
  /** What is heard on the floor, film time after film time, and from where. */
  class Flat {
    constructor(r = TODAY) { this.room = r; this.restart(); }
    restart() { this.last = new Map(); this.parts = new Map(); this.at = 0; }
    /** At that film time, from the last moments' dB of the room's speakers up to it: [[place, power]]. */
    step(when, looks) {
      const since = Math.max(0, when - this.at), cooled = FALL * since;
      const found = heardFrom(looks, this.room, this.parts, EASE * since);
      for (const [which, [place, level]] of this.last) {
        const now = found.get(which), there = now ? now[0] : place, heard = now ? now[1] : SILENT_DB;
        if (level - cooled > heard) found.set(which, [there, level - cooled]);
      }
      this.last = found; this.at = when;
      return [...found.values()].map(([place, level]) => [place, power(level)]);
    }
  }
  // heat.Balls: balls all over the floor, as hot as what is heard there. Without a graphics card, of a few shades.
  const BALLS = { STEPS: 25, COLD: SILENT_DB, HOT: -7 };
  /** The step of the palette of that dB, of so many. */
  const stepOf = (level) => Math.min(BALLS.STEPS - 1, Math.max(0, pyRound((level - BALLS.COLD) * (BALLS.STEPS - 1) / (BALLS.HOT - BALLS.COLD))));
  // The floor in squares, 12 across and 15 along up to the walls drawn, without those the seat stands on,
  // the far ones first (make_heat.cells): [x, y] each, y in the room's units. box: [half its width, half its
  // depth] where the walls are (scene.room_told's "walls"); without it, through the speakers ("tight").
  const ACROSS = 12, ALONG = 15;
  function ballCells(depth, nearness, box = [1, depth]) {
    const [wide, deep] = box, across = 2 * wide / ACROSS, along = 2 * deep / ALONG, xs = [], ys = [], cells = [];
    for (let k = 0; k < ACROSS; k++) xs.push(-wide + across / 2 + k * across);
    for (let k = 0; k < ALONG; k++) ys.push(-deep + along / 2 + k * along);
    for (const x of xs) for (const y of ys) if (Math.max(Math.abs(x), Math.abs(y)) > 0.2) cells.push([x, y]);
    return cells.map((cell) => [cell, nearness(cell[0], cell[1] / depth, 0)]).sort((a, b) => a[1] - b[1]).map((each) => each[0]);
  }
  /** How large a square of them is (make_heat.CELL): the balls are as large as it allows. */
  const ballCell = (box = [1, 1.25]) => Math.min(2 * box[0] / ACROSS, 2 * box[1] / ALONG);

  // ---- the comets of a film with objects (heat.Comets; the setting's name, "dots", is from before them)
  const COMETS = { RATE: 12, TAIL: 1.2, STEPS: 25, COLD: SILENT_DB, HOT: -7, LIT: 30, LEAST: 0.35, LEVELS: 9, WHITE: 0.55,
    HEAD: 0.085, CORE: 0.3, GLOW: 0.45, BODY: [0.024, 0.007], HALO: 2, HAZE: 0.3, HAZY: 5, GLOWS: 2, BRIGHT: 0.9, FADE: 1.1,
    BREAK: 0.25, GAP: 1, CLOSEST: 2, CUBE: 0.075 };
  class Comets {
    constructor() { this.restart(); }
    restart() { this.kept = new Map(); this.heads = new Map(); this.at = null; }
    /** At that film time, with what web.py tells of it ("d"): where each object on its way was, RATE times a
     * second over the last TAIL seconds, kept as heat.Ways keeps them; and where each one is now. */
    step(when, told) {
      const C = COMETS;
      if (told.n || this.at === null || !(when - this.at >= 0 && when - this.at <= C.TAIL)) this.kept = new Map();
      this.at = when;
      for (const [index, looks] of told.w || []) {
        const kept = this.kept.get(index);
        if (kept) kept.push(...looks); else this.kept.set(index, looks.slice());
      }
      this.heads = new Map((told.h || []).map(([index, ...head]) => [index, head]));
      const oldest = when - C.TAIL;
      for (const [index, looks] of [...this.kept]) {
        if (looks[0][0] / C.RATE >= oldest) continue;
        const left = looks.filter((look) => look[0] / C.RATE >= oldest);
        if (left.length) this.kept.set(index, left); else this.kept.delete(index);
      }
    }
    /** [[index, [[x, y, z as shown, how wide of the room's width, how bright, 0 to 1, dB, whether the head]]]] of each
     * one, its way from the oldest look on (heat.chains): its tail goes back no further than a jump. */
    chains(when = this.at, heads = this.heads) {
      const C = COMETS, made = [], far = C.BREAK * C.BREAK;
      const indexes = [...new Set([...this.kept.keys(), ...heads.keys()])].sort((a, b) => a - b);
      for (const index of indexes) {
        const way = (this.kept.get(index) || []).map(([k, ...look]) => [when - k / C.RATE, look]);
        if (heads.has(index)) way.push([null, heads.get(index)]);
        let first = way.length - 1;
        while (first > 0) {
          const [x, y, z] = way[first - 1][1], [a, b, c] = way[first][1];
          if ((x - a) * (x - a) + (y - b) * (y - b) + (z - c) * (z - c) > far) break;
          first--;
        }
        made.push([index, way.slice(first).map(([age, [x, y, z, level]]) => {
          if (age === null) return [x, y, z, C.HEAD, 1, level, true];
          const part = age < C.TAIL ? age / C.TAIL : 1;
          return [x, y, z, C.BODY[0] + (C.BODY[1] - C.BODY[0]) * part, C.BRIGHT * (1 - part) ** C.FADE, level, false];
        })]);
      }
      return made;
    }
  }
  /** [[r, g, b], opacity] of a comet's pixel that bright (1 to LEVELS) in that colour: heat.Comets' palette. */
  function cometInk(colours, colour, bright) {
    const C = COMETS, level = C.COLD + (C.HOT - C.COLD) * colour / (C.STEPS - 1), k = bright / C.LEVELS;
    const white = C.WHITE * Math.max(0, (k - 0.6) / 0.4) ** 1.5;
    const seen = C.LEAST + (1 - C.LEAST) * Math.min(1, (level - C.COLD) / C.LIT);
    return [look(colours, level)[1].map((v) => pyRound(v + (255 - v) * white)), pyRound(255 * (seen * Math.min(1, 1.15 * k))) / 255];
  }
  // ---- the fog (fog.Speakers): how loud it is at each of FOG_PLACES, in the room shown
  const STOPS = [-1, -0.6, -0.3, 0, 0.3, 0.6, 1], HEIGHTS = [0, 0.5, 1], FOG_PLACES = [];
  for (const z of HEIGHTS) for (const y of STOPS) for (const x of STOPS) FOG_PLACES.push([x, y, z]);
  // SEEN: how opaque it is, by how loud, dB; CAP: dB of the hottest colour, and how softly it is reached.
  const FOG = { LONGEST: 0.1, RUN_UP: 0.8, RISES: 0.06, FALLS: 80, CAP: [-4.5, 1.5], CLEAR: 0.02,
    SEEN: [[SILENT_DB, 0], [-60, 0.03], [-50, 0.11], [-40, 0.32], [-30, 0.52], [-20, 0.68], [-10, 0.80], [-5, 0.86]] };
  function onStops(value, stops) { // fog._on: [[stop, part]] of a value between two of them
    value = Math.min(stops[stops.length - 1], Math.max(stops[0], value));
    for (let k = 0; k < stops.length - 1; k++) {
      const low = stops[k], high = stops[k + 1];
      if (value <= high) { const part = (value - low) / (high - low); return [[k, 1 - part], [k + 1, part]]; }
    }
    return [];
  }
  const fogParts = new Map(), fogSpreads = new Map();
  function kept(cache, key, make) { // made once
    let found = cache.get(key);
    if (found === undefined) {
      if (cache.size > 4096) cache.clear();
      cache.set(key, found = make());
    }
    return found;
  }
  /** fog._room_parts: [(number of a place, part of the power)] of something in between some of FOG_PLACES. */
  const partsOf = (place) => kept(fogParts, place.join(), () => {
    const [x, y, z] = place, xs = onStops(x, STOPS), ys = onStops(y, STOPS), found = [];
    for (const [c, wz] of onStops(z, HEIGHTS)) for (const [j, wy] of ys) for (const [i, wx] of xs) {
      if (wx * wy * wz > 1e-4) found.push([(c * STOPS.length + j) * STOPS.length + i, wx * wy * wz]);
    }
    return found;
  });
  /** fog._spread: the same of these [x, y, z as shown, part]. */
  const spread = (parts) => kept(fogSpreads, parts.join(";"), () => {
    const found = new Map();
    for (const [x, y, z, share] of parts) for (const [at, part] of partsOf([x, y, z])) found.set(at, (found.get(at) || 0) + share * part);
    return [...found];
  });
  class Fog {
    constructor(r = TODAY) { this.room = r; this.restart(); }
    restart() {
      this.levels = new Array(FOG_PLACES.length).fill(SILENT_DB); // dB
      this.looks = []; this.parts = new Map(); // see shared()
      this.at = null;
    }
    /** Brought to that film time: sounds, [dB, who plays it] each, as web.py tells them ("f") for the step
     * that ends then. At first, or after a gap, it starts from silence there. */
    to(when, sounds) {
      if (this.at === null || !(when - this.at >= 0 && when - this.at <= FOG.RUN_UP)) {
        this.restart(); this.at = when;
        return false;
      }
      const count = Math.max(1, Math.ceil((when - this.at) / FOG.LONGEST - 0.01)), seconds = (when - this.at) / count;
      for (let k = 0; k < (seconds > 0 ? count : 0); k++) this.step(sounds, seconds);
      this.at = when;
      return true;
    }
    step(sounds, seconds) {
      const r = this.room, powers = new Array(FOG_PLACES.length).fill(1e-9), played = new Array(r.at.length).fill(0);
      for (const [level, who] of sounds) {
        const p = power(level);
        if (who === -1) for (const [number, part] of r.lows) played[number] += part * p;
        else if (typeof who[0] === "number") played[who[0]] += who[1] * p; // one speaker plays it alone
        else for (const [at, part] of spread(who)) powers[at] += p * part;
      }
      this.looks.push(played.map((p) => (p > 1e-10 ? 10 * Math.log10(p) : -100)));
      if (this.looks.length > MOMENTS) this.looks.shift();
      for (const [place, level] of shared(this.looks, r.at, r.allPairs, this.parts, EASE * seconds).values()) {
        const p = power(level);
        for (const [at, part] of partsOf(place.map((each) => pyRoundTo(each, 2)))) powers[at] += p * part;
      }
      const up = 1 - Math.exp(-seconds / FOG.RISES), fall = FOG.FALLS * seconds;
      this.levels = this.levels.map((now, n) => {
        const level = 10 * Math.log10(powers[n]);
        return Math.max(SILENT_DB, level > now ? now + (level - now) * up : Math.max(level, now - fall));
      });
    }
  }

  // How much fog there is across a sound's way (make_fog.kernel): as loud as the sound.
  let crossing = 0;
  for (let a = -3; a <= 3; a += 0.0015) crossing += 10 ** (-24 * (Math.sqrt(a * a + 0.0144) - 0.12) / 10) * 0.0015;

  // ---- colours (heat._Picture._look, and each look's palette)
  function look(colours, level, stops = COLOURS[colours]) { // [opacity, colour] of something that loud
    let k = 0;
    while (k < stops.length - 2 && level > stops[k + 1][0]) k++;
    const [low, faint, dull] = stops[k], [high, strong, bright] = stops[k + 1];
    const part = Math.min(1, Math.max(0, (level - low) / (high - low)));
    return [faint + (strong - faint) * part, dull.map((v, j) => v + (bright[j] - v) * part)];
  }
  /** [colour, opacity, lit] of a ball (heat.Balls) of that step. */
  function stepLook(kind, step, colours) {
    const D = { ...BALLS, LIT: 8, MOST: 0.95 };
    const level = D.COLD + (D.HOT - D.COLD) * step / (D.STEPS - 1), lit = Math.min(1, (level - D.COLD) / D.LIT);
    const hot = look(colours, level, flatStops(colours))[1];
    const full = GREY.map((v, k) => v + (hot[k] - v) * lit);
    return [full, FAINT + (D.MOST - FAINT) * lit, lit];
  }

  // ---- the volumes of today's speakers, as web.py tells them with the moments ("v")
  class Grid {
    constructor() { this.times = []; this.volumes = []; }
    clear() { this.times = []; this.volumes = []; }
    add(entries) {
      for (const [when, volumes] of entries || []) {
        if (this.times.length && when <= this.times[this.times.length - 1]) continue;
        this.times.push(when); this.volumes.push(volumes);
      }
      if (this.times.length > 200) { this.times.splice(0, 100); this.volumes.splice(0, 100); }
    }
    looks(until, count) { // scene.looks: those of the last so many moments up to that film time
      let lo = 0, hi = this.times.length;
      while (lo < hi) { const mid = (lo + hi) >> 1; if (this.times[mid] > until) hi = mid; else lo = mid + 1; }
      return this.volumes.slice(Math.max(0, lo - count), lo);
    }
  }

  /** One page's heat map of one look, brought from moment to moment as web.py tells them. */
  class Map_ {
    /** r: the speakers it knows: the listener's (roomOf), with the grid of their volumes; or today's
     * 7.1.4 of the original mix (TODAY, AROUND). */
    constructor(look, grid, r = TODAY) {
      this.look = look; this.grid = grid; this.room = r;
      this.key = r.listener ? (name) => "r" + name : (name) => name; // what web.py tells for it
      if (look === "dots") this.comets = new Comets();
      this.restart();
    }
    restart() {
      this.t = null; this.sources = null; this.levels = null;
      if (this.look === "fog") this.fog = new Fog(this.room);
      if (this.look === "dots") this.comets.restart();
      if (this.look === "sheet" || this.look === "balls") this.flat = new Flat(this.room);
    }
    /** Brought to that moment; false if it has nothing for it (nothing drawn then changes; told again, it may have). `held`:
     * the film is paused there, and nothing of what came before may be known: what is heard is as if it had been for a while. */
    step(moment, held = false) {
      if (this.look === "fog") {
        const told = moment[this.key("f")];
        if (!told) return false;
        if (held && this.fog.at === null) this.fog.at = moment.t - 0.9 * FOG.RUN_UP;
        this.fog.to(moment.t, told);
        this.levels = this.fog.levels;
      } else if (this.look === "dots") {
        const told = moment[this.key("d")];
        if (!told) return false;
        this.comets.step(moment.t, told);
      } else {
        if (moment[this.key("nw")]) return false;
        const looks = this.grid.looks(moment.t, MOMENTS);
        if (!looks.length) return false;
        this.sources = this.flat.step(moment.t, looks);
      }
      this.t = moment.t;
      return true;
    }
  }

  const api = { SILENT_DB, TODAY, AROUND, roomOf, COLOURS, flatStops, MOMENTS, BALLS, COMETS, FOG, FOG_PLACES, crossing, power,
    pyRound, pyRoundTo, pySum, same, heardFrom, Flat, ballCells, ballCell, look, stepOf, Comets, cometInk, Fog, stepLook, Grid, Map: Map_ };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.Heat = api;
})(typeof self !== "undefined" ? self : this);
