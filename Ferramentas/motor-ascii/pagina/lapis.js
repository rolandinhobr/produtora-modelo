// Alfabeto a lápis da casa (fontes/lapis.png e lapis.json, feitos do acervo da Arte): compõe a palavra com as folhas reais e passa o lápis três vezes, com o dente do papel.
// Sem sorteio do mundo: a mesma palavra na mesma semente sai igual em qualquer quadro e em qualquer máquina.
export const ESC0 = 5.6;   // pixels de glifo por unidade de página: dá o pixel da página em 4K
const sorteio = (s) => () => { s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const hash = (s) => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.codePointAt(0), 16777619); return h | 0; };
export async function carregarLapis() {
  const [mapa, img] = await Promise.all([fetch('/fontes/lapis.json').then((r) => r.json()), new Promise((ok, erro) => { const i = new Image(); i.onload = () => ok(i); i.onerror = erro; i.src = '/fontes/lapis.png'; })]);
  return { mapa, img, cache: new Map() };
}
function ruido(w, h, tam, r) {      // valor bilinear numa grade de `tam` pixels
  const gw = Math.ceil(w / tam) + 2, gh = Math.ceil(h / tam) + 2, G = new Float32Array(gw * gh), o = new Float32Array(w * h); for (let i = 0; i < G.length; i++) G[i] = r();
  for (let y = 0; y < h; y++) { const fy = y / tam, j = Math.floor(fy), b = fy - j; for (let x = 0; x < w; x++) { const fx = x / tam, i = Math.floor(fx), a = fx - i, q = j * gw + i; o[y * w + x] = (G[q] * (1 - a) + G[q + 1] * a) * (1 - b) + (G[q + gw] * (1 - a) + G[q + gw + 1] * a) * b; } }
  return o;
}
const ACENTO = 'ÁÀÂÃÉÊÍÓÔÕÚÑÜ', PEQUENO = '!,-.:;?¡¿^';
const base = (c) => c.toUpperCase().normalize('NFD')[0];
// tam: corpo em unidades de página, como no bloco `mao`. Devolve {cv, w, h, asc} em unidades de página (asc: da base da letra até o topo)
export function palavraLapis(L, txt, tam, cor, semente = 1, ESCALA = ESC0) {
  const chave = `${txt}|${tam}|${cor}|${semente}|${ESCALA}`; if (L.cache.has(chave)) return L.cache.get(chave);
  const r = sorteio(hash(txt) ^ Math.imul(semente, 2654435761)), alt = tam * 0.8 * ESCALA, ult = {}, ref = L.mapa.A[0][3], pecas = [];
  for (const c0 of txt) {
    if (c0 === ' ') { pecas.push(null); continue; }
    const c = L.mapa[c0] ? c0 : L.mapa[c0.toUpperCase()] ? c0.toUpperCase() : base(c0), v = L.mapa[c];
    if (!v) throw new Error(`falta o caractere "${c0}" no alfabeto a lápis`);
    const i = ((ult[c] ?? Math.floor(r() * v.length)) + 1) % v.length; ult[c] = i;
    const q = v[i], k = (PEQUENO.includes(c) || c === 'Ç' ? alt / ref : (alt / q[3]) * (ACENTO.includes(c) ? 1.26 : 1)) * (1 + (r() - 0.5) * 0.1);
    pecas.push({ q, w: q[2] * k, h: q[3] * k, dy: (r() - 0.5) * 0.07 * alt + (c === 'Ç' ? (q[3] - ref) * k * 0.9 : c === '¡' || c === '¿' ? alt * 0.2 : 0), c });
  }
  const passo = alt * 0.07, W = Math.ceil(pecas.reduce((s, p) => s + (p ? p.w + passo : alt * 0.35), 0) + 40), H = Math.ceil(alt * 1.75), bas = Math.ceil(alt * 1.42);
  const cv = document.createElement('canvas'); cv.width = W; cv.height = H; const g = cv.getContext('2d', { willReadFrequently: true }); let x = 20; g.imageSmoothingQuality = 'high';
  const letras = [];
  for (const p of pecas) { if (!p) { letras.push(null); x += alt * 0.35; continue; } letras.push({ x0: x, x1: x + p.w }); const y = bas - p.h + p.dy + (p.c === ',' || p.c === ';' ? alt * 0.14 : p.c === '-' ? -alt * 0.32 : 0); g.drawImage(L.img, p.q[0], p.q[1], p.q[2], p.q[3], x, y, p.w, p.h); x += p.w + passo; }
  // três passadas somadas e o dente do papel: 18% do traço deixa o papel aparecer
  const id = g.getImageData(0, 0, W, H), d = id.data, A = new Float32Array(W * H); for (let i = 0; i < W * H; i++) A[i] = d[i * 4 + 3] / 255;
  const e = Math.max(1, alt / 330), dp = Math.max(2, Math.round(alt * 0.027)), a1x = dp, a1y = Math.round(dp * 0.3), a2x = Math.round(-dp * 0.6), a2y = Math.round(dp * 0.6);
  const lerA = (x, y) => (x < 0 || y < 0 || x >= W || y >= H ? 0 : A[y * W + x]);
  const n1 = ruido(W, H, 1.8 * e, r), n2 = ruido(W, H, 3.6 * e, r), pr = ruido(W, H, 60 * e, r), n = new Float32Array(W * H); for (let i = 0; i < n.length; i++) n[i] = n1[i] * 0.6 + n2[i] * 0.4;
  const am = []; for (let i = 0; i < n.length; i += 53) am.push(n[i]); am.sort((p, q) => p - q); const lim0 = am[Math.floor(am.length * 0.82)];
  const c = (() => { const t = document.createElement('canvas'); t.width = t.height = 1; const q = t.getContext('2d', { willReadFrequently: true }); q.fillStyle = cor; q.fillRect(0, 0, 1, 1); return q.getImageData(0, 0, 1, 1).data; })();
  for (let y = 0; y < H; y++) for (let x2 = 0; x2 < W; x2++) {
    const i = y * W + x2, B = 1 - (1 - A[i]) * (1 - lerA(x2 - a1x, y - a1y) * 0.92) * (1 - lerA(x2 - a2x, y - a2y) * 0.92), lim = lim0 + (0.5 - pr[i]) * 0.1, a = B * (1 - 0.92 * Math.min(1, Math.max(0, (n[i] - lim) / 0.03)));
    d[i * 4] = c[0]; d[i * 4 + 1] = c[1]; d[i * 4 + 2] = c[2]; d[i * 4 + 3] = a * 255;
  }
  g.putImageData(id, 0, 0);
  const fim = document.createElement('canvas'); fim.width = W; fim.height = H; fim.getContext('2d').drawImage(cv, 0, 0); cv.width = cv.height = 1;     // solta a memória de leitura
  const o = { cv: fim, w: W / ESCALA, h: H / ESCALA, asc: bas / ESCALA, margem: 20 / ESCALA, alt: alt / ESCALA, letras: letras.map((l) => l && { x0: l.x0 / ESCALA, x1: l.x1 / ESCALA }) }; L.cache.set(chave, o); return o;
}
