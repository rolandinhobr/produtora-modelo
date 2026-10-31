// Editor · editor view. The cut as tracks, from the project's timeline.json. The director drags, nudges,
// trims, fades, mutes, switches off, reframes a shot or hides one of its layers; every change is an op on
// edits.json, after which the server re-runs the project's plan (and then its mix), and this page reloads the
// timeline the plan rewrote. Two ways to watch:
//   · Last render: the proxy video with its own sound, exactly as rendered.
//   · Your edit: the picture assembled here from each shot's render (with its dissolves), or the live scene where a
//     render no longer fits; the sound is the project's own mix of the edit once it has rendered, and until then a
//     mix made here from the clips (approximate).
// A timeline whose plan sets the flags `split` and `picture_order` also lets the director cut a clip at the playhead
// (S; ⇧S cuts every track), drop a shot between two others (the gap it leaves closes, the rest ripples) and remove a
// shot closing the gap. Those are the edit fields `split`, `after` and `remove`; the plan makes the parts (<id>~1, <id>~2).
// Route: /e/<id>
import { MARK } from './icons.js';

const P = (d) => `<path d="${d}"/>`;
const SV = (b) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${b}</svg>`;
const IC = {
  play: SV('<path d="M7 4.8v14.4a.8.8 0 0 0 1.2.7l11.3-7.2a.8.8 0 0 0 0-1.4L8.2 4.1A.8.8 0 0 0 7 4.8z" fill="currentColor" stroke="none"/>'),
  pause: SV('<rect x="6.5" y="4.5" width="4" height="15" rx="1" fill="currentColor" stroke="none"/><rect x="13.5" y="4.5" width="4" height="15" rx="1" fill="currentColor" stroke="none"/>'),
  send: SV(P('M14.5 21.7a.5.5 0 0 0 .9 0l6.5-19a.5.5 0 0 0-.6-.6l-19 6.5a.5.5 0 0 0 0 .9l7.9 3.2a2 2 0 0 1 1.1 1.1z') + P('M21.9 2.1 10.9 13.1')),
  check: SV(P('M20 6 9 17l-5-5')),
  undo: SV(P('M9 14 4.5 9.5 9 5') + P('M4.5 9.5H15a5 5 0 0 1 0 10h-3.5')),
  layers: SV(P('m12 2 9 5-9 5-9-5z') + P('m3 12 9 5 9-5') + P('m3 17 9 5 9-5')),
  copy: SV('<rect x="8.5" y="8.5" width="11" height="11" rx="2"/>' + P('M15.5 8.5V6A1.5 1.5 0 0 0 14 4.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5')),
  fit: SV(P('M3 8V5a2 2 0 0 1 2-2h3') + P('M16 3h3a2 2 0 0 1 2 2v3') + P('M21 16v3a2 2 0 0 1-2 2h-3') + P('M8 21H5a2 2 0 0 1-2-2v-3')),
  eye: SV(P('M2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 19.88 0 1 1 0 0 1 0 .7 10.75 10.75 0 0 1-19.88 0') + '<circle cx="12" cy="12" r="3"/>'),
  eyeOff: SV(P('M10.73 5.08A10.43 10.43 0 0 1 12 5c4.97 0 8.6 3.2 9.94 6.65a1 1 0 0 1 0 .7 10.75 10.75 0 0 1-1.44 2.49') + P('M14.08 14.16a3 3 0 0 1-4.24-4.24') + P('M17.48 17.5A10.75 10.75 0 0 1 2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 4.45-5.14') + P('m2 2 20 20')),
  frame: SV(P('M6 2v14a2 2 0 0 0 2 2h14') + P('M18 22V8a2 2 0 0 0-2-2H2')),
  key: SV(P('M12 2.5 21.5 12 12 21.5 2.5 12z')),
};
const icon = (n) => `<span class="icon">${IC[n] || ''}</span>`;
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
function h(tag, attrs = {}, html = '') { const e = document.createElement(tag); for (const [k, v] of Object.entries(attrs)) { if (k === 'class') e.className = v; else if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (v != null) e.setAttribute(k, v); } if (html) e.innerHTML = html; return e; }
const fmt = (t) => { t = Math.max(0, t || 0); const m = Math.floor(t / 60), s = t - m * 60; return `${m}:${s.toFixed(2).padStart(5, '0')}`; };
const sgn = (v, d = 2) => `${v >= 0 ? '+' : '−'}${Math.abs(v).toFixed(d)}`;
const dbToLin = (db) => Math.pow(10, db / 20);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
function toast(msg, kind = '') { const e = h('div', { class: `toast ${kind}` }, esc(msg)); $('#toasts').append(e); setTimeout(() => e.remove(), kind === 'error' ? 7000 : 3200); }

const id = location.pathname.split('/').pop();
const api = async (path, body) => {
  let r;
  try { r = await fetch(`/api/edit/${id}${path}`, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}); }
  catch { throw new Error('Sem conexão com o Editor'); }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || `Erro ${r.status}`);
  return d;
};
const fileUrl = (p) => `/api/edit/${id}/file?p=${encodeURIComponent(p)}`;

const KIND = { picture: 'pic', narration: 'nar', music: 'mus', sfx: 'sfx' };
const LANE_H = { picture: 46, narration: 40, music: 30, sfx: 24, markers: 22 };
const COLOR = { pic: '#8f7cf2', nar: '#58a8ff', mus: '#3fc7a8', sfx: '#f2a33a' };
// a track's name on screen: its label, else the usual ids in Portuguese, else the id
const TRACK_PT = { picture: 'Imagem', narration: 'Narração', music: 'Música', sfx: 'Efeitos', markers: 'Marcadores' };
const trackName = (tr) => tr.label || TRACK_PT[tr.id] || tr.id;
const LAYER_KIND_PT = { draw: 'desenho', image: 'imagem' };   // the stage's layer kinds (html stays html)
const FIELDS = ['dt', 'gain_db', 'mute', 'disable', 'trim_in', 'trim_out', 'fade_in', 'fade_out', 'query', 'src', 'src_from', 'split', 'after', 'remove'];

const S = {
  d: null, tl: null, edits: {}, tedits: {}, unsent: [], pps: 12, sel: null, selTrack: null, mode: 'edit', playing: false,
  t: 0, history: [], pend: {}, dur: {}, peaks: new Map(), tlRev: 0, rev: 0, plan: {}, misses: 0, framing: null,
  frameKeys: null, clock: null,
};

// ------------------------------------------------------------------------------------------- clip geometry
const tracks = () => S.tl.tracks || [];
// a shot taken out (remove) and a sound it silenced stay in the timeline file but not on screen
function rawClips(tr) { return tr.clips || []; }
function clipsOf(tr) { return rawClips(tr).filter((c) => !c.removed); }
const canSplit = () => !!S.tl.split;
const canReorder = () => !!S.tl.picture_order;
// the name of a clip for the list of changes: a clip that was split is named after its first part
function labelOf(cid) {
  for (const tr of tracks()) for (const c of rawClips(tr)) if (c.id === cid) return c.label || c.id;
  for (const tr of tracks()) for (const c of rawClips(tr)) if (c.id.startsWith(`${cid}~`)) return (c.label || c.id).split(' · parte')[0];
  return cid;
}
function partOf(cid) { return clipById(cid) || tracks().flatMap(clipsOf).find((c) => c.id.startsWith(`${cid}~`)) || null; }
// the shots in the order the plan puts them (also the switched-off and removed ones): where a dropped shot goes
const pictureSeq = () => { const t = trackById('picture') || tracks().find((x) => x.kind === 'picture'); return t ? rawClips(t).slice().sort((a, b) => (a.seq ?? 0) - (b.seq ?? 0)) : []; };
function trackOf(cid) { return tracks().find((tr) => clipsOf(tr).some((c) => c.id === cid)); }
function trackById(tid) { return tracks().find((tr) => tr.id === tid); }
function clipById(cid) { for (const tr of tracks()) for (const c of clipsOf(tr)) if (c.id === cid) return c; return null; }
function srcDur(c) { return S.dur[c.src] ?? (S.peaks.get(c.src)?.duration) ?? null; }
// alternativas de um som: a que está sendo ouvida (ALT.ouvindo) ou a escolhida (edição src) toca no lugar do original,
// com o mesmo comprimento, a partir do começo do arquivo novo (ou do ponto que a busca indicou)
const ALT = { lista: {}, ouvindo: {}, timer: null };
function swap(c) {
  const e = S.edits[c.id] || {};
  const cand = ALT.ouvindo[c.id] || (e.src ? { src: e.src, from: e.src_from || 0 } : null);
  if (!cand || cand.src === c.src) return c;
  const from0 = c.from || 0, span = c.to != null ? c.to - from0 : (srcDur(c) != null ? srcDur(c) - from0 : null);
  const from = cand.from || 0;
  return { ...c, src: cand.src, from, to: span != null ? from + span : null, reverse: false, ramp: null };
}
const defFade = (c, tr, k) => c[k] ?? (tr.id === 'narration' ? (k === 'fade_in' ? 0.01 : 0.03) : (k === 'fade_in' ? 0.005 : 0.01));
// what the page shows before the plan has rewritten the timeline: a drop, trim or fade still on its way. With no plan
// command at all, the edits themselves are shown on top of the timeline.
function ov(cid) {
  if (S.pend[cid]) return { dt: 0, head: 0, tail: 0, ...S.pend[cid] };
  if (S.d.has_plan) return { dt: 0, head: 0, tail: 0 };
  const e = S.edits[cid] || {};
  return { dt: e.dt || 0, head: e.trim_in || 0, tail: e.trim_out || 0, fade_in: e.fade_in, fade_out: e.fade_out };
}
function baseLen(c, tr) {
  if (tr.kind === 'picture') return c.end - c.start;
  const to = c.to ?? (srcDur(c) ?? (c.from || 0) + 2), src = to - (c.from || 0), rate = c.rate || 1;
  if (!c.ramp) return src / rate;
  // a speed ramp: play until the source is used up, at rate × ramp(t)
  let t = c.at, used = 0;
  while (used < src && t < c.at + 4 * src / rate + 60) { used += 0.01 * rate * interp(c.ramp, t); t += 0.01; }
  return t - c.at;
}
// a timeline with picture_trim lets a shot's edges trim the shot itself (the plan ripples the rest); without it, a
// shot's edge moves a cut
const trims = (tr) => tr.kind !== 'picture' || !!S.tl.picture_trim;
function clipLen(c, tr) { const o = ov(c.id); return Math.max(0.04, baseLen(c, tr) - (trims(tr) ? o.head + o.tail : 0)); }
function clipStart(c, tr) { const o = ov(c.id); return (tr.kind === 'picture' ? c.start + (trims(tr) ? o.head : 0) : c.at + o.head) + o.dt; }
function fadeOf(c, tr, k) { const o = ov(c.id); return o[k] ?? defFade(c, tr, k); }
const isMuted = (c) => !!(S.edits[c.id]?.mute || c.muted);
const isOff = (c) => !!(S.edits[c.id]?.disable || c.disabled);
const trackMuted = (tr) => !!(tr.muted || S.tedits[tr.id]?.mute);
const pictures = () => clipsOf(trackById('picture') || tracks().find((t) => t.kind === 'picture') || { clips: [] });
const onShots = () => pictures().filter((c) => !isOff(c)).slice().sort((a, b) => a.start - b.start);

// ------------------------------------------------------------------------------------------- boot
async function load() {
  const d = await api('');
  S.d = d; S.tl = d.timeline; S.edits = d.edits.clips; S.tedits = d.edits.tracks || {}; S.unsent = d.edits.unsent;
  S.tlRev = d.tl_rev; S.rev = d.edits.rev; S.plan = d.plan || {}; S.pend = {};
  loadAlt();
  document.title = `${d.title} · Editor`;
}

const ui = {};
async function main() {
  try { await load(); } catch (e) { document.getElementById('app').innerHTML = `<div style="padding:40px"><h2>Não deu para abrir esta linha do tempo</h2><p class="dim">${esc(e.message)}</p></div>`; return; }
  build();
  if (S.d.problems?.length) toast(`A linha do tempo tem ${S.d.problems.length} problema${S.d.problems.length > 1 ? 's' : ''}: ${S.d.problems[0]}`, 'error');
  setInterval(poll, 1500);
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') poll(); });
  requestAnimationFrame(tick);
}

function build() {
  const app = document.getElementById('app');
  const assembled = pictures().some((c) => c.src || c.stage);
  app.innerHTML = `
  <div class="ed">
    <header>
      <a class="brand" href="/" title="Editor">${MARK}<span>Editor</span></a>
      <div class="title"><b>${esc(S.d.title)}</b><span class="mono">${esc(S.d.timeline_path)}</span></div>
      <div class="grow"></div>
      <span class="pill hidden" id="renderpill"><i></i><span></span></span>
      <span class="pill" id="planpill"><i></i><span>planejamento</span></span>
      <button class="btn" id="send"></button>
    </header>
    <div class="top">
      <div class="viewer" id="viewer"><div class="screen" id="screen"></div></div>
      <aside class="inspector" id="insp"></aside>
    </div>
    <div class="transport">
      <button class="btn icon-only" id="play" title="Reproduzir / pausar (Espaço)">${icon('play')}</button>
      <span class="tc" id="tc"></span>
      <div class="seg" id="mode" title="O que você vê e ouve">
        <button data-m="edit" title="O corte como você editou: o render de cada plano (ou a cena ao vivo) e a mixagem da sua edição">Sua edição</button>
        <button data-m="rendered" title="O último render, exatamente como saiu, antes das suas mudanças">Último render</button></div>
      <span class="snd dim" id="snd"></span>
      <div class="grow"></div>
      <button class="btn ghost small" id="undo" title="Desfazer (⌘Z)">${icon('undo')} Desfazer</button>
      <div class="zoom">Zoom <input type="range" id="zoom" min="2" max="240" step="1"> <button class="btn ghost icon-only" id="fit" title="Ver o corte inteiro">${icon('fit')}</button></div>
    </div>
    <div class="tl">
      <div class="heads" id="heads"></div>
      <div class="lanes" id="lanes"><div class="canvas" id="canvas"></div></div>
    </div>
  </div>`;
  buildViewer();
  $('#play').onclick = () => setPlaying(!S.playing);
  $('#mode').onclick = (e) => { const m = e.target.dataset.m; if (m) setMode(m); };
  $('#zoom').oninput = (e) => zoomTo(+e.target.value);
  $('#fit').onclick = fit;
  $('#undo').onclick = undo;
  $('#send').onclick = openSend;
  setMode(assembled || !S.tl.proxy?.video ? 'edit' : 'rendered', true);
  fit(); requestAnimationFrame(() => requestAnimationFrame(fit));   // again once the layout has settled
  renderInspector(); renderHeader();
  wireTimeline();
  window.addEventListener('keydown', onKey);
}

// ------------------------------------------------------------------------------------------- timeline drawing
function lanesFor(tr) {
  if (tr.kind === 'markers') return { lanes: 1, at: {} };
  const items = clipsOf(tr).map((c) => ({ c, s: clipStart(c, tr), e: clipStart(c, tr) + Math.max(0.05, clipLen(c, tr)) })).sort((a, b) => a.s - b.s);
  const ends = [], at = {};
  for (const it of items) {
    let k = ends.findIndex((e) => e <= it.s + 1e-6);
    if (tr.kind === 'picture') k = 0;
    if (k < 0) { k = ends.length; ends.push(0); }
    ends[k] = Math.max(ends[k] || 0, it.e); at[it.c.id] = k;
  }
  return { lanes: Math.max(1, ends.length), at };
}
const laneH = (tr) => LANE_H[tr.id] || LANE_H[tr.kind === 'audio' ? 'sfx' : tr.kind] || 26;
function trackHeight(tr, n) { return 6 + n * laneH(tr); }

function render() {
  const canvas = $('#canvas'), heads = $('#heads'), lanes = $('#lanes');
  const scroll = { x: lanes.scrollLeft, y: lanes.scrollTop };
  const W = Math.ceil((S.tl.length || 60) * S.pps) + 80;
  canvas.style.width = `${W}px`;
  canvas.innerHTML = ''; heads.innerHTML = '<div class="ruler-pad"></div>';
  const ruler = h('div', { class: 'ruler', id: 'ruler' });
  const step = [0.5, 1, 2, 5, 10, 15, 30, 60].find((s) => s * S.pps >= 70) || 60;
  for (let t = 0; t <= S.tl.length + step; t += step) {
    ruler.append(h('div', { class: 'tick', style: `left:${t * S.pps}px` }, fmt(t).replace(/\.00$/, '')));
    if (step * S.pps > 140) ruler.append(h('div', { class: 'tick minor', style: `left:${(t + step / 2) * S.pps}px` }));
  }
  for (const m of markers()) ruler.append(h('div', { class: 'mk', style: `left:${m.t * S.pps}px`, title: m.label }));
  canvas.append(ruler);
  for (const tr of tracks()) {
    const L = lanesFor(tr);
    const hgt = trackHeight(tr, L.lanes);
    const k = KIND[tr.id] || (tr.kind === 'picture' ? 'pic' : tr.kind === 'markers' ? 'mk' : 'sfx');
    const te = S.tedits[tr.id];
    const head = h('div', { class: `head ${S.selTrack === tr.id ? 'sel' : ''} ${tr.kind === 'audio' ? 'pick' : ''}`, style: `height:${hgt}px`, 'data-track': tr.id,
      title: tr.kind === 'audio' ? 'Clique para o volume da faixa inteira' : '' },
      `<i style="background:${COLOR[k] || '#777'}"></i><span class="hn">${esc(trackName(tr))}</span>`
      + (te ? `<span class="tb">${[te.gain_db ? `${sgn(te.gain_db, 1)}dB` : '', te.mute ? 'mudo' : ''].filter(Boolean).join(' ')}</span>` : ''));
    if (tr.kind === 'audio') head.onclick = () => selectTrack(tr.id);
    heads.append(head);
    const row = h('div', { class: `track ${trackMuted(tr) ? 'muted-track' : ''}`, style: `height:${hgt}px`, 'data-track': tr.id });
    if (tr.kind === 'markers') {
      for (const m of tr.items || []) row.append(h('div', { class: 'marker', style: `left:${m.t * S.pps}px` }, `<span>${esc(m.label)}</span>`));
    } else {
      for (const c of clipsOf(tr)) row.append(clipEl(c, tr, k, L.at[c.id] || 0, laneH(tr)));
    }
    canvas.append(row);
  }
  ui.playhead = h('div', { class: 'playhead' }); canvas.append(ui.playhead);
  lanes.scrollLeft = scroll.x; lanes.scrollTop = scroll.y;
  heads.scrollTop = lanes.scrollTop;
  drawPlayhead();
}

function markers() { return tracks().find((t) => t.kind === 'markers')?.items || []; }

function fadeSvg(w, H, fi, fo) {
  return `<svg class="fades" width="${w}" height="${H}" viewBox="0 0 ${w} ${H}" preserveAspectRatio="none">
    ${fi > 1.5 ? `<path d="M0 0 L${Math.min(fi, w)} 0 L0 ${H} Z"/><line x1="0" y1="${H}" x2="${Math.min(fi, w)}" y2="0"/>` : ''}
    ${fo > 1.5 ? `<path d="M${w} 0 L${Math.max(0, w - fo)} 0 L${w} ${H} Z"/><line x1="${w}" y1="${H}" x2="${Math.max(0, w - fo)}" y2="0"/>` : ''}</svg>`;
}
function clipEl(c, tr, k, lane, lh) {
  const s = clipStart(c, tr), len = clipLen(c, tr), e = S.edits[c.id], w = Math.max(3, len * S.pps - 1);
  const rendering = tr.kind === 'picture' && S.plan?.render?.running && (S.plan.render.shots || []).includes(c.scene);
  const el = h('div', { class: `clip ${k} ${S.sel === c.id ? 'sel' : ''} ${e ? 'edited' : ''} ${isMuted(c) ? 'mute' : ''} ${isOff(c) ? 'off' : ''} ${c.stale && !isOff(c) ? 'stale' : ''} ${rendering ? 'rendering' : ''}`,
    style: `left:${s * S.pps}px;width:${w}px;top:${3 + lane * lh}px;height:${lh - 4}px`, 'data-id': c.id,
    title: `${c.label || c.id} · ${fmt(s)} → ${fmt(s + len)}${c.stale && !isOff(c) ? `\nO render está desatualizado: ${c.stale}` : ''}` });
  if (tr.kind === 'picture' && canReorder() && c.src) {      // a shot that moved: its own render, not the proxy at its new time
    el.style.backgroundImage = `url(/api/edit/${id}/thumb?p=${encodeURIComponent(c.src)}&t=${((c.src_from || 0) + Math.min(len / 2, 1.5)).toFixed(2)}&h=${Math.round(lh - 4) * 2})`;
  } else if (tr.kind === 'picture' && S.tl.proxy?.video) {
    el.style.backgroundImage = `url(/api/edit/${id}/thumb?t=${(c.start + Math.min(len / 2, 1.5)).toFixed(2)}&h=${Math.round(lh - 4) * 2})`;
  }
  if (tr.kind === 'audio' && c.src) {
    const cv = h('canvas'); el.append(cv);
    drawWave(cv, swap(c), len, lh - 4, COLOR[k]);
    // the clip's fades, as shaded corners; on the selected clip, handles to drag them
    const fi = fadeOf(c, tr, 'fade_in') * S.pps, fo = fadeOf(c, tr, 'fade_out') * S.pps;
    if (fi > 1.5 || fo > 1.5) el.insertAdjacentHTML('beforeend', fadeSvg(w, lh - 4, fi, fo));
    if (S.sel === c.id && w > 24) {
      el.append(h('div', { class: 'fh', 'data-f': 'fade_in', style: `left:${clamp(fi, 0, w - 8) - 4}px`, title: 'Arraste para mudar o fade-in' }));
      el.append(h('div', { class: 'fh', 'data-f': 'fade_out', style: `left:${clamp(w - fo, 8, w) - 5}px`, title: 'Arraste para mudar o fade-out' }));
    }
  }
  el.append(h('div', { class: 'lab' }, esc(c.label || c.id)));
  el.append(h('div', { class: 'edge l', 'data-edge': 'l', title: trims(tr) ? 'Arraste para aparar o início' : 'Arraste para mover este corte' }));
  el.append(h('div', { class: 'edge r', 'data-edge': 'r', title: trims(tr) ? 'Arraste para aparar o fim' : 'Arraste para mover o próximo corte' }));
  const bits = [];
  if (e?.dt) bits.push(`${sgn(e.dt)}s`);
  if (e?.gain_db) bits.push(`${sgn(e.gain_db, 1)}dB`);
  if (e?.trim_in || e?.trim_out) bits.push('aparado');
  if (e?.after) bits.push('movido');
  if (e?.fade_in != null || e?.fade_out != null) bits.push('fade');
  if (e?.query?.frame) bits.push('enquadrado');
  if (e?.query?.hide) { const n = e.query.hide.split(',').length; bits.push(`−${n} camada${n > 1 ? 's' : ''}`); }
  if (bits.length) el.append(h('div', { class: 'badge' }, bits.join(' ')));
  if (c.stale && !isOff(c)) el.append(h('div', { class: 'stalemark', title: `O render está desatualizado: ${c.stale}` }, '↻'));
  return el;
}

async function peaksFor(src) {
  if (S.peaks.has(src)) return S.peaks.get(src);
  const p = api(`/peaks?p=${encodeURIComponent(src)}`).catch(() => ({ peaks: [], rate: 100 }));
  S.peaks.set(src, p);
  const r = await p; S.peaks.set(src, r);
  if (r.duration && S.dur[src] == null) {
    S.dur[src] = r.duration;
    // clips that play to the end of their file get their real length now
    if (tracks().some((tr) => clipsOf(tr).some((c) => c.src === src && c.to == null))) { clearTimeout(ui.reRender); ui.reRender = setTimeout(render, 60); }
  }
  return r;
}
async function drawWave(cv, c, len, hgt, color) {
  const pk = await peaksFor(c.src);
  if (!pk.peaks?.length) return;
  const w = Math.min(4096, Math.max(2, Math.round(len * S.pps))), dpr = Math.min(2, devicePixelRatio || 1);
  cv.width = Math.round(w * dpr); cv.height = Math.round(hgt * dpr);
  const g = cv.getContext('2d'); g.scale(dpr, dpr);
  g.fillStyle = color + 'a0';
  const o = ov(c.id), r = c.rate || 1;
  let from = c.from || 0, to = c.to ?? pk.duration ?? from + len;
  if (!c.reverse) { from += o.head * r; to -= o.tail * r; } else { to -= o.head * r; from += o.tail * r; }
  const mid = hgt / 2 + 4;
  for (let x = 0; x < w; x++) {
    let u = x / w; if (c.reverse) u = 1 - u;
    const i0 = Math.floor((from + u * (to - from)) * pk.rate), i1 = Math.max(i0 + 1, Math.floor((from + (u + 1 / w) * (to - from)) * pk.rate));
    let m = 0; for (let i = i0; i < i1 && i < pk.peaks.length; i++) m = Math.max(m, pk.peaks[i]);
    const a = (m / 255) * (hgt / 2 - 5);
    g.fillRect(x, mid - a, 1, Math.max(1, a * 2));
  }
}

function drawPlayhead() { if (ui.playhead) ui.playhead.style.left = `${S.t * S.pps}px`; $('#tc').innerHTML = `${fmt(S.t)} <small>/ ${fmt(S.tl.length)}</small>`; }

function zoomTo(pps, anchorT = S.t) {
  const lanes = $('#lanes'), x = anchorT * S.pps - lanes.scrollLeft;
  S.pps = Math.max(2, Math.min(240, pps)); $('#zoom').value = S.pps;
  render(); lanes.scrollLeft = anchorT * S.pps - x;
}
function fit() { const w = $('#lanes').clientWidth - 30; zoomTo(Math.max(2, w / (S.tl.length || 60)), 0); }

// ------------------------------------------------------------------------------------------- interaction
function wireTimeline() {
  const lanes = $('#lanes'), heads = $('#heads');
  lanes.addEventListener('scroll', () => { heads.scrollTop = lanes.scrollTop; });
  lanes.addEventListener('wheel', (e) => {
    if (e.ctrlKey || e.metaKey) { e.preventDefault(); const r = lanes.getBoundingClientRect(); const t = (e.clientX - r.left + lanes.scrollLeft) / S.pps; zoomTo(S.pps * Math.exp(-e.deltaY * 0.01), t); }
  }, { passive: false });
  lanes.addEventListener('pointerdown', (e) => {
    const r = lanes.getBoundingClientRect(), tAt = (x) => Math.max(0, (x - r.left + lanes.scrollLeft) / S.pps);
    const clip = e.target.closest('.clip');
    if (e.target.closest('#ruler')) {          // scrub
      seek(tAt(e.clientX));
      const mv = (ev) => seek(tAt(ev.clientX)), up = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); };
      addEventListener('pointermove', mv); addEventListener('pointerup', up);
      return;
    }
    if (!clip) { select(null); seek(tAt(e.clientX)); return; }
    const fh = e.target.closest('.fh'), edge = e.target.closest('.edge');
    if (fh) return startFade(e, clip, fh.dataset.f);
    if (edge) return startTrim(e, clip, edge.dataset.edge);
    startDrag(e, clip);
  });
}

// snap a time to markers, cuts, sentences and the playhead; returns [t, the point it snapped to]
function snapTo(t, points, alt) {
  if (alt) return [t, null];
  let best = 7 / S.pps, snap = null;
  for (const p of points) { const d = Math.abs(p - t); if (d < best) { best = d; snap = p; } }
  return [snap ?? t, snap];
}
const fq = (t) => Math.round(t * (S.tl.fps || 24)) / (S.tl.fps || 24);

function startDrag(e, el) {
  const cid = el.dataset.id, c = clipById(cid), tr = trackOf(cid);
  if (S.sel !== cid) { S.sel = cid; S.selTrack = null; document.querySelectorAll('.clip.sel').forEach((x) => x.classList.remove('sel')); el.classList.add('sel'); renderInspector(); }
  if (tr.kind === 'picture' && canReorder() && !isOff(c)) return startReorder(e, el);
  const s0 = clipStart(c, tr), x0 = e.clientX, len = clipLen(c, tr);
  let moved = false, s = s0;
  const points = snapPoints(cid);
  const mv = (ev) => {
    const dx = ev.clientX - x0;
    if (!moved && Math.abs(dx) < 3) return;
    moved = true; el.classList.add('drag');
    s = s0 + dx / S.pps;
    let snap = null;
    if (!ev.altKey) {                      // snap the start or the end, whichever is nearer
      const [a, sa] = snapTo(s, points), [b, sb] = snapTo(s + len, points);
      if (sa != null && (sb == null || Math.abs(a - s) <= Math.abs(b - s - len))) { s = a; snap = sa; } else if (sb != null) { s = b - len; snap = sb; }
    }
    s = fq(s);
    el.style.left = `${s * S.pps}px`;
    showSnap(snap);
  };
  const up = async () => {
    removeEventListener('pointermove', mv); removeEventListener('pointerup', up); showSnap(null);
    el.classList.remove('drag');
    if (!moved) { if (S.framing && S.framing !== cid) stopFraming(); render(); return; }
    const delta = s - s0;
    if (Math.abs(delta) < 1e-4) return;
    await setClip(cid, { dt: +(((S.edits[cid]?.dt) || 0) + delta).toFixed(4) }, { dt: delta });
  };
  addEventListener('pointermove', mv); addEventListener('pointerup', up);
}

// Dragging a shot by the middle (timeline with picture_order): the shot is lifted out of its place (the gap closes) and
// dropped at the cut nearest the pointer, where the next shots make room. A marker shows the cut; dropping back where it
// was changes nothing. Saved as `after: <the shot that ends up just before it>`.
function startReorder(e, el) {
  const cid = el.dataset.id, c = clipById(cid), tr = trackOf(cid);
  const lanes = $('#lanes'), row = el.parentElement, V = onShots(), d = V.findIndex((x) => x.id === cid);
  const cuts = [...V.map((x) => x.start), V.length ? V[V.length - 1].end : 0];     // a cut before each shot, and the end
  const tAt = (x) => (x - lanes.getBoundingClientRect().left + lanes.scrollLeft) / S.pps;
  const x0 = e.clientX, grab = tAt(x0) - clipStart(c, tr);
  let moved = false, last = x0, j = d, ghost = null, mark = null, timer = null, cancelled = false;
  const upd = () => {
    const t = tAt(last);
    j = cuts.reduce((best, ct, i) => (Math.abs(ct - t) < Math.abs(cuts[best] - t) ? i : best), 0);
    ghost.style.left = `${(t - grab) * S.pps}px`;
    mark.style.left = `${cuts[j] * S.pps}px`;
    mark.classList.toggle('noop', j === d || j === d + 1);
  };
  const end = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); removeEventListener('keydown', key, true); clearInterval(timer); ghost?.remove(); mark?.remove(); el.classList.remove('moving'); };
  const key = (ev) => { if (ev.key === 'Escape') { cancelled = true; ev.stopPropagation(); end(); render(); } };
  const mv = (ev) => {
    if (!moved && Math.abs(ev.clientX - x0) < 4) return;
    last = ev.clientX;
    if (!moved) {
      moved = true; el.classList.add('moving');
      ghost = el.cloneNode(true); ghost.classList.remove('sel'); ghost.classList.add('ghost'); ghost.removeAttribute('data-id'); row.append(ghost);
      mark = h('div', { class: 'insmark' }); row.append(mark);
      timer = setInterval(() => {            // near the edge of the lanes, scroll
        const r = lanes.getBoundingClientRect();
        if (last > r.right - 40) lanes.scrollLeft += 14; else if (last < r.left + 40) lanes.scrollLeft -= 14; else return;
        upd();
      }, 30);
    }
    upd();
  };
  const up = async () => {
    if (cancelled) return;
    end();
    if (!moved) { if (S.framing && S.framing !== cid) stopFraming(); render(); return; }
    if (j === d || j === d + 1) return render();                      // dropped where it was
    if (planBusy()) { render(); return toast('Espere o planejamento terminar para mover de novo'); }
    const rest = pictureSeq().filter((x) => x.id !== cid), Y = V[j] || null;
    const k = Y ? rest.findIndex((x) => x.id === Y.id) : rest.length;
    const after = k > 0 ? rest[k - 1].id : '^';
    // what was hung after this shot stays where it is: it follows the shot that was before it
    const full = pictureSeq(), i0 = full.findIndex((x) => x.id === cid), prev = i0 > 0 ? full[i0 - 1].id : '^';
    const items = [{ clip: cid, values: { after } }];
    for (const [k2, v] of Object.entries(S.edits)) if (k2 !== cid && v.after === cid) items.push({ clip: k2, values: { after: prev } });
    await applyItems(items, [cid]);
  };
  addEventListener('pointermove', mv); addEventListener('pointerup', up); addEventListener('keydown', key, true);
}

// an audio clip's edge: a trim (the sound stays put); a shot's edge: a trim of the shot when the timeline has
// picture_trim (the plan says how much render is left either side: room_head, room_tail), else its cut (left) or the
// next shot's (right)
function startTrim(e, el, side) {
  const cid = el.dataset.id, c = clipById(cid), tr = trackOf(cid);
  e.stopPropagation();
  if (!trims(tr)) {
    if (side === 'l') return startDrag(e, el);
    const on = onShots(), k = on.findIndex((x) => x.id === cid), nx = on[k + 1];
    const nel = nx && document.querySelector(`.clip[data-id="${CSS.escape(nx.id)}"]`);
    return nel && startDrag(e, nel);
  }
  if (S.sel !== cid) { S.sel = cid; S.selTrack = null; renderInspector(); }
  const s0 = clipStart(c, tr), len0 = clipLen(c, tr), x0 = e.clientX, rate = c.rate || 1;
  const e0 = S.edits[cid] || {}, dur = srcDur(c), pic = tr.kind === 'picture';
  // how far it can grow: to the start of its source at the head (its end, if reversed), and the other way
  const roomHead = pic ? (c.room_head || 0) : c.reverse ? (dur != null ? (dur - (c.to ?? dur)) / rate : 0) : (c.from || 0) / rate;
  const roomTail = pic ? (c.room_tail || 0) : c.reverse ? (c.from || 0) / rate : (dur != null && c.to != null ? (dur - c.to) / rate : 0);
  const points = snapPoints(cid);
  let d = 0, moved = false;
  const mv = (ev) => {
    const dx = ev.clientX - x0;
    if (!moved && Math.abs(dx) < 2) return;
    moved = true; el.classList.add('drag');
    let t, snap;
    if (side === 'l') {
      [t, snap] = snapTo(s0 + dx / S.pps, points, ev.altKey);
      d = clamp(fq(t) - s0, -roomHead, len0 - 0.05);
      el.style.left = `${(s0 + d) * S.pps}px`; el.style.width = `${Math.max(3, (len0 - d) * S.pps - 1)}px`;
    } else {
      [t, snap] = snapTo(s0 + len0 + dx / S.pps, points, ev.altKey);
      d = clamp(s0 + len0 - fq(t), -roomTail, len0 - 0.05);
      el.style.width = `${Math.max(3, (len0 - d) * S.pps - 1)}px`;
    }
    showSnap(snap);
  };
  const up = async () => {
    removeEventListener('pointermove', mv); removeEventListener('pointerup', up); showSnap(null); el.classList.remove('drag');
    if (!moved || Math.abs(d) < 1e-4) return render();
    const k = side === 'l' ? 'trim_in' : 'trim_out';
    await setClip(cid, { [k]: +((e0[k] || 0) + d).toFixed(4) }, side === 'l' ? { head: d } : { tail: d });
  };
  addEventListener('pointermove', mv); addEventListener('pointerup', up);
}

function startFade(e, el, k) {
  const cid = el.dataset.id, c = clipById(cid), tr = trackOf(cid);
  e.stopPropagation();
  const r = el.getBoundingClientRect(), len = clipLen(c, tr), handle = el.querySelector(`.fh[data-f="${k}"]`);
  let v = fadeOf(c, tr, k);
  const tip = h('div', { class: 'fadetip' }); el.append(tip);
  const mv = (ev) => {
    const x = clamp(ev.clientX - r.left, 0, r.width);
    v = clamp(fq((k === 'fade_in' ? x : r.width - x) / S.pps), 0, len);
    S.pend[cid] = { ...(S.pend[cid] || {}), [k]: v };
    tip.textContent = `${k === 'fade_in' ? 'fade-in' : 'fade-out'} ${v.toFixed(2)} s`;
    el.querySelector('.fades')?.remove();
    el.insertAdjacentHTML('afterbegin', fadeSvg(r.width, r.height - 2, fadeOf(c, tr, 'fade_in') * S.pps, fadeOf(c, tr, 'fade_out') * S.pps));
    if (handle) handle.style.left = `${(k === 'fade_in' ? v * S.pps : r.width - v * S.pps) - 4}px`;
  };
  const up = async () => {
    removeEventListener('pointermove', mv); removeEventListener('pointerup', up); tip.remove();
    await setClip(cid, { [k]: +v.toFixed(3) });
  };
  addEventListener('pointermove', mv); addEventListener('pointerup', up);
}

function snapPoints(except) {
  const pts = [S.t, ...markers().map((m) => m.t)];
  for (const tr of tracks()) if (tr.kind === 'picture' || tr.id === 'narration') for (const c of clipsOf(tr)) {
    if (c.id === except) continue;
    const s = clipStart(c, tr); pts.push(s, s + clipLen(c, tr));
  }
  return pts;
}
function showSnap(t) {
  let l = $('#snapline');
  if (t == null) { l?.remove(); return; }
  if (!l) { l = h('div', { class: 'snapline', id: 'snapline' }); $('#canvas').append(l); }
  l.style.left = `${t * S.pps}px`;
}

// ------------------------------------------------------------------------------------------- ops
function restoreValues(before, cur) {
  // the exact old state: every field the old state had, and null (cleared) for the rest
  const v = {};
  for (const k of FIELDS) {
    if (k === 'query') {
      const q = {}; for (const kk of Object.keys(cur.query || {})) q[kk] = ''; Object.assign(q, before.query || {});
      if (Object.keys(q).length) v.query = q;
    } else v[k] = before[k] ?? null;
  }
  return v;
}
async function op(body, pendId, record) {
  try {
    const r = await api('/op', body);
    S.edits = r.clips; S.tedits = r.tracks || {}; S.unsent = r.unsent; S.rev = r.rev;
    if (record) S.history.push(record);
    if (r.planned) S.plan = { ...S.plan, running: true, planning: true };
    return true;
  } catch (e) { if (pendId) delete S.pend[pendId]; toast(e.message, 'error'); return false; }
  finally { render(); renderInspector(); renderHeader(); refreshSound(); syncPicture(S.t, true); }
}
async function setClip(cid, values, pend = null, record = true) {
  const before = JSON.parse(JSON.stringify(S.edits[cid] || {}));
  if (pend && S.d.has_plan) { const p = S.pend[cid] || {}; for (const [k, v] of Object.entries(pend)) p[k] = (p[k] || 0) + v; S.pend[cid] = p; }
  return op({ op: 'set_clip', clip: cid, values }, pend ? cid : null, record && { kind: 'clip', id: cid, before });
}
// several clips in one step (one undo): [{clip, values}]
async function setClips(items, record = true) {
  const before = items.map((i) => ({ id: i.clip, before: JSON.parse(JSON.stringify(S.edits[i.clip] || {})) }));
  return op({ op: 'set_clips', items: items.map(({ clip, values }) => ({ clip, values })) }, null, record && { kind: 'batch', items: before });
}
// a change that reshapes the cut (split, move, remove): the plan rewrites the whole timeline, so look for it soon
function afterStructural(nextSel) {
  S.nextSel = nextSel ? { ids: nextSel, until: Date.now() + 8000 } : null;
  for (const ms of [250, 600, 1200]) setTimeout(poll, ms);
}
async function applyItems(items, nextSel) {
  const ok = items.length === 1 ? await setClip(items[0].clip, items[0].values) : await setClips(items);
  if (ok) afterStructural(nextSel);
  return ok;
}
async function resetClip(cid, record = true) {
  const before = JSON.parse(JSON.stringify(S.edits[cid] || {}));
  if (!Object.keys(before).length) return;
  if (S.d.has_plan && (before.dt || before.trim_in || before.trim_out)) S.pend[cid] = { dt: -(before.dt || 0), head: -(before.trim_in || 0), tail: -(before.trim_out || 0) };
  return op({ op: 'reset_clip', clip: cid }, cid, record && { kind: 'clip', id: cid, before });
}
async function setTrack(tid, values, record = true) {
  const before = { ...(S.tedits[tid] || {}) };
  return op({ op: 'set_track', track: tid, values }, null, record && { kind: 'track', id: tid, before });
}
async function undo() {
  const u = S.history.pop();
  if (!u) return toast('Nada para desfazer');
  if (u.kind === 'track') return setTrack(u.id, { gain_db: u.before.gain_db || 0, mute: !!u.before.mute }, false);
  if (u.kind === 'batch') {
    const ok = await op({ op: 'set_clips', items: u.items.map(({ id: cid, before }) => ({ clip: cid, values: restoreValues(before, S.edits[cid] || {}) })) }, null, false);
    if (ok) afterStructural();
    return ok;
  }
  const cur = S.edits[u.id] || {};
  const structural = ['split', 'after', 'remove'].some((k) => cur[k] !== undefined || u.before[k] !== undefined);
  if (!Object.keys(u.before).length) { const ok = await resetClip(u.id, false); if (structural) afterStructural(); return ok; }
  const pend = { dt: (u.before.dt || 0) - (cur.dt || 0), head: (u.before.trim_in || 0) - (cur.trim_in || 0), tail: (u.before.trim_out || 0) - (cur.trim_out || 0) };
  const ok = await setClip(u.id, restoreValues(u.before, cur), pend, false);
  if (structural) afterStructural();
  return ok;
}

// ------------------------------------------------------------------------------------------- split, remove
const MIN_PART = 2;       // frames each side of a cut
const planBusy = () => !!(S.plan?.planning || S.plan?.pending || Object.keys(S.pend).length);
// where in the clip's own media the timeline time T falls (null: not inside the clip, with MIN_PART frames to spare)
function splitPoint(c, tr, T) {
  const m = MIN_PART / (S.tl.fps || 24), s = clipStart(c, tr), e = s + clipLen(c, tr);
  if (!(T > s + m && T < e - m)) return null;
  if (tr.kind === 'picture') return +((c.src_from || 0) + (T - c.start)).toFixed(4);
  if (c.reverse || c.ramp) return null;
  return +((c.from || 0) + (T - c.at) * (c.rate || 1)).toFixed(4);
}
// S: the selected clip at the playhead; ⇧S: every clip that crosses the playhead, on every track
async function splitHere(all) {
  if (!canSplit()) return;
  if (!S.d.has_plan) return toast('Dividir precisa do planejamento do projeto', 'error');
  if (planBusy()) return toast('Espere o planejamento terminar para dividir de novo');
  const one = !all && S.sel && clipById(S.sel);
  if (!all && !one) return toast('Selecione um clipe para dividir (⇧S divide todas as faixas)');
  const targets = all ? tracks().filter((tr) => tr.kind !== 'markers').flatMap((tr) => clipsOf(tr).filter((c) => !isOff(c)).map((c) => [c, tr])) : [[one, trackOf(one.id)]];
  const items = [];
  for (const [c, tr] of targets) {
    const m = splitPoint(c, tr, tr.kind === 'picture' ? fq(S.t) : S.t);
    if (m != null) items.push({ clip: c.id, values: { split: [...(S.edits[c.id]?.split || []), m] } });
  }
  if (!items.length) return toast(all ? 'Nenhum clipe cruza o cursor' : 'Ponha o cursor dentro do clipe selecionado, longe das pontas');
  const ok = await applyItems(items, !all ? [`${items[0].clip}~2`] : null);
  if (ok) toast(all ? `${items.length} clipe${items.length > 1 ? 's' : ''} dividido${items.length > 1 ? 's' : ''} no cursor` : 'Clipe dividido no cursor: ⌘Z desfaz');
}
// ripple delete: the shot goes and the gap closes (switching off, instead, lets the shot before it run on)
async function removeSelected() {
  const c = S.sel && clipById(S.sel);
  if (!c || trackOf(c.id)?.kind !== 'picture' || !canReorder()) return;
  if (planBusy()) return toast('Espere o planejamento terminar para remover de novo');
  const ok = await applyItems([{ clip: c.id, values: { remove: true } }], null);
  if (ok) toast('Plano removido: o buraco fechou e os seguintes andaram. ⌘Z desfaz');
}

function select(cid) {
  if (S.framing && S.framing !== cid) stopFraming(false);
  S.sel = cid; S.selTrack = null;
  render(); renderInspector();
}
function selectTrack(tid) {
  if (S.framing) stopFraming(false);
  S.sel = null; S.selTrack = tid; render(); renderInspector();
}

function nudge(frames) {
  if (!S.sel) return;
  const d = frames / (S.tl.fps || 24);
  setClip(S.sel, { dt: +(((S.edits[S.sel]?.dt) || 0) + d).toFixed(4) }, { dt: d });
}

// ------------------------------------------------------------------------------------------- inspector
function changeText(v) {
  return [v.dt ? `${sgn(v.dt)} s` : '', v.gain_db ? `${sgn(v.gain_db, 1)} dB` : '', v.mute ? 'mudo' : '', v.disable ? 'desligado' : '',
    v.trim_in ? `início ${sgn(-v.trim_in)} s` : '', v.trim_out ? `fim ${sgn(-v.trim_out)} s` : '',
    v.fade_in != null ? `fade-in ${v.fade_in.toFixed(2)}` : '', v.fade_out != null ? `fade-out ${v.fade_out.toFixed(2)}` : '',
    v.query?.frame ? 'enquadrado' : '', v.query?.hide ? `ocultou ${v.query.hide.split(',').join(', ')}` : '',
    v.src ? `som trocado: ${v.src.split('/').pop()}` : '',
    v.split?.length ? `dividido em ${v.split.length + 1} partes` : '', v.remove ? 'removido' : '',
    v.after ? (v.after === '^' ? 'movido para o começo' : `movido para depois de ${labelOf(v.after)}`) : ''].filter(Boolean).join(' · ');
}
function renderInspector() {
  const el = $('#insp'); if (!el) return;
  if (S.selTrack) return renderTrackInspector(el, trackById(S.selTrack));
  const c = S.sel && clipById(S.sel);
  if (!c) {
    const ed = Object.entries(S.edits), te = Object.entries(S.tedits), n = ed.length + te.length;
    const stale = onShots().filter((x) => x.stale);
    el.innerHTML = `<h3>Suas mudanças</h3>
      <div class="cid">${n ? `${n} mudança${n > 1 ? 's' : ''} · ${S.unsent.length} por enviar` : 'nenhuma ainda: a linha do tempo é o planejado'}</div>
      <div class="changes">${te.map(([k, v]) => `<div data-t="${esc(k)}"><span class="${S.unsent.includes('track:' + k) ? 'edited' : ''}">${esc(trackById(k) ? trackName(trackById(k)) : k)} (faixa inteira)</span>
        <span class="dim mono"> ${[v.gain_db ? `${sgn(v.gain_db, 1)} dB` : '', v.mute ? 'mudo' : ''].filter(Boolean).join(' · ')}</span></div>`).join('')}
        ${ed.map(([k, v]) => `<div data-c="${esc(k)}"><span class="${S.unsent.includes(k) ? 'edited' : ''}">${esc(labelOf(k))}</span>
        <span class="dim mono"> ${esc(changeText(v))}</span></div>`).join('')}</div>
      ${stale.length ? `<div class="stalebox"><b>${stale.length} plano${stale.length > 1 ? 's' : ''} para renderizar de novo</b> depois das suas mudanças: ${stale.map((x) => esc(x.label || x.id)).join(', ')}. ${S.d.has_stage ? 'Até lá, você vê a cena ao vivo no lugar.' : ''} ${S.d.auto_render ? 'Eles renderizam sozinhos quando você parar de editar.' : ''}</div>` : ''}
      <div class="help">Clique num clipe para selecionar. Arraste para mover (ele se encaixa em cortes, frases e marcadores; segure <kbd>⌥</kbd> para não encaixar).
      Arraste as bordas de um som para aparar, e os pontos nos cantos de cima para os fades. Clique no nome de uma faixa para o volume dela.
      Selecione um plano para enquadrar ou desligar camadas dele.
      <kbd>←</kbd><kbd>→</kbd> move um quadro (<kbd>⇧</kbd> dez), <kbd>M</kbd> mudo ou desligar, <kbd>0</kbd> volta ao planejado, <kbd>⌘Z</kbd> desfazer, <kbd>Espaço</kbd> reproduz.
      Mover uma frase leva junto o que depende das palavras dela: o planejamento roda de novo a cada mudança e a linha do tempo se redesenha.
      ${canSplit() ? `<br><b>Dividir:</b> ponha o cursor no clipe e aperte <kbd>S</kbd> (<kbd>⇧</kbd><kbd>S</kbd> divide todas as faixas que o cursor cruza). Cada parte se apara, move, silencia ou divide sozinha.
      ${canReorder() ? '<br><b>Reordenar:</b> arraste um plano pelo meio e solte entre dois outros (ou entre as duas metades de um plano dividido): o buraco fecha e os seguintes andam. <kbd>⌫</kbd> remove o plano fechando o buraco. As bordas continuam aparando.' : ''}` : ''}
      Quando terminar, aperte <b>Enviar</b>. Só isso.</div>`;
    el.querySelectorAll('[data-c]').forEach((d) => { d.onclick = () => { const cc = partOf(d.dataset.c); if (!cc) return; select(cc.id); seek(clipStart(cc, trackOf(cc.id))); }; });
    el.querySelectorAll('[data-t]').forEach((d) => { d.onclick = () => selectTrack(d.dataset.t); });
    return;
  }
  const tr = trackOf(c.id), e = S.edits[c.id] || {}, s = clipStart(c, tr), len = clipLen(c, tr);
  const audio = tr.kind === 'audio', pic = tr.kind === 'picture';
  const splitOk = canSplit() && splitPoint(c, tr, pic ? fq(S.t) : S.t) != null;
  el.innerHTML = `<h3>${esc(c.label || c.id)}</h3><div class="cid">${esc(c.id)} · ${esc(trackName(tr))}</div>
    ${c.stale && !isOff(c) ? `<div class="stalebox">O render está desatualizado: ${esc(c.stale)}. ${S.d.has_stage ? 'Até renderizar de novo, você vê a cena ao vivo aqui.' : ''}</div>` : ''}
    <dl><dt>começa</dt><dd>${fmt(s)}</dd><dt>termina</dt><dd>${fmt(s + len)}</dd><dt>duração</dt><dd>${len.toFixed(2)} s</dd>
      <dt>movido</dt><dd class="${e.dt ? 'edited' : ''}">${e.dt ? `${sgn(e.dt)} s do planejado` : '–'}</dd>
      ${audio ? `<dt>volume</dt><dd class="${e.gain_db ? 'edited' : ''}">${e.gain_db ? `${sgn(e.gain_db, 1)} dB do planejado` : '–'}</dd>
        <dt>aparado</dt><dd class="${e.trim_in || e.trim_out ? 'edited' : ''}">${[e.trim_in ? `início ${sgn(-e.trim_in)} s` : '', e.trim_out ? `fim ${sgn(-e.trim_out)} s` : ''].filter(Boolean).join(', ') || '–'}</dd>
        <dt>fades</dt><dd class="${e.fade_in != null || e.fade_out != null ? 'edited' : ''}">${fadeOf(c, tr, 'fade_in').toFixed(2)} s entrada · ${fadeOf(c, tr, 'fade_out').toFixed(2)} s saída</dd>` : ''}
      ${pic && c.xf ? `<dt>fusão</dt><dd>${c.xf.toFixed(2)} s na entrada</dd>` : ''}
      ${c.scene ? `<dt>cena</dt><dd>${esc(c.scene)}</dd>` : ''}</dl>
    <div class="row"><button class="btn small" data-n="-10" title="10 quadros para trás">−10f</button><button class="btn small" data-n="-1" title="1 quadro para trás">−1f</button>
      <button class="btn small" data-n="1" title="1 quadro para a frente">+1f</button><button class="btn small" data-n="10" title="10 quadros para a frente">+10f</button></div>
    ${audio ? `<div class="row">Volume <input type="range" id="gain" min="-24" max="12" step="0.5" value="${e.gain_db || 0}"><span class="val" id="gainv">${sgn(e.gain_db || 0, 1)} dB</span></div>` : ''}
    <div class="row">
      ${audio ? `<button class="btn small warn ${isMuted(c) ? 'on' : ''}" id="mute">${isMuted(c) ? 'Mudo' : 'Silenciar'}</button>`
              : `<button class="btn small warn ${isOff(c) ? 'on' : ''}" id="off" title="${canReorder() ? 'O plano anterior segue por cima dele' : ''}">${isOff(c) ? 'Desligado' : 'Desligar'}</button>`}
      ${pic && canReorder() ? '<button class="btn small warn" id="rm" title="Tira o plano e fecha o buraco: os seguintes andam para trás (⌫)">Remover</button>' : ''}
      <button class="btn small ghost" id="from" title="Reproduzir a partir daqui">${icon('play')} Daqui</button>
      ${Object.keys(e).length ? '<button class="btn small ghost" id="reset">Voltar ao planejado</button>' : ''}
      ${c.scene && S.d.can_inspect ? `<button class="btn small ghost" id="layers" title="A folha do inspetor de camadas: cada camada sozinha, o que a câmera mostra">${icon('layers')} Folha de camadas</button>` : ''}
    </div>
    ${canSplit() ? `<div class="row"><button class="btn small ${splitOk ? '' : 'dimmed'}" id="split" title="Divide este clipe onde está o cursor (S)">Dividir no cursor <kbd>S</kbd></button>
      <button class="btn small ghost" id="splitall" title="Divide todos os clipes que o cursor cruza, em todas as faixas, para tirar ou mover um trecho mantendo a sincronia (⇧S)">Dividir todas as faixas <kbd>⇧S</kbd></button></div>` : ''}
    ${audio ? '<div class="alt" id="alt"></div>' : ''}
    ${pic && c.stage && !isOff(c) ? shotPanel(c, e) : ''}
    ${pic ? (canReorder() ? '<div class="help">Arraste o plano pelo meio e solte entre outros dois para mudar a ordem (o buraco fecha e os seguintes andam). As bordas aparam o plano.</div>'
      : trims(tr) ? '<div class="help">Arrastar um plano pelo meio move o corte antes dele (o anterior fica mais longo ou mais curto). As bordas aparam o plano.</div>'
      : '<div class="help">Arrastar um plano (ou a borda esquerda dele) move o corte dele; a borda direita move o próximo corte.</div>') : ''}`;
  el.querySelectorAll('[data-n]').forEach((b) => { b.onclick = () => nudge(+b.dataset.n); });
  const g = $('#gain');
  if (g) { g.oninput = () => { $('#gainv').textContent = `${sgn(+g.value, 1)} dB`; }; g.onchange = () => setClip(c.id, { gain_db: +g.value }); }
  $('#mute') && ($('#mute').onclick = () => setClip(c.id, { mute: !isMuted(c) }));
  $('#off') && ($('#off').onclick = () => setClip(c.id, { disable: !isOff(c) }));
  $('#rm') && ($('#rm').onclick = removeSelected);
  $('#split') && ($('#split').onclick = () => splitHere(false));
  $('#splitall') && ($('#splitall').onclick = () => splitHere(true));
  $('#reset') && ($('#reset').onclick = () => resetClip(c.id));
  $('#from').onclick = () => { seek(s); setPlaying(true); };
  $('#layers') && ($('#layers').onclick = () => showLayers(c));
  if (pic && c.stage && !isOff(c)) wireShotPanel(c);
  for (const k of Object.keys(ALT.ouvindo)) if (k !== c.id) delete ALT.ouvindo[k];   // ouvir vale para o clipe aberto
  if (audio) renderAlt(c);
}

// ------------------------------------------------------------------------------------------- alternativas de um som
async function loadAlt() {
  try { ALT.lista = (await api('/alternativas')).alternativas || {}; } catch { return; }
  const esperando = Object.values(ALT.lista).some((a) => a.estado === 'pedido' || a.estado === 'buscando');
  clearTimeout(ALT.timer);
  if (esperando) ALT.timer = setTimeout(loadAlt, 3000);
  const c = S.sel && clipById(S.sel);
  if (c && trackOf(c.id)?.kind === 'audio') renderAlt(c);
}
function renderAlt(c) {
  const el = $('#alt'); if (!el) return;
  const a = ALT.lista[c.id], e = S.edits[c.id] || {}, cands = (a && a.candidatos) || [];
  if (!a || (!cands.length && !['pedido', 'buscando', 'erro'].includes(a.estado))) {
    el.innerHTML = `<button class="btn small" id="altPedir" title="O Claude busca sons parecidos nos bancos de áudio disponíveis e eles aparecem aqui">Encontrar alternativas</button>`;
    $('#altPedir').onclick = () => pedirAlt(c, false);
    return;
  }
  if (a.estado === 'pedido' || a.estado === 'buscando') {
    el.innerHTML = `<div class="alt-espera">${a.estado === 'pedido' ? 'Pedido enviado ao Claude.' : 'O Claude está buscando alternativas.'}
      ${a.mensagem ? `<span class="dim">${esc(a.mensagem)}</span>` : ''} Elas aparecem aqui sozinhas.</div>`;
    return;
  }
  if (a.estado === 'erro' && !cands.length) {
    el.innerHTML = `<div class="alt-espera">A busca não deu certo${a.mensagem ? `: ${esc(a.mensagem)}` : '.'}</div>
      <button class="btn small" id="altPedir">Tentar de novo</button>`;
    $('#altPedir').onclick = () => pedirAlt(c, true);
    return;
  }
  const ouv = ALT.ouvindo[c.id];
  let i = ouv ? cands.findIndex((x) => x.src === ouv.src) : cands.findIndex((x) => x.src === e.src);
  const sel = i >= 0 ? cands[i] : null;
  const escolhido = e.src && sel && sel.src === e.src && !ouv;
  el.innerHTML = `<div class="alt-cab"><b>Alternativas</b> <span class="dim">${cands.length} encontrada${cands.length > 1 ? 's' : ''}</span></div>
    <div class="row"><button class="btn small" id="altAnt" title="Alternativa anterior">◀</button>
      <span class="alt-n mono">${sel ? i + 1 : '–'}/${cands.length}</span>
      <button class="btn small" id="altProx" title="Próxima alternativa">▶</button>
      ${ouv || e.src ? '<button class="btn small ghost" id="altOrig" title="Volta a ouvir o som original">Original</button>' : ''}</div>
    ${sel ? `<div class="alt-item"><div class="alt-tit">${esc(sel.titulo || sel.src.split('/').pop())}</div>
      <div class="dim">${[sel.fonte, sel.licenca].filter(Boolean).map(esc).join(' · ')}</div>
      ${sel.nota ? `<div class="dim">${esc(sel.nota)}</div>` : ''}</div>` : '<div class="dim">Tocando o original. Use ◀ ▶ para ouvir as alternativas no lugar dele.</div>'}
    <div class="row">${sel && !escolhido ? '<button class="btn small" id="altUsar">Usar esta</button>' : ''}
      ${escolhido ? '<span class="edited">Em uso</span>' : ''}
      ${e.src ? '<button class="btn small ghost" id="altVoltar">Voltar ao original</button>' : ''}
      <button class="btn small ghost" id="altMais" title="Pede mais alternativas ao Claude">Buscar mais</button></div>`;
  const ir = (d) => {
    const n = cands.length; if (!n) return;
    const k = ((i < 0 ? (d > 0 ? -1 : 0) : i) + d + n) % n;
    ALT.ouvindo[c.id] = { src: cands[k].src, from: cands[k].from || 0 };
    ouvirDeNovo();
  };
  $('#altAnt').onclick = () => ir(-1);
  $('#altProx').onclick = () => ir(1);
  $('#altOrig') && ($('#altOrig').onclick = () => { ALT.ouvindo[c.id] = { src: c.src, from: c.from || 0 }; ouvirDeNovo(); });
  $('#altUsar') && ($('#altUsar').onclick = async () => {
    delete ALT.ouvindo[c.id];
    await setClip(c.id, { src: sel.src, src_from: sel.from || 0 });
    toast(`Som trocado por ${sel.titulo || sel.src.split('/').pop()}`);
  });
  $('#altVoltar') && ($('#altVoltar').onclick = async () => { delete ALT.ouvindo[c.id]; await setClip(c.id, { src: null, src_from: null }); });
  $('#altMais').onclick = () => pedirAlt(c, true);
}
function ouvirDeNovo() {
  render(); renderInspector();
  if (S.playing) { setPlaying(false).then(() => setPlaying(true)); }
}
async function pedirAlt(c, mais) {
  try { ALT.lista[c.id] = await api('/alternativas', { clip: c.id, mais }); toast('Pedido de alternativas enviado ao Claude'); }
  catch (err) { toast(`Não deu para pedir alternativas: ${err.message}`, 'error'); return; }
  renderAlt(c); clearTimeout(ALT.timer); ALT.timer = setTimeout(loadAlt, 3000);
}

function renderTrackInspector(el, tr) {
  const te = S.tedits[tr.id] || {};
  el.innerHTML = `<h3>${esc(trackName(tr))}</h3><div class="cid">a faixa inteira · ${clipsOf(tr).length} clipe${clipsOf(tr).length === 1 ? '' : 's'}</div>
    <div class="row">Volume <input type="range" id="tgain" min="-24" max="12" step="0.5" value="${te.gain_db || 0}"><span class="val" id="tgainv">${sgn(te.gain_db || 0, 1)} dB</span></div>
    <div class="row"><button class="btn small warn ${te.mute ? 'on' : ''}" id="tmute">${te.mute ? 'Faixa muda' : 'Silenciar faixa'}</button>
      ${Object.keys(te).length ? '<button class="btn small ghost" id="treset">Voltar ao planejado</button>' : ''}</div>
    <div class="help">Soma-se ao volume de cada clipe. A mixagem da sua edição renderiza de novo depois de uma mudança.</div>`;
  const g = $('#tgain');
  g.oninput = () => { $('#tgainv').textContent = `${sgn(+g.value, 1)} dB`; };
  g.onchange = () => setTrack(tr.id, { gain_db: +g.value });
  $('#tmute').onclick = () => setTrack(tr.id, { mute: !te.mute });
  $('#treset') && ($('#treset').onclick = () => setTrack(tr.id, { gain_db: 0, mute: false }));
}

// --- a shot: framing (keyframed scale and position, drawn on the live scene) and its layers
function parseFrame(q) {
  return (q || '').split(';').filter(Boolean).map((k) => { const [t, v = ''] = k.split(':'); const [s = 1, x = 0, y = 0] = v.split(',').map(Number); return { t: +t, s, x, y }; })
    .filter((k) => Number.isFinite(k.t) && k.s > 0).sort((a, b) => a.t - b.t);
}
const frameSpec = (keys) => keys.map((k) => `${+k.t.toFixed(3)}:${+k.s.toFixed(4)},${Math.round(k.x)},${Math.round(k.y)}`).join(';');
const smooth = (u) => u * u * (3 - 2 * u);
function frameAt(keys, t) {
  if (!keys.length) return { s: 1, x: 0, y: 0 };
  if (t <= keys[0].t) return { s: keys[0].s, x: keys[0].x, y: keys[0].y };
  for (let i = 1; i < keys.length; i++) if (t <= keys[i].t) { const a = keys[i - 1], b = keys[i], u = smooth((t - a.t) / (b.t - a.t || 1)); return { s: a.s + (b.s - a.s) * u, x: a.x + (b.x - a.x) * u, y: a.y + (b.y - a.y) * u }; }
  const z = keys[keys.length - 1]; return { s: z.s, x: z.x, y: z.y };
}
const sceneT = (c, t) => (c.scene_from || 0) + (t - c.start) * (c.scene_rate ?? 1);
const savedFrame = (c) => S.edits[c.id]?.query?.frame ?? new URLSearchParams(c.query || '').get('frame');
function shotFrameKeys(c) { return S.frameKeys?.id === c.id ? S.frameKeys.keys : parseFrame(savedFrame(c)); }

function shotPanel(c, e) {
  const keys = shotFrameKeys(c), st = sceneT(c, clamp(S.t, c.start, c.end));
  const cur = frameAt(keys, st), here = keys.find((k) => Math.abs(k.t - st) < 0.05);
  const hidden = new Set((e.query?.hide || '').split(',').filter(Boolean));
  const info = stageFor(c, false)?.info || null;
  return `<div class="shotpanel">
    <div class="sp-h">${icon('frame')} Enquadramento <span class="dim">${keys.length ? `${keys.length} quadro${keys.length > 1 ? 's' : ''}-chave` : 'como está na cena'}</span>
      <span class="grow"></span><button class="btn small ${S.framing === c.id ? 'on' : ''}" id="frm">${S.framing === c.id ? 'Pronto' : 'Enquadrar'}</button></div>
    ${S.framing === c.id ? `<div class="row">Escala <input type="range" id="fscale" min="0.9" max="2.5" step="0.01" value="${cur.s}"><span class="val" id="fscalev">${Math.round(cur.s * 100)}%</span></div>
      <div class="dim small">Arraste a imagem para mover; role sobre ela para mudar a escala. ${here ? 'Você está mudando o quadro-chave na agulha.' : keys.length ? 'Uma mudança cria um quadro-chave na agulha.' : 'Um quadro-chave vale para o plano inteiro; crie mais para movimentar.'}</div>
      <div class="keys">${keys.map((k, i) => `<span class="kf ${k === here ? 'on' : ''}" data-k="${i}" title="Ir para este quadro-chave">${icon('key')} ${k.t.toFixed(2)} s · ${Math.round(k.s * 100)}%${k.x || k.y ? ` · ${Math.round(k.x)},${Math.round(k.y)}` : ''}<b data-del="${i}" title="Apagar este quadro-chave">×</b></span>`).join('')}</div>
      <div class="row"><button class="btn small ghost" id="fkey" title="Criar um quadro-chave na agulha">${icon('key')} Marcar aqui</button>${keys.length ? '<button class="btn small ghost" id="fclear">Limpar enquadramento</button>' : ''}</div>` : ''}
    <div class="sp-h">${icon('layers')} Camadas <span class="dim">${hidden.size ? `${hidden.size} desligada${hidden.size > 1 ? 's' : ''}` : ''}</span></div>
    <div class="lyrs">${info ? info.slice().reverse().map((L) => `<div class="lyr ${hidden.has(L.name) ? 'off' : ''}" title="${esc(L.name)} · profundidade ${L.z}${L.screen ? ' · na tela' : ''}">
        <button class="eye" data-l="${esc(L.name)}" title="${hidden.has(L.name) ? 'Mostrar esta camada' : 'Desligar esta camada'}">${icon(hidden.has(L.name) ? 'eyeOff' : 'eye')}</button>
        ${L.src ? `<img loading="lazy" src="${esc(L.src)}">` : `<span class="noimg">${esc(LAYER_KIND_PT[L.kind] || L.kind)}</span>`}<span class="ln">${esc(L.name)}</span><span class="dim mono">${L.screen ? 'tela' : `z ${L.z}`}</span></div>`).join('')
      : '<div class="dim small">Carregando a cena…</div>'}</div></div>`;
}
function wireShotPanel(c) {
  if (!stageFor(c, false)?.info) stageFor(c, true)?.ready.then(() => { if (S.sel === c.id) renderInspector(); });
  $('#frm').onclick = () => (S.framing === c.id ? stopFraming() : startFraming(c));
  const sl = $('#fscale');
  if (sl) {
    sl.oninput = () => { liveFrame(c, { s: +sl.value }); $('#fscalev').textContent = `${Math.round(+sl.value * 100)}%`; };
    sl.onchange = () => commitFrame(c);
  }
  $('#fkey') && ($('#fkey').onclick = () => { liveFrame(c, {}); commitFrame(c); });
  $('#fclear') && ($('#fclear').onclick = () => { S.frameKeys = { id: c.id, keys: [] }; commitFrame(c); });
  document.querySelectorAll('.kf[data-k]').forEach((k) => {
    k.onclick = (ev) => {
      const keys = shotFrameKeys(c), i = +k.dataset.k;
      if (ev.target.dataset.del != null) { S.frameKeys = { id: c.id, keys: keys.filter((_, j) => j !== i) }; commitFrame(c); return; }
      seek(c.start + (keys[i].t - (c.scene_from || 0)) / (c.scene_rate || 1) + 1e-3);
    };
  });
  document.querySelectorAll('.lyr .eye').forEach((b) => {
    b.onclick = () => {
      const hidden = new Set((S.edits[c.id]?.query?.hide || '').split(',').filter(Boolean)), n = b.dataset.l;
      if (hidden.has(n)) hidden.delete(n); else hidden.add(n);
      setClip(c.id, { query: { hide: [...hidden].join(',') } });
    };
  });
}
function startFraming(c) {
  S.framing = c.id; S.frameKeys = { id: c.id, keys: shotFrameKeys(c) };
  if (S.mode !== 'edit') setMode('edit', true);
  setPlaying(false);
  if (S.t < c.start || S.t >= c.end) seek(c.start + Math.min(0.5, (c.end - c.start) / 2));
  renderInspector(); syncPicture(S.t, true);
}
function stopFraming(redraw = true) { S.framing = null; S.frameKeys = null; ui.frameDrag?.classList.add('hidden'); if (redraw) { renderInspector(); syncPicture(S.t, true); } }
// change the key at the playhead (or add one there): only on screen until commitFrame saves it
function liveFrame(c, change) {
  const keys = shotFrameKeys(c).map((k) => ({ ...k })), t = sceneT(c, clamp(S.t, c.start, c.end));
  let k = keys.find((x) => Math.abs(x.t - t) < 0.05);
  if (!k) { k = { t: +t.toFixed(3), ...frameAt(keys, t) }; keys.push(k); keys.sort((a, b) => a.t - b.t); }
  Object.assign(k, change);
  S.frameKeys = { id: c.id, keys };
  syncPicture(S.t, true);
}
async function commitFrame(c) {
  const spec = frameSpec(shotFrameKeys(c));
  await setClip(c.id, { query: { frame: spec } });
  if (S.framing === c.id) S.frameKeys = { id: c.id, keys: parseFrame(spec) };
  renderInspector();
}

async function showLayers(c) {
  const bg = h('div', { class: 'modal-bg', onclick: (e) => { if (e.target === bg) bg.remove(); } });
  const m = h('div', { class: 'modal' }, `<h3>Camadas · ${esc(c.scene)}</h3><p class="dim">Analisando as camadas da cena…</p>`);
  bg.append(m); document.body.append(bg);
  try {
    const r = await api('/layers', { scene: c.scene, query: c.query || '' });
    m.innerHTML = `<h3>Camadas · ${esc(c.scene)}</h3><img src="${fileUrl(r.sheet)}&v=${Date.now()}"><pre>${esc(r.digest.split('\n## Look at')[1] ? '## Look at' + r.digest.split('\n## Look at')[1] : r.digest)}</pre>`;
  } catch (e) { m.innerHTML = `<h3>Camadas · ${esc(c.scene)}</h3><p>${esc(e.message)}</p>`; }
}

// ------------------------------------------------------------------------------------------- header: plan, send
function mixFresh() { const m = S.plan?.mix; return !!(m?.ok && m.file && m.tl_rev === S.tlRev && !S.plan.planning && !S.plan.pending); }
function renderHeader() {
  const pill = $('#planpill'), p = S.plan || {}, m = p.mix || {};
  pill.title = '';
  if (!S.d.has_plan) { pill.className = 'pill'; pill.lastChild.textContent = 'sem planejamento'; pill.title = 'As edições estão salvas; o projeto aplica quando o planejamento dele rodar.'; }
  else if (p.planning || p.pending) { pill.className = 'pill run'; pill.lastChild.textContent = 'planejando…'; }
  else if (p.ok === false) { pill.className = 'pill bad'; pill.lastChild.textContent = 'erro no planejamento'; pill.title = p.error || ''; }
  else if (m.running) { pill.className = 'pill run'; pill.lastChild.textContent = 'mixando sua edição…'; pill.title = 'A mixagem do próprio projeto para a sua edição está renderizando. Até ficar pronta, você ouve uma mixagem rápida feita aqui.'; }
  else if (m.ok === false) { pill.className = 'pill bad'; pill.lastChild.textContent = 'erro na mixagem'; pill.title = m.error || ''; }
  else if (S.d.has_mix && mixFresh()) { pill.className = 'pill ok'; pill.lastChild.textContent = 'mixagem exata pronta'; pill.title = `A mixagem do próprio projeto para a sua edição (${m.secs ?? '?'} s para renderizar).`; }
  else if (p.at) { pill.className = 'pill ok'; pill.lastChild.textContent = `replanejado em ${p.secs ?? ''}s`; pill.title = `O planejamento do projeto rodou de novo depois da sua última mudança (${p.secs}s).`; }
  else { pill.className = 'pill'; pill.lastChild.textContent = 'planejamento pronto'; }
  const rp = $('#renderpill'), r = p.render || {};
  if (rp) {
    const stale = onShots().filter((c) => c.stale).length, inS = Math.max(0, Math.round((r.due || 0) - Date.now() / 1000));
    let txt = '', cls = 'pill';
    if (r.running) { txt = `renderizando ${(r.shots || []).join(', ')}…`; cls = 'pill run'; rp.title = r.log || ''; }
    else if (r.ok === false) { txt = 'erro no render'; cls = 'pill bad'; rp.title = r.error || ''; }
    else if (stale && r.waiting) { txt = `${stale} plano${stale > 1 ? 's renderizam' : ' renderiza'} em ${inS}s`; rp.title = 'Planos desatualizados renderizam sozinhos quando você parar de editar.'; }
    else if (stale && S.d.auto_render) { txt = `${stale} plano${stale > 1 ? 's' : ''} para renderizar`; }
    rp.className = cls + (txt ? '' : ' hidden'); rp.lastChild.textContent = txt;
  }
  const b = $('#send'), n = S.unsent.length, sentAny = S.d.edits.rounds.some((r) => r.sent);
  b.className = `btn ${n ? 'primary' : 'approve'}`;
  b.disabled = !n && sentAny && S.lastSentNothing;
  b.innerHTML = n ? `${icon('send')} Enviar para ${esc(S.d.agent || 'Claude')} <span class="n">${n}</span>` : `${icon('check')} Está bom`;
  b.title = n ? (n > 1 ? `Enviar suas ${n} mudanças` : 'Enviar sua mudança') : 'Sem mudanças: avisa o agente que o tempo do corte está certo assim';
  $('#undo').disabled = !S.history.length;
  const snd = $('#snd');
  if (snd) snd.textContent = S.mode === 'rendered' ? 'som como renderizado' : (S.d.has_mix && mixFresh() ? 'mixagem exata da sua edição' : 'mixagem rápida (a exata está a caminho)');
}

let pop = null;
function closePop() { pop?.remove(); pop = null; }
function openSend() {
  if (pop) return closePop();
  const n = S.unsent.length;
  pop = h('div', { class: 'popover' }, `<div class="pt">${n ? `Enviar ${n} mudança${n > 1 ? 's' : ''} para ${esc(S.d.agent || 'Claude')}` : 'Está bom'}</div>
    <div class="ps">${n ? (n > 1 ? 'Elas já estão salvas e o planejamento já as aplicou.' : 'Ela já está salva e o planejamento já a aplicou.') + ' Enviar avisa o agente para olhar.' : 'Sem mudanças: o tempo do corte fica como está.'}</div>
    <textarea placeholder="Mensagem opcional…"></textarea>
    <div class="pf"><span class="grow"></span><button class="btn ghost small" data-x>Cancelar</button><button class="btn primary small" data-s>${icon(n ? 'send' : 'check')} ${n ? 'Enviar' : 'Aprovar'}</button></div>`);
  document.querySelector('header').append(pop);
  const ta = $('textarea', pop); ta.focus();
  $('[data-x]', pop).onclick = closePop;
  const go = async () => {
    try {
      const r = await api('/op', { op: 'send', message: ta.value });
      const d = await api(''); S.d = d; S.unsent = d.edits.unsent; S.lastSentNothing = !n;
      closePop(); showSent(r.result.round, !n); renderHeader(); renderInspector();
    } catch (e) { toast(e.message, 'error'); }
  };
  $('[data-s]', pop).onclick = go;
  ta.onkeydown = (e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) go(); if (e.key === 'Escape') closePop(); };
}
function showSent(n, approved) {
  const line = `Editor: ${approved ? 'aprovei o tempo do corte de' : 'enviei minhas edições de'} “${S.d.title}” (rodada ${n}). Leia com: editor edit inbox "${S.d.timeline_path}"`;
  pop = h('div', { class: 'popover' }, `<div class="pt" style="color:var(--ok)">${icon('check')} ${approved ? 'Aprovado' : 'Enviado'} · rodada ${n}</div>
    <div class="ps">Salvo junto com a linha do tempo. Cole isto no seu chat com ${esc(S.d.agent || 'Claude')}:</div>
    <div class="paste">${esc(line)}</div>
    <div class="pf"><span class="grow"></span><button class="btn ghost small" data-x>Fechar</button><button class="btn small" data-c>${icon('copy')} Copiar</button></div>`);
  document.querySelector('header').append(pop);
  $('[data-x]', pop).onclick = closePop;
  const btn = $('[data-c]', pop), lineEl = $('.paste', pop);
  const copy = async (manual) => {
    let ok = false;
    try { await navigator.clipboard.writeText(line); ok = true; } catch { getSelection().selectAllChildren(lineEl); try { ok = document.execCommand('copy'); } catch { ok = false; } }
    if (ok) btn.innerHTML = `${icon('check')} Copiado`; else if (manual) { getSelection().selectAllChildren(lineEl); btn.textContent = 'Aperte ⌘C'; }
  };
  btn.onclick = () => copy(true); copy(false);
}

// ------------------------------------------------------------------------------------------- the picture
// Last render: the proxy video. Your edit: each shot's render at its place in the cut, dissolving into the next, or
// the project's live frame page (the stage) where a render is out of date, and while framing.
const PIC = { vids: new Map(), stages: new Map(), proxy: null };
function buildViewer() {
  const screen = $('#screen');
  if (S.tl.proxy?.video) {
    PIC.proxy = h('video', { preload: 'auto', playsinline: '', class: 'layer' });
    PIC.proxy.src = fileUrl(S.tl.proxy.video);
    PIC.proxy.addEventListener('ended', () => { if (S.mode === 'rendered') setPlaying(false); });
    screen.append(PIC.proxy);
  }
  ui.black = h('div', { class: 'layer black' }); screen.append(ui.black);
  ui.badge = h('div', { class: 'vbadge hidden' }); screen.append(ui.badge);
  ui.frameDrag = h('div', { class: 'framedrag hidden', title: 'Arraste para mover a imagem; role para mudar a escala' }, '<i class="cx"></i><i class="cy"></i>');
  screen.append(ui.frameDrag);
  ui.loading = h('div', { class: 'loading hidden' }); $('#viewer').append(ui.loading);
  if (!S.tl.proxy?.video && !pictures().some((c) => c.src || c.stage)) $('#viewer').append(h('div', { class: 'dim novideo' }, 'Sem imagens na linha do tempo: ouça pela mixagem.'));
  wireFrameDrag();
  const fitScreen = () => {
    const v = $('#viewer'), [fw, fh] = S.d.frame || [1920, 1080], W = v.clientWidth, H = v.clientHeight;
    const k = Math.max(0.05, Math.min(W / fw, H / fh));
    screen.style.width = `${Math.floor(fw * k)}px`; screen.style.height = `${Math.floor(fh * k)}px`;
    screen.style.setProperty('--k', k); ui.k = k;
  };
  new ResizeObserver(fitScreen).observe($('#viewer')); fitScreen();
}
function vidFor(c) {
  const key = `${c.id}|${c.src}?${c.src_rev || 0}`;    // a new render of the shot: a new element and URL (one per part: they seek apart)
  let v = PIC.vids.get(key);
  if (!v) {
    for (const [k, old] of PIC.vids) if (k.startsWith(`${c.id}|`)) { old.remove(); PIC.vids.delete(k); }
    v = h('video', { preload: 'auto', playsinline: '', class: 'layer shot' }); v.muted = true; v.src = `${fileUrl(c.src)}&v=${c.src_rev || 0}`;
    $('#screen').insertBefore(v, ui.black); PIC.vids.set(key, v);
  }
  return v;
}
// the live stage for a shot: one iframe per scene and query (the framing is applied on the fly), a few kept warm
function stageKey(c) { const u = new URL(c.stage, location.href); u.searchParams.delete('frame'); return u.pathname + u.search; }
function stageFor(c, create = true) {
  if (!c?.stage) return null;
  const key = stageKey(c);
  let st = PIC.stages.get(key);
  if (!st && create) {
    const wrap = h('div', { class: 'layer stagewrap' }), [fw, fh] = S.d.frame || [1920, 1080];
    const fr = h('iframe', { src: key, width: fw, height: fh, tabindex: '-1', title: 'cena ao vivo' });
    wrap.append(fr); $('#screen').insertBefore(wrap, ui.black);
    st = { key, wrap, fr, win: null, info: null, busy: false, last: null, used: Date.now(), spec: null };
    st.ready = new Promise((res) => {
      fr.addEventListener('load', () => {
        const w = fr.contentWindow, t0 = Date.now();
        const wait = () => { if (w.__ready) { st.win = w; st.info = w.layerInfo || null; res(st); syncPicture(S.t, true); } else if (Date.now() - t0 < 60000) setTimeout(wait, 80); };
        wait();
      });
    });
    PIC.stages.set(key, st);
    if (PIC.stages.size > 4) {                      // keep the four most recently used
      const old = [...PIC.stages.values()].sort((a, b) => a.used - b.used)[0];
      old.wrap.remove(); PIC.stages.delete(old.key);
    }
  }
  if (st) st.used = Date.now();
  return st;
}
function layersAt(t) {
  const on = onShots();
  let k = -1; for (let i = 0; i < on.length; i++) if (on[i].start <= t + 1e-6) k = i;
  if (k < 0) return [];
  const c = on[k];
  if (k > 0 && c.xf > 0 && t < c.start + c.xf) return [{ c: on[k - 1], a: 1 }, { c, a: (t - c.start) / c.xf }];
  return [{ c, a: 1 }];
}
function sourceOf(c) {
  if (S.framing === c.id && c.stage) return 'stage';
  if (c.stale && c.stage && S.d.has_stage) return 'stage';
  if (c.src) return 'video';
  if (c.stage) return 'stage';
  return PIC.proxy ? 'proxy' : 'none';
}
function syncPicture(t, force = false) {
  if (!ui.black) return;
  const show = new Set();
  let badge = '';
  if (S.mode === 'rendered') {
    if (PIC.proxy) { show.add(PIC.proxy); PIC.proxy.style.opacity = 1; PIC.proxy.style.zIndex = 1; }
    badge = S.tl.proxy?.label ? `Último render · ${S.tl.proxy.label}` : 'Último render';
  } else {
    const L = layersAt(t);
    L.forEach(({ c, a }, i) => {
      const src = sourceOf(c), local = (c.src_from || 0) + (t - c.start), top = i === L.length - 1;
      if (src === 'video') {
        const v = vidFor(c); show.add(v); v.style.opacity = a; v.style.zIndex = i + 1;
        const tgt = Math.min(local, (v.duration || 1e9) - 0.02);
        if (S.playing) { if (v.paused) { v.currentTime = tgt; v.play().catch(() => {}); } else if (Math.abs(v.currentTime - tgt) > 0.15) v.currentTime = tgt; }
        else { if (!v.paused) v.pause(); if (force || Math.abs(v.currentTime - tgt) > 0.02) v.currentTime = tgt; }
        if (top && c.stale) badge = `Render antigo · ${c.stale}`;
        if (top && local > (v.duration || 1e9) + 0.05) badge = 'Além do fim do render deste plano';
      } else if (src === 'stage') {
        const st = stageFor(c); show.add(st.wrap); st.wrap.style.opacity = a; st.wrap.style.zIndex = i + 1;
        const spec = S.framing === c.id && S.frameKeys ? frameSpec(S.frameKeys.keys) : (new URLSearchParams(c.query || '').get('frame') || '');
        if (st.win && st.spec !== spec) { st.win.setOverrides?.(spec ? 'frame=' + spec : ''); st.spec = spec; st.last = null; }
        const tt = sceneT(c, t);
        if (st.win && !st.busy && (st.last == null || Math.abs(st.last - tt) > 1e-4)) { st.busy = true; st.last = tt; Promise.resolve(st.win.renderAt(tt)).finally(() => { st.busy = false; }); }
        if (top) badge = st.win ? `Cena ao vivo${S.framing === c.id ? ' · enquadrando' : c.stale ? ' · ainda sem render' : ''}` : 'Carregando a cena ao vivo…';
      } else if (src === 'proxy') {
        show.add(PIC.proxy); PIC.proxy.style.opacity = a; PIC.proxy.style.zIndex = i + 1;
        if (!S.playing && (force || Math.abs(PIC.proxy.currentTime - t) > 0.02)) PIC.proxy.currentTime = t;
        if (S.playing && PIC.proxy.paused) { PIC.proxy.currentTime = t; PIC.proxy.play().catch(() => {}); }
      }
    });
    // warm up the next shot a moment before its cut
    const nx = onShots().find((c) => c.start > t && c.start - t < 1.5);
    if (nx && sourceOf(nx) === 'video') { const v = vidFor(nx); if (!show.has(v) && Math.abs(v.currentTime - (nx.src_from || 0)) > 0.05) v.currentTime = nx.src_from || 0; }
    else if (nx && sourceOf(nx) === 'stage') stageFor(nx);
    const fi = S.tl.fade_in || 0, fo = S.tl.fade_out || 0, len = S.tl.length;
    ui.black.style.opacity = Math.max(fi && t < fi ? 1 - t / fi : 0, fo && t > len - fo ? (t - (len - fo)) / fo : 0);
  }
  for (const v of [PIC.proxy, ...PIC.vids.values()]) if (v && !show.has(v)) { v.style.opacity = 0; if (!v.paused) v.pause(); }
  for (const st of PIC.stages.values()) if (!show.has(st.wrap)) st.wrap.style.opacity = 0;
  if (S.mode === 'rendered') ui.black.style.opacity = 0;
  ui.badge.textContent = badge; ui.badge.classList.toggle('hidden', !badge); ui.badge.classList.toggle('warn', /Render antigo|Além do fim/.test(badge));
  ui.frameDrag.classList.toggle('hidden', !(S.framing && S.mode === 'edit' && layersAt(t).some(({ c }) => c.id === S.framing)));
}
function wireFrameDrag() {
  const fd = ui.frameDrag;
  fd.addEventListener('pointerdown', (e) => {
    const c = clipById(S.framing); if (!c) return;
    const f0 = frameAt(shotFrameKeys(c), sceneT(c, S.t)), k = ui.k || 1, x0 = e.clientX, y0 = e.clientY;
    fd.setPointerCapture(e.pointerId);
    const mv = (ev) => liveFrame(c, { x: f0.x + (ev.clientX - x0) / k, y: f0.y + (ev.clientY - y0) / k });
    const up = () => { fd.removeEventListener('pointermove', mv); fd.removeEventListener('pointerup', up); commitFrame(c); };
    fd.addEventListener('pointermove', mv); fd.addEventListener('pointerup', up);
  });
  fd.addEventListener('wheel', (e) => {
    const c = clipById(S.framing); if (!c) return;
    e.preventDefault();
    const f = frameAt(shotFrameKeys(c), sceneT(c, S.t)), s = clamp(f.s * Math.exp(-e.deltaY * 0.002), 0.9, 2.5);
    liveFrame(c, { s });
    clearTimeout(ui.wheelCommit); ui.wheelCommit = setTimeout(() => commitFrame(c), 450);
    const sl = $('#fscale'); if (sl) { sl.value = s; $('#fscalev').textContent = `${Math.round(s * 100)}%`; }
  }, { passive: false });
}

// ------------------------------------------------------------------------------------------- playback
// the clock: the proxy video (Last render), the rendered mix of the edit (exact), or Web Audio (the quick mix)
function refreshSplitBtn() {
  const b = $('#split'), c = S.sel && clipById(S.sel), tr = c && trackOf(c.id);
  if (b && c) b.classList.toggle('dimmed', splitPoint(c, tr, tr.kind === 'picture' ? fq(S.t) : S.t) == null);
}
function seek(t) {
  S.t = Math.max(0, Math.min(t, S.tl.length || t));
  refreshSplitBtn();
  if (S.mode === 'rendered' && PIC.proxy) { try { PIC.proxy.currentTime = Math.min(S.t, (PIC.proxy.duration || S.t) - 0.01); } catch {} }
  if (S.playing && S.mode === 'edit') restartSound();
  syncPicture(S.t, true);
  drawPlayhead();
  if (S.framing) renderInspector();
}
function setMode(m, quiet) {
  const was = S.playing;
  if (was) setPlaying(false);
  S.mode = m;
  document.querySelectorAll('#mode button').forEach((b) => b.classList.toggle('on', b.dataset.m === m));
  if (m === 'rendered' && S.framing) stopFraming();
  if (PIC.proxy) { PIC.proxy.muted = m !== 'rendered'; if (m === 'rendered') { try { PIC.proxy.currentTime = S.t; } catch {} } }
  syncPicture(S.t, true); renderHeader();
  if (!quiet) toast(m === 'edit' ? 'Sua edição: os planos nos novos lugares e a mixagem da sua edição' : 'O último render, exatamente como saiu');
  if (was) setPlaying(true);
}
async function setPlaying(on) {
  if (on === S.playing) return;
  S.playing = on;
  $('#play').innerHTML = icon(on ? 'pause' : 'play');
  if (on) {
    if (S.framing) stopFraming();
    if (S.mode === 'rendered' && PIC.proxy) { S.clock = 'proxy'; PIC.proxy.currentTime = S.t; PIC.proxy.play().catch(() => {}); }
    else if (!(await startSound(S.t))) { S.playing = false; $('#play').innerHTML = icon('play'); return; }
  } else { PIC.proxy?.pause(); stopSound(); for (const v of PIC.vids.values()) v.pause(); S.clock = null; refreshSplitBtn(); }
  syncPicture(S.t, true);
}
function now() {
  if (S.clock === 'proxy') return PIC.proxy.currentTime;
  if (S.clock === 'mix') return A.mixEl.currentTime;
  if (S.clock === 'ctx' && A.ctx && A.T0 != null) return A.P + (A.ctx.currentTime - A.T0);
  return S.t;
}
function tick() {
  if (S.playing) {
    S.t = now();
    if (S.t >= S.tl.length - 0.01) { S.t = S.tl.length; setPlaying(false); }
    syncPicture(S.t);
    drawPlayhead();
    const lanes = $('#lanes'), x = S.t * S.pps;
    if (x > lanes.scrollLeft + lanes.clientWidth - 40 || x < lanes.scrollLeft) lanes.scrollLeft = x - 60;
  }
  requestAnimationFrame(tick);
}

const A = { ctx: null, bufs: new Map(), nodes: [], T0: null, P: 0, mixEl: null, mixFile: null };
async function startSound(P) {
  stopSound();
  if (S.d.has_mix && mixFresh() && !Object.keys(ALT.ouvindo).length) {   // the project's own mix of this very edit
    const f = S.plan.mix.file;
    if (A.mixFile !== f) { A.mixEl = A.mixEl || new Audio(); A.mixEl.preload = 'auto'; A.mixEl.src = fileUrl(f); A.mixFile = f; }
    A.mixEl.currentTime = P;
    try { await A.mixEl.play(); S.clock = 'mix'; renderHeader(); return true; } catch { /* fall back to the quick mix */ }
  }
  const ok = await startAudio(P);
  if (ok) S.clock = 'ctx';
  renderHeader();
  return ok;
}
function stopSound() { stopAudio(); A.mixEl?.pause(); }
function restartSound() { if (!S.playing || S.mode !== 'edit') return; startSound(S.t); }
// after an edit (the quick mix follows it at once), or when the exact mix lands (switch to it)
function refreshSound() {
  if (!S.playing || S.mode !== 'edit') return renderHeader();
  restartSound();
}

// --- the quick mix: every clip scheduled in Web Audio, with its volume curve (gain, fades, automation, ducking),
// its filters and filter sweep, its speed ramp. Approximate: the ducking follows the sentences, not the voice itself.
async function ensureBuffers() {
  A.ctx = A.ctx || new AudioContext();
  const srcs = [...new Set(tracks().filter((t) => t.kind === 'audio').flatMap((t) => clipsOf(t).map((c) => swap(c).src)).filter(Boolean))];
  const need = srcs.filter((s) => !A.bufs.has(s));
  let done = 0;
  if (need.length) { ui.loading.classList.remove('hidden'); ui.loading.textContent = `Carregando som… 0/${need.length}`; }
  await Promise.all(need.map(async (s) => {
    try { const ab = await (await fetch(fileUrl(s))).arrayBuffer(); A.bufs.set(s, await A.ctx.decodeAudioData(ab)); }
    catch { A.bufs.set(s, null); }
    ui.loading.textContent = `Carregando som… ${++done}/${need.length}`;
  }));
  ui.loading.classList.add('hidden');
}
function reversed(buf) {
  if (buf.__rev) return buf.__rev;
  const r = A.ctx.createBuffer(buf.numberOfChannels, buf.length, buf.sampleRate);
  for (let ch = 0; ch < buf.numberOfChannels; ch++) { const a = buf.getChannelData(ch), b = r.getChannelData(ch); for (let i = 0, n = a.length; i < n; i++) b[i] = a[n - 1 - i]; }
  return (buf.__rev = r);
}
function interp(pts, t) {
  if (!pts?.length) return 0;
  if (t <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) if (t <= pts[i][0]) { const [a, va] = pts[i - 1], [b, vb] = pts[i]; return va + (vb - va) * (b > a ? (t - a) / (b - a) : 0); }
  return pts[pts.length - 1][1];
}
async function startAudio(P) {
  try { await ensureBuffers(); } catch (e) { toast(`Sem som de prévia: ${e.message}`, 'error'); return false; }
  await A.ctx.resume();
  stopAudio();
  const T0 = A.ctx.currentTime + 0.08; A.T0 = T0; A.P = P;
  const duck = S.tl.duck || { db: 9, attack: 0.12, release: 0.5 }, look = duck.lookahead || 0, hold = duck.hold || 0;
  const nt = tracks().find((t) => t.id === 'narration');
  const narr = (nt && !trackMuted(nt) ? clipsOf(nt) : []).filter((c) => !isMuted(c))
    .map((c) => { const s = clipStart(c, nt); return [s - look, s + clipLen(c, nt) - look + hold]; });
  const act = (t) => { let a = 0; for (const [s, e] of narr) { if (t >= s - duck.attack && t <= e + duck.release) a = Math.max(a, t < s ? 1 - (s - t) / duck.attack : t > e ? 1 - (t - e) / duck.release : 1); } return a; };
  for (const tr of tracks()) {
    if (tr.kind !== 'audio' || trackMuted(tr)) continue;
    for (const c0 of clipsOf(tr)) {
      const c = swap(c0);
      const buf = A.bufs.get(c.src);
      if (!buf || isMuted(c)) continue;
      const rate = c.rate || 1, s = clipStart(c, tr), len = clipLen(c, tr), e = s + len, o = ov(c.id);
      if (e <= P + 0.01) continue;
      const begin = Math.max(P, s), skip = begin - s;
      const node = A.ctx.createBufferSource();
      node.buffer = c.reverse ? reversed(buf) : buf; node.playbackRate.value = rate;
      let from = c.from || 0, to = c.to ?? buf.duration;
      if (!c.reverse) from += o.head * rate; else to -= o.head * rate;
      // the source position where playback begins (a speed ramp is integrated over the part skipped)
      let consumed = skip * rate;
      if (c.ramp) { consumed = 0; for (let u = s; u < begin; u += 0.02) consumed += 0.02 * rate * interp(c.ramp, u); }
      const off = c.reverse ? (buf.duration - to) + consumed : from + consumed;
      const g = A.ctx.createGain();
      const fi = fadeOf(c, tr, 'fade_in'), fo = fadeOf(c, tr, 'fade_out'), d = c.duck ?? tr.duck ?? 0;
      const base = (tr.gain_db || 0) + (c.gain_db || 0) + (S.d.has_plan ? 0 : (S.edits[c.id]?.gain_db || 0));
      const n = Math.max(2, Math.ceil((e - begin) * 40) + 1), curve = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        const t = begin + (i / (n - 1)) * (e - begin);
        let lin = dbToLin(base + interp(c.env, t) - (d ? duck.db * d * act(t) : 0));
        if (t - s < fi) lin *= Math.sin((Math.PI / 2) * Math.max(0, (t - s) / fi)) ** 2;
        if (e - t < fo) lin *= Math.sin((Math.PI / 2) * Math.max(0, (e - t) / fo)) ** 2;
        curve[i] = lin;
      }
      const at = T0 + (begin - P), span = Math.max(0.01, e - begin);
      g.gain.setValueAtTime(curve[0], at);
      try { g.gain.setValueCurveAtTime(curve, at, span); } catch {}
      if (c.ramp) {
        const rc = new Float32Array(Math.max(2, Math.ceil(span * 20) + 1));
        for (let i = 0; i < rc.length; i++) rc[i] = rate * interp(c.ramp, begin + (i / (rc.length - 1)) * span);
        try { node.playbackRate.setValueCurveAtTime(rc, at, span); } catch {}
      }
      let last = g;
      for (const [k, f] of [['highpass', c.highpass], ['lowpass', c.lowpass]]) if (f) { const bq = A.ctx.createBiquadFilter(); bq.type = k; bq.frequency.value = f; last.connect(bq); last = bq; }
      if (c.lowpass_env) {
        const bq = A.ctx.createBiquadFilter(); bq.type = 'lowpass';
        const fc = new Float32Array(Math.max(2, Math.ceil(span * 20) + 1));
        for (let i = 0; i < fc.length; i++) fc[i] = Math.min(20000, interp(c.lowpass_env, begin + (i / (fc.length - 1)) * span));
        bq.frequency.setValueAtTime(fc[0], at);
        try { bq.frequency.setValueCurveAtTime(fc, at, span); } catch {}
        last.connect(bq); last = bq;
      }
      if (c.pan) { const pn = A.ctx.createStereoPanner(); pn.pan.value = c.pan; last.connect(pn); last = pn; }
      node.connect(g); last.connect(A.ctx.destination);
      if (c.ramp) { node.start(at, Math.max(0, off)); node.stop(at + span); }
      else node.start(at, Math.max(0, off), Math.max(0.01, span * rate));
      A.nodes.push(node);
    }
  }
  return true;
}
function stopAudio() { for (const n of A.nodes) { try { n.stop(); } catch {} } A.nodes = []; A.T0 = null; }

// ------------------------------------------------------------------------------------------- keyboard, polling
function onKey(e) {
  if (e.target.closest('textarea, input')) return;
  const meta = e.metaKey || e.ctrlKey, fps = S.tl.fps || 24;
  if (meta && e.key.toLowerCase() === 'z') { e.preventDefault(); undo(); return; }
  if (meta) return;
  switch (e.key) {
    case ' ': e.preventDefault(); setPlaying(!S.playing); break;
    case 'ArrowLeft': case 'ArrowRight': {
      e.preventDefault(); const k = (e.key === 'ArrowLeft' ? -1 : 1) * (e.shiftKey ? 10 : 1);
      if (S.sel && !S.framing) nudge(k); else seek(S.t + k / fps); break;
    }
    case 'j': case 'J': seek(S.t - 1); break;
    case 'l': case 'L': seek(S.t + 1); break;
    case 'Home': seek(0); break;
    case 'End': seek(S.tl.length); break;
    case 'm': case 'M': case 'd': case 'D': {
      const c = S.sel && clipById(S.sel); if (!c) break;
      if (trackOf(c.id).kind === 'picture') setClip(c.id, { disable: !isOff(c) }); else setClip(c.id, { mute: !isMuted(c) });
      break;
    }
    case 's': case 'S': if (canSplit()) { e.preventDefault(); splitHere(e.shiftKey); } break;
    case 'Backspace': case 'Delete': {
      const c = S.sel && clipById(S.sel);
      if (c && canReorder() && trackOf(c.id)?.kind === 'picture') { e.preventDefault(); removeSelected(); break; }   // on a shot, ⌫ removes
      if (S.sel) { e.preventDefault(); resetClip(S.sel); }
      break;
    }
    case '0': if (S.sel) { e.preventDefault(); resetClip(S.sel); } break;
    case 'Escape': if (pop) closePop(); else if (S.framing) stopFraming(); else if (S.selTrack) { S.selTrack = null; render(); renderInspector(); } else select(null); break;
    case '+': case '=': zoomTo(S.pps * 1.4); break;
    case '-': zoomTo(S.pps / 1.4); break;
  }
}

async function poll() {
  if (document.visibilityState !== 'visible') return;
  let r;
  try { r = await api('/rev'); S.misses = 0; $('#offline')?.remove(); }
  catch { if (++S.misses >= 2 && !$('#offline')) document.body.append(h('div', { class: 'offline', id: 'offline' }, 'O Editor parou, então as mudanças não podem ser salvas. Está tudo seguro no disco: peça ao Claude para reabrir o Editor.')); return; }
  const wasFresh = mixFresh(), wasRendering = JSON.stringify(S.plan?.render?.shots || null) + !!S.plan?.render?.running;
  S.plan = r.plan || {};
  if (wasRendering !== JSON.stringify(S.plan?.render?.shots || null) + !!S.plan?.render?.running) render();
  if (r.tl_rev !== S.tlRev || r.rev !== S.rev) {
    const sel = S.sel;
    await load(); S.sel = sel && clipById(sel) ? sel : null;
    if (!S.sel && S.nextSel && Date.now() < S.nextSel.until) { S.sel = S.nextSel.ids.find((x) => clipById(x)) || null; if (S.sel) S.nextSel = null; }
    if (S.framing && !clipById(S.framing)) stopFraming(false);
    render(); renderInspector(); syncPicture(S.t, true);
    refreshSound();
  } else S.unsent = r.unsent;
  if (!wasFresh && mixFresh() && S.playing && S.clock === 'ctx') restartSound();     // the exact mix has landed
  renderHeader();
}

main();
