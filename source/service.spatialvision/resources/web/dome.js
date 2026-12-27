/* The binaural view (« Vue binaurale », lib/dome.py) on the web page, seen from any side: the glass dome, the disc at the
 * height of the ears, the listener with headphones, and the light of the channels and of the bass. app.js draws the
 * objects, says from where all is seen and when; the light itself is dome.glsl's, the very text the box draws with.
 *
 * The sphere's own coordinates: the middle of the ears at 0, x to the right, y ahead, z up, the sphere 1 wide each way.
 * Sizes « of the TV »: pixels of its panel, where the head's distance is FOCAL / DISTANCE of them wide.
 */
"use strict";
const Dome = (function () {
  const VIEWS = { centre: [0, 0.42], side: [-0.30, 0.42], front: [0, 0.18], top: [0, Math.PI / 2], profile: [-Math.PI / 2, 0.18] }, LOOKS = ["aurora", "horizon", "glow"], LOOK = "horizon"; // dome._CAMERAS, dome.LOOKS, the one there is at first
  const DISTANCE = 6, FOCAL = 1345, MADE = 1450, SIZE = 1.16, OVERHEAD = Math.SQRT1_2, MARKS = 1.07, LAID = 1.22, HIGH = 0.3, TOP = 0.9, SILENT = -70, TABLE = 1440, MOST = 16;
  const BALL = 36 * DISTANCE / MADE, EDGE = 11.5 * DISTANCE / MADE, SHADOW = 0.062; // how wide an object is, and its shadow
  const HEAD = [-88, -62, 88, 94]; // of the TV: what the listener may cover around the head's place, from any side
  const LOW = 0.62; // how much is seen of what is under the disc
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), rad = Math.PI / 180;

  // ---- dome.around: where on the sphere a sound that the film has there in its room is heard from
  function around(x, y, z) {
    const reach = Math.max(Math.abs(x), Math.abs(y));
    if (reach < 1e-6) return [0, 0, z];
    const side = Math.abs(x) / reach, ahead = y / reach, high = Math.min(Math.abs(z) / reach, 1), corner = 30 + 15 * high;
    let turn = ahead >= side ? corner * side : ahead <= -side ? 180 - 45 * side : ahead >= 0 ? 90 - (90 - corner) * ahead : 90 - 45 * ahead;
    turn *= rad * (x < 0 ? -1 : 1);
    const up = z / reach, size = Math.max(reach, Math.abs(z)) / Math.hypot(1, up);
    return [size * Math.sin(turn), size * Math.cos(turn), size * up];
  }
  function crown(x, y, headphones = true) { // dome.crown
    x = Math.abs(x) / SIZE; y /= SIZE;
    const head = 1 - ((y + 0.018) / 0.098) ** 2 - (x / 0.076) ** 2, cup = Math.abs(x - 0.1) < 0.03 ? 1 - ((y + 0.004) / 0.046) ** 2 : 0;
    if (!headphones) return SIZE * (head > 0 ? 0.048 + 0.088 * Math.sqrt(head) : 0);
    return SIZE * Math.max(0, head > 0 ? 0.048 + 0.088 * Math.sqrt(head) : 0, cup > 0 ? 0.055 * Math.sqrt(cup) - 0.004 : 0,
      Math.abs(y + 0.006) < 0.017 && x < 0.1145 ? 0.158 * Math.sqrt(1 - (x / 0.1145) ** 2) : 0);
  }
  const strong = (level) => clamp((level + 60) / 54, 0, 1);
  function ways(sounds, look) { // dome.ways
    const found = [];
    for (let [x, y, z, level] of sounds) {
      if (look === "glow") {
        let size = Math.hypot(x, y, z) || 1;
        if (z / size < HIGH) {
          const flat = Math.hypot(x, y) || 1, up = 9 * rad;
          x = x / flat * Math.cos(up); y = y / flat * Math.cos(up); z = Math.sin(up); size = 1;
        }
        found.push(x / size, y / size, z / size, 1 / (rad * (8 + 14 * strong(level))) ** 2);
      } else found.push(x, y, z, Math.atan2(x, y));
    }
    return found;
  }
  function loft(sounds) { // dome.loft
    const found = sounds.filter((s) => s[2] >= HIGH && s[2] <= TOP).map((s) => Math.asin(s[2]));
    return found.length ? found.reduce((a, b) => a + b) / found.length : Math.PI / 4;
  }
  const HEIGHTS = [[-58, [102, 82, 219]], [-40, [163, 112, 255]], [-22, [245, 128, 250]], [-4, [255, 209, 242]]]; // colours.HEIGHTS
  function tone(stops, level) { // dome.tone: the colour of a sound up high
    if (level <= stops[0][0]) return stops[0][1];
    let k = 0;
    while (k < stops.length - 2 && level > stops[k + 1][0]) k++;
    const [low, dull] = stops[k], [high, bright] = stops[k + 1], part = Math.min(1, (level - low) / (high - low));
    return dull.map((v, n) => v + (bright[n] - v) * part);
  }
  const sway = (when) => [1.7, -1.1, 0.7, -0.8, 1.3].map((speed) => { const w = (speed * when) % (2 * Math.PI); return w < 0 ? w + 2 * Math.PI : w; });

  /** What is heard then, between two of the moments web.py told ("h"): {c: [[x, y, z, dB]], b, e}, null if nothing is known. */
  function between(a, b, w) {
    if (!a || !b) return a || b || null;
    const part = (from, to) => from + (to - from) * w, key = (c) => c[0] + "," + c[1] + "," + c[2];
    const later = new Map(b.c.map((c) => [key(c), c])), c = [];
    for (const one of a.c) {
      const next = later.get(key(one));
      later.delete(key(one));
      c.push([one[0], one[1], one[2], part(one[3], next ? next[3] : -70)]);
    }
    for (const one of later.values()) c.push([one[0], one[1], one[2], part(-70, one[3])]);
    return { c, b: part(a.b, b.b), e: [part(a.e[0], b.e[0]), part(a.e[1], b.e[1])], r: a.r };
  }

  /** dome.heard: around(), but the room's sides and rear corners are where the film's channels are ("r", dome.turns). */
  function heard(x, y, z, turns) {
    const at = around(x, y, z), flat = Math.hypot(at[0], at[1]);
    let turn = Math.atan2(at[0], at[1]) / rad;
    const far = Math.abs(turn);
    if (!turns || far <= 30) return at;
    const [side, rear] = turns;
    turn = Math.sign(turn) * rad * (far <= 90 ? 30 + (far - 30) * (side - 30) / 60 : far <= 135 ? side + (far - 90) * (rear - side) / 45 : rear + (far - 135) * (180 - rear) / 45);
    return [flat * Math.sin(turn), flat * Math.cos(turn), at[2]];
  }

  // ---- what is seen of it, whatever the side: app.js's lens() fits it in the page
  const FRAME = [];
  for (let k = 0; k < 48; k++) {
    const turn = 2 * Math.PI * k / 48;
    for (const [flat, high] of [[1.15, 0], [0.87, 0.5], [0.5, 0.87], [0, 1]]) FRAME.push([flat * Math.sin(turn), flat * Math.cos(turn), high]);
  }
  const ahead = (L, p) => p[0] * L.b.f[0] + p[1] * L.b.f[1] + p[2] * L.b.f[2]; // how far beyond the head
  function project(L, p) {
    const x = p[0], y = p[1], z = p[2], { r, u, f } = L.b, depth = DISTANCE + x * f[0] + y * f[1] + z * f[2];
    return [L.cx + L.F * (x * r[0] + y * r[1]) / depth, L.cy - L.F * (x * u[0] + y * u[1] + z * u[2]) / depth, depth];
  }
  function lying(L) { // dome.glsl's: 0 to 1, from above: the channels' light lies around the disc, and the objects have no lines
    const part = clamp((-L.b.f[2] - 0.80) / 0.18, 0, 1);
    return part * part * (3 - 2 * part);
  }
  /** The place in the page of what stands on a circle that wide, from the disc to that height. */
  function bounds(L, radius, high) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    const take = (p) => { const [x, y] = project(L, p); x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); };
    for (let k = 0; k < 64; k++) {
      const turn = 2 * Math.PI * k / 64, x = Math.sin(turn), y = Math.cos(turn);
      take([radius * x, radius * y, 0]);
      if (high) for (let up = 10; up < 90; up += 10) take([radius * x * Math.cos(up * rad), radius * y * Math.cos(up * rad), Math.sin(up * rad)]);
    }
    if (high) take([0, 0, 1]);
    return [x0 - 3, y0 - 3, x1 + 3, y1 + 3];
  }

  // ---- what never changes but with the side it is seen from (tools/make_dome.py): one text for the disc, the shine on
  // the glass and the listener
  const VERTEX = "#version 300 es\nin vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }";
  const STILL = `#version 300 es
precision highp float; precision highp int;
uniform vec3 eye, right, up, fore, lens; // as dome.glsl
uniform float tall;
uniform vec2 corner; // of this picture in the page's
uniform int part, sub; // 0: the disc, 1: the shine; how many looks each way for a point
layout(location = 0) out vec4 told;
const float PI = 3.14159265;
const vec3 WHITE = vec3(0.90, 0.94, 1.0);
vec4 over(vec4 under, vec3 colour, float a) { a = clamp(a, 0.0, 1.0); return under * (1.0 - a) + vec4(colour, 1.0) * a; }
vec3 rayAt(vec2 here) { vec2 at = (here + corner - lens.xy) / lens.z; return fore + right * at.x - up * at.y; }
vec4 disc(vec3 ray) {
  vec4 v = vec4(0.0);
  if (ray.z > -1.0e-4) return v;
  float thick = lens.z / ${FOCAL}.0;
  vec2 p = eye.xy - ray.xy * eye.z / ray.z;
  float r = length(p), turn = atan(p.x, p.y);
  if (r > 1.3) return v;
  // how much farther out, and round, the next point is
  vec3 across = right / lens.z, down = -up / lens.z;
  vec2 px = (across.xy * ray.z - ray.xy * across.z) * -eye.z / (ray.z * ray.z), py = (down.xy * ray.z - ray.xy * down.z) * -eye.z / (ray.z * ray.z);
  float dr = max(length(vec2(dot(p, px), dot(p, py))) / max(r, 1.0e-4), 1.0e-6);
  float da = max(length(vec2(p.y * px.x - p.x * px.y, p.y * py.x - p.x * py.y)) / (max(r, 1.0e-3) * max(r, 1.0e-3)), 1.0e-9);
  #define RING(r0, wide) clamp((wide) * thick / 2.0 + 0.5 - abs(r - (r0)) / dr, 0.0, 1.0)
  #define RAYS(step, wide) clamp((wide) * thick / 2.0 + 0.5 - abs(mod(turn + (step) / 2.0, (step)) - (step) / 2.0) / da, 0.0, 1.0)
  #define BAND(from, to) (clamp((r - (from)) / dr + 0.5, 0.0, 1.0) * clamp(((to) - r) / dr + 0.5, 0.0, 1.0))
  float inside = clamp((1.0 - r) / dr + 0.5, 0.0, 1.0);
  v = over(v, vec3(0.05, 0.06, 0.08), 0.46 * inside);
  v = over(v, vec3(0.02, 0.02, 0.03), 0.55 * exp(-(r / 0.17) * (r / 0.17)));
  v = over(v, vec3(0.55, 0.66, 0.85), inside * (0.03 + 0.10 * pow(min(r, 2.0), 4.0)));
  v = over(v, WHITE, 0.22 * RING(1.0 / 3.0, 0.8));
  v = over(v, WHITE, 0.26 * RING(2.0 / 3.0, 0.8));
  v = over(v, WHITE, 0.85 * RING(1.0, 1.3));
  v = over(v, WHITE, 0.11 * RAYS(PI / 6.0, 0.8) * inside * clamp((r - 0.33) / 0.02, 0.0, 1.0));
  v = over(v, WHITE, 0.24 * RAYS(PI / 2.0, 0.8) * inside * clamp((r - 0.13) / 0.08, 0.0, 1.0));
  v = over(v, WHITE, 0.45 * RAYS(PI / 18.0, 0.8) * BAND(1.02, 1.045));
  v = over(v, WHITE, 0.8 * RAYS(PI / 6.0, 1.0) * BAND(1.02, ${MARKS}));
  return over(v, WHITE, 0.95 * clamp((1.175 - p.y - 1.35 * abs(p.x)) / dr + 0.5, 0.0, 1.0) * clamp((p.y - 1.095) / dr + 0.5, 0.0, 1.0));
}
vec4 shine(vec3 ray) { // the glass: seen at its edge, and where a light is on it
  float dd = dot(ray, ray), b = dot(eye, ray), q = b * b - dd * (dot(eye, eye) - 1.0);
  if (q <= 0.0) return vec4(0.0);
  float root = sqrt(q), facing;
  vec3 p = eye + ray * (-b - root) / dd, lamp = normalize(right * -0.55 - fore * 0.75 + vec3(0.0, 0.0, 0.62));
  facing = clamp(-dot(p, ray) / sqrt(dd), 0.0, 1.0);
  float spot = pow(clamp(dot(p, lamp), 0.0, 1.0), 60.0);
  float a = (0.30 * pow(1.0 - facing, 3.2) * clamp(root / 0.10, 0.0, 1.0) + 0.10 * spot) * clamp(p.z / 0.05 + 0.5, 0.0, 1.0);
  return over(vec4(0.0), vec3(0.80, 0.88, 1.0), a);
}
void main() {
  vec3 ray = rayAt(vec2(gl_FragCoord.x, tall - gl_FragCoord.y));
  told = part == 0 ? disc(ray) : shine(ray);
}`;
  // The listener: shapes in metres; how far a point is from each, and what each is made of (make_dome.shapes)
  const LISTENER = `#version 300 es
precision highp float; precision highp int;
uniform vec3 eye, right, up, fore, lens;
uniform float tall;
uniform vec2 corner;
uniform int sub;
uniform bool bare; // without headphones, the ears seen
layout(location = 0) out vec4 above;
layout(location = 1) out vec4 under;
layout(location = 2) out vec4 lights;
const float SIZE = ${SIZE};
float rod(vec3 p, vec3 a, vec3 b, float r, float s) {
  vec3 ab = b - a; float t = clamp(dot(p - a, ab) / dot(ab, ab), 0.0, 1.0);
  return length(p - a - ab * t) - (r + (s - r) * t);
}
float egg(vec3 p, vec3 c, vec3 radii) {
  vec3 q = p - c; float k0 = length(q / radii), k1 = length(q / (radii * radii));
  return k0 * (k0 - 1.0) / max(k1, 1.0e-6);
}
float join(float a, float b, float k) { float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0); return b + (a - b) * h - k * h * (1.0 - h); }
float less(float a, float b, float k) { return -join(-a, b, k); }
float puck(vec3 p, float x, float y, float z, float deep, float ry, float rz, float r) { // an oval disc across x
  float q = length(vec2((p.y - y) / ry, (p.z - z) / rz)), level = (q - 1.0) * min(ry, rz) + r, a = abs(p.x - x) - deep + r;
  return (length(max(vec2(level, a), 0.0)) + min(max(level, a), 0.0) - r) * 0.9;
}
float bust(vec3 p) {
  vec3 q = vec3(abs(p.x), p.yz);
  float head = egg(p, vec3(0.0, -0.018, 0.048), vec3(0.076, 0.098, 0.088)), face = egg(p, vec3(0.0, 0.030, -0.018), vec3(0.060, 0.070, 0.098));
  float d = join(join(head, face, 0.045), egg(p, vec3(0.0, 0.040, -0.085), vec3(0.044, 0.048, 0.036)), 0.04);
  d = less(d, egg(q, vec3(0.030, 0.108, 0.008), vec3(0.022, 0.018, 0.013)), 0.018);
  d = join(d, rod(p, vec3(0.0, 0.092, 0.012), vec3(0.0, 0.117, -0.030), 0.007, 0.012), 0.014);
  d = join(d, rod(q, vec3(0.0, 0.093, -0.066), vec3(0.016, 0.088, -0.066), 0.007, 0.007), 0.012);
  d = join(d, rod(p, vec3(0.0, -0.022, -0.07), vec3(0.0, -0.036, -0.165), 0.052, 0.058), 0.03);
  float chest = join(rod(q, vec3(0.0, -0.038, -0.168), vec3(0.160, -0.030, -0.226), 0.050, 0.058), egg(p, vec3(0.0, -0.015, -0.36), vec3(0.195, 0.115, 0.20)), 0.06);
  return join(d, chest, 0.05);
}
float ear(vec3 q) {
  float shell = join(egg(q, vec3(0.074, -0.014, 0.006), vec3(0.010, 0.019, 0.027)), egg(q, vec3(0.071, -0.006, -0.018), vec3(0.008, 0.011, 0.014)), 0.010);
  return less(shell, egg(q, vec3(0.087, -0.009, 0.004), vec3(0.010, 0.010, 0.017)), 0.006);
}
void shapes(vec3 p, out float d[5]) { // skin, pads, shells, metal, lights
  vec3 q = vec3(abs(p.x), p.yz);
  if (bare) { d[0] = join(bust(p), ear(q), 0.008); for (int k = 1; k < 5; k++) d[k] = 9.0; return; }
  float pads = puck(q, 0.084, -0.004, -0.004, 0.014, 0.045, 0.054, 0.012), shell = puck(q, 0.112, -0.004, -0.004, 0.018, 0.046, 0.055, 0.014);
  const float a = 0.108, b = 0.1515;
  float k0 = length(vec2(p.x / a, p.z / b)), oval = k0 * (k0 - 1.0) / max(length(vec2(p.x / (a * a), p.z / (b * b))), 1.0e-6);
  float strap = max(max(abs(oval) - 0.0065, abs(p.y + 0.006) - 0.017), 0.045 - p.z) * 0.8;
  float inner = max(max(abs(oval + 0.010) - 0.006, abs(p.y + 0.006) - 0.020), 0.085 - p.z) * 0.8;
  d[0] = bust(p); d[1] = min(pads, inner); d[2] = min(shell, strap);
  d[3] = rod(q, vec3(0.1045, -0.006, 0.070), vec3(0.114, -0.005, 0.040), 0.0085, 0.0085);
  d[4] = puck(q, 0.1085, -0.004, -0.004, 0.0042, 0.0494, 0.0584, 0.004);
}
float shape(vec3 p) { float d[5]; shapes(p, d); return min(min(min(d[0], d[1]), min(d[2], d[3])), d[4]); }
vec3 lin(vec3 c) { return pow(c / 255.0, vec3(2.2)); }
// One look: its colour as light, how opaque it is; whether it is above the disc; whether it is the light at the left, the right
void look(vec2 here, out vec4 seen, out float high, out vec2 lit) {
  seen = vec4(0.0); high = 0.0; lit = vec2(0.0);
  vec2 at = (here + corner - lens.xy) / lens.z;
  vec3 ray = normalize(fore + right * at.x - up * at.y), start = eye / SIZE + ray * (${DISTANCE}.0 - 1.2) / SIZE, p;
  float t = 0.0, far = 2.4 / SIZE; bool hit = false;
  for (int k = 0; k < 120; k++) {
    p = start + ray * t; float d = shape(p);
    if (d < 0.0005) { hit = true; break; }
    t += max(d, 0.0005) * 0.9;
    if (t >= far) break;
  }
  if (!hit) return;
  float alpha = pow(clamp((p.z + 0.30) / 0.20, 0.0, 1.0), 1.2);
  high = p.z >= 0.0 ? 1.0 : 0.0;
  if (alpha <= 0.0) return;
  float d[5]; shapes(p, d);
  int which = 0; float best = d[0];
  for (int k = 1; k < 5; k++) if (d[k] < best) { best = d[k]; which = k; }
  if (which == 4) {
    seen = vec4(lin(vec3(40.0, 43.0, 50.0)), 1.0) * alpha;
    lit = (p.x <= 0.0 ? vec2(1.0, 0.0) : vec2(0.0, 1.0)) * (0.55 + 0.45 * high);
    return;
  }
  vec2 e = vec2(0.0006, 0.0);
  vec3 n = normalize(vec3(shape(p + e.xyy) - shape(p - e.xyy), shape(p + e.yxy) - shape(p - e.yxy), shape(p + e.yyx) - shape(p - e.yyx)) + 1.0e-9);
  vec3 key = normalize(right * -0.55 - fore * 0.55 + vec3(0.0, 0.0, 0.95)), front = normalize(right * 0.6 + fore * 0.75 + vec3(0.0, 0.0, 0.45)), w = -ray;
  float open = 1.0, weight = 0.7;
  for (int k = 0; k < 4; k++) {
    float reach = k == 0 ? 0.008 : k == 1 ? 0.02 : k == 2 ? 0.045 : 0.09;
    open -= weight * max(reach - shape(p + n * reach), 0.0) / reach; weight *= 0.62;
  }
  open = clamp(open, 0.1, 1.0);
  float clear = 1.0, s = 0.008;
  for (int k = 0; k < 18; k++) { float far_ = shape(p + n * 0.003 + key * s); clear = min(clear, clamp(9.0 * far_ / s, 0.0, 1.0)); s += clamp(far_, 0.006, 0.06); }
  vec3 mirror = 2.0 * dot(n, w) * n - w, colour;
  if (which == 3) {
    float bright = pow(clamp(dot(key, mirror), 0.0, 1.0), 50.0) * clear;
    colour = lin(vec3(190.0, 196.0, 206.0)) * (0.10 + 0.95 * pow(clamp((0.5 + 0.5 * mirror.z) * 1.5 - 0.45, 0.0, 1.0), 1.6)) * open + bright * 0.9;
  } else {
    vec3 made = which == 0 ? vec3(120.0, 127.0, 140.0) : which == 1 ? vec3(34.0, 36.0, 42.0) : vec3(58.0, 62.0, 71.0);
    vec3 way = which == 0 ? vec3(0.35, 18.0, 0.55) : which == 1 ? vec3(0.15, 10.0, 0.4) : vec3(0.75, 38.0, 0.8); // its shine, how sharp, its rim
    float bright = way.x * pow(clamp(dot(key, mirror), 0.0, 1.0), way.y) * clear;
    float edge = way.z * pow(1.0 - clamp(dot(n, w), 0.0, 1.0), 3.0) * (0.35 + 0.65 * clamp(dot(front, n) + 0.3, 0.0, 1.0));
    colour = lin(made) * ((0.31 + 0.11 * n.z) * open + 0.95 * clamp(dot(key, n), 0.0, 1.0) * clear + 0.12 * clamp(dot(front, n), 0.0, 1.0)) + bright * 0.35 + edge * 0.28 * open;
  }
  colour = max(colour, 0.0);
  seen = vec4(clamp(colour / (1.0 + 0.12 * colour), 0.0, 1.0), 1.0) * alpha;
}
vec4 shown(vec4 sum) { return sum.a > 1.0e-4 ? vec4(pow(sum.rgb / sum.a, vec3(1.0 / 2.2)) * sum.a, sum.a) : vec4(0.0); }
void main() {
  vec2 here = vec2(gl_FragCoord.x, tall - gl_FragCoord.y) - 0.5, lit, both = vec2(0.0);
  vec4 top = vec4(0.0), low = vec4(0.0), seen; float high, count = float(sub * sub);
  for (int i = 0; i < sub; i++) for (int j = 0; j < sub; j++) {
    look(here + (vec2(float(i), float(j)) + 0.5) / float(sub), seen, high, lit);
    top += seen * high; low += seen * (1.0 - high); both += lit;
  }
  above = shown(top / count); under = shown(low / count) * ${LOW}; lights = vec4(both / count, 0.0, 1.0);
}`;
  // From there to the page: one of the pictures as it is, one of the headphones' lights, or its glow
  const COPY = `#version 300 es
precision highp float;
uniform sampler2D from; uniform vec2 start, size; uniform int part; uniform float soft;
out vec4 told;
void main() {
  vec2 here = (gl_FragCoord.xy - start) / size;
  if (part == 0) { told = texture(from, here); return; }
  bool left = part == 1 || part == 3;
  if (part < 3) { vec4 v = texture(from, here); told = vec4(left ? v.r : v.g); return; }
  float sum = 0.0, all = 0.0;
  for (int i = -4; i <= 4; i++) for (int j = -4; j <= 4; j++) {
    vec2 off = vec2(float(i), float(j)) * 0.6; float w = exp(-dot(off, off) / 2.0); vec4 v = texture(from, here + off * soft / size);
    sum += w * (left ? v.r : v.g); all += w;
  }
  told = vec4(clamp(sum / all * 2.1, 0.0, 1.0));
}`;

  // ---- the graphics card
  const card = { canvas: document.createElement("canvas"), gl: null, failed: false, light: null, asked: false, version: "" };
  card.canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); card.gl = card.made = card.light = null; card.lost = true; });
  card.canvas.addEventListener("webglcontextrestored", () => { card.lost = false; still.key = ""; });
  /** One of its programs; to be used once done() says so: made beside the page, which does not wait for it, where the browser can. */
  function program(gl, text) {
    const make = (kind, words) => { const s = gl.createShader(kind); gl.shaderSource(s, words); gl.compileShader(s); return s; };
    const p = gl.createProgram(), places = new Map(), beside = gl.getExtension("KHR_parallel_shader_compile");
    const shaders = [make(gl.VERTEX_SHADER, VERTEX), make(gl.FRAGMENT_SHADER, text)];
    shaders.forEach((s) => gl.attachShader(p, s));
    gl.bindAttribLocation(p, 0, "a"); gl.linkProgram(p);
    const done = () => {
      if (beside && !gl.isContextLost() && !gl.getProgramParameter(p, beside.COMPLETION_STATUS_KHR)) return false;
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error([...shaders.map((s) => gl.getShaderInfoLog(s)), gl.getProgramInfoLog(p)].join(" "));
      return true;
    };
    const at = (name) => { if (!places.has(name)) places.set(name, gl.getUniformLocation(p, name)); return places.get(name); };
    return { done, use: () => gl.useProgram(p), at, f: (name, ...v) => gl["uniform" + v.length + "f"](at(name), ...v), i: (name, v) => gl.uniform1i(at(name), v),
      four: (name, v) => { if (v.length) gl.uniform4fv(at(name), v); }, many: (name, v) => { if (v.length) gl.uniform1fv(at(name), v); } };
  }
  function texture(gl, filter) {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    for (const [what, how] of [[gl.TEXTURE_MIN_FILTER, filter], [gl.TEXTURE_MAG_FILTER, filter], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, what, how);
    return t;
  }
  function ready() { // the card's programs, but the light's, whose text comes from the add-on: made at the same time
    lightText();
    if (card.gl || card.failed || card.lost) return !!card.gl;
    try {
      const gl = card.canvas.getContext("webgl2", { premultipliedAlpha: true, preserveDrawingBuffer: false, antialias: false, alpha: true });
      if (!gl) throw new Error("no WebGL 2");
      if (!card.made) card.made = [STILL, LISTENER, COPY].map((text) => program(gl, text));
      if (!card.light && card.text) card.light = program(gl, card.text);
      if (!card.made.every((each) => each.done())) return false;
      [card.still, card.listener, card.copy] = card.made;
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      card.table = texture(gl, gl.NEAREST);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, TABLE, 2, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      card.tableFrame = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, card.tableFrame);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, card.table, 0);
      card.parts = [0, 1, 2].map(() => texture(gl, gl.LINEAR));
      card.partsFrame = gl.createFramebuffer(); card.partsSize = "";
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      card.gl = gl;
      return true;
    } catch (e) {
      console.warn("binaural view:", e);
      card.failed = true;
      return false;
    }
  }
  function lightText() {
    if (card.asked || card.failed) return;
    card.asked = true;
    fetch("dome.glsl?v=" + encodeURIComponent(card.version)).then((r) => { if (!r.ok) throw new Error(r.status); return r.text(); })
      .then((text) => { card.text = text.trim(); }).catch(() => { setTimeout(() => { card.asked = false; }, 5000); }); // asked again a little later
  }
  /** The light's program, once its text has come. */
  function lit() {
    if (!ready() || !card.text) return null;
    try {
      if (!card.light) card.light = program(card.gl, card.text);
      return card.light.done() ? card.light : null;
    } catch (e) {
      console.warn("binaural view:", e);
      card.failed = true; card.gl = null; still.key = "";
      return null;
    }
  }
  function wide(w, h) { // its canvas, never smaller than what is drawn in it now
    if (card.canvas.width < w || card.canvas.height < h) {
      card.canvas.width = Math.max(card.canvas.width, w); card.canvas.height = Math.max(card.canvas.height, h);
    }
  }
  function camera(p, L, K, x = 0, y = 0) {
    const b = L.b;
    p.f("eye", -DISTANCE * b.f[0], -DISTANCE * b.f[1], -DISTANCE * b.f[2]); p.f("right", ...b.r); p.f("up", ...b.u); p.f("fore", ...b.f);
    p.f("lens", L.cx * K, L.cy * K, L.F * K);
  }

  // ---- the pictures of it seen from there, kept until it is seen from elsewhere
  const layer = () => { const canvas = document.createElement("canvas"); return { canvas, g: canvas.getContext("2d") }; };
  const still = { key: "", back: layer(), front: layer(), head: layer(), tint: layer(), tiles: null };
  const TILES = { low: [0, 0], head: [1, 0], left: [2, 0], right: [0, 1], lefts: [1, 1], rights: [2, 1] };
  function arcs(L, g, before) { // the dome's lines, beyond the listener or before: two half circles, and the ceiling's circle
    const n = 120, h = OVERHEAD, of = (f, a, b, light) => ({ points: Array.from({ length: n + 1 }, (_, k) => f(a + (b - a) * k / n)), light });
    const all = [of((e) => [h * Math.cos(e), h * Math.cos(e), Math.sin(e)], 0, Math.PI, 0.7), of((e) => [-h * Math.cos(e), h * Math.cos(e), Math.sin(e)], 0, Math.PI, 0.7),
      of((w) => [h * Math.sin(w), h * Math.cos(w), h], 0, 2 * Math.PI, 0.5)];
    g.lineCap = "butt"; g.lineJoin = "round"; g.lineWidth = Math.max(0.6, (before ? 0.9 : 0.8) * L.F / FOCAL);
    for (const { points, light } of all) {
      const at = points.map((p) => project(L, p)), seen = points.map((p) => clamp(0.5 + (before ? -4 : 4) * ahead(L, p), 0, 1));
      let k = 0;
      while (k < n) { // as many of its parts as are as opaque in one go: where two meet nothing is drawn twice
        const step = Math.round(6 * (seen[k] + seen[k + 1])), from = k;
        while (k < n && Math.round(6 * (seen[k] + seen[k + 1])) === step) k++;
        if (!step) continue;
        g.beginPath(); g.moveTo(at[from][0], at[from][1]);
        for (let j = from + 1; j <= k; j++) g.lineTo(at[j][0], at[j][1]);
        g.strokeStyle = "rgba(230,240,255," + (light * (before ? 0.42 : 0.30) * step / 12).toFixed(3) + ")"; g.stroke();
      }
    }
  }
  function plainDisc(L, g) { // without a graphics card
    const on = (radius) => { g.beginPath(); for (let k = 0; k <= 90; k++) { const a = k / 45 * Math.PI, p = project(L, [radius * Math.sin(a), radius * Math.cos(a), 0]); k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); } g.closePath(); };
    on(1); g.fillStyle = "rgba(18,21,29,0.5)"; g.fill();
    g.lineWidth = Math.max(0.7, L.F / FOCAL);
    for (const [radius, light] of [[1 / 3, 0.22], [2 / 3, 0.26], [1, 0.85]]) { on(radius); g.strokeStyle = "rgba(230,240,255," + light + ")"; g.stroke(); }
    const line = (from, to, turn, light) => {
      const a = project(L, [from * Math.sin(turn), from * Math.cos(turn), 0]), b = project(L, [to * Math.sin(turn), to * Math.cos(turn), 0]);
      g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.strokeStyle = "rgba(230,240,255," + light + ")"; g.stroke();
    };
    for (let k = 0; k < 36; k++) { line(1.02, k % 3 ? 1.045 : MARKS, k * 10 * rad, k % 3 ? 0.45 : 0.8); if (k % 3 === 0) line(0.33, 1, k * 10 * rad, k % 9 ? 0.11 : 0.24); }
    const tip = [[0, 1.175], [-0.059, 1.095], [0.059, 1.095]].map(([x, y]) => project(L, [x, y, 0]));
    g.beginPath(); tip.forEach((p, k) => (k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); g.closePath(); g.fillStyle = "rgba(230,240,255,0.95)"; g.fill();
  }
  function plainHead(L, g, headphones) { // the same: the listener's shape only
    const k = SIZE * L.F / DISTANCE, at = (z) => project(L, [0, 0, z * SIZE]), [x, y] = at(0), [nx, ny] = at(-0.17), [sx, sy] = at(-0.26);
    const round = (cx, cy, rx, ry, fill) => { g.beginPath(); g.ellipse(cx, cy, rx * k, ry * k, 0, 0, 2 * Math.PI); g.fillStyle = fill; g.fill(); };
    round(sx, sy, 0.19, 0.07, "rgb(42,45,52)"); round(nx, ny, 0.055, 0.06, "rgb(58,62,70)"); round(x, y - 0.03 * k, 0.078, 0.098, "rgb(124,131,144)");
    if (!headphones) return;
    g.beginPath(); g.arc(x, y - 0.02 * k, 0.108 * k, Math.PI, 0); g.lineWidth = 0.014 * k; g.strokeStyle = "rgb(58,62,71)"; g.stroke();
    for (const side of [-1, 1]) round(x + side * 0.1 * k * Math.abs(Math.cos(L.b.yaw)), y, 0.022, 0.05, "rgb(58,62,71)");
  }
  function make(L, w, h, scale, fine, headphones) {
    const K = Math.min(scale, Math.sqrt(2.6e6 / (w * h)));
    const key = [w, h, K, fine, L.F.toFixed(2), L.cx.toFixed(1), L.cy.toFixed(1), L.b.yaw.toFixed(4), L.b.pitch.toFixed(4), headphones, card.failed].join();
    if (key === still.key) return;
    const good = ready(), gl = card.gl, W = Math.round(w * K), H = Math.round(h * K);
    still.key = good || card.failed ? key : "";
    for (const each of [still.back, still.front]) {
      each.canvas.width = Math.round(w * scale); each.canvas.height = Math.round(h * scale);
      each.g.setTransform(scale, 0, 0, scale, 0, 0);
    }
    const unit = L.F / FOCAL, box = [L.cx + HEAD[0] * unit, L.cy + HEAD[1] * unit, (HEAD[2] - HEAD[0]) * unit, (HEAD[3] - HEAD[1]) * unit];
    const k = Math.min(K, Math.sqrt(3.0e6 / (6 * box[2] * box[3]))) * (fine ? 1 : 0.6), bw = Math.max(1, Math.round(box[2] * k)), bh = Math.max(1, Math.round(box[3] * k));
    still.box = box; still.size = [bw, bh];
    if (!good) {
      plainDisc(L, still.back.g); arcs(L, still.back.g, false); arcs(L, still.front.g, true);
      still.head.canvas.width = bw; still.head.canvas.height = bh; still.tiles = null;
      still.head.g.setTransform(k, 0, 0, k, -box[0] * k, -box[1] * k);
      if (card.failed) plainHead(L, still.head.g, headphones); // else the listener is there in a moment
      return;
    }
    wide(Math.max(W, 3 * bw), Math.max(H, 2 * bh));
    gl.disable(gl.BLEND); gl.disable(gl.SCISSOR_TEST); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.activeTexture(gl.TEXTURE0);
    card.still.use(); camera(card.still, L, K); card.still.f("tall", H); card.still.f("corner", 0, 0);
    gl.viewport(0, 0, W, H);
    for (const [part, each] of [[0, still.back], [1, still.front]]) {
      if (part) arcs(L, each.g, true);
      card.still.i("part", part); gl.drawArrays(gl.TRIANGLES, 0, 3);
      each.g.drawImage(card.canvas, 0, card.canvas.height - H, W, H, 0, 0, w, h);
      if (!part) arcs(L, each.g, false);
    }
    // The listener: all that is to know of each point at once, then each picture beside the others, for one trip to the page
    const size = bw + "x" + bh;
    gl.bindFramebuffer(gl.FRAMEBUFFER, card.partsFrame);
    if (size !== card.partsSize) {
      card.partsSize = size;
      card.parts.forEach((t, n) => {
        gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, bw, bh, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + n, gl.TEXTURE_2D, t, 0);
      });
      gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1, gl.COLOR_ATTACHMENT2]);
    }
    gl.bindTexture(gl.TEXTURE_2D, null);
    gl.viewport(0, 0, bw, bh);
    const seen = card.listener;
    seen.use(); camera(seen, L, k); seen.f("tall", bh); seen.f("corner", box[0] * k, box[1] * k); seen.i("sub", fine ? 2 : 1); seen.i("bare", headphones ? 0 : 1);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    card.copy.use(); card.copy.i("from", 0); card.copy.f("size", bw, bh); card.copy.f("soft", 4 * DISTANCE / MADE * L.F / DISTANCE * k);
    for (const [name, from, part] of [["low", 1, 0], ["head", 0, 0], ["left", 2, 1], ["right", 2, 2], ["lefts", 2, 3], ["rights", 2, 4]]) {
      const [x, y] = [TILES[name][0] * bw, (1 - TILES[name][1]) * bh];
      gl.viewport(x, y, bw, bh); card.copy.f("start", x, y); card.copy.i("part", part);
      gl.bindTexture(gl.TEXTURE_2D, card.parts[from]); gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
    still.head.canvas.width = 3 * bw; still.head.canvas.height = 2 * bh; still.tiles = TILES;
    still.head.g.drawImage(card.canvas, 0, card.canvas.height - 2 * bh, 3 * bw, 2 * bh, 0, 0, 3 * bw, 2 * bh);
  }
  /** One of the listener's pictures, white ones in that colour. */
  function put(ctx, name, light, colour) {
    if (light <= 0 || !still.tiles && name !== "head") return;
    const [bw, bh] = still.size, [x, y] = still.tiles ? [TILES[name][0] * bw, TILES[name][1] * bh] : [0, 0];
    let from = still.head.canvas, sx = x, sy = y;
    if (colour) {
      const { canvas, g } = still.tint;
      if (canvas.width !== bw || canvas.height !== bh) { canvas.width = bw; canvas.height = bh; }
      g.globalCompositeOperation = "copy"; g.drawImage(still.head.canvas, x, y, bw, bh, 0, 0, bw, bh);
      g.globalCompositeOperation = "source-in"; g.fillStyle = "rgb(" + colour.map((v) => Math.round(v)).join() + ")"; g.fillRect(0, 0, bw, bh);
      from = canvas; sx = 0; sy = 0;
    }
    ctx.globalAlpha = clamp(light, 0, 1);
    ctx.drawImage(from, sx, sy, bw, bh, ...still.box);
    ctx.globalAlpha = 1;
  }

  // ---- the light of the channels and of the bass, at each picture (domesheet.py)
  function light(ctx, L, w, h, scale, told, beyond) {
    const { sounds, bass, look, heard, heardBass = heard } = told, horizon = look === "horizon", ups = sounds.some((s) => s[2] >= HIGH);
    if (!sounds.length && (!beyond || bass <= -70)) return;
    const p = lit();
    if (!p) { if (card.failed && beyond) plainLight(ctx, L, told); return; }
    const gl = card.gl, K = Math.min(scale, Math.sqrt(2.6e6 / (w * h))), W = Math.round(w * K), H = Math.round(h * K);
    wide(W, H);
    p.use(); gl.activeTexture(gl.TEXTURE0);
    if (beyond) { // the first of the two: what both need
      const four = (level, light = heard) => { const [opacity, rgb] = light(level); return [rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, opacity]; };
      camera(p, L, K); p.f("tall", H); p.i("look", LOOKS.indexOf(look)); p.i("wide", TABLE); p.i("around", 0);
      p.i("count", sounds.length); p.four("ways", ways(sounds, look)); p.four("tints", sounds.flatMap((s) => four(s[3]))); p.many("levels", sounds.map((s) => s[3]));
      p.i("ups", ups ? 1 : 0); p.f("loft", loft(sounds)); p.four("low", four(bass, heardBass)); p.f("bass", bass); p.many("sway", sway(told.when));
      p.four("loud", Array.from({ length: 36 }, (_, k) => four(2 * k - 70)).flat());
      p.four("lofts", Array.from({ length: 36 }, (_, k) => [...tone(told.heights || HEIGHTS, 2 * k - 70).map((v) => v / 255), 1]).flat());
      if (sounds.length && look === "aurora") {
        gl.disable(gl.BLEND); gl.disable(gl.SCISSOR_TEST); gl.bindTexture(gl.TEXTURE_2D, card.parts[0]); // never read while it is made
        gl.bindFramebuffer(gl.FRAMEBUFFER, card.tableFrame); gl.viewport(0, 0, TABLE, 2); p.i("part", 0); gl.drawArrays(gl.TRIANGLES, 0, 3);
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      }
    }
    // Each part where anything of it is, no farther
    const boxes = [];
    if (beyond && (sounds.length && horizon || bass > -70)) boxes.push([1, 0, bounds(L, sounds.length && horizon ? 1.15 : 0.62, horizon && ups)]);
    if (sounds.length && !horizon) boxes.push([2, 0, bounds(L, 1 + (LAID - 1) * lying(L), true)]);
    if (horizon) sounds.forEach((s, n) => {
      if (s[3] <= SILENT || (s[0] * L.b.f[0] + s[1] * L.b.f[1] > 0) !== beyond) return;
      const [x, y, depth] = project(L, s), half = 22 / MADE * L.F * DISTANCE / depth;
      boxes.push([3, n, [x - half, y - half, x + half, y + half]]);
    });
    if (!boxes.length) return;
    gl.bindTexture(gl.TEXTURE_2D, card.table); gl.viewport(0, 0, W, H); gl.disable(gl.SCISSOR_TEST); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.enable(gl.SCISSOR_TEST); p.i("beyond", beyond ? 1 : 0);
    const all = [Infinity, Infinity, -Infinity, -Infinity];
    for (const [part, one, box] of boxes) {
      const x0 = clamp(Math.floor(box[0] * K), 0, W), y0 = clamp(Math.floor(box[1] * K), 0, H), x1 = clamp(Math.ceil(box[2] * K), 0, W), y1 = clamp(Math.ceil(box[3] * K), 0, H);
      if (x1 <= x0 || y1 <= y0) continue;
      gl.scissor(x0, H - y1, x1 - x0, y1 - y0); p.i("part", part); p.i("one", one); gl.drawArrays(gl.TRIANGLES, 0, 3);
      all[0] = Math.min(all[0], x0); all[1] = Math.min(all[1], y0); all[2] = Math.max(all[2], x1); all[3] = Math.max(all[3], y1);
    }
    gl.disable(gl.SCISSOR_TEST); gl.disable(gl.BLEND);
    const [x0, y0, x1, y1] = all, sx = w / W, sy = h / H;
    if (x1 <= x0) return;
    ctx.globalAlpha = told.appear;
    ctx.drawImage(card.canvas, x0, card.canvas.height - H + y0, x1 - x0, y1 - y0, x0 * sx, y0 * sy, (x1 - x0) * sx, (y1 - y0) * sy);
    ctx.globalAlpha = 1;
  }
  function plainLight(ctx, L, told) { // without a graphics card: a light where each comes from, a circle for the bass
    const glow = (x, y, r, rgb, a) => {
      const g = ctx.createRadialGradient(x, y, 0, x, y, r), c = rgb.map(Math.round).join();
      g.addColorStop(0, "rgba(" + c + "," + a + ")"); g.addColorStop(1, "rgba(" + c + ",0)"); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * Math.PI); ctx.fill();
    };
    for (const s of told.sounds) { const [x, y, depth] = project(L, s), [a, plain] = told.heard(s[3]), rgb = s[2] >= HIGH ? tone(told.heights || HEIGHTS, s[3]) : plain; if (s[3] > SILENT) glow(x, y, (0.10 + 0.16 * strong(s[3])) * L.F / depth, rgb, a * told.appear); }
    if (told.bass <= -70) return;
    const [a, rgb] = (told.heardBass || told.heard)(told.bass), radius = 0.20 + 0.34 * strong(told.bass);
    ctx.beginPath();
    for (let k = 0; k <= 60; k++) { const p = project(L, [radius * Math.sin(k / 30 * Math.PI), radius * Math.cos(k / 30 * Math.PI), 0]); k ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]); }
    ctx.strokeStyle = "rgba(" + rgb.map(Math.round).join() + "," + 0.6 * a * told.appear + ")"; ctx.lineWidth = 2 * L.F / FOCAL; ctx.stroke();
  }

  /** All of it, in the box's order. `told`: {look, listener: how opaque they are, sounds, bass, ears, heard: [opacity, [r, g, b]] of
   * a dB, heardBass, heardEars: the same of the bass and of the headphones' lights, `heard` if not told, heights: the colours of the
   * channels up high, [[dB, [r, g, b]]], HEIGHTS if not told, headphones: false for a listener without them, when, appear: how much of the sounds is there yet}; `objects`: what draws those of them, {flat, beyond, before}. */
  function draw(ctx, L, w, h, scale, fine, told, objects) {
    const headphones = told.headphones !== false;
    make(L, w, h, scale, fine, headphones);
    const sounds = told.sounds.filter((s) => s[3] > SILENT || s[2] >= HIGH).sort((a, b) => b[3] - a[3]).slice(0, MOST).sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]);
    const now = Object.assign({}, told, { sounds });
    put(ctx, "low", told.listener);
    ctx.drawImage(still.back.canvas, 0, 0, w, h);
    light(ctx, L, w, h, scale, now, true);
    objects.flat(); objects.beyond();
    const ears = told.ears.map((level) => (told.heardEars || told.heard)(level)), seen = told.listener;
    if (headphones) ["lefts", "rights"].forEach((name, k) => put(ctx, name, 0.8 * ears[k][0] * seen * told.appear, ears[k][1]));
    put(ctx, "head", seen);
    if (headphones) ["left", "right"].forEach((name, k) => put(ctx, name, (0.25 + 0.75 * ears[k][0]) * seen, ears[k][1].map((v) => 0.85 * v + 38)));
    light(ctx, L, w, h, scale, now, false);
    objects.before();
    ctx.drawImage(still.front.canvas, 0, 0, w, h);
  }

  // The balls of the heat map (heatstage.CIRCLES): where each is on the disc, and how large a square each has
  const CELL = 0.15, CELLS = [0.92, 0.77, 0.62, 0.47, 0.32].flatMap((r) => {
    const count = Math.round(2 * Math.PI * r / CELL);
    return Array.from({ length: count }, (_, k) => [r * Math.sin(2 * Math.PI * k / count), r * Math.cos(2 * Math.PI * k / count)]);
  });

  return { VIEWS, LOOKS, LOOK, HEIGHTS, FRAME, FOCAL, DISTANCE, BALL, EDGE, SHADOW, CELL, CELLS, around, crown, heard, between, ahead, lying, loft, tone, ways, sway, draw, ready,
    version(v) { card.version = v || ""; }, plain(on) { card.failed = on; card.gl = card.made = card.light = null; still.key = ""; } };
})();
