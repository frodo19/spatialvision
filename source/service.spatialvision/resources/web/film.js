/* The film itself in the picture's analysis: this browser decodes it, in the film's own size, and the graphics
 * chip colours each of its pictures.
 *
 * It comes as it is in the file (web.py Hub.film(), film.py), but for one number that says it is no HDR: a browser
 * would else give its pictures as made for this display, their light lost. Not every browser reads such videos, nor gives
 * their numbers untouched: a tiny one whose colours are known (probe.mp4, probe264.mp4) is played first, and tells.
 * One in two layers comes as two videos, played side by side: layers.js makes one picture of each two.
 *
 * Nothing here knows of the page: picture.js says when, and what to draw.
 */
"use strict";
const Film = (function () {
  const Source = window.ManagedMediaSource || window.MediaSource; // the first on an iPhone
  const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
  const once = (target, kind, ms) => new Promise((done, fail) => {
    const timer = setTimeout(() => { target.removeEventListener(kind, on); fail(new Error("no " + kind)); }, ms);
    const on = () => { clearTimeout(timer); done(); };
    target.addEventListener(kind, on, { once: true });
  });

  // ---- drawing: the sums are analysis.py's and picture.js's, done for each point of the film
  const ACROSS = `#version 300 es
in vec2 p; out vec2 at; uniform float up;
void main() { at = vec2(p.x, up > 0.5 ? p.y : 1.0 - p.y); gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }`;
  const LIGHT = `uniform int kind; // 0 PQ, 1 HLG, 2 SDR
const float M1 = 0.1593017578125, M2 = 78.84375, C1 = 0.8359375, C2 = 18.8515625, C3 = 18.6875; const vec3 LUMA = vec3(0.2627, 0.6780, 0.0593);
vec3 light(vec3 v) { // nits of what the video tells
  if (kind == 0) { vec3 p = pow(max(v, 0.0), vec3(1.0 / M2)); return 10000.0 * pow(max(p - C1, 0.0) / (C2 - C3 * p), vec3(1.0 / M1)); }
  if (kind == 1) return 1000.0 * mix(v * v / 3.0, (exp((v - 0.55991073) / 0.17883277) + 0.28466892) / 12.0, step(0.5, v));
  return 100.0 * pow(max(v, 0.0), vec3(2.4));
}
float curve(float n) { float p = pow(max(n, 0.0) / 10000.0, M1); return pow((C1 + C2 * p) / (1.0 + C3 * p), M2); }
float least(vec3 v) { return min(v.r, min(v.g, v.b)); }
float most(vec3 v) { return max(v.r, max(v.g, v.b)); }
vec3 to709(vec3 c) { return vec3(dot(c, vec3(1.6605, -0.5876, -0.0728)), dot(c, vec3(-0.1246, 1.1329, -0.0083)), dot(c, vec3(-0.0182, -0.1006, 1.1187))); }
vec3 of709(vec3 c) { return vec3(dot(c, vec3(0.6274, 0.3293, 0.0433)), dot(c, vec3(0.0691, 0.9195, 0.0114)), dot(c, vec3(0.0164, 0.0880, 0.8956))); }
vec3 told(vec3 v) { vec3 c = light(v); if (kind == 1) { float l = dot(c, LUMA); c *= l > 0.0 ? pow(l / 1000.0, 0.2) : 0.0; } return c; } // HLG: the brightness raised
vec3 nits(vec3 v) { vec3 c = told(v); return kind == 2 ? of709(c) : c; } // in Rec.2020
uniform highp sampler2D second; uniform bool layered;
float added(vec3 v) { // what Dolby Vision's second layer adds to a point of the first, by how light it is there: 256 numbers (secondlayer.py)
  if (!layered) return 0.0;
  float at = clamp(dot(v, LUMA), 0.0, 1.0) * 255.0; int k = min(int(at), 254); return mix(texelFetch(second, ivec2(k, 0), 0).r, texelFetch(second, ivec2(k + 1, 0), 0).r, at - float(k));
}
`;
  // The numbers set right; of the film's own, black stays black. And how far a colour goes: 1 beyond Rec.709, 2 beyond P3; what is too dark for that tells nothing.
  const GIVEN = `uniform vec3 base; uniform mat3 fix; uniform bool own;
vec3 given(vec3 v) { v = own ? v + base * step(0.002, v) : fix * v + base; return clamp(v + added(v), 0.0, 1.0); }
vec3 toP3(vec3 c) { return vec3(dot(c, vec3(1.3435, -0.2822, -0.0613)), dot(c, vec3(-0.0653, 1.0758, -0.0105)), dot(c, vec3(0.0028, -0.0196, 1.0168))); }
float beyond(vec3 c, float top) { float edge = -0.012 * top; return top <= 0.3 || kind == 2 ? 0.0 : least(toP3(c)) < edge ? 2.0 : least(to709(c)) < edge ? 1.0 : 0.0; }
`;
  // What is measured, block after block of the film's own points, two numbers of two bytes in each of four pictures: the strongest channel, on the PQ
  // curve, and where that point is in the block; then, of one point in four, the averages of the strongest channel and of the brightness; that of the
  // first made on the PQ curve, and the lowest brightness; how many go beyond Rec.709 but not P3, and beyond P3.
  const NUMBERS = `#version 300 es
precision highp float; precision highp sampler2D;
uniform sampler2D film; uniform ivec2 cells;
layout(location = 0) out vec4 high; layout(location = 1) out vec4 mean; layout(location = 2) out vec4 even; layout(location = 3) out vec4 wide;
${LIGHT}${GIVEN}
vec4 two(vec2 v) { v = floor(clamp(v, 0.0, 1.0) * 65535.0 + 0.5); return vec4(floor(v.x / 256.0), mod(v.x, 256.0), floor(v.y / 256.0), mod(v.y, 256.0)) / 255.0; }
void main() {
  ivec2 size = textureSize(film, 0), cell = ivec2(gl_FragCoord.xy), since = cell * size / cells, until = (cell + 1) * size / cells, best = since; float strong = -1.0, most_ = 0.0;
  for (int y = since.y; y < until.y; y++) for (int x = since.x; x < until.x; x++) {
    vec3 v = given(texelFetch(film, ivec2(x, y), 0).rgb); float m = most(v);
    if (kind == 0) { if (m > strong) { strong = m; best = ivec2(x, y); } } // it is on that curve already
    else if (kind == 2 || m > 0.0) { m = most(told(v)); if (m > most_ || strong < 0.0) { most_ = m; strong = m; best = ivec2(x, y); } }
  }
  float many = 0.0, low = 1.0, on = 0.0; vec2 all = vec2(0.0), far = vec2(0.0);
  for (int y = since.y; y < until.y; y += 2) for (int x = since.x + (y >> 1 & 1); x < until.x; x += 2) {
    vec3 c = told(given(texelFetch(film, ivec2(x, y), 0).rgb)); float m = most(c), out_ = beyond(c, m); if (kind == 2) c = of709(c);
    float l = dot(c, LUMA); many += 1.0; all += vec2(m, l); on += curve(m); low = min(low, curve(l)); far += vec2(out_ == 1.0, out_ == 2.0);
  }
  many = max(many, 1.0); vec2 place = vec2(best - since) / 255.0;
  high = vec4(two(vec2(kind == 0 ? max(strong, 0.0) : curve(most_), 0.0)).rg, place);
  mean = two(sqrt(all / many / 10000.0)); even = two(vec2(on / many, low)); wide = two(far / many);
}`;
  const POINT = `#version 300 es
precision highp float; precision highp sampler2D;
uniform sampler2D film, heats; uniform int view; uniform vec2 fit; uniform vec4 bars; uniform float level, sharper; uniform ivec2 cells; uniform bool broad; // whether the canvas has P3's colours
in vec2 at; out vec4 to;
${LIGHT}${GIVEN}
float seen(float n) { return pow(min(1.0, 1.16 * n / (n + 42.0) + max(0.0, n - 250.0) / 1500.0), 1.0 / 2.2); }
void main() {
  vec2 p = (at - 0.5) / fit + 0.5;
  to = vec4(0.0, 0.0, 0.0, 1.0);
  if (view == 5) { // at one place of the picture (bars.xy) the strongest of the film's own points, of the block it is in and of as many around it: its three colours, on the PQ curve
    ivec2 size = textureSize(film, 0); vec2 mid = (bars.xy - 0.5) / fit + 0.5, half_ = 0.5 / vec2(cells); vec3 best = vec3(0.0); float high = -1.0;
    if (mid.x < 0.0 || mid.y < 0.0 || mid.x > 1.0 || mid.y > 1.0) return;
    ivec2 cell = min(ivec2(mid * vec2(cells)), cells - 1), since = max(min(cell * size / cells, ivec2((mid - half_) * vec2(size) + 0.5)), 0), until = min(max((cell + 1) * size / cells, ivec2((mid + half_) * vec2(size) + 0.5)), size);
    for (int y = since.y; y < until.y; y++) for (int x = since.x; x < until.x; x++) {
      vec3 c = told(given(texelFetch(film, ivec2(x, y), 0).rgb)); float m = most(c); if (m > high) { high = m; best = c; }
    }
    vec2 all = floor((gl_FragCoord.x < 1.0 ? vec2(curve(best.r), curve(best.g)) : vec2(curve(best.b), 0.0)) * 65535.0 + 0.5); to = vec4(floor(all.x / 256.0), mod(all.x, 256.0), floor(all.y / 256.0), mod(all.y, 256.0)) / 255.0;
    return;
  }
  if (p.x < 0.0 || p.y < 0.0 || p.x > 1.0 || p.y > 1.0) return; // a film that is not 16:9, without bars of its own
  if (view == 3) {
    int n = int(ceil(level / 2.0)); vec3 v = vec3(0.0); vec2 each = level / vec2(textureSize(film, 0)); // all the points there: the chip's own smaller pictures are rounded again and again
    for (int k = 0; k < n * n; k++) v += textureLod(film, p + ((vec2(k % n, k / n) + 0.5) / float(n) - 0.5) * each, 0.0).rgb;
    to = vec4(given(v / float(n * n)).bgr, 1.0); return; // the picture made small, for the numbers
  }
  bool bar = at.y < bars.x || at.y > 1.0 - bars.y || at.x < bars.z || at.x > 1.0 - bars.w;
  vec3 c = told(given(texture(film, p, sharper).rgb)); float top = most(c);
  if (kind == 2) c = of709(c);
  float y = dot(c, LUMA), q = curve(y), lit = clamp((q - NOTHING) / (FIRST - NOTHING), 0.0, 1.0);
  if (bar && q < 0.065) return; // a bar with some light in it; more than that is the picture, back in its place
  if (view == 0) { to.rgb = texture(heats, vec2((q * 1023.0 + 0.5) / 1024.0, 0.5)).rgb; return; }
  if (view == 1 || view == 4) { // the first has one colour for each space; the other, the film's own
    float far = beyond(c, top);
    if (far == 0.0) { to.rgb = vec3((view == 1 ? 0.55 : 1.0) * seen(y) * lit); return; }
    if (view == 1) { to.rgb = (far > 1.0 ? vec3(232.0, 72.0, 200.0) : vec3(203.0, 132.0, 22.0)) / 255.0 * (0.45 + 0.55 * min(1.0, q / 0.5)); return; }
  }
  c = broad ? toP3(c) : to709(c); // as a standard display would show it, its lightest parts held back
  float m = max(most(c), 1e-6), more = m > 250.0 ? (m - 250.0) / 1500.0 : 0.0;
  to.rgb = pow(clamp(max(c, 0.0) * 1.16 / (m + 42.0) + more, 0.0, 1.0), vec3(1.0 / 2.2)) * lit;
}`;
  // What such a step of all three numbers of the video, its brightness and its two colours, is worth in red, green and blue.
  const LIFT = [2.851, 0.328, 3.316], lift = (low) => LIFT.map((v) => v * low / 1023);
  const SMALL = [960, 540], CELLS = [240, 135], COPIES = 48 << 20, KIND = { pq: 0, hlg: 1, sdr: 2 };

  /* `heats`: 1024 colours, on the PQ curve; `nothing`, `first`: where they begin, see analysis.py heat(). */
  function painter(heats, nothing, first) {
    const canvas = document.createElement("canvas");
    const gl = canvas.getContext("webgl2", { antialias: false, alpha: false, depth: false, stencil: false, powerPreference: "high-performance", preserveDrawingBuffer: true });
    if (!gl) return null;
    const made = gl.createProgram(), number = (v) => v.toFixed(9);
    for (const [kind, words] of [[gl.VERTEX_SHADER, ACROSS], [gl.FRAGMENT_SHADER, POINT.replace(/NOTHING/g, number(nothing)).replace(/FIRST/g, number(first))]]) {
      const s = gl.createShader(kind); gl.shaderSource(s, words); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { console.error(gl.getShaderInfoLog(s)); return null; }
      gl.attachShader(made, s);
    }
    gl.bindAttribLocation(made, 0, "p"); gl.linkProgram(made);
    if (!gl.getProgramParameter(made, gl.LINK_STATUS)) return null;
    // Another for what is measured, which is told the same of the numbers.
    const counts = gl.createProgram();
    for (const [kind, words] of [[gl.VERTEX_SHADER, ACROSS], [gl.FRAGMENT_SHADER, NUMBERS]]) {
      const s = gl.createShader(kind); gl.shaderSource(s, words); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { console.error(gl.getShaderInfoLog(s)); return null; }
      gl.attachShader(counts, s);
    }
    gl.bindAttribLocation(counts, 0, "p"); gl.linkProgram(counts);
    if (!gl.getProgramParameter(counts, gl.LINK_STATUS)) return null;
    const there = Object.fromEntries(["film", "kind", "cells", "fix", "base", "own", "second", "layered", "up"].map((name) => [name, gl.getUniformLocation(counts, name)]));
    const also = (tell) => { gl.useProgram(counts); tell(there); gl.useProgram(made); };
    gl.useProgram(made);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const place = Object.fromEntries(["film", "heats", "kind", "view", "fit", "bars", "level", "sharper", "up", "fix", "base", "own", "cells", "second", "layered", "broad"].map((name) => [name, gl.getUniformLocation(made, name)]));
    const texture = (unit, how) => {
      const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, how], [gl.TEXTURE_MAG_FILTER, how === gl.NEAREST ? how : gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
      return t;
    };
    texture(1, gl.LINEAR); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB8, 1024, 1, 0, gl.RGB, gl.UNSIGNED_BYTE, heats);
    const small = texture(2, gl.LINEAR), frame = gl.createFramebuffer();
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, ...SMALL, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, frame); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, small, 0); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    const second = gl.createFramebuffer(), under = gl.createFramebuffer(), FOUR = [0, 1, 2, 3], each = 4 * CELLS[0] * CELLS[1];
    gl.bindFramebuffer(gl.FRAMEBUFFER, second);
    for (const k of FOUR) { const t = texture(3, gl.NEAREST); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, ...CELLS, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + k, gl.TEXTURE_2D, t, 0); }
    gl.drawBuffers(FOUR.map((k) => gl.COLOR_ATTACHMENT0 + k)); const spots = texture(3, gl.NEAREST); // of one place: view 5
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 2, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, under); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, spots, 0); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    texture(4, gl.NEAREST); gl.uniform1i(place.second, 4);
    also((there) => { gl.uniform1i(there.second, 4); gl.uniform1i(there.film, 0); gl.uniform2i(there.cells, ...CELLS); gl.uniform1f(there.up, 1); });
    const films = [texture(0, gl.LINEAR), texture(0, gl.LINEAR_MIPMAP_LINEAR)].reverse(), third = gl.createFramebuffer(), copies = new Map(), spare = []; // the film's picture; the other one: aside()
    gl.uniform2i(place.cells, ...CELLS);
    gl.uniform1i(place.film, 0); gl.uniform1i(place.heats, 1);
    gl.uniform1f(place.sharper, -0.6);
    const kept = []; // where the small picture waits until it can be read without holding anything up
    let has = false, wide = 1, high = 1, ratio = 1, reading = false, mips = false, filter = 0, right = [[1, 0, 0, 0, 1, 0, 0, 0, 1], true, [0, 0, 0]], lit = null;
    const given = (fix, own, base) => { for (const at of [place, there]) { if (at === there) gl.useProgram(counts); gl.uniformMatrix3fv(at.fix, true, fix); gl.uniform1i(at.own, own ? 1 : 0); gl.uniform3f(at.base, ...base); } gl.useProgram(made); }; // what sets the numbers right
    let tried = "", sound = 0; // the graphics chip is only asked whether all went well for the first pictures of a kind: each time, it is waited for
    const smaller = (much) => { // made smaller by much, its points are taken from smaller ones of it, made for each picture only if so
      gl.activeTexture(gl.TEXTURE0);
      if (much && !mips) { gl.generateMipmap(gl.TEXTURE_2D); mips = true; }
      const how = much ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR; if (how !== filter) gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter = how);
    };
    const set = (view, kind, bars, up, to) => {
      const a = ratio * 9 / 16;
      gl.uniform1i(place.view, view); gl.uniform1i(place.kind, KIND[kind] || 0); gl.uniform2f(place.fit, Math.min(1, a), Math.min(1, 1 / a));
      gl.uniform4f(place.bars, ...bars); gl.uniform1f(place.up, up ? 1 : 0); gl.uniform1f(place.level, Math.max(1, wide / to[0], high / to[1]));
    };
    // « Couleurs étendues » with the film's own colours has those of P3 too, on a display that shows them.
    const shows = "drawingBufferColorSpace" in gl && window.matchMedia ? matchMedia("(color-gamut: p3)") : { matches: false }; let broad = false;
    const spread = (view) => { const now = view === 4 && shows.matches; if (now !== broad) { broad = now; gl.drawingBufferColorSpace = now ? "display-p3" : "srgb"; gl.uniform1i(place.broad, now ? 1 : 0); } };
    const it = {
      canvas, lost: false, low: 0, // by how many of its 1023 steps this browser takes each number of the film too low: can() finds it
      get has() { return has; },
      // What the second layer adds to the next pictures: 256 numbers on the PQ curve, or null.
      layer(light) {
        if (it.lost) return;
        lit = light; gl.uniform1i(place.layered, light ? 1 : 0); also((there) => gl.uniform1i(there.layered, light ? 1 : 0)); if (!light) return;
        gl.activeTexture(gl.TEXTURE4); gl.texImage2D(gl.TEXTURE_2D, 0, gl.R32F, 256, 1, 0, gl.RED, gl.FLOAT, light); gl.activeTexture(gl.TEXTURE0);
      },
      // The picture the video is at; or one of the box's, with what sets its colours right (analysis.fix), and how much wider
      // than high the video is: its pictures are all as wide and high.
      take(video, fix, as = 0) {
        if (it.lost || !(video.videoWidth || video.width)) return false;
        wide = video.videoWidth || video.width; high = video.videoHeight || video.height; ratio = as || wide / high; gl.activeTexture(gl.TEXTURE0);
        given(...(right = [fix ? fix.slice(0, 9) : [1, 0, 0, 0, 1, 0, 0, 0, 1], !fix, fix ? [fix[9] || 0, fix[9] || 0, fix[9] || 0] : lift(it.low)]));
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, video); mips = false;
        const its = [wide, high, video.nodeName || "", !fix].join(); if (its !== tried) { tried = its; sound = 0; }
        if (has && sound >= 8) return true;
        has = !gl.getError(); sound = has ? sound + 1 : 0; return has;
      },
      show(view, kind, bars) {
        if (!has || it.lost) return;
        spread(view); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, canvas.width, canvas.height); smaller(wide > 1.4 * canvas.width);
        set(view, kind, bars, false, SMALL); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      },
      // The same as a standard display would show it, `w` x `h`, in `ink`, that of another canvas. It goes by a corner of this one: show() comes after it.
      small(ink, w, h, kind, bars) {
        if (!has || it.lost || canvas.width < w || canvas.height < h) return false;
        gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, w, h); smaller(wide > 1.4 * w);
        set(2, kind, bars, false, SMALL); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        ink.drawImage(canvas, 0, canvas.height - h, w, h, 0, 0, w, h);
        return true;
      },
      // Copies of some pictures, their numbers set right, no finer than they are shown (`w` x `h`): one is there again at once. Each has a number, `n`; those
      // nearest to the number `here` stay, as many as this much memory holds.
      reach: (w, h) => Math.max(1, Math.min(9, Math.floor((COPIES / (4 * w * h) - 1) / 2))), // how far from it, on each side
      copied: (n) => copies.has(n),
      copy(n, w, h, here) {
        if (!has || it.lost || copies.has(n) || Math.abs(n - here) > it.reach(w, h)) return;
        let one = null; for (const [k, each] of copies) if (Math.abs(k - here) > it.reach(w, h)) { copies.delete(k); spare.push(each); }
        one = spare.pop(); if (one && (one.w !== w || one.h !== h)) { gl.deleteTexture(one.t); one = null; }
        if (!one) {
          one = { t: gl.createTexture(), w, h }; gl.bindTexture(gl.TEXTURE_2D, one.t);
          for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); gl.bindTexture(gl.TEXTURE_2D, films[0]);
        }
        gl.bindFramebuffer(gl.FRAMEBUFFER, third); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, one.t, 0);
        gl.viewport(0, 0, w, h); smaller(false); set(3, "pq", [0, 0, 0, 0], true, [w, h]); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        copies.set(n, one);
      },
      again(n, view, kind, bars) { // that one on the canvas, as show()
        const one = copies.get(n); if (!one || it.lost) return false;
        const was = [ratio, wide, high]; [ratio, wide, high] = [16 / 9, one.w, one.h];
        gl.bindTexture(gl.TEXTURE_2D, one.t); given([0, 0, 1, 0, 1, 0, 1, 0, 0], false, [0, 0, 0]); gl.uniform1i(place.layered, 0); // it is told blue first
        spread(view); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, canvas.width, canvas.height); set(view, kind, bars, false, SMALL); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        [ratio, wide, high] = was; gl.bindTexture(gl.TEXTURE_2D, films[0]); given(...right); gl.uniform1i(place.layered, lit ? 1 : 0);
        return true;
      },
      forget() { for (const each of copies.values()) spare.push(each); copies.clear(); },
      // Another picture of the film, and what its second layer adds, for what `act` makes of it: what there was is there again after.
      aside(video, light, act) {
        if (it.lost) return;
        const was = [has, wide, high, ratio, mips, filter, right, lit]; films.reverse(); filter = 0;
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, films[0]); if (light !== lit) it.layer(light);
        if (it.take(video)) act();
        films.reverse(); [has, wide, high, ratio, mips, filter, right] = was; gl.bindTexture(gl.TEXTURE_2D, films[0]); given(...right); if (was[7] !== lit) it.layer(was[7]);
      },
      // The same picture as the box gives them, 960 x 540 at most, blue, green, red and one more byte for each point; null if
      // one is still on its way. With `kind`, how its light is told, `tops` has what is measured of the film's own points (NUMBERS), CELLS blocks of
      // them four times: in the small picture a glint is lost, and its points are not as light as those they are made of. `of`: how wide and
      // high the picture they are of is; `fit`: how much of 16:9 it has, across and down.
      // `spot`: a place of the picture, from 0 to 1: `spot` has the three colours, two bytes each, of the strongest of the film's points there.
      async read(to = SMALL, kind = "", spot = null) {
        if (!has || it.lost || reading) return null;
        reading = true; const main = to[0] * to[1] * 4, size = main + (kind ? 4 * each + 8 : 0), of = [wide, high], fit = [Math.min(1, ratio * 9 / 16), Math.min(1, 16 / 9 / ratio)];
        try {
          gl.bindFramebuffer(gl.FRAMEBUFFER, frame); gl.viewport(0, 0, ...to); smaller(false); set(3, "pq", [0, 0, 0, 0], true, to); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
          const buffer = kept.pop() || gl.createBuffer();
          gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buffer); gl.bufferData(gl.PIXEL_PACK_BUFFER, size, gl.STREAM_READ);
          gl.readPixels(0, 0, ...to, gl.RGBA, gl.UNSIGNED_BYTE, 0);
          if (kind) {
            gl.bindFramebuffer(gl.FRAMEBUFFER, second); gl.viewport(0, 0, ...CELLS); also((there) => { gl.uniform1i(there.kind, KIND[kind] || 0); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); });
            for (const k of FOUR) { gl.readBuffer(gl.COLOR_ATTACHMENT0 + k); gl.readPixels(0, 0, ...CELLS, gl.RGBA, gl.UNSIGNED_BYTE, main + k * each); }
            if (spot) { gl.bindFramebuffer(gl.FRAMEBUFFER, under); gl.viewport(0, 0, 2, 1); set(5, kind, [...spot, 0, 0], true, to); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); gl.readPixels(0, 0, 2, 1, gl.RGBA, gl.UNSIGNED_BYTE, main + 4 * each); }
          }
          gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
          const done = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); gl.flush();
          for (let k = 0; k < 100 && gl.clientWaitSync(done, 0, 0) === gl.TIMEOUT_EXPIRED; k++) await sleep(2);
          gl.deleteSync(done);
          const data = new Uint8Array(size);
          gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buffer); gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, data); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null);
          kept.push(buffer);
          return it.lost ? null : kind ? Object.assign(data.subarray(0, main), { of, fit, tops: data.subarray(main, main + 4 * each), spot: spot && { at: spot, data: data.subarray(main + 4 * each) } }) : data;
        } finally { reading = false; }
      },
    };
    canvas.addEventListener("webglcontextlost", () => { it.lost = true; });
    return it;
  }

  // ---- playing it
  const mime = (codec) => `video/mp4; codecs="${codec}"`;
  function player() {
    const video = document.createElement("video");
    Object.assign(video, { muted: true, playsInline: true, disableRemotePlayback: true, preload: "auto" });
    video.setAttribute("aria-hidden", "true"); video.tabIndex = -1;
    video.style.cssText = "position:fixed;left:0;top:0;width:2px;height:2px;opacity:0;pointer-events:none;z-index:-1";
    document.body.append(video);
    return video;
  }
  async function attach(video, codec) { // an empty film, to be filled
    const media = new Source(), url = URL.createObjectURL(media), open = once(media, "sourceopen", 5000);
    video.src = url; await open; URL.revokeObjectURL(url);
    return [media, media.addSourceBuffer(mime(codec))];
  }
  const joined = (parts) => { const all = new Uint8Array(parts.reduce((n, p) => n + p.length, 0)); let at = 0; for (const p of parts) { all.set(p, at); at += p.length; } return all; };

  /* Whether this browser plays such a film and tells its colours as they are: the video `url` has 32 of them in 8 columns
     and 4 rows, `right` their numbers. What stands against it; or, if nothing does, by how much it takes the video's numbers too low (painter's `low`). */
  async function can(paint, url, codec, right) {
    if (!Source || !paint || !Source.isTypeSupported(mime(codec))) return "not decoded here";
    const video = player(); paint.low = 0;
    try {
      const answer = await fetch(url), data = await answer.arrayBuffer(), [media, buffer] = await attach(video, codec);
      buffer.appendBuffer(data); await once(buffer, "updateend", 5000); media.endOfStream();
      const there = once(video, "seeked", 5000);
      video.currentTime = buffer.buffered.start(0) + 0.25; await there;
      let off = 0;
      for (let k = 0; k < 40; k++) { // the picture may come a little later
        await sleep(50);
        if (!paint.take(video, [1, 0, 0, 0, 1, 0, 0, 0, 1])) continue;
        const found = await paint.read(); if (!found) continue;
        off = 0; let sum = 0, all = 0;
        right.forEach((rgb, i) => { const at = 4 * (((((i >> 3) + 0.5) * SMALL[1] / 4) | 0) * SMALL[0] + (((i % 8 + 0.5) * SMALL[0] / 8) | 0)); rgb.forEach((v, c) => { const it_ = found[at + 2 - c]; off = Math.max(off, Math.abs(it_ - v)); if (v > 8 && v < 247) { sum += LIFT[c] * (v - it_) * 1023 / 255; all += LIFT[c] * LIFT[c]; } }); });
        if (off <= 4) return Math.min(2, Math.max(0, sum / all));
      }
      return off ? "colours off by " + off : "no picture";
    } catch (e) { return String(e.message || e); } finally { video.remove(); video.removeAttribute("src"); video.load(); }
  }

  /* A film that goes as the one Kodi plays. `time()`: {at: seconds, held, since: milliseconds it has gone on without a jump},
     or null while that is not known; `told(what)`: "live" once it goes with it, "waits" when it does not any more, "slow"
     for a connection too slow for it, "never" if it cannot be had, "failed"; `picture()`: another one is there. It stops
     by itself for the last three.
     `join`: what makes one picture of Dolby Vision's two layers (layers.js), if the film has them: the second is played a
     little ahead of the first, and waits for it.
     Of a film that Kodi streams the box has some seconds only, those Kodi has just downloaded (tapfilm.py): what comes begins
     as a rule a little later than what is shown (`about.from`), and may have holes. It waits for what is there, then. */
  const AHEAD = 8, LEAST = 1.2, BEHIND = 4, WHOLE = 512 << 10, EARLY = 0.1, HOLE = 0.4;
  /* Told to forget what is before a time, a browser goes on up to the next picture that needs no other: those on show go too where
     that one is still to come. So it is only told of one that is there already. Their times, as they go by to the browser. */
  function turns() {
    const HEAD = 100; // bytes of a "moof" before its rows, see hevc.piece()
    let part = new Uint8Array(0), skip = 0, scale = 0, keys = [];
    const box = (all, size) => {
      const v = new DataView(all.buffer, all.byteOffset, all.length), kind = String.fromCharCode(...all.subarray(4, 8));
      if (kind === "moov") for (let k = 8; !scale && k < size - 24; k++) if (v.getUint32(k) === 0x6d646864) scale = v.getUint32(k + 16); // "mdhd"
      if (kind !== "moof" || !scale || size < HEAD) return;
      const each = v.getUint32(48), count = v.getUint32(84); let due = v.getUint32(64) * 2 ** 32 + v.getUint32(68);
      for (let k = 0, at = 92; k < count && at + 12 <= size; k++, at += 12, due += each) if (v.getUint32(at + 4) === 0x02000000) keys.push((due + v.getInt32(at + 8)) / scale);
      if (keys.length > 4000) keys = keys.slice(-2000);
    };
    return {
      anew() { part = new Uint8Array(0); skip = 0; },
      pass(data) {
        for (let at = 0; at < data.length;) {
          if (skip) { const some = Math.min(skip, data.length - at); skip -= some; at += some; continue; }
          const size = part.length < 8 ? 8 : new DataView(part.buffer).getUint32(0), some = data.subarray(at, at + size - part.length);
          part = joined([part, some]); at += some.length;
          if (part.length < 8) return;
          const all = new DataView(part.buffer).getUint32(0), kind = String.fromCharCode(...part.subarray(4, 8));
          if (all < 8) { skip = Infinity; return; }
          if (kind !== "moof" && kind !== "moov") { skip = all - 8; part = new Uint8Array(0); } else if (part.length === all) { box(part, all); part = new Uint8Array(0); }
        }
      },
      forget(buffer, until) { // what is before that time, as far as may be
        if (!buffer || buffer.updating) return;
        const b = buffer.buffered; let last = null;
        for (const key of keys) if (key <= until && (last === null || key > last)) for (let i = 0; i < b.length; i++) if (key >= b.start(i) - 0.05 && key < b.end(i)) last = key;
        if (last === null || last - b.start(0) < 0.5) return;
        try { buffer.remove(0, last - 0.001); } catch (e) { /* the next time */ }
        keys = keys.filter((key) => key >= last - 0.001);
      },
    };
  }
  function play({ url, time, told, picture, join }) {
    const video = player(), main = { video, queue: [], turns: turns() }, stats = { speed: 0, need: 0, ahead: 0, size: null }, errors = 3;
    let turn = 0, stop = null, base = 0, buffer = null, media = null, waiting = 0, live = false, over = false;
    let side = null, parted = 0, tried = 0; // the second layer: its video as `main`, since when it is not there for the first, and how often it was sought for that
    let answered = false; // whether the box has said what there is
    let streamed = false, known = 0, again = 0; // whether it is one of those, the last jump that was gone along with, and when more may be asked for
    let started = false, ended = false, begun = 0, asked = 0, soughtAt = 0, lead = 0.35, most = AHEAD, stalled = 0, hungry = 0, got = 0, starved = 0, wrong = 0, reached = -1;
    const now = () => performance.now();
    const say = (what, why) => {
      if (what === "live" || what === "waits") { if (live === (what === "live")) return; live = what === "live"; }
      else close();
      told(what, why);
    };
    const filled = (at) => { if (!buffer || !video.buffered) return null; const b = buffer.buffered; for (let i = 0; i < b.length; i++) if (at >= b.start(i) - 0.05 && at < b.end(i)) return [b.start(i), b.end(i)]; return null; };
    const ahead = () => { // seconds there are from there on, small holes left aside
      const t = time(); if (!t || !buffer) return 0;
      const b = buffer.buffered, at = Math.max(base + t.at, video.currentTime); let end = null;
      for (let i = 0; i < b.length; i++) if (end === null ? at >= b.start(i) - HOLE && at < b.end(i) : b.start(i) - end <= HOLE) end = b.end(i);
      return end === null ? 0 : end - base - t.at;
    };
    // What is asked for again begins with a picture that needs no other; those shown just before it that need the ones before
    // them are not with it: a browser stops at such a small hole. The time to go on from, null if it does not stand at one.
    const beyond = (video, buffer) => {
      const b = buffer.buffered, at = video.currentTime;
      for (let i = 1; i < b.length; i++) if (at > b.end(i - 1) - 0.06 && at < b.start(i) && b.start(i) - b.end(i - 1) <= HOLE) return b.start(i) + 0.002;
      return null;
    };
    const much = () => { const t = time(), b = t && buffer && buffer.buffered; let all = 0; for (let i = 0; b && i < b.length; i++) all += Math.max(0, b.end(i) - Math.max(b.start(i), base + t.at)); return all; }; // seconds there are, holes or not
    const after = (at) => { const b = buffer.buffered; for (let i = 0; i < b.length; i++) if (b.start(i) > at) return b.start(i); return null; }; // where the next part begins

    async function fill(own, lane, mine) { // what came is given to the browser, as much at once as there is
      const { video, queue } = lane;
      while (own === turn && !over && (lane === main || lane === side)) {
        if (!queue.length || mine.updating) { await sleep(4); continue; }
        const data = joined(queue.splice(0)); if (lane === main) waiting = 0;
        lane.turns.pass(data);
        for (;;) {
          try { mine.appendBuffer(data); break; } catch (e) {
            if (own !== turn || over) return;
            if (e.name !== "QuotaExceededError") throw e;
            most = Math.max(2, most * 0.7); // this device keeps less
            lane.turns.forget(mine, video.currentTime - 0.2);
            await sleep(250); while (mine.updating) await sleep(10);
          }
        }
      }
    }
    // What comes in parts: one byte that tells what it is, four how long it is, then it (film.py Given.parts()).
    const sorter = (own) => {
      const head = new DataView(new ArrayBuffer(5)); let count = 0, had = 0, kind = 0, left = 0, kept = [];
      return (data) => {
        for (let at = 0; at < data.length;) {
          if (had < 5) { head.setUint8(had++, data[at++]); if (had === 5) { kind = head.getUint8(0); left = head.getUint32(1, true); kept = []; if (!left) had = 0; } continue; }
          const part = data.subarray(at, at + left); at += part.length; left -= part.length;
          if (kind === 0) main.queue.push(part); else if (kind === 1) { if (side) side.queue.push(part); } else kept.push(part);
          if (left) continue;
          had = 0; if (!join) continue;
          if (kind === 0 && ++count > 3 && !side) { alone("no second layer in it"); continue; } // it begins before the first pictures
          if (kind === 2) join.tell(joined(kept)); else if (kind === 3) beside(own, JSON.parse(new TextDecoder().decode(joined(kept))));
        }
      };
    };
    function beside(own, about) { // the second layer begins
      if (side && side.own === own) return; // it goes on
      if (!Source.isTypeSupported(mime(about.codec)) || !video.requestVideoFrameCallback) { alone("not decoded here: " + about.codec); return; }
      const lane = side = { own, video: side ? side.video : player(), queue: [], buffer: null, turns: turns() };
      if (!lane.video.seen) { lane.video.seen = true; lane.video.requestVideoFrameCallback(second); lane.video.addEventListener("error", () => { if (side && lane.video.error && lane.video.src) alone("decoder: " + lane.video.error.message); }); }
      attach(lane.video, about.codec).then(([, its]) => { if (own === turn && lane === side) { lane.buffer = its; return fill(own, lane, its); } }).catch((e) => { if (lane === side && !over) alone(String(e.message || e)); });
    }
    const drop = (video) => { video.pause(); video.removeAttribute("src"); video.load(); video.remove(); };
    function alone(why) { // the first layer has to do
      stats.alone = why; join = null; if (side) { const { video } = side; side = null; drop(video); }
      if (!over && live) picture();
    }
    function second(_, meta) {
      if (over || !side) return;
      side.video.requestVideoFrameCallback(second);
      if (join.side(side.video, meta.mediaTime)) { parted = tried = 0; picture(join.at); }
    }
    function beat(at) { // the second layer kept with the first, a little ahead of it
      if (!join) return;
      if (join.lost || join.why) { alone(join.why || "the graphics chip was taken away"); return; }
      join.forget(video.currentTime - 3 * BEHIND);
      if (!side || !side.buffer) { if (started && at - begun > 9000) alone("no second layer comes"); return; }
      const v = side.video, b = side.buffer.buffered, want = video.currentTime + (video.paused ? 0 : EARLY), off = v.currentTime - want;
      if (b.length && v.currentTime - b.start(0) > 3 * BEHIND) side.turns.forget(side.buffer, v.currentTime - BEHIND);
      let there = false; for (let i = 0; i < b.length; i++) there = there || want >= b.start(i) - 0.05 && want < b.end(i);
      if (!started || !there || v.seeking) return;
      if (!video.paused) { const on = beyond(v, side.buffer); if (on !== null) { v.currentTime = on; return; } }
      if (video.paused || video.seeking) { if (!v.paused) v.pause(); if (Math.abs(off) > 0.001) v.currentTime = want; }
      else if (Math.abs(off) > 0.4) v.currentTime = want + EARLY;
      else {
        if (v.paused) v.play().catch(() => {});
        const rate = video.playbackRate * (Math.abs(off) < 0.02 ? 1 : 1 - Math.max(-0.2, Math.min(0.2, 2 * off))); if (Math.abs(v.playbackRate - rate) > 0.003) v.playbackRate = rate;
      }
      if (parted && at - parted > 1500 && !video.seeking && video.readyState > 2) { // they do not meet
        if (++tried > 3) { alone("the second layer does not follow"); return; }
        parted = at; v.currentTime = want + 0.02;
      }
    }
    function open(at) { // from there on, afresh
      const t = time(); known = t ? now() - t.since : now();
      say("waits"); answered = started = ended = false; begun = now(); again = 0; hungry = got = starved = 0; main.queue = []; waiting = 0; buffer = null; reached = -1; parted = tried = 0; if (join) join.clear();
      return load(++turn, at, true);
    }
    // What comes from the box, from there on; `fresh` for a film just opened, else after what is there already: the box lets
    // go of a page that does not read for long, as while the film is held, and a network may be gone for a moment.
    async function load(own, at, fresh) {
      if (stop) stop.abort();
      const mine = stop = new AbortController();
      try {
        const answer = await fetch(url + "?at=" + Math.max(0, at).toFixed(3) + (join ? "&both" : ""), { signal: mine.signal, cache: "no-store" });
        if (!answer.ok || !answer.body) throw new Error("status " + answer.status);
        const reader = answer.body.getReader(); let head = new Uint8Array(0), size = -1;
        while (size < 0 || head.length < 4 + size) {
          const { done, value } = await reader.read(); if (done) throw new Error("cut short");
          head = joined([head, value]); if (size < 0 && head.length >= 4) size = new DataView(head.buffer).getUint32(0, true);
        }
        if (own !== turn) return;
        const about = JSON.parse(new TextDecoder().decode(head.subarray(4, 4 + size)));
        if (!about.again) answered = true;
        if (about.none && streamed && !fresh) { ended = true; wrong = 0; return; } // what there is goes on
        if (about.none && about.again) throw new Error(about.none);
        if (about.none || !Source.isTypeSupported(mime(about.codec))) { say("never", about.none || "not this browser: " + about.codec); return; }
        if (fresh) {
          base = about.base; shown = given = null; streamed = about.from !== undefined; stats.size = about.size; stats.need = about.mbit || 0; stats.every = about.every;
          const [source, its] = await attach(video, about.codec);
          if (own !== turn) return;
          media = source; buffer = its; main.turns = turns();
          fill(own, main, its).catch((e) => { if (own === turn && !over) say("failed", String(e.message || e)); });
        } else for (const [lane, its] of [[main, buffer], [side, side && side.buffer]]) { // what was cut short in the middle goes: it begins anew
          if (!lane || !its) continue;
          lane.queue.length = 0; lane.turns.anew(); if (lane === main) waiting = 0;
          while (its.updating) { await sleep(4); if (own !== turn || over || mine.signal.aborted) return; }
          try { its.abort(); } catch (e) { /* it is not open any more: that is told */ }
        }
        const take = about.parts ? sorter(own) : (data) => main.queue.push(data);
        ended = false; take(head.slice(4 + size));
        for (;;) {
          while (own === turn && !over && !mine.signal.aborted && (much() > most || waiting > 16 * WHOLE)) await sleep(60);
          if (own !== turn || over || mine.signal.aborted) return;
          const sent = now(), { done, value } = await reader.read();
          if (own !== turn || over || mine.signal.aborted) return;
          if (done) { ended = true; wrong = 0; again = now() + 300; break; } // it may be that the film goes elsewhere: that is told a little later
          hungry += now() - sent; got += value.length; waiting += value.length; take(value);
          if ((got > 1 << 20 || hungry > 1500) && hungry > 0) stats.speed = got * 8 / hungry / 1000;
          if (got > 12 << 20) { got /= 2; hungry /= 2; } // the last ones count
        }
      } catch (e) {
        if (own !== turn || over || mine.signal.aborted) return;
        if (++wrong > errors) { say("failed", String(e.message || e)); return; }
        await sleep(500 * wrong); // once more
        const t = time(); if (own === turn && !over && t) { if (buffer && much() > 0) load(own, last_(), false); else open(t.at); }
      }
    }
    const last_ = () => { const b = buffer && buffer.buffered; return b && b.length ? b.end(b.length - 1) - base : 0; };
    const jump = (to) => { if (filled(base + to)) { soughtAt = now(); video.currentTime = base + to; } else open(to); };
    let last = 0;
    // While the page is hidden a browser shows no picture, and may stop the video by itself: it rests, but what comes is kept
    // up with the film, for the video to go on at once.
    let rested = false;
    function rest() {
      rested = true;
      const t = time(); if (!t || !buffer) return;
      const until = base + t.at - BEHIND;
      for (const lane of [{ video, buffer, turns: main.turns }, side]) {
        if (!lane || !lane.buffer) continue;
        if (!lane.video.paused) lane.video.pause();
        const b = lane.buffer.buffered;
        if (b.length && until - b.start(0) > 2 * BEHIND) lane.turns.forget(lane.buffer, until);
      }
      if (join) join.forget(until - 2 * BEHIND);
      more(t, now());
    }
    function more(t, at) { // it ended for now, and there may be more
      if (!ended || t.held || main.queue.length || buffer.updating || !(streamed ? much() < most && at > again : ahead() < AHEAD / 2 && last_() > reached + 0.5)) return;
      reached = streamed ? Math.max(last_(), t.at) : last_(); again = at + 1500; load(turn, reached, false);
    }
    /* While the film is held: its pictures from `from` to `to`, of what is there already, each given to `got(at, video)` for a small
       one of it. The video goes on from there, then back to where it was; nobody is told of these pictures, and the second layer
       does not move. Whether it had all of them. It ends as soon as the film goes elsewhere. */
    let looking = null, strayed = false, walking = 0; // strayed: one of those may still come; walking: since when it goes on to the picture it is held at
    let shown = null, given = null, aimed = { at: null, since: 0, tries: 0 }; // the video's picture, the last one told of, and where it was sent while held
    // How many pictures further than the one there is that of the film's time is; a time told a hair too early is the next one's.
    const further = (t) => (shown === null ? null : Math.floor((base + t.at + 0.003 - shown) * 1000 / (stats.every || 42) + 0.02));
    const give = (at) => {
      given = at;
      if (join) { if (join.main(video, at)) parted = tried = 0; else { parted = parted || now(); return; } }
      picture(at === null ? undefined : at);
    };
    async function look(from, to, got) {
      const t = time(), home = t && t.at, b = t && filled(base + home);
      if (looking || over || !live || !b || !t.held || !video.paused || video.seeking || !video.requestVideoFrameCallback) return false;
      const mine = looking = { home, stop: false, came: null, end() { mine.stop = true; if (mine.came) mine.came(null); } };
      const next_ = (ms) => new Promise((done) => {
        const timer = setTimeout(() => mine.came(null), ms);
        mine.came = (at) => { clearTimeout(timer); mine.came = null; done(mine.stop || over || at === null ? null : at - base); };
      });
      const goes = async (to) => {
        video.currentTime = base + to + 0.001;
        for (;;) { const at = await next_(4000); if (at === null || Math.abs(at - to) < 0.1) return at; }
      };
      from = Math.max(from, b[0] - base); to = Math.min(to, b[1] - base - 0.002); let at = home;
      if (from < home - 0.005) { at = await goes(from); if (at !== null) got(at, video); }
      if (at !== null && at < to - 0.005) {
        video.playbackRate = 1; video.play().catch(() => {});
        while (at !== null && at < to - 0.005) { at = await next_(1500); if (at !== null) got(at, video); }
        video.pause();
      }
      if (!mine.stop && !over) await goes(home);
      looking = null; strayed = true;
      if (!over) steer();
      return at !== null;
    }
    const jumps = [], restless = (t, at) => { // sought again and again, as fast forward does: once it goes on evenly
      while (jumps.length && at - jumps[0] > 5000) jumps.shift();
      return jumps.length > 2 && t.since < 1200;
    };
    function steer() {
      if (over) return;
      if (document.hidden) { if (looking) looking.end(); rest(); return; }
      if (looking) { const t = time(); if (!t || !t.held || Math.abs(t.at - looking.home) > 0.0105) looking.end(); return; }
      const t = time(), at = now(), whole = () => !join || parted === 0 && join.count > 0;
      if (rested) { // and now it goes on
        if (!t || !buffer) { begun = begun && at; rested = false; return; }
        rested = started = false; begun = asked = at; stalled = soughtAt = starved = parted = tried = 0;
        if (!filled(base + t.at + (t.held ? 0 : lead))) say("waits");
      }
      beat(at);
      if (!t || !buffer) { if (begun && at - begun > 9000) say("slow", { speed: stats.speed }); return; }
      const b = buffer.buffered, to = t.at + (t.held ? 0 : lead);
      stats.ahead = ahead();
      more(t, at);
      if (streamed && !filled(base + to) && after(base + to) !== null) { // it is there from later on
        if (started) { started = false; video.pause(); say("waits"); }
        begun = at;
        if (at - t.since > known + 100 && t.since > 400) open(t.at); // but not for a film that went elsewhere meanwhile
        return;
      }
      if (started && filled(base + to)) known = at - t.since;
      if (!started) {
        if (filled(base + to)) { started = true; stalled = 0; asked = at; jump(to); }
        else if (b.length && b.start(0) > base + to + 0.2 || at - begun > 1500 && b.length && base + t.at > b.end(b.length - 1) + 20) open(t.at);
        else if (at - begun > 9000 || !streamed && at - begun > 3000 && hungry > 2000 && stats.speed < 1.2 * stats.need) say("slow", { speed: stats.speed });
        return;
      }
      if (b.length && video.currentTime - b.start(0) > 3 * BEHIND) main.turns.forget(buffer, video.currentTime - BEHIND);
      if (!t.held && !video.seeking) { const on = beyond(video, buffer); if (on !== null) { video.currentTime = on; return; } }
      if (video.seeking || video.readyState < 2) {
        if (!stalled) stalled = at;
        if (at - stalled > (video.seeking ? 6000 : 2500)) { say("slow", { speed: stats.speed }); return; }
        if (at - stalled > 400) say("waits");
        return;
      }
      if (soughtAt) { lead = Math.min(2, Math.max(0.1, 0.5 * lead + 0.6 * (at - soughtAt) / 1000)); soughtAt = 0; } // how long it takes to go there
      stalled = 0;
      const off = video.currentTime - base - t.at;
      if (t.held) {
        const every = (stats.every || 42) / 1000, n = further(t), again = aimed.at === t.at;
        if (walking && n > 0 && at - walking < 1200) return;
        walking = 0; if (!video.paused) video.pause();
        if (n === 0 || n === null && Math.abs(off) <= 0.021 || again && aimed.tries > 2) { if (n === 0 && given !== shown) give(shown); if (whole()) say("live"); return; }
        if (again && at - aimed.since < 300) return; // it is on its way
        const near = Math.abs(off) < 2 && filled(base + t.at); // a few pictures further or back, one after the other: nothing that wears it out
        if (!near && restless(t, at)) { say("waits"); return; }
        aimed = { at: t.at, since: at, tries: again ? aimed.tries + 1 : 1 };
        if (n > 0 && n * every < 0.4 && live && near && !again) { walking = at; video.playbackRate = every < 0.03 ? 0.5 : 1; video.play().catch(() => { walking = 0; }); return; } // the next ones: sooner there than by seeking
        if (!near) jumps.push(at);
        jump(n === null || !near ? t.at + 0.004 : shown - base + (n + 0.5) * every); // the middle of it
        return;
      }
      walking = 0;
      if (video.paused) {
        if (Math.abs(off) > lead + 0.6) jump(t.at + lead); else if (off < 0.03) { video.playbackRate = 1; video.play().catch((e) => { if (!over && e.name === "NotAllowedError") say("failed", "not allowed to play"); }); }
        return;
      }
      if (Math.abs(off) > 0.5) { if (restless(t, at)) say("waits"); else if (at - last > 700) { last = at; jumps.push(at); jump(t.at + lead); } return; }
      const far = Math.abs(off), rate = far < 0.012 ? 1 : far < 0.06 ? 1 - off : 1 - Math.max(-0.25, Math.min(0.25, 2 * off)); // no sound here: nothing to hear of it
      if (Math.abs(video.playbackRate - rate) > 0.003) video.playbackRate = rate;
      if (video.readyState > 2 && Math.abs(off) < 0.3 && whole()) say("live");
      // Not enough comes for what is shown: before it stops. But what is streamed may come no quicker than Kodi gets it.
      if (!ended && stats.ahead < LEAST && at - asked > 3000 && !streamed) { if (!starved) starved = at; if (at - starved > 700) say("slow", { speed: stats.speed }); } else starved = 0;
    }
    const each = (_, meta) => {
      if (over) return;
      next();
      if (looking) { shown = meta.mediaTime; if (looking.came) looking.came(shown); return; }
      shown = meta ? meta.mediaTime : null;
      const t = time(), n = meta && t && t.held ? further(t) : 0;
      if (walking && n <= 0) { walking = 0; video.pause(); }
      if (strayed && n) return;
      strayed = false; give(shown);
    };
    const next = () => { if (video.requestVideoFrameCallback) video.requestVideoFrameCallback(each); else requestAnimationFrame(each); };
    video.addEventListener("error", () => { if (!over && video.error && video.src) say("failed", "decoder: " + video.error.message); });
    const timer = setInterval(steer, 80);
    function close() {
      if (over) return;
      over = true; live = false; turn++; clearInterval(timer);
      if (stop) stop.abort();
      drop(video); if (side) drop(side.video);
    }
    next();
    (async () => { let t = time(); for (let k = 0; k < 100 && !t && !over; k++) { await sleep(50); t = time(); } if (!over) { if (t) open(t.at); else say("failed", "no time told"); } })();
    // `source`: what the picture is on; `joined`: whether that is of both layers
    // `has`: whether it has the film's picture at that time already; `look`: above; `steer`: it goes at once where the film is.
    const has = (at) => { const b = filled(base + at); return !!b && base + at > b[0] - 0.001 && base + at < b[1] - 0.005; };
    return { video, stats, close, look, has, steer, get looking() { return looking; }, get at() { return shown === null ? null : shown - base; }, get source() { return join ? join.canvas : video; }, get joined() { return !!join; }, get base() { return base; }, get live() { return live; }, get waiting() { return !live && (!answered || streamed && much() > 0); }, get over() { return over; }, get off() { const t = time(); return t ? video.currentTime - base - t.at : null; } };
  }

  return { painter, can, play, lift, SMALL, CELLS, LIGHT };
})();
