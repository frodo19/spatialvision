/* The places of a view's modules on its board: a grid, on which each has [column, row, columns wide, rows high].
 *
 * Only that, without the page: shell.js draws it, and tells what a hand does with one of them; here is what becomes of the
 * others. None ever covers another. A module moved goes where there is room for it; else those there give it their room, in
 * the one it leaves; else it takes the place of the one under the hand, or half of it. An edge pulled takes the modules
 * along it with it: they give what it takes, and take what it leaves. Always from the places at the start of the move, so
 * that going back gives them back. One taken away leaves its room empty: none of the others moves nor changes its size.
 */
"use strict";
const Board = (() => {
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const copy = (places) => Object.fromEntries(Object.entries(places).map(([id, p]) => [id, p.slice()]));
  const hit = (a, b) => a[0] < b[0] + b[2] && b[0] < a[0] + a[2] && a[1] < b[1] + b[3] && b[1] < a[1] + a[3];
  const foot = (places) => Math.max(0, ...Object.values(places).map((p) => p[1] + p[3]));
  const free = (p, others) => !others.some((o) => hit(p, o));

  /** The nearest place to `near` where one that large covers none of the others; null if there is none in that many rows. */
  function room(others, [x, y, w, h], cols, rows, most = Infinity) {
    let best = null, least = most;
    for (let r = 0; r + h <= rows; r++) for (let c = 0; c + w <= cols; c++) {
      const far = Math.abs(c - x) + 1.6 * Math.abs(r - y);
      if (far < least && free([c, r, w, h], others)) { least = far; best = [c, r, w, h]; }
    }
    return best;
  }
  /** That one there, and the ones it covers put where there is room, as large as they are; null if they have none. */
  function slide(places, id, at, cols, rows) {
    const out = copy(places), others = Object.keys(places).filter((k) => k !== id), moved = others.filter((k) => hit(at, places[k]));
    const taken = [at, ...others.filter((k) => !moved.includes(k)).map((k) => places[k])];
    out[id] = at;
    for (const k of moved.sort((a, b) => places[b][2] * places[b][3] - places[a][2] * places[a][3])) {
      const there = room(taken, places[k], cols, rows);
      if (!there) return null;
      out[k] = there; taken.push(there);
    }
    return out;
  }
  /** The room a module leaves, given to those along one of its sides, if they fill it exactly. */
  function fill(places, [x, y, w, h]) {
    const out = copy(places), all = Object.entries(out);
    const sides = [ // [those along it, from, how long, how they grow]
      [all.filter(([, p]) => p[0] + p[2] === x), 1, y, h, (p) => { p[2] += w; }],
      [all.filter(([, p]) => p[0] === x + w), 1, y, h, (p) => { p[0] = x; p[2] += w; }],
      [all.filter(([, p]) => p[1] + p[3] === y), 0, x, w, (p) => { p[3] += h; }],
      [all.filter(([, p]) => p[1] === y + h), 0, x, w, (p) => { p[1] = y; p[3] += h; }],
    ];
    let best = null;
    for (const [along, axis, from, long, grow] of sides) {
      const inside = along.filter(([, p]) => p[axis] < from + long && p[axis] + p[axis + 2] > from);
      if (!inside.length || inside.some(([, p]) => p[axis] < from || p[axis] + p[axis + 2] > from + long)) continue;
      if (inside.reduce((sum, [, p]) => sum + p[axis + 2], 0) !== long) continue;
      if (!best || inside.length < best[0].length) best = [inside, grow];
    }
    if (best) for (const [, p] of best[0]) best[1](p);
    return out;
  }
  /** The places once `id` is taken away: the others as they are. */
  function without(places, id) {
    const out = copy(places);
    delete out[id];
    return out;
  }
  /**
   * `id` moved: `want`, where its corner now is and how large it is; `hand`, the place on the grid under the hand (not whole);
   * `least(id)`, the smallest each may be. `places` has it as it was, or not yet (one that comes from the list).
   */
  function move(places, id, want, hand, cols, rows, least) {
    const was = places[id], others = Object.keys(places).filter((k) => k !== id), all = others.map((k) => places[k]);
    const w = Math.min(want[2], cols), h = want[3], deep = Math.max(rows, foot(places));
    const at = [clamp(Math.round(want[0]), 0, cols - w), clamp(Math.round(want[1]), 0, Math.max(0, deep - h)), w, h];
    const put = (p) => Object.assign(copy(places), { [id]: p });
    if (free(at, all)) return put(at);
    // Those it covers go into the room it leaves: tried a little around where it is held too, so that it is easily found.
    if (was) {
      const tries = [];
      for (let dx = -3; dx <= 3; dx++) for (let dy = -2; dy <= 2; dy++) {
        const p = [at[0] + dx, at[1] + dy, w, h];
        if (p[0] >= 0 && p[1] >= 0 && p[0] + w <= cols && p[1] + h <= deep && (p[0] !== was[0] || p[1] !== was[1])) tries.push([Math.abs(dx) + 1.3 * Math.abs(dy), p]);
      }
      for (const [, p] of tries.sort((a, b) => a[0] - b[0])) { const found = slide(places, id, p, cols, deep); if (found) return found; }
    }
    // Over another: by its middle, the two change places; by one of its sides, it takes that half of it.
    const under = others.find((k) => hit([hand[0], hand[1], 1e-6, 1e-6], places[k]));
    if (under) {
      const b = places[under], u = (hand[0] - b[0]) / b[2], v = (hand[1] - b[1]) / b[3];
      const near = [[u, "left"], [1 - u, "right"], [v, "up"], [1 - v, "down"]].sort((m, n) => m[0] - n[0])[0];
      const swaps = was && least(id).every((n, k) => b[2 + k] >= n) && least(under).every((n, k) => was[2 + k] >= n); // each large enough there
      const swapped = () => Object.assign(copy(places), { [id]: b.slice(), [under]: was.slice() });
      if (swaps && near[0] > 0.27) return swapped();
      const rest = was ? fill(without(places, id), was) : copy(places), t = rest[under], mine = least(id), its = least(under);
      const across = near[1] === "left" || near[1] === "right", k = across ? 2 : 3, size = across ? w : h;
      const ways = [[k, near[1]], [across ? 3 : 2, across ? (v < 0.5 ? "up" : "down") : u < 0.5 ? "left" : "right"]]; // that way, else the other
      for (const [axis, side] of ways) {
        const long = t[axis], part = clamp(Math.min(axis === k ? size : axis === 2 ? w : h, Math.round(long / 2)), mine[axis - 2], long - its[axis - 2]);
        if (part < mine[axis - 2] || long - part < its[axis - 2] || t[5 - axis] < mine[3 - axis]) continue;
        const p = t.slice(), o = t.slice(), low = side === "left" || side === "up";
        p[axis] = part; o[axis] = long - part;
        if (low) o[axis - 2] += part; else p[axis - 2] += long - part;
        return Object.assign(rest, { [id]: p, [under]: o });
      }
      if (swaps) return swapped();
    }
    // In a gap smaller than it: as large as it fits there.
    const small = least(id);
    let best = null;
    for (let ww = w; ww >= small[0]; ww--) for (let hh = h; hh >= small[1]; hh--) {
      if (best && ww * hh <= best[2] * best[3]) continue;
      const p = room(all, [clamp(Math.round(hand[0] - ww / 2), 0, cols - ww), clamp(Math.round(hand[1] - hh / 2), 0, deep - hh), ww, hh], cols, deep, 3);
      if (p) best = p;
    }
    return best ? put(best) : was ? copy(places) : add(places, id, [w, h], cols, rows, least);
  }
  /** One more: as large as told where there is room, smaller if need be; else under all the others. */
  function add(places, id, [w, h], cols, rows, least) {
    const all = Object.values(places), small = least(id);
    w = Math.min(w, cols);
    let best = null;
    for (let ww = w; ww >= small[0]; ww--) for (let hh = h; hh >= small[1]; hh--) {
      if (best && ww * hh <= best[2] * best[3]) continue;
      const p = room(all, [0, 0, ww, hh], cols, rows);
      if (p) best = p;
    }
    return Object.assign(copy(places), { [id]: best || [0, foot(places), w, h] });
  }
  /** An edge or a corner of `id` pulled by that many columns and rows: `sides`, among "l", "r", "u" and "d". */
  function pull(places, id, sides, dx, dy, cols, rows, least) {
    const out = copy(places), deep = Math.max(rows, foot(places)), mine = least(id);
    const edge = (axis, high, by) => { // axis 0: across, 1: down; high: its far side
      const a = out[id], size = axis + 2, other = 1 - axis, end = a[axis] + a[size], span = (p) => p[other] < a[other] + a[other + 2] && a[other] < p[other] + p[other + 2];
      const inside = (p) => p[other] >= a[other] && p[other] + p[other + 2] <= a[other] + a[other + 2];
      const all = Object.keys(out).filter((k) => k !== id && span(out[k])), limit = axis ? deep : cols;
      if (high) {
        const beside = all.filter((k) => out[k][axis] >= end), most = Math.min(limit, ...beside.map((k) => out[k][axis] + out[k][size] - least(k)[axis]));
        const to = clamp(end + by, a[axis] + mine[axis], most);
        for (const k of beside) {
          const p = out[k], far = p[axis] + p[size];
          if (to > p[axis]) { p[axis] = to; p[size] = far - to; } else if (p[axis] === end && inside(p)) { p[axis] = to; p[size] = far - to; }
        }
        a[size] = to - a[axis];
      } else {
        const from = a[axis], beside = all.filter((k) => out[k][axis] + out[k][size] <= from), least1 = Math.max(0, ...beside.map((k) => out[k][axis] + least(k)[axis]));
        const to = clamp(from + by, least1, end - mine[axis]);
        for (const k of beside) {
          const p = out[k], far = p[axis] + p[size];
          if (to < far || (far === from && inside(p))) p[size] = to - p[axis];
        }
        a[axis] = to; a[size] = end - to;
      }
    };
    if (sides.includes("l")) edge(0, false, dx); else if (sides.includes("r")) edge(0, true, dx);
    if (sides.includes("u")) edge(1, false, dy); else if (sides.includes("d")) edge(1, true, dy);
    return out;
  }
  return { move, pull, add, without, foot, hit, copy };
})();
if (typeof module !== "undefined") module.exports = Board;
