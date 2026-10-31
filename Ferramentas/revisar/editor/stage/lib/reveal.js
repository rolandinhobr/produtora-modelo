// Reveals that paint a picture in rather than fading it: gouache-like brush strokes laid across the image in a few
// passes, each stroke dragged out over time with bristle streaks at its edges. Deterministic in t (same frame, same
// strokes). Returns a `draw` layer; the image follows the stage camera like a normal layer on plane z.
import { W, H } from '../stage.js';
import { rng } from './fx.js';

const easeOut = (u) => 1 - Math.pow(1 - u, 2.2);

// box [x, y, w, h] in frame space at rest; strokes run at `angle` (radians) across it, in two crossing passes
export function paintReveal({ src, box, z = 2, t0 = 0, dur = 1.0, strokes = 18, seed = 5, angle = -0.38, shadow = true,
                              finish = 0.82, frame = 'rgba(20,14,8,0.8)' }) {
  const [bx, by, bw, bh] = box;
  const R = rng(seed);
  const diag = Math.hypot(bw, bh);
  // pass 1 along `angle`, pass 2 crossing it, a few dabs to close the gaps
  const S = [];
  const pass = (n, ang, wMul, tA, tB) => {
    const nx = -Math.sin(ang), ny = Math.cos(ang);           // stroke normal
    for (let i = 0; i < n; i++) {
      const off = ((i + 0.5) / n - 0.5) * diag * 0.95 + (R() - 0.5) * diag / n * 0.6;
      const len = diag * (0.75 + R() * 0.35);
      const cx = bw / 2 + nx * off, cy = bh / 2 + ny * off;
      const dir = R() < 0.5 ? 1 : -1;
      const sx = cx - Math.cos(ang) * len / 2 * dir, sy = cy - Math.sin(ang) * len / 2 * dir;
      const start = tA + (tB - tA) * (i / n) + (R() - 0.5) * 0.08;
      S.push({ sx, sy, ang, len, dir, w: diag / n * wMul * (0.8 + R() * 0.5), start, d: 0.28 + R() * 0.18,
               bend: (R() - 0.5) * 0.25, bristles: Array.from({ length: 7 }, () => ({ o: R() - 0.5, a: 0.25 + R() * 0.5, cut: 0.6 + R() * 0.4 })) });
    }
  };
  pass(strokes, angle, 1.9, 0.0, 0.55);
  pass(Math.round(strokes * 0.6), angle + 1.2, 1.5, 0.3, 0.78);
  const mask = document.createElement('canvas'), mx = mask.getContext('2d');
  const marks = document.createElement('canvas'), mk = marks.getContext('2d');   // the strokes, before their blur
  return {
    src, z,
    draw: (ctx, t, cam, img) => {
      const u = (t - t0) / dur;
      if (u <= 0 || !img || !img.complete) return;
      const d = z - (cam.dolly || 0), k = z / d;
      const tx = -(cam.x || 0) / d, ty = -(cam.y || 0) / d;
      const X = W / 2 + k * (bx - W / 2) + tx, Y = H / 2 + k * (by - H / 2) + ty, sw = bw * k, sh = bh * k;
      // the mask at the size it is drawn, in device px (4K: DPR 2), so a push toward it never magnifies the mask;
      // strokes stay in box units. The canvas only grows: resizing it every frame leaked gigabytes of GPU memory.
      const s = ctx.__dpr || 1, mw = Math.ceil(sw * s), mh = Math.ceil(sh * s);
      if (mask.width < mw || mask.height < mh) {
        mask.width = marks.width = Math.ceil(mw * 1.2); mask.height = marks.height = Math.ceil(mh * 1.2);
      }
      mx.setTransform(mw / bw, 0, 0, mh / bh, 0, 0);
      mx.globalCompositeOperation = 'source-over';
      mx.clearRect(0, 0, bw, bh);
      if (u >= 1) { mx.fillStyle = '#000'; mx.fillRect(0, 0, bw, bh); }
      else {
        // every dab and streak unblurred, then one blur over them all: a filter on each of the hundreds of dabs made
        // Chrome allocate a GPU surface per dab, gigabytes in a few frames
        mk.setTransform(mw / bw, 0, 0, mh / bh, 0, 0); mk.clearRect(0, 0, bw, bh); mk.lineCap = 'round';
        for (const s of S) {
          const p = Math.min(1, Math.max(0, (u - s.start) / s.d)); if (p <= 0) continue;
          const e = easeOut(p), L = s.len * e;
          const n = Math.max(2, Math.round(L / (s.w * 0.18)));
          for (let j = 0; j <= n; j++) {                      // the body: overlapping dabs along a gently bent path
            const f = j / n, along = L * f;
            const bend = Math.sin(f * Math.PI) * s.bend * s.w;
            const x = s.sx + Math.cos(s.ang) * along * s.dir - Math.sin(s.ang) * bend;
            const y = s.sy + Math.sin(s.ang) * along * s.dir + Math.cos(s.ang) * bend;
            const taper = Math.min(1, f * 6, (1 - f) * 3 + 0.35);
            mk.globalAlpha = 0.75 + 0.25 * Math.sin(j * 1.7 + s.start * 40);
            mk.beginPath(); mk.ellipse(x, y, s.w * 0.5 * taper, s.w * 0.42 * taper, s.ang, 0, Math.PI * 2); mk.fillStyle = '#000'; mk.fill();
          }
          for (const b of s.bristles) {                       // dry-brush streaks off the stroke's edges
            const o = b.o * s.w * 1.15, LL = L * b.cut;
            const x0 = s.sx - Math.sin(s.ang) * o, y0 = s.sy + Math.cos(s.ang) * o;
            mk.globalAlpha = b.a; mk.lineWidth = s.w * 0.06 + 1;
            mk.beginPath(); mk.moveTo(x0, y0); mk.lineTo(x0 + Math.cos(s.ang) * LL * s.dir, y0 + Math.sin(s.ang) * LL * s.dir); mk.strokeStyle = '#000'; mk.stroke();
          }
        }
        const blur = 1.2 * s * k;                                   // device px (canvas filters ignore the transform)
        mx.save(); mx.setTransform(1, 0, 0, 1, 0, 0); mx.filter = `blur(${blur}px)`;
        mx.drawImage(marks, 0, 0, mw, mh, 0, 0, mw, mh); mx.restore();
        if (u > finish) { mx.globalAlpha = (u - finish) / (1 - finish); mx.fillStyle = '#000'; mx.fillRect(0, 0, bw, bh); }
        mx.globalAlpha = 1;
      }
      mx.globalCompositeOperation = 'source-in';
      mx.drawImage(img, 0, 0, bw, bh);
      ctx.save();
      if (shadow) { ctx.shadowColor = 'rgba(0,0,0,0.7)'; ctx.shadowBlur = 60 * k * s; ctx.shadowOffsetY = 26 * k * s; }   // (shadows ignore the transform)
      ctx.drawImage(mask, 0, 0, mw, mh, X, Y, sw, sh);
      ctx.restore();
      if (u >= 1 && frame) { ctx.strokeStyle = frame; ctx.lineWidth = 1; ctx.strokeRect(X - 0.5, Y - 0.5, sw + 1, sh + 1); }
      return { affine: [sw / img.naturalWidth, 0, 0, sh / img.naturalHeight, X, Y] };
    },
  };
}
