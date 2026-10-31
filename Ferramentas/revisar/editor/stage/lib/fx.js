// Light, air and weather for scenes: firelight flicker, glows, drifting sparks, snow, blizzards, monotone curves.
// Code only makes light and weather here; every object in a scene is real painted art.
export const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
export const smooth = (a, b, t) => { const u = clamp((t - a) / (b - a)); return u * u * (3 - 2 * u); };
export const fade = (t, a, b, c, d) => smooth(a, b, t) * (1 - smooth(c, d, t));   // 0 → 1 over a..b, 1 → 0 over c..d

// firelight: a sum of incommensurate sines, 0..1, different per seed
export function flicker(t, seed = 1, speed = 1) {
  const s = seed * 12.9898;
  const v = Math.sin(t * 7.3 * speed + s) * 0.35 + Math.sin(t * 13.1 * speed + s * 2.1) * 0.25 + Math.sin(t * 23.7 * speed + s * 3.7) * 0.2 + Math.sin(t * 2.1 * speed + s * 0.7) * 0.2;
  return clamp(0.5 + v * 0.5);
}

// a soft radial glow on plane z; opacity(t) animates it
export function glow({ x, y, r, ry, color = '255,150,70', z = 5, blend = 'screen', opacity = () => 1, anim }) {
  const w = 2 * r, h = 2 * (ry ?? r);
  return { html: '', z, box: [x - r, y - (ry ?? r), w, h], blend,
    css: { background: `radial-gradient(closest-side, rgba(${color},0.95), rgba(${color},0.45) 45%, rgba(${color},0) 100%)` },
    anim: (t) => ({ opacity: opacity(t), ...(anim ? anim(t) : {}) }) };
}

// mulberry32
export function rng(seed) { return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

// sparks rising from a source box [x, y, w] (frame px at rest) on plane z; deterministic in t
export function sparks({ x, y, w, n = 24, rise = 260, life = 2.6, drift = 30, size = 3, color = '255,190,110', z = 5, seed = 7, opacity = () => 1, spread = 1 }) {
  const R = rng(seed), P = Array.from({ length: n }, () => ({ x: R() * w, t0: R() * life, sp: 0.7 + R() * 0.6, ph: R() * 6.28, s: 0.6 + R() * 0.8, dx: (R() - 0.5) * 2 }));
  const W = w + drift * 4, H = rise + 40;
  return { html: '', z, box: [x - drift * 2, y - rise, W, H], blend: 'screen',
    anim: (t) => {
      const o = opacity(t); if (o <= 0.001) return { opacity: 0, html: '' };
      let s = '';
      for (const p of P) {
        const a = ((t + p.t0) % life) / life;                                  // age 0..1
        const px = drift * 2 + p.x + Math.sin(t * 1.3 * p.sp + p.ph) * drift * a + p.dx * drift * a * spread;
        const py = H - 20 - a * rise * p.sp;
        const al = Math.sin(Math.PI * Math.min(1, a * 1.3)) * (0.55 + 0.45 * Math.sin(t * 9 * p.sp + p.ph));
        const d = size * p.s * (1 - a * 0.5);
        s += `<i style="position:absolute;left:${px.toFixed(1)}px;top:${py.toFixed(1)}px;width:${d.toFixed(2)}px;height:${d.toFixed(2)}px;border-radius:50%;background:rgba(${color},${Math.max(0, al).toFixed(3)});box-shadow:0 0 ${(d * 2.2).toFixed(1)}px rgba(${color},${(Math.max(0, al) * 0.8).toFixed(3)})"></i>`;
      }
      return { opacity: o, html: s };
    } };
}

// wind-blown snow across a box [x, y, w, h] on plane z: flakes stream sideways (wind > 0 → right), wobbling
export function snow({ x = -200, y = -100, w = 2320, h = 1280, n = 90, wind = 260, fall = 60, size = 2.6, z = 2, seed = 3, opacity = () => 1, color = '245,248,255' }) {
  const R = rng(seed), P = Array.from({ length: n }, () => ({ x: R() * w, y: R() * h, sp: 0.6 + R() * 0.8, ph: R() * 6.28, s: 0.5 + R() * 1.0, a: 0.35 + R() * 0.5 }));
  return { html: '', z, box: [x, y, w, h], blend: 'screen',
    anim: (t) => {
      const o = opacity(t); if (o <= 0.001) return { opacity: 0, html: '' };
      let s = '';
      for (const p of P) {
        const px = ((p.x + t * wind * p.sp) % w + w) % w, py = ((p.y + t * fall * p.sp + Math.sin(t * 2.3 * p.sp + p.ph) * 14) % h + h) % h;
        const d = size * p.s;
        s += `<i style="position:absolute;left:${px.toFixed(1)}px;top:${py.toFixed(1)}px;width:${(d * 1.8).toFixed(2)}px;height:${d.toFixed(2)}px;border-radius:50%;background:rgba(${color},${p.a.toFixed(2)});filter:blur(${(0.4 + p.s * 0.5).toFixed(2)}px)"></i>`;
      }
      return { opacity: o, html: s };
    } };
}

// monotone cubic (Fritsch–Carlson) through [[t, v], ...]: never overshoots, and between rising (or falling) anchors
// it never stops, so a camera or a balloon driven by it slows down but never halts at a keyframe
export function monotone(pts) {
  const n = pts.length, x = pts.map((p) => p[0]), y = pts.map((p) => p[1]);
  const d = [], m = new Array(n);
  for (let i = 0; i < n - 1; i++) d.push((y[i + 1] - y[i]) / (x[i + 1] - x[i]));
  m[0] = d[0]; m[n - 1] = d[n - 2];
  for (let i = 1; i < n - 1; i++) {
    const h0 = x[i] - x[i - 1], h1 = x[i + 1] - x[i];
    m[i] = d[i - 1] * d[i] <= 0 ? 0 : (3 * (h0 + h1)) / ((2 * h1 + h0) / d[i - 1] + (h1 + 2 * h0) / d[i]);
  }
  return (t) => {
    if (t <= x[0]) return y[0]; if (t >= x[n - 1]) return y[n - 1];
    let i = 0; while (t > x[i + 1]) i++;
    const h = x[i + 1] - x[i], u = (t - x[i]) / h, u2 = u * u, u3 = u2 * u;
    return (2 * u3 - 3 * u2 + 1) * y[i] + (u3 - 2 * u2 + u) * h * m[i] + (-2 * u3 + 3 * u2) * y[i + 1] + (u3 - u2) * h * m[i + 1];
  };
}

// a blizzard as a screen-space canvas (`draw` layer): snow streaks on three depths blown along the wind, motion-blurred
// by their speed, near flakes big and soft, plus gusty veils of spindrift. amount(t) 0..1 scales everything.
export function blizzard({ amount = () => 1, seed = 9, wind = 1500, drop = 0.22, n = [520, 260, 46] } = {}) {
  const R = rng(seed), Wd = 1920, Hd = 1080;
  const layers = [
    { n: n[0], v: 0.55, len: 16, w: 1.0, a: 0.45, blur: 0 },     // far: fine streaks
    { n: n[1], v: 1.0, len: 34, w: 2.0, a: 0.6, blur: 0.6 },      // mid
    { n: n[2], v: 1.7, len: 70, w: 6.0, a: 0.45, blur: 3.5 },     // near: big soft flakes
  ].map((L) => ({ ...L, P: Array.from({ length: L.n }, () => ({ x: R() * Wd * 1.2, y: R() * Hd, s: 0.6 + R() * 0.8, ph: R() * 6.28 })) }));
  return {
    draw: (ctx, t) => {
      const A = amount(t); if (A <= 0.002) return;
      const gust = 0.75 + 0.25 * Math.sin(t * 1.7) + 0.15 * Math.sin(t * 4.3 + 1);
      // distance travelled = the integral of the gusting speed (t * speed(t) would run backwards as a gust eases)
      const dist = 0.75 * t - (0.25 / 1.7) * (Math.cos(t * 1.7) - 1) - (0.15 / 4.3) * (Math.cos(t * 4.3 + 1) - Math.cos(1));
      // spindrift veils: soft horizontal bands racing across
      for (let i = 0; i < 4; i++) {
        const y = ((i * 311 + t * 40) % (Hd + 400)) - 200, x = ((t * wind * 0.9 * (0.7 + i * 0.15) + i * 700) % (Wd + 1600)) - 800;
        const g = ctx.createRadialGradient(x, y, 10, x, y, 700);
        g.addColorStop(0, `rgba(232,238,248,${0.16 * A * gust})`); g.addColorStop(1, 'rgba(232,238,248,0)');
        ctx.save(); ctx.translate(x, y); ctx.scale(2.6, 0.55); ctx.translate(-x, -y); ctx.fillStyle = g; ctx.fillRect(x - 800, y - 800, 1600, 1600); ctx.restore();
      }
      ctx.lineCap = 'round';
      for (const L of layers) {
        ctx.filter = L.blur ? `blur(${L.blur * (ctx.__dpr || 1)}px)` : 'none';
        const vy = wind * L.v * drop;
        const len = L.len * gust, dx = len, dy = len * drop;
        for (let b = 0; b < 3; b++) {                         // three alpha buckets per depth
          ctx.strokeStyle = `rgba(240,244,252,${L.a * A * [0.45, 0.75, 1][b]})`;
          ctx.lineWidth = L.w * [0.8, 1, 1.25][b];
          ctx.beginPath();
          for (let i = b; i < L.P.length; i += 3) {
            const p = L.P[i];
            const x = ((p.x + dist * wind * L.v * p.s) % (Wd * 1.2) + Wd * 1.2) % (Wd * 1.2) - Wd * 0.1;
            const y = ((p.y + t * vy * p.s + Math.sin(t * 3 * p.s + p.ph) * 12) % Hd + Hd) % Hd;
            ctx.moveTo(x, y); ctx.lineTo(x - dx * p.s, y - dy * p.s * (0.8 + 0.4 * Math.sin(p.ph)));
          }
          ctx.stroke();
        }
      }
      ctx.filter = 'none';
    },
  };
}

// periodic value noise (wraps in x and y), shaped into a texture of blowing snow: white, alpha = the drifts
function snowCurtain(seed, W = 1024, H = 512) {
  const R = rng(seed), oct = [[4, 2, 0.5], [8, 4, 0.25], [16, 8, 0.14], [32, 16, 0.08], [64, 32, 0.04]];
  const grids = oct.map(([cx, cy]) => Float32Array.from({ length: cx * cy }, () => R()));
  // one pixel of wrapped padding all round, so a tile drawn from the inner rect samples its neighbour across the seam
  const img = new ImageData(W + 2, H + 2), d = img.data;
  for (let py = 0; py < H + 2; py++) for (let px = 0; px < W + 2; px++) {
    const x = (px - 1 + W) % W, y = (py - 1 + H) % H;
    let v = 0;
    for (let o = 0; o < oct.length; o++) {
      const [cx, cy, wgt] = oct[o], g = grids[o];
      const fx = (x / W) * cx, fy = (y / H) * cy, ix = Math.floor(fx), iy = Math.floor(fy), tx = fx - ix, ty = fy - iy;
      const sx = tx * tx * (3 - 2 * tx), sy = ty * ty * (3 - 2 * ty), x1 = (ix + 1) % cx, y1 = (iy + 1) % cy;
      v += wgt * ((g[iy * cx + ix] * (1 - sx) + g[iy * cx + x1] * sx) * (1 - sy) + (g[y1 * cx + ix] * (1 - sx) + g[y1 * cx + x1] * sx) * sy);
    }
    const al = clamp((v / 1.01 - 0.47) * 2.8), i = (py * (W + 2) + px) * 4;
    d[i] = 240; d[i + 1] = 244; d[i + 2] = 251; d[i + 3] = Math.round(255 * Math.pow(al, 1.35));
  }
  const c = document.createElement('canvas'); c.width = W + 2; c.height = H + 2; c.getContext('2d').putImageData(img, 0, 0);
  c.tw = W; c.th = H;                                               // the tile is the inner rect
  return c;
}

// a snowstorm as a screen-space canvas (`draw` layer), deterministic in t. Snow on three depths drawn as soft sprites
// (far: fine specks, mid: soft streaks, near: big out-of-focus flakes), smeared along the wind by their speed, and two
// curtains of blowing snow (scrolled noise) whose density surges with the gusts. Every position follows the integral
// of the wind, so a gust speeds the snow up or slows it but never sends it back. amount(t): 0..1, up to ~1.8 for a
// whiteout. wind: px/s of the middle depth at amount 1; drop: how steeply it falls.
export function snowstorm({ amount = () => 1, seed = 5, wind = 1250, drop = 0.2, n = [900, 380, 60], curtain = 1 } = {}) {
  const R = rng(seed), Wd = 1920, Hd = 1080;
  const G = [[0.25, 0.7, R() * 6.28], [0.12, 1.9, R() * 6.28], [0.06, 4.3, R() * 6.28]];        // slow gusts
  const gust = (t) => 1 + G.reduce((s, [a, f, p]) => s + a * Math.sin(f * t + p), 0);
  const dist = (t) => t - G.reduce((s, [a, f, p]) => s + (a / f) * (Math.cos(f * t + p) - Math.cos(p)), 0);
  const sprite = (w, h, blur) => {
    const c = document.createElement('canvas'); c.width = w; c.height = h; const g = c.getContext('2d');
    g.filter = `blur(${blur}px)`; g.fillStyle = '#f3f6fb';
    g.beginPath(); g.ellipse(w / 2, h / 2, w / 2 - 2.2 * blur, h / 2 - 2.2 * blur, 0, 0, 7); g.fill(); return c;
  };
  const flake = sprite(48, 48, 5), streak = sprite(72, 18, 2.6), speck = sprite(24, 10, 1.2);
  const ang = Math.atan2(drop, 1), ca = Math.cos(ang), sa = Math.sin(ang);
  const layers = [
    { n: n[0], v: 0.5, w: 3.2, h: 1.6, stretch: 3.0, a: 0.5, spr: speck },
    { n: n[1], v: 1.0, w: 7, h: 3.2, stretch: 3.6, a: 0.55, spr: streak },
    { n: n[2], v: 1.9, w: 30, h: 22, stretch: 1.5, a: 0.3, spr: flake },
  ].map((L) => ({ ...L, P: Array.from({ length: L.n }, () => ({ x: R() * Wd * 1.3, y: R() * Hd, s: 0.65 + R() * 0.7, ph: R() * 6.28, f: 0.5 + R() })) }));
  let tex = null;                                                    // made on first use (needs the page's canvas)
  return {
    draw: (ctx, t) => {
      const A = amount(t); if (A <= 0.002) return;
      if (!tex) tex = [snowCurtain(seed * 7 + 1), snowCurtain(seed * 7 + 2)];
      const gu = gust(t), D = dist(t) * wind, s = ctx.__dpr || 1;
      ctx.save();
      // curtains of blowing snow: a big slow sheet and a finer, faster one; denser in the gusts
      if (curtain) for (const [k, sc, spd, al, fall] of [[0, 2.3, 0.75, 0.42, 40], [1, 1.35, 1.3, 0.3, 70]]) {
        const c = tex[k], w = Math.round(c.tw * sc), h = Math.round(c.th * sc);    // whole-pixel tiles that abut exactly
        const ox = Math.round((D * spd) % w) - w, oy = Math.round((t * fall) % h) - h;
        ctx.globalAlpha = Math.min(1, al * A * (0.65 + 0.55 * (gu - 0.6)) * curtain);
        for (let x = ox; x < Wd; x += w) for (let y = oy; y < Hd; y += h) ctx.drawImage(c, 1, 1, c.tw, c.th, x, y, w, h);
      }
      // the flakes, far to near
      for (const L of layers) {
        const dx = D * L.v, span = Wd * 1.3, k = Math.min(1.6, (wind * L.v * gu) / 1400);
        const len = L.w * (1 + L.stretch * k), hh = L.h;
        for (const p of L.P) {
          const X = ((p.x + dx * p.s) % span + span) % span - Wd * 0.15;
          const Y = ((p.y + D * L.v * p.s * drop + 14 * Math.sin(t * 1.1 * p.f + p.ph)) % Hd + Hd) % Hd;
          ctx.globalAlpha = Math.min(1, L.a * A * (0.45 + 0.55 * p.s));
          ctx.setTransform(s * ca, s * sa, -s * sa, s * ca, s * X, s * Y);
          ctx.drawImage(L.spr, -len * p.s / 2, -hh * p.s / 2, len * p.s, hh * p.s);
        }
      }
      ctx.restore();
    },
  };
}

