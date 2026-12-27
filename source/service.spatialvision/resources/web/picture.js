/* The part "hdr" of the page (page.js): the HDR heat map of the video, and the tools that measure it, each a module of its own.
 *
 * It asks Kodi's side again and again for the picture of the video as the box decoded it, small (web.py
 * Hub.look()), with what the video says of itself, and works out everything here: the same sums as over the
 * video (resources/lib/analysis.py), drawn as there (scopes.py). It does so only while the view on show has one of these.
 *
 * Here too: the small pictures of the film around the one shown (`frames`), and the settings of the windows shown over the video.
 */
"use strict";
(function () {
  // The words of this part have names of their own among the page's: v_...
  const words = (lang, all) => { for (const key in all) Lang.WORDS[lang]["v_" + key] = all[key]; };
  words("en", {
    p_render: "Rendering", real: "Real colours", solid: "Solid colours", p_real_under: "Colours beyond Rec.709 as they are, the rest in grey", p_solid_under: "Orange for P3, magenta for Rec.2020",
    p_view: "View", p_tools: "Tools",
    p_windows: "Windows", p_ground: "Background", p_dark: "Dark grey", p_black: "Black", p_opacity: "Background opacity", p_edges: "Window edges", p_names: "Window names", 
      p_peak: "Peak marker", p_peak_inset: "With “Full picture” and “Dashboard”", 
    p_display: "Layout", p_inset: "Inset", p_whole: "Full picture", p_board: "Dashboard", p_inset_under: "Windows over part of the picture",
    p_whole_under: "The colours replace the whole picture", p_position: "Position", p_alone: "Tools only", p_together: "In a corner", p_grid: "Grid", p_grid_under: "Tap a window, then its new place",
    p_board_under: "Every window, over the whole picture",
    p_curve_0: "The peak and average measured in the picture", p_curve_1: "The peak and average stated by Dolby Vision",
    p_curve_2: "Measured in colour, stated by Dolby Vision in white", p_curve_3: "Stated by Dolby Vision in colour, measured in white", p_cie_0: "The most common one, neutral background", p_cie_1: "Truer to the eye, neutral background", p_cie_2: "The most common one, colours in the background", p_cie_3: "Truer to the eye, colours in the background", p_wave_0: "The highlights shine from 100 nits up, in a lighter green", p_wave_1: "The highlights shine from 100 nits up, in a brighter white", p_wave_2: "The same green at every height", p_wave_3: "The same white at every height", p_c0: "Bottom right", p_c1: "Bottom left", p_c2: "Top right", p_c3: "Top left",
    heat: "HDR heatmap", wide: "Wide gamut", image: "Picture", wave: "Waveform", cie: "CIE diagram", histogram: "Histogram",
    time: "Brightness over time", parade: "RGB parade", vector: "Vectorscope", facts: "HDR info", point: "Spot meter", peak: "Peak",
    mean: "Average", lowest: "Minimum", red: "Red", green: "Green", blue: "Blue", histogram_side: "nits, log scale",
    time_side: "last 60 seconds", time_max: "max. %s", time_mean: "over %d s: %s", curve: "Curve", curve_0: "Measured", curve_1: "L1", curve_2: "Measured, L1 in white", curve_3: "L1, measured in white", converted: "Converted to", diagram: "Model", cie_0: "CIE 1931, neutral", cie_1: "CIE 1976, neutral", cie_2: "CIE 1931", cie_3: "CIE 1976", wave_ink: "Colour", wave_0: "Green, bright peaks", wave_1: "White, bright peaks", wave_2: "Green", wave_3: "White", announced: "Stated", measured: "Measured", profile: "Profile",
    mastering: "Mastering", active: "Active area", range: "%s to %s", p_colours: "Colours", out_709: "Outside Rec.709",
    out_p3: "Outside P3", brightness: "Brightness", cie_place: "CIE position",
    code_rgb: "R G B code", space: "Gamut", 
    letters: "R Y G C B M",
    w_link: "Connecting to Kodi…", w_wait: "Preparing…", w_none: "Waiting for playback", w_restart: "Start the video again",
    w_restart_under: "The analysis reads the video from its start. Stop the video, then play it again.",
    w_codec: "This video cannot be analysed", w_codec_under: "Its format is not supported.",
    w_profile: "This video cannot be analysed", w_profile_under: "Dolby Vision profile 5 tells its colours in a way of its own.",
   
    w_missing: "Not available on this box", w_missing_under: "This system does not give access to the picture of the video.",
    w_failed: "The picture cannot be read", w_failed_under: "Stop the video, then play it again. If that is not enough, restart the device.",
  });
  words("fr", {
    p_render: "Rendu", real: "Couleurs réelles", solid: "Couleurs unies", p_real_under: "Les couleurs hors du Rec.709 telles quelles, le reste en gris", p_solid_under: "Orange pour le P3, magenta pour le Rec.2020",
    p_view: "Vue", p_tools: "Outils",
    p_windows: "Fenêtres", p_ground: "Fond", p_dark: "Gris foncé", p_black: "Noir", p_opacity: "Opacité du fond", p_edges: "Bords des fenêtres", p_names: "Noms des fenêtres", 
      p_peak: "Repère du pic", p_peak_inset: "Avec « Image entière » et « Tableau de bord »", 
    p_display: "Disposition", p_inset: "Vignette", p_whole: "Image entière", p_board: "Tableau de bord", p_inset_under: "Des fenêtres sur une partie de l'image",
    p_whole_under: "Les couleurs remplacent toute l'image", p_position: "Position", p_alone: "Outils seuls", p_together: "Dans un coin", p_grid: "Quadrillage", p_grid_under: "Touchez une fenêtre, puis sa nouvelle place",
    p_board_under: "Toutes les fenêtres, sur toute l'image",
    p_curve_0: "Le pic et la moyenne mesurés dans l'image", p_curve_1: "Le pic et la moyenne annoncés en Dolby Vision",
    p_curve_2: "La mesure en couleurs, le L1 en blanc", p_curve_3: "Le L1 en couleurs, la mesure en blanc", p_cie_0: "Le plus répandu", p_cie_1: "Plus fidèle à l'œil", p_cie_2: "Le plus répandu, couleurs en fond", p_cie_3: "Plus fidèle à l'œil, couleurs en fond", p_wave_0: "Les hautes lumières brillent dès 100 nits, en vert clair", p_wave_1: "Les hautes lumières brillent dès 100 nits, en blanc vif", p_wave_2: "Le même vert sur toute la hauteur", p_wave_3: "Le même blanc sur toute la hauteur", p_c0: "En bas à droite", p_c1: "En bas à gauche", p_c2: "En haut à droite", p_c3: "En haut à gauche",
    heat: "Heatmap HDR", wide: "Couleurs étendues", image: "Image", wave: "Forme d'onde", cie: "Diagramme CIE", histogram: "Histogramme",
    time: "Courbe de luminosité", parade: "Parade RVB", vector: "Vecteurscope", facts: "Infos HDR", point: "Point de mesure", peak: "Pic",
    mean: "Moyenne", lowest: "Minimum", red: "Rouge", green: "Vert", blue: "Bleu", histogram_side: "nits, échelle log",
    time_side: "60 dernières secondes", time_max: "max. %s", time_mean: "sur %d s : %s", curve: "Courbe", curve_0: "Mesuré", curve_1: "L1", curve_2: "Mesuré, L1 en blanc", curve_3: "L1, mesuré en blanc", converted: "Converti en", diagram: "Modèle", cie_0: "CIE 1931, fond neutre", cie_1: "CIE 1976, fond neutre", cie_2: "CIE 1931", cie_3: "CIE 1976", wave_ink: "Couleur", wave_0: "Vert, pics lumineux", wave_1: "Blanc, pics lumineux", wave_2: "Vert", wave_3: "Blanc", announced: "Annoncé", measured: "Mesuré", profile: "Profil",
    mastering: "Mastering", active: "Zone active", range: "%s à %s", p_colours: "Couleurs", out_709: "Hors Rec.709",
    out_p3: "Hors P3", brightness: "Luminosité", cie_place: "Position CIE",
    code_rgb: "Code R V B", space: "Espace", 
    letters: "R J V C B M",
    w_link: "Connexion à Kodi…", w_wait: "Préparation…", w_none: "En attente d'une vidéo", w_restart: "Relancez la vidéo",
    w_restart_under: "L'analyse lit la vidéo depuis son démarrage. Arrêtez la vidéo, puis relancez-la.",
    w_codec: "Cette vidéo ne peut pas être analysée", w_codec_under: "Son format n'est pas pris en charge.",
    w_profile: "Cette vidéo ne peut pas être analysée", w_profile_under: "Le Dolby Vision profil 5 code ses couleurs d'une manière qui lui est propre.",
   
    w_missing: "Non disponible sur ce boîtier", w_missing_under: "Ce système ne donne pas accès à l'image de la vidéo.",
    w_failed: "L'image ne peut pas être lue", w_failed_under: "Arrêtez la vidéo, puis relancez-la. Si cela ne suffit pas, redémarrez l'appareil.",
  });
  const its = (key) => "v_" + key in Lang.WORDS.en, T = (key, ...values) => Lang.t(its(key) ? "v_" + key : key, ...values), unit = (one) => " " + Lang.unit(one ? 0 : 1);

  // ---- light and colours: analysis.py's
  const M1 = 0.1593017578125, M2 = 78.84375, C1 = 0.8359375, C2 = 18.8515625, C3 = 18.6875;
  const toPQ = (n) => { const p = Math.pow(Math.max(n, 0) / 10000, M1); return Math.pow((C1 + C2 * p) / (1 + C3 * p), M2); };
  const fromPQ = (v) => { const p = Math.pow(Math.max(v, 0), 1 / M2); return 10000 * Math.pow(Math.max(p - C1, 0) / (C2 - C3 * p), 1 / M1); };
  const T709 = [1.6605, -0.5876, -0.0728, -0.1246, 1.1329, -0.0083, -0.0182, -0.1006, 1.1187];
  const TP3 = [1.3435, -0.2822, -0.0613, -0.0653, 1.0758, -0.0105, 0.0028, -0.0196, 1.0168];
  const OF709 = [0.6274, 0.3293, 0.0433, 0.0691, 0.9195, 0.0114, 0.0164, 0.0880, 0.8956];
  const XYZ = [0.6370, 0.1446, 0.1689, 0.2627, 0.6780, 0.0593, 0, 0.0281, 1.0610];
  const FROM = [1.7167, -0.3557, -0.2534, -0.6667, 1.6165, 0.0158, 0.0176, -0.0428, 0.9421];
  const BEYOND = 0.012, DARK = 0.3;
  const by = (m, r, g, b) => [m[0] * r + m[1] * g + m[2] * b, m[3] * r + m[4] * g + m[5] * b, m[6] * r + m[7] * g + m[8] * b];
  const both = (m, n) => Array.from({ length: 9 }, (_, k) => [0, 1, 2].reduce((all, j) => all + m[3 * ((k / 3) | 0) + j] * n[3 * j + k % 3], 0)); // what does as n, then m
  const least = (m, r, g, b) => Math.min(m[0] * r + m[1] * g + m[2] * b, m[3] * r + m[4] * g + m[5] * b, m[6] * r + m[7] * g + m[8] * b);
  const hlg = (v) => v <= 0.5 ? v * v / 3 : (Math.exp((v - 0.55991073) / 0.17883277) + 0.28466892) / 12;
  // kind of video: light of a number from 0 to 1, what the brightness is raised to, whether its colours are Rec.2020's
  const KINDS = { pq: [fromPQ, 1, true], hlg: [(v) => 1000 * hlg(v), 1.2, true], sdr: [(v) => 100 * Math.pow(v, 2.4), 1, false] };
  const SCALE = [[0.05, [8, 8, 30]], [1, [30, 50, 160]], [10, [0, 150, 190]], [50, [20, 170, 70]], [100, [150, 200, 40]], [203, [250, 220, 40]],
    [400, [250, 150, 20]], [1000, [230, 40, 30]], [4000, [255, 190, 230]], [10000, [255, 255, 255]]];
  // On the PQ curve: what is no light at all, in black (analysis.py heat()): a film's black bars hold some of its coding's noise.
  const NOTHING = 0.025, FIRST = toPQ(SCALE[0][0]), lit = (v) => Math.min(1, Math.max(0, (v - NOTHING) / (FIRST - NOTHING)));
  const heat = (n) => {
    if (n <= SCALE[0][0]) return SCALE[0][1].map((c) => Math.round(c * lit(toPQ(n))));
    for (let i = 1; i < SCALE.length; i++) if (n <= SCALE[i][0]) {
      const [a, p] = SCALE[i - 1], [b, q] = SCALE[i], t = Math.log(n / a) / Math.log(b / a);
      return p.map((c, k) => Math.round(c + (q[k] - c) * t));
    }
    return SCALE[SCALE.length - 1][1];
  };
  const OUT = { none: [125, 135, 151], p3: [203, 132, 22], more: [232, 72, 200] }, SPACES = { none: [112, 117, 128], p3: [178, 183, 194], more: [244, 246, 250] }, SERIES = { peak: "#cb8416", mean: "#4aa8e0" };
  const seenOf = (n) => Math.pow(Math.min(1, 1.16 * n / (n + 42) + Math.max(0, n - 250) / 1500), 1 / 2.2);
  // Sums done once. A brightness in nits is found in a table by the first bits of how the computer writes it.
  const BITS = 13, one = new Float32Array(1), bits = new Uint32Array(one.buffer), LAST = (() => { one[0] = 10400; return bits[0] >>> BITS; })();
  const PQ_OF = new Float32Array(LAST + 2);
  for (let k = 0; k < PQ_OF.length; k++) { bits[0] = k << BITS; PQ_OF[k] = toPQ(one[0]); }
  const pq = (n) => { one[0] = n; const k = bits[0] >>> BITS; return PQ_OF[k > LAST ? LAST : k]; };
  const HEAT = new Uint8Array(1024 * 3), GREY = new Uint8Array(1024), LIGHT = new Uint8Array(1024), GAMMA = new Uint8Array(1025);
  for (let k = 0; k < 1024; k++) { HEAT.set(heat(fromPQ(k / 1023)), k * 3); LIGHT[k] = Math.round(255 * seenOf(fromPQ(k / 1023)) * lit(k / 1023)); GREY[k] = Math.round(0.55 * LIGHT[k]); }
  for (let k = 0; k <= 1024; k++) GAMMA[k] = Math.round(255 * Math.pow(k / 1024, 1 / 2.2));

  // ---- what this device shows, kept on it
  const TOOLS = ["wave", "cie", "histogram", "time", "parade", "vector", "facts", "point"], VIEWS = ["heat", "wide", "image"];
  // `at`: where the square of « Point de mesure » is on the picture, while `marked`; `beside`: the same in a view without that module.
  // `curve`: what « Courbe de luminosité » shows with Dolby Vision, chosen in its window: 0 what is measured, 1 Dolby Vision's own
  // values, 2 the first with the others in white over them, 3 the other way round. `peak`: whether the heat map has a mark on
  // its lightest point, chosen there. `cie`: which « Diagramme CIE » it is, chosen there: 0 CIE 1931 and 1 CIE 1976 on the window's
  // own ground, 2 and 3 the same on the colours themselves. `wave`: which of WAYS « Forme d'onde » is in, chosen there. `solid`:
  // whether « Couleurs étendues » has one colour for each space, not the video's own, chosen there.
  const own = { view: "heat", solid: false, at: [0.5, 0.5], marked: true, beside: false, curve: 0, cie: 0, wave: 0, peak: true };
  try {
    const kept = JSON.parse(localStorage.getItem("spatialvision.picture") || "{}");
    if (VIEWS.includes(kept.view)) own.view = kept.view;
    for (const name of ["solid", "marked", "beside", "peak"]) if (typeof kept[name] === "boolean") own[name] = kept[name];
    for (const name of ["curve", "cie", "wave"]) if ([0, 1, 2, 3].includes(kept[name])) own[name] = kept[name];
    if (Array.isArray(kept.at) && kept.at.length === 2 && kept.at.every((v) => v >= 0 && v < 1)) own.at = kept.at;
  } catch (e) { /* as by default */ }
  const keep = () => { try { localStorage.setItem("spatialvision.picture", JSON.stringify(own)); } catch (e) { /* for now only */ } };

  const shown = () => (own.view === "wide" && own.solid ? "solid" : own.view), SHOWN = { heat: 0, solid: 1, image: 2, wide: 4 }; // what the picture is made as: paint(), film.js

  // ---- the picture, measured
  let chip = null, fed = null; // the graphics chip, where it can draw some of the tools: made once there is one to draw; which picture it has
  const CHIPS = ["wave", "parade", "cie", "vector", "histogram"], charted = () => !!chip && CHIPS.some(there);
  const now = { told: { state: "link" }, number: 0, data: null, film: null, times: [], most: [0, 0], none: 0 };
  // The picture's points: r, g, b in nits, y the brightness, p the same on the PQ curve, far, and as the video tells them:
  // code, the place of red, green and blue in table.nits, and up, what their light is raised by.
  const P = { w: 0, h: 0, n: 0, left: 0, top: 0, right: 0, bottom: 0, hidden: [[0, 0], [0, 0]] };
  let table = null; // nits of each number, in quarters of a step, for the kind of video, and the same on the PQ curve: half a step more at each end
  function tables(kind) {
    if (table && table.kind === kind) return;
    const [curve, power, wide] = KINDS[kind] || KINDS.pq, nits = Float32Array.from({ length: 1025 }, (_, k) => curve(Math.min(1020, Math.max(0, k - 2)) / 1020));
    table = { kind, wide, power, nits, told: nits.map(toPQ) };
  }
  // The picture is told in 256 steps: as they are, they would draw lines and a grid in the tools. Each point is put
  // anywhere in its own step, always at the same place: OFF in quarters of a step, ON the same on the curve, BESIDE across.
  const LOOSE = 8191, OFF = new Int8Array(LOOSE + 1), ON = new Float32Array(LOOSE + 1), BESIDE = new Float32Array(LOOSE + 1);
  (() => { let n = 7; const any = () => (n = (n * 16807) % 2147483647) / 2147483647; for (let k = 0; k <= LOOSE; k++) { OFF[k] = Math.floor(any() * 5) - 2; ON[k] = (any() - 0.5) / 255; BESIDE[k] = any(); } })();
  // The black bars of the video, above and below its picture or at its sides: neither measured nor coloured. As
  // analysis.py's Edges: what is measured goes by bars known for sure, one ends where something is clearly seen in it, for
  // more than a moment; it is only made wider after a second, a moment if the video had those bars before, next to a
  // picture seen all along it. What is shown goes by each picture alone (`edged.hidden`): nothing is late when they change.
  const BLACK = 6, SEEN = 12, PART = 32, MOST = 0.36, APART = 3, MOMENT = 300, WAIT = 1000, BOTH = 0.9;
  let edged = null; // sure: without the line that has some of both; dirty: that video has light in its bars
  function edges(data, w, h, film, each = 3, base = 0) { // `each`: bytes a point; `base`: what black is told as
    if (!edged || film !== edged.film) edged = { film, kept: [null, null], had: [[], []], other: [null, null], hidden: null, sure: null, dirty: false };
    const at = performance.now(), { kept: now, had: before, other } = edged, whole = [[0, 0], [0, 0]];
    edged.hidden = [[h, w, each, each * w], [w, h, each * w, each]].map(([size, count, next, line], k) => { // the lines, then the columns
      const most = Math.floor(size * MOST), both = (f, a, b) => [f(a[0], b[0]), f(a[1], b[1])], same = (a, b) => a[0] === b[0] && a[1] === b[1];
      const over = (n, value) => { let some = 0; for (let i = 0, p = n * line; i < count; i++, p += next) some += (data[p] > base + value) + (data[p + 1] > base + value) + (data[p + 2] > base + value); return some; };
      const seen = (n) => PART * over(n, SEEN) >= 3 * count, first = (most, ends) => { let n = 0; while (n < most && !ends(n)) n++; return n; };
      const sides = (most, ends) => {
        const found = [0, 1].map((last) => first(most[last], (n) => ends(last ? size - 1 - n : n))), least = Math.min(...found);
        return found.map((n) => Math.min(n, least + APART));
      };
      const lit = (n) => 2 * over(n, BLACK) >= 3 * count, was_ = now[k];
      const look = () => {
        const kept = was_, black = sides([most + 1, most + 1], (n) => over(n, BLACK) > 0), least = Math.min(...black);
        if (least > most) { other[k] = null; return; } // all of it is black: nothing to learn
        if (!kept) { now[k] = black; return; }
        let clear = sides(kept, seen), wait = MOMENT;
        const wider = same(clear, kept);
        if (wider) {
          clear = both(Math.max, black, kept);
          if (same(clear, kept) || !(lit(least + 2) || lit(size - 3 - least))) { other[k] = null; return; }
          if (!before[k].some((had) => clear.every((n, i) => n >= had[i] && n <= had[i] + 1))) wait = WAIT;
        }
        let [since, found, was] = other[k] || [at, clear, wider];
        if (was !== wider) [since, found] = [at, clear];
        found = both(Math.min, found, clear);
        if (at - since < wait) { other[k] = [since, found, wider]; return; }
        other[k] = null;
        if (!wider && !before[k].some((had) => same(had, kept))) before[k].push(kept);
        now[k] = found;
      };
      look();
      // Black on each side of this picture: up to where something is seen, and the next if it has some of both.
      const sum = (n) => { let all = 0; for (let i = 0, p = n * line; i < count; i++, p += next) all += data[p] + data[p + 1] + data[p + 2]; return all - 3 * base * count; };
      return (was_ || now[k] || [0, 0]).map((bar, last) => {
        const place = (n) => last ? size - 1 - n : n; let n = first(bar, (k) => seen(place(k)));
        n += first(most + 1 - n, (k) => over(place(n + k), BLACK) > 0);
        if (n > most) return 0; // no bar, a black picture
        whole[k][last] = n / size; if (n > 4 && !edged.dirty && 100 * (over(place(n >> 1), BLACK) + over(place(n - 3), BLACK)) > 3 * count) edged.dirty = true;
        return n && sum(place(n)) < BOTH * sum(place(n + 1)) ? n + 1 : n;
      });
    });
    edged.sure = whole;
    return now.map((pair) => pair || [0, 0]);
  }
  const shownLight = (n) => table.power === 1 ? n : 1000 * Math.pow(n / 1000, table.power);
  // What is measured of it: not the bars, nor the line beside each, which has some of both.
  function within(data, [w, h], film, each, base) {
    Object.assign(P, { w, h, n: w * h }); painted = "";
    const [[above, below], [left, right]] = edges(data, w, h, film, each, base);
    P.hidden = edged.hidden;
    P.top = above && above + 1; P.bottom = h - (below && below + 1); P.left = left && left + 1; P.right = w - (right && right + 1);
  }
  // One the graphics chip has, in the film's own size: that chip has measured all of its points, block after block (film.js NUMBERS).
  function counted(data, size, facts, film) {
    within(data, size, film, 4, 0); P.full = false; tables(facts.curve);
    const [w, h] = Film.CELLS, { tops, of, fit } = data, all = 4 * w * h, own_ = (v, k, size) => ((v - 0.5) / fit[k] + 0.5) * size, [x0, x1, y0, y1] = [own_(P.left / P.w, 0, w), own_(P.right / P.w, 0, w), own_(P.top / P.h, 1, h), own_(P.bottom / P.h, 1, h)];
    let left = Math.max(0, Math.ceil(x0 - 0.01)), right = Math.min(w, Math.floor(x1 + 0.01)), above = Math.max(0, Math.ceil(y0 - 0.01)), below = Math.min(h, Math.floor(y1 + 0.01)); // the blocks without anything of the bars
    if (right <= left || below <= above) [left, right, above, below] = [0, w, 0, h];
    let strong = -1, at = 0, sum = 0, light = 0, even = 0, low = 65535, p3 = 0, more = 0;
    for (let j = Math.max(0, Math.floor(y0 + 0.01)), end = Math.min(h, Math.ceil(y1 - 0.01)); j < end; j++) for (let i = Math.max(0, Math.floor(x0 + 0.01)), last = Math.min(w, Math.ceil(x1 - 0.01)), k = 4 * (j * w + i); i < last; i++, k += 4) { const a = tops[k] * 256 + tops[k + 1]; if (a > strong) { strong = a; at = k; } } // those with some too
    for (let j = above; j < below; j++) for (let i = left, k = 4 * (j * w + i); i < right; i++, k += 4) {
      const one = k + all, two = one + all, three = two + all, a = tops[one] * 256 + tops[one + 1], b = tops[one + 2] * 256 + tops[one + 3], c = tops[two + 2] * 256 + tops[two + 3];
      sum += a * a; light += b * b; even += tops[two] * 256 + tops[two + 1]; if (c < low) low = c; p3 += tops[three] * 256 + tops[three + 1]; more += tops[three + 2] * 256 + tops[three + 3];
    }
    const many = (right - left) * (below - above), nits_ = (v) => v / many * 1e4 / 65535 / 65535, column = at / 4 % w, line = (at / 4 / w) | 0;
    const place = [((column * of[0] / w | 0) + tops[at + 2] + 0.5) / of[0], ((line * of[1] / h | 0) + tops[at + 3] + 0.5) / of[1]].map((v, k) => Math.min(0.99999, Math.max(0, (v - 0.5) * fit[k] + 0.5)));
    return { peak: fromPQ(Math.max(0, strong) / 65535), place, at: Math.floor(place[1] * P.h) * P.w + Math.floor(place[0] * P.w), mean: nits_(light), fall: nits_(sum), even: fromPQ(even / many / 65535), low: fromPQ(low / 65535), p3: p3 / many / 65535, more: more / many / 65535 };
  }
  // Any other, or without that chip: each point of the small picture, here.
  function measure(data, size, facts, fix, film) {
    const [w, h] = size, n = w * h;
    if (!P.r || P.r.length !== n) {
      for (const k of ["r", "g", "b", "y", "p", "up"]) P[k] = new Float32Array(n);
      P.far = new Uint8Array(n); P.code = new Uint16Array(n * 3);
    }
    const each = data.length / n; within(data, size, film, each, fix && fix[9] ? 16 : 0); P.full = true; // each point is known here
    const count = (P.right - P.left) * (P.bottom - P.top);
    tables(facts.curve);
    const { nits, wide, power } = table, { r: R, g: G, b: B, y: Y, p: L, up: U, far: F, code } = P, [f0, f1, f2, f3, f4, f5, f6, f7, f8, f9 = 0] = fix || [1, 0, 0, 0, 1, 0, 0, 0, 1], more_ = 255 * f9;
    let peak = -1, at = 0, all = 0, sum = 0, low = 1e9, over = 0, more = 0, even = 0; // peak and sum: each point's strongest colour, as MaxCLL and MaxFALL are told; even: its average on the PQ curve, as Dolby Vision's level 1
    const step = (v) => v <= 0 ? 2 : v >= 255 ? 1022 : (v * 4 + 2.5) | 0;
    for (let i = 0, k = 0, from = 0, column = 0, line = 0; i < n; i++, k += 3, from += each, column++) {
      if (column === w) { column = 0; line++; }
      const out = column < P.left || column >= P.right || line < P.top || line >= P.bottom, v0 = data[from + 2], v1 = data[from + 1], v2 = data[from];
      const c0 = code[k] = step(f0 * v0 + f1 * v1 + f2 * v2 + more_), c1 = code[k + 1] = step(f3 * v0 + f4 * v1 + f5 * v2 + more_), c2 = code[k + 2] = step(f6 * v0 + f7 * v1 + f8 * v2 + more_);
      let r = nits[c0], g = nits[c1], b = nits[c2];
      if (power !== 1) { // the brightness raised, the colour kept
        const l = 0.2627 * r + 0.6780 * g + 0.0593 * b, up = l > 0 ? shownLight(l) / l : 0; r *= up; g *= up; b *= up; U[i] = up;
      }
      const max = r > g ? (r > b ? r : b) : (g > b ? g : b);
      if (!out) { if (max > peak) { peak = max; at = i; } sum += max; even += pq(max); }
      if (!wide) { const c = r, d = g; r = OF709[0] * c + OF709[1] * d + OF709[2] * b; g = OF709[3] * c + OF709[4] * d + OF709[5] * b; b = OF709[6] * c + OF709[7] * d + OF709[8] * b; }
      const y = 0.2627 * r + 0.6780 * g + 0.0593 * b;
      R[i] = r; G[i] = g; B[i] = b; Y[i] = y; L[i] = pq(y);
      if (!out) { if (y < low) low = y; all += y; }
      let far = 0;
      if (max > DARK && wide) { const edge = -BEYOND * max; far = least(TP3, r, g, b) < edge ? 2 : least(T709, r, g, b) < edge ? 1 : 0; }
      F[i] = far; if (far && !out) { over++; if (far > 1) more++; }
    }
    return { peak, at, mean: all / count, fall: sum / count, even: fromPQ(even / count), low, p3: (over - more) / count, more: more / count };
  }

  // The tools go through the points one by one, the bars left out: j the line, i the point. Each has its own loop, as a
  // function called for each of half a million points takes three times as long.
  const cieOf = ([r, g, b]) => { const x = 0.6370 * r + 0.1446 * g + 0.1689 * b, y = brightness([r, g, b]), z = 0.0281 * g + 1.0610 * b, s = x + y + z || 1; return [x / s, y / s]; }, brightness = ([r, g, b]) => 0.2627 * r + 0.6780 * g + 0.0593 * b;
  const split = (found) => { // parts of the picture in each space and in none before it: 100 % in all, as they are written
    const p3 = Math.round(found.p3 * 1000) / 1000, more = Math.round(found.more * 1000) / 1000;
    return [1 - p3 - more, p3, more];
  };

  // ---- numbers, as the language writes them
  const FORMS = {}, number = (v, digits = 0) => Lang.figures((FORMS[digits] = FORMS[digits] || new Intl.NumberFormat("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })).format(v));
  const nits = (v) => v < 0.00005 ? "0" : number(v, v >= 10 ? 0 : v >= 1 ? 1 : v >= 0.01 ? 2 : 4);
  const percent = (v) => number(v * 100, 1) + Lang.share();
  const withUnit = (v) => v === undefined || v === null ? "–" : nits(v) + unit(v < 2 && v !== 0);

  // ---- drawing
  const INK = "#eceff4", DIM = "#a9b0bd", GRID = "#2b3039", FONT = '"Segoe UI", system-ui, -apple-system, Roboto, sans-serif';
  const text = (x, s, a, b, align = "left", colour = DIM, size = 17, base = "middle") => {
    x.font = `${size}px ${FONT}`; x.textAlign = align; x.textBaseline = base; x.fillStyle = colour; x.fillText(s, a, b);
  };
  // Straight lines and blocks from one whole pixel of the display to another (x.s of them for one of the mock-up's).
  const snap = (x, v) => Math.round(v * x.s) / x.s, thin = (x, v = 1) => Math.max(1, Math.round(v * x.s)) / x.s;
  const block = (x, a, b, w, h, colour) => { const l = snap(x, a), t = snap(x, b); x.fillStyle = colour; x.fillRect(l, t, snap(x, a + w) - l, snap(x, b + h) - t); };
  const level = (x, a, b, at, colour = GRID, much = 1) => { const t = thin(x, much), l = snap(x, a); x.fillStyle = colour; x.fillRect(l, snap(x, at - t / 2), snap(x, b) - l, t); };
  const upright = (x, at, a, b, colour = GRID, much = 1) => { const t = thin(x, much), l = snap(x, a); x.fillStyle = colour; x.fillRect(snap(x, at - t / 2), l, t, snap(x, b) - l); };
  const ticks = (x, left, right, y, only = [0, 1, 10, 100, 1000, 10000]) => {
    for (const n of only) { const at = y(toPQ(n)); level(x, left, right, at); text(x, number(n), left - 8, at, "right"); }
  };
  // What stays the same under a tool or over it: drawn once, then copied.
  const stills = {};
  function still(x, name, w, h, draw, of = 0) { // `of`: which of several it is
    const { width, height } = x.canvas, what = [width, height, x.s, Lang.now(), of].join(); let one = stills[name];
    if (!one || one.what !== what) {
      const c = document.createElement("canvas"); c.width = width; c.height = height; const ink = c.getContext("2d");
      ink.s = x.s; ink.setTransform(x.s, 0, 0, x.s, 0, 0); draw(ink, w, h); one = stills[name] = { what, c };
    }
    x.save(); x.setTransform(1, 0, 0, 1, 0, 0); x.drawImage(one.c, 0, 0); x.restore();
  }
  // Where the points of the picture fall, at `left` and `top`, `wide` x `high`, one place for each pixel of the display: the
  // more of them in a place, the brighter it is. Each is a soft dot, a pixel and part of those around it. `put` is given
  // the places, how many there are across and down, and how to count a point in one. `gain`: GAIN's. With `inks` for the
  // colour, [[how bright, from 0 to 1, its red, green, blue]], it changes with the brightness. `lie`: of the CIE diagram, see there.
  const clouds = {}, MANY = 32767, WHAT = { wave: 0, parade0: 1, parade1: 2, parade2: 3, cie: 4, vector: 5 };
  // By the graphics chip (scopes.js), pixel for pixel; else here (cloud()), from fewer points.
  function scatter(x, name, left, top, wide, high, colour, gain, put, over, lie, way) {
    if (!found) return;
    const w = Math.max(1, Math.round(wide * x.s)), h = Math.max(1, Math.round(high * x.s)), inks = way ? [...way.inks, [0, 0, 0]].map((ink) => [...ink, 0]) : Array.isArray(colour[0]) ? colour.map(([at, ...rgb]) => [...rgb, at]) : [[...(typeof colour === "function" ? [0, 0, 0] : colour), 0], ...Array(3).fill([0, 0, 0, 0])];
    const kind = { pq: 0, hlg: 1, sdr: 2 }[table.kind] || 0, part = [P.left / P.w, P.top / P.h, P.right / P.w, P.bottom / P.h];
    const made = chip && chip.ok && fed === found && chip.draw(WHAT[name], w, h, part, kind, { gain, mid: gain[2] || 2, inks, over, lie, way });
    if (!made && !P.full) return; // the next picture will do
    if (!made) { cloud(x, lie ? name + lie.name : way ? name + own.wave : name, left, top, wide, high, way ? inkOf(way) : colour, gain, put, way); return; }
    x.save(); x.setTransform(1, 0, 0, 1, 0, 0); x.drawImage(made, 0, 0, w, h, Math.round(left * x.s), Math.round(top * x.s), w, h); x.restore();
  }
  // « Forme d'onde » in one of four ways (scopes.Wave): green with its highlights shining, white so too, then each alike everywhere. `inks`: of a
  // mark, of one that shines, of the glow; `part`: for how strong a mark is, how opaque; `up`: from which height some shines, and all;
  // `much`: how much there is of the glow, of what each place has and of what is around.
  const GREEN = [[150, 226, 190], [195, 255, 215], [70, 255, 150]], WHITE = [[244, 246, 250], [246, 248, 252], [232, 238, 250]], up = [toPQ(100), toPQ(203)];
  const WAYS = [{ inks: GREEN, part: [1, 1, 1], up, much: [0.33, 0.45] }, { inks: WHITE, part: [0.82, 1.35, 0.82], up, much: [0.22, 0.3] }, null, { inks: WHITE, part: [0.82, 1.15, 1], up }];
  const upAt = (way, y, h) => (way.much ? Math.min(1, Math.max(0, (1 - (y + 0.5) / h - way.up[0]) / (way.up[1] - way.up[0]))) : 0);
  const inkOf = (way) => (i, y, w, h) => way.inks[0].map((v, k) => Math.round(v + (way.inks[1][k] - v) * upAt(way, y, h)));
  // Without the graphics chip: how opaque each strength is, by how much it shines there, in so many steps; and the glow, what shines made small, then large again.
  const STEPS = 8, opaque = (way, strong) => Array.from({ length: way.much ? STEPS + 1 : 1 }, (_, n) => strong.map((v) => {
    const s = v / 255, most = n / STEPS, a = way.part[2] * Math.min(1, s / way.part[0]) ** way.part[1]; return Math.round(255 * (a + (Math.min(1, s * 1.77) ** 1.15 - a) * most));
  }));
  function shine(x, c, way, left, top) {
    const tall = Math.round(c.h * (1 - way.up[0])), small = c.small = c.small || [8, 18].map(() => document.createElement("canvas"));
    let from = c.canvas, size = [c.w, tall];
    [64, 22].forEach((lines, k) => {
      const one = small[k], to = [Math.max(1, Math.round(lines * c.w / c.h)), Math.max(1, Math.round(lines * tall / c.h))], ink = one.getContext("2d");
      [one.width, one.height] = to; ink.imageSmoothingQuality = "high"; ink.drawImage(from, 0, 0, ...size, 0, 0, ...to); from = one; size = to;
      x.globalAlpha = way.much[k]; x.imageSmoothingEnabled = true; x.drawImage(one, left, top, c.w, tall);
    });
    x.globalAlpha = 1;
  }
  function cloud(x, name, left, top, wide, high, colour, gain, put, way) {
    const real = x.getTransform().a, w = Math.max(1, Math.round(wide * real)), h = Math.max(1, Math.round(high * real)), edge = w + 2;
    let c = clouds[name];
    if (!c || c.w !== w || c.h !== h) {
      const canvas = document.createElement("canvas"); canvas.width = w; canvas.height = h;
      const ink = canvas.getContext("2d"), image = ink.createImageData(w, h);
      if (!Array.isArray(colour[0])) for (let i = 0; i < w * h; i++) { const rgb = typeof colour === "function" ? colour(i % w, (i / w) | 0, w, h) : colour; for (let k = 0; k < 3; k++) image.data[i * 4 + k] = rgb[k]; }
      c = clouds[name] = { w, h, canvas, ink, image, count: new Uint32Array(edge * (h + 2)), strong: new Uint8Array(MANY + 1), pixels: new Uint32Array(image.data.buffer), inks: Array.isArray(colour[0]) && new Uint32Array(MANY + 1) };
    }
    const { count, image: { data }, strong, pixels, inks } = c, points = (P.right - P.left) * (P.bottom - P.top), mid = inks ? gain[2] : 2;
    const each = w * h / points / (mid + 2) ** 2; // a point is that much, spread
    if (c.each !== each && inks) {
      c.each = each;
      for (let k = 1; k <= MANY; k++) {
        const s = Math.min(1, (k * each / gain[0]) ** gain[1]), n = Math.max(1, colour.findIndex(([at]) => at >= s)), [a, b] = [colour[n - 1], colour[n]], part = (s - a[0]) / (b[0] - a[0]);
        inks[k] = [1, 2, 3].reduce((all, i) => all | Math.round(a[i] + (b[i] - a[i]) * part) << 8 * (i - 1), 0) | Math.round(255 * Math.min(1, s * 4)) << 24;
      }
    } else if (c.each !== each) { c.each = each; for (let k = 1; k <= MANY; k++) strong[k] = Math.round(255 * Math.min(1, 0.26 * (1 - Math.exp(-k / 3.5)) + Math.log1p(k * each * gain[1]) * gain[0])); if (way) c.opaque = opaque(way, strong); }
    count.fill(0); put(count, w, h, edge); // the first place is at edge + 1: one more all around
    for (let b = 1, k = 3; b <= h; b++) {
      let i = b * edge, before = 0, here = count[i + 1 - edge] + mid * count[i + 1] + count[i + 1 + edge];
      if (inks) {
        for (let q = (b - 1) * w, end = q + w; q < end; q++) {
          i++; const after = count[i + 1 - edge] + mid * count[i + 1] + count[i + 1 + edge], v = before + mid * here + after;
          pixels[q] = inks[v > MANY ? MANY : v]; before = here; here = after;
        }
        continue;
      }
      const told = way ? c.opaque[Math.round(upAt(way, b - 1, h) * STEPS)] : strong;
      for (const end = i + w; i < end; k += 4) {
        i++; const after = count[i + 1 - edge] + 2 * count[i + 1] + count[i + 1 + edge], v = before + 2 * here + after;
        data[k] = v > MANY ? told[MANY] : told[v]; before = here; here = after;
      }
    }
    c.ink.putImageData(c.image, 0, 0);
    x.save(); x.setTransform(1, 0, 0, 1, 0, 0); if (way && way.much) shine(x, c, way, Math.round(left * real), Math.round(top * real)); x.drawImage(c.canvas, Math.round(left * real), Math.round(top * real)); x.restore();
  }
  const GAMUTS = [["Rec.709", [.64, .33, .30, .60, .15, .06], "#eceef2", 0.05], ["P3", [.68, .32, .265, .69, .15, .06], "#e0b46a", 0.05],
    ["Rec.2020", [.708, .292, .170, .797, .131, .046], "#a886d6", 0.07]];
  // CIE 1931 and 1976 (scopes.Cie). Two numbers of a colour from its X, Y and Z: the first two of these sums, each divided by the third;
  // `to`, X, Y and Z again, all as many times larger, from those two and 1; the widest space's least across and up, then its most.
  const DIAGRAMS = [{ of: [1, 0, 0, 0, 1, 0, 1, 1, 1], to: [1, 0, 0, 0, 1, 0, -1, -1, 1], box: [0.131, 0.046, 0.708, 0.797], steps: [0.2, 0.4, 0.6] },
    { of: [4, 0, 0, 0, 9, 0, 1, 15, 3], to: [9, 0, 0, 0, 4, 0, -3, -20, 12], box: [0.0556, 0.1258, 0.5566, 0.5868], steps: [0.1, 0.2, 0.3, 0.4, 0.5, 0.6] }];
  let barred = { bins: 0, inks: null }; // the colours of the histogram's bars
  const PAST = 60; // seconds of « Courbe de luminosité »
  const lightOf = (count, w, h, edge) => { // the brightness, on the PQ curve, for each column
    const { p, left, right, top, bottom } = P, across = w / (right - left);
    for (let j = top; j < bottom; j++) for (let i = j * P.w + left, column = 0; column < right - left; i++, column++) {
      const y = ((1 - p[i] - ON[i & LOOSE]) * h) | 0;
      count[((y < 0 ? 0 : y >= h ? h - 1 : y) + 1) * edge + 1 + (((column + BESIDE[i & LOOSE]) * across) | 0)]++;
    }
  };
  const channelOf = (which) => (count, w, h, edge) => { // the same of red, green or blue
    const { code, up, left, right, top, bottom } = P, { nits, told, power } = table, across = w / (right - left);
    const line = Int32Array.from(told, (v) => (Math.min(h - 1, Math.max(0, ((1 - v) * h) | 0)) + 1) * edge + 1); // of each number
    for (let j = top; j < bottom; j++) for (let i = j * P.w + left, column = 0; column < right - left; i++, column++) {
      const at = code[i * 3 + which] + OFF[i & LOOSE], to = ((column + BESIDE[i & LOOSE]) * across) | 0;
      count[(power === 1 ? line[at] : (Math.min(h - 1, ((1 - pq(nits[at] * up[i])) * h) | 0) + 1) * edge + 1) + to]++;
    }
  };
  const coloursOf = (on) => (count, cw, ch, edge) => { // how blue and how red each point is, on the CIE diagram
    const { code, y: light, left, right, top, bottom } = P, { nits, wide } = table, [ur, ug, ub, vr, vg, vb, sr, sg, sb] = both(on, XYZ);
    for (let j = top; j < bottom; j++) for (let i = j * P.w + left, end = j * P.w + right; i < end; i++) {
      if (light[i] <= DARK) continue;
      let r = nits[code[i * 3] + OFF[i & LOOSE]], g = nits[code[i * 3 + 1] + OFF[(i + 2741) & LOOSE]], b = nits[code[i * 3 + 2] + OFF[(i + 5333) & LOOSE]];
      if (!wide) { const c = r, d = g; r = OF709[0] * c + OF709[1] * d + OF709[2] * b; g = OF709[3] * c + OF709[4] * d + OF709[5] * b; b = OF709[6] * c + OF709[7] * d + OF709[8] * b; }
      const s = sr * r + sg * g + sb * b, c = ((ur * r + ug * g + ub * b) / s * cw) | 0, d = (ch - (vr * r + vg * g + vb * b) / s * ch) | 0;
      if (c >= 0 && c < cw && d >= 0 && d < ch) count[(d + 1) * edge + c + 1]++;
    }
  };
  const OWN = Float32Array.from({ length: 1025 }, (_, k) => Math.min(1020, Math.max(0, k - 2)) / 1020), PARTS = { wide: [0.2627, 0.678, 0.0593], other: [0.2126, 0.7152, 0.0722] };
  const hueOf = (over, down) => (count, w, h, edge) => { // and on the vectorscope, 1 its outer ring: by the video's own numbers
    const { code, left, right, top, bottom } = P, half = Math.min(w, h) / 2, [red, green, blue] = PARTS[table.wide ? "wide" : "other"];
    for (let j = top; j < bottom; j++) for (let i = j * P.w + left, end = j * P.w + right; i < end; i++) {
      const a = OWN[code[i * 3] + OFF[i & LOOSE]], b = OWN[code[i * 3 + 1] + OFF[(i + 2741) & LOOSE]], c = OWN[code[i * 3 + 2] + OFF[(i + 5333) & LOOSE]];
      const l = red * a + green * b + blue * c, u = (c - l) * over, v = (a - l) * down;
      if (u * u + v * v < 1) count[(((half - v * half) | 0) + 1) * edge + ((half + u * half) | 0) + 1]++;
    }
  };
  const DRAW = {
    wave: { side: "nits", draw(x, w, h) {
      const left = 66, top = 12, iw = w - left - 14, ih = h - top - 14;
      still(x, "wave", w, h, (x) => ticks(x, left, left + iw, (v) => top + ih * (1 - v), ih > 260 ? [0, 1, 10, 100, 203, 1000, 4000, 10000] : undefined));
      scatter(x, "wave", left, top, iw, ih, GREEN[0], GAIN.wave, lightOf, undefined, undefined, WAYS[own.wave]);
    } },
    parade: { side: "nits", draw(x, w, h) {
      const left = 66, top = 12, gap = 12, iw = (w - left - 14 - gap * 2) / 3, ih = h - top - 40, names = Object.keys(PARADE);
      still(x, "parade", w, h, (x) => {
        ticks(x, left, w - 14, (v) => top + ih * (1 - v));
        names.forEach((name, i) => text(x, T(name), left + i * (iw + gap) + iw / 2, top + ih + 8, "center", INK, 17, "top"));
      });
      names.forEach((name, i) => scatter(x, "parade" + i, left + i * (iw + gap), top, iw, ih, PARADE[name], GAIN.parade, channelOf(i)));
    } },
    cie: { full: true, draw(x, w, h) {
      // The spaces, as large as they can be beside their numbers, which are at the same place in all four of them.
      const kind = own.cie % 2, tinted = own.cie > 1, { of, to, box: [u0, v0, u1, v1], steps } = DIAGRAMS[kind], first = 160;
      const size = Math.min((h - 20) / (v1 - v0), (w - 14 - first) / (u1 - u0)), left = (first + w - 14 - (u0 + u1) * size) / 2, base = (h + (v0 + v1) * size) / 2;
      const X = (v) => left + v * size, Z = (v) => base - v * size, place = (a, b) => { const [p, q, s] = by(of, a, b, 1 - a - b); return [p / s, q / s]; };
      const corners = GAMUTS.map(([, p]) => [0, 2, 4].map((k) => place(p[k], p[k + 1]))), [red, green, blue] = corners[2];
      const path = (x, p) => { x.beginPath(); p.forEach(([a, b], i) => x[i ? "lineTo" : "moveTo"](X(a), Z(b))); x.closePath(); };
      // The part drawn on, a little wider than the widest space, from 0 to 1 across and up: `on`, where a colour is there from X, Y and Z,
      // the first two divided by the third; `off`, that colour again, in Rec.709's red, green and blue, from the two and 1.
      const more = 5 / size, a = u0 - more, b = v0 - more, wide = u1 - u0 + 2 * more, high = v1 - v0 + 2 * more;
      const on = both([1 / wide, 0, -a / wide, 0, 1 / high, -b / high, 0, 0, 1], of), off = both(both(both(T709, FROM), to), [wide, 0, a, 0, high, b, 0, 0, 1]);
      const colour = (c, d, cw, ch) => { const light = by(off, (c + 0.5) / cw, 1 - (d + 0.5) / ch, 1).map((k) => Math.max(k, 0)), most = Math.max(...light, 1e-4); return light.map((k) => 255 * Math.pow(k / most, 1 / 1.8)); };
      still(x, "cie", w, h, (x) => {
        x.save(); path(x, corners[2]); x.clip();
        if (tinted) { // smooth: as large as it is shown, from fewer points
          const c = document.createElement("canvas"), n = c.width = c.height = 160, ink = c.getContext("2d"), image = ink.createImageData(n, n);
          for (let i = 0; i < n * n; i++) image.data.set([...colour(i % n, (i / n) | 0, n, n), 255], i * 4);
          ink.putImageData(image, 0, 0); x.globalAlpha = 0.27; x.imageSmoothingQuality = "high"; x.drawImage(c, X(a), Z(b + high), wide * size, high * size); x.globalAlpha = 1;
        } else corners.map((p, i) => [p, GAMUTS[i][3]]).reverse().forEach(([p, fill]) => { path(x, p); x.fillStyle = `rgba(214,222,236,${fill})`; x.fill(); });
        const line = "rgba(150,158,172,.28)"; for (const v of steps) { if (v > v0 && v < v1) level(x, X(u0), X(u1), Z(v), line); if (v > u0 && v < u1) upright(x, X(v), Z(v1), Z(v0), line); }
        x.restore();
        const cross = (p, q, k, v) => p[1 - k] + (v - p[k]) / (q[k] - p[k]) * (q[1 - k] - p[1 - k]); // of the line from p to q, where that one is v
        for (const v of steps) { // each number where its line leaves the widest space
          const s = Lang.figures(v.toFixed(1)); if (v > v0 && v < v1) text(x, s, X(cross(blue, green, 1, v)) - 9, Z(v), "right", DIM, 16);
          if (v > u0 && v < u1) { const y = Z(cross(blue, red, 0, v)) + 13; if (y < h - 12) text(x, s, X(v) + 7, y, "left", DIM, 16); }
        }
      }, own.cie);
      scatter(x, "cie", X(a), Z(b + high), wide * size, high * size, colour, GAIN.cie, coloursOf(on), undefined, { name: kind, on, off });
      const parts = said && split(said), y = (i) => 72 + i * Math.min(78, (h - 150) / 2);
      still(x, "cie_over", w, h, (x) => {
        corners.map((p, i) => [p, GAMUTS[i][2]]).reverse().forEach(([p, ink], i) => { path(x, p); x.lineJoin = "round"; const much = i === 2 ? 2.2 : 2; x.strokeStyle = "rgba(0,0,0,.5)"; x.lineWidth = much + 2; x.stroke(); x.strokeStyle = ink; x.lineWidth = much; x.stroke(); });
        const [p, q] = place(0.3127, 0.329); for (const [r, ink, much] of [[4.6, "rgba(0,0,0,.8)", 3], [4, "#fff", 1.6]]) { x.beginPath(); x.arc(X(p), Z(q), r - much / 2 + 0.8, 0, 2 * Math.PI); x.strokeStyle = ink; x.lineWidth = much; x.stroke(); } // white
        GAMUTS.forEach(([name, , ink], i) => { block(x, 14, y(i) - 2, 24, 4, ink); text(x, name, 48, y(i), "left", INK, 18); });
      }, own.cie);
      GAMUTS.forEach((_, i) => text(x, parts ? percent(parts[i]) : "–", 48, y(i) + 26, "left", INK, 22));
    } },
    histogram: { side: "histogram_side", draw(x, w, h, found) {
      // Bars as wide as each other, a whole number of pixels, and so is what is between them; the scale is as long as they are.
      const bar = Math.max(1, Math.round(4 * x.s)), gap = thin(x) * x.s, room = Math.floor((w - 32) * x.s), bins = Math.floor((room + gap) / (bar + gap));
      const long = bins * (bar + gap) - gap, from_ = Math.round((w * x.s - long) / 2), left = from_ / x.s, iw = long / x.s, base = snap(x, h - 34), ih = base - 12;
      still(x, "histogram", w, h, (x) => {
        x.fillStyle = "#6b7382"; x.fillRect(left, base, iw, thin(x));
        for (const n of [0, 0.1, 1, 10, 100, 1000, 10000]) {
          const a = Math.min(left + toPQ(n) * iw, left + iw - thin(x)), s = number(n, n > 0 && n < 1 ? 1 : 0); x.fillStyle = "#6b7382"; x.fillRect(snap(x, a), base, thin(x), snap(x, 6));
          x.font = `17px ${FONT}`; text(x, s, Math.min(a, w - 14 - x.measureText(s).width / 2), base + 9, "center", INK, 17, "top");
        }
      });
      const tall = Math.round(ih * x.s), ink = (i) => heat(fromPQ((i + 0.5) / bins)).map((k) => Math.max(k, 46)); // the chip counts the film's own points, a bar's by how light they are
      const made = found && chip && chip.ok && fed === found && chip.bars(long, tall, [P.left / P.w, P.top / P.h, P.right / P.w, P.bottom / P.h], { pq: 0, hlg: 1, sdr: 2 }[table.kind] || 0,
        { bar, gap, of: String(bins), inks: barred.bins === bins ? barred.inks : (barred = { bins, inks: Uint8Array.from({ length: 4 * bins }, (_, k) => (k % 4 === 3 ? 255 : ink(k >> 2)[k % 4])) }).inks });
      if (made) { x.save(); x.setTransform(1, 0, 0, 1, 0, 0); x.drawImage(made, 0, 0, long, tall, from_, Math.round(base * x.s) - tall, long, tall); x.restore(); return; }
      if (!found || !P.full) return;
      const codes = new Uint32Array(256), count = new Float32Array(bins), { p, left: from, right: to } = P;
      for (let j = P.top; j < P.bottom; j++) for (let i = j * P.w + from, end = j * P.w + to; i < end; i++) codes[(p[i] * 255 + 0.5) | 0]++;
      for (let c = 0; c < 256; c++) if (codes[c]) { // a number stands for all that is nearest to it: spread over the bars it covers
        const from = Math.max(0, (c - 0.5) / 255 * bins), to = Math.min(bins, (c + 0.5) / 255 * bins);
        for (let b = Math.floor(from); b < to; b++) count[b] += codes[c] * (Math.min(to, b + 1) - Math.max(from, b)) / (to - from);
      }
      const times = 2.1e6 / Math.max(1, (P.right - P.left) * (P.bottom - P.top)), high = Math.log1p(Math.max(...count) * times) || 1; // as if all were counted (scopes.js)
      count.forEach((c, i) => { const v = Math.round(Math.log1p(c * times) / high * ih * x.s) / x.s; if (!v) return; x.fillStyle = `rgb(${ink(i)})`; x.fillRect((from_ + i * (bar + gap)) / x.s, base - v, bar / x.s, v); });
    } },
    time: { side: "time_side", draw: drawTime, point: pointTime },
    vector: { draw(x, w, h) {
      const cx = snap(x, w / 2), cy = snap(x, h / 2 - 2), r = snap(x, Math.min(h / 2 - 22, w / 2 - 40)), wider = table && table.kind === "sdr" ? 1.4 : 2.6; // as scopes.Vector
      const [red, green, blue] = PARTS[!table || table.wide ? "wide" : "other"], over = [wider / (1 - blue), wider / (1 - red)];
      const at = (a, b, c) => { const l = red * a + green * b + blue * c; return [(c - l) * over[0], (a - l) * over[1]]; };
      still(x, "vector", w, h, (x) => {
        x.strokeStyle = GRID; x.lineWidth = thin(x);
        for (const k of [1, 0.66, 0.33]) { x.beginPath(); x.arc(cx, cy, r * k, 0, 7); x.stroke(); }
        level(x, cx - r, cx + r, cy); upright(x, cx, cy - r, cy + r);
        const names = T("letters").split(" ");
        [[1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 1, 1], [0, 0, 1], [1, 0, 1]].forEach((c, i) => { const [u, v] = at(...c), d = Math.hypot(u, v); text(x, names[i], cx + u / d * (r + 14), cy - v / d * (r + 14), "center", INK, 17); });
      }, wider);
      const colour = (a, b, s) => { const u = (a - s / 2) / s * 2, v = (s / 2 - b) / s * 2, l = 0.62; return [l + v * 1.1, l - u * .25 - v * .45, l + u * 1.1].map((k) => 255 * Math.min(1, Math.max(0, k))); };
      scatter(x, "vector", cx - r, cy - r, 2 * r, 2 * r, colour, GAIN.vector, hueOf(...over), over);
    } },
    facts: { html: factsTable }, point: { html: pointTable },
  };
  function pointer(x, a, b, colour, size = 1) { // a mark that points left at a place of a scale, its edge white
    x.beginPath(); x.moveTo(a, b); x.lineTo(a + 14 * size, b - 9 * size); x.lineTo(a + 14 * size, b + 9 * size); x.closePath();
    x.fillStyle = colour; x.fill(); x.strokeStyle = "#fff"; x.lineWidth = 1.5; x.stroke();
  }
  function square(x, a, b, half) { // a mark: white, with black around
    for (const [colour, more] of [["#000", 1], ["#fff", 0]]) {
      const t = thin(x, 2), m = more * thin(x), l = snap(x, a - half) - m, u = snap(x, b - half) - m, s = snap(x, 2 * half) + 2 * m; x.fillStyle = colour;
      for (const [i, j, w, h] of [[l, u, s, t + 2 * m], [l, u + s - t - 2 * m, s, t + 2 * m], [l, u, t + 2 * m, s], [l + s - t - 2 * m, u, t + 2 * m, s]]) x.fillRect(i, j, w, h);
    }
  }

  // ---- « Courbe de luminosité »: the light of the video for the time it has gone on, while it is held left out: its lightest
  // point over its average, down to nothing. Their lights now are on the scale's right, above them the most and the average of
  // all that is shown. A place on it, by the mouse or a finger, tells what the light was then. One touched stays where it was.
  // In Dolby Vision, what it tells of each picture may be there in place of what is measured, or with it, one of the two as thin
  // white lines (own.curve). Its peak is worked out as ours is, its average is not (on the PQ curve, from the strongest colours:
  // « Infos HDR » has ours made the same way).
  const probe = { x: null, at: null }; // where the mouse is, or the moment touched
  // Where the light changes at once, as from one scene to another: from one picture to the next, the average goes so far on the
  // PQ curve; it did not move by half as much just before, nor comes back just after (a flash does). scopes.py turns().
  const FAR = 0.04, NEAR = 0.4, BETWEEN = 0.5; // how far; seconds just before and after; and between two of them, at least
  function turns(past, light) { // `light`: of each, its average on that curve
    const out = [], last = past.length - 1;
    for (let i = 1; i <= last; i++) {
      const when = past[i][0], before = light[i - 1], step = light[i] - before;
      if (Math.abs(step) < FAR || when - past[i - 1][0] > NEAR || (out.length && when - out[out.length - 1] < BETWEEN)) continue;
      let k = i - 1, j = i; while (k && when - past[k][0] < NEAR) k--; while (j < last && past[j][0] - when < NEAR) j++;
      if (past[j][0] - when < NEAR) break; // it is not known yet
      if (Math.abs(light[k] - before) < Math.abs(step) / 2 && Math.abs(light[j] - before) >= FAR) out.push(when);
    }
    return out;
  }
  const curveNow = () => (now.times.some((each) => each[3] !== undefined) ? own.curve : 0); // without Dolby Vision's values, what is measured
  function drawTime(x, w, h, found) {
    const left = 66, right = w - 75, top = 47, low = h - 31, ih = low - top, wide = right - left, y = (v) => top + ih * (1 - toPQ(v)), how = curveNow(), own_ = how % 2 === 1; // whether Dolby Vision's are in colour
    const past = own_ ? now.times.filter((each) => each[3] !== undefined) : now.times;
    still(x, "time", w, h, (x) => {
      ticks(x, left, right, (v) => top + ih * (1 - v)); level(x, left, right, low, "#6b7382");
      for (let s = 0; s <= PAST; s += 5) { const a = right - s / PAST * wide, long = s % 15 === 0; upright(x, a, low, low + (long ? 6 : 3), "#6b7382"); if (long) text(x, s ? `−${s} s` : "0 s", a, low + 10, "center", DIM, 14, "top"); }
    });
    const lines = own_ ? [[3, "peak"], [4, "mean"]] : [[1, "peak"], [2, "mean"]], thin_ = how < 2 ? [] : own_ ? [1, 2] : [3, 4], [PEAK, MEAN] = [lines[0][0], lines[1][0]], some = found && past.length > 0, end = some && past[past.length - 1];
    let most = end, time = 0, sum = 0;
    if (some) past.forEach((each, i) => { if (each[PEAK] > most[PEAK]) most = each; if (i) { const d = each[0] - past[i - 1][0]; time += d; sum += d * each[MEAN]; } });
    const stated = some && (said.stated || [end[3], end[4]]), light = some && (own_ ? { peak: stated[0], mean: stated[1] } : said), name_ = (name) => T(name) + (own_ ? " L1" : "");
    // Their names and lights, each at a place of its own, smaller where there is less room; at last without what is beside.
    const told = [["peak", some ? withUnit(light.peak) : "–", some ? T("time_max", nits(most[PEAK])) : "", T("time_max", number(1000))],
      ["mean", some ? withUnit(light.mean) : "–", some ? T("time_mean", Math.max(1, Math.round(Math.min(PAST, time))), nits(time > 0 ? sum / time : light.mean)) : "", T("time_mean", 60, number(100))]];
    if (some && thin_.length && (own_ || end[3] !== undefined)) told.push(["", (own_ ? [said.peak, said.mean] : stated).map(nits).join(" / "), "", ""]);
    const white = own_ ? T("curve_0") : "L1", measure = (s, size, bold) => { x.font = `${bold ? 600 : 400} ${size}px ${FONT}`; return x.measureText(s).width; };
    for (const [k, beside] of [[1, 1], [0.94, 1], [0.88, 1], [0.82, 1], [1, 0], [0.9, 0], [0.8, 0], [0.7, 0], ...(told.length > 2 ? [[0.6, 0]] : [])]) {
      const a = 17 * k, b = 19 * k, c = 15 * k, gap = (told.length > 2 ? 18 : 28) * k, room = told.map(([name, value, more, widest]) => !name ? 21 * k + measure(white, a) + 6 * k + measure(value, b, true) : 12 * k + measure(name_(name), a) + 8 * k + Math.max(measure(value, b, true), measure(withUnit(name === "peak" ? 1000 : 100), b, true)) + (beside ? 10 * k + Math.max(measure(more, c), measure(widest, c)) : 0));
      if (room.reduce((one, other) => one + other) + gap * (told.length - 1) > w - 28 && k > 0.6) continue;
      let at = 15;
      told.forEach(([name, value, more], i) => {
        const word = name ? name_(name) : white; if (name) block(x, at, 18 - 10 * k, 4 * k, 20 * k, SERIES[name]); else block(x, at, 17.5, 15 * k, 1.75, INK);
        let on = at + (name ? 12 : 21) * k; text(x, word, on, 18.5, "left", DIM, a); on += measure(word, a) + (name ? 8 : 6) * k;
        measure(value, b, true); x.textAlign = "left"; x.textBaseline = "middle"; x.fillStyle = INK; x.fillText(value, on, 18); on += x.measureText(value).width + 10 * k;
        if (beside) text(x, more, on, 19, "left", DIM, c); at += room[i] + gap;
      });
      break;
    }
    if (!some) return;
    const X = (t) => right - (end[0] - t) / PAST * wide, xs = past.map((each) => X(each[0])), ys = lines.map(([which]) => past.map((each) => y(each[which]))), last = past.length - 1;
    const area = (above, under, rgb, from, strong, foot) => { // from one line down to another, or to the foot: the lighter, the stronger
      const g = x.createLinearGradient(0, y(from), 0, low); g.addColorStop(0, `rgba(${rgb},${strong})`); g.addColorStop(1, `rgba(${rgb},${foot})`);
      x.beginPath(); xs.forEach((a, i) => x[i ? "lineTo" : "moveTo"](a, above[i]));
      if (under) for (let i = last; i >= 0; i--) x.lineTo(xs[i], under[i]); else { x.lineTo(xs[last], low); x.lineTo(xs[0], low); }
      x.closePath(); x.fillStyle = g; x.fill();
    };
    area(ys[0], ys[1], "203,132,22", 1300, 0.5, 0.14); area(ys[1], null, "74,168,224", 90, 0.62, 0.1);
    for (const when of turns(past, past.map((each) => pq(each[2])))) for (let b = top; b < low; b += 6) upright(x, X(when), b, Math.min(low, b + 2), "rgba(150,163,184,.42)");
    level(x, left, right, low, "#6b7382");
    lines.forEach(([, name], k) => { x.strokeStyle = SERIES[name]; x.lineWidth = 1.75; x.lineJoin = "round"; x.beginPath(); xs.forEach((a, i) => x[i ? "lineTo" : "moveTo"](a, ys[k][i])); x.stroke(); });
    for (const which of thin_) for (const [ink, wide_] of [["rgba(0,0,0,.55)", 3.5], [INK, 1.35]]) {
      x.strokeStyle = ink; x.lineWidth = wide_; x.lineJoin = which > 2 ? "miter" : "round"; x.beginPath(); let on = false;
      past.forEach((each, i) => { const v = each[which]; if (v !== undefined) x[on ? "lineTo" : "moveTo"](xs[i], y(v)); on = v !== undefined; }); x.stroke();
    }
    if (X(most[0]) < right - 12) { // over the lightest moment, unless it is now: a point downwards, its light beside
      const a = Math.max(left, X(most[0])), s = nits(most[PEAK]), long = 11 + measure(s, 14, true), over = a + long > right;
      const [from, to] = over ? [a - long, a + 6] : [a - 6, a + long], b = past.reduce((up, each, i) => thin_.length && each[thin_[0]] !== undefined && xs[i] >= from && xs[i] <= to ? Math.min(up, y(each[thin_[0]])) : up, y(most[PEAK])); // above the white line too
      x.fillStyle = INK; x.beginPath(); x.moveTo(a, b - 4); x.lineTo(a - 5, b - 12); x.lineTo(a + 5, b - 12); x.closePath(); x.fill();
      measure(s, 14, true); x.textAlign = over ? "right" : "left"; x.textBaseline = "middle"; x.fillText(s, over ? a - 10 : a + 10, b - 9);
    }
    // Each now at the end of its line, pointed at as on the heat map's scale; what is written, never over the other.
    let [a, b] = ys.map((each) => each[last]); if (b - a < 20) { const m = (a + b) / 2; a = m - 10; b = m + 10; }
    a = Math.min(Math.max(a, top), low - 23); b = Math.min(Math.max(b, a + 20), low - 3);
    [[1, b], [0, a]].forEach(([k, at]) => {
      const [, name] = lines[k];
      pointer(x, right + 3, ys[k][last], SERIES[name], 0.74);
      measure("", 16, true); x.textAlign = "left"; x.textBaseline = "middle"; x.fillStyle = INK; x.fillText(nits(light[name]), right + 18, at + 0.5);
    });
    // What it was at the place shown.
    let t = probe.x === null ? probe.at : end[0] - (right - Math.min(right, Math.max(left, probe.x))) / wide * PAST;
    if (t === null) return;
    if (probe.x === null && t < past[0][0]) { probe.at = null; return; } // gone with what is over
    let i = 0, j = past.length - 1; while (j - i > 1) { const m = (i + j) >> 1; if (past[m][0] < t) i = m; else j = m; }
    const one = Math.abs(past[i][0] - t) < Math.abs(past[j][0] - t) ? past[i] : past[j], place = X(one[0]); if (probe.x === null) probe.at = one[0]; else probe.seen = one[0];
    upright(x, place, top, low, "rgba(236,239,244,.55)");
    for (const [which, name] of lines) { x.beginPath(); x.arc(place, y(one[which]), 5.5, 0, 7); x.fillStyle = Page.black() ? "#000" : "#0e1014"; x.fill(); x.beginPath(); x.arc(place, y(one[which]), 4, 0, 7); x.fillStyle = SERIES[name]; x.fill(); }
    const then = [...lines.map(([which, name]) => [SERIES[name], name_(name), withUnit(one[which])]), ...thin_.filter((which) => one[which] !== undefined).map((which, i) => [INK, T(i ? "mean" : "peak") + (own_ ? "" : " L1"), withUnit(one[which])])], ago = Math.round((end[0] - one[0]) * 10) / 10;
    const width = (s, bold) => { x.font = `${bold ? 600 : 400} 16px ${FONT}`; return x.measureText(s).width; }, names = Math.max(...then.map(([, s]) => width(s))), values = Math.max(...then.map(([, , s]) => width(s, true)), width("10,000 nits", true));
    const bw = 12 + 17 + names + 12 + values + 12, bh = 34 + 23 * then.length, within = place + 14 + bw <= right, bx = within || place - 14 - bw < left - 7 ? Math.min(place + 14, w - 4 - bw) : place - 14 - bw;
    if (!within && bx > place) x.clearRect(right + 2, top - 12, w - right - 2, ih + 20); // no room on either side: over what the light is now, in its stead
    const near = past.filter((each) => X(each[0]) > bx - 6 && X(each[0]) < bx + bw + 6);
    // Where it hides the least of the lines: above, below, or between them.
    const hides = (at) => near.reduce((n, each) => n + lines.filter(([which]) => { const v = y(each[which]); return v > at - 6 && v < at + bh + 6; }).length, 0);
    const by_ = [top, low - bh - 4, (y(one[PEAK]) + y(one[MEAN]) - bh) / 2].map((v) => Math.min(low - bh - 4, Math.max(top, v))).map((v) => [hides(v), v]).reduce((a, b) => b[0] < a[0] ? b : a)[1];
    block(x, bx, by_, bw, bh, "#4a5160"); const l = snap(x, bx) + thin(x), u = snap(x, by_) + thin(x); x.fillStyle = "#171a21"; x.fillRect(l, u, snap(x, bx + bw) - thin(x) - l, snap(x, by_ + bh) - thin(x) - u);
    text(x, ago ? `−${number(ago, 1)} s` : "0 s", bx + 12, by_ + 17, "left", DIM, 15);
    then.forEach(([colour, name, value], k) => { const at = by_ + 41 + 23 * k; if (colour === INK) block(x, bx + 12, at - 1, 11, 1.75, INK); else block(x, bx + 12, at - 6, 11, 11, colour); text(x, name, bx + 29, at, "left", DIM, 16); x.font = `600 16px ${FONT}`; x.textAlign = "right"; x.fillStyle = INK; x.fillText(value, bx + bw - 12, at); });
  }
  function pointTime(c) {
    const k = zoom, place = (e) => (e.clientX - c.getBoundingClientRect().left) / k, again = () => { const its = there("time"), one = its && its.windows.find((each) => each.key === "time"); if (one && found && now.state === "ready") one(found, performance.now()); };
    c.className = "timed"; probe.x = null;
    const to = (e) => { probe.x = place(e); probe.at = null; again(); };
    c.addEventListener("pointerdown", (e) => { if (e.pointerType !== "mouse") { try { c.setPointerCapture(e.pointerId); } catch (_) { /* gone already */ } probe.was = probe.at; probe.from = e.clientX; } to(e); });
    c.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse" || probe.x !== null) to(e); });
    const leave = (e) => {
      if (probe.x === null) return;
      const again_ = e.type === "pointerup" && Math.abs(e.clientX - probe.from) < 6 && probe.was !== null && probe.was !== undefined; // touched once more: off
      probe.x = null; probe.at = e.pointerType === "mouse" || again_ ? null : probe.seen; again();
    };
    c.addEventListener("pointerup", (e) => { if (e.pointerType !== "mouse") leave(e); });
    c.addEventListener("pointercancel", (e) => { probe.x = probe.at = null; again(); }); c.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") leave(e); });
  }
  // How soon a place is bright, how much a point counts; for the parade, how many times the average is brightest, how
  // much less the others are, and how sharp a dot is.
  const GAIN = { wave: [0.2, 1.6], parade: [12, 0.6, 4], cie: [0.24, 4.7], vector: [0.2, 3.8] };
  // From where few points fall to where most do: dark, then the channel's own colour, then nearly white.
  const PARADE = {
    red: [[0, 90, 10, 16], [0.3, 168, 26, 34], [0.62, 255, 72, 72], [1, 255, 226, 216]],
    green: [[0, 6, 66, 26], [0.3, 18, 128, 54], [0.62, 62, 222, 104], [1, 222, 255, 226]],
    blue: [[0, 18, 34, 110], [0.3, 36, 72, 190], [0.62, 86, 138, 255], [1, 220, 232, 255]],
  };

  const escaped = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const badge = (b) => b ? ` <u>${b}</u>` : "";
  function factsTable(found) { // scopes.fact_rows()
    const facts = now.told.facts || {}, dovi = facts.dovi, told = [], rows = [], most = found && found.most;
    if (dovi) { // made by the box: the video itself is what its name says
      const profile = (dovi.profile || "") + (dovi.layer ? ` ${dovi.layer}` : "") + (dovi.to ? ` → ${dovi.to}` : "");
      told.push([T(dovi.made ? "converted" : "profile"), "", [dovi.made ? `Dolby Vision ${profile}`.trim() : profile, dovi.version].filter(Boolean).join(", ") || "–"]);
    }
    if (facts.mastering) told.push([T("mastering"), "", [T("range", nits(facts.mastering[0]), withUnit(facts.mastering[1])), facts.primaries].filter(Boolean).join(", ")]);
    if (dovi && dovi.active) told.push([T("active"), "L5", `${dovi.active[0]} × ${dovi.active[1]}`]);
    if (dovi && dovi.l1 && found) rows.push([T("peak"), "L1", withUnit((found.stated || [dovi.l1[2]])[0]), withUnit(found.peak)], [T("mean"), "L1", withUnit((found.stated || [0, dovi.l1[1]])[1]), withUnit(found.even)], [T("lowest"), "L1", withUnit(dovi.l1[0]), withUnit(found.low)]);
    const l6 = dovi && dovi.l6 ? "L6" : "";
    rows.push(["MaxCLL", l6, withUnit(facts.cll), withUnit(most && most[0])], ["MaxFALL", l6, withUnit(facts.fall), withUnit(most && most[1])],
      [T("p_colours"), "", facts.primaries || "–", !found ? "–" : GAMUTS[found.more > 0.001 ? 2 : found.p3 > 0.001 ? 1 : 0][0]]);
    if (!dovi) rows.push([T("out_709"), "", "", found ? percent(found.p3 + found.more) : "–"], [T("out_p3"), "", "", found ? percent(found.more) : "–"]);
    return `<table class="${told.length + rows.length > 8 ? "" : "airy"}">${told.map(([a, b, c]) => `<tr><td>${escaped(a)}${badge(b)}</td><td colspan="2">${escaped(c)}</td></tr>`).join("")}`
      + `<tr><th></th><th>${escaped(T("announced"))}</th><th>${escaped(T("measured"))}</th></tr>`
      + rows.map(([a, b, c, d]) => `<tr><td>${escaped(a)}${badge(b)}</td><td>${escaped(c)}</td><td>${escaped(d)}</td></tr>`).join("") + "</table>";
  }
  // What is under the square, as the peak is found: the strongest of the film's own points right there, in as small a block as those the peak is
  // looked for in, and how light its strongest colour is. {most, codes: on the PQ curve, rgb: in Rec.2020, far: as P.far}; null: not known yet.
  function pointed() {
    const { spot } = found; let told = null;
    if (spot && spot.at[0] === own.at[0] && spot.at[1] === own.at[1]) told = [0, 2, 4].map((k) => fromPQ((spot.data[k] * 256 + spot.data[k + 1]) / 65535));
    else if (whole.live && whole.shown && !whole.player.looking) return null; // gauge() is to tell it
    else if (!P.full) return null; // the next one will tell
    else { // the box's picture
      const [w, h] = Film.CELLS, from = (at, of, size) => Math.min(size - 1, Math.max(0, Math.round((at - 0.5 / of) * size))), to = (at, of, size) => Math.max(from(at, of, size) + 1, Math.min(size, Math.round((at + 0.5 / of) * size))); let most = -1;
      for (let j = from(own.at[1], h, P.h); j < to(own.at[1], h, P.h); j++) for (let i = from(own.at[0], w, P.w); i < to(own.at[0], w, P.w); i++) {
        const n = j * P.w + i, light = [0, 1, 2].map((k) => table.nits[P.code[n * 3 + k]] * (table.power === 1 ? 1 : P.up[n])), high = Math.max(...light); if (high > most) { most = high; told = light; }
      }
    }
    const most = Math.max(...told), rgb = table.wide ? told : by(OF709, ...told), edge = -BEYOND * most;
    return { most, codes: told.map(toPQ), rgb, far: most <= DARK || !table.wide ? 0 : least(TP3, ...rgb) < edge ? 2 : least(T709, ...rgb) < edge ? 1 : 0 };
  }
  function pointTable(found, longest = false) { // `longest`: with the most that may be written, for how large it is to be
    let place = "–", codes = "–", space = "–", colour = "0,0,0", light = "–";
    if (longest) { place = `x ${Lang.figures("0.888")} · y ${Lang.figures("0.888")}`; codes = "888 · 888 · 888"; space = GAMUTS[2][0]; light = `${nits(0.0888)}<small>${unit().trim()}</small>`; }
    else if (found && found.point) {
      const { most, rgb, far } = found.point, [cx, cy] = cieOf(rgb);
      if (brightness(rgb) > 0.005) place = `x ${Lang.figures(cx.toFixed(3))} · y ${Lang.figures(cy.toFixed(3))}`;
      codes = found.point.codes.map((v) => Math.round(64 + 876 * v)).join(" · ");
      space = brightness(rgb) > 0.005 ? GAMUTS[far][0] : "–"; colour = seen(rgb); light = `${nits(most)}<small>${unit().trim()}</small>`;
    }
    return `<div class="point"><i style="background:rgb(${colour})"></i><div><small>${escaped(T("brightness"))}</small><strong>${light}</strong></div></div>`
      + `<table class="airy"><tr><td>${escaped(T("cie_place"))}</td><td>${place}</td></tr><tr><td>${escaped(T("code_rgb"))}</td><td>${codes}</td></tr>`
      + `<tr><td>${escaped(T("space"))}</td><td>${escaped(space)}</td></tr></table>`;
  }
  function seen(rgb) { // as a standard display would show it, its lightest parts held back
    const c = by(T709, ...rgb), m = Math.max(c[0], c[1], c[2], 1e-6), f = 1.16 / (m + 42), more = m > 250 ? (m - 250) / 1500 : 0;
    return c.map((v) => GAMMA[Math.min(1024, Math.max(0, (Math.max(v, 0) * f + more) * 1024 | 0))]);
  }

  // The picture itself, in the view chosen: one point of it, one of the small picture, made larger when drawn.
  // Behind another tab or another application the page is hidden, and a browser shows no picture then. All is to be as it
  // was, and as it went on meanwhile, on the way back: the film is kept up with, and the values come from the box's
  // pictures, some a second (follow()). Not for ever, that is work for the box: `film`, `all`: how long, in milliseconds. What there is stays, in any case, until there is more.
  const away = { film: 5 * 60000, all: 10 * 60000, since: 0, back: -1e9, heard: 1e9, before: null, begun: false };
  const whole = { ok: {}, paint: null, player: null, live: false, shown: false, busy: false, next: 0, wait: 30000, need: 0, most: 3840, size: Film.SMALL, each: 1, count: 0, slow: 0, from: null, got: 0, work: 10 }; // the film itself: see given()
  const small = document.createElement("canvas"), smallInk = small.getContext("2d");
  let smallImage = null, painted = ""; // the view it was last made for
  function paint(view) {
    if (view === painted || !P.full) return;
    painted = view;
    const { w, h, n, p, far } = P;
    if (small.width !== w || small.height !== h || !smallImage) { small.width = w; small.height = h; smallImage = smallInk.createImageData(w, h); smallImage.data.fill(255); }
    const d = smallImage.data;
    if (view === "heat") for (let i = 0, k = 0; i < n; i++, k += 4) { const at = ((p[i] * 1023 + 0.5) | 0) * 3; d[k] = HEAT[at]; d[k + 1] = HEAT[at + 1]; d[k + 2] = HEAT[at + 2]; }
    else if (view === "solid") for (let i = 0, k = 0; i < n; i++, k += 4) {
      if (far[i]) { const c = far[i] === 2 ? OUT.more : OUT.p3, s = 0.45 + 0.55 * Math.min(1, p[i] / 0.5); d[k] = c[0] * s; d[k + 1] = c[1] * s; d[k + 2] = c[2] * s; }
      else d[k] = d[k + 1] = d[k + 2] = GREY[(p[i] * 1023 + 0.5) | 0];
    }
    else {
      const { r: R, g: G, b: B } = P, t = T709, dark = 1 / (FIRST - NOTHING);
      for (let i = 0, k = 0; i < n; i++, k += 4) {
        const r = t[0] * R[i] + t[1] * G[i] + t[2] * B[i], g = t[3] * R[i] + t[4] * G[i] + t[5] * B[i], b = t[6] * R[i] + t[7] * G[i] + t[8] * B[i];
        if (p[i] < NOTHING) { d[k] = d[k + 1] = d[k + 2] = 0; continue; }
        if (view === "wide" && !far[i]) { d[k] = d[k + 1] = d[k + 2] = LIGHT[(p[i] * 1023 + 0.5) | 0]; continue; }
        const m = Math.max(r, g, b, 1e-6), f = 1.16 / (m + 42) * 1024 * Math.pow(Math.min(1, (p[i] - NOTHING) * dark), 2.2), more = m > 250 ? (m - 250) / 1500 * 1024 : 0;
        d[k] = GAMMA[Math.min(1024, Math.max(0, r * f + more) | 0)]; d[k + 1] = GAMMA[Math.min(1024, Math.max(0, g * f + more) | 0)]; d[k + 2] = GAMMA[Math.min(1024, Math.max(0, b * f + more) | 0)];
      }
    }
    smallInk.putImageData(smallImage, 0, 0);
    const [[above, below], [left, right]] = P.hidden;
    smallInk.fillStyle = "#000"; // the video's own bars, and the line beside each, which has some of both
    smallInk.fillRect(0, 0, w, above); smallInk.fillRect(0, h - below, w, below); smallInk.fillRect(0, 0, left, h); smallInk.fillRect(w - right, 0, right, h);
  }
  function mark(x, u, v, s, w, other = null) { // `other`: the place of another one, told as this gives its own: its words are not put over it
    const a = u * w, b = v * w * P.h / P.w, wide = (x.font = `600 19px ${FONT}`, x.measureText(s).width), end = a + 24 + wide > w; // its words at the left near the right edge
    const place = (left) => [left ? a - 24 - wide : a - 14, b - 14, left ? a + 14 : a + 24 + wide, b + 14], over = (left) => { const p = place(left); return !!other && p[0] < other[2] && p[2] > other[0] && p[1] < other[3] && p[3] > other[1]; };
    const left = over(end) && !over(!end) && (end ? a + 24 + wide <= w : a - 24 - wide >= 0) ? !end : end;
    square(x, a, b, 12);
    x.lineWidth = 4; x.strokeStyle = "#000"; x.textAlign = left ? "right" : "left"; x.textBaseline = "middle"; x.lineJoin = "round";
    const down = !over(left) ? 0 : b < (other[1] + other[3]) / 2 ? other[1] - 12 - b : other[3] + 12 - b; // no room on either side: above it, or under
    const y = Math.max(13, Math.min(w * P.h / P.w - 13, b + down)); x.strokeText(s, a + (left ? -20 : 20), y); x.fillStyle = "#fff"; x.fillText(s, a + (left ? -20 : 20), y);
    return place(left);
  }
  function drawPicture(x, w, h, found) {
    if (!found) { block(x, 0, 0, w, h, "#000"); const t = thin(x); for (const at of [t / 2, h - t / 2]) level(x, 0, w, at); for (const at of [t / 2, w - t / 2]) upright(x, at, 0, h); return; } // where it will be
    if (!whole.shown) { paint(shown()); x.imageSmoothingEnabled = true; x.imageSmoothingQuality = "high"; x.drawImage(small, 0, 0, w, h); }
    const [a, b] = [own.at[0] * w, own.at[1] * w * P.h / P.w], point = measuring() ? [a - 14, b - 14, a + 14, b + 14] : null;
    const [u, v] = found.place || [(found.at % P.w + 0.5) / P.w, (((found.at / P.w) | 0) + 0.5) / P.h], peak = own.view === "heat" && own.peak && mark(x, u, v, `${T("peak")} ${nits(said.peak)}${unit()}`, w, point);
    if (measuring()) mark(x, own.at[0], own.at[1], said.point ? `${nits(said.point.most)}${unit()}` : "", w, peak || null);
  }
  // Ten times as much light is always as far up, down to the first colour; no light at all, which has no such place, is at the foot.
  function scale(x, w, h, found) {
    const least = SCALE[0][0], lo = Math.log(least), hi = Math.log(10000), bar = w - 40, wide = 18, foot = Math.max(14, (h - 20) * 0.05), low = h - 10;
    const at = (n) => n < least ? low - foot * toPQ(n) / FIRST : low - foot - (h - 20 - foot) * (Math.log(Math.min(n, 10000)) - lo) / (hi - lo);
    const strip = x.createLinearGradient(0, low, 0, 10), stop = (n) => Math.min(1, Math.max(0, (low - at(n)) / (h - 20)));
    strip.addColorStop(0, "#000"); strip.addColorStop(stop(fromPQ(NOTHING)), "#000");
    for (const [n, c] of SCALE) strip.addColorStop(stop(n), `rgb(${c})`);
    block(x, bar, 10, wide, h - 20, strip);
    if (found) block(x, bar, 10, wide, Math.max(0, at(found.peak) - 10), "rgba(0,0,0,0.74)"); // beyond the peak, where the picture has none: much darker
    const t = thin(x); for (const v of [bar + t / 2, bar + wide - t / 2]) upright(x, v, low - foot, low); level(x, bar, bar + wide, low - t / 2); // or that end of it would not be seen
    let last = 1e9;
    for (const n of [0, 0.1, 1, 10, 100, 400, 1000, 4000, 10000]) {
      level(x, bar - 6, bar, at(n), DIM, 1.5);
      if (n === 400 || n === 4000) { if (last - at(n) < 19 || at(n) - at(n * 2.5) < 19) continue; } // too low a scale for these too
      text(x, number(n, n > 0 && n < 1 ? 1 : 0), bar - 11, at(n), "right", INK); last = at(n);
    }
    if (found) for (const [n, colour] of [[found.mean, SERIES.mean], [found.peak, SERIES.peak]]) {
      pointer(x, bar + wide + 1, at(n), colour);
    }
  }
  function shares(x, w, h, found) {
    const its = own.solid ? OUT : SPACES;
    const bar = w - 40, wide = 18, tall = h - 20; let y = 10, low = 0, under = h - 10 - 66; // room for the names of the next ones
    if (!found) { block(x, bar, y, wide, tall, GRID); return; }
    for (const [name, v, c] of [["2020", found.more, its.more], ["P3", found.p3, its.p3], ["709", 1 - found.p3 - found.more, its.none]]) {
      const t = tall * v; block(x, bar, y, wide, Math.max(3, t - 2), `rgb(${c})`);
      under += 22; const l = Math.min(Math.max(low, y + Math.min(t / 2, 24), 18), under); text(x, name, bar - 11, l, "right", INK); low = l + 22; y += t;
    }
  }

  // ---- the modules: each is a window in a host of the shell's, laid out in there in pixels of the approved mock-up, as many times
  // smaller or larger as there is room for: nothing in it is ever cut.
  const sheets = []; // {id, kind, host, el, w, h, dots, zoom, windows: what is drawn in it at each picture, lists: those that can be open}
  const there = (kind) => sheets.find((one) => one.kind === kind);
  // What each needs to be shown whole, wide and high in those pixels, how large they are as a rule, and at least. What is written in rows
  // is as large as there is room for by itself (table_()); HIGH: how high those are on a phone.
  const NEEDS = { picture: [540, 290], facts: [453, 200], point: [453, 200] }, NEED = [453, 308], HIGH = { facts: 346, point: 252 }, USUAL = 0.84, LEAST = 0.5;
  function scaled(kind, w, h) {
    const [a, b] = NEEDS[kind] || NEED, fit = HIGH[kind] && Math.abs(h - tall(kind, w)) <= 1 ? w / 540 : Math.min(w / a, h / b); // as high as asked for, on a phone: as large as the others there
    return fit < USUAL ? Math.max(LEAST, fit) : Math.min(2, Math.max(USUAL, fit / 4)); // a very large one, as in full screen: larger too
  }
  // On a phone, how high one is that is so wide.
  const tall = (kind, w) => { const k = Math.min(0.95, w / 540); return Math.round((kind === "picture" ? (w / k - 126) * 9 / 16 + 60 : HIGH[kind] || NEED[1]) * k); };
  let windows = [], sharp = 1, zoom = 1; // of the one laid out now: what is drawn, real pixels for one of the mock-up's, and the page's for one
  const reason = document.createElement("div"); reason.className = "why"; reason.setAttribute("role", "status"); reason.innerHTML = "<b></b><span></span>"; // why there is no picture
  const element = (cls, html) => { const e = document.createElement("div"); e.className = cls; if (html) e.innerHTML = html; return e; };
  // All of it begins and ends at a whole pixel of the display, and a canvas has as many as it is shown with: none is smeared
  // over two. In the page's own pixels: `real` that of a place, `put` it there; `inner`: what the edge leaves, one of the page's pixels on each side.
  const dots = () => devicePixelRatio || 1, real = (v) => Math.round(v * zoom * dots()) / dots(), inner = (v) => v - 2 / zoom;
  const put = (e, x, y, w, h) => { Object.assign(e.style, { left: real(x) + "px", top: real(y) + "px", width: real(x + w) - real(x) + "px", height: real(y + h) - real(y) + "px" }); return e; };
  function canvas(parent, x, y, w, h, draw) {
    const c = document.createElement("canvas"), many = (v) => Math.max(1, Math.round(v * zoom * dots()));
    put(c, x, y, 0, 0); c.style.width = many(w) / dots() + "px"; c.style.height = many(h) / dots() + "px"; parent.append(c);
    c.width = Math.max(1, Math.round(many(w) * sharp / zoom / dots())); c.height = Math.max(1, Math.round(many(h) * sharp / zoom / dots()));
    const ink = c.getContext("2d"), s = ink.s = sharp, W = c.width / s, H = c.height / s;
    windows.push((found) => { ink.setTransform(s, 0, 0, s, 0, 0); ink.clearRect(0, 0, W, H); draw(ink, W, H, found); });
    return c;
  }
  const CROSS = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.500 2.500l7 7M9.500 2.500l-7 7"/></svg>';
  // The mark of a space beside its name, where the picture has the colours themselves: a triangle, as large in the largest one's as it is.
  const space = (k) => { const path = (s) => `M${11 - s / 2} 20.5h${s}L${11 - 0.08 * s} ${20.5 - 0.9 * s}z`; return `<svg class="space" viewBox="0 5.5 22 13" aria-hidden="true"><path d="${path(19)}"/><path d="${path([9.5, 14, 19][k])}"/></svg>`; };
  function pictureWindow(one, w, h) {
    const side = own.view === "image" ? 12 : 112, high = inner(h) - 57, pw = Math.min(inner(w) - side - 12, high * 16 / 9), ph = pw * 9 / 16;
    const up = 46 + Math.max(0, (high - ph) / 2), left = side + Math.max(0, (inner(w) - side - 12 - pw) / 2);
    const box = put(element("box", `<div class="top"><span class="title"><b>${escaped(T(own.view))}</b><i></i></span><span class="side now"></span></div>`), 0, 0, w, h), told = box.querySelector(".now");
    const size = box.querySelector("i"), title = size.parentNode; // how fine the picture is just now, where there is room
    one.el.append(box);
    pickKey(one, box, "view", T("p_view"), VIEWS.map((view) => T(view)), () => VIEWS.indexOf(own.view), (k) => { own.view = VIEWS[k]; return true; },
      own.view === "heat" ? [[T("p_peak"), () => own.peak, () => { own.peak = !own.peak; }]] : [],
      own.view === "wide" ? [["real", "solid"].map((name) => T(name)), () => (own.solid ? 1 : 0), (k) => { own.solid = k === 1; return true; }] : null);
    const each = own.view === "image" ? [] : own.view === "wide" ? [OUT.none, OUT.p3, OUT.more].map((c, i) => [own.solid ? `rgb(${c})` : space(i), GAMUTS[i][0], (f) => percent(split(f)[i])])
      : [[SERIES.peak, T("peak"), (f) => nits(f.peak) + unit()], [SERIES.mean, T("mean"), (f) => nits(f.mean) + unit()]];
    told.innerHTML = each.map(([c, name]) => `<span>${c[0] === "<" ? c : `<s style="background:${c}"></s>`}${escaped(name)} <b></b></span>`).join("");
    if (own.view === "wide" && w < 700) told.classList.add("tight"); // no room for the colours: they are beside the picture, on the scale
    const values = [...told.querySelectorAll("b")], plays = one.plays = playing(box, title, told); plays();
    windows.push((found, at, fresh) => { if (!fresh) return; each.forEach(([, , value], i) => { values[i].textContent = said ? value(said) : "–"; }); if (!said) return;
      const fine = quality(); if (size.textContent !== fine) size.textContent = fine;
      const over = () => told.scrollWidth > told.clientWidth || title.scrollWidth > title.clientWidth;
      if (!size.hidden && over()) size.hidden = true; if (size.hidden && !told.classList.contains("tight") && over()) told.classList.add("tight"); plays(); });
    if (own.view === "heat") canvas(box, left - side, up, side, ph, scale);
    if (own.view === "wide") canvas(box, left - side, up, side, ph, shares);
    if (whole.paint) { // the film itself is drawn under what is written over the picture
      const under = whole.paint.canvas, W = Math.round(pw * zoom * dots()), H = Math.round(ph * zoom * dots()), fine = Math.min(1, whole.most / W);
      under.width = Math.max(1, Math.round(W * fine)); under.height = Math.max(1, Math.round(H * fine)); put(under, left, up, 0, 0);
      Object.assign(under.style, { width: W / dots() + "px", height: H / dots() + "px", display: whole.shown ? "" : "none" }); box.append(under);
    }
    const c = canvas(box, left, up, pw, ph, drawPicture), k = zoom;
    c.className = "picture";
    c.addEventListener("click", (e) => { // a point to measure, the video's own bars too; the same one again: no more
      if (!found || shut) return;
      const r = c.getBoundingClientRect(), a = e.clientX - r.left, b = e.clientY - r.top, near = touch.finger ? 22 : Math.max(11, 14 * k);
      const at = [Math.min(0.9999, Math.max(0, a / r.width)), Math.min(0.9999, Math.max(0, b / r.height))];
      if (measuring() && Math.max(Math.abs(a - own.at[0] * r.width), Math.abs(b - own.at[1] * r.height)) <= near) { squared(false); return; }
      own.at = at; squared(true);
    });
    c.classList.toggle("empty", !found);
    one.middle = [left + pw / 2, up + ph / 2, pw - 32, ph - 16];
  }
  // In full screen, what plays is told above its picture as the page's bar has it, which then leaves it out (shell.css): its name, its
  // picture and its sound; the name alone where there is no more room. In the middle, or as near to it as what the window tells
  // leaves. The numbers there change all the time: the room is what they left at the longest, until the window is laid out anew.
  function playing(box, title, told) {
    const e = element("plays"), k = zoom, pad = 26 * k; let from = -Infinity, to = Infinity, fits = ""; e.hidden = true; box.firstChild.append(e);
    return () => {
      const audio = Page.part("audio"), film = Page.full() && audio && audio.film(), said = film && film.on && film.title ? [film.title, film.picture, film.sound].filter(Boolean) : [];
      if (said.length) {
        const b = box.getBoundingClientRect(), last = [...title.querySelectorAll(".pick, i")].filter((each) => !each.hidden && each.offsetWidth).pop(), first = told.firstChild;
        from = Math.max(from, last.getBoundingClientRect().right - b.left + pad); to = Math.min(to, (first ? first.getBoundingClientRect().left : b.right) - b.left - pad);
      }
      const now = said.length ? [from, to, ...said].join("|") : ""; if (now === fits) return;
      fits = now; e.hidden = !now || to - from < 110 * k;
      if (!e.hidden) {
        e.innerHTML = `<b>${escaped(said[0])}</b>` + said.slice(1).map((each) => `<em>${escaped(each)}</em>`).join(""); Object.assign(e.style, { left: 0, maxWidth: "" });
        if (e.offsetWidth > to - from) { e.querySelectorAll("em").forEach((each) => each.remove()); e.style.maxWidth = Math.floor(to - from) + "px"; }
        const wide = e.offsetWidth; e.style.left = Math.round(Math.max(from, Math.min(to - wide, (box.clientWidth - wide) / 2))) + "px";
      }
      Page.tell("named", !e.hidden);
    };
  }
  // « Point de mesure » is a module as the others: there all the time, whether there is a square on the picture or not. In a view
  // without it, the square alone, with its light, comes by a click on the picture and goes by another.
  const measuring = () => (there("point") ? own.marked : own.beside);
  function squared(on) { if (there("point")) own.marked = on; else own.beside = on; keep(); draw(true); if (on && whole.live && found) gauge(true); }
  // After a window's name, a small arrow that opens a list: what that window shows. `get` tells which of `names` it is, `set` keeps
  // another, and tells whether the window is to be laid out anew. `switches`, under a line: [name, whether it is on, what turns it].
  // `more`, between the two: what else is chosen there, [names, get, set] too. At its end, under a line: the window in full screen,
  // and back (Page.wholeItem); it is all there is where nothing is to be chosen.
  const listed = {}; // for each whether its list is open: it stays so when its window is laid out anew
  let shut = false; // whether this touch has closed one: it does nothing else
  document.addEventListener("pointerdown", () => { shut = false; }, true);
  function pickKey(one, box, of, title, names, get, set, switches = [], more = null) {
    const its = listed[of] = listed[of] || { open: false, off: null }, was = its.open;
    const key = document.createElement("button"), list = element("picks"); one.lists.push(of);
    key.type = "button"; key.className = "pick"; key.dataset.of = list.dataset.of = of; key.innerHTML = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2 4l4 4 4-4"/></svg>';
    key.title = title; key.setAttribute("aria-haspopup", "menu"); list.setAttribute("role", "menu"); list.setAttribute("aria-label", title);
    const row = (name, role, act) => { const b = document.createElement("button"); b.type = "button"; b.append(name); b.setAttribute("role", role); b.addEventListener("click", act); list.append(b); return b; }, line = () => list.append(document.createElement("hr"));
    const those = ([names, , set]) => names.map((name, k) => row(name, "menuitemradio", (e) => { // 0: by the keys
      const anew = set(k), keys = e.detail === 0; keep(); told(); turn(false, keys);
      if (anew) { lay(one); expose(); show_(one); if (keys) one.el.querySelector(`.pick[data-of=${of}]`).focus(); } draw(true);
    }));
    const all = those([names, get, set]); if (more) line();
    const others = more ? those(more) : [];
    if (switches.length) line();
    const turned = switches.map(([name, , act]) => { const b = row(name, "menuitemcheckbox", () => { act(); keep(); told(); draw(true); }); b.append(document.createElement("i")); return b; });
    if (names.length) line();
    const last = row("", "menuitem", () => { turn(false); Page.wholeItem(one.id).act(); }), rows = [...all, ...others, ...turned, last];
    const told = () => { key.setAttribute("aria-label", names.length ? title + ": " + names[get()] : title); all.forEach((b, k) => b.setAttribute("aria-checked", k === get())); others.forEach((b, k) => b.setAttribute("aria-checked", k === more[1]())); turned.forEach((b, k) => b.setAttribute("aria-checked", switches[k][1]())); };
    const beside = (e) => { if (!list.contains(e.target) && !key.contains(e.target)) { turn(false); shut = true; } };
    const keys = (e) => {
      const at = rows.indexOf(document.activeElement), way = { ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (e.key === "Escape") { e.stopPropagation(); turn(false, true); } else if (e.key === "Tab") turn(false);
      else if (way) { e.preventDefault(); e.stopPropagation(); rows[at < 0 ? (names.length ? get() : 0) : (at + way + rows.length) % rows.length].focus(); }
    };
    const turn = (on, back) => {
      its.open = on; list.hidden = !on; key.setAttribute("aria-expanded", on);
      if (its.off) its.off();
      its.off = null; if (back) key.focus();
      if (!on) return;
      last.textContent = Page.wholeItem(one.id).name;
      document.addEventListener("pointerdown", beside, true); document.addEventListener("keydown", keys, true);
      its.off = () => { document.removeEventListener("pointerdown", beside, true); document.removeEventListener("keydown", keys, true); };
      const a = box.getBoundingClientRect(), b = key.getBoundingClientRect(), most = (wanted, room) => Math.max(0, Math.min(wanted, room - 4)) + "px"; // all of it within the window
      list.classList.remove("two"); list.classList.toggle("two", rows.length > 4 && list.offsetHeight >= a.height - 12); // too high for a phone's: what else is chosen beside the first ones
      const under = b.bottom - a.top + 4, low = under + list.offsetHeight > a.height - 4; // no room under the name, as on a phone: beside it, which stays in sight
      list.style.left = most(low ? b.right - a.left + 8 : b.left - a.left - 8, a.width - list.offsetWidth); list.style.top = most(under, a.height - list.offsetHeight);
    };
    key.addEventListener("click", (e) => { turn(!its.open); if (its.open && e.detail === 0) rows[names.length ? get() : 0].focus(); });
    box.querySelector("b").append(key); box.append(list); told(); its.away = () => turn(false); turn(was);
  }
  function toolWindow(one, key, w, h) {
    const tool = DRAW[key], box = put(element("box", `<div class="top"><b>${escaped(T(key))}</b><span class="side"></span></div>`), 0, 0, w, h), side = box.querySelector(".side");
    one.el.append(box);
    const four = (of, title, name = of) => pickKey(one, box, of, T(title), [0, 1, 2, 3].map((k) => T(name + "_" + k)), () => own[of], (k) => { own[of] = k; });
    if (key === "time" && (now.told.facts || {}).dovi) { side.remove(); four("curve", "curve"); } // the scale tells how long it is
    else if (key === "cie") { side.remove(); four("cie", "diagram"); }
    else if (tool.side) side.textContent = tool.side === "nits" ? unit().trim() : T(tool.side);
    if (key === "wave") four("wave", "wave_ink");
    if (!one.lists.length) pickKey(one, box, key, Lang.t("module_menu"), [], null, null);
    if (tool.html) { table_(one, box, key, tool, side, inner(w), inner(h) - 45); return; }
    if (tool.full) canvas(box, 0, 0, inner(w), inner(h), tool.draw); else canvas(box, 0, 45, inner(w), inner(h) - 46, tool.draw);
    Object.assign(windows[windows.length - 1], { tool: true, key, last: -1e9, says: key === "time" || key === "cie" });
    if (tool.point) tool.point(box.querySelector("canvas"));
  }
  // What is written in rows, as large as its window has room for, a little apart where there is more: as for the longest numbers, so
  // that nothing moves when they change, come or go.
  function table_(one, box, key, tool, side, w, h) {
    const body = element("inner"), k = zoom, wide = real(w), much = real(h) - 4; box.append(body); let last = "", head = "", shape = "", rows = 0;
    const fits = () => {
      const all = body.lastElementChild; body.style.setProperty("--u", k + "px"); all.style.cssText = "width:max-content"; body.style.width = "max-content";
      const s = Math.min(1.1, wide / body.offsetWidth, much / body.offsetHeight); body.style.width = "";
      body.style.setProperty("--u", k * s + "px"); all.style.cssText = ""; const above = body.offsetHeight - all.offsetHeight;
      rows = Math.max(0, Math.min(1.7 * all.offsetHeight, much - above));
    };
    windows.push((found, at, fresh) => {
      if (key === "facts") { const f = now.told.facts || {}, s = `<strong>${escaped(f.name || "")}</strong>${f.size ? " · " + escaped(f.size.replace(" bits", " " + Lang.unit(2))) : ""}`; if (s !== head) side.innerHTML = head = s; }
      if (!fresh) return;
      const html = tool.html(said); if (html === last) return;
      const its = key === "point" ? "point" : html.replace(/>[^<]*/g, ">").length + Lang.now();
      if (its !== shape) { shape = its; body.innerHTML = key === "point" ? pointTable(null, true) : html; fits(); }
      body.innerHTML = last = html; body.lastElementChild.style.height = rows + "px";
      if (key === "facts" && body.scrollWidth > body.clientWidth + 1) { fits(); body.lastElementChild.style.height = rows + "px"; }
    });
  }
  // Why there is nothing: in the picture's module; what will not change by itself, in the first module there is, if that one is not.
  function reasoned(one) {
    if (!one) { reason.remove(); return; }
    const box = one.el.firstChild, k = one.zoom, [x, y, w, h] = one.middle || [one.w / k / 2, (one.h / k + 45) / 2, one.w / k - 28, one.h / k - 61];
    reason.className = one.middle ? "why" : "why over"; if (reason.parentNode !== box) box.append(reason);
    Object.assign(reason.style, { left: x * k + "px", top: y * k + "px", maxWidth: w * k + "px" });
    for (let t = 1; t > 0.55; t -= 0.09) { reason.style.setProperty("--t", t); if (reason.offsetHeight <= h * k && reason.scrollWidth <= w * k + 1) break; }
  }
  function lay(one) {
    const { kind, w, h, el } = one, on = document.activeElement, held = el.contains(on) && on.matches(":focus-visible") && on.closest("[data-of]"), nth = held && held !== on ? [...held.querySelectorAll("button")].indexOf(on) : -1; // what the keys are on
    one.dots = dots(); zoom = one.zoom = scaled(kind, w, h); sharp = zoom * (pace.light ? 1 : one.dots); windows = one.windows = []; one.lists = []; one.middle = null;
    el.textContent = ""; Object.assign(el.style, { width: w + "px", height: h + "px" });
    el.style.setProperty("--u", zoom + "px"); el.style.setProperty("--hair", Math.max(1, Math.round(zoom * dots())) / dots() + "px");
    if (kind === "picture") pictureWindow(one, w / zoom, h / zoom); else toolWindow(one, kind, w / zoom, h / zoom);
    const again = held && el.querySelectorAll(nth < 0 ? `.pick[data-of=${held.dataset.of}]` : `.picks[data-of=${held.dataset.of}] button`)[Math.max(0, nth)]; if (again) again.focus({ preventScroll: true });
  }
  function show_(one) { // just laid out: with what is known now
    const at = performance.now();
    for (const each of one.windows) { each(found, at, true); if (each.tool) each.last = at; }
  }
  function arrange() { // all of them anew
    if (!sheets.length) return;
    sheets.forEach(lay); why(now.state); expose(); draw(true);
  }
  // The shell's: which there are, where, and how large. Only those that came or changed size are laid out: it may ask for it at each move of the mouse.
  function place(items) {
    const gone = new Set(sheets), had = sheets.map(({ kind }) => kind).join();
    const all = items.map(({ id, kind, host, w, h }) => {
      const one = sheets.find((each) => each.id === id && each.kind === kind) || { el: element("hdr"), windows: [], lists: [], w: 0, h: 0 };
      gone.delete(one); if (one.el.parentNode !== host) host.append(one.el);
      one.due = one.w !== w || one.h !== h || one.dots !== dots();
      return Object.assign(one, { id, kind, host, w, h });
    });
    for (const one of gone) { for (const of of one.lists) listed[of].away(); one.el.remove(); }
    sheets.splice(0, sheets.length, ...all);
    if (!there("picture")) Page.tell("named", false);
    if (!all.length) { doze(); return; }
    wake();
    const due = all.filter((one) => one.due), other = had !== all.map(({ kind }) => kind).join(); if (!due.length && !other) return;
    due.forEach(lay); why(now.state); if (due.some((one) => one.kind === "picture")) expose();
    if (found && !said) tell(performance.now(), true);
    if (other) draw(true); else due.forEach(show_); // the square goes by what there is
    if (other && whole.live && found && !whole.player.looking) gauge();
  }
  // The picture is drawn each time, the tools by turns after it, as long as there is time before the next picture. While
  // there is no video, all of them are there with their scales alone, and why is told where the picture will be.
  let found = null;
  const LATEST = 130, RARE = 30, turn_ = () => Math.max(RARE, 0.7 * (now.told.every || 42)); // milliseconds between those of any two tools, at most; between two drawings of a tool, at least: each picture of a film, one in two of 60 a second
  let tooled = 0; // when the last one was drawn
  // The numbers written are those of one picture in all the windows, and change together: a few times a second, or nobody could
  // read them; at once when the light changes, as by another scene, and once the video is held.
  const CALM = 250;
  let said = null, resting = 0;
  function tell(at, at_once) { // whether they change now
    if (!found) { said = null; return at_once; }
    if (!at_once && said && !(measuring() && !said.point && said.of !== found) && (said.of === found || !now.told.held && at - said.when < CALM && Math.abs(toPQ(found.mean) - toPQ(said.mean)) < 0.03)) return false;
    said = { ...found, of: found, when: at, most: now.most, stated: statedNow(), point: measuring() ? pointed() : null };
    return true;
  }
  function draw(at_once) {
    if (now.told.state !== "ready") found = null;
    if (!found && !at_once) return;
    const at = performance.now(), fresh = tell(at, !!at_once);
    for (const { windows } of sheets) for (const each of windows) if (!each.tool || at_once || fresh && each.says) { each(found, at, fresh); if (each.tool) each.last = at; }
    clearTimeout(resting); if (!at_once) resting = setTimeout(() => draw(true), 350); // no other came: all that there is of this one
  }
  function drawTools(end) {
    if (!found || now.told.state !== "ready") return;
    const at = performance.now(), turn = turn_();
    for (const each of sheets.flatMap((one) => one.windows.filter((w) => w.tool && at - w.last >= turn)).sort((a, b) => a.last - b.last)) {
      const began = performance.now();
      if (began + (each.took || 0) > end && began - tooled < LATEST) break;
      each(found, at); each.last = at; tooled = performance.now(); each.took = tooled - began;
    }
    if (chip) chip.follows((now.told.every || 42) * (whole.live ? whole.each : now.told.step || 1));
  }

  // ---- from Kodi
  const WHY = { link: "w_link", wait: "w_wait", none: "w_none", restart: "w_restart", codec: "w_codec", profile: "w_profile", missing: "w_missing", failed: "w_failed" };
  const BARE = ["missing"]; // nothing will come: that is told whatever there is on the view
  function why(state) {
    if (state === "ready" && found) { reasoned(null); return; }
    swap(false); // the last picture of the film that was there
    const key = WHY[state] || "w_wait", [head, under] = reason.children;
    head.textContent = T(key); under.textContent = its(key + "_under") ? T(key + "_under") : "";
    reasoned(there("picture") || BARE.includes(state) && sheets[0]);
  }
  let shape = "";
  // What is new of the video, `data` its picture if there is one: it is measured and made ready here, then shown (show()).
  // `size`: how wide and high it is; `drawn`: whether the graphics chip has it already, in its own size (fine()).
  // `unseen`: for the numbers alone, the page is hidden.
  function hear(told, data, size = told.size, drawn = false, unseen = false) {
    const before = now.told; now.told = told;
    const facts = told.facts;
    if (told.film !== now.film) { now.film = told.film; now.times = []; now.most = [0, 0]; if (!data) found = null; }
    if (told.state !== "ready") found = null;
    now.state = told.state;
    if (told.state === "ready" && told.none) { if (++now.none > 6) { now.state = "failed"; found = null; } } else now.none = 0;
    if (data && facts) { if (!drawn && !unseen) swap(false); measured(data, size, drawn ? null : told.fix, drawn); if (!drawn && !unseen) paint(shown()); }
    return before;
  }
  // The highest of the film's own points, and their averages: in the picture made small for the numbers they are put together with those around.
  function tops(data) {
    const [w, tall] = Film.CELLS, all = 4 * w * tall; let strong = 0, at = 0;
    for (let k = 0; k < all; k += 4) { const a = data[k] * 256 + data[k + 1]; if (a > strong) { strong = a; at = k / 4; } }
    const { points } = now.told.facts, ratio = (points && points[1] ? points[0] / points[1] : 16 / 9) * 9 / 16, to = (n, of, size) => Math.min(size - 1, Math.max(0, Math.floor(((n - 0.5) * Math.min(1, of) + 0.5) * size)));
    // the blocks without anything of the bars
    const block = (n, of, size) => Math.min(size, Math.max(0, ((n - 0.5) / Math.min(1, of) + 0.5) * size)), left = Math.ceil(block(P.left / P.w, ratio, w) - 0.01), right = Math.floor(block(P.right / P.w, ratio, w) + 0.01);
    const above = Math.ceil(block(P.top / P.h, 1 / ratio, tall) - 0.01), below = Math.floor(block(P.bottom / P.h, 1 / ratio, tall) + 0.01); let fall = 0, mean = 0, even = 0, low = 65535;
    for (let j = above; j < below; j++) for (let i = left, k = all + 4 * (j * w + i); i < right; i++, k += 4) {
      const a = data[k] * 256 + data[k + 1], b = data[k + 2] * 256 + data[k + 3], c = data[k + all + 2] * 256 + data[k + all + 3];
      fall += a * a; mean += b * b; even += data[k + all] * 256 + data[k + all + 1]; if (c < low) low = c;
    }
    const many = (right - left) * (below - above);
    if (many > 0) Object.assign(found, { fall: fall / many * 1e4 / 65535 / 65535, mean: mean / many * 1e4 / 65535 / 65535, even: fromPQ(even / many / 65535), low: fromPQ(low / 65535) });
    if (fromPQ(strong / 65535) <= found.peak) return;
    found.peak = fromPQ(strong / 65535); // and where: the small picture's point there that has the most
    const x = at % w, y = (at / w) | 0, h = Film.CELLS[1]; let best = -1;
    for (let j = to(y / h, 1 / ratio, P.h); j <= to((y + 0.99) / h, 1 / ratio, P.h); j++) for (let i = to(x / w, ratio, P.w); i <= to((x + 0.99) / w, ratio, P.w); i++) { const n = j * P.w + i, most = Math.max(P.r[n], P.g[n], P.b[n]); if (most > best) { best = most; found.at = n; } }
  }
  // ---- Dolby Vision in two layers, of which this page has the first only: the box's copy, or a browser that cannot play the
  // second. The box tells what that adds to each brightness, scene after scene (secondlayer.py): it is added here.
  const layer = { number: 0, scenes: [], light: null, since: null, asked: false };
  const lights = (told) => told.map(([at, words]) => {
    const all = atob(words), light = new Float32Array(256); for (let k = 0; k < 256; k++) light[k] = ((all.charCodeAt(2 * k) | all.charCodeAt(2 * k + 1) << 8) << 16 >> 16) / 8192;
    return [at, light];
  });
  const lightAt = (at) => { let light = null; if (at !== undefined) for (const [from, one] of layer.scenes) if (from < at + 0.02) light = one; return light; }; // at that time of the film
  function shine(light) { // for the next picture the graphics chip has
    if (light === layer.light) return;
    layer.light = light; if (whole.paint) whole.paint.layer(light); if (chip) chip.layer(light);
  }
  function layers(told) { // whether it is wanted, and what came
    const { dovi, curve } = told.facts || {}, one = !!(told.state === "ready" && dovi && dovi.whole && curve === "pq") && !(whole.live && whole.player.joined && !document.hidden), at = performance.now();
    layer.since = one ? layer.since || (document.hidden ? at - 3001 : at) : null;
    const asked = one && at - layer.since > 3000; // else it is but beginning to play both
    if (told.lights) { layer.number = told.lights[0]; layer.scenes = lights(told.lights[1]); }
    const again = !!told.lights && !!clock.held; // the picture it is held at was drawn without it
    if (asked !== layer.asked || told.lights) reader.postMessage({ light: asked ? layer.number : null, again: again && !whole.live });
    layer.asked = asked; if (!one) { layer.scenes = []; layer.number = 0; shine(null); } else if (again && whole.live) frame();
  }
  function brighter(data, each, fix, light) { // the same for a picture whose numbers are all worked out here
    const [f0, f1, f2, f3, f4, f5, f6, f7, f8, f9 = 0] = fix || [1, 0, 0, 0, 1, 0, 0, 0, 1], all = new Uint8ClampedArray(data.buffer, data.byteOffset, data.length), more = light.map((v) => 255 * v);
    for (let k = 0; k < data.length; k += each) {
      const b = data[k], g = data[k + 1], r = data[k + 2], y = 0.2627 * (f0 * r + f1 * g + f2 * b) + 0.678 * (f3 * r + f4 * g + f5 * b) + 0.0593 * (f6 * r + f7 * g + f8 * b) + 255 * f9, v = more[Math.max(0, Math.min(255, Math.round(y)))];
      all[k] = b + v; all[k + 1] = g + v; all[k + 2] = r + v;
    }
  }
  // The peak and the average Dolby Vision tells of the picture shown, its level 1; null if there is none.
  const statedNow = () => { const { l1 } = (now.told.facts || {}).dovi || {}; return l1 ? [l1[2], l1[1]] : null; };
  function measured(data, size, fix, drawn) {
    const { told } = now;
    if (!drawn) { const light = lightAt(told.seen); shine(null); if (light) brighter(data, data.length / size[0] / size[1], fix, light); }
    found = data.tops && chip && chip.ok ? counted(data, size, told.facts, told.film) : measure(data, size, told.facts, fix, told.film); if (data.tops && P.full) tops(data.tops); if (data.spot) found.spot = data.spot;
    if (drawn) fed = fed === data ? found : null; else if (charted()) { chip.copy(data, size, fix); fed = found; }
    const real = performance.now() / 1000, stated = statedNow() || [];
    now.most = [Math.max(now.most[0], found.peak), Math.max(now.most[1], found.fall)];
    if (told.held && now.times.length) { now.real = null; Object.assign(now.times[now.times.length - 1], { 1: found.peak, 2: found.mean, 3: stated[0], 4: stated[1] }); return; } // the one it is held at
    now.gone = (now.gone || 0) + (now.real ? Math.min(1, real - now.real) : 0.04); now.real = real;
    const last = now.times[now.times.length - 1], at = now.gone;
    if (last && at - last[0] < 0.03) last[1] = Math.max(last[1], found.peak); else now.times.push([at, found.peak, found.mean, ...stated]);
    while (now.times[0][0] < at - PAST) now.times.shift();
  }
  // One of the box's, still a picture of the browser's: the graphics chip draws it, as it does the film itself.
  async function fine(told, image) {
    const before = now.told, { paint: glass } = whole, { points } = told.facts || {}, as = points && points[1] ? points[0] / points[1] : 0;
    try {
      if (glass.lost) { reader.postMessage({ fine: false }); JPEGS.most = 1; if (!pace.less) give(1); }
      shine(lightAt(told.seen));
      if (whole.live || !told.facts || !glass.take(image, told.fix, as)) return null;
      const charts = charted(); if (charts) chip.film(image, told.fix, as);
      const size = told.size[0] > whole.size[0] ? whole.size : told.size, data = await glass.read(size);
      if (!data || whole.live) return null;
      const began = performance.now(); if (charts) fed = data; hear(told, data, size, true);
      if (size === Film.SMALL) whole.work += 0.05 * (performance.now() - began - whole.work);
      if (whole.work > 16) { whole.size = HALF; whole.work = 0; } // fewer points for the numbers: the picture stays as it is
      return { before, on: () => { swap(true); expose(); } };
    } finally { image.close(); }
  }
  function show(told, before, fresh) {
    const { facts } = told, ready = now.state === "ready" && !!found;
    why(now.state);
    const kind = [ready, BARE.includes(now.state), !!(facts && facts.dovi)].join(); // what the modules' own parts go by
    if (kind !== shape) { shape = kind; arrange(); told_(); } else if (fresh || JSON.stringify(facts) !== JSON.stringify(before.facts)) draw();
  }

  // The pictures come in a worker of the browser's: what is drawn here does not hold them up. A few at most wait here. One
  // told as Lesser (filters.py) does, or as a JPEG, is given back its numbers a point, or stays a picture of the browser's
  // (`fine`: whether it can draw those). Smaller ones are asked for two at a time: a network far away would else hold them up, however little there is in them. While the page has the film itself
  // (`film`), it is only told how that goes.
  function comes() {
    const who = Math.random().toString(36).slice(2, 10), board = typeof OffscreenCanvas === "undefined" ? null : new OffscreenCanvas(16, 16);
    const ink = board && board.getContext("2d", { willReadFrequently: true }), jpeg = !!ink && typeof createImageBitmap === "function";
    let going = false, url = "", less = 2, film = false, fine = false, away = false, light = null, waiting = 0, lost = 0, wakes = []; // light: see layers()
    let last = 0, newest = 0, order = Promise.resolve(), ended = 0, bytes = 0, busy = 0, many = 0; // the last asked for, the last had; what came in how much time
    const naps = [], sleep = (ms) => new Promise((done) => { naps.push(done); setTimeout(() => { if (naps.includes(done)) naps.splice(naps.indexOf(done), 1); done(); }, ms); });
    postMessage({ jpeg });
    onmessage = ({ data }) => {
      if ("going" in data) going = data.going;
      if ("url" in data) url = data.url;
      if ("less" in data) less = data.less;
      if ("film" in data) film = data.film;
      if ("fine" in data) fine = data.fine;
      if ("away" in data) { away = data.away; if (!away) { lost = 0; for (const wake of naps.splice(0)) wake(); } } // the page is hidden: some pictures a second, for the numbers alone
      if ("light" in data) light = data.light;
      if (data.again) last = newest = 0;
      if (data.had) waiting--;
      for (const wake of wakes.splice(0)) wake();
    };
    const apart = (n) => (jpeg ? [1, 1, 1, 1, 1, 2, 4] : [1, 1, 1, 1, 2, 4, 4])[n]; // web.py GIVEN, PLAIN
    const whole = (told, w, h) => {
      const all = new Uint8ClampedArray(w * h * 3), cw = (w + 1) >> 1, blue = w * h, red = blue + cw * ((h + 1) >> 1);
      for (let y = 0, i = 0, k = 0; y < h; y++) {
        const line = (y >> 1) * cw;
        for (let x = 0; x < w; x++, i++, k += 3) {
          const l = told[i], at = line + (x >> 1), b = told[blue + at] - 128, r = told[red + at] - 128;
          all[k] = l + 1.772 * b; all[k + 1] = l - 0.344136 * b - 0.714136 * r; all[k + 2] = l + 1.402 * r;
        }
      }
      return new Uint8Array(all.buffer);
    };
    const opened = async (data, w, h) => {
      const image = await createImageBitmap(new Blob([data], { type: "image/jpeg" }), { colorSpaceConversion: "none", premultiplyAlpha: "none" });
      if (fine && !away) return image;
      if (board.width !== w || board.height !== h) { board.width = w; board.height = h; }
      ink.drawImage(image, 0, 0); image.close();
      const all = new Uint8Array(ink.getImageData(0, 0, w, h).data.buffer);
      for (let k = 0; k < all.length; k += 4) { const red = all[k]; all[k] = all[k + 2]; all[k + 2] = red; }
      return all;
    };
    const ask = async (second) => {
      for (;;) {
        if (!going || waiting > 3 || second && (film || away || !jpeg && less < 2)) { await new Promise((done) => { wakes.push(done); }); continue; }
        const stop = new AbortController(), timer = setTimeout(() => stop.abort(), 5000), sent = performance.now(), unseen = away, asked = unseen ? Math.max(less, jpeg ? 1 : 3) : less, alone = film && !unseen, after = last;
        const before = order; let wait = 0, done; order = new Promise((end) => { done = end; });
        if (!alone) last += apart(asked);
        try {
          const answer = await fetch(`${url}?after=${after}&less=${asked}&who=${who}${jpeg ? "&jpeg=1" : ""}${alone ? "&film=1" : ""}${unseen ? "&away=1" : ""}${light === null ? "" : "&light=" + light}`, { cache: "no-store", signal: stop.signal });
          const head = performance.now();
          if (!answer.ok) throw new Error(String(answer.status));
          const all = new Uint8Array(await answer.arrayBuffer()), came = performance.now();
          const size = new DataView(all.buffer).getUint32(0, true), told = JSON.parse(new TextDecoder().decode(all.subarray(4, 4 + size)));
          let data = all.length > 4 + size ? all.subarray(4 + size) : null;
          if (data) { busy = 0.9 * busy + came - Math.max(head, ended); bytes = 0.9 * bytes + all.length; many = 0.9 * many + 1; }
          ended = came;
          if (data && told.form === "420") data = whole(data, ...told.size); else if (data && told.form === "jpeg") data = await opened(data, ...told.size);
          await before;
          lost = 0;
          if (data && told.number <= newest && told.number > newest - 8) data = null; // had already
          else if (data) {
            const missed = newest && told.number > newest ? told.number - newest - apart(asked) : 0;
            if (told.number > last || told.number < after - 8) last = told.number;
            newest = told.number; told.missed = Math.max(0, missed);
          } else if (!alone) last = newest;
          if (data && unseen) wait = 90;
          if (data) waiting++; else if (!alone) wait = told.state === "ready" ? 20 : 400; else if (told.state !== "ready") wait = 200;
          const image = data && data.close ? data : null;
          postMessage({ told, data: image ? null : data, image, asked, alone, unseen, took: came - sent - (told.wait || 0), came: performance.timeOrigin + came, clocked: [performance.timeOrigin + head, Math.max(0, head - sent - (told.wait || 0))],
            bytes: all.length, speed: busy > 0 ? bytes * 8 / busy / 1000 : 0, sure: many > 2 && (bytes / many > 40000 || busy / many > 3) }, data ? [image || data.buffer] : []);
        } catch (e) {
          await before; last = newest;
          if (stop.signal.aborted && going) { bytes = busy = many = 0; postMessage({ slow: true, asked }); wait = 100; } else { wait = 1000; if (!second) postMessage({ lost: ++lost }); }
        } finally { clearTimeout(timer); done(); }
        if (wait) await sleep(wait);
      }
    };
    ask(false); ask(true);
  }

  // ---- the film's own pace. Each picture is told with the moment it was shown, and how far apart those of the film are: they
  // are shown here as far apart, a little later, so that one that took longer to come is still there in time.
  const flow = { waiting: [], wake: null, time: 0, every: 0, late: [], behind: null, ready: 16 }; // behind: how much later, ready: what one takes to be made ready
  function due(told, came) {
    if (!told.every || Math.abs(told.every / flow.every - 1) > 0.05) flow.time = 0; // another pace
    flow.every = told.every;
    if (!told.every) return 0; // this box does not tell, or not yet: at once
    const count = Math.round((told.at - flow.time) / told.every), likely = flow.time + count * told.every;
    if (!flow.time || count < 1 || count > 15) { flow.time = told.at; flow.late = []; flow.behind = null; } else flow.time = likely + 0.1 * (told.at - likely);
    flow.late.push(came - flow.time); if (flow.late.length > 72) flow.late.shift();
    const late = [...flow.late].sort((a, b) => a - b), least = late[0], most = Math.min(least + 250, late[Math.floor(late.length * 0.96)]) + flow.ready + 6;
    // Sooner again bit by bit, but for once at the start: the first ones take longer.
    flow.behind = flow.behind === null || most > flow.behind || late.length === 36 ? most : flow.behind - Math.min(0.1, (flow.behind - most) * 0.02);
    if (late.length === 36) flow.late.splice(0, 12);
    return flow.time + flow.behind;
  }
  // What a device or a network cannot follow is asked for with less in it (web.py GIVEN), and only then less often. More
  // again once there is time for it.
  // `raw`: how many of them are told as they are, whatever is in the picture; `most`: the first this device can have;
  // `points`: how much work each is, beside the others.
  const JPEGS = { raw: 0, most: 0, bytes: [130000, 95000, 75000, 34000, 18000, 18000, 13000], step: [1, 1, 1, 1, 1, 2, 4], points: [1.1, 1, 1, 0.62, 0.48, 0.48, 0.4] };
  const PLAIN = { raw: 2, most: 0, bytes: [1555200, 777600, 388800, 194400, 194400, 194400, 194400], step: [1, 1, 1, 1, 2, 4, 4], points: [1, 1, 0.26, 0.26, 0.26, 0.26, 0.26] };
  const pace = { less: 2, light: false, kinds: JPEGS, seen: [], calm: 0, wait: 4000, raised: -1e9, first: 0, speed: 0, sure: false }, LOOKS = 48;
  const middle = (all) => [...all].sort((a, b) => a - b)[all.length >> 1];
  function give(less, light = pace.light) {
    Object.assign(pace, { less, seen: [], calm: performance.now() }); reader.postMessage({ less });
    if (light !== pace.light) { pace.light = light; arrange(); } // fewer points in all of them
  }
  function paced(one, drew, every) { // `every`: milliseconds between two of the film's
    if (one.asked !== pace.less) return; // still one of those before
    const { less, seen, kinds } = pace, at = performance.now(), { speed, sure } = one, { raw } = kinds;
    seen.push({ took: one.took, drew, bytes: one.bytes, missed: one.told.missed || 0 });
    Object.assign(pace, { speed, sure, first: pace.first || at });
    const last = kinds.bytes.length - 1, much = middle(seen.map((s) => s.bytes)) / kinds.bytes[less], room = every * kinds.step[less];
    const takes = (l) => kinds.bytes[l] * (l >= raw && less >= raw ? much : 1) * 8 / 1000 / (every * kinds.step[l]); // millions of bits a second
    const fits = (l, part) => sure ? takes(l) < part * speed : takes(l) < 0.7 * takes(less);
    const lower = () => { let l = less + 1; while (l < last && !fits(l, 0.75)) l++; return Math.min(last, l); };
    if (at - pace.raised < 8000 && less < last && seen.length > 1 && seen.slice(-2).every((s) => s.took > 3 * room + 60)) { // far too long: at once
      pace.wait = Math.min(300000, pace.wait * 3); give(lower()); return;
    }
    if (at - pace.first < 1500 && one.took < 1000) return; // the very first ones take longer
    if (less < last && seen.length > 1 && seen.length < LOOKS && seen.slice(-2).every((s) => s.took > 3 * room + 60) && !fits(less, 1)) { give(lower()); return; }
    const missed = seen.filter((s) => s.missed).length; // half of them do not come in time: sooner, too
    if (seen.length < LOOKS && (seen.length < 10 || missed < 0.5 * seen.length)) return;
    const own_ = middle(seen.map((s) => s.drew)) / room, slow = own_ > (pace.light ? 0.95 : 0.8), late = missed > seen.length * 0.2;
    seen.splice(0, 8);
    const work = (l) => own_ * kinds.points[l] / kinds.points[less] * kinds.step[less] / kinds.step[l]; // parts of the time there is
    if ((late || slow || sure && takes(less) > 0.95 * speed) && less < last) {
      if (at - pace.raised < 8000) pace.wait = Math.min(300000, pace.wait * 3); // it was too much again: longer before the next time
      let down = late || !slow ? lower() : less;
      if (slow) while (down < last && work(down) > 0.75) down++;
      give(down, pace.light || slow); return;
    }
    let up = less;
    while (up > kinds.most && work(up - 1) < 0.7 && (up > raw || sure) && (sure ? takes(up - 1) < 0.6 * speed : up === less)) up--;
    if (up === less) pace.calm = at; else if (at - pace.calm > pace.wait) { pace.raised = at; give(up, pace.light && up > 1); }
  }

  // ---- the film itself, in its own size, where this browser plays it (film.js) and the box can give it: each of its pictures is
  // coloured by the graphics chip, and measured from a small one, as those of the box. Until then, and wherever the
  // network is too slow for it, those of the box are shown.
  const PROBE = [[0,0,0],[16,16,16],[40,40,40],[72,72,72],[110,110,110],[150,150,150],[200,200,200],[255,255,255],[200,40,40],[40,200,40],[40,40,200],[200,200,40],[40,200,200],[200,40,200],[230,120,30],[30,120,230],[120,60,60],[60,120,60],[60,60,120],[120,110,60],[60,120,110],[110,60,120],[150,90,70],[70,90,150],[130,130,130],[90,90,90],[56,56,56],[28,28,28],[10,10,10],[180,180,180],[228,228,228],[4,4,4]];
  const PROBES = { hevc: ["probe.mp4", "hvc1.2.4.L63.90"], avc: ["probe264.mp4", "avc1.64001E"] }; // a browser may play one of them and not the other
  const HALF = [Film.SMALL[0] / 2, Film.SMALL[1] / 2];
  const clock = { list: [], since: -1e9, held: false, at: null }; // the film's time, by how long each answer took
  const offset = () => clock.list.reduce((a, b) => b[0] < a[0] ? b : a)[1];
  function timed(told, [came, took]) {
    const at = performance.now();
    if (told.clock === undefined) { clock.list = []; clock.at = null; return; }
    if (told.still) { if (!clock.held || Math.abs(told.clock - clock.at) > 0.02) clock.since = at; clock.list = []; } else {
      const off = told.clock - (came - performance.timeOrigin - took / 2) / 1000;
      if (clock.list.length && Math.abs(off - offset()) > 0.12 + took / 2000) { clock.list = []; clock.since = at; }
      clock.list.push([took, off]); if (clock.list.length > 12) clock.list.shift();
    }
    clock.held = !!told.still; clock.at = told.clock;
  }
  const time = () => { const one = peeked(); return one ? { at: one.at, held: true, since: performance.now() - one.since } : told_time(); };
  const told_time = () => clock.at === null ? null : { at: clock.held ? clock.at : offset() + performance.now() / 1000, held: clock.held, since: performance.now() - clock.since };
  function given(told) { // whether to begin, or to stop
    if (told.state === "ready" && !told.whole && whole.player && told.film === now.film && performance.now() - away.back < 3000) return; // where the film is comes a moment later
    const { player } = whole, can = told.state === "ready" && told.whole && told.facts, kind = told.whole, film = told.film + "." + told.which;
    if (film !== whole.film) Object.assign(whole, { film, next: 0, wait: 30000, need: 0, slow: 0 });
    if (player && (!can || film !== whole.playing)) { player.close(); quit(); }
    // Dolby Vision's second layer with it, where what is shown has it in. Kodi may tell that after the page has begun the film.
    const both = !!(kind === "hevc" && told.facts && told.facts.dovi && told.facts.dovi.whole);
    if (!whole.player || both === whole.both) whole.other = null; else if (whole.other === null) whole.other = performance.now();
    else if (performance.now() - whole.other > 1000) { whole.player.close(); quit(); }
    if (document.hidden) return; // it is not begun, then
    if (kind && PROBES[kind] && whole.ok[kind] === undefined && !whole.player) { // the first of its kind
      whole.ok[kind] = false;
      Film.can(whole.paint, ...PROBES[kind], PROBE).then((no) => { whole.ok[kind] = typeof no === "number"; whole.low = { ...whole.low, [kind]: no }; if (!whole.ok[kind]) console.info(`not the film itself, in ${kind}: ${no}`); });
    }
    if (whole.player && whole.player.waiting) whole.began = performance.now(); // for the box, or the film's time: not the network's fault
    if (whole.player && !whole.live && !whole.thin && performance.now() - whole.began > 1500) { whole.thin = true; reader.postMessage({ less: Math.max(5, pace.less) }); } // it has to come first
    if (whole.player || !can || !whole.ok[kind] || whole.paint.lost || clock.at === null || performance.now() < whole.next) return;
    if (whole.need && pace.sure && pace.speed < 1.4 * whole.need) return;
    whole.playing = film; whole.began = performance.now(); whole.thin = false;
    if (pace.less < 2) reader.postMessage({ less: 2 }); // the network is for the film
    const two = both && (whole.join = whole.join && !whole.join.lost ? whole.join : Layers.joiner());
    whole.both = both;
    whole.paint.low = whole.low[kind]; if (two) Object.assign(two, { base: Film.lift(whole.low[kind]), most: whole.most, why: "", count: 0 });
    whole.player = Film.play({ url: new URL("picture/film", location.href).href, time, told: goes, picture: frame, join: two || null });
  }
  function quit() { whole.player = null; whole.live = false; reader.postMessage({ film: false, less: pace.less }); }
  function lost() { // the graphics card was taken away: the box's pictures from here on, the one there now at once
    if (whole.player) { whole.player.close(); quit(); }
    swap(false); reader.postMessage({ fine: false, again: true }); JPEGS.most = 1; if (!pace.less) give(1);
  }
  function goes(what, why_) {
    const at = performance.now(), { player } = whole;
    if (what === "live") { whole.live = true; whole.since = at; Object.assign(whole, { got: 0, from: null }); reader.postMessage({ film: true }); drop(); frame(); return; }
    if (what === "waits") { whole.live = false; whole.began = at; whole.thin = false; reader.postMessage({ film: false, less: Math.max(2, pace.less) }); return; }
    if (whole.live && at - whole.since > 60000) whole.wait = 30000;
    if (player) whole.need = player.stats.need;
    whole.next = what === "never" ? Infinity : at + whole.wait; whole.wait = Math.min(300000, whole.wait * 2);
    whole.why = what + (why_ ? ": " + (why_.speed !== undefined ? Math.round(why_.speed) + " of " + whole.need : why_) : ""); console.info("film: " + whole.why);
    quit();
  }
  function frame(at) { // another picture of the film
    if (!whole.live || whole.player.looking || at !== undefined && strip.peek && Math.abs(at - whole.player.base - strip.peek.at) * 1000 > 0.6 * strip.every) return; // not one it only goes by
    const { player } = whole, its = at !== undefined ? at - player.base : player.at !== null ? player.at : (time() || {}).at;
    shine(player.joined ? null : lightAt(its));
    if (!whole.paint.take(whole.player.source)) return;
    swap(true); seenNow(its); expose(); whole.count++;
    clearTimeout(whole.later);
    if (whole.count % whole.each === 0 || !found) gauge(); else later(160); // the one it stops at
    if (at === undefined) return;
    if (whole.from === null || at < whole.from || clock.held) { whole.from = at; whole.got = 0; return; }
    whole.got++;
    if (at - whole.from < 4) return;
    const part = whole.got * whole.player.stats.every / 1000 / (at - whole.from); whole.from = at; whole.got = 0;
    if (part > 0.75) { whole.slow = 0; return; }
    if (++whole.slow < 2) return; // this device does not follow: fewer points, then the box's pictures
    whole.slow = 0;
    if (whole.most > 1920) { whole.most = 1920; if (whole.join) whole.join.most = 1920; arrange(); } else { whole.next = Infinity; whole.player.close(); quit(); }
  }
  const barsNow = () => { const [[above, below], [left, right]] = edged && edged.sure && edged.dirty ? edged.sure : [[0, 0], [0, 0]]; return [above, below, left, right]; };
  function expose() {
    if (!whole.shown || !now.told.facts || !there("picture")) return;
    const how = [SHOWN[shown()], now.told.facts.curve, barsNow()];
    if (strip.shows === null || !whole.paint.again(strip.shows, ...how)) whole.paint.show(...how);
  }
  const own_ = () => [1, 0, 0, 0, 1, 0, 0, 0, 1, ...Film.lift(whole.paint.low)]; // what sets the film's own numbers right, for the graphics chip
  const later = (wait) => { clearTimeout(whole.later); whole.later = setTimeout(gauge, wait); };
  async function gauge(anew = false) { // its numbers; `anew`: another place of the same picture is asked for
    if (whole.busy) { if (anew) whole.again = true; else later(160); return; } // unless another picture comes, it is the one it stops at
    if (!sheets.length || !whole.player) return;
    if (whole.player.looking) { whole.asked = true; return; } // once it is back: seek()
    whole.busy = true;
    try {
      const charts = charted(); if (charts) chip.film(whole.player.source, own_());
      const data = await whole.paint.read(whole.size, now.told.facts && now.told.facts.curve, measuring() ? own.at : null);
      if (!data && whole.shown && !whole.paint.lost) later(20); // the box's last picture is still being read
      if (!data || !whole.shown || now.told.state !== "ready" || !now.told.facts) return;
      const began = performance.now(), every = (whole.player && whole.player.stats.every) || 42;
      if (charts) fed = data; measured(data, whole.size, null, true); show(now.told, now.told, true);
      const took = performance.now() - began; whole.cost = whole.cost ? whole.cost + 0.1 * (took - whole.cost) : took;
      if (whole.cost > 24 && whole.size !== HALF) { whole.size = HALF; whole.cost /= 3; }
      whole.each = Math.max(1, Math.ceil(whole.cost / (0.5 * every)));
      await sleep(0); drawTools(began + every * Math.max(0.6, whole.each - 0.5));
    } catch (e) { console.error(e); } finally { whole.busy = false; if (whole.again) { whole.again = false; gauge(); } }
  }
  // Who gives the picture: the film itself, or the box's copy of it.
  function swap(shown) {
    if (shown === whole.shown) return;
    whole.shown = shown; if (whole.paint) whole.paint.canvas.style.display = shown ? "" : "none";
  }
  const quality = () => { const [w, h] = whole.shown && whole.player && whole.player.stats.size || now.told.size || [0, 0]; return w ? `${w} × ${h}` : ""; };

  const at_ = (time) => new Promise((done) => { const on = () => { if (performance.now() >= time - 4) done(); else requestAnimationFrame(on); }; on(); });
  async function play() {
    for (;;) {
      if (!flow.waiting.length) { await new Promise((done) => { flow.wake = done; }); continue; }
      const one = flow.waiting.shift(), { told, data, image, time } = one, every = told.every ? told.every * told.step : 42;
      reader.postMessage({ had: true });
      if (time && flow.waiting.length && performance.now() > time + every) { if (image) image.close(); continue; } // too late: the next one is there
      try {
        const began = performance.now(), large = image && await fine(told, image);
        if (image && !large) continue;
        const before = large ? large.before : hear(told, data), made = performance.now() - began;
        flow.ready += 0.1 * (made - flow.ready);
        if (time) await at_(time);
        const shown = performance.now(); if (large && !whole.live) large.on(); show(told, before, true); if (!whole.live) { seenNow(timeOf(told)); if (large) expose(); }
        const drew = made + performance.now() - shown;
        await sleep(0); // the browser shows it first
        drawTools((time || shown) + every - flow.ready - 6);
        paced(one, drew, told.every || 42);
      } catch (e) { console.error(e); }
    }
  }
  let reader = null; // the worker
  function heard_({ data: heard }) {
    const { told, came, lost } = heard, data = heard.data || heard.image;
    if ("jpeg" in heard) {
      pace.kinds = heard.jpeg ? JPEGS : PLAIN;
      if (whole.paint) reader.postMessage({ fine: true }); else JPEGS.most = 1;
      return;
    }
    if (!life.on) { if (data) reader.postMessage({ had: true }); if (heard.image) heard.image.close(); return; } // asked for before all that stopped
    if (heard.slow) { if (heard.asked === pace.less && pace.less < 6) give(Math.min(6, pace.less + 2)); return; }
    if (lost) {
      if (lost > 2) { if (whole.player) { whole.player.close(); quit(); } drop(); now.told = { state: "link" }; found = null; now.state = "link"; shape = ""; arrange(); }
      return;
    }
    if (performance.now() - away.heard > 2000) away.back = performance.now(); // a tablet's browser is put to sleep, and wakes hidden
    away.heard = performance.now();
    if (told.state === "wait" && now.told.state === "ready" && performance.now() - away.back < 3000) { if (data) reader.postMessage({ had: true }); return; } // it was left alone for a while: it is told anew what plays
    if (document.hidden && away.since) {
      const gone = performance.now() - away.since;
      if (gone > away.film && whole.player) { whole.player.close(); quit(); }
      if (gone > away.all) { if (data) reader.postMessage({ had: true }); reader.postMessage({ going: false }); return; }
    }
    timed(told, heard.clocked); given(told); layers(told);
    if (heard.unseen || document.hidden) {
      if (data) reader.postMessage({ had: true });
      if (heard.image) heard.image.close();
      const { dovi, curve } = told.facts || {}, poor = !!dovi && dovi.whole && curve === "pq" && !lightAt(told.seen); // half of it: not to be told of
      try { hear(told, heard.image || poor ? null : heard.data, told.size, false, true); if (!document.hidden && !away.before) show(told, told, true); } catch (e) { console.error(e); }
      return;
    }
    if (told.state !== "ready" || !told.facts) drop();
    if (data && whole.live) { reader.postMessage({ had: true }); if (heard.image) heard.image.close(); return; } // one more, asked for before
    if (data && told.state === "ready" && told.facts) {
      flow.waiting.push({ ...heard, time: due(told, came - performance.timeOrigin) });
      if (flow.wake) { flow.wake(); flow.wake = null; }
      return;
    }
    if (data) reader.postMessage({ had: true });
    try { show(told, hear(told, null), false); if (whole.live && !found && told.state === "ready" && told.facts) frame(); } catch (e) { console.error(e); } // held, no other would come
  }
  function drop() { for (const { image } of flow.waiting.splice(0)) { reader.postMessage({ had: true }); if (image) image.close(); } }
  const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

  // ---- whether all that goes on: as long as the view on show has one of these modules, and a little longer, for who comes back to it
  const life = { on: false, begun: false, timer: 0 }, STAYS = 10000;
  function begin() {
    life.begun = true;
    whole.paint = Film.painter(HEAT, NOTHING, FIRST); whole.paint.canvas.addEventListener("webglcontextlost", lost); chip = Scopes.make(Film.LIGHT);
    reader = new Worker(URL.createObjectURL(new Blob(["(" + comes + ")()"], { type: "text/javascript" }))); reader.onmessage = heard_;
    document.addEventListener("visibilitychange", look); play();
  }
  function look() {
    if (!life.on) return;
    const at = performance.now();
    if (document.hidden) {
      if (away.begun) { away.since = at; away.before = away.before || now.told; drop(); reader.postMessage({ away: true }); }
      return;
    }
    const { before } = away; Object.assign(away, { since: 0, back: at, before: null }); away.begun = true;
    reader.postMessage({ going: true, away: false, url: new URL("picture/next", location.href).href });
    if (before) { show(now.told, before, false); draw(true); }
  }
  function wake() {
    clearTimeout(life.timer); life.timer = 0;
    if (life.on) return;
    life.on = true; if (!life.begun) begin();
    look();
  }
  function doze() {
    if (!life.on || life.timer) return;
    life.timer = setTimeout(() => {
      life.on = false; life.timer = 0; away.begun = false; away.before = null;
      if (whole.player) { whole.player.close(); quit(); }
      drop(); reader.postMessage({ going: false, away: false });
    }, STAYS);
  }

  // ---- the pictures around the one shown, small, as the film looks: those seen, and while it is held those of what the browser has
  // of the film already, the next ones above all. Nothing is asked from the box for them.
  const SMALLER = [184, 104], KEPT = 64, FAR_ = 20;
  const strip = { all: new Map(), tried: new Map(), free: [], at: null, from: 0, every: 0, film: "", count: 13, off: [], timer: 0, soon: 0, since: 0, cost: 0, peek: null, shows: null }; // shows: which copy is in place of the picture there is
  const filmNow = () => now.film + "." + now.told.which;
  const everyNow = () => (whole.live && whole.player.stats.every) || now.told.every || (strip.film === filmNow() && strip.every) || null; // milliseconds between two of the film's: held, the box no longer tells
  const placeOf = (at) => Math.round((at - strip.from) * 1000 / strip.every);
  function told_() { // at most four times a second
    if (strip.timer) return;
    strip.timer = setTimeout(() => { strip.timer = 0; strip.since = performance.now(); Page.tell("frames"); }, Math.max(0, strip.since + 250 - performance.now()));
  }
  function keepSmall(at, draw) { // the picture at that time of the film: `draw` puts it on a small canvas
    const every = everyNow(), film = filmNow(); if (!every || !(at >= 0)) return false;
    if (film !== strip.film || Math.abs(every / strip.every - 1) > 0.01 || !strip.all.size || Math.abs(at - strip.at) > FAR_) {
      for (const { image } of strip.all.values()) strip.free.push(image);
      strip.all.clear(); strip.tried.clear(); whole.paint.forget(); Object.assign(strip, { film, every, from: at, at });
    }
    const n = placeOf(at); if (strip.all.has(n)) return true;
    let image = strip.free.pop(); if (!image) { image = document.createElement("canvas"); [image.width, image.height] = SMALLER; }
    if (!draw(image.ink = image.ink || image.getContext("2d", { alpha: false }))) { strip.free.push(image); return false; }
    strip.all.set(n, { at, image });
    if (strip.all.size > KEPT) { // the farthest one goes
      const here = placeOf(strip.at); let far = n; for (const k of strip.all.keys()) if (Math.abs(k - here) > Math.abs(far - here)) far = k;
      strip.free.push(strip.all.get(far).image); strip.all.delete(far);
    }
    return true;
  }
  function seenNow(at) { // the picture just shown, at that time of the film
    if (document.hidden || at === null || at === undefined) return;
    const began = performance.now(), bars = barsNow(), { curve } = now.told.facts || {};
    const kept = keepSmall(at, (ink) => (whole.shown && whole.paint.small(ink, ...SMALLER, curve, bars)) || smallOf(ink));
    strip.cost += 0.05 * (performance.now() - began - strip.cost);
    if (!kept && !everyNow()) { if (strip.at !== at) { strip.at = at; told_(); } return; } // how long one lasts is not known yet
    strip.at = at; strip.shows = null; if (kept && whole.live) copied(placeOf(at)); told_(); if (clock.held) sought();
  }
  function smallOf(ink) { // the same from the points measured here
    if (!found || !P.n || !P.full) return false;
    const [w, h] = SMALLER, image = ink.createImageData(w, h), d = image.data, [[above, below], [left, right]] = P.hidden, t = T709, dark = 1 / (FIRST - NOTHING);
    for (let y = 0, k = 0; y < h; y++) for (let x = 0; x < w; x++, k += 4) {
      d[k + 3] = 255; let r = 0, g = 0, b = 0, much = 0;
      for (const [u, v] of [[0.25, 0.25], [0.75, 0.25], [0.25, 0.75], [0.75, 0.75]]) {
        const i = ((x + u) / w * P.w) | 0, j = ((y + v) / h * P.h) | 0; if (j < above || j >= P.h - below || i < left || i >= P.w - right) continue;
        const n = j * P.w + i; r += P.r[n]; g += P.g[n]; b += P.b[n]; much += P.p[n];
      }
      r /= 4; g /= 4; b /= 4; much /= 4; if (much < NOTHING) continue;
      const c = [t[0] * r + t[1] * g + t[2] * b, t[3] * r + t[4] * g + t[5] * b, t[6] * r + t[7] * g + t[8] * b], m = Math.max(...c, 1e-6), f = 1.16 / (m + 42) * 1024 * Math.pow(Math.min(1, (much - NOTHING) * dark), 2.2), more = m > 250 ? (m - 250) / 1500 * 1024 : 0;
      for (let q = 0; q < 3; q++) d[k + q] = GAMMA[Math.min(1024, Math.max(0, c[q] * f + more) | 0)];
    }
    ink.putImageData(image, 0, 0); return true;
  }
  // The film's time of a picture of the box's: as it is told, else by the box's clock, which has both, whatever each answer took.
  function timeOf(told) {
    if (told.still) return told.clock;
    if (told.seen !== undefined) return told.seen;
    if (told.clock === undefined || !told.at) return null;
    const off = told.clock - told.at / 1000; if (strip.off.length && Math.abs(off - strip.off[0]) > 1) strip.off = [];
    strip.off.push(off); if (strip.off.length > 24) strip.off.shift();
    return told.at / 1000 + Math.min(...strip.off);
  }
  // While the film is held: those that lack around it, once it has rested for a moment.
  function sought(anew = true) { if (strip.soon && !anew) return; clearTimeout(strip.soon); strip.soon = setTimeout(() => { strip.soon = 0; seek(); }, 300); }
  // The nearest of them are kept as large as they are shown too, for peek().
  const reach = () => (there("picture") && whole.shown ? whole.paint.reach(whole.paint.canvas.width, whole.paint.canvas.height) : -1);
  const copied = (n) => { if (reach() > 0) whole.paint.copy(n, whole.paint.canvas.width, whole.paint.canvas.height, placeOf(strip.at)); };
  const lacks_ = (n) => !strip.all.has(n) || Math.abs(n - placeOf(strip.at)) <= reach() && !whole.paint.copied(n);
  async function seek() {
    const { player } = whole, half = (strip.count - 1) / 2, more = 6, t = time(), to = (n) => strip.from + n * strip.every / 1000;
    if (!life.on || !sheets.length || document.hidden || !whole.live || !player.look || player.looking || !t || !t.held || strip.at === null || !strip.all.size) return;
    if (Math.abs(strip.at - t.at) > 2 * strip.every / 1000) return;
    const here = placeOf(strip.at), lacks = (n) => lacks_(n) && !(strip.tried.get(n) > 1) && player.has(to(n)); let first = null, last = null, some = false;
    for (let n = here - half - more; n <= here + half + more; n++) if (lacks(n)) { some = some || Math.abs(n - here) <= half + 1; if (first === null) first = n; last = n; }
    if (!some) return;
    const { curve } = now.told.facts || {}, { film } = strip, { paint: glass } = whole;
    for (let n = first; n <= last; n++) if (lacks_(n)) strip.tried.set(n, (strip.tried.get(n) || 0) + 1); // one may be missed: once more, not for ever
    await player.look(Math.min(t.at, to(first)), last > here ? to(last) : t.at, (at, video) => {
      if (strip.film !== film || glass.lost || !lacks_(placeOf(at))) return;
      glass.aside(video, player.joined ? null : lightAt(at), () => { keepSmall(at, (ink) => glass.small(ink, ...SMALLER, curve, barsNow())); copied(placeOf(at)); }); expose(); told_();
    });
    if (whole.asked) { whole.asked = false; gauge(); }
    told_(); if (clock.held) sought();
  }
  const frames = {
    every: everyNow,
    at: () => (["none", ...BARE].includes(now.state) ? null : strip.peek ? strip.peek.at : strip.at),
    list(count) {
      const c = Math.max(1, count | 0) | 1, half = (c - 1) / 2, at = frames.at(); strip.count = Math.min(c, 41);
      if (at === null || !strip.every) return Array.from({ length: c }, () => ({ at: null, image: null }));
      const here = placeOf(at); if (clock.held) sought(false);
      return Array.from({ length: c }, (_, k) => {
        const n = here + k - half, one = strip.all.get(n), then = one ? one.at : k === half ? at : strip.from + n * strip.every / 1000;
        return then < -0.001 ? { at: null, image: null } : { at: Math.max(0, then), image: one ? one.image : null };
      });
    },
    peek(at) { // the film goes there at once, in what the browser has of it, and Kodi comes after
      if (!whole.live || !(at >= 0) || !whole.player.has(at)) return false;
      const n = placeOf(at); strip.peek = { at, since: performance.now(), was: clock.at, there: null }; strip.shows = whole.shown && whole.paint.copied(n) ? n : null; if (strip.shows !== null) expose();
      if (whole.player.looking) whole.player.looking.end(); whole.player.steer(); told_();
      return true;
    },
  };
  // peek.was: what Kodi told before it; there: what it tells of that picture.
  function peeked() { // whether what is shown there still goes before what Kodi tells: until it goes elsewhere, for its time may be a hair off that picture's
    const { peek } = strip; if (!peek) return null;
    const gone = performance.now() - peek.since, same = (a, b) => a !== null && b !== null && Math.abs(a - b) < 0.0005;
    if (peek.there === null && clock.held && !same(clock.at, peek.was) && Math.abs(clock.at - peek.at) * 1000 < 0.6 * (strip.every || 42)) peek.there = clock.at;
    if (clock.at !== null && (peek.there !== null ? clock.held && same(clock.at, peek.there) : gone < (clock.held ? 4000 : 1500))) return peek;
    strip.peek = null; if (gone > 1500 && strip.shows !== null) { strip.shows = null; expose(); } told_(); return null;
  }

  // ---- the settings of the windows over the video: Kodi's, the same for all devices. One just asked for is shown until Kodi tells it.
  let asked = {}, panel = null; // the last one made
  const audio = () => Page.part("audio"), option = (name) => (name in asked ? asked[name] : audio() && audio().option(name));
  function change(what) {
    Object.assign(asked, what); showOptions(); audio().ask(what);
    setTimeout(() => { for (const name in what) if (asked[name] === what[name]) delete asked[name]; showOptions(); }, 2500);
  }
  const VIDEO_TOOLS = TOOLS.slice(0, 7); // scopes.TOOLS
  const KEYS = ["picture_tools", "picture_tools_wide", "picture_tools_alone"], FREE = [6, 7, 8, 5, 2, 3, 0, 1, 4]; // each view's own tools; scopes.PLACES
  const toolsOf = (text) => { const named = text.split(" ").map((each) => each.split(":")[0]); return VIDEO_TOOLS.filter((t) => named.includes(t)); };
  // Where each is on the grid, and written again: scopes.places_of() and kept().
  function placesOf(text, image) {
    const names = [...(image ? ["window"] : []), ...toolsOf(text)], told = {}, free = (at) => !Object.values(told).includes(at);
    for (const each of text.split(" ")) { const [name, at] = each.split(":"); if (names.includes(name) && !(name in told) && /^[0-8]$/.test(at || "") && free(Number(at))) told[name] = Number(at); }
    for (const name of names) if (!(name in told)) told[name] = [...(name === "window" ? [0] : []), ...FREE].find(free);
    return told;
  }
  const keptAs = (tools, places) => ["window", ...VIDEO_TOOLS].filter((n) => tools.includes(n) || n === "window" && n in places).map((n) => n in places ? n + ":" + places[n] : n).join(" ");
  let held = null, corner = 0; // the window touched on the grid, and the corner last chosen
  const CORNERS = ["br", "bl", "tr", "tl"];
  function settings(host) {
    const box = element("hdr-set", `<h3 data-w="display"></h3>
      <div class="row" data-r="view"><b data-w="p_view"></b><div class="seg"></div></div>
      <div class="row" data-r="wide"><b data-w="p_render"></b><small></small><div class="seg"></div></div>
      <div class="row" data-r="display"><b data-w="p_display"></b><small></small><div class="seg"></div></div>
      <div class="row" data-r="ground"><b data-w="p_ground"></b><div class="seg"></div></div>
      <div class="row" data-r="opacity"><b data-w="p_opacity"></b><output></output><input type="range" min="0" max="100" step="10"></div>
      <div class="row flat" data-r="edges"><b data-w="p_edges"></b><button type="button" class="sw" role="switch"></button></div>
      <div class="row flat" data-r="names"><b data-w="p_names"></b><button type="button" class="sw" role="switch"></button></div>
      <div class="row flat" data-r="peak"><div><b data-w="p_peak"></b><small data-w="p_peak_inset"></small></div><button type="button" class="sw" role="switch"></button></div>
      <h3 data-w="p_tools"></h3>
      <div class="row" data-r="tools"><div class="opts"></div></div>
      <div class="row" data-r="wave"><b data-w="wave"></b><small></small><div class="opts two"></div></div>
      <div class="row" data-r="cie"><b data-w="cie"></b><small></small><div class="opts two"></div></div>
      <div class="row" data-r="curve"><b data-w="time"></b><small></small><div class="opts two"></div></div>
      <h3 data-w="p_windows" data-r="windows"></h3>
      <div class="row" data-r="how"><b data-w="p_position"></b><div class="seg"></div></div>
      <div class="row" data-r="grid"><small data-w="p_grid_under"></small><div class="nine"></div></div>
      <div class="row" data-r="corner"><small></small><div class="four">${[3, 2, 1, 0].map((v) => `<button type="button" class="${CORNERS[v]}" data-value="${v}"></button>`).join("")}</div></div>
      <div class="row" data-r="size"><b data-w="size"></b><output></output><input type="range" min="30" max="100" step="10"></div>`);
    const row = Object.fromEntries([...box.querySelectorAll("[data-r]")].map((e) => [e.dataset.r, e]));
    panel = { box, row };
    for (const b of row.corner.querySelectorAll("button")) b.addEventListener("click", () => change({ picture_corner: Number(b.dataset.value) }));
    for (const name of ["opacity", "size"]) {
      const slide = row[name].querySelector("input"), told = row[name].querySelector("output"), fill = () => { told.textContent = Lang.percent(Number(slide.value)); slide.style.setProperty("--at", (slide.value - slide.min) / (slide.max - slide.min)); };
      slide.fill = fill; slide.addEventListener("input", fill);
      slide.addEventListener("change", () => { change({ ["picture_" + name]: Number(slide.value) }); slide.blur(); });
    }
    host.textContent = ""; host.append(box); held = null; showOptions();
  }
  const pressed = (b, on) => { b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); };
  function choice(box, values, names, value, act) { // a few values, of which one or some are chosen
    if (box.children.length !== values.length) { box.textContent = ""; values.forEach((v) => { const b = document.createElement("button"); b.type = "button"; b.addEventListener("click", () => box.act(v)); box.append(b); }); }
    box.act = act;
    [...box.children].forEach((b, i) => { const words = names(values[i]); if (b.textContent !== words) b.textContent = words; pressed(b, value(values[i])); });
  }
  function showOptions() {
    if (!panel || !panel.box.isConnected) return;
    const { box, row } = panel, inside = (name, what = ".seg, .opts") => row[name].querySelector(what), under = (name, words) => { const e = inside(name, "small"); if (e.textContent !== words) e.textContent = words; };
    for (const e of box.querySelectorAll("[data-w]")) { const words = T(e.dataset.w); if (e.textContent !== words) e.textContent = words; }
    const set = (name) => (v) => change({ [name]: v }), is = (name) => (v) => v === option(name);
    const alone = option("picture_view") === 2, layout = alone ? 0 : option("picture_display") || 0, LAYOUTS = ["p_inset", "p_whole", "p_board"]; // scopes.LAYOUTS
    choice(inside("view"), [0, 1, 2], (v) => T(v === 2 ? "p_alone" : VIEWS[v]), is("picture_view"), set("picture_view"));
    choice(inside("wide"), [0, 1], (v) => T(v ? "solid" : "real"), is("picture_wide"), set("picture_wide")); under("wide", T(option("picture_wide") === 1 ? "p_solid_under" : "p_real_under"));
    row.wide.hidden = option("picture_view") !== 1;
    choice(inside("display"), [1, 0, 2], (v) => T(LAYOUTS[v]), is("picture_display"), set("picture_display")); under("display", T(LAYOUTS[layout] + "_under"));
    row.display.hidden = alone; // the tools alone are always in a corner
    choice(inside("ground"), [true, false], (v) => T(v ? "p_black" : "p_dark"), is("picture_black"), set("picture_black"));
    for (const name of ["edges", "names", "peak"]) {
      const b = inside(name, ".sw"), on = !!option("picture_" + name); b.classList.toggle("on", on); b.setAttribute("aria-checked", String(on)); b.setAttribute("aria-label", T("p_" + name)); b.onclick = () => change({ ["picture_" + name]: !on });
    }
    row.peak.hidden = option("picture_view") !== 0; // the heat map's; an inset has none, though the shortcut's menu may show all of them
    inside("peak", "small").hidden = layout !== 0;
    const key = KEYS[option("picture_view") || 0], text = option(key) || "", chosen = toolsOf(text), told = option("picture_corner");
    const grid = layout === 1 || layout === 0 && told === 4, image = !alone && layout === 0;
    // The picture's own place stays though it is not a window now, unless a tool has taken it.
    const write = (tools, places) => {
      const kept = Object.fromEntries(Object.entries(places).filter(([n]) => n === "window" || tools.includes(n)));
      if (!("window" in kept) && text.includes("window:")) { const at = placesOf(text, true).window; if (!Object.values(kept).includes(at)) kept.window = at; }
      change({ [key]: keptAs(tools, kept) });
    };
    if (told !== undefined && told !== 4) corner = told;
    const placed = !(layout === 2 || layout === 1 && !chosen.length); // only there have they a place and a size
    row.windows.hidden = row.size.hidden = !placed; row.how.hidden = !placed || layout !== 0; row.corner.hidden = !placed || grid; row.grid.hidden = !placed || !grid;
    choice(inside("how"), [false, true], (v) => T(v ? "p_grid" : "p_together"), (v) => told !== undefined && v === (told === 4), (v) => { held = null; change({ picture_corner: v ? 4 : corner }); });
    if (grid) {
      const places = placesOf(text || (alone ? VIDEO_TOOLS[0] : ""), image), at = (n) => Object.keys(places).find((name) => places[name] === n); // as picture.look_of() has it
      if (!(held in places)) held = null;
      const cells = inside("grid", ".nine"); while (cells.children.length < 9) { const b = document.createElement("button"); b.type = "button"; cells.appendChild(b); }
      [...cells.children].forEach((b, n) => {
        const name = at(n), words = name ? T(name === "window" ? "image" : name) : "";
        b.textContent = words; b.setAttribute("aria-label", words || String(n + 1)); b.classList.toggle("there", !!name); b.classList.toggle("held", !!name && name === held); b.setAttribute("aria-pressed", String(!!name && name === held));
        b.onclick = () => {
          if (!held || name === held) { held = name && name !== held ? name : null; showOptions(); return; }
          if (name) places[name] = places[held]; // the two change places
          places[held] = n; held = null; write(alone && !chosen.length ? [VIDEO_TOOLS[0]] : chosen, places);
        };
      });
    }
    for (const b of inside("corner", ".four").children) { const v = Number(b.dataset.value); pressed(b, v === option("picture_corner")); b.title = T("p_c" + v); b.setAttribute("aria-label", T("p_c" + v)); }
    if (told !== undefined && told !== 4) under("corner", T("p_c" + told));
    for (const name of ["size", "opacity"]) { const slide = inside(name, "input"), value = option("picture_" + name); slide.setAttribute("aria-label", T(name === "size" ? "size" : "p_opacity")); if (value !== undefined && document.activeElement !== slide) { slide.value = value; slide.fill(); } }
    choice(inside("tools"), VIDEO_TOOLS, T, (t) => chosen.includes(t), (t) => { // the others stay where they are
      const tools = VIDEO_TOOLS.filter((each) => chosen.includes(each) !== (each === t)), had = chosen.length ? placesOf(text, image) : {};
      if (!grid) { const given = text.split(" "); for (const n in had) if (!given.includes(n + ":" + had[n])) delete had[n]; }
      write(tools, grid ? placesOf(keptAs(tools, had), image) : had);
    });
    for (const [name, tool] of [["wave", "wave"], ["cie", "cie"], ["curve", "time"]]) { // the waveform's own, the diagram's, then the curve's
      const value = option("picture_" + name); row[name].hidden = !chosen.includes(tool);
      choice(inside(name), [0, 1, 2, 3], (v) => T(name + "_" + v), is("picture_" + name), set("picture_" + name));
      if (value !== undefined) under(name, T("p_" + name + "_" + value));
    }
  }

  // ---- a touch of a module where there is nothing takes the square away, unless it closed a list or brought the bar back in full screen
  const touch = { finger: false, wakes: false };
  document.addEventListener("pointerdown", (e) => { touch.finger = e.pointerType !== "mouse"; touch.wakes = touch.finger && !!document.querySelector("#app.full:not(.awake)"); }, true);
  document.addEventListener("click", (e) => { if (!shut && !touch.wakes && measuring() && e.target.closest(".hdr") && !e.target.closest("button, a, .picture" + (touch.finger ? ", .timed" : ""))) squared(false); });

  // ---- and what the page has of it
  Film.page = { whole, away, layer, pace, time, now, strip, sheets, life, get chip() { return chip; }, size: () => quality(), found: () => found, part: () => [P.top, P.bottom, P.left, P.right] }; // how it goes, for who looks for a fault
  Lang.onChange(() => { arrange(); showOptions(); });
  Page.on("options", showOptions); Page.on("black", () => draw(true));
  for (const kind of ["film", "full"]) Page.on(kind, () => { const one = there("picture"); if (one && one.plays) one.plays(); });
  Page.part("hdr", {
    // `least`: how small one may be, in the page's pixels, for its words to be read well enough.
    modules: Object.fromEntries(["picture", ...TOOLS].map((kind) => [kind, { name: () => T(kind === "picture" ? "image" : kind), tall: (w) => tall(kind, w), least: (NEEDS[kind] || NEED).map((v) => Math.ceil(v * LEAST)) }])),
    place, settings, frames, shows: () => (own.view === "wide" ? "wide" : "heat"), // what a view that is saved has of it (views.py)
  });
})();
