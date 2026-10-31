// Inline SVG icons (paths after Lucide, ISC licence). icon('love') -> '<span class="icon">…</span>'
const S = (body, extra = '') =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" ${extra}>${body}</svg>`;

export const SVG = {
  love: S('<path class="fillable" d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/>'),
  like: S('<path class="fillable" d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z"/><path d="M7 10v12"/>'),
  dislike: S('<path class="fillable" d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z"/><path d="M17 14V2"/>'),
  veto: S('<path d="M18 6 6 18"/><path d="m6 6 12 12"/>', 'stroke-width="2.6"'),
  note: S('<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>'),
  expand: S('<path d="M15 3h6v6"/><path d="M9 21H3v-6"/><path d="m21 3-7 7"/><path d="m3 21 7-7"/>'),
  close: S('<path d="M18 6 6 18"/><path d="m6 6 12 12"/>'),
  left: S('<path d="m15 18-6-6 6-6"/>'),
  right: S('<path d="m9 18 6-6-6-6"/>'),
  send: S('<path d="M14.536 21.686a.5.5 0 0 0 .937-.024l6.5-19a.496.496 0 0 0-.635-.635l-19 6.5a.5.5 0 0 0-.024.937l7.93 3.18a2 2 0 0 1 1.112 1.11z"/><path d="m21.854 2.147-10.94 10.939"/>'),
  external: S('<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>'),
  check: S('<path d="M20 6 9 17l-5-5"/>'),
  cols3: S('<rect x="3" y="4" width="5" height="16" rx="1.2"/><rect x="9.5" y="4" width="5" height="16" rx="1.2"/><rect x="16" y="4" width="5" height="16" rx="1.2"/>', 'stroke-width="1.7"'),
  cols4: S('<rect x="2.5" y="4" width="3.6" height="16" rx="1"/><rect x="7.6" y="4" width="3.6" height="16" rx="1"/><rect x="12.8" y="4" width="3.6" height="16" rx="1"/><rect x="17.9" y="4" width="3.6" height="16" rx="1"/>', 'stroke-width="1.6"'),
  alert: S('<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>'),
};

export const icon = (name, cls = '') => `<span class="icon ${cls}">${SVG[name] || ''}</span>`;

// the mark: three offset planes, i.e. parallax
export const MARK = `<svg viewBox="0 0 32 32" aria-hidden="true"><defs><linearGradient id="spg" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="#6cb8ff"/><stop offset="1" stop-color="#e3876a"/></linearGradient></defs>
  <rect x="3" y="11" width="15" height="15" rx="3.5" fill="none" stroke="url(#spg)" stroke-width="2.2" opacity=".45"/>
  <rect x="8.5" y="8" width="15" height="15" rx="3.5" fill="none" stroke="url(#spg)" stroke-width="2.2" opacity=".75"/>
  <rect x="14" y="5" width="15" height="15" rx="3.5" fill="url(#spg)"/></svg>`;
