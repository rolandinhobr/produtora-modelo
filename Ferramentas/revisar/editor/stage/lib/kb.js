// Flat artworks (prints, documents, short montage shots): one image, a framing that moves over it.
// keys: [[t, {x, y, zoom}]] where (x, y) is the point of the image (fractions 0..1) held at the frame centre and
// zoom multiplies the scale at which the image just covers the frame (`fit: 'contain'` fits it inside instead).
// Returns the layer plus `at(t)` (its transform) so glows or other layers can ride on the same image.
import { track, ease, W, H } from '../stage.js';

export function kenburns({ src, iw, ih, keys, easing = ease.inOut, fit = 'cover', z = 1, filter, css, extra }) {
  const s0 = (fit === 'cover' ? Math.max : Math.min)(W / iw, H / ih);
  const bw = iw * s0, bh = ih * s0, box = [W / 2 - bw / 2, H / 2 - bh / 2, bw, bh];
  const k = track(keys, easing);
  const at = (t) => {
    const { x, y, zoom } = k(t);
    const px = box[0] + x * bw, py = box[1] + y * bh;                      // the held point at rest
    return { scale: zoom, dx: -(px - W / 2) * zoom, dy: -(py - H / 2) * zoom };
  };
  // image fraction -> frame px at rest (for placing things on the image)
  const P = (fx, fy) => [box[0] + fx * bw, box[1] + fy * bh];
  const layer = { src, z, box, filter, css, anim: (t) => ({ ...at(t), ...(extra ? extra(t) : {}) }) };
  return { layer, at, box, P, scale: s0 };
}

// A layer that rides exactly on a kenburns image: same box and transform; html is drawn in image fractions.
export function onImage(kb, { html = '', blend = 'normal', opacity, anim } = {}) {
  return { html, z: kb.layer.z, box: kb.box, blend,
    anim: (t) => ({ ...kb.at(t), ...(opacity ? { opacity: opacity(t) } : {}), ...(anim ? anim(t) : {}) }) };
}
