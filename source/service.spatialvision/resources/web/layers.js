/* Dolby Vision's two layers put together, as a player in Dolby Vision does: on a 4K Blu-ray the picture that all players show
 * may have a second one beside it, half as wide and high, that gives back what was taken from its lightest parts.
 *
 * For each picture there are instructions (its "RPU"): how the first layer's numbers are bent, what the second one's are
 * worth, and how the sum becomes red, green and blue. This page's browser decodes both layers as two videos (film.js); here the
 * graphics chip works out the whole picture, on a canvas that stands for the film then.
 */
"use strict";
const Layers = (function () {
  // ---- the instructions
  function reader(data) {
    const plain = new Uint8Array(data.length); let size = 0, zeros = 0, at = 0;
    for (let i = 2; i < data.length; i++) { // the unit's own two bytes left out, and those put in between so that nothing looks like a start
      if (zeros > 1 && data[i] === 3) { zeros = 0; continue; }
      plain[size++] = data[i]; zeros = data[i] ? 0 : zeros + 1;
    }
    const bits = (count) => {
      if (at + count > 8 * size) throw new Error("cut short");
      let v = 0;
      while (count) { const left = 8 - (at & 7), n = Math.min(left, count); v = v * (1 << n) + (plain[at >> 3] >> (left - n) & (1 << n) - 1); at += n; count -= n; }
      return v;
    };
    const ue = () => { let n = 0; while (!bits(1)) if (++n > 32) throw new Error("not to be read"); return Math.pow(2, n) - 1 + (n ? bits(n) : 0); };
    return { bits, ue, se: () => { const k = ue(); return k & 1 ? (k + 1) / 2 : -k / 2; }, signed: (n) => { const v = bits(n); return v >= Math.pow(2, n - 1) ? v - Math.pow(2, n) : v; } };
  }
  const WIDE = 8, HIGH = 21; // pieces of a curve at most, and what is told of each: seven rows for each of the three curves
  /* What follows them in the order they are decoded: some only say that the last ones go on. `read(data)`: {how: numbers for the
     chip, pieces, turn, off, second}, null if they cannot be followed here. */
  function follower() {
    let shape = null, map = null, colour = null;
    return (data) => {
      const b = reader(data); if (b.bits(8) !== 25) return null;
      b.bits(6); const format = b.bits(11); b.bits(8);
      if (b.bits(1)) {
        b.bits(1); const real = b.bits(2) === 1, part = real ? 0 : b.ue(); b.bits(3); // `real`: numbers told as such, not in steps of 1 / 2 ** part
        if (format & 0x700) return null;
        const main = b.ue() + 8, second = (b.ue() & 255) + 8; b.ue(); b.bits(5); shape = { real, part, main, second, alone: b.bits(1) };
      }
      if (!shape) return null;
      const { real, part, main, second, alone } = shape, step = Math.pow(2, part);
      const real_ = () => { const v = new DataView(new ArrayBuffer(4)); v.setUint32(0, b.bits(32)); return v.getFloat32(0); };
      const fixed = () => { if (real) return real_(); const whole = b.se(); return whole + b.bits(part) / step; }, above = () => { if (real) return real_(); const whole = b.ue(); return whole + b.bits(part) / step; };
      const news = b.bits(1);
      if (b.bits(1)) b.ue(); // the last ones go on
      else {
        b.ue(); b.ue(); b.ue();
        const pivots = [0, 1, 2].map(() => { let at = 0; return Array.from({ length: b.ue() + 2 }, () => at += b.bits(main)); });
        if (pivots.some((each) => each.length > WIDE + 1)) return null;
        if (!alone) b.bits(3 + 2 * main);
        b.ue(); b.ue();
        const how = new Float32Array(WIDE * HIGH * 4), top = Math.pow(2, main);
        for (let c = 0; c < 3; c++) for (let k = 0; k < pivots[c].length - 1; k++) {
          const at = (row, n) => 4 * ((7 * c + row) * WIDE + k) + n;
          how[at(0, 0)] = pivots[c][k] / top;
          if (b.ue() === 0) { // a curve in the number itself
            const order = b.ue() + 1; if (order > 2 || order === 1 && b.bits(1)) return null;
            for (let n = 0; n <= order; n++) how[at(1, n)] = fixed();
          } else { // in all three of them
            const order = b.bits(2) + 1; if (order > 3) return null;
            how[at(0, 1)] = order; how[at(0, 2)] = fixed();
            for (let o = 0; o < order; o++) for (let n = 0; n < 7; n++) how[at(1 + 2 * o + (n > 3), n & 3)] = fixed();
          }
        }
        let side = null;
        if (!alone) { side = { zero: [], most: [], slope: [], jump: [] }; for (let c = 0; c < 3; c++) { side.zero.push(b.bits(second) / Math.pow(2, second)); side.most.push(above()); side.slope.push(above()); side.jump.push(above()); } }
        map = { how, pieces: pivots.map((each) => each.length - 1), second: side, steps: Math.pow(2, second) };
      }
      if (news) { b.ue(); b.ue(); b.ue(); colour = { turn: Array.from({ length: 9 }, () => b.signed(16) / 8192), off: [0, 1, 2].map(() => b.bits(32) / 268435456) }; }
      return map && colour ? { ...map, ...colour } : null;
    };
  }

  // ---- the picture
  const ALL = `#version 300 es
in vec2 p; out vec2 at; void main() { at = vec2(p.x, 1.0 - p.y); gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }`;
  const WHOLE = `#version 300 es
precision highp float; precision highp sampler2D;
uniform sampler2D film, side, how; uniform ivec3 pieces; uniform mat3 turn; uniform vec3 off, zero, most, slope, jump, base; uniform float steps;
in vec2 at; out vec4 to;
// The numbers of the video that this browser made red, green and blue of, from 0 to 1 as its 1024 steps are.
vec3 told(vec3 v) {
  v += base; float y = dot(v, vec3(0.2627, 0.6780, 0.0593));
  return vec3(64.0 + 876.0 * y, 512.0 + 896.0 * (v.b - y) / 1.8814, 512.0 + 896.0 * (v.r - y) / 1.4746) / 1024.0;
}
float bent(int c, vec3 s) {
  int k = 0; for (int n = 1; n < pieces[c]; n++) if (s[c] >= texelFetch(how, ivec2(n, 7 * c), 0).r) k = n;
  vec4 what = texelFetch(how, ivec2(k, 7 * c), 0);
  if (what.g == 0.0) { vec3 a = texelFetch(how, ivec2(k, 7 * c + 1), 0).rgb; return a.x + s[c] * (a.y + s[c] * a.z); }
  vec4 one = vec4(s, s.x * s.y), a = one; vec3 two = vec3(s.x * s.z, s.y * s.z, s.x * s.y * s.z), b = two; float sum = what.b;
  for (int o = 0; o < int(what.g); o++) {
    sum += dot(a, texelFetch(how, ivec2(k, 7 * c + 1 + 2 * o), 0)) + dot(b, texelFetch(how, ivec2(k, 7 * c + 2 + 2 * o), 0).rgb);
    a *= one; b *= two;
  }
  return sum;
}
void main() {
  vec3 s = told(texture(film, at).rgb), t = (told(texture(side, at).rgb) - zero) * steps, way = sign(t) * step(0.5, abs(t));
  vec3 v = clamp(vec3(bent(0, s), bent(1, s), bent(2, s)), 0.0, 1.0) + 0.5 * clamp((2.0 * t - way) * slope + 2.0 * way * jump, -2.0 * most, 2.0 * most);
  to = vec4(clamp(turn * (v - off) - base, 0.0, 1.0), 1.0); // base is given back to it by who takes it
}`;
  const NEAR = 0.006, KEPT = 8; // seconds two pictures of the same moment may be apart, and pictures of the second layer that wait
  /* `main()` and `side()` take the picture a video is at, and tell whether one is whole with it: it is on `canvas` then. */
  function joiner() {
    const canvas = document.createElement("canvas"), gl = canvas.getContext("webgl2", { antialias: false, alpha: false, depth: false, stencil: false, powerPreference: "high-performance", preserveDrawingBuffer: true });
    if (!gl) return null;
    const made = gl.createProgram();
    for (const [kind, words] of [[gl.VERTEX_SHADER, ALL], [gl.FRAGMENT_SHADER, WHOLE]]) {
      const s = gl.createShader(kind); gl.shaderSource(s, words); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { console.error(gl.getShaderInfoLog(s)); return null; }
      gl.attachShader(made, s);
    }
    gl.bindAttribLocation(made, 0, "p"); gl.linkProgram(made); if (!gl.getProgramParameter(made, gl.LINK_STATUS)) return null;
    gl.useProgram(made); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const place = Object.fromEntries(["film", "side", "how", "pieces", "turn", "off", "zero", "most", "slope", "jump", "base", "steps"].map((name) => [name, gl.getUniformLocation(made, name)]));
    const texture = (how) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, how], [gl.TEXTURE_MAG_FILTER, how], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); return t; };
    const film = texture(gl.LINEAR), ring = Array.from({ length: KEPT }, () => ({ t: texture(gl.LINEAR), at: -1 })), how = texture(gl.NEAREST);
    gl.uniform1i(place.film, 0); gl.uniform1i(place.side, 1); gl.uniform1i(place.how, 2);
    const put = (t, video) => { gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, video); };
    let told = [], follow = follower(), last = null, wait = null, next = 0, wide = 0, high = 0;
    const near = (list, time) => { let best = null; for (const each of list) if (Math.abs(each.at - time) < NEAR && (!best || Math.abs(each.at - time) < Math.abs(best.at - time))) best = each; return best; };
    function draw() {
      const words = near(told, wait), layer = near(ring, wait); if (!words || !layer || !words.how) return false;
      const { how: { how: numbers, pieces, turn, off, second, steps } } = words;
      const k = Math.min(1, it.most / wide), w = Math.round(wide * k), h = Math.round(high * k); if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      gl.viewport(0, 0, w, h);
      gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, how); if (last !== numbers) { gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, WIDE, HIGH, 0, gl.RGBA, gl.FLOAT, numbers); last = numbers; }
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, layer.t); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, film);
      gl.uniform3i(place.pieces, ...pieces); gl.uniformMatrix3fv(place.turn, true, turn); gl.uniform3f(place.off, ...off); gl.uniform3f(place.base, ...it.base); gl.uniform1f(place.steps, steps);
      for (const name of ["zero", "most", "slope", "jump"]) gl.uniform3f(place[name], ...second[name]);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      it.at = wait; it.when = performance.now(); it.count++; wait = null;
      return !gl.getError();
    }
    const it = {
      canvas, lost: false, base: [0, 0, 0], most: 3840, at: -1, when: 0, count: 0, missed: 0, why: "", // `base`: what this browser tells the film's colours too low by, see film.js can()
      clear() { told = []; follow = follower(); for (const each of ring) each.at = -1; wait = null; it.at = -1; },
      tell(data) { // some pictures' instructions, as film.py Given.parts() has them
        const v = new DataView(data.buffer, data.byteOffset, data.length);
        for (let at = 0; at < data.length;) {
          const time = v.getFloat64(at, true), size = v.getUint32(at + 8, true); let found = null;
          try { found = follow(data.subarray(at + 12, at + 12 + size)); } catch (e) { it.why = String(e.message || e); }
          if (!found || !found.second) it.why = it.why || "instructions of another kind"; else told.push({ at: time, how: found });
          at += 12 + size;
        }
      },
      forget(before) { if (told.length && told[0].at < before - 5) told = told.filter((each) => each.at >= before); },
      main(video, time) { if (it.lost || !video.videoWidth) return false; if (wait !== null) it.missed++; wide = video.videoWidth; high = video.videoHeight; put(film, video); wait = time; return draw(); },
      side(video, time) { if (it.lost || !video.videoWidth) return false; const one = near(ring, time) || ring[next = (next + 1) % KEPT]; put(one.t, video); one.at = time; return wait !== null && draw(); },
    };
    canvas.addEventListener("webglcontextlost", () => { it.lost = true; });
    return it;
  }
  return { joiner, follower };
})();