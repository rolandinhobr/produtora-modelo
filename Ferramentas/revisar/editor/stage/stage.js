// 2.5D parallax stage: image layers on planes at depth z, one camera, deterministic render(t).
//
// Frame space is 1920x1080 at rest. A layer's `box` [x, y, w, h] says where it sits in that frame when the
// camera is at rest, so every layer of a split painting lines up exactly at rest. Moving the camera by
// (x, y) frame-px shifts a layer by (x, y) / z, so far layers (big z) move less. `dolly` pushes the camera
// forward: a layer's scale becomes z / (z - dolly), so near layers grow faster.
export const W = 1920, H = 1080;

const lerp = (a, b, t) => a + (b - a) * t;
export const ease = {
  linear: (t) => t,
  inOut: (t) => t * t * (3 - 2 * t),
  inOutCubic: (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2),
  outCubic: (t) => 1 - Math.pow(1 - t, 3),
};
// keyframes: [[t, value], ...] (value can be a number or an object of numbers)
export function track(keys, easing = ease.inOut) {
  return (t) => {
    if (t <= keys[0][0]) return keys[0][1];
    for (let i = 1; i < keys.length; i++) {
      const [t1, v1] = keys[i];
      if (t <= t1) {
        const [t0, v0] = keys[i - 1], u = easing((t - t0) / (t1 - t0));
        if (typeof v0 === 'number') return lerp(v0, v1, u);
        const o = {}; for (const k in v0) o[k] = lerp(v0[k], v1[k], u); return o;
      }
    }
    return keys[keys.length - 1][1];
  };
}

// mulberry32: seeded RNG so grain is identical on every render of the same frame
function rng(seed) { return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

// A layer's name for tools and for `hide`: its own `name`, else its image's file name without the extension.
export const layerName = (L, base) => L.name || (L.src ? decodeURIComponent(new URL(L.src, base).href.split('/').pop().replace(/\.[^.]+$/, '')) : L.draw ? 'draw' : 'html');

// The editor's overrides, from the page's query (Super Parallax): `hide=a,b` leaves those layers out ("delete an
// image"); `frame=t:s,x,y;…` reframes the shot: scale s about the frame's centre, then an offset (x, y) in frame
// px, keyframed in scene time (eased; held before the first key and after the last). Screen layers stay put.
export function overrides(search) {
  const q = new URLSearchParams(search);
  const hide = new Set((q.get('hide') || '').split(',').map((x) => x.trim()).filter(Boolean));
  const keys = (q.get('frame') || '').split(';').filter(Boolean).map((k) => {
    const [t, v = ''] = k.split(':'); const [s = 1, x = 0, y = 0] = v.split(',').map(Number);
    return [Number(t), { s, x, y }];
  }).filter(([t, v]) => Number.isFinite(t) && Number.isFinite(v.s) && v.s > 0).sort((a, b) => a[0] - b[0]);
  return { hide, frame: keys.length ? track(keys) : null };
}

export function mount(root, scene, base, opts = {}) {
  const hide = opts.hide || new Set();
  let reframe = opts.frame || null;
  root.innerHTML = '';
  Object.assign(root.style, { position: 'relative', width: W + 'px', height: H + 'px', overflow: 'hidden', background: scene.background || '#000' });
  // scene.zoom(t) → {s, fx, fy}: a lens push toward screen point (fx, fy) over every layer, without changing the
  // parallax (for push-throughs into a detail). Layers with `screen: true` sit above it, unzoomed.
  const lens = document.createElement('div'), top = document.createElement('div');
  for (const e of [lens, top]) Object.assign(e.style, { position: 'absolute', left: 0, top: 0, width: W + 'px', height: H + 'px', transformOrigin: '0 0' });
  // scene.loupe(t) → {x, y, r, s, fx, fy} or null: a magnifying lens. A second copy of the scene, magnified s× about
  // scene point (fx, fy) (default: the lens centre, i.e. in place), shown in a circle of radius r at (x, y), with a
  // thin brass rim, a soft shadow and a faint glass sheen. The shot itself carries on underneath. Per layer:
  // `loupe: false` leaves a layer out of the lens, `loupeFilter` adds a filter there (e.g. blur for depth of field).
  let lbox = null, linner = null, ring = null;
  if (scene.loupe) {
    lbox = document.createElement('div'); linner = document.createElement('div'); ring = document.createElement('div');
    Object.assign(lbox.style, { position: 'absolute', inset: 0, overflow: 'hidden', display: 'none', background: scene.background || '#000' });
    Object.assign(linner.style, { position: 'absolute', left: 0, top: 0, width: W + 'px', height: H + 'px', transformOrigin: '0 0' });
    lbox.appendChild(linner);
    Object.assign(ring.style, { position: 'absolute', display: 'none', borderRadius: '50%', boxSizing: 'border-box', pointerEvents: 'none',
      border: '3px solid rgba(150,116,58,0.95)',
      boxShadow: '0 10px 28px rgba(22,15,8,0.38), 0 0 0 1px rgba(46,32,16,0.6), inset 0 0 0 1px rgba(46,32,16,0.55), inset 0 0 26px 6px rgba(30,22,12,0.26)',
      background: 'radial-gradient(circle at 30% 24%, rgba(255,250,236,0.07), rgba(255,250,236,0) 40%)', ...(scene.loupeRing || {}) });
  }
  root.append(lens, ...(lbox ? [lbox, ring] : []), top);
  // `draw: (ctx, t, cam, img) => …` makes a canvas layer in screen space (1920x1080, no transform): the scene paints it
  // every frame itself, e.g. a ground plane whose rows move at different speeds. Its `src` is preloaded as `img`.
  // The canvas is backed at the device pixel ratio (DPR 2 for 4K renders) and drawn with a scale(DPR) transform, so
  // draw code keeps working in frame px; `ctx.__dpr` is there for what the transform doesn't scale (canvas filter
  // blur, shadows) and for draw code that sets an absolute transform. A draw that paints its `img` returns
  // `{ affine: [a, b, c, d, e, f] }`, the image's own px → frame px where it drew it (CSS matrix order; for a
  // perspective draw, its largest scale), so the layer inspector can check the image's resolution like any layer's.
  const DPR = window.devicePixelRatio || 1;
  const drawImgs = [];
  // A layer's own `css.transform` (e.g. `scaleX(-1)`, to mirror it) is kept under the camera: render appends it to the
  // stage's transform, so it applies first, about the layer's own origin (its `css.transformOrigin`, else the middle
  // of its box, as on a plain element), and the camera then moves the result. (dx, dy) goes from the stage's origin
  // (the frame's centre) to the middle of the box. A drawn layer's canvas keeps its css.transform as it is.
  const own = (L, dx, dy) => {
    const T = L.css && L.css.transform;
    if (!T || T === 'none') return '';
    if (!CSS.supports('transform', T)) throw new Error(`layer "${layerName(L, base)}": css.transform "${T}" is not a CSS transform`);
    return L.css.transformOrigin || L.css['transform-origin'] || !(dx || dy) ? ` ${T}` : ` translate(${dx}px, ${dy}px) ${T} translate(${-dx}px, ${-dy}px)`;
  };
  const make = (L) => {
    if (L.draw) {
      const el = document.createElement('canvas'); el.width = Math.round(W * DPR); el.height = Math.round(H * DPR);
      Object.assign(el.style, { position: 'absolute', left: 0, top: 0, width: W + 'px', height: H + 'px', ...(L.css || {}) });
      if (L.src) { el.__img = new Image(); el.__img.src = new URL(L.src, base).href; drawImgs.push(el.__img); }
      el.__ctx = el.getContext('2d'); el.__ctx.__dpr = DPR; el.__own = own(L, 0, 0);
      return el;
    }
    const el = L.html !== undefined ? document.createElement('div') : new Image();
    if (L.html !== undefined) el.innerHTML = L.html; else { el.src = new URL(L.src, base).href; el.decoding = 'sync'; el.draggable = false; }
    const [x, y, w, h] = L.box || [0, 0, W, H];
    Object.assign(el.style, { position: 'absolute', left: x + 'px', top: y + 'px', width: w + 'px', height: h + 'px',
      transformOrigin: `${W / 2 - x}px ${H / 2 - y}px`, willChange: 'transform', mixBlendMode: L.blend || 'normal', ...(L.css || {}) });
    el.__own = own(L, x + w / 2 - W / 2, y + h / 2 - H / 2);
    return el;
  };
  const nodes = [];
  for (const L of scene.layers) {
    if (hide.has(layerName(L, base))) continue;
    const el = make(L); (L.screen ? top : lens).appendChild(el);
    const twin = lbox && !L.screen && L.loupe !== false ? make(L) : null; if (twin) linner.appendChild(twin);
    nodes.push({ L, el, twin });
  }
  // finishing: grain + vignette, above all layers
  const grain = document.createElement('canvas'); grain.width = W / 2; grain.height = H / 2;
  Object.assign(grain.style, { position: 'absolute', inset: 0, width: W + 'px', height: H + 'px', mixBlendMode: 'overlay', opacity: scene.grain ?? 0.07, pointerEvents: 'none' });
  const vig = document.createElement('div');
  Object.assign(vig.style, { position: 'absolute', inset: 0, pointerEvents: 'none',
    background: `radial-gradient(ellipse 75% 70% at 50% 48%, transparent 55%, rgba(${scene.vignetteRGB || '10,8,20'},${scene.vignette ?? 0.45}) 100%)` });
  root.append(vig, grain);
  const overlay = document.createElement('div'); Object.assign(overlay.style, { position: 'absolute', inset: 0, pointerEvents: 'none' });
  root.appendChild(overlay);
  const g = grain.getContext('2d'), img = g.createImageData(grain.width, grain.height);

  function render(t) {
    const cam = scene.camera ? scene.camera(t) : { x: 0, y: 0, dolly: 0 };
    let Z = { s: 1, x: 0, y: 0 };                                                  // the lens push, as s·p + (x, y)
    if (scene.zoom) {
      const { s = 1, fx = W / 2, fy = H / 2, tx = 0, ty = 0 } = scene.zoom(t);     // (tx, ty): then pan by this much
      Z = { s, x: fx * (1 - s) + tx, y: fy * (1 - s) + ty };
    }
    if (reframe) {                                                                 // the editor's framing, over the lens
      const f = reframe(t);
      Z = { s: f.s * Z.s, x: f.s * (Z.x - W / 2) + W / 2 + f.x, y: f.s * (Z.y - H / 2) + H / 2 + f.y };
    }
    if (scene.zoom || reframe) lens.style.transform = `translate(${Z.x}px, ${Z.y}px) scale(${Z.s})`;
    const lp = lbox ? scene.loupe(t) : null, open = lp && lp.r > 0.5;
    if (lbox) {
      lbox.style.display = ring.style.display = open ? 'block' : 'none';
      if (open) {
        const { x, y, r, s = 3, fx = x, fy = y } = lp;
        lbox.style.clipPath = `circle(${r}px at ${x}px ${y}px)`;
        linner.style.transform = `translate(${x - s * fx + s * Z.x}px, ${y - s * fy + s * Z.y}px) scale(${s * Z.s})`;
        Object.assign(ring.style, { left: x - r + 'px', top: y - r + 'px', width: 2 * r + 'px', height: 2 * r + 'px', opacity: lp.ring ?? 1 });
      }
    }
    for (const node of nodes) {
      const { L, el, twin } = node;
      if (L.draw) {
        el.__ctx.setTransform(DPR, 0, 0, DPR, 0, 0); el.__ctx.clearRect(0, 0, W, H);
        el.__placed = L.draw(el.__ctx, t, cam, el.__img) || null; el.__Z = Z;
        continue;
      }
      const a = L.anim ? L.anim(t) : {};
      const z = L.z ?? 1, d = z - (cam.dolly || 0), k = (z / d) * (a.scale ?? 1);
      const tx = -(cam.x || 0) / d + (a.dx || 0), ty = -(cam.y || 0) / d + (a.dy || 0);
      node.last = { k, tx, ty, sy: a.sy ?? 1, rotate: a.rotate || 0, opacity: a.opacity ?? L.opacity ?? 1, Z };
      for (const e of twin && open ? [el, twin] : [el]) {
        e.style.transform = `translate(${tx}px, ${ty}px) scale(${k})${a.sy ? ` scaleY(${a.sy})` : ''}${a.rotate ? ` rotate(${a.rotate}deg)` : ''}${e.__own}`;
        if (a.opacity !== undefined || L.opacity !== undefined) e.style.opacity = a.opacity ?? L.opacity;
        const f = [a.filter ?? L.filter, e === twin ? L.loupeFilter : ''].filter(Boolean).join(' ');
        if (f || e.style.filter) e.style.filter = f;
        if (a.bg !== undefined) e.style.background = a.bg;
        if (a.html !== undefined && a.html !== e.__html) { e.innerHTML = a.html; e.__html = a.html; }
      }
    }
    const r = rng(Math.floor(t * 24) + 7);
    for (let i = 0; i < img.data.length; i += 4) { const v = 128 + (r() - 0.5) * 255; img.data[i] = img.data[i + 1] = img.data[i + 2] = v; img.data[i + 3] = 255; }
    g.putImageData(img, 0, 0);
    if (scene.overlay) overlay.innerHTML = scene.overlay(t);
    if (scene.vignetteAt) vig.style.opacity = scene.vignetteAt(t);   // 0..1 × the scene's vignette (e.g. none in a whiteout)
  }
  // describe(t): where render(t) put every layer, for tools (Super Parallax's layer inspector, scene/1 format).
  // Image layers: the affine from the image's own pixels to frame px, CSS matrix order [a, b, c, d, e, f], plus `rest`
  // (camera at rest, no animation: how the layers line up as painted). Code-drawn layers: their alpha in frame space,
  // as a small PNG (1/4 size). `alphaScale` sets that size. A layer's own css.transform is in both; a 3D one is
  // flattened, and such a layer is `approx` (the reason, as for a rotated one).
  function describe(t, { alphaScale = 0.25 } = {}) {
    render(t);
    // affines in CSS matrix order: mul(A, B) is B, then A
    const mul = (A, B) => [A[0] * B[0] + A[2] * B[1], A[1] * B[0] + A[3] * B[1], A[0] * B[2] + A[2] * B[3], A[1] * B[2] + A[3] * B[3],
      A[0] * B[4] + A[2] * B[5] + A[4], A[1] * B[4] + A[3] * B[5] + A[5]];
    // the element's transform origin, in its own px
    const origin = (cs) => cs.transformOrigin.split(' ').slice(0, 2).map(parseFloat);
    // its own css.transform, in its own px: read back from the browser, which resolves % and em
    const ownOf = (el, cs) => {
      if (!el.__own) return {};
      const keep = el.style.transform; el.style.transform = el.__own;
      const M = new DOMMatrix(cs.transform); el.style.transform = keep;
      const [ox, oy] = origin(cs);
      return { m: mul([1, 0, 0, 1, ox, oy], mul([M.a, M.b, M.c, M.d, M.e, M.f], [1, 0, 0, 1, -ox, -oy])), flat: !M.is2D };
    };
    // image px → box px → its own transform → the camera's, about the element's origin o → the lens
    const place = (L, el, o, m, k, tx, ty, sy, Z) => {
      const [x, y, w, h] = L.box || [0, 0, W, H], iw = el.naturalWidth || w, ih = el.naturalHeight || h;
      const z = L.screen ? { s: 1, x: 0, y: 0 } : Z;
      const cam = [k, 0, 0, k * sy, x + o[0] + tx - k * o[0], y + o[1] + ty - k * sy * o[1]];
      return mul([z.s, 0, 0, z.s, z.x, z.y], mul(cam, mul(m || [1, 0, 0, 1, 0, 0], [w / iw, 0, 0, h / ih, 0, 0])));
    };
    const R = root.getBoundingClientRect();
    return nodes.map(({ L, el, last }) => {
      const src = L.src ? new URL(L.src, base).href : null;
      const cs = getComputedStyle(el), own = ownOf(el, cs);
      const out = { name: layerName(L, base), src, z: L.z ?? 1,
        screen: !!L.screen, animated: !!L.anim, ...((cs.maskImage || cs.webkitMaskImage || 'none') !== 'none' ? { masked: true } : {}) };
      if (L.draw) {
        const c = document.createElement('canvas'); c.width = Math.round(W * alphaScale); c.height = Math.round(H * alphaScale);
        const g = c.getContext('2d');
        if (own.m) { g.setTransform(...mul([c.width / W, 0, 0, c.height / H, 0, 0], own.m)); g.drawImage(el, 0, 0, W, H); }
        else g.drawImage(el, 0, 0, c.width, c.height);
        // where it drew its image, through its own transform and the lens (a lens push also magnifies the canvas: `zoom`)
        const p = el.__img && el.__placed && el.__placed.affine, z = L.screen ? { s: 1, x: 0, y: 0 } : el.__Z;
        const placed = p ? { affine: mul([z.s, 0, 0, z.s, z.x, z.y], own.m ? mul(own.m, p) : p), zoom: z.s } : {};
        return { ...out, kind: 'draw', size: el.__img ? [el.__img.naturalWidth, el.__img.naturalHeight] : null, ...placed,
          ...(own.flat ? { approx: 'its css.transform is 3D' } : {}), alpha: c.toDataURL('image/png') };
      }
      if (L.html !== undefined || !last) {
        // markup: its box on screen, and whether its own background makes it opaque (a CSS sky, a veil)
        const r = el.getBoundingClientRect(), bg = cs.backgroundColor.match(/[\d.]+/g) || [];
        const opaque = cs.backgroundImage !== 'none' || (bg.length === 3 || (bg.length === 4 && +bg[3] >= 0.99));
        let op = 1; for (let e = el; e && e !== root; e = e.parentElement) op *= +getComputedStyle(e).opacity;
        return { ...out, kind: 'html', opaque, rect: [r.left - R.left, r.top - R.top, r.right - R.left, r.bottom - R.top], opacity: op };
      }
      // a CSS blur on the layer (element px), which makes its own resolution moot where it is wider than its pixels
      const blur = [...cs.filter.matchAll(/blur\(([\d.]+)px\)/g)].reduce((a, m) => a + Number(m[1]), 0);
      const o = origin(cs), approx = last.rotate ? 'rotated in the scene' : own.flat ? 'its css.transform is 3D' : false;
      return { ...out, kind: 'image', size: [el.naturalWidth, el.naturalHeight], opacity: last.opacity, approx, blur,
        affine: place(L, el, o, own.m, last.k, last.tx, last.ty, last.sy, last.Z), rest: place(L, el, o, own.m, 1, 0, 0, 1, { s: 1, x: 0, y: 0 }) };
    });
  }
  const imgs = [...root.querySelectorAll('img'), ...drawImgs];
  const ready = Promise.all(imgs.map((el) => el.decode().catch(() => {}))).then(() => document.fonts.ready);
  // setReframe(fn | null): change the framing without reloading (the editor drags it live)
  return { render, ready, describe, setReframe: (f) => { reframe = f; } };
}
