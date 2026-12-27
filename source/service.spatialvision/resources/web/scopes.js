/* The clouds of the tools (waveform, RGB parade, CIE diagram, vectorscope) and the histogram, drawn by the graphics chip: each point of the
 * video is put in its place, counted there, and the count made a light. A place is a pixel of the display, no more, no less.
 *
 * From the film itself (film.js), a point is four of its own, put together: finer than the 256 steps a browser tells. Two
 * millions of them at most, fewer where the chip needs too long. From the box's copy, all it has. Where this cannot be
 * done at all, picture.js draws them itself.
 */
"use strict";
const Scopes = (function () {
  const PUT = `#version 300 es
precision highp float; precision highp int; precision highp sampler2D;
uniform sampler2D film; uniform int what; uniform ivec2 grid; uniform vec4 area; uniform mat3 fix, on; uniform vec3 base; uniform bool turned; uniform vec2 size, over;
LIGHT
void main() {
  ivec2 at = ivec2(gl_VertexID % grid.x, gl_VertexID / grid.x);
  uint h = uint(gl_VertexID) * 2654435761u; h ^= h >> 15; h *= 2246822519u; h ^= h >> 13; h *= 3266489917u; h ^= h >> 16;
  vec4 any = vec4(h & 255u, (h >> 8) & 255u, (h >> 16) & 255u, h >> 24) / 256.0 - 0.498;
  vec3 v = textureLod(film, mix(area.xy, area.zw, (vec2(at) + 0.5) / vec2(grid)), 0.0).rgb;
  v = fix * (turned ? v.bgr : v) + base; v = clamp(v + added(v) + any.xyz / 255.0, 0.0, 1.0); // anywhere in its step, always at the same place: else, lines and a grid
  gl_PointSize = 1.0; gl_Position = vec4(2.0, 2.0, 2.0, 1.0); // nowhere
  vec2 to; float across = (float(at.x) + 0.5 + any.w) / float(grid.x);
  if (what > 0 && what < 4 && kind == 0) to = vec2(across, v[what - 1]);
  else {
    vec3 c = nits(v);
    if (what == 0) to = vec2(across, curve(dot(c, LUMA)));
    else if (what == 6) to = vec2(curve(dot(c, LUMA)), any.w + 0.498); // the histogram: a bar, and anywhere up
    else if (what < 4) { c = told(v); to = vec2(across, curve(c[what - 1])); }
    else if (what == 4) {
      float y = dot(c, LUMA); if (y <= 0.3) return;
      vec3 p = on * vec3(dot(c, vec3(0.6370, 0.1446, 0.1689)), y, dot(c, vec3(0.0, 0.0281, 1.0610)));
      to = p.xy / p.z; if (to.x < 0.0 || to.y < 0.0 || to.x >= 1.0 || to.y >= 1.0) return;
    } else {
      float l = dot(v, kind == 2 ? vec3(0.2126, 0.7152, 0.0722) : LUMA); vec2 u = vec2(v.b - l, v.r - l) * over; // the video's own numbers, as a vectorscope has them
      if (dot(u, u) >= 1.0) return;
      to = 0.5 + 0.5 * u;
    }
  }
  gl_Position = vec4((floor(clamp(to * size, vec2(0.0), size - 1.0)) + 0.5) / size * 2.0 - 1.0, 0.0, 1.0);
}`;
  const ONE = `#version 300 es
precision mediump float; out vec4 n; void main() { n = vec4(1.0); }`;
  const ACROSS = `#version 300 es
in vec2 p; void main() { gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }`;
  // A soft dot: a pixel, and part of those around it; how strong that is; and, of the waveform, how much it shines at that height.
  const DOT = `#version 300 es
precision highp float; precision highp sampler2D;
uniform sampler2D count; uniform vec2 size, gain, up; uniform float each, few, mid;
float at(ivec2 p) { return p.x < 0 || p.y < 0 || p.x >= int(size.x) || p.y >= int(size.y) ? 0.0 : texelFetch(count, p, 0).r; }
float soft(ivec2 p) { float n = 0.0; for (int b = -1; b < 2; b++) for (int a = -1; a < 2; a++) n += at(p + ivec2(a, b)) * (a == 0 ? mid : 1.0) * (b == 0 ? mid : 1.0); return n; }
float strong(float n) { return min(1.0, 0.26 * (1.0 - exp(-n * few)) + log(1.0 + n * each * gain.y) * gain.x); }
float shines(float height) { return clamp((height - up.x) / (up.y - up.x), 0.0, 1.0); }
`;
  // The glow of the waveform, as plots.py has it: how much each of its places has of what shines, then the same with those around.
  const SHINES = DOT + `uniform vec2 cells; out vec4 to;
void main() {
  vec2 cell = floor(gl_FragCoord.xy); float all = 0.0; to = vec4(0.0, 0.0, 0.0, 1.0); if (shines((cell.y + 1.0) / cells.y) == 0.0) return;
  for (int k = 0; k < 16; k++) { ivec2 p = ivec2((cell + (vec2(k & 3, k >> 2) + 0.5) / 4.0) / cells * size); all += shines((float(p.y) + 0.5) / size.y) * min(1.0, strong(soft(p)) * 1.95); }
  to.r = all / 16.0;
}`;
  const AROUND = `#version 300 es
precision highp float; precision highp sampler2D;
uniform sampler2D count; uniform vec2 cells; out vec4 to;
void main() {
  float all = 0.0, whole = 0.0; ivec2 p = ivec2(gl_FragCoord.xy), last = ivec2(cells) - 1;
  for (int k = 0; k < 49; k++) { ivec2 far = ivec2(k % 7, k / 7) - 3, q = p + far; float share = exp(-float(far.x * far.x + far.y * far.y) / 5.8); whole += share; if (q == clamp(q, ivec2(0), last)) all += share * texelFetch(count, q, 0).r; }
  to = vec4(texelFetch(count, p, 0).r, all / whole, 0.0, 1.0);
}`;
  const SHOW = DOT + `uniform int what, way; uniform vec2 from, cells, much; uniform vec3 part; uniform vec4 inks[4]; uniform mat3 off; uniform sampler2D shine; out vec4 to;
LIGHT
vec2 glow(ivec2 p) { return texelFetch(shine, clamp(p, ivec2(0), ivec2(cells) - 1), 0).rg; }
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy - from); float n = soft(p);
  if (what == 0 && way > 0) { // the waveform where it is not drawn as a parade is: picture.js WAYS
    vec2 q = (vec2(p) + 0.5) / size; float s = n == 0.0 ? 0.0 : strong(n), most = way == 2 ? shines(q.y) : 0.0, around = 0.0;
    float a = mix(part.z * pow(min(1.0, s / part.x), part.y), pow(min(1.0, s * 1.77), 1.15), most);
    if (way == 2 && q.y > up.x - 4.0 / cells.y) {
      q = q * cells - 0.5; ivec2 k = ivec2(floor(q)); q = fract(q);
      around = dot(mix(mix(glow(k), glow(k + ivec2(1, 0)), q.x), mix(glow(k + ivec2(0, 1)), glow(k + ivec2(1, 1)), q.x), q.y), much) * (1.0 - a);
    }
    to = vec4((mix(inks[0].rgb, inks[1].rgb, most) * a + inks[2].rgb * around) / 255.0, a + around); return;
  }
  if (n == 0.0) { to = vec4(0.0); return; }
  if (what > 0 && what < 4) { // dark where few are, then the channel's own colour, then nearly white
    float s = min(1.0, pow(n * each / gain.x, gain.y)); vec3 c = inks[0].rgb;
    for (int k = 0; k < 3; k++) if (s > inks[k].a) c = mix(inks[k].rgb, inks[k + 1].rgb, (s - inks[k].a) / (inks[k + 1].a - inks[k].a));
    float a = min(1.0, s * 4.0); to = vec4(c / 255.0 * a, a); return;
  }
  float a = strong(n); vec3 c = inks[0].rgb / 255.0; vec2 q = (vec2(p) + 0.5) / size;
  if (what == 4) { // each place in its own colour
    c = max(off * vec3(q, 1.0), 0.0); c = pow(c / max(most(c), 1e-4), vec3(1.0 / 1.8));
  } else if (what == 5) { vec2 u = q * 2.0 - 1.0; c = clamp(vec3(0.62 + u.y * 1.1, 0.62 - u.x * 0.25 - u.y * 0.45, 0.62 + u.x * 1.1), 0.0, 1.0); }
  to = vec4(c * a, a);
}`;
  // The histogram: how many points each bar has, all its lines put together, on a scale where ten times as many is always as far; the most of them; the bars.
  const EACH = `#version 300 es
precision highp float; precision highp sampler2D; uniform sampler2D count; uniform float times; out vec4 to;
void main() { float n = 0.0; int lines = textureSize(count, 0).y; for (int k = 0; k < lines; k++) n += texelFetch(count, ivec2(gl_FragCoord.x, k), 0).r; to = vec4(log(1.0 + n * times), 0.0, 0.0, 1.0); }`;
  const HIGHEST = `#version 300 es
precision highp float; precision highp sampler2D; uniform sampler2D count; out vec4 to;
void main() { float n = 0.0; int bars = textureSize(count, 0).x; for (int k = 0; k < bars; k++) n = max(n, texelFetch(count, ivec2(k, 0), 0).r); to = vec4(n, 0.0, 0.0, 1.0); }`;
  const BARS = `#version 300 es
precision highp float; precision highp sampler2D; uniform sampler2D count, most, inks; uniform vec2 from, bar; uniform float high; out vec4 to;
void main() {
  vec2 p = floor(gl_FragCoord.xy - from); float all = bar.x + bar.y, n = floor(p.x / all); to = vec4(0.0);
  if (p.x - n * all < bar.x && p.y < floor(texelFetch(count, ivec2(n, 0), 0).r / max(texelFetch(most, ivec2(0), 0).r, 0.0001) * high + 0.5)) to = vec4(texelFetch(inks, ivec2(n, 0), 0).rgb, 1.0);
}`;
  const POINTS = [2100000, 1050000, 520000, 230000, 100000]; // how many, by how fast the chip is

  function make(LIGHT) {
    const canvas = document.createElement("canvas"), gl = canvas.getContext("webgl2", { antialias: false, alpha: true, depth: false, stencil: false, powerPreference: "high-performance" });
    if (!gl) return null;
    const fine = gl.getExtension("EXT_color_buffer_float"); if (!fine && !gl.getExtension("EXT_color_buffer_half_float")) return null;
    const clock = gl.getExtension("EXT_disjoint_timer_query_webgl2"), whole = !!fine && !!gl.getExtension("EXT_float_blend"); // else half as fine: enough, the lightest places alone are less so
    const program = (above, below, names) => {
      const made = gl.createProgram();
      for (const [kind, words] of [[gl.VERTEX_SHADER, above], [gl.FRAGMENT_SHADER, below]]) {
        const s = gl.createShader(kind); gl.shaderSource(s, words.replace("LIGHT", LIGHT)); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { console.error(gl.getShaderInfoLog(s)); return null; }
        gl.attachShader(made, s);
      }
      gl.bindAttribLocation(made, 0, "p"); gl.linkProgram(made);
      if (!gl.getProgramParameter(made, gl.LINK_STATUS)) { console.error(gl.getProgramInfoLog(made)); return null; }
      gl.useProgram(made);
      return { made, at: Object.fromEntries(names.map((name) => [name, gl.getUniformLocation(made, name)])) };
    };
    const put = program(PUT, ONE, ["film", "what", "kind", "grid", "area", "fix", "base", "turned", "size", "over", "on", "second", "layered"]);
    const show = program(ACROSS, SHOW, ["count", "what", "size", "from", "gain", "each", "few", "mid", "inks", "off", "way", "part", "up", "much", "cells", "shine"]);
    if (!put || !show) return null;
    let glow = null; // made when it is first asked for: two programs, and what each gives
    const shine = () => {
      const hot = program(ACROSS, SHINES, ["size", "gain", "up", "each", "few", "mid", "cells"]), around = program(ACROSS, AROUND, ["cells"]);
      gl.useProgram(show.made); gl.uniform1i(show.at.shine, 2);
      return { hot, around, wide: 0, all: [0, 1].map(() => ({ to: texture(gl.NEAREST), frame: gl.createFramebuffer() })) };
    };
    const quad = gl.createVertexArray(), none = gl.createVertexArray(); gl.bindVertexArray(quad);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    let bars = null; // the histogram's: three programs, what the first two give, and where the points are counted
    const texture = (how) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, how], [gl.TEXTURE_MAG_FILTER, how], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); return t; };
    const film = texture(gl.LINEAR), count = texture(gl.NEAREST), frame = gl.createFramebuffer();
    let wide = 0, high = 0, cw = 0, ch = 0, own = 0, turned = false, fix = [1, 0, 0, 0, 1, 0, 0, 0, 1], level = 1, limit = 0, since = 0, slow = 0, idle = 0, cost = 0, waits = false, asked = [];
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); gl.disable(gl.BLEND);
    gl.activeTexture(gl.TEXTURE1); texture(gl.NEAREST); gl.activeTexture(gl.TEXTURE0); gl.useProgram(put.made); gl.uniform1i(put.at.second, 1);
    // How the points of the picture are taken: all there are, or as many as the chip has time for.
    const taken = (part) => {
      const a = own ? own * 9 / 16 : 1, fit = [Math.min(1, a), Math.min(1, 1 / a)], place = (v, k) => Math.min(1, Math.max(0, (v - 0.5) / fit[k & 1] + 0.5));
      const area = part.map(place), across = (area[2] - area[0]) * wide, down = (area[3] - area[1]) * high;
      const step = Math.max(own && wide > 2000 ? 2 : 1, Math.sqrt(across * down / POINTS[level]));
      return [area, [Math.max(1, Math.round(across / step)), Math.max(1, Math.round(down / step))]];
    };
    const send = (what, kind, area, grid, size) => { // each to its place in a picture so large
      gl.useProgram(put.made); gl.bindVertexArray(none); gl.bindTexture(gl.TEXTURE_2D, film); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
      gl.uniform1i(put.at.what, what); gl.uniform1i(put.at.kind, kind); gl.uniform2i(put.at.grid, ...grid); gl.uniform4f(put.at.area, ...area); gl.uniformMatrix3fv(put.at.fix, true, fix.slice(0, 9)); gl.uniform3f(put.at.base, fix[9] || 0, fix[10] ?? (fix[9] || 0), fix[11] ?? (fix[9] || 0));
      gl.uniform1i(put.at.turned, turned ? 1 : 0); gl.uniform2f(put.at.size, ...size);
      gl.drawArrays(gl.POINTS, 0, grid[0] * grid[1]); gl.disable(gl.BLEND);
    };
    const begins = () => { // how long the chip takes for this one is to be known
      if (!waits) since = since || performance.now();
      const query = clock && !waits ? gl.createQuery() : null; if (query) { asked.push(query); gl.beginQuery(clock.TIME_ELAPSED_EXT, query); } return query;
    };
    const grows = (w, h) => { if (canvas.width < w || canvas.height < h) { canvas.width = Math.max(canvas.width, w); canvas.height = Math.max(canvas.height, h); } };
    const target = (w, h, one) => { // a picture of numbers to draw on, `one` made again if it has not that size
      if (one && one.w === w && one.h === h) return one;
      one = one || { to: texture(gl.NEAREST), frame: gl.createFramebuffer() }; Object.assign(one, { w, h }); gl.bindTexture(gl.TEXTURE_2D, one.to);
      gl.texImage2D(gl.TEXTURE_2D, 0, whole ? gl.R32F : gl.R16F, w, h, 0, gl.RED, whole ? gl.FLOAT : gl.HALF_FLOAT, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, one.frame); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, one.to, 0);
      return gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE ? one : null;
    };
    const it = {
      ok: true, get cost() { return cost; }, get points() { return POINTS[level]; },
      layer(light) { // what Dolby Vision's second layer adds to the next pictures, as film.js has it
        if (!it.ok || gl.isContextLost()) return;
        gl.useProgram(put.made); gl.uniform1i(put.at.layered, light ? 1 : 0); if (!light) return;
        gl.activeTexture(gl.TEXTURE1); gl.texImage2D(gl.TEXTURE_2D, 0, gl.R32F, 256, 1, 0, gl.RED, gl.FLOAT, light); gl.activeTexture(gl.TEXTURE0);
      },
      film(video, right, as = 0) { // the picture the video is at; or one of the box's, what sets it right, and how much wider than high the video is
        if (!(video.videoWidth || video.width) || !it.ok) return;
        wide = video.videoWidth || video.width; high = video.videoHeight || video.height; own = as || wide / high; turned = false; fix = right || [1, 0, 0, 0, 1, 0, 0, 0, 1];
        gl.bindTexture(gl.TEXTURE_2D, film); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, video);
      },
      copy(data, size, right) { // blue, green, red for each point, and what sets them right
        if (!it.ok) return;
        const four = data.length === 4 * size[0] * size[1]; [wide, high] = size; own = 0; turned = true; if (right) fix = right; else fix = [1, 0, 0, 0, 1, 0, 0, 0, 1];
        gl.bindTexture(gl.TEXTURE_2D, film); gl.texImage2D(gl.TEXTURE_2D, 0, four ? gl.RGBA8 : gl.RGB8, wide, high, 0, four ? gl.RGBA : gl.RGB, gl.UNSIGNED_BYTE, data);
      },
      /* One cloud, `w` x `h` pixels, in the canvas given back, at its upper left. `part`: what is measured of the picture, from
         0 to 1 of 16:9; `kind`: 0 PQ, 1 HLG, 2 SDR; `look`: {gain, mid, inks, over; lie: {on, off}, where the CIE diagram has a colour, and which there is
         (picture.js); way: one of its WAYS, of the waveform}.
         Null: not here. */
      draw(what, w, h, part, kind, look) {
        if (!it.ok || !wide || gl.isContextLost()) { it.ok = it.ok && !gl.isContextLost(); return null; }
        const query = begins(); grows(w, h);
        if (cw < w || ch < h) {
          cw = Math.max(cw, w); ch = Math.max(ch, h); gl.bindTexture(gl.TEXTURE_2D, count);
          gl.texImage2D(gl.TEXTURE_2D, 0, whole ? gl.R32F : gl.R16F, cw, ch, 0, gl.RED, whole ? gl.FLOAT : gl.HALF_FLOAT, null);
          gl.bindFramebuffer(gl.FRAMEBUFFER, frame); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, count, 0);
          if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) { it.ok = false; if (query) gl.endQuery(clock.TIME_ELAPSED_EXT); return null; }
        }
        const [area, grid] = taken(part), many = grid[0] * grid[1];
        gl.bindFramebuffer(gl.FRAMEBUFFER, frame); gl.viewport(0, 0, w, h); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
        gl.useProgram(put.made); gl.uniform2f(put.at.over, ...(look.over || [1, 1])); if (look.lie) gl.uniformMatrix3fv(put.at.on, true, look.lie.on);
        send(what, kind, area, grid, [w, h]);
        const { way } = look, cells = [Math.max(2, Math.round(64 * w / h)), 64], told = (at) => {
          gl.uniform2f(at.size, w, h); gl.uniform2f(at.gain, ...look.gain); gl.uniform1f(at.mid, look.mid); gl.uniform1f(at.each, w * h / many / (look.mid + 2) ** 2);
          gl.uniform1f(at.few, Math.min(1, Math.sqrt(520000 / many)) * 16 / (look.mid + 2) ** 2 / 3.5); if (way) { gl.uniform2f(at.up, ...way.up); gl.uniform2f(at.cells, ...cells); }
        };
        gl.bindVertexArray(quad); gl.bindTexture(gl.TEXTURE_2D, count);
        if (way && way.much) {
          glow = glow || shine();
          if (glow.wide !== cells[0]) {
            glow.wide = cells[0];
            for (const { to, frame } of glow.all) { gl.bindTexture(gl.TEXTURE_2D, to); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, ...cells, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); gl.bindFramebuffer(gl.FRAMEBUFFER, frame); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, to, 0); }
          }
          const [one, other] = glow.all; gl.viewport(0, 0, ...cells);
          gl.bindFramebuffer(gl.FRAMEBUFFER, one.frame); gl.useProgram(glow.hot.made); told(glow.hot.at); gl.bindTexture(gl.TEXTURE_2D, count); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
          gl.bindFramebuffer(gl.FRAMEBUFFER, other.frame); gl.useProgram(glow.around.made); gl.uniform2f(glow.around.at.cells, ...cells); gl.bindTexture(gl.TEXTURE_2D, one.to); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
          gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, other.to); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, count);
        }
        gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, canvas.height - h, w, h);
        gl.useProgram(show.made); told(show.at); gl.uniform1i(show.at.way, way ? (way.much ? 2 : 1) : 0); if (way) { gl.uniform3f(show.at.part, ...way.part); if (way.much) gl.uniform2f(show.at.much, ...way.much); }
        gl.uniform1i(show.at.what, what); gl.uniform2f(show.at.from, 0, canvas.height - h);
        gl.uniform4fv(show.at.inks, look.inks.flat()); if (look.lie) gl.uniformMatrix3fv(show.at.off, true, look.lie.off); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        if (query) gl.endQuery(clock.TIME_ELAPSED_EXT);
        return canvas;
      },
      /* The histogram, `w` x `h` pixels of bars `bar` wide, `gap` apart, each in its own of the `inks` (red, green, blue, one after the other): each has the points
         as light as it stands for, on the PQ curve from one end to the other. In the canvas given back, as draw(). */
      bars(w, h, part, kind, { bar, gap, inks, of }) {
        if (!it.ok || !wide || gl.isContextLost()) { it.ok = it.ok && !gl.isContextLost(); return null; }
        const many = inks.length / 4, query = begins(), ends = () => { if (query) gl.endQuery(clock.TIME_ELAPSED_EXT); }; grows(w, h);
        if (!bars) {
          bars = { each: program(ACROSS, EACH, ["count", "times"]), highest: program(ACROSS, HIGHEST, ["count"]), show: program(ACROSS, BARS, ["count", "most", "inks", "from", "bar", "high"]), inks: texture(gl.NEAREST), of: "" };
          if (!bars.each || !bars.highest || !bars.show) { it.ok = false; ends(); return null; }
          gl.useProgram(bars.show.made); gl.uniform1i(bars.show.at.most, 2); gl.uniform1i(bars.show.at.inks, 3);
        }
        const all = bars.all = target(many, whole ? 1 : 1024, bars.all), one = bars.one = target(many, 1, bars.one), most = bars.most = target(1, 1, bars.most); // half as fine numbers stop at 2048 of them: more lines
        if (!all || !one || !most) { it.ok = false; ends(); return null; }
        if (bars.of !== of) { bars.of = of; gl.bindTexture(gl.TEXTURE_2D, bars.inks); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, many, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, inks); }
        const [area, grid] = taken(part), on = (frame, wide_, high_, from) => { gl.bindFramebuffer(gl.FRAMEBUFFER, frame); gl.viewport(0, 0, wide_, high_); if (from) { gl.bindTexture(gl.TEXTURE_2D, from); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); } };
        on(all.frame, all.w, all.h); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); send(6, kind, area, grid, [all.w, all.h]);
        gl.bindVertexArray(quad); gl.useProgram(bars.each.made); gl.uniform1f(bars.each.at.times, POINTS[0] / (grid[0] * grid[1])); on(one.frame, many, 1, all.to); gl.useProgram(bars.highest.made); on(most.frame, 1, 1, one.to);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, canvas.height - h, w, h); gl.useProgram(bars.show.made);
        gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, most.to); gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D, bars.inks); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, one.to);
        gl.uniform2f(bars.show.at.from, 0, canvas.height - h); gl.uniform2f(bars.show.at.bar, bar, gap); gl.uniform1f(bars.show.at.high, h); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        ends(); return canvas;
      },
      /* After some of them: how long the chip took, of the `room` milliseconds there are. A third of it is enough for these:
         fewer points above that, more where it hardly works; none at all if even the fewest take too long. */
      async follows(room) {
        if (waits || !since || !it.ok) return;
        waits = true; const began = since, round = asked; since = 0; asked = [];
        const done = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); gl.flush();
        for (let k = 0; k < 200 && gl.clientWaitSync(done, 0, 0) === gl.TIMEOUT_EXPIRED; k++) await new Promise((r) => setTimeout(r, 2));
        gl.deleteSync(done); let took = performance.now() - began, sure = false;
        if (round.length) { // its own clock, where it tells it
          for (let k = 0; k < 20 && !gl.getQueryParameter(round[round.length - 1], gl.QUERY_RESULT_AVAILABLE); k++) await new Promise((r) => setTimeout(r, 4));
          if (gl.getQueryParameter(round[round.length - 1], gl.QUERY_RESULT_AVAILABLE) && !gl.getParameter(clock.GPU_DISJOINT_EXT)) { took = round.reduce((n, q) => n + gl.getQueryParameter(q, gl.QUERY_RESULT), 0) / 1e6; sure = true; }
          for (const q of round) gl.deleteQuery(q);
        }
        waits = false; cost = cost ? cost + 0.15 * (took - cost) : took;
        const most = (sure ? 0.34 : 0.6) * room;
        if (took > most) { idle = 0; if (++slow >= 8) { slow = 0; cost = 0; limit = level + 1; if (limit < POINTS.length) level = limit; else it.ok = false; } return; }
        slow = Math.max(0, slow - 1);
        if (sure && level > limit && cost < 0.4 * most) { if (++idle >= 24) { idle = 0; cost = 0; level--; } } else idle = 0;
      },
    };
    return it;
  }
  return { make };
})();
