// Objetos de cena: heróis (um boneco com nome, parado, a pé ou a cavalo), cavaleiros, comboio, barracas, cruz, trincheira,
// igreja com torre que cai e a água que sobe. Tudo função do tempo; o sorteio é feito na montagem.
import * as THREE from 'three';
import { Elenco, vestir, pintar, esfera, capsula, cilindro, caixa, juntar, QUADRIL } from './boneco.js';

const suave = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const lerp = (a, b, x) => a + (b - a) * x;
const rad = THREE.MathUtils.degToRad;
// passo e parada, iguais para heróis, cavalos, burros e bois. sc: x até T−d, T depois de T+d, com uma curva de 2º grau no meio
// (a velocidade chega a zero sem tranco); sb: o mesmo por baixo (a arrancada). scv e sbv são as derivadas (o fator de velocidade).
const sc = (x, T, d) => (d <= 0 ? Math.min(x, T) : x <= T - d ? x : x >= T + d ? T : x - (x - T + d) ** 2 / (4 * d));
const scv = (x, T, d) => (d <= 0 ? (x < T ? 1 : 0) : x <= T - d ? 1 : x >= T + d ? 0 : 1 - (x - T + d) / (2 * d));
const sb = (x, T, d) => (d <= 0 ? Math.max(x, T) : x <= T - d ? T : x >= T + d ? x : x + (T + d - x) ** 2 / (4 * d));
const sbv = (x, T, d) => (d <= 0 ? (x > T ? 1 : 0) : x <= T - d ? 0 : x >= T + d ? 1 : 1 - (T + d - x) / (2 * d));
const angLerp = (a, c, k) => { const d = ((c - a + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI; return a + d * k; };
const mistura = (a, b, k) => { const o = {}; for (const c of new Set([...Object.keys(a), ...Object.keys(b)])) o[c] = lerp(a[c] ?? 0, b[c] ?? 0, k); return o; };
const FREIO = 0.35;
// passada do boneco: andando, 0,5 rad com ciclo de 4·perna·escala·sen(0,5); acima de 2,4 ciclos/s vira corrida (0,85 rad, até 3,2 ciclos/s).
// A fase sai da distância andada: o pé não desliza, seja qual for a velocidade.
const passada = (v, es) => { const Lw = 4 * QUADRIL * es * Math.sin(0.5), Lr = 4 * QUADRIL * es * Math.sin(0.85); return v / Lw > 2.4 ? { amp: 0.85, ciclo: Math.max(Lr, v / 3.2), corre: 1 } : { amp: 0.5, ciclo: Lw, corre: 0 }; };
// passo do cavalo: anda até 1,2·escala por segundo; acima disso, galope (cadência até 2,6 por segundo)
const galope = (v, es) => (v > 1.2 * es ? { amp: 0.85, ciclo: Math.max(1.2 * es, v / 2.6), corre: 1 } : { amp: 0.4, ciclo: 0.62 * es, corre: 0 });

// --- cavalo: corpo, pescoço e cabeça numa peça; quatro pernas com pivô no alto ---
const ALTA = 0.47;
function geoCavalo() {
  const B = '#ffffff', ESC = '#14100b', FERRO = '#2a2622', SELA = '#4a2a14', MANTA = '#7a4a2e';
  const corpo = juntar([capsula(0.145, 0.42, 0, 0.56, 0, B, Math.PI / 2), esfera(0.16, 0, 0.58, 0.24, B, 1, 1.05, 1.0, 9), esfera(0.165, 0, 0.59, -0.26, B, 1.02, 1.05, 1.05, 9),
    capsula(0.085, 0.2, 0, 0.78, 0.36, B, -0.65), esfera(0.075, 0, 0.92, 0.47, B, 0.8, 0.85, 1.25, 8), esfera(0.052, 0, 0.885, 0.58, B, 0.82, 0.8, 1.15, 7), esfera(0.018, -0.055, 0.94, 0.5, ESC, 1, 1.1, 0.6, 5), esfera(0.018, 0.055, 0.94, 0.5, ESC, 1, 1.1, 0.6, 5),
    esfera(0.022, -0.038, 1.0, 0.42, B, 0.7, 1.7, 0.7, 5), esfera(0.022, 0.038, 1.0, 0.42, B, 0.7, 1.7, 0.7, 5),
    caixa(0.025, 0.2, 0.26, 0, 0.87, 0.3, ESC, -0.65), capsula(0.032, 0.28, 0, 0.46, -0.42, ESC, -0.5),
    esfera(0.155, 0, 0.68, -0.03, SELA, 1.02, 0.42, 1.28, 8), caixa(0.3, 0.2, 0.3, 0, 0.56, -0.03, MANTA), caixa(0.01, 0.015, 0.2, 0, 0.885, 0.6, FERRO)]);
  const perna = (x, z) => juntar([capsula(0.038, 0.2, x, ALTA - 0.13, z, B), capsula(0.024, 0.18, x, ALTA - 0.34, z, B), cilindro(0.034, 0.038, 0.04, x, 0.02, z, ESC, 7)]);
  return { corpo, pernas: [perna(-0.08, 0.26), perna(0.08, 0.26), perna(-0.08, -0.26), perna(0.08, -0.26)], z: [0.26, 0.26, -0.26, -0.26] };
}
function matFixo(matPadrao) {
  const mat = matPadrao({ vertexColors: true });
  mat.onBeforeCompile = (sh) => { sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nattribute float fixo;').replace('#include <color_vertex>', `#include <color_vertex>
    vColor.xyz = mix(vColor.xyz, color.xyz, fixo);`); };
  return mat;
}

const DEF_FARDA = { tronco: 'troncoFarda', chapeus: ['quepe'], roupa: ['#1f49b8', '#1b3fa4', '#2553c6'], calca: ['#f0ead8', '#e6dfc9'], pele: ['#d8b08c', '#c99a74', '#a8795a', '#8a5e44'], corChapeu: ['#16204a'] };
const DEF_SERTANEJO = { tronco: ['troncoCouro', 'troncoCamisa'], chapeus: ['couro', 'couro', 'palha'], roupa: ['#f4ecd8', '#e9dcbc', '#d7b98a', '#3a5e96'], calca: ['#6e5234', '#8c6a44', '#4d5a78'], pele: ['#a8795a', '#8a5e44', '#6e4a36', '#c99a74'], corChapeu: ['#7a4a22', '#955a28', '#5e3618', '#e0b854'] };
const POSES = {
  // varredor: corpo curvado, os dois braços indo e voltando na frente
  // continência: mão direita na aba do chapéu; a cavalo, a mesma mão com as pernas de montar
  continencia: (t) => ({ bD: -1.5, cD: -1.98, bE: 0.03, cE: -0.12, lean: Math.sin(t * 1.4) * 0.006 }),
  montaContinencia: () => ({ pE: -1.25, pD: -1.25, jE: 1.25, jD: 1.25, bE: -0.55, cE: -0.8, bD: -1.5, cD: -1.98, lean: -0.03 }),
  // de joelhos, curvado até o chão, as mãos apoiadas: o ouvido escuta o chão
  ouvidoNoChao: (t) => ({ pE: -1.75, pD: -1.75, jE: 2.2, jD: 2.2, bE: -1.1, cE: -0.5, bD: -1.1, cD: -0.5, lean: 1.5 + Math.sin(t * 1.1) * 0.012 }),
  // cansado: curvado, as mãos nos joelhos, respirando fundo
  maosJoelhos: (t) => ({ pE: -0.5, pD: -0.42, jE: 0.5, jD: 0.42, bE: -1.1, cE: -0.25, bD: -1.05, cD: -0.25, lean: 0.75 + Math.sin(t * 3.4) * 0.05 }),
  varre: (t) => ({ bE: -0.75 + Math.sin(t * 3.1) * 0.4, cE: -0.45, bD: -0.6 + Math.sin(t * 3.1) * 0.4, cD: -0.45, lean: 0.42 }),
  parado: (t) => ({ bE: 0.02 + Math.sin(t * 1.3) * 0.012, cE: -0.2, bD: 0.02 - Math.sin(t * 1.3) * 0.008, cD: -0.2, lean: Math.sin(t * 1.5) * 0.006 }),
  // de pé esperando, viva: respira, o peso passa de uma perna para a outra a cada 3–4 s, as mãos juntas na frente
  espera: (t) => { const w = Math.sin(t * 0.9), b = Math.sin(t * 1.55); return { pE: 0.04 * w, pD: -0.04 * w, jE: 0.05 + 0.09 * Math.max(0, w), jD: 0.05 + 0.09 * Math.max(0, -w), bE: -0.32 + b * 0.015, cE: -1.25, bD: -0.3 + b * 0.015, cD: -1.3, lean: 0.02 + b * 0.012 }; },
  discurso: (t) => { const s = Math.sin(t * 1.4); return { bD: -2.1 - s * 0.25, cD: -0.25, bE: -0.15, cE: -0.5 + s * 0.2, lean: 0.03 }; },
  aponta: (t) => ({ bD: -1.5 + Math.sin(t * 0.9) * 0.04, cD: -0.05, bE: 0.1, cE: -0.5, lean: 0.04 }),
  sabre: (t) => ({ bD: -2.5 + Math.sin(t * 3) * 0.2, cD: -0.3, bE: -0.1, cE: -0.6, lean: 0.1 }),
  mira: (t) => ({ bD: -0.82, cD: -0.78, bE: -1.15, cE: -0.42, lean: 0.07, pD: -0.18, pE: 0.16, jE: 0.22 }),
  bastao: (t) => ({ bD: -0.75, cD: -0.5, bE: 0.05, cE: -0.3, lean: 0.03 }),
  bastaoCurvo: (t) => ({ bD: -0.75, cD: -0.5, bE: 0.05, cE: -0.4, lean: 0.2 + Math.sin(t * 0.7) * 0.02 }),
  sentado: () => ({ pE: -1.5, pD: -1.5, jE: 1.55, jD: 1.55, bE: -0.5, cE: -0.9, bD: -0.3, cD: -1.0, lean: 0.08 }),
  // no chão, abraçando o fuzil: coxa 40° acima da horizontal, canela até o chão; o corpo desce até o quadril ficar a 0,04 (DY_POSE)
  sentadoChao: (t) => ({ pE: -2.27, pD: -2.2, jE: 1.78, jD: 1.61, bE: -0.95 + Math.sin(t * 0.8) * 0.02, cE: -1.15, bD: -0.8, cD: -1.35, lean: 0.12 }),
  monta: () => ({ pE: -1.25, pD: -1.25, jE: 1.25, jD: 1.25, bE: -0.55, cE: -0.8, bD: -0.55, cD: -0.8, lean: -0.03 }),
  montaSabre: (t) => ({ pE: -1.25, pD: -1.25, jE: 1.25, jD: 1.25, bE: -0.55, cE: -0.8, bD: -2.5 + Math.sin(t * 3) * 0.2, cD: -0.3, lean: 0.05 }),
};

const DY_POSE = { sentadoChao: -0.23, ouvidoNoChao: -0.2 };   // quanto o corpo desce (em altura de boneco) para a pose apoiar no chão

export function construirObjetos(cena, { scene, altura, r, matPadrao, texBandeira, atualizadores }) {
  // piso de cada casa de portal: o ponto mais alto do terreno sob o cômodo (o terreno nunca atravessa o piso); quem está dentro pisa nele
  const pisos = (cena.portais || []).map((pt) => {
    const W = pt.largura ?? 18, fd = pt.fundo ?? 16, a = (pt.rot ?? 0) * Math.PI / 180, ca = Math.cos(a), sa = Math.sin(a); let m = -1e9;
    for (let i = 0; i <= 10; i++) for (let j = 0; j <= 10; j++) { const lx = (i / 10 - 0.5) * W, lz = (j / 10) * fd; m = Math.max(m, altura(pt.pos[0] + lx * ca + lz * sa, pt.pos[1] - lx * sa + lz * ca)); }
    return m + 0.06;
  });
  if (cena._mostrarPiso) console.warn('piso dos portais', JSON.stringify(pisos.map((p) => +p.toFixed(3))));
  const entre = (a, b) => a + (b - a) * r();
  const escolha = (l) => l[Math.floor(r() * l.length) % l.length];
  const defOf = (t) => (t === 'sertanejo' ? DEF_SERTANEJO : DEF_FARDA);

  // --- heróis e figurantes com nome: {tipo, kit, pos, olha, escala, pose, cavalo, caminho:{pontos, inicio, vel}, some:t} ---
  const herois = (cena.herois || []).map((h) => {
    const m = { ...vestir({ ...defOf(h.tipo), ...(h.def || {}) }, escolha), arma: h.arma ?? null, ...(h.kit || {}) };
    if (h.cor) m.cores = { ...m.cores, ...h.cor };
    return { h, m, curva: h.caminho ? new THREE.CatmullRomCurve3(h.caminho.pontos.map(([x, z]) => new THREE.Vector3(x, 0, z))) : null };
  });
  const cavaleiros = [];
  for (const c of cena.cavalaria || []) {
    const curva = new THREE.CatmullRomCurve3(c.pontos.map(([x, z]) => new THREE.Vector3(x, 0, z)));
    for (let i = 0; i < (c.n ?? 8); i++) {
      cavaleiros.push({ h: { caminho: { ...(c.t0 !== undefined ? { t0: c.t0 } : {}), inicio: (c.inicio ?? 0) - Math.floor(i / (c.colunas ?? 3)) * (c.espaco ?? 2.2), vel: c.vel ?? 6, lat: ((i % (c.colunas ?? 3)) - ((c.colunas ?? 3) - 1) / 2) * (c.largura ?? 1.5) }, escala: c.escala ?? 1.35, pose: c.pose || 'monta', cavalo: { cor: escolha(c.pelagem || ['#5a3820', '#6e4526', '#2c1c12', '#8a5a30', '#d8d0c0']) } },
        m: { ...vestir({ ...defOf(c.tipo), ...(c.def || {}) }, escolha), arma: c.arma ?? 'sabre' }, curva, fase: r() * 6.28 });
    }
  }
  const todos = [...herois, ...cavaleiros];
  if (todos.length) {
    todos.forEach((p, i) => { p.m._rotulo = `${i}:${p.h.tipo || (p.h.cavalo ? 'cavaleiro' : '')}${p.h.pose ? '/' + p.h.pose : ''}`; });
    const elenco = new Elenco(todos.map((p) => p.m), { scene, matPadrao, nome: 'heróis' });
    const nCav = todos.filter((p) => p.h.cavalo).length;
    let corpos = null, pernas = null, gc = null;
    if (nCav) {
      gc = geoCavalo(); const mat = matFixo(matPadrao), c = new THREE.Color();
      corpos = new THREE.InstancedMesh(gc.corpo, mat, nCav); pernas = gc.pernas.map((g) => new THREE.InstancedMesh(g, mat, nCav));
      for (const im of [corpos, ...pernas]) { im.castShadow = im.receiveShadow = true; im.frustumCulled = false; scene.add(im); }
      let k = 0; for (const p of todos) if (p.h.cavalo) { p.iC = k; c.set(p.h.cavalo.cor || '#6e4526'); corpos.setColorAt(k, c); pernas.forEach((im) => im.setColorAt(k, c)); k++; }
      corpos.instanceColor.needsUpdate = true; pernas.forEach((im) => { im.instanceColor.needsUpdate = true; });
    }
    const o = new THREE.Object3D(), A = new THREE.Matrix4(), Bm = new THREE.Matrix4(), Cm = new THREE.Matrix4(), Sm = new THREE.Matrix4(), v = new THREE.Vector3(), tg = new THREE.Vector3(), w3 = new THREE.Vector3();
    todos.forEach((p, i) => { if (p.curva) p.L = p.curva.getLength(); if (p.fase === undefined) p.fase = p.h.fase ?? (i * 2.39996) % 6.2832; });
    // onde está no tempo t: {x, z, ry, vel, voltas da passada, amp, corre, rit (0 parado, 1 no passo cheio), hx, hz (direção)}.
    // No caminho, a arrancada em t0 e as paradas (em "para", no fim do caminho e na queda) são suaves: a velocidade vai a zero sem tranco.
    const noCaminho = (p, t, gait, es) => {
      const { h, curva } = p, c = h.caminho, vc = c.vel ?? 3, v0 = Math.abs(vc), t0 = c.t0 ?? 0;
      let d0 = c.t0 !== undefined ? FREIO : 0, tF = c.para ?? 1e9, d1 = FREIO;
      if (h.cai !== undefined) { const tc = h.cai + (h.cavalo ? 0.6 : 0.2); if (tc < tF) { tF = tc; d1 = h.cavalo ? 0.6 : 0.2; } }
      if (tF - t0 < d0 + d1) { const k = Math.max(0, tF - t0) / (d0 + d1); d0 *= k; d1 *= k; }
      const t1 = sb(t, t0, d0), te = Math.max(t0, sc(t1, tF, d1)), kt = sbv(t, t0, d0) * scv(t1, tF, d1);
      const ini = c.inicio ?? 0, s = ini + vc * (te - t0), dS = Math.max(1e-3, v0 * FREIO), L = p.L;
      const s1 = ini < 0 ? sb(s, 0, dS) : s, s2 = sc(s1, L, dS), ks = (ini < 0 ? sbv(s, 0, dS) : 1) * scv(s1, L, dS);
      const u = Math.min(1, Math.max(0, s2 / L)); curva.getPointAt(u, v); curva.getTangentAt(u, tg);
      const lat = c.lat ?? 0, G = gait(v0, es), rit = kt * ks;
      return { x: v.x - tg.z * lat, z: v.z + tg.x * lat, ry: Math.atan2(tg.x, tg.z), vel: v0 * rit, voltas: s2 / G.ciclo, amp: G.amp * rit, corre: G.corre * rit, rit, hx: tg.x, hz: tg.z };
    };
    const parado0 = (h) => { const ry = rad(h.olha ?? 0); return { x: h.pos[0], z: h.pos[1], ry, vel: 0, voltas: 0, amp: 0, corre: 0, rit: 0, hx: Math.sin(ry), hz: Math.cos(ry) }; };
    // fuga {t, vel, dir: [x, z] | pontos: [[x, z], ...], acel}: em t larga o caminho e corre, acelerando em "acel" s e virando o corpo junto
    const mover = (p, t, gait, es) => {
      const { h } = p, f = h.fuga;
      if (!f || t <= f.t) return p.curva ? noCaminho(p, t, gait, es) : parado0(h);
      const b = p._fb || (p._fb = p.curva ? noCaminho(p, f.t, gait, es) : parado0(h));
      const a = f.acel ?? 0.45, vF = f.vel ?? 5, GF = gait(vF, es), tq = h.cai !== undefined ? Math.max(f.t, sc(t, h.cai + 0.2, 0.2)) : t, tau = tq - f.t, v0 = b.vel;
      const g1 = tau < a ? tau - tau * tau / (2 * a) : a / 2, hF = tau < a ? vF * tau * tau / (2 * a) : vF * (tau - a / 2);
      let x = b.x + b.hx * v0 * g1, z = b.z + b.hz * v0 * g1, dx, dz;
      if (f.pontos) {
        if (!p._fc) { p._fc = new THREE.CatmullRomCurve3([[b.x, b.z], ...f.pontos].map(([px, pz]) => new THREE.Vector3(px, 0, pz))); p._fL = p._fc.getLength(); }
        const uf = Math.min(1, hF / p._fL), resto = Math.max(0, hF - p._fL); p._fc.getPointAt(uf, v); p._fc.getTangentAt(uf, tg);
        x += v.x - b.x + tg.x * resto; z += v.z - b.z + tg.z * resto; dx = tg.x; dz = tg.z;
      } else { const n = Math.hypot(f.dir[0], f.dir[1]) || 1; dx = f.dir[0] / n; dz = f.dir[1] / n; x += dx * hF; z += dz * hF; }
      const k = Math.min(1, tau / a), kk = suave(k), kc = h.cai !== undefined ? scv(t, h.cai + 0.2, 0.2) : 1;
      const vel = Math.hypot(b.hx * v0 * (1 - k) + dx * vF * k, b.hz * v0 * (1 - k) + dz * vF * k) * kc, rit = lerp(b.rit, Math.min(1, vel / vF), kk);
      return { x, z, ry: angLerp(b.ry, Math.atan2(dx, dz), suave(tau / Math.max(a, 0.3))), vel, voltas: b.voltas + (v0 * g1 + hF) / GF.ciclo, amp: lerp(b.amp, GF.amp * Math.min(1, vel / vF), kk), corre: lerp(b.corre, GF.corre, kk), rit, hx: dx, hz: dz };
    };
    const QUEDA_A = { pE: -0.9, pD: -0.5, jE: 0.9, jD: 0.5, bE: -2.3, bD: -1.2, cE: -0.3, cD: -0.5, lean: -0.1 }, DEITADO = { pE: -0.25, pD: 0.08, jE: 0.4, jD: 0.15, bE: -2.6, bD: -0.35, cE: -0.25, cD: -0.6 };
    atualizadores.push((t) => {
      for (const p of todos) {
        const { h, m } = p, es = h.escala ?? 1.35;
        if (h.some !== undefined && t >= h.some) { elenco.esconder(m); if (p.iC !== undefined) { corpos.setMatrixAt(p.iC, Sm.makeScale(0, 0, 0)); pernas.forEach((im) => im.setMatrixAt(p.iC, Sm)); } continue; }
        const gait = h.cavalo ? galope : passada, M = mover(p, t, gait, es), { x, z, ry } = M, tf = t + p.fase;
        const y = h.piso !== undefined ? pisos[h.piso] : altura(x, z), fz = M.voltas * 6.2832 + p.fase, sf = Math.sin(fz), tc = h.cai !== undefined ? t - h.cai : -1;
        if (h.cavalo) {
          // cavalo: passo ou galope pela distância; quando o cavaleiro cai, ergue a frente (pivô nas patas de trás) e freia em 1,2 s
          const em = tc > 0 ? Math.sin(Math.PI * Math.min(1, tc / 1.0)) : 0, th = -0.32 * em, inc = Math.sin(fz * 2) * 0.05 * M.corre;
          const bob = Math.abs(sf) * (0.012 + 0.058 * M.corre) * Math.min(1, M.rit * 1.5), cH = 0.26 * es, oy = -cH * Math.sin(th), oz = cH * (Math.cos(th) - 1);
          o.position.set(x + oz * Math.sin(ry), y + bob + oy, z + oz * Math.cos(ry)); o.rotation.set(inc + th, ry, 0, 'YXZ'); o.scale.setScalar(es); o.updateMatrix();
          corpos.setMatrixAt(p.iC, o.matrix);
          pernas.forEach((im, i) => { let ang = Math.sin(fz + [0, Math.PI, Math.PI * 0.6, Math.PI * 1.6][i]) * M.amp; ang = i < 2 ? lerp(ang, -0.8, em) : lerp(ang, 0, em) - th; A.makeTranslation(0, ALTA, gc.z[i]); Bm.makeRotationX(ang); Cm.makeTranslation(0, -ALTA, -gc.z[i]); im.setMatrixAt(p.iC, Sm.copy(o.matrix).multiply(A).multiply(Bm).multiply(Cm)); });
          if (tc <= 0) {
            o.position.set(x, y + bob + 0.42 * es, z); o.rotation.set(inc * 0.6, ry, 0, 'YXZ'); o.updateMatrix();
            elenco.pose(m, o.matrix, POSES[h.pose || 'monta'](tf));
          } else {
            // o cavaleiro cai: sobe e sai pelo lado nos primeiros 0,3 s, depois despenca de costas e quica; o pivô é o quadril
            const R0 = p._r0 || (p._r0 = mover(p, h.cai + 0.3, gait, es)), lado = h.ladoQueda ?? 1, ra = tc < 0.3 ? ry : R0.ry;
            const k1 = suave(tc / 0.3), k2 = Math.min(1, Math.max(0, (tc - 0.25) / 0.5)), k2s = suave(k2), q = tc > 0.75 && tc < 0.97 ? Math.sin(Math.PI * (tc - 0.75) / 0.22) * 0.035 * es : 0;
            const sx = Math.cos(ra) * lado, sz = -Math.sin(ra) * lado, lat = es * (0.5 * k1 + 0.25 * k2s), drift = R0.vel * 0.22 * k2s;
            const ax = (tc < 0.3 ? x : R0.x) + sx * lat + Math.sin(ra) * drift, az = (tc < 0.3 ? z : R0.z) + sz * lat + Math.cos(ra) * drift;
            const hy = lerp((tc < 0.3 ? y + bob : altura(R0.x, R0.z)) + (0.42 + QUADRIL + 0.1 * k1) * es, altura(ax, az) + 0.065 * es, k2 * k2) + q;
            o.rotation.set(-0.35 * k1 - 1.15 * k2 * k2, ra - lado * 0.6 * k2s, -lado * (0.45 * k1 * (1 - k2) + 0.1 * k2), 'YXZ'); w3.set(0, QUADRIL * es, 0).applyEuler(o.rotation);
            o.position.set(ax - w3.x, hy - w3.y, az - w3.z); o.updateMatrix();
            elenco.pose(m, o.matrix, mistura(mistura(POSES[h.pose || 'monta'](tf), QUEDA_A, k1), DEITADO, suave((tc - 0.7) / 0.4)));
          }
        } else if (tc > 0) {
          // queda a pé: os joelhos dobram, cai sentado e deita de costas (0,75 s), com um quique pequeno; o pivô é o quadril
          const k1 = suave(tc / 0.3), k2 = suave((tc - 0.22) / 0.5), q = tc > 0.72 && tc < 0.9 ? Math.sin(Math.PI * (tc - 0.72) / 0.18) * 0.025 * es : 0;
          o.rotation.set(-1.5 * k2, ry, 0, 'YXZ'); o.scale.setScalar(es); w3.set(0, QUADRIL * es, 0).applyEuler(o.rotation);
          o.position.set(x - w3.x, y + lerp(QUADRIL * es * (1 - 0.35 * k1), 0.065 * es, k2) + q - w3.y, z - w3.z); o.updateMatrix();
          elenco.pose(m, o.matrix, mistura({ pE: -0.7 * k1, pD: -0.55 * k1, jE: 1.2 * k1, jD: 1.0 * k1, bE: -0.6 * k1, bD: -0.4 * k1, cE: -0.5, cD: -0.5 }, DEITADO, k2));
        } else {
          // a pé: pernas pela distância, braço oposto à perna (o fuzil vai no ombro), sobe-e-desce e inclinação na corrida
          const P0 = POSES[h.pose || 'parado'](tf), am = M.amp, cr = M.corre, solto = !h.pose || h.pose === 'parado' || h.pose === 'espera';
          const pernas = h.carregado ? {} : { pE: sf * am, pD: -sf * am, jE: (0.1 + Math.max(0, Math.sin(fz + 1.2)) * (0.7 + 0.5 * cr)) * M.rit, jD: (0.1 + Math.max(0, -Math.sin(fz + 1.2)) * (0.7 + 0.5 * cr)) * M.rit };
          const braco = !m.arma ? { bE: -sf * am * 0.9, cE: -0.3 - 0.9 * cr, bD: sf * am * 0.9, cD: -0.3 - 0.9 * cr } : m.arma === 'fuzil' || m.arma === 'trabuco' ? { bE: -sf * am * 0.9, cE: -0.3 - 0.8 * cr, bD: 0.12, cD: -2.75 } : { bD: -0.4 - 0.2 * cr, cD: -1.3, bE: -sf * am * 0.9, cE: -0.3 - 0.8 * cr };
          const Pm = solto ? { ...P0, ...braco, ...pernas, lean: 0.03 + 0.1 * cr } : { ...P0, ...pernas, lean: (P0.lean ?? 0) + 0.06 * cr };
          const bob = (h.carregado ? 0 : Math.abs(sf) * (0.012 + 0.03 * cr) * es * M.rit), esp = h.pose === 'espera', bal = h.balanca ?? (esp ? 0.016 : 0);
          o.position.set(x, y + bob + (h.dy ?? DY_POSE[h.pose] ?? 0) * es, z); o.rotation.set(0, ry + (esp ? 0.07 * Math.sin(tf * 0.31) : 0), bal * Math.sin(tf * 0.9), 'YXZ'); o.scale.setScalar(es); o.updateMatrix();
          elenco.pose(m, o.matrix, mistura(P0, Pm, suave(Math.min(1, M.rit * 1.6))));
        }
      }
      elenco.fim();
      if (corpos) { corpos.instanceMatrix.needsUpdate = true; pernas.forEach((im) => { im.instanceMatrix.needsUpdate = true; }); }
    });
  }

  // --- estáticos ---
  const matV = matPadrao({ vertexColors: true, flatShading: false });
  const por = (g, x, z, rot = 0, esc = 1, dy = 0) => { const me = new THREE.Mesh(g, matV); me.position.set(x, altura(x, z) + dy, z); me.rotation.y = rad(rot); me.scale.setScalar(esc); me.castShadow = me.receiveShadow = true; scene.add(me); return me; };
  for (const b of cena.barracas || []) {
    // acampamento: barraca de lona em A com mastro, em fileiras
    const g = (() => { const tela = new THREE.CylinderGeometry(0.02, 1, 1.05, 3, 1); tela.rotateY(Math.PI / 6); tela.scale(0.9, 1, 1.5); tela.translate(0, 0.52, 0); return juntar([pintar(tela, b.cor || '#e9dfc4'), cilindro(0.015, 0.015, 1.4, 0, 0.7, 1.32, '#5a4028', 5), caixa(0.5, 0.7, 0.02, 0, 0.32, 1.36, '#3a2a1a')]); })();
    const tendas = [];
    for (let i = 0; i < (b.n ?? 1); i++) { const c = b.colunas ?? 6, x = b.pos[0] + (i % c) * (b.espaco ?? 3) + entre(-0.3, 0.3), z = b.pos[1] + Math.floor(i / c) * (b.espaco ?? 3) * 1.2 + entre(-0.3, 0.3); tendas.push(por(g, x, z, b.rot ?? 0, b.escala ?? 1.2)); }
    // desmonta {t, dur}: as barracas vêm abaixo em fila, da primeira fileira para a última: o mastro sai, a lona desaba de lado e fica
    // dobrada no chão (nada some na frente da câmera)
    if (b.desmonta) { const ord = tendas.slice().sort((a2, c2) => a2.position.z - c2.position.z), n2 = ord.length, es2 = b.escala ?? 1.2; ord.forEach((me, k) => { me.userData.y0 = me.position.y; me.userData.lado = (k * 7) % 3 === 1 ? -1 : 1; }); atualizadores.push((t) => { ord.forEach((me, k) => { const q = suave((t - b.desmonta.t - (b.desmonta.dur ?? 6) * k / n2) / 0.7), cai = Math.sin(Math.min(1, q) * Math.PI) * 0.22 * me.userData.lado; me.scale.set(es2 * (1 + 0.16 * q), es2 * (1 - 0.92 * q), es2 * (1 + 0.08 * q)); me.rotation.z = cai; me.position.y = me.userData.y0 + 0.02 * q; }); }); }
  }
  for (const k of cena.cruzes || []) { const h = k.altura ?? 3; por(juntar([caixa(0.16, h, 0.16, 0, h / 2, 0, k.cor || '#6a4524'), caixa(h * 0.5, 0.16, 0.16, 0, h * 0.72, 0, k.cor || '#6a4524')]), k.pos[0], k.pos[1], k.rot ?? 0); }
  // trincheira: valeta escura com muro de pedra na frente, ao longo de uma linha
  for (const tr of cena.trincheiras || []) {
    const curva = new THREE.CatmullRomCurve3(tr.pontos.map(([x, z]) => new THREE.Vector3(x, 0, z))), L = curva.getLength(), n = Math.round(L / 0.55), v = new THREE.Vector3(), tg = new THREE.Vector3();
    const pedra = (() => { const g = new THREE.DodecahedronGeometry(0.36, 0); g.scale(1, 0.7, 0.8); return pintar(g, '#ffffff'); })();
    const im = new THREE.InstancedMesh(pedra, matPadrao({ vertexColors: true, flatShading: true }), n * 2), o = new THREE.Object3D(), c = new THREE.Color();
    for (let i = 0; i < n * 2; i++) { curva.getPointAt((i % n) / n, v); curva.getTangentAt((i % n) / n, tg); const x = v.x - tg.z * entre(-0.1, 0.1), z = v.z + tg.x * entre(-0.1, 0.1); o.position.set(x, altura(x, z) + (i < n ? 0.14 : 0.5), z); o.rotation.set(r() * 3, r() * 3, r() * 3); o.scale.setScalar(entre(0.7, 1.25)); o.updateMatrix(); im.setMatrixAt(i, o.matrix); im.setColorAt(i, c.set(escolha(tr.cores || ['#8f7a64', '#ab947a', '#6e5e50', '#a0694a']))); }
    im.instanceColor.needsUpdate = true; im.castShadow = im.receiveShadow = true; scene.add(im);
  }

  // --- porteira de fazenda: dois mourões e cinco travessas; pode ficar aberta ({aberta: graus}) ---
  for (const pt of cena.porteiras || []) {
    const es = pt.escala ?? 1.6, cor = pt.cor || '#6a4a2c', g0 = new THREE.Group(); g0.position.set(pt.pos[0], altura(pt.pos[0], pt.pos[1]), pt.pos[1]); g0.rotation.y = rad(pt.rot ?? 0); g0.scale.setScalar(es);
    const fixo = juntar([caixa(0.16, 1.5, 0.16, -1.4, 0.75, 0, cor), caixa(0.16, 1.5, 0.16, 1.4, 0.75, 0, cor), caixa(3.0, 0.09, 0.1, 0, 1.46, 0, '#5a3e24')]);
    const fol = juntar([0.24, 0.5, 0.76, 1.02, 1.26].map((y) => caixa(2.62, 0.08, 0.05, 1.31, y, 0, cor)).concat([caixa(0.07, 1.2, 0.05, 0.05, 0.74, 0, cor), caixa(0.07, 1.2, 0.05, 2.55, 0.74, 0, cor), caixa(0.07, 1.5, 0.04, 1.3, 0.74, 0, cor, 1.0)]));
    const mf = new THREE.Mesh(fixo, matV), mp = new THREE.Mesh(fol, matV); mp.position.set(-1.3, 0, 0); mp.rotation.y = rad(pt.aberta ?? 0);
    for (const q of [mf, mp]) { q.castShadow = q.receiveShadow = true; q.userData.classe = 7; g0.add(q); }
    scene.add(g0);
  }
  // --- casa solta, com porta: para uma ação de perto, fora do sorteio do arraial ---
  for (const ca of cena.casas || []) {
    const es = ca.escala ?? 2.2, w = 1.9, d = 1.7, h = 1.05, cor = ca.cor || '#c49a62', tel = ca.telhado || '#7e5430', teto = new THREE.CylinderGeometry(0.02, 1, 0.55, 4, 1); teto.rotateY(Math.PI / 4); teto.scale(w * 0.78, 1, d * 0.78); teto.translate(0, h + 0.27, 0);
    // porta: pintada na parede ou, com "abre" (tempo), numa dobradiça à parte que abre para dentro e mostra o vão escuro (alguém entra)
    const folhaPorta = caixa(0.46, 0.76, 0.03, 0, 0.38, d / 2 + 0.01, ca.porta || '#2a1a0e'), vao = caixa(0.44, 0.74, 0.02, 0, 0.37, d / 2 + 0.006, '#0a0705');
    const me = new THREE.Mesh(juntar([caixa(w, h, d, 0, h / 2, 0, cor), pintar(teto, tel), ca.abre === undefined ? folhaPorta : vao, caixa(0.3, 0.26, 0.03, -0.6, 0.62, d / 2 + 0.01, '#3a2a18')]), matV);
    if (ca.abre !== undefined) {
      const dob = new THREE.Group(), folha = new THREE.Mesh(caixa(0.46, 0.76, 0.03, 0.23, 0.38, 0, ca.porta || '#2a1a0e'), matV);
      dob.position.set(-0.23, 0, d / 2 + 0.025); folha.castShadow = folha.receiveShadow = true; folha.userData.classe = 8; dob.add(folha); me.add(dob);
      atualizadores.push((t) => { dob.rotation.y = 1.85 * suave((t - ca.abre) / (ca.abreDur ?? 0.3)); });
    }
    me.position.set(ca.pos[0], altura(ca.pos[0], ca.pos[1]), ca.pos[1]); me.rotation.y = rad(ca.rot ?? 0); me.scale.setScalar(es); me.castShadow = me.receiveShadow = true; me.userData.classe = 8; scene.add(me);
  }
  // --- luz de ponto (igreja acesa de noite) e fila de lampiões ao longo de uma estrada ---
  for (const lz of cena.luzesPonto || []) {
    const pl = new THREE.PointLight(lz.cor || '#ffcf8a', lz.forca ?? 200, lz.alcance ?? 40, lz.queda ?? 1.6); pl.position.set(lz.pos[0], lz.pos[1] + (lz.piso !== undefined ? pisos[lz.piso] : 0), lz.pos[2]); scene.add(pl);
    // chama: a lamparina em si; ate: apaga nesse tempo; tremor: a luz treme
    const chama = lz.chama ? new THREE.Mesh(new THREE.SphereGeometry(lz.chama, 8, 6), new THREE.MeshBasicMaterial({ color: '#ffd27a', toneMapped: false })) : null; if (chama) { chama.position.copy(pl.position); chama.userData.classe = 1; scene.add(chama); }
    if (lz.ate !== undefined || lz.tremor) atualizadores.push((t) => { const on = lz.ate === undefined || t < lz.ate, fl = lz.tremor ? 1 + lz.tremor * Math.sin(t * 17.3) + lz.tremor * 0.6 * Math.sin(t * 31.7) : 1; pl.intensity = on ? (lz.forca ?? 200) * fl : 0; if (chama) chama.visible = on; });
  }
  for (const lp of cena.lampioes || []) {
    const curva = new THREE.CatmullRomCurve3(lp.pontos.map(([x, z]) => new THREE.Vector3(x, 0, z))), L = curva.getLength(), esp = lp.espaco ?? 7, n = Math.floor(L / esp), v = new THREE.Vector3(), tg = new THREE.Vector3(), t2 = lp.tam ?? 0.8;
    const im = new THREE.InstancedMesh(new THREE.BoxGeometry(t2, t2, t2), new THREE.MeshBasicMaterial({ color: new THREE.Color(lp.cor || '#ffd98a').multiplyScalar(lp.brilho ?? 1.6), toneMapped: false }), n * 2), o2 = new THREE.Object3D(); im.frustumCulled = false; im.userData.classe = 1;
    for (let i = 0; i < n; i++) { curva.getPointAt((i + 0.5) / n, v); curva.getTangentAt((i + 0.5) / n, tg); for (const s of [-1, 1]) { const x = v.x - tg.z * s * (lp.lado ?? 2.6), z = v.z + tg.x * s * (lp.lado ?? 2.6); o2.position.set(x, altura(x, z) + (lp.altura ?? 2.4), z); o2.updateMatrix(); im.setMatrixAt(i * 2 + (s > 0 ? 1 : 0), o2.matrix); } }
    scene.add(im);
  }
  // --- parede com vão de porta, para olhar de dentro da casa: a câmera fica no cômodo escuro e vê o beco pela porta ---
  for (const pt of cena.portais || []) {
    const [vw, vh] = pt.vao ?? [1.6, 2.5], W = pt.largura ?? 18, H = pt.altura ?? 7, e = 0.4, cor = pt.cor || '#2a1e14', L2 = (W - vw) / 2, fd = pt.fundo ?? 16, bt = pt.batente || '#3e2c1c';
    const g = juntar([caixa(L2, H + 2, e, -(vw / 2 + L2 / 2), H / 2 - 1, 0, cor), caixa(L2, H + 2, e, vw / 2 + L2 / 2, H / 2 - 1, 0, cor), caixa(vw, H - vh, e, 0, vh + (H - vh) / 2, 0, cor), caixa(0.14, vh, 0.5, -vw / 2 - 0.02, vh / 2, 0, bt), caixa(0.14, vh, 0.5, vw / 2 + 0.02, vh / 2, 0, bt), caixa(vw + 0.24, 0.16, 0.5, 0, vh, 0, bt),
      caixa(W, 2.0, fd, 0, -1.0, fd / 2, pt.chao || '#5e4630'), caixa(W, 0.2, fd, 0, H, fd / 2, cor), caixa(0.4, H + 2, fd, -W / 2, H / 2 - 1, fd / 2, cor), caixa(0.4, H + 2, fd, W / 2, H / 2 - 1, fd / 2, cor)]);
    const me = new THREE.Mesh(g, matV); me.position.set(pt.pos[0], pisos[cena.portais.indexOf(pt)], pt.pos[1]); me.rotation.y = rad(pt.rot ?? 0); me.castShadow = me.receiveShadow = true; me.userData.classe = pt.classe ?? 8; scene.add(me);
  }
  // --- entulho: pedra e adobe quebrado numa área; queimado: mancha escura no chão ---
  for (const en of cena.entulhos || []) {
    const n = en.n ?? 70, im = new THREE.InstancedMesh(new THREE.DodecahedronGeometry(0.5, 0), matPadrao({ vertexColors: false, color: en.cor || '#b8a98c', flatShading: true }), n), o2 = new THREE.Object3D(), c = new THREE.Color();
    for (let i = 0; i < n; i++) { const a = r() * 6.283, d = Math.sqrt(r()) * en.raio, x = en.pos[0] + Math.cos(a) * d, z = en.pos[1] + Math.sin(a) * d, tam = entre(0.35, en.tam ?? 1.6) * (1.2 - d / en.raio * 0.6); o2.position.set(x, altura(x, z) + tam * 0.25, z); o2.rotation.set(r() * 3, r() * 3, r() * 3); o2.scale.set(tam, tam * entre(0.5, 1), tam); o2.updateMatrix(); im.setMatrixAt(i, o2.matrix); c.set(escolha(en.cores || ['#b8a98c', '#a8957a', '#c9b89a', '#8c7a60', '#6e5e4a'])); im.setColorAt(i, c); }
    im.castShadow = im.receiveShadow = true; im.userData.classe = 6; scene.add(im);
  }
  // --- rio cheio: uma fita de água ao longo do rio que alarga no tempo e cobre a estrada ---
  if (cena.cheia) {
    const ch = cena.cheia, curva = new THREE.CatmullRomCurve3(ch.pontos.map(([x, z]) => new THREE.Vector3(x, 0, z))), N = 220, v = new THREE.Vector3(), tg = new THREE.Vector3(), base = [];
    for (let i = 0; i <= N; i++) { curva.getPointAt(i / N, v); curva.getTangentAt(i / N, tg); base.push([v.x, v.z, -tg.z, tg.x]); }
    const p = new Float32Array((N + 1) * 6), idx = []; for (let i = 0; i < N; i++) { const a2 = i * 2; idx.push(a2, a2 + 1, a2 + 2, a2 + 1, a2 + 3, a2 + 2); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setIndex(idx);
    const me = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: ch.cor || '#7fb4ac', side: THREE.DoubleSide })); me.frustumCulled = false; me.userData.classe = 11; scene.add(me);
    atualizadores.push((t) => { const q = suave((t - ch.t) / (ch.dur ?? 5)); me.visible = q > 0; if (!me.visible) return; const w = (ch.largura ?? 12) * q; base.forEach(([x, z, nx, nz], i) => { const on = 1 + 0.12 * Math.sin(i * 0.4) + 0.08 * Math.sin(i * 0.11 + 2), ww = w * on, xe = x + nx * ww, ze = z + nz * ww, xd = x - nx * ww, zd = z - nz * ww; p.set([xe, Math.max(altura(xe, ze), altura(x, z)) + 0.28, ze, xd, Math.max(altura(xd, zd), altura(x, z)) + 0.28, zd], i * 6); }); g.attributes.position.needsUpdate = true; });
  }
  // --- seta desenhada no chão, para mostrar o plano antes do tiro: nasce na ponta de trás e corre até a cabeça ---
  for (const se of cena.setas || []) {
    const curva = new THREE.CatmullRomCurve3(se.pontos.map(([x, z]) => new THREE.Vector3(x, 0, z))), Ls = curva.getLength(), N = 120, w0 = se.largura ?? 1.6, cab = se.ponta ?? w0 * 4, v = new THREE.Vector3(), tg = new THREE.Vector3();
    const fita = (extra, dy, cor) => {
      const p = [], idx = [];
      for (let i = 0; i <= N; i++) { const u = i / N, s = u * Ls; curva.getPointAt(u, v); curva.getTangentAt(u, tg); const emCab = s > Ls - cab, w = (emCab ? (Ls - s) / cab * w0 * 1.5 : w0 * (0.5 + 0.03 * Math.sin(s * 2.1))) + extra; const xe = v.x - tg.z * w, ze = v.z + tg.x * w, xd = v.x + tg.z * w, zd = v.z - tg.x * w; p.push(xe, altura(xe, ze) + dy, ze, xd, altura(xd, zd) + dy, zd); if (i) { const a = (i - 1) * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } }
      const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setIndex(idx); g.computeVertexNormals();
      const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: cor, side: THREE.DoubleSide, toneMapped: false, depthTest: false, transparent: true })); m.frustumCulled = false; m.renderOrder = dy > 0.33 ? 6 : 5; m.userData.classe = se.classe ?? 10; scene.add(m); return m;   // desenhada por cima de tudo, como lápis no mapa
    };
    const a = fita(0.32, 0.3, se.borda || '#ecdfc0'), b = fita(0, 0.36, se.cor || '#20170d'), total = N * 6;
    atualizadores.push((t) => { const q = suave((t - (se.t ?? 0)) / (se.dur ?? 1.6)), some = se.some !== undefined ? 1 - suave((t - se.some) / 0.5) : 1, n2 = Math.floor(total * q / 6) * 6; a.visible = b.visible = n2 > 0 && some > 0; a.material.opacity = b.material.opacity = some; a.geometry.setDrawRange(0, n2); b.geometry.setDrawRange(0, n2); });
  }
  // --- ônibus de romeiro: caixa com janelas, indo e vindo na estrada ---
  for (const on of cena.onibus || []) {
    const curva = new THREE.CatmullRomCurve3(on.pontos.map(([x, z]) => new THREE.Vector3(x, 0, z))), L = curva.getLength(), v = new THREE.Vector3(), tg = new THREE.Vector3(), es = on.escala ?? 1.6;
    const g = juntar([caixa(0.9, 0.82, 2.6, 0, 0.62, 0, on.cor || '#c8a24a'), caixa(0.92, 0.26, 2.3, 0, 0.84, 0, '#ffe2a0'), caixa(0.72, 0.3, 0.05, 0, 0.82, 1.31, '#ffe2a0'), caixa(0.94, 0.08, 2.64, 0, 1.06, 0, '#e8e0cc')]);
    // eixo com as duas rodas e uma cruz clara na calota, para se ver girar
    const eixo = juntar([cilindro(0.17, 0.17, 0.96, 0, 0, 0, '#1a1612', 10, 0, Math.PI / 2), caixa(1.0, 0.22, 0.05, 0, 0, 0, '#8a8478'), caixa(1.0, 0.05, 0.22, 0, 0, 0, '#8a8478')]);
    const n = on.n ?? 3, im = new THREE.InstancedMesh(g, matV, n), imE = new THREE.InstancedMesh(eixo, matV, n * 2), o2 = new THREE.Object3D(), Me = new THREE.Matrix4(), Re = new THREE.Matrix4();
    for (const q of [im, imE]) { q.castShadow = true; q.frustumCulled = false; q.userData.classe = 1; scene.add(q); }
    atualizadores.push((t) => {
      for (let i = 0; i < n; i++) {
        const s = (on.inicio ?? 0) + (on.vel ?? 7) * t + i * L / n, u = (((s % L) + L) % L) / L; curva.getPointAt(u, v); curva.getTangentAt(u, tg);
        o2.position.set(v.x, altura(v.x, v.z), v.z); o2.rotation.y = Math.atan2(tg.x, tg.z); o2.scale.setScalar(es); o2.updateMatrix(); im.setMatrixAt(i, o2.matrix);
        [0.8, -0.8].forEach((ez, j) => { Me.makeTranslation(0, 0.17, ez).multiply(Re.makeRotationX(s / (0.17 * es))); imE.setMatrixAt(i * 2 + j, Re.multiplyMatrices(o2.matrix, Me)); });
      }
      im.instanceMatrix.needsUpdate = true; imE.instanceMatrix.needsUpdate = true;
    });
  }
  // --- muro baixo ao longo de uma linha (cemitério) ---
  for (const mu of cena.muros || []) {
    const h = mu.altura ?? 0.9, cor = mu.cor || '#c4ad86', g = [];
    for (let i = 0; i < mu.pontos.length - 1; i++) { const [a, b] = [mu.pontos[i], mu.pontos[i + 1]], L = Math.hypot(b[0] - a[0], b[1] - a[1]), ang = Math.atan2(b[0] - a[0], b[1] - a[1]); const me = new THREE.Mesh(caixa(0.32, h, L + 0.3, 0, h / 2, 0, cor), matV); me.position.set((a[0] + b[0]) / 2, altura((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), (a[1] + b[1]) / 2); me.rotation.y = ang; me.castShadow = me.receiveShadow = true; me.userData.classe = 8; scene.add(me); }
  }
  // --- açude: espelho de água raso; pode nascer no tempo ---
  for (const la of cena.lagos || []) {
    const geo = new THREE.CircleGeometry(1, 48); geo.rotateX(-Math.PI / 2);
    const me = new THREE.Mesh(geo, matPadrao({ color: la.cor || '#86b6aa', transparent: true, opacity: 0.95 })); me.position.set(la.pos[0], altura(la.pos[0], la.pos[1]) + 0.06, la.pos[1]); me.scale.set(la.rx ?? 6, 1, la.rz ?? 4); me.userData.classe = 11; me.receiveShadow = true; scene.add(me);
    if (la.surge) atualizadores.push((t) => { const q = suave((t - la.surge.t) / (la.surge.dur ?? 3)); me.visible = q > 0.002; me.scale.set((la.rx ?? 6) * q, 1, (la.rz ?? 4) * q); });
  }
  // --- roça: linhas de plantio ---
  for (const ro of cena.rocas || []) {
    const g = juntar([caixa(0.3, 0.42, 0.3, 0, 0.21, 0, '#ffffff', 0.4), caixa(0.22, 0.3, 0.22, 0.14, 0.15, 0.1, '#e8e8e8', 1.1)]), L = ro.linhas ?? 8, C = ro.colunas ?? 20, w = ro.w ?? 12, d = ro.d ?? 8, a = rad(ro.rot ?? 0), cs = ro.cores || ['#7f8e50', '#8c9a5a', '#708248', '#98a062'];
    const im = new THREE.InstancedMesh(g, matPadrao({ vertexColors: true, flatShading: true }), L * C), o2 = new THREE.Object3D(), c = new THREE.Color();
    for (let i = 0; i < L * C; i++) { const lx = ((i % C) / (C - 1) - 0.5) * w + entre(-0.05, 0.05), lz = (Math.floor(i / C) / (L - 1) - 0.5) * d, x = ro.pos[0] + lx * Math.cos(a) + lz * Math.sin(a), z = ro.pos[1] - lx * Math.sin(a) + lz * Math.cos(a); o2.position.set(x, altura(x, z), z); o2.rotation.y = r() * 6.28; o2.scale.setScalar(entre(0.8, 1.25)); o2.updateMatrix(); im.setMatrixAt(i, o2.matrix); c.set(escolha(cs)); im.setColorAt(i, c); }
    im.instanceColor.needsUpdate = true; im.castShadow = im.receiveShadow = true; im.userData.classe = 5; scene.add(im);
    if (ro.surge !== undefined) atualizadores.push((t) => { im.visible = t >= ro.surge; });
  }
  // --- bicho: cabras (ou o que a cor disser) soltas numa área ---
  const PESC = [0, 0.48, 0.16];   // base do pescoço: o pivô da cabeça
  const geoBichoCorpo = () => juntar([capsula(0.13, 0.34, 0, 0.42, 0, '#ffffff', Math.PI / 2), capsula(0.032, 0.25, -0.08, 0.15, 0.17, '#e8e8e8'), capsula(0.032, 0.25, 0.08, 0.15, 0.17, '#e8e8e8'), capsula(0.032, 0.25, -0.08, 0.15, -0.17, '#e8e8e8'), capsula(0.032, 0.25, 0.08, 0.15, -0.17, '#e8e8e8')]);
  const geoBichoCabeca = () => juntar([capsula(0.055, 0.14, 0, 0.56, 0.24, '#ffffff', -0.7), esfera(0.075, 0, 0.66, 0.34, '#ffffff', 0.8, 0.85, 1.25, 7), esfera(0.022, -0.05, 0.74, 0.3, '#e0e0e0', 0.7, 1.8, 0.7, 5), esfera(0.022, 0.05, 0.74, 0.3, '#e0e0e0', 0.7, 1.8, 0.7, 5)]).translate(-PESC[0], -PESC[1], -PESC[2]);
  for (const re of cena.rebanhos || []) {
    const n = re.n ?? 30, cs = re.cores || ['#e8dfcc', '#cdbfa6', '#8c7a60', '#5e4c3a', '#f2ebdc'], matB = matPadrao({ vertexColors: true }), im = new THREE.InstancedMesh(geoBichoCorpo(), matB, n), imH = new THREE.InstancedMesh(geoBichoCabeca(), matB, n), o2 = new THREE.Object3D(), c = new THREE.Color(), bichos = [];
    for (let i = 0; i < n; i++) { const a = r() * 6.283, d = Math.sqrt(r()) * re.area[2], x = re.area[0] + Math.cos(a) * d, z = re.area[1] + Math.sin(a) * d, ry = r() * 6.283, esc = (re.escala ?? 1.3) * entre(0.85, 1.15); bichos.push({ x, z, y: altura(x, z), ry, esc, f: (i * 2.39996 + 0.7) % 6.2832, w: 0.22 + ((i * 0.618034) % 1) * 0.3 }); c.set(escolha(cs)); im.setColorAt(i, c); imH.setColorAt(i, c); }
    for (const q of [im, imH]) { q.instanceColor.needsUpdate = true; q.castShadow = q.receiveShadow = true; q.frustumCulled = false; q.userData.classe = 1; scene.add(q); }
    const Hm = new THREE.Matrix4(), Rh = new THREE.Matrix4(), Th = new THREE.Matrix4().makeTranslation(PESC[0], PESC[1], PESC[2]);
    // pasta: a cabeça fica quase sempre baixa e sobe de tempos em tempos, mastigando; o corpo vira devagar
    const pastar = (t) => {
      bichos.forEach((b, i) => {
        const baixa = suave((Math.sin(t * b.w + b.f) + 0.35) / 0.5);
        o2.position.set(b.x, b.y, b.z); o2.rotation.set(0, b.ry + 0.25 * Math.sin(t * 0.09 + b.f * 1.7), 0); o2.scale.setScalar(b.esc); o2.updateMatrix(); im.setMatrixAt(i, o2.matrix);
        Hm.multiplyMatrices(o2.matrix, Th).multiply(Rh.makeRotationX(lerp(-0.1, 1.45, baixa) + 0.06 * Math.sin(t * 2.3 + b.f))); imH.setMatrixAt(i, Hm);
      });
      im.instanceMatrix.needsUpdate = true; imH.instanceMatrix.needsUpdate = true;
    };
    pastar(0); atualizadores.push(pastar);
  }
  // --- tropa de burros em fila, com carga: anda por um caminho; cada um pode cair ({quedas: {índice: t}}); a fila inteira empaca em "para" ---
  for (const tb of cena.tropas || []) {
    const curva = new THREE.CatmullRomCurve3(tb.pontos.map(([x, z]) => new THREE.Vector3(x, 0, z))), L = curva.getLength(), n = tb.n ?? 12, es = tb.escala ?? 2.0, esp = tb.espaco ?? 1.9, v = new THREE.Vector3(), tg = new THREE.Vector3();
    // burro: tronco, pescoço curto, cabeça grande e orelha comprida; pernas com pivô no alto, que andam de verdade. Boi: chifre no lugar da orelha.
    const ALT = 0.42, zP = [0.2, 0.2, -0.2, -0.2], xP = [-0.075, 0.075, -0.075, 0.075];
    const cabeca = tb.boi ? [capsula(0.014, 0.13, -0.08, 0.86, 0.36, '#e8e0cc', 0, 0.9), capsula(0.014, 0.13, 0.08, 0.86, 0.36, '#e8e0cc', 0, -0.9)] : [capsula(0.018, 0.14, -0.05, 0.93, 0.33, '#ffffff', -0.25), capsula(0.018, 0.14, 0.05, 0.93, 0.33, '#ffffff', -0.25)];
    const g = tb.lhama ? juntar([capsula(0.115, 0.32, 0, 0.5, 0, '#ffffff', Math.PI / 2), esfera(0.125, 0, 0.5, -0.17, '#ffffff', 1, 1.05, 1.05, 8), esfera(0.125, 0, 0.51, 0.15, '#ffffff', 1, 1.05, 1, 8), capsula(0.05, 0.3, 0, 0.74, 0.26, '#ffffff', 0.16), esfera(0.07, 0, 0.94, 0.31, '#ffffff', 0.8, 0.85, 1.25, 7), esfera(0.03, 0, 0.92, 0.39, '#5a4632', 0.8, 0.7, 1, 5), capsula(0.012, 0.09, -0.035, 1.03, 0.29, '#ffffff', -0.1), capsula(0.012, 0.09, 0.035, 1.03, 0.29, '#ffffff', -0.1), esfera(0.03, 0, 0.56, -0.3, '#ffffff', 1, 1.2, 0.8, 5)]) : juntar([capsula(0.12, 0.36, 0, 0.5, 0, '#ffffff', Math.PI / 2), esfera(0.13, 0, 0.52, 0.17, '#ffffff', 1, 1.05, 1, 8), esfera(0.135, 0, 0.53, -0.18, '#ffffff', 1, 1.05, 1.05, 8), capsula(0.06, 0.16, 0, 0.66, 0.27, '#ffffff', -0.8), esfera(0.075, 0, 0.79, 0.38, '#ffffff', 0.75, 0.85, 1.5, 7), esfera(0.042, 0, 0.75, 0.47, '#d9d2c2', 0.85, 0.8, 1, 6), capsula(0.012, 0.2, 0, 0.48, -0.33, '#2a241c', 0.35), ...cabeca]);
    const carga = juntar([caixa(0.26, 0.05, 0.34, 0, 0.645, -0.02, '#6a4a2e'), caixa(0.1, 0.2, 0.26, -0.19, 0.52, -0.02, tb.corCarga || '#d8c8a0'), caixa(0.1, 0.2, 0.26, 0.19, 0.52, -0.02, '#c4ad80'), esfera(0.09, 0, 0.72, -0.02, tb.corCarga || '#d8c8a0', 1.3, 0.75, 1.25, 7)]);
    const perna = (x, z) => juntar([capsula(0.03, 0.18, x, ALT - 0.12, z, '#ffffff'), capsula(0.02, 0.16, x, ALT - 0.31, z, '#ffffff'), cilindro(0.026, 0.028, 0.035, x, 0.018, z, '#1e1812', 6)]);
    const cores = tb.cores || ['#6e5a48', '#7a6652', '#5e4c3c', '#8a7660', '#6a5848'], c = new THREE.Color(), oB = new THREE.Object3D(), A0 = new THREE.Matrix4(), B0 = new THREE.Matrix4(), C0 = new THREE.Matrix4(), zero = new THREE.Matrix4().makeScale(0, 0, 0);
    const imB = new THREE.InstancedMesh(g, matPadrao({ vertexColors: true }), n), imC = tb.semCarga ? null : new THREE.InstancedMesh(carga, matV, n), imP = xP.map((x, j) => new THREE.InstancedMesh(perna(x, zP[j]), matPadrao({ vertexColors: true }), n));
    for (let i = 0; i < n; i++) { c.set(escolha(cores)); imB.setColorAt(i, c); imP.forEach((q) => q.setColorAt(i, c)); }
    imB.instanceColor.needsUpdate = true; imP.forEach((q) => { q.instanceColor.needsUpdate = true; });
    for (const q of [imB, imC, ...imP]) { if (!q) continue; q.castShadow = q.receiveShadow = true; q.frustumCulled = false; q.userData.classe = 1; scene.add(q); }
    (globalThis.__figuras ||= []).push({ tipo: 'instancias', nome: tb.lhama ? 'lhamas' : tb.boi ? 'boiada' : 'burros', im: imB, n });
    const quedas = tb.quedas || {}, Mx = new THREE.Matrix4(), Fx = new THREE.Matrix4(), Px = new THREE.Matrix4(), Lx = new THREE.Matrix4(), Sx = new THREE.Matrix4();
    // passo do burro (e do boi): andando, 0,42 rad e ciclo de 0,65·escala; acima de 1·escala por segundo, galope (0,8 rad, até 2,8 ciclos/s)
    const passoB = (vv) => (vv > 1.0 * es ? { amp: 0.8, ciclo: Math.max(1.9 * es, vv / 2.8), bob: 0.1 } : { amp: 0.42, ciclo: 0.65 * es, bob: 0.025 });
    const vA = tb.velAntes ?? 0, vB = tb.vel ?? 1.7, GA = passoB(vA), GB = passoB(vB), temT0 = tb.t0 !== undefined;
    atualizadores.push((t) => {
      for (let i = 0; i < n; i++) {
        // tempo de marcha: freia em "para" (a fila empaca) e na queda; no estouro (t0) arranca acelerando em 1 s
        let Te = tb.para !== undefined ? sc(t, tb.para, 0.45) : t, kv = tb.para !== undefined ? scv(t, tb.para, 0.45) : 1;
        if (quedas[i] !== undefined) { kv *= scv(Te, quedas[i] + 0.3, 0.3); Te = sc(Te, quedas[i] + 0.3, 0.3); }
        const sbT = temT0 ? sb(Te, tb.t0, 0.5) - tb.t0 : 0, kB = temT0 ? sbv(Te, tb.t0, 0.5) : 1;
        const vT = temT0 ? vA * Te + (vB - vA) * sbT : vB * Te, voltas = temT0 ? (vA * Te) / GA.ciclo + (vB - vA) * sbT / GB.ciclo : vB * Te / GB.ciclo;
        const s = (tb.inicio ?? 0) + vT - i * esp * es / 2, u = s / L, nasce = tb.aparece === undefined ? 1 : (tb.cresce ?? 0.5) > 0 ? suave((t - tb.aparece - i * 0.03) / (tb.cresce ?? 0.5)) : (t >= tb.aparece ? 1 : 0);   // cresce 0: aparece inteira num quadro (para trocar num corte)
        if (u < 0 || u > 1 || nasce <= 0) { imB.setMatrixAt(i, zero); if (imC) imC.setMatrixAt(i, zero); imP.forEach((q) => q.setMatrixAt(i, zero)); continue; }
        const tq = quedas[i] !== undefined ? t - quedas[i] : -1, k1 = tq > 0 ? suave(tq / 0.3) : 0, k2 = tq > 0 ? suave((tq - 0.25) / 0.5) : 0;
        const amp = lerp(temT0 ? (vA > 0 ? GA.amp : 0) : GB.amp, GB.amp, kB) * kv * (1 - k1), bob = lerp(temT0 ? GA.bob : GB.bob, GB.bob, kB), fp = voltas * 6.2832 + i * 1.3;
        curva.getPointAt(u, v); curva.getTangentAt(u, tg);
        oB.position.set(v.x, altura(v.x, v.z) + Math.abs(Math.sin(fp)) * bob * Math.min(1, amp / 0.4), v.z); oB.rotation.set(0, Math.atan2(tg.x, tg.z), 0); oB.scale.setScalar(es * nasce); oB.updateMatrix();
        // tombo: dobra os joelhos da frente e baixa a frente (0,3 s), depois deita de lado com o pivô na linha dos cascos daquele lado
        const lado = i % 2 ? 1 : -1, px = -0.1 * lado;
        Fx.makeTranslation(px, 0, 0).multiply(Px.makeRotationZ(1.45 * lado * k2)).multiply(Lx.makeTranslation(-px, -0.1 * k1 * (1 - k2), -0.2)).multiply(Px.makeRotationX(0.18 * k1 * (1 - k2))).multiply(Lx.makeTranslation(0, 0, 0.2));
        Mx.multiplyMatrices(oB.matrix, Fx); imB.setMatrixAt(i, Mx); if (imC) imC.setMatrixAt(i, Mx);
        imP.forEach((q, j) => { let ang = Math.sin(fp + (j === 0 || j === 3 ? 0 : Math.PI)) * amp; if (tq > 0) ang += j < 2 ? 1.0 * k1 : -0.55 * k1; A0.makeTranslation(0, ALT, zP[j]); B0.makeRotationX(ang); C0.makeTranslation(0, -ALT, -zP[j]); q.setMatrixAt(i, Sx.copy(Mx).multiply(A0).multiply(B0).multiply(C0)); });
      }
      imB.instanceMatrix.needsUpdate = true; if (imC) imC.instanceMatrix.needsUpdate = true; imP.forEach((q) => { q.instanceMatrix.needsUpdate = true; });
    });
  }
  // --- fogo: carga queimando, com coluna de fumaça. Cada um nasce num tempo ---
  if ((cena.fogos || []).length) {
    const lista = cena.fogos, N = 9, geoF = new THREE.ConeGeometry(0.34, 1, 6), geoS = new THREE.IcosahedronGeometry(0.5, 1);
    const imF = new THREE.InstancedMesh(geoF, new THREE.MeshBasicMaterial({ color: '#f2a040' }), lista.length * 3), imS = new THREE.InstancedMesh(geoS, matPadrao({ color: '#4a4038', transparent: true, opacity: 0.62, depthWrite: false, flatShading: true }), lista.length * N), oF = new THREE.Object3D();
    imF.frustumCulled = imS.frustumCulled = false; imF.userData.classe = 1; imS.userData.classe = 10; scene.add(imF, imS);
    const yb = lista.map((f) => altura(f.pos[0], f.pos[1]));
    atualizadores.push((t) => {
      lista.forEach((f, k) => {
        const q = suave((t - f.t) / 0.6) * (f.dur !== undefined ? 1 - suave((t - f.t - f.dur) / 2) : 1), es = (f.escala ?? 1.2) * q;
        for (let i = 0; i < 3; i++) { const fl = 0.75 + 0.35 * Math.sin(t * 13 + i * 2.1 + k); oF.position.set(f.pos[0] + (i - 1) * 0.28 * es, yb[k] + 0.5 * es * fl, f.pos[1] + ((i * 7) % 3 - 1) * 0.22 * es); oF.rotation.set(0, i, 0); oF.scale.set(es * (i === 1 ? 1.2 : 0.9), es * fl * (i === 1 ? 1.5 : 1.05), es * (i === 1 ? 1.2 : 0.9)); oF.updateMatrix(); imF.setMatrixAt(k * 3 + i, oF.matrix); }
        const H = f.altura ?? 14;
        for (let i = 0; i < N; i++) { const fa = ((t - f.t) * (f.sobe ?? 1.5) / H + i / N) % 1, y = fa * H; const nasceu = t >= f.t ? 1 : 0; oF.position.set(f.pos[0] + Math.sin(fa * 5 + i) * 0.6 + fa * H * 0.12, yb[k] + 1 + y, f.pos[1] + Math.cos(fa * 4 + i) * 0.5); oF.rotation.set(i, i * 2, 0); oF.scale.setScalar(q * nasceu * (0.5 + fa * 3.4)); oF.updateMatrix(); imS.setMatrixAt(k * N + i, oF.matrix); }
      });
      imF.instanceMatrix.needsUpdate = true; imS.instanceMatrix.needsUpdate = true;
    });
  }
  // --- clarão: tiro à queima-roupa numa porta, relâmpago curto num ponto ---
  if ((cena.claroes || []).length) {
    const lista = cena.claroes, im = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.55, 1), new THREE.MeshBasicMaterial({ color: '#fff0c8' }), lista.length), o2 = new THREE.Object3D(); im.frustumCulled = false; scene.add(im);
    // claroesLuz: até 5 clarões por quadro iluminam o entorno, com luz de verdade
    if (cena.claroesLuz) { const luzes = Array.from({ length: 5 }, () => { const l = new THREE.PointLight('#ffcf90', 0, cena.claroesLuz.alcance ?? 22, 1.5); scene.add(l); return l; }); atualizadores.push((t) => { const vivos = lista.filter((c) => t >= c.t && t < c.t + 0.28); luzes.forEach((l, k) => { const c = vivos[k]; if (!c) { l.intensity = 0; return; } l.position.set(c.pos[0], altura(c.pos[0], c.pos[1]) + 1.6, c.pos[1]); l.intensity = (cena.claroesLuz.forca ?? 160) * Math.sin(Math.min(1, (t - c.t) / 0.28) * Math.PI); }); }); }
    atualizadores.push((t) => { lista.forEach((c, i) => { const d = t - c.t, q = d >= 0 && d < 0.2 ? Math.sin(d / 0.2 * Math.PI) : 0; o2.position.set(c.pos[0], altura(c.pos[0], c.pos[1]) + (c.y ?? 1), c.pos[1]); o2.scale.setScalar(q * (c.escala ?? 2)); o2.updateMatrix(); im.setMatrixAt(i, o2.matrix); }); im.instanceMatrix.needsUpdate = true; });
  }

  // --- armas largadas no chão: aparecem aos poucos numa área (a fuga de Moreira César) ---
  for (const ac of cena.armasChao || []) {
    const g = juntar([cilindro(0.016, 0.02, 0.5, 0, 0.03, 0.2, '#6e4522', 6, Math.PI / 2), cilindro(0.008, 0.008, 0.6, 0, 0.04, -0.33, '#26262b', 6, Math.PI / 2)]);
    const n = ac.n ?? 120, im = new THREE.InstancedMesh(g, matV, n), oA = new THREE.Object3D(), its = [];
    for (let i = 0; i < n; i++) { const a = r() * 6.283, d = Math.sqrt(r()) * ac.area[2]; const x = ac.area[0] + Math.cos(a) * d, z = ac.area[1] + Math.sin(a) * d; its.push({ x, z, y: altura(x, z), ry: r() * 6.283, t: (ac.t ?? 0) + r() * (ac.dur ?? 4) }); }
    im.castShadow = im.receiveShadow = true; im.frustumCulled = false; scene.add(im);
    atualizadores.push((t) => { its.forEach((it, i) => { const q = Math.min(1, Math.max(0, (t - it.t) / 0.25)); oA.position.set(it.x, it.y + 0.02 + (1 - q) * 0.6, it.z); oA.rotation.set(0, it.ry, (1 - q) * 1.2); oA.scale.setScalar(q > 0 ? (ac.escala ?? 1.35) : 0); oA.updateMatrix(); im.setMatrixAt(i, oA.matrix); }); im.instanceMatrix.needsUpdate = true; });
  }
  // --- chuva: traços que caem em volta de um ponto ---
  if (cena.chuva) {
    const ch = cena.chuva, n = ch.n ?? 4000, im = new THREE.InstancedMesh(new THREE.BoxGeometry(0.02, 0.9, 0.02), matPadrao({ color: ch.cor || '#d8d4cc', transparent: true, opacity: 0.55, depthWrite: false }), n), oC = new THREE.Object3D();
    const gotas = Array.from({ length: n }, () => ({ x: (r() - 0.5) * 2 * ch.area[2], z: (r() - 0.5) * 2 * ch.area[2], f: r() }));
    im.frustumCulled = false; scene.add(im);
    atualizadores.push((t) => { const q = suave((t - ch.t) / 1.5) * (1 - suave((t - ch.t - (ch.dur ?? 8)) / 1.5)); gotas.forEach((gt, i) => { const y = 24 - ((gt.f * 24 + t * 22) % 24); oC.position.set(ch.area[0] + gt.x + y * 0.08, y, ch.area[1] + gt.z); oC.rotation.set(0, 0, 0.08); oC.scale.setScalar(i / n < q ? 1 : 0); oC.updateMatrix(); im.setMatrixAt(i, oC.matrix); }); im.instanceMatrix.needsUpdate = true; });
  }

  // --- disparos de canhão soltos (sem batalha): clarão e fumaça na boca, bala em arco, poeira e cratera no alvo ---
  if (cena.disparos?.length) {
    const ds = cena.disparos, matF = matPadrao({ color: '#dcd2bc', roughness: 1, transparent: true, opacity: 0.62, depthWrite: false });
    // a borda da bola se desfaz (senão a fumaça vira balão)
    matF.onBeforeCompile = (sh) => { sh.fragmentShader = sh.fragmentShader.replace('#include <opaque_fragment>', `diffuseColor.a *= pow(abs(dot(normalize(vNormal), normalize(vViewPosition))), 2.2);\n#include <opaque_fragment>`); };
    const fum = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.5, 2), matF, ds.length * 60), bal = new THREE.InstancedMesh(new THREE.SphereGeometry(0.22, 10, 8), matPadrao({ color: '#17140f' }), ds.length);
    const luz = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.5, 1), new THREE.MeshBasicMaterial({ color: new THREE.Color(5, 3.6, 1.6) }), ds.length * 2);
    for (const im of [fum, bal, luz]) { im.frustumCulled = false; scene.add(im); }
    fum.userData.classe = 10; luz.userData.classe = 10;
    const oD = new THREE.Object3D(), ocu = new THREE.Matrix4().makeScale(0, 0, 0), v = new THREE.Vector3();
    const prep = ds.map((d) => ({ ...d, a: new THREE.Vector3(d.de[0], altura(d.de[0], d.de[1]) + 1.5, d.de[1]), b: new THREE.Vector3(d.para[0], altura(d.para[0], d.para[1]), d.para[1]), voo: d.voo ?? 2.2, topo: d.topo ?? 18, p: Array.from({ length: 60 }, () => ({ a: r() * 6.283, d: entre(0.5, 4), up: entre(1, 9), tam: entre(1.2, 3.6), vida: entre(1.5, 3.5) })) }));
    atualizadores.push((t) => {
      prep.forEach((d, i) => {
        const tau = t - d.t, ti = tau - d.voo;
        if (tau >= 0 && tau < d.voo) { const u = tau / d.voo; v.lerpVectors(d.a, d.b, u); v.y += 4 * d.topo * u * (1 - u); oD.position.copy(v); oD.scale.setScalar(0.7); oD.updateMatrix(); bal.setMatrixAt(i, oD.matrix); } else bal.setMatrixAt(i, ocu);
        if (tau >= 0 && tau < 0.1) { oD.position.copy(d.a); oD.scale.setScalar(1.4); oD.updateMatrix(); luz.setMatrixAt(i * 2, oD.matrix); } else luz.setMatrixAt(i * 2, ocu);
        if (ti >= 0 && ti < 0.2) { oD.position.copy(d.b); oD.position.y += 0.6; oD.scale.setScalar((d.clarao ?? 1) * (1.6 + ti * 8)); oD.updateMatrix(); luz.setMatrixAt(i * 2 + 1, oD.matrix); } else luz.setMatrixAt(i * 2 + 1, ocu);
        d.p.forEach((q, k) => {
          const boca = k < 15, base = boca ? tau : ti, x = boca ? d.a : d.b;
          const qq = base / q.vida;
          if (qq > 0 && qq < 1) { const ar = 1 - Math.exp(-base * 1.8); oD.position.set(x.x + Math.cos(q.a) * q.d * ar * (boca ? 0.5 : 1.4), x.y + 0.3 + q.up * ar * (boca ? 0.25 : 0.55), x.z + Math.sin(q.a) * q.d * ar * (boca ? 0.5 : 1.4)); oD.scale.setScalar((d.fumaca ?? 1) * (q.tam * (0.5 + qq) * Math.pow(1 - qq, 0.7) * (boca ? 0.6 : 1.3))); oD.updateMatrix(); fum.setMatrixAt(i * 60 + k, oD.matrix); } else fum.setMatrixAt(i * 60 + k, ocu);
        });
      });
      fum.instanceMatrix.needsUpdate = bal.instanceMatrix.needsUpdate = luz.instanceMatrix.needsUpdate = true;
    });
  }

  // --- comboio: carroças puxadas por bois, ao longo de um caminho ---
  for (const cb of cena.comboios || []) {
    const curva = new THREE.CatmullRomCurve3(cb.pontos.map(([x, z]) => new THREE.Vector3(x, 0, z))), L = curva.getLength();
    const es = cb.escala ?? 1.2;
    const carro = juntar([caixa(0.95, 0.42, 1.9, 0, 0.72, 0, '#7a5428'), caixa(0.98, 0.06, 1.94, 0, 0.94, 0, '#5a3c1c'), esfera(0.6, 0, 0.98, 0, cb.lona || '#e6dcc0', 0.82, 0.62, 1.55, 8), caixa(0.08, 0.08, 1.5, 0, 0.42, 1.6, '#5a3c1c')]);
    // a Matadeira: Whitworth de 32 libras, cano longo e rodas de raio mais altas que um homem
    const canhao = juntar([cilindro(0.2, 0.3, 3.2, 0, 1.25, 0.2, '#2a2826', 12, Math.PI / 2 - 0.08), esfera(0.34, 0, 1.18, -1.4, '#2a2826', 1, 1, 1, 10), caixa(0.5, 0.22, 2.4, 0, 0.7, -1.2, '#5a3e24'), caixa(0.1, 0.1, 2.6, 0, 0.5, 1.6, '#5a3e24'), caixa(1.3, 0.1, 0.1, 0, 0.95, -0.6, '#3a2818')]);
    // roda do carro de boi: maciça, com a travessa escura para se ver girar; a do canhão: aro e seis raios
    const rodaMacica = (R, w) => juntar([cilindro(R, R, w, 0, 0, 0, '#6a4a2a', 14, 0, Math.PI / 2), caixa(w * 1.5, R * 1.9, R * 0.22, 0, 0, 0, '#2a1c10'), caixa(w * 1.5, R * 0.22, R * 1.9, 0, 0, 0, '#2a1c10'), cilindro(R * 0.22, R * 0.22, w * 2, 0, 0, 0, '#2a1c10', 8, 0, Math.PI / 2)]);
    const rodaRaio = (R, w) => { const aro = new THREE.TorusGeometry(R * 0.94, R * 0.06, 6, 20); aro.rotateY(Math.PI / 2); return juntar([pintar(aro, '#4a3420'), ...[0, 1, 2].map((k) => caixa(w * 0.6, R * 1.88, R * 0.07, 0, 0, 0, '#5a3e24', k * Math.PI / 3)), cilindro(R * 0.16, R * 0.16, w * 1.6, 0, 0, 0, '#2a2826', 8, 0, Math.PI / 2)]); };
    const ehK = cb.carga === 'canhao', carga = ehK ? canhao : carro, pares = cb.pares ?? 1, Rr = ehK ? 0.95 : 0.42, geoRoda = ehK ? rodaRaio(0.95, 0.1) : rodaMacica(0.42, 0.06);
    const posRodas = ehK ? [[-0.62, 0.95, -0.6], [0.62, 0.95, -0.6]] : [[-0.52, 0.42, 0.52], [0.52, 0.42, 0.52], [-0.52, 0.42, -0.52], [0.52, 0.42, -0.52]];
    // boi: corpo à parte e quatro pernas com pivô no alto (como o burro), no passo de quatro tempos
    const boiCorpo = juntar([capsula(0.2, 0.5, 0, 0.5, 0, '#c9b896', Math.PI / 2), esfera(0.14, 0, 0.62, 0.48, '#b8a684', 0.85, 0.9, 1.25, 7), caixa(0.5, 0.03, 0.03, 0, 0.74, 0.42, '#e6dcc0')]);
    const pataBoi = capsula(0.05, 0.25, 0, -0.17, 0, '#b8a684'), PB = [[-0.13, 0.24], [0.13, 0.24], [-0.13, -0.24], [0.13, -0.24]], FB = [0.25, 0.75, 0, 0.5], AB = 0.345;
    const itens = Array.from({ length: cb.n ?? 8 }, (_, i) => {
      const a = new THREE.Mesh(carga, matV), bois = [];
      const rodas = posRodas.map(([rx, ry, rz]) => { const w = new THREE.Mesh(geoRoda, matV); w.position.set(rx, ry, rz); w.castShadow = w.receiveShadow = true; a.add(w); return w; });
      for (let k = 0; k < pares * 2; k++) { const g = new THREE.Group(); g.add(new THREE.Mesh(boiCorpo, matV)); const pt = PB.map(([px, pz]) => { const q = new THREE.Mesh(pataBoi, matV); q.position.set(px, AB, pz); g.add(q); return q; }); g.traverse((q) => { if (q.isMesh) q.castShadow = q.receiveShadow = true; }); g.scale.setScalar(es); scene.add(g); bois.push({ g, pt }); }
      a.castShadow = a.receiveShadow = true; a.scale.setScalar(es); scene.add(a);
      return { a, bois, rodas, s0: (cb.inicio ?? 0) - i * (cb.espaco ?? 6) };
    });
    (globalThis.__figuras ||= []).push({ tipo: 'objetos', nome: cb.carga === 'canhao' ? 'comboio (Matadeira)' : 'comboio (carro de boi)', objs: itens.map((it) => it.a) }, { tipo: 'objetos', nome: 'bois do comboio', objs: itens.flatMap((it) => it.bois.map((b) => b.g)) });
    const v = new THREE.Vector3(), tg = new THREE.Vector3(), para = cb.para, vc = cb.vel ?? 1.6, cicloBoi = 0.6 * es, ampBoi = 0.45;
    atualizadores.push((t) => {
      const T = para !== undefined ? sc(t, para, 0.5) : t, kv = para !== undefined ? scv(t, para, 0.5) : 1, am = ampBoi * Math.min(1, Math.abs(vc) * kv / 0.4);
      for (const it of itens) {
        const s = it.s0 + vc * T, u = s / L, vis = u >= 0 && u <= 1, semB = cb.semBois !== undefined && t > cb.semBois; it.a.visible = vis; it.bois.forEach((b) => { b.g.visible = vis && !semB; }); if (!vis) continue;
        curva.getPointAt(u, v); curva.getTangentAt(u, tg); const ry = Math.atan2(tg.x, tg.z);
        it.a.position.set(v.x, altura(v.x, v.z) + Math.sin(s * 3.1 + it.s0) * 0.01 * (am / ampBoi), v.z); it.a.rotation.y = ry;
        it.rodas.forEach((w) => { w.rotation.x = s / (Rr * es); });
        if (semB) continue;
        it.bois.forEach((b, k) => {
          const lat = k % 2 ? 0.34 : -0.34, sk = s + (2.5 + Math.floor(k / 2) * 1.25) * es, uk = Math.min(1, Math.max(0, sk / L)); curva.getPointAt(uk, v); curva.getTangentAt(uk, tg);
          const x = v.x - tg.z * lat * es, z = v.z + tg.x * lat * es, fb = (sk / cicloBoi) * 6.2832 + k * 1.7 + it.s0;
          b.g.position.set(x, altura(x, z) + Math.abs(Math.sin(fb)) * 0.015 * es * (am / ampBoi), z); b.g.rotation.y = Math.atan2(tg.x, tg.z);
          b.pt.forEach((q, j) => { q.rotation.x = Math.sin(fb + FB[j] * 6.2832) * am; });
        });
      }
    });
  }

  // --- igreja nova: duas torres e nave; cada torre pode cair num tempo, com poeira ---
  for (const ig of cena.igrejas || []) {
    const parede = ig.cor || '#efe6d0', es = ig.escala ?? 1.5;
    const g0 = new THREE.Group(); g0.position.set(ig.pos[0], altura(ig.pos[0], ig.pos[1]), ig.pos[1]); g0.rotation.y = rad(ig.rot ?? 0); g0.scale.setScalar(es); g0.userData.classe = 8; scene.add(g0);
    // torres: false é a igreja sem torre (frontão na fachada); ruina: sem telhado e com a parede quebrada (depois da guerra)
    const hN = ig.ruina ? 2.3 : 4.2, pecas = [caixa(5.6, hN, 9, 0, hN / 2, -1, parede), caixa(1.5, 2.3, 0.1, 0, 1.15, 3.54, '#2a1c10')];
    if (!ig.ruina) pecas.push(caixa(6, 0.4, 9.4, 0, 4.3, -1, '#c9a074'), caixa(0.8, 1.1, 0.1, -1.7, 2.6, 3.54, '#2a1c10'), caixa(0.8, 1.1, 0.1, 1.7, 2.6, 3.54, '#2a1c10'));
    if (ig.torres === false && !ig.ruina) pecas.push(caixa(3.4, 1.5, 0.35, 0, 5.2, 3.4, parede), caixa(1.6, 0.8, 0.35, 0, 6.3, 3.4, parede), caixa(0.1, 0.9, 0.1, 0, 7.1, 3.4, '#3a2a1a'), caixa(0.5, 0.1, 0.1, 0, 7.3, 3.4, '#3a2a1a'));
    // ruína: parede quebrada em pedaços de alturas diferentes, com o céu passando; nada de caixa inteira
    if (ig.ruina) { pecas.length = 0; pecas.push(caixa(2.0, 3.4, 0.5, -1.8, 1.7, 3.4, parede), caixa(1.9, 2.3, 0.5, 1.85, 1.15, 3.4, parede), caixa(1.2, 0.7, 0.5, -0.2, 3.1, 3.4, parede)); [[-5.0, 2.9], [-3.2, 1.1], [-1.4, 2.2], [0.4, 0.7], [2.0, 1.8]].forEach(([z, h], k) => { pecas.push(caixa(0.5, h, 1.7, -2.7, h / 2, z, parede), caixa(0.5, [1.4, 2.6, 0.8, 2.0, 1.1][k], 1.7, 2.7, [1.4, 2.6, 0.8, 2.0, 1.1][k] / 2, z, parede)); }); pecas.push(caixa(5.2, 1.5, 0.5, 0, 0.75, -5.6, parede), caixa(1.6, 3.0, 0.5, -1.6, 1.5, -5.6, parede), caixa(4.6, 0.5, 8.4, 0, 0.25, -1, '#8c7a60')); }
    const nave = new THREE.Mesh(juntar(pecas), matV); g0.add(nave);
    const torre = (x) => { const g = juntar([caixa(1.8, 7.8, 1.8, 0, 3.9, 0, parede), caixa(2.05, 0.28, 2.05, 0, 7.8, 0, '#c9b890'), caixa(0.7, 1.3, 0.1, 0, 6.6, 0.92, '#1e140a'), caixa(0.1, 1.3, 0.7, 0.92, 6.6, 0, '#1e140a'), cilindro(0.04, 0.95, 1.4, 0, 8.6, 0, '#a07a54', 4), caixa(0.1, 0.8, 0.1, 0, 9.6, 0, '#3a2a1a'), caixa(0.45, 0.1, 0.1, 0, 9.75, 0, '#3a2a1a')]); const m = new THREE.Mesh(g, matV); m.position.set(x, 0, 2.9); g0.add(m); return m; };
    const torres = [torre(-2.5), torre(2.5)];
    if (ig.torres === false) torres.forEach((m) => { m.visible = false; });
    g0.traverse((o) => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; } });
    if (ig.surge) { const { t: ts, dur: ds = 3 } = ig.surge; atualizadores.push((t) => { const q = suave((t - ts) / ds); g0.visible = q > 0; g0.scale.set(es, es * Math.max(0.001, q), es); }); }
    const quedas = ig.quedas || [];
    const nP = 90 * quedas.length, matPoe = matPadrao({ color: '#c8ad80', transparent: true, opacity: 0.62, depthWrite: false, roughness: 1 }), poe = nP ? new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.5, 2), matPoe, nP) : null;
    if (poe) poe.userData.classe = 10;
    matPoe.onBeforeCompile = (sh) => { sh.fragmentShader = sh.fragmentShader.replace('#include <opaque_fragment>', `diffuseColor.a *= pow(abs(dot(normalize(vNormal), normalize(vViewPosition))), 2.2);\n#include <opaque_fragment>`); };
    if (poe) { poe.frustumCulled = false; scene.add(poe); }
    const sort = quedas.map(() => Array.from({ length: 90 }, () => ({ a: r() * 6.28, d: entre(0.5, 7), up: entre(0.5, 9), v: entre(1.6, 4), t: entre(1, 2.2) })));
    const oP = new THREE.Object3D(), oculto = new THREE.Matrix4().makeScale(0, 0, 0), wp = new THREE.Vector3();
    // entulho de cada torre que cai (menos a que já estava no chão antes da cena): um toco no pé e pedras ao longo da linha da queda
    const hr = (k) => { const x = Math.sin(k * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); }, cR = Math.cos(rad(ig.rot ?? 0)), sR = Math.sin(rad(ig.rot ?? 0));
    const geoPedra = new THREE.DodecahedronGeometry(0.5, 0), matPedra = matPadrao({ color: parede, flatShading: true });
    const restos = quedas.map((q, qi) => {
      if (q.sobra || q.entulho === false || (q.t ?? 0) < 0) return null;
      const tx = torres[q.torre ?? 0].position.x, sen = q.sentido ?? 1, K = 46, im = new THREE.InstancedMesh(geoPedra, matPedra, K), base = [];
      const toco = new THREE.Mesh(juntar([caixa(1.8, 2.0, 1.8, 0, 1.0, 0, parede), caixa(0.9, 0.8, 1.8, -0.45, 2.4, 0, parede), caixa(0.6, 0.5, 0.9, 0.5, 2.25, 0.45, parede)]), matV);
      toco.position.set(tx, 0, 2.9); toco.visible = false; toco.castShadow = toco.receiveShadow = true; g0.add(toco);
      for (let k = 0; k < K; k++) {
        const f = hr(qi * 97 + k), lz = 2.9 + sen * (1.0 + f * 8.6), lx = tx + (hr(qi * 97 + k + 0.5) - 0.5) * (1.2 + f * 2.2), tam = 0.35 + hr(k * 3.1 + qi) * 0.75 * (0.6 + f * 0.6);
        const wx = ig.pos[0] + es * (lx * cR + lz * sR), wz = ig.pos[1] + es * (-lx * sR + lz * cR), noTelhado = !ig.ruina && sen < 0 && lz > -5.5 && lz < 3.5 && Math.abs(lx) < 2.9;
        base.push([lx, (noTelhado ? 4.5 : (altura(wx, wz) - g0.position.y) / es) + tam * 0.3, lz, tam, hr(k * 7.7) * 3, hr(k * 5.3) * 3]);
      }
      im.castShadow = im.receiveShadow = true; im.visible = false; g0.add(im);
      return { im, toco, base };
    });
    atualizadores.push((t) => {
      quedas.forEach((q, qi) => {
        const tau = t - q.t, m = torres[q.torre ?? 0], cai = suave(tau / (q.dur ?? 1.6));
        if (tau > 0) {
          // pivô na borda do pé, do lado para onde cai: a torre deita no chão (ou no telhado da nave) sem afundar
          const sen = q.sentido ?? 1, phi = cai * cai * (q.angulo ?? (sen > 0 ? 1.5 : 1.1)) * sen, e = 0.9 * sen;
          m.rotation.x = phi; m.rotation.z = cai * cai * 0.12; m.position.y = e * Math.sin(phi); m.position.z = 2.9 + e * (1 - Math.cos(phi)); if (cai >= 1) m.visible = q.sobra === true;
        }
        const rs = restos[qi], dq = q.dur ?? 1.6;
        if (rs) {
          const on = tau >= dq - 0.05; rs.im.visible = rs.toco.visible = on;
          if (on) { const k = suave((tau - dq + 0.05) / 0.3); rs.base.forEach(([lx, ly, lz, tam, a1, a2], j) => { oP.position.set(lx, ly + 0.25 * (1 - k), lz); oP.rotation.set(a1, a2, 0); const e2 = tam * (0.75 + 0.25 * k); oP.scale.set(e2, e2 * 0.7, e2); oP.updateMatrix(); rs.im.setMatrixAt(j, oP.matrix); }); rs.im.instanceMatrix.needsUpdate = true; }
        }
        m.getWorldPosition(wp);
        sort[qi].forEach((s, j) => { const i = qi * 90 + j, q2 = (tau - 0.25) / (s.t * 2); if (q2 <= 0 || q2 >= 1) { poe.setMatrixAt(i, oculto); return; } oP.position.set(wp.x + Math.cos(s.a) * s.d * (1 - Math.exp(-q2 * 3)) * es, wp.y + 0.3 + s.up * (1 - Math.exp(-q2 * 2.2)) * 0.8, wp.z + Math.sin(s.a) * s.d * (1 - Math.exp(-q2 * 3)) * es); oP.scale.setScalar(s.v * (0.5 + q2) * Math.pow(1 - q2, 0.6)); oP.updateMatrix(); poe.setMatrixAt(i, oP.matrix); });
      });
      if (poe) poe.instanceMatrix.needsUpdate = true;
    });
  }

  // --- água que sobe: um lago cobrindo o mundo (o açude de Cocorobó) ---
  if (cena.enchente) {
    const e = cena.enchente, cv = document.createElement('canvas'); cv.width = cv.height = 512; const g = cv.getContext('2d');
    g.fillStyle = e.cor || '#1f7f86'; g.fillRect(0, 0, 512, 512);
    for (let i = 0; i < 900; i++) { g.strokeStyle = r() < 0.5 ? `rgba(180,235,235,${r() * 0.3})` : `rgba(8,60,70,${r() * 0.3})`; g.lineWidth = 1 + r() * 2; const x = r() * 512, y = r() * 512, w = 8 + r() * 36; g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + w / 2, y + (r() - 0.5) * 7, x + w, y); g.stroke(); }
    const tx = new THREE.CanvasTexture(cv); tx.colorSpace = THREE.SRGBColorSpace; tx.wrapS = tx.wrapT = THREE.RepeatWrapping; tx.repeat.set(26, 26);
    const pl = new THREE.Mesh(new THREE.PlaneGeometry(1200, 1200), matPadrao({ map: tx, roughness: 0.26, metalness: 0.1, transparent: true, opacity: e.opacidade ?? 0.93 })); pl.rotation.x = -Math.PI / 2; pl.receiveShadow = true; scene.add(pl);
    // volta: {t, dur, ate} a água baixa de novo (a seca que devolve as ruínas)
    atualizadores.push((t) => {
      let y = lerp(e.de ?? -2, e.ate ?? 8, suave((t - (e.t ?? 0)) / (e.dur ?? 6)));
      if (e.volta) y = lerp(y, e.volta.ate ?? e.de ?? -2, suave((t - e.volta.t) / (e.volta.dur ?? 3)));
      pl.position.y = y; tx.offset.set(t * 0.002, t * 0.0015);
    });
  }
}
