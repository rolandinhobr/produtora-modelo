// Livro: páginas diagramadas (texto, títulos, imagens, citações) e a caneta por cima (grifo, círculo, risco, nota à mão).
// Folhas é só 2D, em unidades de página: serve tanto para a textura do livro 3D quanto para o zoom vetorial até a
// palavra (abertura.js). construirLivro põe tudo num livro de verdade em cima de uma mesa, com câmera e virada de página.
import * as THREE from 'three';
import { comHash } from './hash.js';
import { caminhoCamera } from './mundo.js';

import { carregarLapis, palavraLapis } from './lapis.js';
export const PW = 1100, PH = 1500;
const UM = 100;   // unidades de página por unidade de mundo
const TEX_W0 = 3072;   // página na medida de 1080p; cresce com a resolução
const CORPO = 36, ENTRE = 53;
const suave = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const lerp = (a, b, x) => a + (b - a) * x;
const curva = (pts, t, padrao) => {
  if (!pts || !pts.length) return padrao;
  if (t <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) if (t <= pts[i][0]) { const [t0, v0] = pts[i - 1], [t1, v1] = pts[i]; return lerp(v0, v1, suave((t - t0) / (t1 - t0))); }
  return pts[pts.length - 1][1];
};

// gradação de arquivo igual à das salas (gradeFoto em mundo.js, na mesma luz linear), para a foto na página bater com a foto em tela cheia
const paraLinear = (v) => (v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4));
const paraSRGB = (v) => 255 * (v <= 0.0031308 ? v * 12.92 : 1.055 * Math.pow(v, 1 / 2.4) - 0.055);
function graduar(img, sl) {
  const c = document.createElement('canvas'); c.width = img.width; c.height = img.height; const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0);
  if (!sl || !sl.tons) return c;
  const id = g.getImageData(0, 0, c.width, c.height), d = id.data, [t0, t1, t2] = sl.tons.map((h) => { const q = new THREE.Color(h); return [q.r, q.g, q.b]; }), [p0, p1] = sl.pontos || [0.08, 0.92], ga = sl.gama ?? 1;
  const lut = new Float32Array(256); for (let i = 0; i < 256; i++) lut[i] = paraLinear(i / 255);
  for (let i = 0; i < d.length; i += 4) {
    const l = Math.pow(Math.min(1, Math.max(0, (0.299 * lut[d[i]] + 0.587 * lut[d[i + 1]] + 0.114 * lut[d[i + 2]] - p0) / (p1 - p0))), ga);
    const a = l < 0.5 ? t0 : t1, b = l < 0.5 ? t1 : t2, x = l < 0.5 ? l * 2 : (l - 0.5) * 2;
    d[i] = paraSRGB(lerp(a[0], b[0], x)); d[i + 1] = paraSRGB(lerp(a[1], b[1], x)); d[i + 2] = paraSRGB(lerp(a[2], b[2], x));
  }
  g.putImageData(id, 0, 0); return c;
}

export class Folhas {
  constructor(def = {}) {
    this.def = def; this.espalhos = def.espalhos || []; this.marcas = def.marcas || []; this.justifica = def.justifica;
    this.fonte = def.fonte || 'Baskerville, Georgia, "Times New Roman", serif';
    this.mao = def.fonteMao || '"Bradley Hand", Noteworthy, "Marker Felt", cursive';
    this.papel = def.papel || '#ecdfc0'; this.tinta = def.tinta || '#20170d';
    this.med = document.createElement('canvas').getContext('2d');
    this.imgs = new Map();
    this.papelE = this._papel('esq'); this.papelD = this._papel('dir');
  }
  // papel envelhecido, com a sombra da lombada do lado certo
  _papel(lado) {
    const pc = document.createElement('canvas'); pc.width = 1400; pc.height = Math.round(PH * 1400 / PW); const g = pc.getContext('2d');
    let sem = (this.def.semente ?? 1897) + (lado === 'esq' ? 11 : 0); const r = () => { sem = (sem * 16807) % 2147483647; return sem / 2147483647; };
    g.fillStyle = this.papel; g.fillRect(0, 0, pc.width, pc.height);
    for (let i = 0; i < 26000; i++) { g.fillStyle = r() < 0.5 ? `rgba(120,92,52,${r() * 0.05})` : `rgba(255,250,235,${r() * 0.05})`; const s = 1 + r() * 3; g.fillRect(r() * pc.width, r() * pc.height, s, s * (0.4 + r())); }
    for (let i = 0; i < 26; i++) { const x = r() * pc.width, y = r() * pc.height, R = 20 + r() * 170, gr = g.createRadialGradient(x, y, 0, x, y, R); gr.addColorStop(0, `rgba(140,102,54,${0.02 + r() * 0.06})`); gr.addColorStop(1, 'rgba(140,102,54,0)'); g.fillStyle = gr; g.fillRect(x - R, y - R, 2 * R, 2 * R); }
    const lombada = lado === 'dir' ? 0 : pc.width, sent = lado === 'dir' ? 1 : -1;
    const b1 = g.createLinearGradient(lombada, 0, lombada + sent * 170, 0); b1.addColorStop(0, 'rgba(60,40,18,0.46)'); b1.addColorStop(0.35, 'rgba(60,40,18,0.13)'); b1.addColorStop(1, 'rgba(60,40,18,0)'); g.fillStyle = b1; g.fillRect(0, 0, pc.width, pc.height);
    const fora = pc.width - lombada, b2 = g.createLinearGradient(fora, 0, fora - sent * 70, 0); b2.addColorStop(0, 'rgba(90,62,30,0.22)'); b2.addColorStop(1, 'rgba(90,62,30,0)'); g.fillStyle = b2; g.fillRect(0, 0, pc.width, pc.height);
    return pc;
  }
  async carregar() {
    if (this.def.alfabeto === 'lapis') this.lapis = await carregarLapis();
    const lista = [];
    for (const e of this.espalhos) for (const lado of ['esq', 'dir']) for (const b of e[lado]?.blocos || []) if (b.tipo === 'imagem') lista.push(b);
    await Promise.all(lista.map((b) => new Promise((ok, erro) => { const i = new Image(); i.onload = () => { this.imgs.set(b.arquivo, graduar(i, b.grade)); ok(); }; i.onerror = erro; i.src = '/midia?p=' + encodeURIComponent(b.arquivo); })));
    this.layout = this.espalhos.map((e) => ({ esq: this._diagramar(e.esq || {}, 'esq'), dir: this._diagramar(e.dir || {}, 'dir') }));
    // lápis com hora ({tipo: 'mao', t, dur}): só aparece quando a voz chega nele, escrito palavra por palavra
    this.marcas = [...this.marcas];
    this.layout.forEach((pp, e) => { for (const lado of ['esq', 'dir']) {
      const grupos = new Map(); for (const op of pp[lado].ops) if (op.tardio) { if (!grupos.has(op.tardio)) grupos.set(op.tardio, []); grupos.get(op.tardio).push(op); }
      for (const [td, ops] of grupos) this.marcas.push({ tipo: 'maoTardio', espalho: e, lado, t: td.t, dur: td.dur, ops });
    } });
    // apaga {lapis: true} passa por cima do lápis e das notas: vai para o fim da lista. Marca de imagem que não existe para aqui, antes do primeiro quadro
    this.marcas = [...this.marcas.filter((k) => !k.lapis), ...this.marcas.filter((k) => k.lapis)];
    for (const k of this.marcas) if (k.imagem !== undefined) this.imagem(k.espalho ?? 0, k.lado ?? 'dir', k.imagem);
  }
  _diagramar(pg, lado) {
    const x0 = lado === 'dir' ? 130 : 100, x1 = lado === 'dir' ? PW - 100 : PW - 130, larg = x1 - x0, meio = (x0 + x1) / 2;
    let nMao = 0; const ops = [], palavras = [], fim = (s, tam, peso = '', ital = false) => `${ital ? 'italic ' : ''}${peso} ${tam}px ${this.fonte}`.trim();
    const m = this.med;
    let y = pg.topo ?? 190;
    if (pg.cabecalho) ops.push({ tipo: 'txt', t: pg.cabecalho, x: meio, y: 120, font: fim('', 21, '', true), al: 'center', ap: 0.72 });
    if (pg.folio) ops.push({ tipo: 'txt', t: String(pg.folio), x: meio, y: PH - 80, font: fim('', 24), al: 'center', ap: 0.8 });
    // texto corrido justificado; cada palavra guarda o seu lugar
    const corrido = (texto, { tam = CORPO, entre = ENTRE, ital = false, peso = '', recuo = 52, x: xi = x0, l = larg } = {}) => {
      const font = fim('', tam, peso, ital); m.font = font; const esp = m.measureText(' ').width;
      for (const par of [].concat(texto)) {
        const toks = par.split(/\s+/).filter(Boolean); let linha = [], w = 0, primeira = true;
        const fecha = (ultima) => {
          const rec = primeira ? recuo : 0, sobra = l - rec - w - esp * (linha.length - 1), extra = this.justifica !== false && !ultima && linha.length > 1 ? sobra / (linha.length - 1) : 0;
          let x = xi + rec;
          for (const q of linha) { const op = { tipo: 'pal', t: q.t, x, y, w: q.w, font, tam }; ops.push(op); palavras.push(op); x += q.w + esp + extra; }
          y += entre; primeira = false; linha = []; w = 0;
        };
        for (const t of toks) { const wt = m.measureText(t).width, rec = primeira ? recuo : 0; if (linha.length && w + wt + esp * linha.length > l - rec) fecha(false); linha.push({ t, w: wt }); w += wt; }
        fecha(true); y += entre * 0.26;
      }
    };
    for (const b of pg.blocos || []) {
      if (b.tipo === 'texto') corrido(b.texto, b);
      else if (b.tipo === 'capitulo') { ops.push({ tipo: 'txt', t: b.texto, x: meio, y: y + 20, font: fim('', b.tam ?? 58, 'bold'), al: 'center' }); y += (b.tam ?? 58) + 34; if (b.sub) { ops.push({ tipo: 'txt', t: b.sub, x: meio, y: y + 8, font: fim('', 30, '', true), al: 'center', ap: 0.8 }); y += 54; } ops.push({ tipo: 'vinheta', x: meio, y: y + 8 }); y += 66; }
      else if (b.tipo === 'citacao') { corrido(b.texto, { tam: b.tam ?? 34, entre: b.entre ?? 50, ital: true, recuo: 0, x: x0 + 44, l: larg - 88 }); if (b.fonte) { ops.push({ tipo: 'txt', t: b.fonte, x: x1 - 44, y, font: fim('', 25), al: 'right', ap: 0.78 }); y += 54; } y += 14; }
      else if (b.tipo === 'numero') { ops.push({ tipo: 'txt', t: b.texto, x: meio, y: y + (b.tam ?? 150) * 0.72, font: fim('', b.tam ?? 150, 'bold'), al: 'center' }); y += (b.tam ?? 150) * 0.94; if (b.sub) { ops.push({ tipo: 'txt', t: b.sub, x: meio, y: y + 14, font: fim('', 32), al: 'center', ap: 0.86 }); y += 62; } y += 16; }
      else if (b.tipo === 'imagem') {
        const cv = this.imgs.get(b.arquivo), w = b.largura ?? larg, h = w * cv.height / cv.width, x = b.pos ? b.pos[0] : meio - w / 2, yy = b.pos ? b.pos[1] : y;
        m.font = fim('', 24, '', true); const op = { tipo: 'img', cv, x, y: yy, w, h, id: b.id, leg: b.legenda ? 74 : 0, folga: b.legenda ? Math.max(0, (m.measureText(b.legenda).width - w) / 2) + 6 : 0 }; ops.push(op);
        let yl = yy + h + 34;
        if (b.legenda) { ops.push({ tipo: 'txt', t: b.legenda, x: x + w / 2, y: yl, font: fim('', 24, '', true), al: 'center', ap: 0.84 }); yl += 40; }
        if (!b.pos) y = yl + 24;
      } else if (b.tipo === 'mao') {
        // lápis vermelho na página: cada palavra é uma op como as impressas, na letra de mão e na cor do lápis
        const tam = b.tam ?? 64, font = `${tam}px ${this.mao}`; m.font = font; const esp = this.lapis ? tam * 0.3 : m.measureText(' ').width, x0m = b.x ?? x0 + 20;
        const td = b.t != null ? { t: b.t, dur: b.dur ?? 1.6 } : null;
        for (const lin of [].concat(b.texto)) { let x = x0m; for (const t of lin.split(' ')) { const semL = 1 + nMao++, lap = this.lapis ? palavraLapis(this.lapis, t, tam, b.cor || '#bf2a1c', semL) : null, w = lap ? lap.w - 2 * lap.margem : m.measureText(t).width; const op = { tipo: 'pal', t, x, y: y + tam * 0.8, w, font, tam, cor: b.cor || '#c21f12', mao: true, tardio: td, lap, semL }; ops.push(op); palavras.push(op); x += w + esp; } y += tam * 1.15; }
        y += 18;
      } else if (b.tipo === 'espaco') y += b.alto ?? 40;
      else if (b.tipo === 'vinheta') { ops.push({ tipo: 'vinheta', x: meio, y: y + 10 }); y += 70; }
    }
    return { ops, palavras, lado };
  }
  // onde está a palavra (e a frase em volta) numa página
  achar(e, lado, palavra, frase) {
    const { palavras } = this.layout[e][lado];
    const limpa = (s) => s.replace(/[.,;:!?"“”()—]/g, '');
    let i0 = 0, n = 0;
    if (frase) {
      const f = frase.split(/\s+/).map(limpa);
      for (let i = 0; i <= palavras.length - f.length; i++) if (f.every((p, k) => limpa(palavras[i + k].t) === p)) { i0 = i; n = f.length; break; }
    }
    const trecho = n ? palavras.slice(i0, i0 + n) : palavras;
    const alvo = trecho.find((p) => limpa(p.t) === limpa(palavra)) || trecho.find((p) => p.t.includes(palavra));
    if (!alvo) throw new Error(`palavra "${palavra}" não está na página ${e}/${lado}`);
    const fr = n ? trecho : [alvo];
    return { alvo, frase: fr, segs: this._segs(fr) };
  }
  _segs(lista) {
    const segs = []; for (const p of lista) { const s = segs[segs.length - 1]; if (s && s.y === p.y) s.x1 = p.x + p.w; else segs.push({ x0: p.x, x1: p.x + p.w, y: p.y, tam: p.tam }); }
    return segs;
  }
  _segsFrase(e, lado, frase) { const { palavras } = this.layout[e][lado]; const f = frase.split(/\s+/); for (let i = 0; i <= palavras.length - f.length; i++) if (f.every((p, k) => palavras[i + k].t === p)) return this._segs(palavras.slice(i, i + f.length)); throw new Error(`frase "${frase}" não está na página ${e}/${lado}`); }
  imagem(e, lado, id) { const op = this.layout[e][lado].ops.find((o) => o.tipo === 'img' && (id === undefined || o.id === id)); if (!op) throw new Error(`sem imagem${id === undefined ? '' : ' ' + id} em ${e}/${lado}`); return op; }
  // desenha a página em g, em unidades de página (origem no canto da folha). alfa(op) deixa a abertura apagar o texto em volta.
  pintarTexto(g, e, lado, alfa = null, pular = null) {
    const { ops } = this.layout[e][lado];
    g.fillStyle = this.tinta; g.strokeStyle = this.tinta; g.textBaseline = 'alphabetic';
    let fAtual = '';
    for (const op of ops) {
      if ((pular && pular(op)) || op.tardio) continue;
      const a = (alfa ? alfa(op) : 1) * (op.ap ?? 1); if (a <= 0.003) continue;
      g.globalAlpha = a;
      if (op.lap) this._lapis(g, op);
      else if (op.tipo === 'pal' || op.tipo === 'txt') { if (op.font !== fAtual) { g.font = op.font; fAtual = op.font; } g.textAlign = op.al || 'left'; if (op.cor) g.fillStyle = op.cor; g.fillText(op.t, op.x, op.y); if (op.cor) g.fillStyle = this.tinta; }
      else if (op.tipo === 'img') { g.drawImage(op.cv, op.x, op.y, op.w, op.h); g.lineWidth = 1.6; g.strokeRect(op.x, op.y, op.w, op.h); }
      else if (op.tipo === 'vinheta') { g.lineWidth = 1.6; g.beginPath(); g.moveTo(op.x - 92, op.y); g.lineTo(op.x - 16, op.y); g.moveTo(op.x + 16, op.y); g.lineTo(op.x + 92, op.y); g.stroke(); g.beginPath(); g.ellipse(op.x, op.y, 7, 7, 0, 0, 6.283); g.stroke(); }
    }
    g.globalAlpha = 1;
  }
  // devolve o papel da folha, com a sombra da lombada, por cima de um retângulo da página
  _repor(g, lado, x, y, w, h, a) { const p = lado === 'dir' ? this.papelD : this.papelE, kx = p.width / PW, ky = p.height / PH; g.save(); g.globalAlpha = a; g.drawImage(p, x * kx, y * ky, w * kx, h * ky, x, y, w, h); g.restore(); }
  _linhas(g, e, lado, q, volta, alfa) {
    const ops = this.layout[e][lado].ops, ys = [...new Set(ops.filter((o) => o.tipo === 'pal' || o.tipo === 'txt').map((o) => Math.round(o.y)))].sort((a, b) => a - b), xs = ops.filter((o) => o.tipo === 'pal'), n = ys.length;
    if (!n) { this._repor(g, lado, 0, 0, PW, PH, alfa * (volta ? 1 - q : q)); return; }     // só imagem: não há linha, a página faz a passagem inteira
    const x0 = xs.length ? Math.min(...xs.map((o) => o.x)) - 8 : 100, x1 = xs.length ? Math.max(...xs.map((o) => o.x + o.w)) + 8 : PW - 100;
    ys.forEach((y, i) => {
      const u = Math.min(1, Math.max(0, q * n - i)), a = i ? ys[i - 1] + 12 : 0, b = i < n - 1 ? y + 12 : PH, X = x0 + (x1 - x0) * u;
      if (volta) { if (u < 1) this._repor(g, lado, u > 0 ? X : 0, a, PW - (u > 0 ? X : 0), b - a, alfa); }
      else if (u > 0) this._repor(g, lado, u >= 1 ? 0 : x0, a, u >= 1 ? PW : X - x0, b - a, alfa);
    });
  }
  // ordem do traço: a tinta vira grade de células, e uma pena anda por ela, seguindo a linha em frente e voltando às bifurcações
  _traco(op, comeca = [0.5, 0.42]) {
    const chave = comeca.join(','); (op._trs ||= new Map()); if (op._trs.has(chave)) return op._trs.get(chave);
    const es = Math.min(1, 1500 / Math.max(op.cv.width, op.cv.height)), w = Math.max(8, Math.round(op.cv.width * es)), h = Math.max(8, Math.round(op.cv.height * es));
    const fonte = document.createElement('canvas'); fonte.width = w; fonte.height = h; const gf = fonte.getContext('2d', { willReadFrequently: true }); gf.drawImage(op.cv, 0, 0, w, h);
    const id = gf.getImageData(0, 0, w, h), d = id.data, L = new Uint8Array(w * h), hist = new Float64Array(256);
    for (let i = 0; i < w * h; i++) { L[i] = Math.round(0.299 * d[i * 4] + 0.587 * d[i * 4 + 1] + 0.114 * d[i * 4 + 2]); hist[L[i]]++; }
    // limiar de Otsu
    let tot = 0, sB = 0, wB = 0, melhor = 0, lim = 128; for (let i = 0; i < 256; i++) tot += i * hist[i];
    for (let i = 0; i < 256; i++) { wB += hist[i]; if (!wB) continue; const wF = w * h - wB; if (!wF) break; sB += i * hist[i]; const mB = sB / wB, mF = (tot - sB) / wF, v = wB * wF * (mB - mF) ** 2; if (v > melhor) { melhor = v; lim = i; } }
    const C = 4, gw = Math.ceil(w / C), gh = Math.ceil(h / C), tem = new Uint8Array(gw * gh), ordem = new Int32Array(gw * gh).fill(-1), alfaT = gf.createImageData(w, h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = y * w + x, tinta = Math.min(1, Math.max(0, (lim + 24 - L[i]) / 48)); if (tinta > 0.5) tem[(y >> 2) * gw + (x >> 2)] = 1; alfaT.data[i * 4 + 3] = tinta * 255; }
    const viz = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]]; let n = 0;
    // a pena começa no ponto pedido (por padrão, o meio do desenho) e vai para fora: a moldura fica para o fim, não para o começo
    const [cu, cv] = comeca, inicios = []; for (let i = 0; i < gw * gh; i++) if (tem[i]) inicios.push(i);
    const dist = (i) => ((i % gw) / gw - cu) ** 2 + (Math.floor(i / gw) / gh - cv) ** 2; inicios.sort((p, q) => dist(p) - dist(q) || p - q);
    for (const s0 of inicios) {
      if (ordem[s0] >= 0) continue;
      const pilha = [[s0, 0, 1]];
      while (pilha.length) {
        let [c, dx, dy] = pilha.pop(); if (ordem[c] >= 0) continue;
        for (;;) {
          ordem[c] = n++; const x = c % gw, y = (c - x) / gw; let cand = [];
          for (const [ax, ay] of viz) { const nx = x + ax, ny = y + ay; if (nx < 0 || ny < 0 || nx >= gw || ny >= gh) continue; const q = ny * gw + nx; if (tem[q] && ordem[q] < 0) cand.push({ q, ax, ay, v: ax * dx + ay * dy }); }
          if (!cand.length) break;
          cand.sort((a, b) => b.v - a.v); for (let i = cand.length - 1; i > 0; i--) pilha.push([cand[i].q, cand[i].ax, cand[i].ay]);
          c = cand[0].q; dx = cand[0].ax; dy = cand[0].ay;
        }
      }
    }
    const cvA = document.createElement('canvas'); cvA.width = w; cvA.height = h; cvA.getContext('2d').putImageData(alfaT, 0, 0);
    const mas = document.createElement('canvas'); mas.width = gw; mas.height = gh; const gm = mas.getContext('2d'), tmp = document.createElement('canvas'); tmp.width = w; tmp.height = h;
    const T = { n, gw, gh, ordem, mas, gm, im: gm.createImageData(gw, gh), tmp, gt: tmp.getContext('2d'), cvA, cv: fonte, w, h }; op._trs.set(chave, T); return T;
  }
  _revelar(T, q) {
    const lim = q * T.n, a = T.im.data; for (let i = 0; i < T.ordem.length; i++) a[i * 4 + 3] = T.ordem[i] >= 0 && T.ordem[i] < lim ? 255 : 0;
    T.gm.putImageData(T.im, 0, 0); const g = T.gt; g.globalCompositeOperation = 'copy'; g.imageSmoothingEnabled = false; g.drawImage(T.mas, 0, 0, T.w, T.h); g.imageSmoothingEnabled = true;
    g.globalCompositeOperation = 'source-in'; g.drawImage(T.cv, 0, 0); g.globalCompositeOperation = 'destination-in'; g.drawImage(T.cvA, 0, 0); g.globalCompositeOperation = 'source-over';
  }
  _lapis(g, op) { g.imageSmoothingQuality = 'high'; g.drawImage(op.lap.cv, op.x - op.lap.margem, op.y - op.lap.asc, op.lap.w, op.lap.h); }
  // caneta por cima: grifo marca-texto, círculo, risco e nota à mão, cada um se desenhando no próprio tempo
  pintarMarcas(g, e, lado, t, alfa = 1) {
    // em cada imagem vale só a última marca que já começou: apaga e depois desenha funciona, e a imagem não pisca entre uma e outra
    const vale = new Map();
    for (const k of this.marcas) if (k.imagem !== undefined && (k.espalho ?? 0) === e && (k.lado ?? 'dir') === lado) { const a = vale.get(k.imagem); if (!a || (k.t <= t && k.t >= a.t) || (a.t > t && k.t < a.t)) vale.set(k.imagem, k); }
    for (const k of this.marcas) {
      if ((k.espalho ?? 0) !== e || (k.lado ?? 'dir') !== lado) continue;
      if (k.imagem !== undefined && vale.get(k.imagem) !== k) continue;
      const q = suave((t - k.t) / (k.dur ?? 0.8)); if (q <= 0 && !(k.tipo === 'apaga' && k.sentido === -1) && !(k.tipo === 'desenha' && k.sentido !== -1)) continue;
      const cor = k.cor || (k.tipo === 'grifo' ? '#ffd52e' : '#c21f12');
      g.save(); g.globalAlpha = alfa;
      if (k.tipo === 'grifo') {
        g.globalCompositeOperation = 'multiply'; g.fillStyle = cor;
        const segs = this._segsFrase(e, lado, k.frase), tot = segs.reduce((s, a) => s + a.x1 - a.x0, 0); let ja = 0;
        for (const s of segs) { const w = Math.max(0, Math.min(s.x1 - s.x0, q * tot - ja)); ja += s.x1 - s.x0; if (w > 0) { g.beginPath(); g.moveTo(s.x0 - 6, s.y + 9); g.lineTo(s.x0 - 3, s.y - s.tam * 0.8); g.lineTo(s.x0 + w + 6, s.y - s.tam * 0.84); g.lineTo(s.x0 + w + 3, s.y + 11); g.closePath(); g.fill(); } }
      } else if (k.tipo === 'risco') {
        g.strokeStyle = cor; g.lineWidth = k.grossura ?? 5; g.lineCap = 'round';
        const segs = this._segsFrase(e, lado, k.frase), tot = segs.reduce((s, a) => s + a.x1 - a.x0, 0); let ja = 0;
        for (const s of segs) { const w = Math.max(0, Math.min(s.x1 - s.x0, q * tot - ja)); ja += s.x1 - s.x0; if (w > 0) { g.beginPath(); g.moveTo(s.x0 - 6, s.y - s.tam * 0.28); g.quadraticCurveTo(s.x0 + w * 0.5, s.y - s.tam * 0.38, s.x0 + w + 6, s.y - s.tam * 0.24); g.stroke(); } }
      } else if (k.tipo === 'circulo') {
        const segs = this._segsFrase(e, lado, k.frase), s = segs[0], cx = (s.x0 + s.x1) / 2, cy = s.y - s.tam * 0.3, rx = (s.x1 - s.x0) / 2 + 24, ry = s.tam * 0.92;
        g.strokeStyle = cor; g.lineWidth = k.grossura ?? 5; g.lineCap = 'round'; g.beginPath();
        for (let i = 0; i <= 90 * q; i++) { const a = -2.2 + (i / 90) * 6.283 * 1.08, tr = 1 + 0.05 * Math.sin(a * 3 + 1) + (i / 90) * 0.05; const x = cx + Math.cos(a) * rx * tr, y = cy + Math.sin(a) * ry * tr; i ? g.lineTo(x, y) : g.moveTo(x, y); }
        g.stroke();
      } else if (k.tipo === 'apaga') {
        // o texto some da página: o papel cobre tudo, menos a frase que fica ({fica}); depois, a própria frase pode sumir ({tudo: true})
        // {imagem: id}: só aquele desenho e a legenda dele. {linhas: true}: uma linha por vez, da esquerda para a direita
        const qq = k.sentido === -1 ? 1 - q : q;
        if (k.imagem !== undefined) { const o = this.imagem(e, lado, k.imagem); this._repor(g, lado, o.x - 5, o.y - 5, o.w + 10, o.h + 10, alfa * qq); if (o.leg) this._repor(g, lado, o.x - o.folga, o.y + o.h + 5, o.w + 2 * o.folga, o.leg, alfa * qq); g.restore(); continue; }
        if (k.linhas) { this._linhas(g, e, lado, q, k.sentido === -1, alfa); g.restore(); continue; }
        g.globalAlpha = alfa * qq; g.fillStyle = this.papel; g.fillRect(0, 0, PW, PH);
        if (k.fica) { g.globalAlpha = alfa; for (const o of this.layout[e][lado].ops) if (o.tipo === 'pal' && k.fica.split(' ').includes(o.t.replace(/[.,;:!?]/g, ''))) { if (o.lap) { this._lapis(g, o); continue; } g.font = o.font; g.textAlign = 'left'; g.textBaseline = 'alphabetic'; g.fillStyle = this.tinta; g.fillText(o.t, o.x, o.y); } }
      } else if (k.tipo === 'desenha') {
        // o desenho se faz traço a traço pela linha da tinta; {sentido: -1} desfaz na ordem contrária
        const o = this.imagem(e, lado, k.imagem), qq = k.sentido === -1 ? 1 - q : q, fundo = suave((qq - (k.fundo ?? 0.92)) / (1 - (k.fundo ?? 0.92)));
        if (qq >= 1) { g.restore(); continue; }
        this._repor(g, lado, o.x - 5, o.y - 5, o.w + 10, o.h + 10, alfa);
        if (o.leg && !k.legenda) this._repor(g, lado, o.x - o.folga, o.y + o.h + 5, o.w + 2 * o.folga, o.leg, alfa * (1 - fundo));     // a legenda volta com o fundo; {legenda: true} a deixa na página o tempo todo
        const T = this._traco(o, k.comeca); this._revelar(T, Math.min(1, qq / (k.fundo ?? 0.92)));
        g.globalAlpha = alfa; g.imageSmoothingQuality = 'high'; g.drawImage(T.tmp, o.x, o.y, o.w, o.h);
        if (fundo > 0) { g.globalAlpha = alfa * fundo; g.drawImage(o.cv, o.x, o.y, o.w, o.h); g.strokeStyle = this.tinta; g.lineWidth = 1.6; g.strokeRect(o.x, o.y, o.w, o.h); }
      } else if (k.tipo === 'maoTardio') {
        const tot = k.ops.reduce((a, o) => a + o.w, 0); let ja = 0;
        for (const o of k.ops) { const w = Math.max(0, Math.min(o.w, q * tot - ja)); ja += o.w; if (w <= 0) break;
          g.save(); g.beginPath(); g.rect(o.x - 4, o.y - o.tam * 1.1, w + 6, o.tam * 1.6); g.clip(); if (o.lap) this._lapis(g, o); else { g.font = o.font; g.textAlign = 'left'; g.textBaseline = 'alphabetic'; g.fillStyle = o.cor; g.fillText(o.t, o.x, o.y); } g.restore(); }
      } else if (k.tipo === 'nota') {
        g.fillStyle = cor; g.translate(k.pos[0], k.pos[1]); g.rotate((k.rot ?? -3) * Math.PI / 180);
        const linhas = String(k.texto).split('\n'), tam = k.tam ?? 56; g.font = `bold ${tam}px ${this.mao}`; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
        if (this.lapis) {      // palavra por palavra: nota comprida não vira um canvas gigante
          g.imageSmoothingQuality = 'high'; const lista = []; let tot = 0, sem = 7;
          linhas.forEach((l, i) => { let x = 0; for (const t of l.split(' ').filter(Boolean)) { const p = palavraLapis(this.lapis, t, tam, k.cor || '#bf2a1c', sem++), w = p.w - 2 * p.margem; lista.push({ p, x, y: i * tam * 1.12, w }); x += w + tam * 0.3; tot += w; } });
          let ja = 0; for (const { p, x, y, w } of lista) { const c = Math.max(0, Math.min(w, q * tot - ja)); ja += w; if (c <= 0) break; g.save(); g.beginPath(); g.rect(x - 6, y - tam * 1.4, c + 12, tam * 2); g.clip(); g.drawImage(p.cv, x - p.margem, y - p.asc, p.w, p.h); g.restore(); }
          g.restore(); continue;
        }
        const ws = linhas.map((l) => g.measureText(l).width), tot = ws.reduce((a, b) => a + b, 0); let ja = 0;
        linhas.forEach((l, i) => { const w = Math.max(0, Math.min(ws[i], q * tot - ja)); ja += ws[i]; if (w > 0) { g.save(); g.beginPath(); g.rect(-10, i * tam * 1.12 - tam * 1.1, w + 10, tam * 1.5); g.clip(); g.fillText(l, 0, i * tam * 1.12); g.restore(); } });
      }
      g.restore();
    }
  }
}

// --- o livro em cima da mesa ---
const L = PW / UM, A = PH / UM, ALTO = 1.05;
const perfil = (d) => 0.5 * (1 - Math.exp(-d / 0.95)) - 0.14 * (d / L) * (d / L);

export async function construirLivro(def, cena, renderer, folhas) {
  const [W, H] = cena._tamanho;
  const scene = new THREE.Scene(); scene.background = new THREE.Color('#0c0704');
  const fov = def.camera?.fov ?? 30, camera = new THREE.PerspectiveCamera(fov, W / H, 0.05, 900);
  const matP = (o = {}) => { const m = new THREE.MeshStandardMaterial({ roughness: 0.92, metalness: 0, ...o }); m.defines = { ...m.defines, SEM_COR_SOMBRA: 1 }; return m; };   // a sombra no livro é só escura, sem o matiz do mundo
  const rnd = (() => { let s = (def.semente ?? 1897) * 7 + 3; return () => { s = (s * 16807) % 2147483647; return s / 2147483647; }; })();

  // mesa de madeira escura
  const cvM = document.createElement('canvas'); cvM.width = cvM.height = 2048; const gm = cvM.getContext('2d');
  gm.fillStyle = '#3a1f10'; gm.fillRect(0, 0, 2048, 2048);
  for (let i = 0; i < 2600; i++) { gm.strokeStyle = rnd() < 0.5 ? `rgba(18,8,3,${rnd() * 0.3})` : `rgba(120,70,34,${rnd() * 0.16})`; gm.lineWidth = 0.6 + rnd() * 3.4; const y = rnd() * 2048; gm.beginPath(); gm.moveTo(0, y); gm.bezierCurveTo(680, y + (rnd() - 0.5) * 38, 1360, y + (rnd() - 0.5) * 38, 2048, y + (rnd() - 0.5) * 12); gm.stroke(); }
  for (let k = 1; k < 4; k++) { gm.fillStyle = 'rgba(8,3,1,0.7)'; gm.fillRect(0, k * 512 - 2, 2048, 4); }
  const tMesa = new THREE.CanvasTexture(cvM); tMesa.colorSpace = THREE.SRGBColorSpace; tMesa.wrapS = tMesa.wrapT = THREE.RepeatWrapping; tMesa.repeat.set(4, 4); tMesa.anisotropy = 8;
  const mesa = new THREE.Mesh(new THREE.PlaneGeometry(360, 360), matP({ map: tMesa, roughness: 0.62 })); mesa.rotation.x = -Math.PI / 2; mesa.receiveShadow = true; scene.add(mesa);

  // capa e lombada
  const topo = 0.2 + ALTO;
  // metade direita (capa, miolo, página) gira na lombada quando o livro fecha
  const pivo = new THREE.Group(); pivo.position.y = topo; const metadeD = new THREE.Group(); metadeD.position.y = -topo; pivo.add(metadeD); scene.add(pivo);
  const matCapa = matP({ color: '#4a1d10', roughness: 0.55 }), matFriso = matP({ color: '#caa24a', metalness: 0.6, roughness: 0.4 });
  for (const s of [-1, 1]) {
    const capa = new THREE.Mesh(new THREE.BoxGeometry(L + 0.35, 0.2, A + 0.62), matCapa); capa.position.set(s * (L + 0.35) / 2, 0.1, 0); capa.castShadow = capa.receiveShadow = true;
    const friso = new THREE.Mesh(new THREE.BoxGeometry(L + 0.37, 0.03, A + 0.66), matFriso); friso.position.set(s * (L + 0.37) / 2, 0.205, 0);
    (s > 0 ? metadeD : scene).add(capa, friso);
  }

  // miolo: as folhas vistas de lado, com o contorno da página
  const cvF = document.createElement('canvas'); cvF.width = 64; cvF.height = 256; const gf = cvF.getContext('2d'); gf.fillStyle = '#eadcb8'; gf.fillRect(0, 0, 64, 256);
  for (let y = 0; y < 256; y += 3) { gf.fillStyle = rnd() < 0.5 ? 'rgba(90,66,36,0.5)' : 'rgba(255,247,222,0.5)'; gf.fillRect(0, y, 64, 1); }
  const tF = new THREE.CanvasTexture(cvF); tF.colorSpace = THREE.SRGBColorSpace; tF.wrapS = THREE.RepeatWrapping; tF.wrapT = THREE.RepeatWrapping;
  const NS = 48;
  const miolo = (sinal) => {
    const p = [], uv = [], idx = [], base = [];
    const lados = [-A / 2, A / 2];
    lados.forEach((z, l) => { for (let i = 0; i <= NS; i++) { const d = (i / NS) * L; p.push(sinal * d, 0.2, z, sinal * d, topo, z); uv.push(d, 0, d, 4); base.push(d); } });
    const lig = (a, b, c, d, inverte) => { if (inverte) idx.push(a, c, b, b, c, d); else idx.push(a, b, c, b, d, c); };
    for (let l = 0; l < 2; l++) for (let i = 0; i < NS; i++) { const o = l * 2 * (NS + 1) + i * 2; lig(o, o + 2, o + 1, o + 3, (l === 0) === (sinal > 0)); }
    const o0 = NS * 2, o1 = 2 * (NS + 1) + NS * 2; lig(o0, o1, o0 + 1, o1 + 1, sinal < 0);
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals();
    const m = new THREE.Mesh(g, matP({ map: tF, side: THREE.DoubleSide })); m.castShadow = true; m.receiveShadow = true; (sinal > 0 ? metadeD : scene).add(m);
    return { g, dobra: (c) => { const pa = g.attributes.position; for (let l = 0; l < 2; l++) for (let i = 0; i <= NS; i++) { const k = l * 2 * (NS + 1) + i * 2 + 1; pa.setY(k, topo + c * perfil((i / NS) * L)); } pa.needsUpdate = true; } };
  };
  const miolos = [miolo(-1), miolo(1)];

  // páginas: textura desenhada uma vez (papel + texto) e a caneta por cima, só quando muda
  const TEX_W = TEX_W0 * Math.max(1, Math.round(Math.min(...cena._tamanho) / 1080));
  const texH = Math.round(TEX_W * PH / PW), kT = TEX_W / PW;
  const paginas = new Map();
  const pagina = (e, lado) => {
    const id = e + lado; if (paginas.has(id)) return paginas.get(id);
    const base = document.createElement('canvas'); base.width = TEX_W; base.height = texH; const gb = base.getContext('2d');
    gb.drawImage(lado === 'dir' ? folhas.papelD : folhas.papelE, 0, 0, TEX_W, texH); gb.setTransform(kT, 0, 0, kT, 0, 0); folhas.pintarTexto(gb, e, lado);
    const cv = document.createElement('canvas'); cv.width = TEX_W; cv.height = texH; const g = cv.getContext('2d');
    g.drawImage(base, 0, 0);
    const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = renderer.capabilities.getMaxAnisotropy(); tex.generateMipmaps = true; tex.minFilter = THREE.LinearMipmapLinearFilter;
    const marcas = folhas.marcas.filter((k) => (k.espalho ?? 0) === e && (k.lado ?? 'dir') === lado);
    const pg = { tex, g, base, marcas, ult: -2 };
    pg.atualizar = (t) => {
      // chave: quantas marcas estão acabadas e se alguma está no meio do desenho
      let ch = 0, viva = false; for (const k of marcas) { const q = (t - k.t) / (k.dur ?? 0.8); if (q >= 1) ch++; else if (q > 0) viva = true; }
      if (!viva && ch === pg.ult) return; pg.ult = viva ? -1 : ch;
      g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(base, 0, 0); g.setTransform(kT, 0, 0, kT, 0, 0); folhas.pintarMarcas(g, e, lado, t); tex.needsUpdate = true;
    };
    paginas.set(id, pg); return pg;
  };
  const folhaGeo = (sinal) => { const g = new THREE.PlaneGeometry(L, A, NS, 1); g.rotateX(-Math.PI / 2); g.translate(sinal * L / 2, 0, 0); return g; };
  const geoE = folhaGeo(-1), geoD = folhaGeo(1);
  // a página puxa um nível de mipmap mais fino: o texto fica preto como no zoom 2D, sem o cinza da textura reduzida
  const comViés = (m) => { m.onBeforeCompile = (sh) => { sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', THREE.ShaderChunk.map_fragment.replace('texture2D( map, vMapUv )', 'texture2D( map, vMapUv, -0.9 )')); }; return m; };
  const matPag = (l) => comViés(matP({ roughness: 0.96, side: THREE.DoubleSide }));
  const mE = new THREE.Mesh(geoE, matPag()), mD = new THREE.Mesh(geoD, matPag()); mE.receiveShadow = mD.receiveShadow = true; scene.add(mE); metadeD.add(mD);
  // a folha que vira: frente é a página direita do espalho atual, verso é a esquerda do seguinte
  const geoV = new THREE.PlaneGeometry(L, A, NS, 1); geoV.rotateX(-Math.PI / 2); geoV.translate(L / 2, 0, 0);
  const geoVt = geoV.clone(); { const u = geoVt.attributes.uv; for (let i = 0; i < u.count; i++) u.setX(i, 1 - u.getX(i)); geoVt.setAttribute('position', geoV.attributes.position); geoVt.setAttribute('normal', geoV.attributes.normal); geoVt.setIndex(geoV.index); }
  const mV = new THREE.Mesh(geoV, comViés(matP({ roughness: 0.96, side: THREE.FrontSide, emissive: '#ffffff', emissiveIntensity: 0 }))), mVt = new THREE.Mesh(geoVt, comViés(matP({ roughness: 0.96, side: THREE.BackSide, emissive: '#ffffff', emissiveIntensity: 0 })));
  mV.castShadow = mVt.castShadow = true; mV.receiveShadow = mVt.receiveShadow = true; scene.add(mV, mVt);

  const dobrar = (g, sinal, c) => { const p = g.attributes.position; for (let i = 0; i < p.count; i++) p.setY(i, topo + 0.01 + c * perfil(Math.abs(p.getX(i)))); p.needsUpdate = true; g.computeVertexNormals(); };

  // lápis vermelho e cartuchos em cima da mesa
  let lapis = null;
  {
    const gr = new THREE.Group();
    const corpo = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.14, 7.2, 6), matP({ color: '#b01f14', roughness: 0.45 }));
    const ponta = new THREE.Mesh(new THREE.ConeGeometry(0.14, 0.5, 6), matP({ color: '#d9b98a' })); ponta.position.y = 3.85;
    const grafite = new THREE.Mesh(new THREE.ConeGeometry(0.05, 0.18, 6), matP({ color: '#a51a10' })); grafite.position.y = 4.02;
    gr.add(corpo, ponta, grafite); gr.rotation.set(Math.PI / 2, 0, -1.25); gr.position.set(L + 4.2, 0.15, 3.4); lapis = gr; gr.traverse((o) => { if (o.isMesh) o.castShadow = o.receiveShadow = true; }); scene.add(gr);
    if (def.cartuchos !== false) for (let i = 0; i < 4; i++) {
      const c = new THREE.Group(), lat = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.15, 0.82, 12), matP({ color: '#c9a144', metalness: 0.75, roughness: 0.34 })), bala = new THREE.Mesh(new THREE.SphereGeometry(0.115, 12, 8), matP({ color: '#6c6660', metalness: 0.5, roughness: 0.5 })); bala.position.y = 0.44; bala.scale.y = 1.7;
      c.add(lat, bala); c.rotation.set(Math.PI / 2, 0, rnd() * 6.28); c.position.set(-L - 3.5 - rnd() * 2.2, 0.15, -3.4 + i * 1.3 + rnd() * 0.6); c.traverse((o) => { if (o.isMesh) o.castShadow = o.receiveShadow = true; }); scene.add(c);
    }
  }

  // luz: uma janela quente de um lado, um rebatimento frio do outro
  const sol = new THREE.DirectionalLight(def.luzCor || '#ffe6c4', def.luz ?? 2.5); sol.position.set(-18, 34, -14); sol.target.position.set(0, 0, 0); sol.castShadow = true; sol.shadow.mapSize.set(4096, 4096);
  const sc = sol.shadow.camera; sc.left = sc.bottom = -34; sc.right = sc.top = 34; sc.near = 1; sc.far = 110; sol.shadow.bias = -0.0004; sol.shadow.normalBias = 0.02; sol.shadow.radius = 5; sol.shadow.blurSamples = 16;
  const hemi = new THREE.HemisphereLight(def.rebateCor || '#efe2cc', '#6a4a2a', def.rebate ?? 1.09); scene.add(sol, sol.target, hemi);
  const iSol = sol.intensity, iHemi = hemi.intensity;
  const branco = new THREE.Color('#ffffff'), corSol = sol.color.clone(), corCeu = hemi.color.clone(), corChaoL = hemi.groundColor.clone();

  // câmera: chave comum ({pos, alvo}) ou de cima ({cabeca: {z, cx, cy}} em px por unidade de página e centro na página)
  const distPara = (z) => (H / (z * UM)) / 2 / Math.tan(THREE.MathUtils.degToRad(fov) / 2);
  const escalaZ = Math.min(W, H) / 1080;   // z das chaves na medida de 1080p: a prévia pequena enquadra igual à final
  const chave = (k) => {
    if (!k.cabeca) return k;
    let { z = 0.9, cx = 0, cy = PH / 2, foto } = k.cabeca;
    z *= escalaZ;
    if (foto) { const [e, lado, id] = foto, op = folhas.imagem(e, lado, id); z = Math.max(W / op.w, H / op.h) * (k.cabeca.enche ?? 1 / 0.84); cx = (lado === 'esq' ? op.x - PW : op.x) + op.w / 2; cy = op.y + op.h / 2; }
    const X = cx / UM, Z = (cy - PH / 2) / UM;
    return { ...k, pos: [X, topo + distPara(z), Z], alvo: [X, topo, Z] };
  };
  const cam = { ...def.camera, chaves: def.camera.chaves.map(chave) };
  let caminho = caminhoCamera(cam, def.duracao ?? cena.duracao), costura = null;
  const viradas = def.viradas || [];
  const up = new THREE.Vector3(), dir = new THREE.Vector3();
  const rt = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, samples: 4 });
  const uQ = { t3: { value: rt.texture }, t2: { value: null }, m: { value: 0 }, vinheta: { value: def.vinheta ?? 0.55 }, res: { value: new THREE.Vector2(W, H) }, semente: { value: 0 } };
  const cenaQ = new THREE.Scene(), camQ = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  cenaQ.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ uniforms: uQ, vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: comHash(`uniform sampler2D t3, t2; uniform float m, vinheta, semente; varying vec2 vUv;
      vec3 srgb(vec3 c){ c = max(c, 0.0); return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }
      float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233)) + semente) * 43758.5453); }
      void main(){ vec3 c = srgb(texture2D(t3, vUv).rgb);
        vec2 d = (vUv - 0.5) * vec2(1.78, 1.0); c *= mix(1.0, smoothstep(1.2, 0.3, length(d)), vinheta * (1.0 - m));
        c += (h(vUv * 931.0) - 0.5) * 0.012;
        if (m > 0.0) c = mix(c, texture2D(t2, vUv).rgb, m);
        gl_FragColor = vec4(c, 1.0); }`, cena) })));

  return {
    // a última chave vira o ponto em que o zoom 2D está naquele instante; dali em diante a câmera anda junto com ele
    seguirPose: (de, pose) => {
      const naPose = (t) => { const p = pose(t), X = p.cx / UM, Z = (p.cy - PH / 2) / UM; return { pos: [X, topo + distPara(p.z), Z], alvo: [X, topo, Z] }; };
      cam.chaves[cam.chaves.length - 1] = { t: cam.chaves[cam.chaves.length - 1].t, ...naPose(de) };
      caminho = caminhoCamera(cam, def.duracao ?? cena.duracao);
      // a aproximação: antes da costura o caminho do livro se funde aos poucos com o zoom, e a velocidade já chega igual
      // nunca antes da penúltima chave: o começo da cena (foto cheia na fusão) tem de ficar parado no lugar
      const ch2 = cam.chaves[cam.chaves.length - 2]; costura = { de, naPose, aprox: Math.min(def.aproxima ?? 1.8, Math.max(0.5, de - (ch2 ? ch2.t : 0))) };
    },
    // desenha o livro no tempo t; com tela2d, mistura m por cima (a costura com o zoom vetorial)
    render: (t, tela2d = null, m = 0) => {
      // qual espalho está aberto e se há uma folha no ar
      let e = def.inicio ?? 0, vira = null;
      for (const v of viradas) { if (t >= v.t + (v.dur ?? 1.4)) e += v.sentido ?? 1; else if (t >= v.t) { vira = v; break; } }
      const c = curva(def.curva, t, 1);
      // perto do zoom vetorial a luz fica neutra e a página fica igual à do 2D (mesma cor, sem vinheta)
      sol.color.copy(branco).lerp(corSol, c); hemi.color.copy(branco).lerp(corCeu, c); hemi.groundColor.copy(branco).lerp(corChaoL, c); uQ.vinheta.value = (def.vinheta ?? 0.55) * c;
      { const kz = 1 + 0.062 * (1 - c); sol.intensity = iSol * kz; hemi.intensity = iHemi * kz; }   // sem degrau de papel contra o zoom 2D
      dobrar(geoE, -1, c); dobrar(geoD, 1, c); miolos.forEach((mi) => mi.dobra(c));
      const usar = (malha, pg) => { pg.atualizar(t); if (malha.material.map !== pg.tex) { malha.material.map = pg.tex; if (malha === mV || malha === mVt) malha.material.emissiveMap = pg.tex; malha.material.needsUpdate = true; } };
      if (vira) {
        const prox = e + (vira.sentido ?? 1), [a, b] = (vira.sentido ?? 1) > 0 ? [e, prox] : [prox, e];
        usar(mE, pagina((vira.sentido ?? 1) > 0 ? e : prox, 'esq')); usar(mD, pagina((vira.sentido ?? 1) > 0 ? prox : e, 'dir'));
        usar(mV, pagina(a, 'dir')); usar(mVt, pagina(b, 'esq'));
        let p = suave((t - vira.t) / (vira.dur ?? 1.4)); if ((vira.sentido ?? 1) < 0) p = 1 - p;
        mV.material.emissiveIntensity = mVt.material.emissiveIntensity = 0.4 * Math.sin(Math.PI * p);   // a folha de pé contra a luz não vira cinza chapado: o papel segue claro
        const pa = geoV.attributes.position, ds = L / NS, lag = 0.38, passos = NS + 1;
        // a folha é uma curva: a parte perto da lombada gira antes, a ponta vem atrasada
        const xs = [0], ys = [0];
        for (let i = 1; i < passos; i++) { const sN = (i - 0.5) / NS, th = Math.PI * suave(p * (1 + lag) - lag * sN); xs[i] = xs[i - 1] + ds * Math.cos(th); ys[i] = ys[i - 1] + ds * Math.sin(th); }
        for (let i = 0; i < pa.count; i++) { const k = Math.round(((pa.getX(i) === undefined ? 0 : i % (NS + 1)))); const th = Math.PI * suave(p * (1 + lag) - lag * k / NS); pa.setXYZ(i, xs[k], topo + 0.03 + ys[k] + c * perfil(Math.abs(xs[k])) * Math.cos(th) * Math.cos(th), pa.getZ(i)); }
        pa.needsUpdate = true; geoV.computeVertexNormals(); geoVt.attributes.normal = geoV.attributes.normal; mV.visible = mVt.visible = true;
      } else { usar(mE, pagina(e, 'esq')); usar(mD, pagina(e, 'dir')); mV.visible = mVt.visible = false; }
      // fechar: a metade direita gira na lombada e o lápis vai para cima da capa
      if (def.fechar) {
        const q = suave((t - def.fechar.t) / (def.fechar.dur ?? 2.2));
        pivo.rotation.z = Math.PI * q;
        const ql = suave((t - def.fechar.t - (def.fechar.dur ?? 2.2) - 0.2) / 1.4);
        lapis.position.set(lerp(L + 4.2, -L * 0.45, ql), lerp(0.15, 2 * topo + 0.2, ql) + Math.sin(Math.PI * ql) * 1.2, lerp(3.4, 1.2, ql)); lapis.rotation.z = lerp(-1.25, -0.4, ql);
      }
      let r = caminho(t);
      if (costura && t >= costura.de - costura.aprox) {
        const k = costura.naPose(t), mx = suave((t - (costura.de - costura.aprox)) / costura.aprox);
        r = { pos: r.pos.clone().lerp(new THREE.Vector3(...k.pos), mx), alvo: r.alvo.clone().lerp(new THREE.Vector3(...k.alvo), mx) };
      }
      camera.position.copy(r.pos); dir.copy(r.alvo).sub(r.pos).normalize(); up.set(0, 1 + dir.y, dir.y); if (up.lengthSq() < 1e-6) up.set(0, 0, -1); camera.up.copy(up.normalize()); camera.lookAt(r.alvo);
      if (r.fov) { camera.fov = r.fov; camera.updateProjectionMatrix(); }
      renderer.setRenderTarget(rt); renderer.render(scene, camera);
      uQ.t2.value = tela2d; uQ.m.value = m; uQ.semente.value = (t * 60) % 97;
      renderer.setRenderTarget(null); renderer.render(cenaQ, camQ);
    },
  };
}
