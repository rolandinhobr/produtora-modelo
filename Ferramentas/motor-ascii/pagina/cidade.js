// Cidade e pedra: muro inca de pedra aparelhada, templo de placas de prata, ladeira com prédios sobre muro inca, fios e postes, bairros na encosta.
// Tudo com sorteio próprio: cena que não usa estes campos continua igual, quadro a quadro.
import * as THREE from 'three';
import { caixa, cilindro, juntar } from './boneco.js';

const rad = (g) => (g * Math.PI) / 180;
const suave = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const sorteio = (s) => () => { s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };

// Pedra lavrada poligonal: fiadas de altura variável, juntas inclinadas e linhas de fiada onduladas que dois blocos vizinhos dividem,
// então cada bloco é um polígono de 4 a 8 lados encaixado nos outros. Face facetada que estufa para fora, chanfro na junta (é ele que pega
// a luz rasante) e o fundo escuro atrás: a junta lê como uma célula escura. {pedra: [largura, altura], inclina, cores, junta, abaulado}
export const LAVRADA = ['#8f8784', '#968d89', '#9d948f', '#a59c97', '#8a827f', '#a0968f'];
const ondaDe = (r) => { const f = [0.6 + r() * 0.9, 1.7 + r() * 1.6, 3.9 + r() * 2.2], p = [r() * 6.28, r() * 6.28, r() * 6.28], a = [0.55, 0.3, 0.15]; return (x) => a[0] * Math.sin(x * f[0] + p[0]) + a[1] * Math.sin(x * f[1] + p[1]) + a[2] * Math.sin(x * f[2] + p[2]); };
export function panoLavrado(geos, M, x0, x1, y0, H, r, o = {}) {
  const [pw, ph] = o.pedra ?? [1.1, 0.62], inc = o.inclina ?? 0.07, cs = o.cores ?? LAVRADA, jt = o.junta ?? 0.05, ab = o.abaulado ?? 0.05, bz = 0.07, ti = Math.tan(inc);
  const ys = [y0]; while (ys[ys.length - 1] < y0 + H - 0.05) { const u = (ys[ys.length - 1] - y0) / H; let h = ph * (1.3 - 0.55 * u) * (0.75 + r() * 0.5); if (ys[ys.length - 1] + h * 1.45 > y0 + H) h = y0 + H - ys[ys.length - 1]; ys.push(ys[ys.length - 1] + h); }
  const nF = ys.length - 1, dobras = ys.map((_, j) => { if (j === 0 || j === nF) return []; const h = Math.min(ys[j] - ys[j - 1], ys[j + 1] - ys[j]), L = []; for (let x = x0 + pw * (0.3 + r() * 0.5); x < x1 - 0.2; x += pw * (0.5 + r() * 0.8)) L.push([x, (r() - 0.5) * h * 0.55]); return L; });
  const borda = (j) => { const D = dobras[j]; return (x) => { if (!D.length) return ys[j]; let i = 0; while (i < D.length && D[i][0] < x) i++; const a = i ? D[i - 1] : [x0, 0], b = i < D.length ? D[i] : [x1, 0], u = (x - a[0]) / Math.max(1e-6, b[0] - a[0]); return ys[j] + a[1] + (b[1] - a[1]) * Math.min(1, Math.max(0, u)); }; };
  // juntas de cada fiada: posição no pé e na cabeça (inclinada)
  const juntas = [];
  for (let j = 0; j < nF; j++) {
    const hc = ys[j + 1] - ys[j], L = [{ b: x0, t: x0 }]; let x = x0 + pw * (hc / ph) * (0.35 + r() * 0.9);
    while (x < x1 - pw * 0.4) { const w = pw * (hc / ph) * (0.7 + r() * 1.2), sl = (r() - 0.5) * hc * 0.9; L.push({ b: x - sl / 2, t: x + sl / 2 }); x += w; }
    L.push({ b: x1, t: x1 });
    const fg = Math.min(0.18, pw * (hc / ph) * 0.25);
    for (let k = 1; k < L.length - 1; k++) { const lo = Math.max(L[k - 1].b, L[k - 1].t) + fg, hi = Math.min(L[k + 1].b, L[k + 1].t) - fg; if (lo > hi) { const m = (Math.max(L[k - 1].b, L[k - 1].t) + Math.min(L[k + 1].b, L[k + 1].t)) / 2; L[k].b = L[k].t = m; continue; } L[k].b = Math.min(hi, Math.max(lo, L[k].b)); L[k].t = Math.min(hi, Math.max(lo, L[k].t)); }
    juntas.push(L);
  }
  const vA = new THREE.Vector3();
  for (let j = 0; j < nF; j++) {
    const bb = borda(j), bt = borda(j + 1), L = juntas[j], abaixo = j > 0 ? juntas[j - 1].map((q) => q.t) : [], acima = j < nF - 1 ? juntas[j + 1].map((q) => q.b) : [];
    for (let k = 0; k < L.length - 1; k++) {
      const a = L[k], b = L[k + 1], P = [];
      P.push([a.b, bb(a.b)]); for (const x of [...abaixo, ...dobras[j].map((q) => q[0])].sort((p, q) => p - q)) if (x > a.b + 0.02 && x < b.b - 0.02) P.push([x, bb(x)]); P.push([b.b, bb(b.b)]);
      const topo = [[a.t, bt(a.t)]]; for (const x of [...acima, ...dobras[j + 1].map((q) => q[0])].sort((p, q) => p - q)) if (x > a.t + 0.02 && x < b.t - 0.02) topo.push([x, bt(x)]); topo.push([b.t, bt(b.t)]); for (let i = topo.length - 1; i >= 0; i--) P.push(topo[i]);
      let cx = 0, cy = 0; for (const [x, y] of P) { cx += x; cy += y; } cx /= P.length; cy /= P.length;
      const In = P.map(([x, y]) => { const dx = cx - x, dy = cy - y, l = Math.hypot(dx, dy) || 1, k2 = Math.min(jt, l * 0.4) / l; return [x + dx * k2, y + dy * k2]; });
      const cor = new THREE.Color(cs[Math.floor(r() * cs.length) % cs.length]), pos = [], z = (y) => -ti * (y - y0), bulge = ab * (0.6 + r() * 0.8) * Math.min(1, (ys[j + 1] - ys[j]) / ph);
      const n = P.length;
      for (let i = 0; i < n; i++) {
        const p = P[i], q = P[(i + 1) % n], pi = In[i], qi = In[(i + 1) % n];
        pos.push(p[0], p[1], z(p[1]), q[0], q[1], z(q[1]), qi[0], qi[1], z(qi[1]) + bz, p[0], p[1], z(p[1]), qi[0], qi[1], z(qi[1]) + bz, pi[0], pi[1], z(pi[1]) + bz);      // chanfro
        pos.push(pi[0], pi[1], z(pi[1]) + bz, qi[0], qi[1], z(qi[1]) + bz, cx, cy, z(cy) + bz + bulge);      // face, facetada
      }
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.computeVertexNormals();
      const nv = pos.length / 3, c = new Float32Array(nv * 3), f = new Float32Array(nv).fill(1); for (let i = 0; i < nv; i++) { const v = 0.94 + 0.12 * ((i * 7919) % 13) / 13; c[i * 3] = cor.r * v; c[i * 3 + 1] = cor.g * v; c[i * 3 + 2] = cor.b * v; }
      g.setAttribute('color', new THREE.BufferAttribute(c, 3)); g.setAttribute('fixo', new THREE.BufferAttribute(f, 1)); g.applyMatrix4(M); geos.push(g);
    }
  }
  vA.set(0, 0, 0);
}

const PEDRA = ['#a89a84', '#988a74', '#b4a68e', '#8e8270', '#9e907a', '#ac9c80'];

// pedra almofadada: a face da frente (z = 0) estufa no meio e fecha na junta
function geoPedra() {
  const g = new THREE.BoxGeometry(1, 1, 1, 4, 4, 1), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i); if (z > 0.49) p.setZ(i, z + 0.2 * (1 - (2 * x) ** 4) * (1 - (2 * y) ** 4)); }
  g.translate(0, 0, -0.5); g.computeVertexNormals(); return g;
}
// um pano de pedra de x0 a x1, de baixo para cima, no plano z = 0 de M, com a frente para +z: as fiadas de baixo são as mais altas e o muro recua conforme sobe (talude)
function pano(lista, M, x0, x1, y0, H, r, o = {}) {
  const [pw, ph] = o.pedra ?? [1.1, 0.62], e = o.fundo ?? 0.5, inc = o.inclina ?? 0.07, cs = o.cores ?? PEDRA, L = new THREE.Matrix4(), Q = new THREE.Quaternion().setFromEuler(new THREE.Euler(-inc, 0, 0));
  let y = y0;
  while (y < y0 + H - 0.05) {
    const u = (y - y0) / H; let hc = ph * (1.25 - 0.5 * u) * (0.8 + r() * 0.45); if (y + hc * 1.4 > y0 + H) hc = y0 + H - y;
    let x = x0 + (r() - 0.5) * 0.3 * pw; x = Math.max(x0, x);
    while (x < x1 - 0.02) {
      let w = pw * (hc / ph) * (0.9 + r() * 0.9); if (x1 - x - w < pw * 0.45) w = x1 - x;
      L.compose(new THREE.Vector3(x + w / 2, y + hc / 2, -Math.tan(inc) * (y - y0)), Q, new THREE.Vector3(w * 0.985, hc * 0.965, e));
      lista.push({ m: new THREE.Matrix4().multiplyMatrices(M, L), c: cs[Math.floor(r() * cs.length) % cs.length] }); x += w;
    }
    y += hc;
  }
}
function montarPedras(lista, { scene, matPadrao }) {
  if (!lista.length) return; const im = new THREE.InstancedMesh(geoPedra(), matPadrao({}), lista.length), c = new THREE.Color();
  lista.forEach((p, i) => { im.setMatrixAt(i, p.m); im.setColorAt(i, c.set(p.c)); });
  im.castShadow = im.receiveShadow = true; im.frustumCulled = false; im.userData.classe = 6; scene.add(im);
}
const noPlano = (x, y, z, ry) => new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(0, ry, 0)), new THREE.Vector3(1, 1, 1));
const malha = (geos, classe, { scene, matPadrao }) => { if (!geos.length) return null; const me = new THREE.Mesh(juntar(geos), matPadrao({ vertexColors: true })); me.castShadow = me.receiveShadow = true; me.userData.classe = classe; scene.add(me); return me; };

// Muro inca solto: {pontos, altura, pedra: [largura, altura], inclina, cor: [tons]}; a frente fica à direita de quem anda pelos pontos
function murosIncas(cena, ctx) {
  const lista = [], escuros = [], lav = [];
  for (const [i, mu] of (cena.murosIncas || []).entries()) {
    const r = sorteio((cena.semente ?? 1) * 41 + i * 37 + 9), H = mu.altura ?? 3.2, P = mu.pontos;
    for (let k = 0; k < P.length - 1; k++) {
      const [ax, az] = P[k], [bx, bz] = P[k + 1], L = Math.hypot(bx - ax, bz - az), ry = Math.atan2(-(bz - az), bx - ax), y = ctx.altura((ax + bx) / 2, (az + bz) / 2), M = noPlano(ax, y, az, ry);
      (mu.lavrada ? panoLavrado.bind(null, lav) : pano.bind(null, lista))(M, 0, L, -0.8, H + 0.8, r, { pedra: mu.pedra, inclina: mu.inclina, cores: mu.lavrada && !mu.cor ? LAVRADA : mu.cor }); const g = caixa(L, H + 1, 1, L / 2, H / 2 - 0.5, -1.05, mu.lavrada ? '#2a2420' : '#4a4238'); g.applyMatrix4(M); escuros.push(g);
    }
  }
  montarPedras(lista, ctx); malha(escuros, 6, ctx); malha(lav, 6, ctx);
}

// Templo inca: {pos, rot, comp, larg, alt, placas: {fiadas, por, cor, brilho: {t, dur}}, palha}. A frente (+z) tem porta trapezoidal, nichos e as placas de metal no meio da parede.
function templos(cena, ctx) {
  const { scene, altura, matPadrao, atualizadores } = ctx, lista = [], geos = [], tetos = [], lav = [];
  for (const [i, tp] of (cena.templos || []).entries()) {
    const r = sorteio((cena.semente ?? 1) * 43 + i * 29 + 13), C = tp.comp ?? 30, Lg = tp.larg ?? 10, H = tp.alt ?? 4.6, y = altura(tp.pos[0], tp.pos[1]), ry = rad(tp.rot ?? 0), M = noPlano(tp.pos[0], y, tp.pos[1], ry), o = { pedra: tp.pedra ?? [1.3, 0.66] };
    const lado = (mx, mz, a) => { const q = Math.abs(Math.sin(a)) > 0.5 ? Lg : C, Mx = new THREE.Matrix4().multiplyMatrices(M, noPlano(mx, 0, mz, a)); if (tp.lavrada) panoLavrado(lav, Mx, -q / 2, q / 2, -0.8, H + 0.8, r, { ...o, cores: tp.cores || LAVRADA }); else pano(lista, Mx, -q / 2, q / 2, -0.8, H + 0.8, r, o); };
    lado(0, Lg / 2, 0); lado(0, -Lg / 2, Math.PI); lado(C / 2, 0, Math.PI / 2); lado(-C / 2, 0, -Math.PI / 2);
    const g0 = [caixa(C - (tp.lavrada ? 1.8 : 0.6), H + 1, Lg - (tp.lavrada ? 1.8 : 0.6), 0, H / 2 - 0.5, 0, tp.lavrada ? '#2a2420' : '#4a4238')], porta = (x, w, h, y0, fundo) => { g0.push(caixa(w, h, 0.1, x, y0 + h / 2, Lg / 2 + 0.16, fundo)); g0.push(caixa(0.24, h, 0.14, x - w / 2 + 0.06, y0 + h / 2, Lg / 2 + 0.18, '#a89a84', 0, 0, -0.1), caixa(0.24, h, 0.14, x + w / 2 - 0.06, y0 + h / 2, Lg / 2 + 0.18, '#a89a84', 0, 0, 0.1), caixa(w + 0.5, 0.34, 0.2, x, y0 + h + 0.17, Lg / 2 + 0.18, '#b4a68e')); };
    porta(0, 2.1, 3.1, 0, '#0a0705');
    for (const lx of tp.nichos ?? [-C * 0.42, C * 0.42]) porta(lx, 0.9, 1.5, 1.2, '#14100c');
    for (const g of g0) { g.applyMatrix4(M); geos.push(g); }
    const a = C / 2 + 0.9, b = Lg / 2 + 1.2, t0 = H, t1 = H + Lg * 0.62, teto = new THREE.BufferGeometry(), cr = new THREE.Color(tp.palha || '#a8843e'), cs = [];
    teto.setAttribute('position', new THREE.Float32BufferAttribute([-a, t0, b, a, t0, b, a, t1, 0, -a, t0, b, a, t1, 0, -a, t1, 0, a, t0, -b, -a, t0, -b, -a, t1, 0, a, t0, -b, -a, t1, 0, a, t1, 0, -a, t0, -b, -a, t0, b, -a, t1, 0, a, t0, b, a, t0, -b, a, t1, 0], 3)); teto.computeVertexNormals();
    for (let k = 0; k < 18; k++) cs.push(cr.r, cr.g, cr.b); teto.setAttribute('color', new THREE.Float32BufferAttribute(cs, 3)); teto.setAttribute('fixo', new THREE.BufferAttribute(new Float32Array(18).fill(1), 1)); teto.applyMatrix4(M); tetos.push(teto);
    // palha em feixes: linhas da cumeeira ao beiral, senão o telhado vira uma chapa lisa
    { const incl = Math.atan2(t1 - t0, b), c0 = Math.hypot(t1 - t0, b), ym = (t0 + t1) / 2, n = Math.floor(C / 0.9), tons = ['#8a6c30', '#b8944a', '#9c7c38', '#c4a058'];
      for (const s of [1, -1]) for (let k = 0; k < n; k++) { const g = caixa(0.42, 0.14, c0 * (0.97 + r() * 0.05), -a + (k + 0.5) * (2 * a / n), ym + 0.1, s * b / 2, tons[Math.floor(r() * 4) % 4], s * incl); g.applyMatrix4(M); tetos.push(g); } }
    const pl = tp.placas; if (!pl) continue;
    // placas: fiadas de chapa na parede da frente, dos dois lados da porta; o sol anda por elas como um clarão
    const fi = pl.fiadas ?? 4, n = pl.por ?? 26, w = (C - 5) / n, h = (H - 1.4) / fi, ps = [];
    for (let f = 0; f < fi; f++) for (let c = 0; c < n; c++) { const x = -C / 2 + 2.5 + (c + 0.5) * w; if (Math.abs(x) < 2.1 || (tp.nichos ?? [-C * 0.42, C * 0.42]).some((q) => Math.abs(x - q) < 1.1)) continue; ps.push({ x, y: 0.8 + (f + 0.5) * h, k: r() }); }
    const im = new THREE.InstancedMesh(new THREE.BoxGeometry(w * 0.9, h * 0.86, 0.1), matPadrao({ color: '#ffffff', roughness: 0.28, metalness: 0.1 }), ps.length), O = new THREE.Matrix4(), base = new THREE.Color(pl.cor || '#d8dee4'), c = new THREE.Color();
    ps.forEach((p, q) => { O.multiplyMatrices(M, noPlano(p.x, p.y, Lg / 2 + 0.22 - Math.tan(0.07) * p.y, 0)); im.setMatrixAt(q, O); im.setColorAt(q, c.copy(base).multiplyScalar(0.8 + p.k * 0.2)); });
    im.castShadow = false; im.receiveShadow = true; im.frustumCulled = false; im.userData.classe = 1; scene.add(im);
    const br = pl.brilho; if (br) atualizadores.push((t) => {
      const u = (t - br.t) / (br.dur ?? 3);
      ps.forEach((p, q) => { const x = (p.x + C / 2) / C, d = (x - u * 1.3 + 0.15) / 0.14, k = u > -0.2 && u < 1.2 ? Math.exp(-d * d) : 0; im.setColorAt(q, c.copy(base).multiplyScalar(0.8 + p.k * 0.2 + k * 2.4)); }); im.instanceColor.needsUpdate = true;
    });
  }
  montarPedras(lista, ctx); malha(geos, 6, ctx); malha(tetos, 9, ctx); malha(lav, 6, ctx);
}

// Prédio de ladeira: local x ao longo da rua, z para a rua, frente em z = 0. Base de muro inca, andares de reboco ou tijolo, varanda azul, telha ou laje com caixa d'água e ferro de espera.
const REBOCO = ['#ece4d0', '#e8dcc0', '#f0e8d8', '#e2cfa4', '#d9b878'], TIJOLO0 = ['#9a5f42', '#a86a48', '#8e5640'], TELHA0 = ['#a8492c', '#b4552f', '#96402a', '#bc6238'], MADEIRA0 = ['#2f5f9a', '#2b5488', '#6e4522', '#3a6e8c'], TIJOLO = TIJOLO0, TELHA = TELHA0;
const ADOBE = ['#a87e5a', '#b08660', '#9a7050', '#b89068', '#a07654'], PALHA = ['#8a6c30', '#b8944a', '#9c7c38', '#c4a058', '#a8843e'];
// triângulo de duas faces (empena)
function triangulo(p, q, s, cor) { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([...p, ...q, ...s, ...p, ...s, ...q], 3)); g.computeVertexNormals(); const c = new THREE.Color(cor), cs = []; for (let i = 0; i < 6; i++) cs.push(c.r, c.g, c.b); g.setAttribute('color', new THREE.Float32BufferAttribute(cs, 3)); g.setAttribute('fixo', new THREE.BufferAttribute(new Float32Array(6).fill(1), 1)); return g; }
// trapézio na parede (porta e janela incas): mais estreito em cima, pintado num plano z
function trapezio(wb, wt, h, x, y, z, cor) { const g = new THREE.BufferGeometry(), p = [x - wb / 2, y, z, x + wb / 2, y, z, x + wt / 2, y + h, z, x - wb / 2, y, z, x + wt / 2, y + h, z, x - wt / 2, y + h, z]; g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.computeVertexNormals(); const c = new THREE.Color(cor), cs = [], f = new Float32Array(6).fill(1); for (let i = 0; i < 6; i++) cs.push(c.r, c.g, c.b); g.setAttribute('color', new THREE.Float32BufferAttribute(cs, 3)); g.setAttribute('fixo', new THREE.BufferAttribute(f, 1)); return g; }
// casa andina: base de pedra lavrada, um ou dois pisos de adobe com janela trapezoidal, telhado de palha de duas águas em feixes. Sem sacada, sem reboco de casarão
function predioAndino(par, tel, det, pedras, M, W, D, b, r, o) {
  const es = (l) => l[Math.floor(r() * l.length) % l.length], po = (L, ...gs) => { for (const g of gs) { g.applyMatrix4(M); L.push(g); } }, and = 1 + Math.floor(r() * (o.pisos ?? 1.6)), ph = 2.7, H = b + and * ph, cor = es(o.rebocos || ADOBE);
  po(par, caixa(W, H - b, D, 0, b + (H - b) / 2, -D / 2, cor));
  if (b > 0) { po(det, caixa(W, b + 4, D - 0.5, 0, (b - 4) / 2, -D / 2 - 0.25 - 0.3, '#2a2420')); panoLavrado(o._lav, M, -W / 2, W / 2, -2.2, b + 2.2, r, { pedra: o.pedra ?? [1.3, 0.7], cores: o.cores || LAVRADA }); }
  else po(par, caixa(W, 4, D, 0, -2, -D / 2, cor));
  if (b >= 1.4 && r() < 0.6) { const x = (r() - 0.5) * (W - 3), h = Math.min(b + 0.6, 2.3); po(det, trapezio(1.2, 0.85, h, x, 0, 0.13, '#0e0a08')); }
  for (let a = 0; a < and; a++) { const y = b + a * ph + 0.9, n = Math.max(1, Math.floor(W / 3.6)); for (let i = 0; i < n; i++) { const x = ((i + 0.5) / n - 0.5) * (W - 2); po(det, trapezio(0.95, 0.68, 1.15, x, y, 0.03, '#120d0a'), caixa(1.15, 0.14, 0.16, x, y + 1.22, 0.06, '#6e4522')); } }
  const a = 0.62, c = (D / 2 + 0.9) / Math.cos(a), y = H + Math.sin(a) * c / 2, cc = Math.cos(a) * c / 2, n = Math.floor((W + 1.2) / 0.5);
  for (const s of [1, -1]) for (let i = 0; i < n; i++) po(tel, caixa(0.52, 0.16, c * (0.96 + r() * 0.08), (i + 0.5) * 0.5 - (W + 1.2) / 2, y, -D / 2 + s * cc, es(o.palhas || PALHA), s * a));
  for (const s of [-1, 1]) po(par, triangulo([s * W / 2, H, 0.05], [s * W / 2, H, -D - 0.05], [s * W / 2, H + Math.tan(a) * (D / 2 + 0.05), -D / 2], cor));     // empena de adobe, por baixo da palha
  return H;
}
function predio(par, tel, det, pedras, M, W, D, b, r, o) {
  if (o.estilo === 'andino') return predioAndino(par, tel, det, pedras, M, W, D, b, r, o);
  const es = (l) => l[Math.floor(r() * l.length) % l.length], po = (L, ...gs) => { for (const g of gs) { g.applyMatrix4(M); L.push(g); } }, TIJOLO = o.tijolos || TIJOLO0, TELHA = o.telhas || TELHA0, MADEIRA = o.madeiras || MADEIRA0, tijolo = r() < (o.tijolo ?? 0.28), cor = tijolo ? es(TIJOLO) : es(o.rebocos || REBOCO), and = 2 + Math.floor(r() * (o.andares ?? 2.4)), ph = 2.9, H = b + and * ph, madeira = es(MADEIRA);
  po(par, caixa(W, H - b, D, 0, b + (H - b) / 2, -D / 2, cor));
  if (b > 0) { po(det, caixa(W, b + 4, D - 0.5, 0, (b - 4) / 2, -D / 2 - 0.25, '#3a3226')); if (o.lavrada) panoLavrado(o._lav, M, -W / 2, W / 2, -2.2, b + 2.2, r, { pedra: o.pedra, cores: o.cores || LAVRADA }); else pano(pedras, M, -W / 2, W / 2, -2.2, b + 2.2, r, { pedra: o.pedra }); po(det, caixa(W + 0.1, 0.16, 0.26, 0, b + 0.08, 0.05, '#c8bca4')); }
  else po(par, caixa(W, 4, D, 0, -2, -D / 2, cor));
  // portas: trapezoidal na pedra, de madeira no meio
  if (b >= 1.4 && r() < 0.55) { const x = (r() - 0.5) * (W - 3), h = Math.min(b - 0.2, 2.1); po(det, caixa(1.1, h, 0.12, x, h / 2, 0.3, r() < 0.5 ? '#14100c' : madeira), caixa(0.2, h, 0.14, x - 0.5, h / 2, 0.32, '#a89a84', 0, 0, -0.1)); po(det, caixa(0.2, h, 0.14, x + 0.5, h / 2, 0.32, '#a89a84', 0, 0, 0.1)); }
  for (let a = 0; a < and; a++) {
    const y = b + a * ph + 1.45, n = 1 + Math.floor(W / 3.4 * (0.7 + r() * 0.4));
    for (let i = 0; i < n; i++) { const x = ((i + 0.5) / n - 0.5) * (W - 1.4); po(det, caixa(1.0, 1.5, 0.08, x, y, 0.04, '#14110d')); po(det, caixa(1.2, 0.1, 0.16, x, y + 0.8, 0.07, madeira)); po(det, caixa(1.2, 0.1, 0.2, x, y - 0.8, 0.08, madeira)); po(det, caixa(0.08, 1.5, 0.1, x, y, 0.09, madeira)); }
    if (a === 0 && !tijolo && r() < 0.5) {   // varanda de madeira azul, com telhadinho: a marca da rua andina
      const v = Math.min(W - 1.6, 3 + r() * 2.4), yv = b + 0.5;
      po(det, caixa(v, 0.14, 1.0, 0, yv, 0.5, madeira), caixa(v, 0.1, 0.08, 0, yv + 1.1, 0.96, madeira), caixa(v, 0.1, 0.08, 0, yv + 0.55, 0.96, madeira), caixa(v + 0.2, 0.08, 1.2, 0, yv + 2.5, 0.58, es(TELHA), 0.14));
      for (let i = 0; i <= 6; i++) po(det, caixa(0.07, 1.1, 0.07, (i / 6 - 0.5) * v, yv + 0.55, 0.96, madeira));
      for (const sx of [-1, 1]) po(det, caixa(0.1, 2.4, 0.1, sx * v / 2, yv + 1.2, 0.96, madeira));
    }
    if (tijolo) for (const sx of [-1, 1]) po(det, caixa(0.34, ph, 0.34, sx * (W / 2 - 0.2), b + a * ph + ph / 2, -0.02, '#b4ac9c')), po(det, caixa(W, 0.3, 0.3, 0, b + a * ph + ph, 0, '#b4ac9c'));
  }
  if (tijolo || r() < 0.2) {   // laje: terraço, parapeito, caixa d'água e ferro de espera (a casa que ainda vai crescer)
    po(tel, caixa(W + 0.2, 0.22, D + 0.2, 0, H + 0.1, -D / 2, '#b4ac9c')); po(det, caixa(W, 0.9, 0.16, 0, H + 0.6, 0, '#a89e8e'));
    for (const sx of [-1, 0, 1]) for (const sz of [0.15, 0.85]) { const x = sx * (W / 2 - 0.4), z = -D * sz; po(det, caixa(0.34, 0.9, 0.34, x, H + 0.6, z, '#b4ac9c')); for (const [dx, dz] of [[-0.09, 0], [0.09, 0.05], [0, -0.09]]) po(det, caixa(0.035, 1.5, 0.035, x + dx, H + 1.8, z + dz, '#3a2a20', r() * 0.08, 0, r() * 0.08)); }
    po(det, cilindro(0.62, 0.55, 1.2, -W * 0.2, H + 0.85, -D * 0.5, r() < 0.5 ? '#26262b' : '#2f5f9a', 10));
  } else {     // telhado de duas águas, cumeeira paralela à rua, com canal de telha
    const c = D / 2 + 0.7, a = 0.34, cor2 = es(TELHA), y = H + Math.sin(a) * c / 2, cc = Math.cos(a) * c / 2;
    for (const s of [1, -1]) { po(tel, caixa(W + 0.7, 0.14, c, 0, y, -D / 2 + s * cc, cor2, s * a)); for (let i = 0; i < Math.floor(W / 0.9); i++) po(tel, caixa(0.11, 0.1, c, (i + 0.5) * 0.9 - W / 2, y + 0.1, -D / 2 + s * cc, '#7a3420', s * a)); }
  }
  return H;
}
// fio caído entre dois pontos: segmentos finos, numa catenária
function fio(L, a, b, cai, ra) {
  const n = 9, P = []; for (let i = 0; i <= n; i++) { const u = i / n; P.push(new THREE.Vector3(a.x + (b.x - a.x) * u, a.y + (b.y - a.y) * u - cai * 4 * u * (1 - u), a.z + (b.z - a.z) * u)); }
  for (let i = 0; i < n; i++) { const d = new THREE.Vector3().subVectors(P[i + 1], P[i]), c = new THREE.Vector3().addVectors(P[i], P[i + 1]).multiplyScalar(0.5), g = cilindro(ra, ra, d.length() * 1.02, 0, 0, 0, '#1a1612', 4); g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.clone().normalize())); g.translate(c.x, c.y, c.z); L.push(g); }
}
// Ladeira: {pontos: [[x, z], ...], largura, calcada, base: [min, max], fundo, frente: [min, max], lados, andares, postes: {passo, lado, altura}, fio, apaga: {t, dur}}
function ladeiras(cena, ctx) {
  const { scene, altura, matPadrao, atualizadores } = ctx, par = [], tel = [], det = [], pedras = [], fios = [], lampadas = [], lav = [];
  for (const [il, la] of (cena.ladeiras || []).entries()) {
    const r = sorteio((cena.semente ?? 1) * 47 + il * 61 + 17), P = la.pontos, w = la.largura ?? 7, cal = la.calcada ?? 1.1, seg = []; let L = 0;
    for (let i = 0; i < P.length - 1; i++) { const dx = P[i + 1][0] - P[i][0], dz = P[i + 1][1] - P[i][1], l = Math.hypot(dx, dz); seg.push({ a: P[i], dx: dx / l, dz: dz / l, de: L, l }); L += l; }
    const em = (s) => { const q = seg.find((k) => s <= k.de + k.l) || seg[seg.length - 1], u = s - q.de; return { x: q.a[0] + q.dx * u, z: q.a[1] + q.dz * u, tx: q.dx, tz: q.dz }; };
    for (const lado of la.lados ?? [-1, 1]) {
      let s = la.inicio ?? 1;
      while (s < L - 3) {
        const [f0, f1] = la.frente ?? [6.5, 10.5], W = Math.min(f0 + r() * (f1 - f0), L - s), c = em(s + W / 2), nx = c.tz * lado, nz = -c.tx * lado, px = c.x + nx * (w / 2 + cal), pz = c.z + nz * (w / 2 + cal), ry = Math.atan2(-nx, -nz), [b0, b1] = la.base ?? [1.5, 3.1], b = r() < (la.semPedra ?? 0.12) ? 0 : b0 + r() * (b1 - b0);
        predio(par, tel, det, pedras, noPlano(px, altura(px, pz), pz, ry), W, la.fundo ?? 10, b, r, { ...la, _lav: lav }); s += W;
      }
    }
    // postes de um lado só, com os fios correndo de um para o outro e descendo para as paredes
    const pv = la.postes === false ? null : la.postes || {}, ra = la.fio ?? 0.05, pts = [];
    if (pv) {
      const lado = pv.lado ?? 1, H = pv.altura ?? 8.5;
      for (let s = pv.inicio ?? 5; s < L - 2; s += pv.passo ?? 17) {
        const c = em(s), nx = c.tz * lado, nz = -c.tx * lado, x = c.x + nx * (w / 2 + 0.3), z = c.z + nz * (w / 2 + 0.3), y = altura(x, z), a = Math.atan2(c.tx, c.tz), g = [cilindro(0.1, 0.16, H, 0, H / 2, 0, '#a8a090', 7), caixa(0.1, 0.1, 1.7, 0, H - 0.3, 0, '#8e8678'), caixa(0.08, 0.08, 0.9, 0, H - 1.0, 0, '#8e8678'), caixa(0.08, 0.08, 1.8, 0, H - 1.5, 0.9, '#6e6858'), caixa(0.3, 0.14, 0.5, 0, H - 1.58, 1.8, '#3a3630')];
        const Q = noPlano(x, y, z, Math.atan2(-nx, -nz)); for (const k of g) { k.applyMatrix4(Q); fios.push(k); }
        const lp = new THREE.Vector3(0, H - 1.7, 1.8).applyMatrix4(Q); lampadas.push({ x: lp.x, y: lp.y, z: lp.z, u: s / L });
        pts.push({ x, y, z, H, tx: c.tx, tz: c.tz, nx, nz });
      }
      for (let i = 0; i < pts.length - 1; i++) {
        const a = pts[i], b = pts[i + 1];
        for (const dt of [-0.75, 0, 0.75]) fio(fios, new THREE.Vector3(a.x + a.nx * dt, a.y + a.H - 0.28, a.z + a.nz * dt), new THREE.Vector3(b.x + b.nx * dt, b.y + b.H - 0.28, b.z + b.nz * dt), 0.55, ra);
        fio(fios, new THREE.Vector3(a.x, a.y + a.H - 1.0, a.z), new THREE.Vector3(b.x, b.y + b.H - 1.0, b.z), 0.8, ra);
        // um fio atravessa a rua até a parede de frente; outro desce para a parede de trás
        const c = -2 * (w / 2 + cal + 0.2) + 0.2; fio(fios, new THREE.Vector3(a.x, a.y + a.H - 1.0, a.z), new THREE.Vector3(a.x + a.tx * 3 + a.nx * c, a.y + a.H - 2.6, a.z + a.tz * 3 + a.nz * c), 0.5, ra);
        fio(fios, new THREE.Vector3(a.x, a.y + a.H - 1.0, a.z), new THREE.Vector3(a.x + a.nx * (cal + 0.8), a.y + a.H - 3.4, a.z + a.nz * (cal + 0.8)), 0.25, ra);
      }
    }
  }
  malha(par, 8, ctx); malha(tel, 9, ctx); malha(det, 7, ctx); malha(fios, 7, ctx); montarPedras(pedras, ctx); malha(lav, 6, ctx);
  if (lampadas.length) {
    const ap = (cena.ladeiras.find((l) => l.apaga) || {}).apaga, luz = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 1), new THREE.MeshBasicMaterial({ color: '#ffb45a', toneMapped: false, fog: false }), lampadas.length), O = new THREE.Object3D();
    luz.frustumCulled = false; luz.userData.classe = 1; scene.add(luz);
    atualizadores.push((t) => { lampadas.forEach((l, i) => { const k = ap ? 1 - suave((t - (ap.t + (ap.dur ?? 3) * l.u)) / 0.35) : 1; O.position.set(l.x, l.y, l.z); O.scale.setScalar(k <= 0.001 ? 0 : 0.34 * k); O.updateMatrix(); luz.setMatrixAt(i, O.matrix); }); luz.instanceMatrix.needsUpdate = true; });
  }
}

// Bairros: casas às centenas, para plano geral, com o miolo de telha e a borda de tijolo subindo o morro. {area: [x, z, rx, rz], n, tam, tijolo, telha}
function bairros(cena, { scene, altura, matPadrao, ocupado }) {
  for (const [ib, b] of (cena.bairros || []).entries()) {
    // casa de bairro não nasce em cima da ladeira nem do templo
    const naRua = (x, z) => (cena.ladeiras || []).some((la) => { const w = (la.largura ?? 7) / 2 + (la.calcada ?? 1.1) + (la.fundo ?? 10) + 2, P = la.pontos; for (let i = 0; i < P.length - 1; i++) { const [ax, az] = P[i], [bx, bz] = P[i + 1], dx = bx - ax, dz = bz - az, u = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz))); if (Math.hypot(x - ax - dx * u, z - az - dz * u) < w) return true; } return false; }) || (cena.templos || []).some((t) => Math.hypot(x - t.pos[0], z - t.pos[1]) < (t.comp ?? 30) / 2 + 4);
    const r = sorteio((cena.semente ?? 1) * 53 + ib * 113 + 19), [cx, cz, rx, rz] = b.area, n = b.n ?? 1500, lado = Math.sqrt((Math.PI * rx * rz) / n), tam = b.tam ?? 3.2, ps = [];
    for (let z = -rz; z < rz && ps.length < n; z += lado) for (let x = -rx; x < rx && ps.length < n; x += lado) {
      const d = (x * x) / (rx * rx) + (z * z) / (rz * rz); if (d > 1 || r() < d * d * 0.6) continue;
      const qx = cx + x + (r() - 0.5) * lado * 0.3, qz = cz + z + (r() - 0.5) * lado * 0.3; if ((ocupado && ocupado(qx, qz, 0.4)) || naRua(qx, qz)) continue; ps.push({ x: qx, z: qz, d });
    }
    const gc = new THREE.BoxGeometry(1, 1, 1); gc.translate(0, 0.5, 0); const gt = new THREE.CylinderGeometry(0.02, 0.76, 0.5, 4, 1); gt.rotateY(Math.PI / 4); gt.translate(0, 0.25, 0);
    const imC = new THREE.InstancedMesh(gc, matPadrao({}), ps.length), imT = new THREE.InstancedMesh(gt, matPadrao({}), ps.length), O = new THREE.Object3D(), c = new THREE.Color();
    ps.forEach((p, i) => {
      const brick = r() < (b.tijolo ?? 0.35) + p.d * 0.35, h = tam * (0.8 + r() * 0.8), w = tam * (1 + r() * 0.7), e = tam * (1 + r() * 0.5), ang = (b.rot ?? 0) * Math.PI / 180 + (r() - 0.5) * 0.4, y = altura(p.x, p.z);
      O.position.set(p.x, y - 2, p.z); O.rotation.set(0, ang, 0); O.scale.set(w, h + 2, e); O.updateMatrix(); imC.setMatrixAt(i, O.matrix); { const L2 = brick ? (b.tijolos || TIJOLO) : (b.rebocos || REBOCO); imC.setColorAt(i, c.set(L2[Math.floor(r() * 3) % L2.length])); }
      const temT = !brick || r() < 0.2; O.position.set(p.x, y + h, p.z); O.scale.set(temT ? w * 1.05 : 0, temT ? tam * 0.9 : 0, temT ? e * 1.05 : 0); O.updateMatrix(); imT.setMatrixAt(i, O.matrix); { const L2 = b.telhas || TELHA; imT.setColorAt(i, c.set(L2[Math.floor(r() * TELHA.length) % L2.length])); }
    });
    for (const [im, cl] of [[imC, 8], [imT, 9]]) { im.castShadow = im.receiveShadow = true; im.frustumCulled = false; im.userData.classe = cl; scene.add(im); }
  }
}

export function construirCidade(cena, ctx) {
  if (cena.murosIncas) murosIncas(cena, ctx);
  if (cena.templos) templos(cena, ctx);
  if (cena.ladeiras) ladeiras(cena, ctx);
  if (cena.bairros) bairros(cena, ctx);
}
