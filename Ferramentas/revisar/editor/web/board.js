// Editor · casting board. Vanilla ES module, no build step.
// Click a picture -> reaction bar (love / like / dislike / veto, + note). Keys: 1-4, 0 clear, Space enlarge,
// ←/→ move, N note. Every reaction is saved at once; "Send" hands the round to the agent.
import { icon, SVG, MARK } from './icons.js';

const RATINGS = ['love', 'like', 'dislike', 'veto'];
const LABEL = { love: 'Love', like: 'Like', dislike: 'Dislike', veto: 'Veto' };
const PAST = { love: 'Loved', like: 'Liked', dislike: 'Disliked', veto: 'Vetoed', untouched: 'Untouched' };
const GAP = 22, MIN_COL = 230;

const app = document.getElementById('app');
const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const local = {
  get(k, d) { try { const v = localStorage.getItem('sp.' + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('sp.' + k, JSON.stringify(v)); } catch { /* private mode */ } },
};

const S = {
  board: null, items: [], byId: new Map(), cards: new Map(),
  ratings: {}, rounds: [], unsent: 0, waiting: false, rev: 0, specRev: null, pending: 0,
  filter: 'all', cols: local.get('cols', null), cur: null, open: null, lb: null,
};

// ------------------------------------------------------------------ api
async function api(path, body) {
  const res = await fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
  const data = await res.json().catch(() => ({}));
  if (!res.ok) { const e = new Error(data.error || res.statusText); e.data = data; e.status = res.status; throw e; }
  return data;
}
const op = (body) => api(`/api/board/${S.board.id}/op`, body);

// ------------------------------------------------------------------ routing
function route() {
  const m = location.hash.match(/^#\/b\/([0-9a-f]{12})/);
  closeLightbox(); closeModal();
  if (m) loadBoard(m[1]); else loadHome();
}
window.addEventListener('hashchange', route);

// ------------------------------------------------------------------ home
async function loadHome() {
  clearInterval(pollTimer);
  S.board = null;
  document.title = 'Editor';
  let d = { items: [] };
  try { d = await api('/api/list'); } catch { /* server gone */ }
  const rows = d.items.filter((x) => x.exists).map((x) => `
    <a class="home-item" href="${x.kind === 'edit' ? `/e/${x.id}` : `#/b/${x.id}`}">
      <div class="grow" style="min-width:0"><b>${esc(x.title)}</b><div class="p">${esc(x.path)}</div></div>
      ${x.waiting ? `<span class="waiting"><i></i>${esc(d.agent)} is waiting</span>` : ''}
      <span class="dim">${x.kind === 'edit' ? `editor · ${x.edits ?? 0} change${x.edits === 1 ? '' : 's'}` : `${x.rated ?? 0} of ${x.items ?? 0} rated`}</span>
    </a>`).join('');
  app.innerHTML = `
    <header class="top"><div class="brand"><span class="mark">${MARK}</span><h1>Editor</h1></div></header>
    <main class="page"><div class="home-list">${rows || '<div class="empty">Nothing here yet.</div>'}</div></main>`;
}

// ------------------------------------------------------------------ board
async function loadBoard(id, keepScroll = false) {
  let data;
  try {
    data = await api(`/api/board/${id}`);
  } catch (e) {
    return renderProblem(id, e);
  }
  const y = window.scrollY;
  S.board = data;
  S.items = data.sections.flatMap((s) => s.items.map((it) => ({ ...it, section: s.id, sectionTitle: s.title })));
  S.byId = new Map(S.items.map((it) => [it.id, it]));
  S.specRev = data.spec_rev;
  applyState(data.state, true);
  document.title = `${data.title} · Editor`;
  renderBoard();
  if (keepScroll) window.scrollTo(0, y);
  startPolling(id);
}

function renderProblem(id, e) {
  const problems = e.data?.problems || [e.message];
  app.innerHTML = `
    <header class="top"><div class="brand"><a class="home" href="#/"><span class="mark">${MARK}</span><span class="app">Editor</span></a></div></header>
    <main class="page"><div class="problems"><h2>This board can't be shown yet</h2>
      <p class="dim">${e.status === 404 ? 'The board is not registered on this server.' : 'board.json has problems for the agent to fix; the page reloads once it does.'}</p>
      <ul>${problems.map((p) => `<li>${esc(p)}</li>`).join('')}</ul></div></main>`;
  S.board = { id };
  S.specRev = null;
  if (e.status !== 404) startPolling(id, true);
}

function applyState(st, replaceRatings) {
  if (replaceRatings) S.ratings = { ...st.ratings };
  S.rev = st.rev; S.rounds = st.rounds; S.unsent = st.unsent; S.waiting = st.waiting;
}

function renderBoard() {
  const b = S.board;
  const multi = b.sections.length > 1;
  app.innerHTML = `
    <header class="top">
      <div class="brand">
        <a class="home" href="#/" title="All boards"><span class="mark">${MARK}</span><span class="app">Editor</span></a>
        <span class="slash">/</span><h1 title="${esc(b.title)}">${esc(b.title)}</h1>
      </div>
      <nav class="filters" id="filters" aria-label="Filter"></nav>
      <div class="actions">
        <span class="waiting hidden" id="waiting" title="${esc(b.agent)} is waiting for you to press Send"><i></i><span class="lbl">${esc(b.agent)} is waiting</span></span>
        <span class="sent-at" id="sentAt"></span>
        <div class="seg" id="seg" aria-label="Columns">
          <button data-c="3" title="3 columns">${icon('cols3')}</button><button data-c="4" title="4 columns">${icon('cols4')}</button>
        </div>
        <button class="btn primary" id="send">${icon('send')}<span>Send to ${esc(b.agent)}</span><span class="count hidden" id="sendCount"></span></button>
      </div>
    </header>
    <main class="page">
      <section class="intro">
        ${b.about ? `<div class="from"><i></i>From ${esc(b.agent)}</div><p class="about">${esc(b.about)}</p>` : ''}
        <div class="how">
          <span>Click a picture to react</span>
          ${RATINGS.map((r, i) => `<span class="k"><span style="color:var(--${r})">${icon(r, r === 'love' ? 'filled' : '')}</span><kbd>${i + 1}</kbd>${LABEL[r]}</span>`).join('')}
          <span class="k"><kbd>0</kbd>clear</span><span class="k"><kbd>Space</kbd>enlarge</span>
          <span class="sep"></span>
          <span><b>Untouched</b> = usable. <b>Veto</b> = never use.</span>
        </div>
      </section>
      ${multi ? '<nav class="toc" id="toc"></nav>' : ''}
      <div id="sections">${b.sections.map((s) => {
        const head = s.title || s.line || s.note;
        return `<section class="section" data-sec="${esc(s.id)}">
          ${head ? `<header class="sec-head"><div>
            ${s.title ? `<h2>${esc(s.title)}</h2>` : ''}
            ${s.line ? `<p class="line">“${esc(s.line)}”</p>` : ''}
            ${s.note ? `<p class="note">${esc(s.note)}</p>` : ''}
          </div><div class="sec-prog"></div></header>` : ''}
          <div class="cols"></div></section>`;
      }).join('')}</div>
    </main>`;
  S.cards = new Map(S.items.map((it) => [it.id, makeCard(it)]));
  S.items.forEach((it) => paintCard(it.id));
  layout();
  refreshChrome();
  wireBoard();
}

function makeCard(it) {
  const el = document.createElement('article');
  el.className = 'card';
  el.dataset.id = it.id;
  const meta = [it.artist, it.date].filter(Boolean).join(' · ');
  const ratio = it.tw && it.th ? `${it.tw} / ${it.th}` : '4 / 3';
  const long = Math.max(it.w, it.h);
  const frame = it.error
    ? `<div class="frame"><div class="broken">${icon('alert')}<div>Can't read this file<br><span class="dim">${esc(it.error)}</span></div></div></div>`
    : `<div class="frame" style="aspect-ratio:${ratio}">
        <img alt="${esc(it.title)}" loading="lazy" decoding="async" src="${it.thumb}">
        <div class="badge"></div>
        <div class="chips">${it.new ? '<span class="chip new">New</span>' : ''}${it.small
          ? `<span class="chip small" title="Small scan: ${it.w} × ${it.h} px. It may look soft at 4K.">${long} px</span>` : ''}</div>
        <button class="zoom" aria-label="Enlarge" title="Enlarge (Space)">${icon('expand')}</button>
        <div class="burst"></div>
      </div>`;
  el.innerHTML = `${frame}
    <div class="cap">
      <div class="t" title="${esc(it.title)}">${esc(it.title)}</div>
      ${meta ? `<div class="m" title="${esc(meta)}">${esc(meta)}</div>` : ''}
      ${it.why ? `<div class="why" title="${esc(it.why)}">${esc(it.why)}</div>` : ''}
      ${it.tags?.length ? `<div class="tags">${it.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>` : ''}
      <div class="mine hidden"></div>
    </div>`;
  const img = $('img', el);
  if (img) {
    const show = () => img.classList.add('in');
    if (img.complete && img.naturalWidth) show(); else { img.addEventListener('load', show, { once: true }); img.addEventListener('error', show, { once: true }); }
  }
  return el;
}

function paintCard(id) {
  const el = S.cards.get(id);
  if (!el) return;
  const e = S.ratings[id] || {};
  if (e.r) {
    el.dataset.r = e.r;
    const badge = $('.badge', el);
    if (badge) badge.innerHTML = SVG[e.r];
  } else {
    delete el.dataset.r;
  }
  const mine = $('.mine', el);
  mine.textContent = e.note || '';
  mine.classList.toggle('hidden', !e.note);
}

const ratingOf = (id) => S.ratings[id]?.r || null;
const matches = (it) => S.filter === 'all' || (S.filter === 'untouched' ? !ratingOf(it.id) : ratingOf(it.id) === S.filter);
const visibleItems = () => S.items.filter(matches);

function capHeight(it) {
  return 40 + (it.artist || it.date ? 0 : -17) + (it.why ? 38 : 0) + (it.tags?.length ? 24 : 0) + (S.ratings[it.id]?.note ? 22 : 0);
}

const prefCols = () => S.cols || (window.innerWidth >= 1400 ? 4 : 3);
const columnCount = (width) => Math.max(1, Math.min(prefCols(), Math.floor((width + GAP) / (MIN_COL + GAP))));

function layout() {
  const host = $('#sections');
  if (!host) return;
  const n = columnCount(host.clientWidth);
  const colW = (host.clientWidth - GAP * (n - 1)) / n;
  for (const sec of $$('.section', host)) {
    const s = S.board.sections.find((x) => x.id === sec.dataset.sec);
    const items = s.items.filter(matches);
    sec.classList.toggle('hidden', !items.length);
    const cols = Array.from({ length: n }, () => { const c = document.createElement('div'); c.className = 'col'; return c; });
    const h = new Array(n).fill(0);
    for (const it of items) {
      const k = h.indexOf(Math.min(...h));
      cols[k].appendChild(S.cards.get(it.id));
      h[k] += (it.tw && it.th ? colW * it.th / it.tw : colW * 0.75) + capHeight(it) + 26;
    }
    $('.cols', sec).replaceChildren(...cols);
  }
  const shown = S.items.some(matches);
  let empty = $('#emptyFilter');
  if (!shown && !empty) {
    empty = document.createElement('div');
    empty.id = 'emptyFilter'; empty.className = 'empty';
    host.after(empty);
  }
  if (empty) { empty.classList.toggle('hidden', shown); empty.textContent = `Nothing ${PAST[S.filter]?.toLowerCase() || ''} yet.`; }
}

function counts() {
  const c = { love: 0, like: 0, dislike: 0, veto: 0, untouched: 0 };
  for (const it of S.items) c[ratingOf(it.id) || 'untouched']++;
  return c;
}

function refreshChrome() {
  if (!S.board?.sections) return;
  const c = counts();
  const f = $('#filters');
  if (f) {
    const defs = [
      ['all', `<span>All</span><span class="n">${S.items.length}</span>`, 'Everything'],
      ['love', `${icon('love')}<span class="n">${c.love}</span>`, 'Loved'],
      ['like', `${icon('like')}<span class="n">${c.like}</span>`, 'Liked'],
      ['untouched', `<span class="dot"></span><span class="lbl">Untouched</span><span class="n">${c.untouched}</span>`, 'Untouched: usable, no opinion'],
      ['dislike', `${icon('dislike')}<span class="n">${c.dislike}</span>`, 'Disliked'],
      ['veto', `${icon('veto')}<span class="n">${c.veto}</span>`, 'Vetoed: never use'],
    ];
    f.innerHTML = defs.map(([k, html, t]) => `<button class="filter ${S.filter === k ? 'on' : ''}" data-f="${k}" title="${t}">${html}</button>`).join('');
  }
  for (const sec of $$('.section')) {
    const s = S.board.sections.find((x) => x.id === sec.dataset.sec);
    const rated = s.items.filter((it) => ratingOf(it.id)).length;
    const p = $('.sec-prog', sec);
    if (p) { p.textContent = `${rated} of ${s.items.length} rated`; p.classList.toggle('done', rated === s.items.length); }
  }
  const toc = $('#toc');
  if (toc) {
    toc.innerHTML = S.board.sections.map((s) => {
      const rated = s.items.filter((it) => ratingOf(it.id)).length;
      return `<a href="#" data-go="${esc(s.id)}" class="${rated === s.items.length ? 'done' : ''}">${esc(s.title || s.id)}<span class="p">${rated}/${s.items.length}</span></a>`;
    }).join('');
  }
  $$('#seg button').forEach((b) => b.classList.toggle('on', +b.dataset.c === prefCols()));
  const last = S.rounds[S.rounds.length - 1];
  const send = $('#send');
  if (send) {
    send.disabled = !!last && S.unsent === 0;
    send.title = send.disabled ? `Nothing new since round ${last.n}` : (last ? `${S.unsent} change(s) since round ${last.n}` : 'Hand your reactions to the agent');
    const cnt = $('#sendCount');
    cnt.textContent = S.unsent;
    cnt.classList.toggle('hidden', !last || !S.unsent);
  }
  const sentAt = $('#sentAt');
  if (sentAt) sentAt.textContent = last ? `Round ${last.n} sent ${last.sent.slice(11, 16)}` : '';
  if (send && last && send.disabled) send.title = `Round ${last.n} sent ${last.sent.slice(11, 16)}; nothing new since`;
  $('#waiting')?.classList.toggle('hidden', !S.waiting);
}

// ------------------------------------------------------------------ reacting
async function setRating(id, next) {
  const prev = ratingOf(id);
  if (prev === next) return;
  S.ratings[id] = { ...(S.ratings[id] || {}), r: next };
  paintCard(id);
  if (next) burst(id, next);
  refreshChrome();
  paintLightbox();
  S.pending++;
  try {
    const res = await op({ op: 'rate', id, rating: next });
    applyState(res.state, false);
  } catch (e) {
    S.ratings[id] = { ...(S.ratings[id] || {}), r: prev };
    paintCard(id);
    toast(`Couldn't save that: ${esc(e.message)}`, 'error');
  } finally {
    S.pending--;
    refreshChrome();
  }
}
const react = (id, r) => setRating(id, ratingOf(id) === r ? null : r);  // the active reaction again = clear

async function setNote(id, text) {
  const prev = S.ratings[id]?.note || null;
  const next = text.trim() || null;
  if (prev === next) return;
  S.ratings[id] = { ...(S.ratings[id] || {}), note: next };
  paintCard(id);
  S.pending++;
  try {
    const res = await op({ op: 'note', id, text: next || '' });
    applyState(res.state, false);
  } catch (e) {
    S.ratings[id] = { ...(S.ratings[id] || {}), note: prev };
    paintCard(id);
    toast(`Couldn't save the note: ${esc(e.message)}`, 'error');
  } finally {
    S.pending--;
    refreshChrome();
  }
}

function burst(id, r) {
  const b = $('.burst', S.cards.get(id));
  if (!b) return;
  b.innerHTML = SVG[r];
  b.style.color = `var(--${r})`;
  b.classList.remove('go');
  void b.offsetWidth;
  b.classList.add('go');
}

function openReact(id, withNote = false) {
  closeReact();
  const el = S.cards.get(id);
  const frame = $('.frame', el);
  if (!frame) return;
  const cur = ratingOf(id);
  const bar = document.createElement('div');
  bar.className = 'react';
  bar.innerHTML = `<div class="row">
      ${RATINGS.map((r, i) => `<button class="rb ${cur === r ? 'on' : ''}" data-r="${r}" aria-label="${LABEL[r]}">${SVG[r]}<span class="tip">${LABEL[r]}<kbd>${i + 1}</kbd></span></button>`).join('')}
      <span class="sep"></span>
      <button class="rb note ${S.ratings[id]?.note ? 'has' : ''}" aria-label="Note">${SVG.note}<span class="tip">Note<kbd>N</kbd></span></button>
    </div>`;
  if (frame.getBoundingClientRect().bottom > window.innerHeight - 10) bar.classList.add('up');
  frame.appendChild(bar);
  el.classList.add('active');
  S.open = id;
  S.cur = id;
  if (withNote) showNoteBox(bar, id);
}

function showNoteBox(bar, id) {
  if ($('.notebox', bar)) return $('.notebox input', bar).focus();
  const box = document.createElement('div');
  box.className = 'notebox';
  box.innerHTML = `<input placeholder="Why? (optional)" maxlength="300" value="${esc(S.ratings[id]?.note || '')}"><button aria-label="Save note">${icon('check')}</button>`;
  bar.appendChild(box);
  const input = $('input', box);
  const save = () => { setNote(id, input.value); closeReact(); };
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { e.preventDefault(); save(); }
    if (e.key === 'Escape') { e.preventDefault(); closeReact(); }
    e.stopPropagation();
  });
  $('button', box).addEventListener('click', (e) => { e.stopPropagation(); save(); });
  input.focus();
  input.setSelectionRange(input.value.length, input.value.length);
}

function closeReact() {
  if (!S.open) return;
  const el = S.cards.get(S.open);
  el?.classList.remove('active');
  $('.react', el)?.remove();
  S.open = null;
}

function wireBoard() {
  const host = $('#sections');
  host.addEventListener('click', (e) => {
    const card = e.target.closest('.card');
    if (!card) return;
    const id = card.dataset.id;
    if (e.target.closest('.zoom')) { e.stopPropagation(); return openLightbox(id); }
    const rb = e.target.closest('.rb');
    if (rb) {
      e.stopPropagation();
      if (rb.classList.contains('note')) return showNoteBox(rb.closest('.react'), id);
      react(id, rb.dataset.r);
      $$('.rb[data-r]', card).forEach((b) => b.classList.toggle('on', b.dataset.r === ratingOf(id)));
      setTimeout(() => { if (S.open === id && !$('.notebox', card)) closeReact(); }, 260);
      return;
    }
    if (e.target.closest('.react')) return;
    if (e.target.closest('.frame')) {
      e.stopPropagation();
      if (S.open === id) closeReact(); else openReact(id);
    }
  });
  host.addEventListener('dblclick', (e) => {
    const card = e.target.closest('.card');
    if (card && e.target.closest('.frame') && !e.target.closest('.react')) openLightbox(card.dataset.id);
  });
  host.addEventListener('mouseover', (e) => {
    const card = e.target.closest('.card');
    if (card && !document.body.classList.contains('keys')) S.cur = card.dataset.id;
  });
  $('#filters').addEventListener('click', (e) => {
    const b = e.target.closest('.filter');
    if (!b) return;
    S.filter = S.filter === b.dataset.f && b.dataset.f !== 'all' ? 'all' : b.dataset.f;
    closeReact();
    layout();
    refreshChrome();
  });
  $('#seg').addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    S.cols = +b.dataset.c;
    local.set('cols', S.cols);
    layout();
    refreshChrome();
  });
  $('#toc')?.addEventListener('click', (e) => {
    const a = e.target.closest('a[data-go]');
    if (!a) return;
    e.preventDefault();
    $(`.section[data-sec="${CSS.escape(a.dataset.go)}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  $('#send').addEventListener('click', openSend);
}

document.addEventListener('click', (e) => { if (S.open && !e.target.closest('.react')) closeReact(); });
document.addEventListener('mousemove', () => document.body.classList.remove('keys'), { passive: true });
let resizeT;
window.addEventListener('resize', () => { clearTimeout(resizeT); resizeT = setTimeout(() => { if (S.board?.sections) { layout(); refreshChrome(); } }, 120); });

// ------------------------------------------------------------------ keyboard
function move(step) {
  const list = visibleItems();
  if (!list.length) return;
  let i = list.findIndex((it) => it.id === S.cur);
  i = i < 0 ? 0 : Math.max(0, Math.min(list.length - 1, i + step));
  S.cur = list[i].id;
  document.body.classList.add('keys');
  $$('.card.cur').forEach((c) => c.classList.remove('cur'));
  const el = S.cards.get(S.cur);
  el.classList.add('cur');
  el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
}

document.addEventListener('keydown', (e) => {
  if (e.target.matches('input, textarea')) {
    if (e.key === 'Escape') e.target.blur();
    return;
  }
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if ($('.modal-bg')) { if (e.key === 'Escape') closeModal(); return; }
  if (S.lb) return lightboxKey(e);
  if (!S.board?.sections) return;
  const id = S.cur;
  const k = e.key;
  if (k === 'Escape') return closeReact();
  if (['1', '2', '3', '4'].includes(k)) {
    if (!id) return;
    e.preventDefault();
    react(id, RATINGS[+k - 1]);
    if (S.open === id) $$('.rb[data-r]', S.cards.get(id)).forEach((b) => b.classList.toggle('on', b.dataset.r === ratingOf(id)));
    return;
  }
  if (k === '0' || k === 'Backspace' || k === 'Delete') { if (id) { e.preventDefault(); setRating(id, null); } return; }
  if (k === ' ' || k === 'Enter') { if (id) { e.preventDefault(); openLightbox(id); } return; }
  if (k === 'ArrowRight') { e.preventDefault(); move(1); return; }
  if (k === 'ArrowLeft') { e.preventDefault(); move(-1); return; }
  if (k === 'n' || k === 'N') { if (id) { e.preventDefault(); openReact(id, true); } }
});

// ------------------------------------------------------------------ lightbox
function openLightbox(id) {
  closeReact();
  let list = visibleItems();
  if (!list.some((it) => it.id === id)) list = S.items;
  S.lb = { list, idx: list.findIndex((it) => it.id === id), zoom: false, nat: null };
  const lb = document.createElement('div');
  lb.className = 'lb';
  lb.id = 'lb';
  document.body.appendChild(lb);
  document.body.style.overflow = 'hidden';
  lb.addEventListener('click', lightboxClick);
  lb.addEventListener('mousemove', (e) => { if (S.lb?.zoom) pan(e); });
  renderLightbox();
}

function renderLightbox() {
  const lb = $('#lb');
  if (!lb || !S.lb) return;
  const { list, idx } = S.lb;
  const it = list[idx];
  S.cur = it.id;
  S.lb.zoom = false;
  S.lb.nat = null;
  const e = S.ratings[it.id] || {};
  const isUrl = /^https?:\/\//.test(it.source);
  const meta = [it.artist, it.date].filter(Boolean).map(esc).join(' · ');
  lb.innerHTML = `
    <div class="lb-top">
      <span class="count">${idx + 1} / ${list.length}</span><span>${esc(it.sectionTitle || '')}</span>
      <span class="grow"></span><span class="dim">Click the picture to see its real pixels</span>
      <button class="btn ghost icon-only" data-a="close" aria-label="Close" title="Close (Esc)">${icon('close')}</button>
    </div>
    <div class="lb-stage" id="lbStage">
      <img id="lbImg" src="${it.thumb}" alt="${esc(it.title)}" draggable="false">
      <button class="lb-nav prev" data-a="prev" aria-label="Previous" ${idx === 0 ? 'disabled style="opacity:.3"' : ''}>${icon('left')}</button>
      <button class="lb-nav next" data-a="next" aria-label="Next" ${idx === list.length - 1 ? 'disabled style="opacity:.3"' : ''}>${icon('right')}</button>
      <span class="lb-loading" id="lbLoading">Loading the full image…</span>
    </div>
    <div class="lb-bottom">
      <div class="lb-meta">
        <h3>${esc(it.title)}</h3>
        <div class="m">${meta ? `<span>${meta}</span>` : ''}
          <span class="px ${it.small ? 'small' : ''}">${it.w} × ${it.h} px${it.small ? ' · small scan' : ''}</span>
          <span>${esc(it.license)}</span>
          ${isUrl ? `<a href="${esc(it.source)}" target="_blank" rel="noopener">Source${icon('external')}</a>` : `<span>${esc(it.source)}</span>`}
        </div>
        ${it.why ? `<div class="why"><b>${esc(S.board.agent)}:</b> ${esc(it.why)}</div>` : ''}
        <input id="lbNote" placeholder="A note for ${esc(S.board.agent)} (optional)" maxlength="300" value="${esc(e.note || '')}">
      </div>
      <div class="lb-react">${RATINGS.map((r, i) => `<button class="lr" data-r="${r}">${icon(r)}<span>${LABEL[r]}</span><kbd>${i + 1}</kbd></button>`).join('')}</div>
    </div>`;
  paintLightbox();
  const note = $('#lbNote');
  note.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') { ev.preventDefault(); note.blur(); } });
  note.addEventListener('blur', () => setNote(it.id, note.value));
  const full = new Image();
  full.onload = () => {
    if (!S.lb || S.lb.list[S.lb.idx].id !== it.id) return;
    const img = $('#lbImg');
    img.src = full.src;
    S.lb.nat = [full.naturalWidth, full.naturalHeight];
    $('#lbLoading')?.remove();
  };
  full.onerror = () => $('#lbLoading')?.remove();
  full.src = it.view;
}

function paintLightbox() {
  if (!S.lb) return;
  const it = S.lb.list[S.lb.idx];
  $$('#lb .lr').forEach((b) => b.classList.toggle('on', b.dataset.r === ratingOf(it.id)));
}

function lightboxClick(e) {
  const a = e.target.closest('[data-a]')?.dataset.a;
  if (a === 'close') return closeLightbox();
  if (a === 'prev') return navLightbox(-1);
  if (a === 'next') return navLightbox(1);
  const lr = e.target.closest('.lr');
  if (lr) return react(S.lb.list[S.lb.idx].id, lr.dataset.r);
  if (e.target.id === 'lbImg') return setZoom(!S.lb.zoom, e);
  if (e.target.id === 'lbStage' && !S.lb.zoom) return closeLightbox();
}

function navLightbox(step) {
  const next = S.lb.idx + step;
  if (next < 0 || next >= S.lb.list.length) return;
  $('#lbNote')?.blur();
  S.lb.idx = next;
  renderLightbox();
}

function setZoom(on, e) {
  const st = $('#lbStage'), img = $('#lbImg');
  const it = S.lb.list[S.lb.idx];
  S.lb.zoom = on;
  st.classList.toggle('zoomed', on);
  if (on) {
    const [nw, nh] = S.lb.nat || [it.w || img.naturalWidth, it.h || img.naturalHeight];
    const dpr = window.devicePixelRatio || 1;
    img.style.width = `${nw / dpr}px`;
    img.style.height = `${nh / dpr}px`;
    pan(e || { clientX: innerWidth / 2, clientY: innerHeight / 2 });
  } else {
    img.style.width = img.style.height = img.style.transform = '';
  }
}

function pan(e) {
  const st = $('#lbStage'), img = $('#lbImg');
  if (!st || !img) return;
  const r = st.getBoundingClientRect();
  const iw = parseFloat(img.style.width), ih = parseFloat(img.style.height);
  const fx = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width));
  const fy = Math.min(1, Math.max(0, (e.clientY - r.top) / r.height));
  const tx = iw > r.width ? -(iw - r.width) * fx : (r.width - iw) / 2;
  const ty = ih > r.height ? -(ih - r.height) * fy : (r.height - ih) / 2;
  img.style.transform = `translate(${tx}px, ${ty}px)`;
}

function lightboxKey(e) {
  const k = e.key;
  const id = S.lb.list[S.lb.idx].id;
  if (k === 'Escape') { e.preventDefault(); return S.lb.zoom ? setZoom(false) : closeLightbox(); }
  if (k === 'ArrowRight') { e.preventDefault(); return navLightbox(1); }
  if (k === 'ArrowLeft') { e.preventDefault(); return navLightbox(-1); }
  if (['1', '2', '3', '4'].includes(k)) { e.preventDefault(); return react(id, RATINGS[+k - 1]); }
  if (k === '0' || k === 'Backspace' || k === 'Delete') { e.preventDefault(); return setRating(id, null); }
  if (k === 'z' || k === 'Z') { e.preventDefault(); return setZoom(!S.lb.zoom); }
  if (k === 'n' || k === 'N') { e.preventDefault(); return $('#lbNote')?.focus(); }
  if (k === ' ') { e.preventDefault(); return closeLightbox(); }
}

function closeLightbox() {
  const lb = $('#lb');
  if (!lb) { S.lb = null; return; }
  $('#lbNote')?.blur();
  lb.remove();
  document.body.style.overflow = '';
  const id = S.lb?.list[S.lb.idx]?.id;
  S.lb = null;
  const el = id && S.cards.get(id);
  if (el) {
    $$('.card.cur').forEach((c) => c.classList.remove('cur'));
    el.classList.add('cur');
    el.scrollIntoView({ block: 'nearest' });
  }
}

// ------------------------------------------------------------------ send
function openSend() {
  closeReact();
  const c = counts();
  const agent = S.board.agent;
  const nothing = c.untouched === S.items.length;
  const last = S.rounds[S.rounds.length - 1];
  const bg = document.createElement('div');
  bg.className = 'modal-bg';
  bg.innerHTML = `<div class="modal" role="dialog" aria-label="Send to ${esc(agent)}">
      <h3>Send to ${esc(agent)}</h3>
      <div class="sum">${[...RATINGS, 'untouched'].map((r) => `<span style="--c:var(--${r === 'untouched' ? 'dim' : r})">${r === 'untouched' ? '' : icon(r)}${PAST[r]} ${c[r]}</span>`).join('')}</div>
      <p>${nothing ? `You haven't reacted to anything yet. ${esc(agent)} will read that as “all usable”.`
        : `${esc(agent)} gets your reactions${last ? ` (${S.unsent} change${S.unsent === 1 ? '' : 's'} since round ${last.n})` : ''} and anything you write here.`}</p>
      <textarea id="sendMsg" placeholder="Anything to add? (optional)"></textarea>
      <div class="row">
        <span class="hint"><kbd>⌘</kbd><kbd>↩</kbd>&nbsp;to send</span><span class="grow"></span>
        <button class="btn ghost" data-a="cancel">Cancel</button>
        <button class="btn primary" data-a="send">${icon('send')}Send</button>
      </div></div>`;
  document.body.appendChild(bg);
  const msg = $('#sendMsg');
  msg.focus();
  const go = async () => {
    const btn = $('[data-a="send"]', bg);
    btn.disabled = true;
    try {
      const res = await op({ op: 'send', message: msg.value });
      applyState(res.state, false);
      closeModal();
      refreshChrome();
      toast(`${icon('check')}Sent. ${esc(agent)} has round ${res.result.round}.`);
    } catch (e) {
      btn.disabled = false;
      toast(`Couldn't send: ${esc(e.message)}`, 'error');
    }
  };
  bg.addEventListener('click', (e) => {
    if (e.target === bg || e.target.closest('[data-a="cancel"]')) closeModal();
    if (e.target.closest('[data-a="send"]')) go();
  });
  msg.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); go(); }
    if (e.key === 'Escape') { e.preventDefault(); closeModal(); }
  });
}

function closeModal() { $('.modal-bg')?.remove(); }

// ------------------------------------------------------------------ toasts
function toast(html, kind = '') {
  const t = document.createElement('div');
  t.className = `toast ${kind}`;
  t.innerHTML = html;
  $('#toasts').appendChild(t);
  requestAnimationFrame(() => t.classList.add('in'));
  setTimeout(() => { t.classList.remove('in'); setTimeout(() => t.remove(), 250); }, kind === 'error' ? 6000 : 3200);
}

// ------------------------------------------------------------------ live updates
let pollTimer;
function startPolling(id, problemMode = false) {
  clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    if (document.hidden || S.board?.id !== id) return;
    let r;
    try { r = await api(`/api/board/${id}/rev`); } catch { return; }
    if (S.specRev === null) { S.specRev = r.spec_rev; return; }
    if (r.spec_rev !== S.specRev) { S.specRev = r.spec_rev; return loadBoard(id, true); }
    if (problemMode) return;
    S.waiting = r.waiting;
    S.unsent = r.unsent;
    if (r.rev !== S.rev && !S.pending) {
      try {
        const d = await api(`/api/board/${id}`);
        if (S.pending) return;
        applyState(d.state, true);
        S.items.forEach((it) => paintCard(it.id));
        paintLightbox();
      } catch { /* next tick */ }
    }
    refreshChrome();
  }, 2000);
}

route();
