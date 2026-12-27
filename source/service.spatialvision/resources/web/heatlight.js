/* The heat maps on the web page, drawn by the graphics card: the light itself is heat.glsl's, the very text the box draws with
 * (lib/heatsheet.py). heat.js says what is heard, and from where; app.js from where all is seen, in the room or around the
 * listener's head (dome.js), and what it is drawn between. Without a graphics card app.js draws balls and comets itself.
 */
"use strict";
const HeatLight = (function () {
  const GAIN = 1, CELL = 2, FOG = 3, SHOWN = 4, WARM = 5, FLOOR = 6; // the parts of heat.glsl's "maps"
  const GRID = [24, 30, 12], WARMTH = [160, 200], SOFT = 440; // as heatsheet.py; the fog's small picture, at most
  const POINTS = 2.6e6, MADE = 1450; // of the picture, at most; the TV's focal length: there a point of the panel is one
  const WHOLE = "#version 300 es\nvoid main() { gl_Position = vec4(vec2(gl_VertexID & 1, gl_VertexID >> 1) * 4.0 - 1.0, 0.0, 1.0); }";
  const COMET = { HEAD: 0.085, BODY: 0.024, BRIGHT: 0.9 }; // heat.Comets'
  const card = { canvas: document.createElement("canvas"), gl: null, failed: false, asked: false, text: null, version: "" };
  card.canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); card.gl = card.made = null; card.lost = true; });
  card.canvas.addEventListener("webglcontextrestored", () => { card.lost = false; });

  /** heat.glsl's parts, those words of all of them before each (heatsheet.words). */
  function words(text) {
    const [, ...parts] = text.replace(/\r/g, "").split("//== "), found = {};
    for (const part of parts) { const end = part.indexOf("\n"); found[part.slice(0, end).trim()] = part.slice(end + 1); }
    return (name) => "#version 300 es\n" + found.all + found[name];
  }
  /** One of its programs; to be used once done() says so: made beside the page, which does not wait for it, where the browser can. */
  function program(gl, points, corners = WHOLE) {
    const p = gl.createProgram(), places = new Map(), beside = gl.getExtension("KHR_parallel_shader_compile");
    const shaders = [[gl.VERTEX_SHADER, corners], [gl.FRAGMENT_SHADER, points]].map(([kind, text]) => {
      const s = gl.createShader(kind); gl.shaderSource(s, text); gl.compileShader(s); gl.attachShader(p, s);
      return s;
    });
    gl.linkProgram(p);
    const done = () => {
      if (beside && !gl.isContextLost() && !gl.getProgramParameter(p, beside.COMPLETION_STATUS_KHR)) return false;
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error([...shaders.map((s) => gl.getShaderInfoLog(s)), gl.getProgramInfoLog(p)].join(" "));
      return true;
    };
    const at = (name) => { if (!places.has(name)) places.set(name, gl.getUniformLocation(p, name)); return places.get(name); };
    return { done, use: () => gl.useProgram(p), at, f: (name, ...v) => gl["uniform" + v.length + "f"](at(name), ...v), i: (name, v) => gl.uniform1i(at(name), v),
      four: (name, v) => { if (v.length) gl.uniform4fv(at(name), v); }, many: (name, v) => { if (v.length) gl.uniform1fv(at(name), v); } };
  }
  function target(gl) { // a picture for the next program to read, and what it is made in
    const made = { picture: gl.createTexture(), frame: gl.createFramebuffer(), wide: 0, high: 0 };
    gl.bindTexture(gl.TEXTURE_2D, made.picture);
    for (const [what, how] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, what, how);
    return made;
  }
  function sized(gl, made, wide, high) {
    if (made.wide === wide && made.high === high) return made;
    Object.assign(made, { wide, high });
    gl.bindTexture(gl.TEXTURE_2D, made.picture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, wide, high, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, made.frame);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, made.picture, 0);
    return made;
  }
  /** Whether it can draw now: its text comes from the add-on, once. */
  function ready() {
    if (card.gl) return true;
    if (card.failed || card.lost) return false;
    if (!card.text) {
      if (!card.asked) {
        card.asked = true;
        fetch("heat.glsl?v=" + encodeURIComponent(card.version)).then((r) => { if (!r.ok) throw new Error(r.status); return r.text(); })
          .then((text) => { card.text = text; }).catch(() => { setTimeout(() => { card.asked = false; }, 5000); }); // asked again a little later
      }
      return false;
    }
    try {
      const gl = card.canvas.getContext("webgl2", { premultipliedAlpha: true, preserveDrawingBuffer: false, antialias: false, alpha: true });
      if (!gl) throw new Error("no WebGL 2");
      const text = words(card.text);
      if (!card.made) card.made = [program(gl, text("maps")), program(gl, text("balls: what is seen of each"), text("balls: where each is")),
        program(gl, text("comets: what is seen of each piece"), text("comets: where each piece is"))];
      if (!card.made.every((each) => each.done())) return false;
      [card.maps, card.balls, card.comets] = card.made;
      card.gains = target(gl); card.air = target(gl); card.warm = target(gl); card.small = [target(gl), target(gl)];
      card.array = gl.createVertexArray(); card.told = gl.createBuffer(); card.seen = "";
      card.gl = gl;
      return true;
    } catch (e) {
      console.warn("heat map:", e);
      card.failed = true;
      return false;
    }
  }

  // ---- what is told to each program
  function seenFrom(p, view, stops) {
    const b = view.b, more = stops.slice();
    while (more.length < 7) { const [level, opacity, colour] = more[more.length - 1]; more.push([level + 1, opacity, colour]); }
    p.use();
    p.f("eye", ...b.c); p.f("right", ...b.r); p.f("up", ...b.u); p.f("fore", ...b.f);
    p.f("lens", ...view.lens); p.f("tall", view.high); p.f("box", ...view.box); p.i("domed", view.domed ? 1 : 0);
    p.four("ink", more.flatMap(([level, , c]) => [c[0] / 255, c[1] / 255, c[2] / 255, level])); p.many("seen", more.map((each) => each[1]));
  }
  function whole(part, made, under = null) { // that part of "maps", in that picture (null: the page's)
    const gl = card.gl;
    gl.bindVertexArray(null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, made ? made.frame : null);
    gl.viewport(0, 0, made ? made.wide : view_.wide, made ? made.high : view_.high);
    gl.bindTexture(gl.TEXTURE_2D, under ? under.picture : null); // never the one it is made in
    card.maps.i("part", part);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function tell(values, each) { // the balls, or the pieces: so many numbers of each
    const gl = card.gl;
    gl.bindVertexArray(card.array); gl.bindBuffer(gl.ARRAY_BUFFER, card.told);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(values), gl.STREAM_DRAW);
    for (let k = 0; k < 3; k++) {
      if (4 * k < each) { gl.enableVertexAttribArray(k); gl.vertexAttribDivisor(k, 1); } else gl.disableVertexAttribArray(k);
    }
    card.each = each;
  }
  function pieces(p, first, count) {
    const gl = card.gl;
    p.use();
    gl.bindVertexArray(card.array); gl.bindBuffer(gl.ARRAY_BUFFER, card.told);
    for (let k = 0; 4 * k < card.each; k++) gl.vertexAttribPointer(k, 4, gl.FLOAT, false, 4 * card.each, 4 * card.each * first + 16 * k);
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count);
    gl.bindVertexArray(null);
  }
  function sidesOf(points) { // of a shape with corners: how far inside a point is of each side (scene.sides_of)
    const middle = [0, 1].map((k) => points.reduce((sum, p) => sum + p[k], 0) / points.length);
    return points.slice(0, 8).flatMap(([x, y], k) => {
      const [x1, y1] = points[(k + 1) % points.length], long = Math.hypot(x1 - x, y1 - y) || 1;
      let a = (y - y1) / long, b = (x1 - x) / long, c = -(a * x + b * y);
      if (a * middle[0] + b * middle[1] + c < 0) { a = -a; b = -b; c = -c; }
      return [a, b, c, 0];
    });
  }

  let view_ = null, told_ = null;
  /** What is to be drawn, before draw(). `at`: {w, h: the page's, scale, L: app.js's lens(), box: heat.glsl's, domed, ground: the
   * height the floor's map lies at, corners: the outline of what is drawn, in the page (none for the sphere), homes: where each of
   * the fog's places is, ear}; `told`: {look, stops: the palette, sources: [[x, y, power]] of the floor, powers: of the fog's places,
   * cells: [[x, y]] of the balls, the farthest first, square, half: how many of them are drawn first, comets: two lists of
   * pieces() (those drawn first, the others), when}. False if it cannot be drawn (yet). */
  function begin(at, told) {
    if (!ready()) return false;
    const gl = card.gl, { L } = at, K = Math.min(at.scale, Math.sqrt(POINTS / (at.w * at.h))), wide = Math.round(at.w * K), high = Math.round(at.h * K);
    if (card.canvas.width !== wide || card.canvas.height !== high) { card.canvas.width = wide; card.canvas.height = high; }
    const view = view_ = Object.assign({}, at, { K, wide, high, b: L.b, lens: [L.cx * K, L.cy * K, L.F * K] });
    told_ = told;
    gl.disable(gl.BLEND); gl.activeTexture(gl.TEXTURE0);
    const { look, stops } = told, flat = look === "sheet" || look === "balls";
    const p = flat && look === "balls" ? card.balls : look === "dots" ? card.comets : card.maps;
    seenFrom(p, view, stops);
    if (flat) { p.i("count", Math.min(32, told.sources.length)); p.four("from", told.sources.slice(0, 32).flatMap(([x, y, power]) => [x, y, power, 0])); p.f("ground", view.ground); }
    if (p === card.maps) {
      const sides = view.corners ? sidesOf(view.corners.map(([x, y]) => [x * K, y * K])) : [];
      p.f("size", wide, high); p.four("sides", sides); p.i("edges", sides.length / 4); p.i("gains", 1); p.i("under", 0);
    } else { p.f("size", wide, high); p.f("unit", Math.max(1, L.F * K / MADE)); }
    if (look === "sheet") {
      p.f("small", ...WARMTH);
      whole(WARM, sized(gl, card.warm, ...WARMTH));
    } else if (look === "balls") {
      const { c, r, u, f } = L.b, ways = [r, u, f]; // to the right of what it is looked from, up, and ahead
      p.f("shift", ...ways.map((way) => -(way[0] * c[0] + way[1] * c[1] + way[2] * c[2])));
      gl.uniformMatrix3fv(p.at("seeing"), false, [0, 1, 2].flatMap((k) => ways.map((way) => way[k]))); p.f("square", told.square);
      tell(told.cells.flatMap(([x, y]) => [x, y, 0, 0]), 4);
    } else if (look === "dots") {
      tell(told.comets.flat().flatMap(([ax, ay, bx, by, wider, wide_, ...more]) => [ax * K, ay * K, bx * K, by * K, wider * K, wide_ * K, ...more]), 12);
    } else fog(gl, p, view, told);
    return true;
  }
  function fog(gl, p, view, told) {
    const homes = view.homes, all = homes.flatMap((home, k) => [...home, told.powers[k]]), from = [...view.b.c, ...view.box, ...homes[0], view.domed].join();
    p.f("grid", ...GRID); p.f("ear", ...view.ear); p.f("cross_", Heat.crossing); p.four("homes", all);
    if (card.seen !== from) { // seen from elsewhere: how much louder each place's has to be
      card.seen = from;
      whole(GAIN, sized(gl, card.gains, homes.length, 1));
    }
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, card.gains.picture); gl.activeTexture(gl.TEXTURE0);
    whole(CELL, sized(gl, card.air, GRID[0] * GRID[2], GRID[1]));
    const less = Math.max(2, Math.max(view.wide, view.high) / SOFT), small = [Math.ceil(view.wide / less), Math.ceil(view.high / less)];
    p.f("when", told.when % 36000); p.f("lens", ...view.lens.map((v) => v / less)); p.f("tall", 0);
    for (let side = 0; side < (view.domed ? 2 : 1); side++) {
      p.i("side", view.domed ? side + 1 : 0);
      whole(FOG, sized(gl, card.small[side], ...small), card.air);
    }
    p.f("lens", ...view.lens); p.f("tall", view.high); p.f("small", ...small); p.f("size", small[0] * less, small[1] * less);
  }
  /** Drawn into the page: all of it, or in two halves (0: what is beyond the listener, 1: the rest). `light`: how opaque, 0 to 1. */
  function draw(ctx, half, light) {
    const gl = card.gl, { look } = told_, { wide, high } = view_;
    if (!gl) return;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, wide, high); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    if (look === "fog") { card.maps.use(); whole(SHOWN, null, card.small[half]); }
    else if (look === "sheet") { card.maps.use(); whole(FLOOR, null, card.warm); }
    else {
      const count = look === "balls" ? told_.cells.length : told_.comets[0].length + told_.comets[1].length, first = look === "balls" ? told_.half : told_.comets[0].length;
      const [start, end] = half ? [first, count] : [0, first];
      if (end <= start) { gl.disable(gl.BLEND); return; }
      if (look === "dots") gl.blendEquation(gl.MAX);
      pieces(look === "balls" ? card.balls : card.comets, start, end - start);
      gl.blendEquation(gl.FUNC_ADD);
    }
    gl.disable(gl.BLEND);
    ctx.globalAlpha = light;
    ctx.drawImage(card.canvas, 0, 0, wide, high, 0, 0, view_.w, view_.h);
    ctx.globalAlpha = 1;
  }
  /** The comets' pieces, as heatstage.py has them: from Comets.chains(), `see` telling of a place [x, y in the page, how many of
   * its points something as wide as the room's unit is, how far beyond the listener]: [those beyond, those before]. */
  function comets(chains, see) {
    const parts = [[], []];
    for (const [, chain] of chains) {
      const seen = chain.map(([x, y, z, wide, bright, level, head]) => ({ at: see(x, y, z), wide, bright, level, head })), last = seen[seen.length - 1];
      for (let k = 1; k < seen.length; k++) {
        const { at: a, wide, bright, level } = seen[k - 1], { at: b, wide: wider, bright: brighter, level: louder, head } = seen[k];
        parts[b[3] <= 0 ? 1 : 0].push([a[0], a[1], b[0], b[1], wide * a[2], (head ? COMET.BODY : wider) * b[2], bright, head ? COMET.BRIGHT : brighter, level, louder, 0, 0]);
      }
      if (last.head) { const [x, y, near, deep] = last.at; parts[deep <= 0 ? 1 : 0].push([x, y, x, y, last.wide * near, last.wide * near, 1, 1, last.level, last.level, 1, 0]); }
    }
    return parts;
  }

  return { begin, draw, comets, failed: () => card.failed, version(v) { card.version = v || ""; },
    plain(on) { card.failed = on; card.gl = card.made = null; } };
})();
