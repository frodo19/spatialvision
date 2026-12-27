"use strict";
/* The module "Objects": the room seen from above, each object heard where it is, with its number and in its colour, the louder the
   larger: a disc for one on its way, a ring for one that stays. Beside it, how high each of them is; below, how many there are of
   each kind. Where several would hide one another they make room, a little. boards.py draws the same over the video. */
const Plan = (() => {
  const SIDE = 14, FOOT = 12, TOP = 21, GAP = 14, ROW = 32, LEGEND = 2 * ROW + 8, LEAST = 150, STRIP = 18, TURNED = [Math.cos(0.35), Math.sin(0.35)];
  const DIM = "#969eac", SOFT = "#a3abb9", INK = "#eceff4", LINE = "#2b303a", FINE = "#151920", GROUND = "#0a0c10", RULE = "#1d2129";
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), css = (c, a = 1) => `rgba(${c.map(Math.round).join()},${a.toFixed(3)})`;
  const capital = (text) => text.charAt(0).toLocaleUpperCase() + text.slice(1);
  const font = (size, weight = 400) => `${weight} ${size}px "Segoe UI", system-ui, -apple-system, Roboto, "Helvetica Neue", sans-serif`;
  const pen = document.createElement("canvas").getContext("2d");
  const across = (text, size, weight) => { pen.font = font(size, weight); return pen.measureText(text).width; };

  /** Where all of it stands in a module of that size: { x, y, s: the room's square; strip: the middle of the heights; legend: its
   * { x, y, w }, null without room for it; k: how large the objects are }. `words`: { front, height, moving, still }. */
  function fit(w, h, words) {
    const high = Math.max(STRIP, across(words.height, 12)), kinds = Math.max(across(words.moving, 13.5), across(words.still, 13.5)) + 22 + 44;
    const wide = w - 2 * SIDE - GAP - high, tall = h - TOP - FOOT;
    const ways = [{ s: Math.min(wide, tall - LEGEND), way: "under" }, { s: Math.min(wide - 2 * GAP - kinds, tall), way: "beside" }, { s: Math.min(wide, tall), way: "" }];
    let one = ways[0].s >= ways[1].s ? ways[0] : ways[1];
    if (one.s < Math.min(LEAST, ways[2].s)) one = ways[2];
    const s = Math.max(40, Math.floor(one.s)), all = s + GAP + high + (one.way === "beside" ? 2 * GAP + kinds : 0), x = Math.round((w - all) / 2);
    const left = tall - s - (one.way === "under" ? LEGEND : 0), y = TOP + Math.round(clamp(left / 2, 0, 12));
    const legend = one.way === "under" ? { x, y: y + s + 8, w: all } : one.way === "beside" ? { x: x + s + 3 * GAP + high, y: y + Math.round(s / 2) - ROW, w: kinds } : null;
    return { x, y, s, strip: x + s + GAP + high / 2, high, legend, k: clamp(s / 240, 0.72, 2) };
  }

  /** Those that would hide one another, [[x, y, r, number]], put apart a little, `most` at most and none out of `room` (left, top,
   * right, foot): how far each goes, [[x, y]]. The same for the same places. */
  function apart(all, most, room) {
    const to = all.map(([x, y]) => [x, y]), midx = (room[0] + room[2]) / 2, midy = (room[1] + room[3]) / 2;
    const go = (n, dx, dy) => {
      const [x, y] = all[n]; dx += to[n][0] - x; dy += to[n][1] - y;
      const far = Math.hypot(dx, dy), k = far > most ? most / far : 1;
      to[n][0] = clamp(x + dx * k, room[0], room[2]); to[n][1] = clamp(y + dy * k, room[1], room[3]);
    };
    for (let turn = 0; turn < 16; turn++) {
      let moved = false;
      for (let a = 0; a < all.length; a++) for (let b = a + 1; b < all.length; b++) {
        let dx = to[b][0] - to[a][0], dy = to[b][1] - to[a][1], far = Math.hypot(dx, dy);
        const need = all[a][2] + all[b][2] + 1;
        if (far >= need - 0.2) continue;
        let push = (need - far) / 2;
        if (far < 0.01) { const turned = Math.atan2(midy - to[a][1], midx - to[a][0]) + 0.9 * (all[b][3] % 3 - 1) + 0.1; dx = Math.cos(turned); dy = Math.sin(turned); far = 1; } // into the room, not into its corner
        push /= far;
        const px = (dx * TURNED[0] - dy * TURNED[1]) * push, py = (dx * TURNED[1] + dy * TURNED[0]) * push; // a little aside: several in a row find room beside it
        go(a, -px, -py); go(b, px, py); moved = true;
      }
      if (!moved) break;
    }
    return to.map(([x, y], n) => [x - all[n][0], y - all[n][1]]);
  }

  /** The module in that element: size(), words() and show(). */
  function make(box) {
    const still = document.createElement("canvas"), live = document.createElement("canvas");
    box.append(still, live);
    const seen = new Map();
    let w = 0, h = 0, dpr = 1, at = null, words = null, last = "", then = 0;
    const paper = (canvas) => { const g = canvas.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h); return g; };
    const less = (texts, size, room) => { const long = Math.max(...texts.map((text) => across(text, size))); return long > room ? size * room / long : size; }; // where they would not fit
    const write = (g, text, x, y, size, colour, align = "left", weight = 400) => {
      g.font = font(size, weight); g.fillStyle = colour; g.textAlign = align; g.textBaseline = "alphabetic"; g.fillText(text, x, y);
    };
    /** What does not move: the room, where its front is, the seat, the scale of the heights, the names of the kinds. */
    function room() {
      const g = paper(still), { x, y, s, strip, legend } = at, half = x + s / 2, line = (x0, y0, x1, y1) => { g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1, y1); g.stroke(); };
      g.beginPath(); g.roundRect(x + 0.5, y + 0.5, s - 1, s - 1, 8); g.fillStyle = GROUND; g.fill();
      g.strokeStyle = FINE; g.lineWidth = 1;
      for (let k = 1; k < 4; k++) { const d = Math.round(s * k / 4) + 0.5; line(x + d, y + 1, x + d, y + s - 1); line(x + 1, y + d, x + s - 1, y + d); }
      g.strokeStyle = LINE; g.beginPath(); g.roundRect(x + 0.5, y + 0.5, s - 1, s - 1, 8); g.stroke();
      g.strokeStyle = "#6b7382"; g.lineWidth = 2; g.lineCap = "round"; line(half - 0.2 * s, y + 6, half + 0.2 * s, y + 6); g.lineCap = "butt";
      const c = 0.075 * s, my = y + s / 2; // the seat, seen from above: its back is behind
      g.fillStyle = "#2a2e37"; g.beginPath(); g.roundRect(half - c / 2, my - 0.42 * c, c, 0.8 * c, 0.22 * c); g.fill();
      g.fillStyle = "#3a404c"; g.beginPath(); g.roundRect(half - c / 2, my + 0.2 * c, c, 0.34 * c, 0.16 * c); g.fill();
      write(g, words.front, half, y - 8, less([words.front], 12, s), DIM, "center");
      write(g, words.height, strip, y - 8, 12, DIM, "center");
      g.fillStyle = "#1b1f27"; g.beginPath(); g.roundRect(strip - 2, y, 4, s, 2); g.fill();
      if (!legend) return;
      const size = less([words.moving, words.still], 13.5, legend.w - 22 - 40);
      for (const [row, name] of [[0, words.still], [1, words.moving]]) {
        const middle = legend.y + ROW * (row + 0.5);
        g.beginPath(); g.arc(legend.x + 7, middle, row ? 6 : 5, 0, 2 * Math.PI);
        if (row) { g.fillStyle = SOFT; g.fill(); } else { g.strokeStyle = SOFT; g.lineWidth = 2; g.stroke(); }
        write(g, name, legend.x + 22, middle + 4.5, size, SOFT);
      }
      g.strokeStyle = RULE; g.lineWidth = 1; const between = legend.y + ROW + 0.5; line(legend.x, between, legend.x + legend.w, between);
    }
    return {
      words(told) { if (JSON.stringify(told) !== JSON.stringify(words)) { words = told; if (w) this.size(w, h, true); } },
      size(wide, high, again = false) {
        const fine = window.devicePixelRatio || 1;
        if (!words || !again && wide === w && high === h && fine === dpr) return;
        w = wide; h = high; dpr = fine; last = "";
        for (const canvas of [still, live]) { canvas.width = Math.max(1, Math.round(w * dpr)); canvas.height = Math.max(1, Math.round(h * dpr)); canvas.style.width = w + "px"; canvas.style.height = h + "px"; }
        at = fit(w, h, words); room();
      },
      /** `listed`: [[number, x, y, z, light, colour, whether it is on its way]]; `counts`: [those that stay, those on their way]. */
      show(listed, counts, time) {
        if (!at) return;
        const { x, y, s, strip, legend, k } = at, dt = then ? clamp(time - then, 0, 200) : 200, soon = 1 - Math.exp(-dt / 130);
        then = time;
        const crowd = Math.min(1, Math.sqrt(13 / Math.max(1, listed.length))), inset = 16 * k + 2, reach = s / 2 - inset, found = [];
        for (const [number, px, py, pz, light, colour, moving] of listed) {
          let one = seen.get(number); const r = (10 + 4.5 * clamp(light, 0, 1)) * k * crowd;
          if (!one) seen.set(number, one = { r, dx: 0, dy: 0, full: moving ? 1 : 0, fresh: true });
          one.r += (r - one.r) * soon; one.full = clamp(one.full + (moving ? 1 : -1) * dt / 200, 0, 1);
          Object.assign(one, { number, x: x + s / 2 + clamp(px, -1, 1) * reach, y: y + s / 2 - clamp(py, -1, 1) * reach, z: clamp(pz, 0, 1), light: clamp(light / 0.12, 0, 1), colour, when: time });
          found.push(one);
        }
        for (const [number, one] of seen) if (one.when !== time) seen.delete(number);
        found.sort((a, b) => a.number - b.number);
        const low = x + inset - 2, top = y + inset - 2, right = x + s - inset + 2, foot = y + s - inset + 2;
        const ways = apart(found.map((one) => [one.x, one.y, one.r, one.number]), 30 * k * crowd, [low, top, right, foot]);
        found.forEach((one, n) => { const now = one.fresh ? 1 : soon; one.dx += (ways[n][0] - one.dx) * now; one.dy += (ways[n][1] - one.dy) * now; one.fresh = false; });
        found.sort((a, b) => a.z - b.z || a.number - b.number); // as from above: the higher over the lower
        const key = JSON.stringify([counts, found.map((one) => [one.number, Math.round(4 * (one.x + one.dx)), Math.round(4 * (one.y + one.dy)), Math.round(100 * one.z), Math.round(6 * one.r), Math.round(20 * one.light), Math.round(20 * one.full), one.colour])]);
        if (key === last) return; // as it was: nothing to draw
        last = key;
        const g = paper(live);
        for (const one of found) {
          const cx = clamp(one.x + one.dx, low, right), cy = clamp(one.y + one.dy, top, foot), disc = (r, colour) => { g.beginPath(); g.arc(cx, cy, r, 0, 2 * Math.PI); g.fillStyle = colour; g.fill(); };
          g.globalAlpha = one.light;
          disc(one.r + 3.5 * k * crowd, css(one.colour, 0.2 * one.full)); disc(one.r, one.full < 1 ? GROUND : css(one.colour));
          if (one.full < 1) { if (one.full) disc(one.r, css(one.colour, one.full)); g.beginPath(); g.arc(cx, cy, one.r - k, 0, 2 * Math.PI); g.strokeStyle = css(one.colour); g.lineWidth = 2 * k * Math.sqrt(crowd); g.stroke(); }
          const text = String(one.number + 1), size = Math.min(12.5 * k * crowd, 1.62 * one.r / Math.max(1.05, (across(text, 100, 700) / 100)));
          write(g, text, cx, cy + 0.36 * size, size, one.full > 0.5 ? "#06080b" : INK, "center", 700);
          g.fillStyle = css(one.colour); g.beginPath(); g.roundRect(strip - 8, y + 6 + (1 - one.z) * (s - 12) - 1.5, 16, 3, 1.5); g.fill();
        }
        g.globalAlpha = 1;
        if (legend) counts.forEach((many, row) => write(g, String(many), legend.x + legend.w, legend.y + ROW * (row + 0.5) + 4.5, 14, INK, "right", 600));
      },
    };
  }
  return { make, apart, capital };
})();
