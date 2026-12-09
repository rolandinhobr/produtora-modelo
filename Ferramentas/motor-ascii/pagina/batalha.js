// Batalha: dois lados que avançam e se chocam (espadas, fuzis, flechas), canhões cujo tiro lança soldados pelo ar.
// Tudo é função do tempo e da semente: o acaso é sorteado na montagem e o quadro N sai sempre igual.
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { Elenco, vestir, QUADRIL } from './boneco.js';

const pintar = (g, cor = '#ffffff') => {
  g = g.index ? g.toNonIndexed() : g;
  const c = new THREE.Color(cor), n = g.attributes.position.count, a = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { a[i * 3] = c.r; a[i * 3 + 1] = c.g; a[i * 3 + 2] = c.b; }
  g.setAttribute('color', new THREE.BufferAttribute(a, 3)); g.deleteAttribute('uv');
  return g;
};
const juntar = (lista) => mergeGeometries(lista);
const esfera = (r, x, y, z, cor, sx = 1, sy = 1, sz = 1, seg = 8) => { const g = new THREE.SphereGeometry(r, seg, Math.max(4, seg - 2)); g.scale(sx, sy, sz); g.translate(x, y, z); return pintar(g, cor); };
const capsula = (r, comp, x, y, z, cor, rx = 0, rz = 0) => { const g = new THREE.CapsuleGeometry(r, comp, 2, 7); if (rx) g.rotateX(rx); if (rz) g.rotateZ(rz); g.translate(x, y, z); return pintar(g, cor); };
const cilindro = (rt, rb, h, x, y, z, cor, seg = 8, rx = 0, rz = 0) => { const g = new THREE.CylinderGeometry(rt, rb, h, seg); if (rx) g.rotateX(rx); if (rz) g.rotateZ(rz); g.translate(x, y, z); return pintar(g, cor); };

const lerp = (a, b, x) => a + (b - a) * x;
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const suave = (x) => { x = clamp01(x); return x * x * (3 - 2 * x); };
const GRAV = 13;

export function construirBatalha(b, { scene, altura, r, matPadrao, texBandeira, ocupado }) {
  const [cx, cz] = b.centro, dl = Math.hypot(...b.dir), dx = b.dir[0] / dl, dz = b.dir[1] / dl;   // dir: de A para B
  const px = -dz, pz = dx;
  const esp = b.espaco ?? 0.82, esc = b.escala ?? 1.35, gap = b.gap ?? 26, t0 = b.inicio ?? 1;
  const entre = (a, c) => a + (c - a) * r();
  const escolha = (l) => l[Math.floor(r() * l.length) % l.length];

  // --- soldados ---
  const gente = [];
  const livreAqui = (x, z, f = 0.25) => !(ocupado && ocupado(x, z, f));
  const angLerp = (a, c, k) => { const d = ((c - a + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI; return a + d * k; };
  // pontos de grupo da quebra: os dados ({pontos, fundos}) ou sorteados num raio, sempre fora das casas
  const gruposDe = (q) => {
    if (q.pontos) return q.pontos.map((p, k) => ({ a: p, b: q.fundos?.[k] || null }));
    const lista = [];
    for (let tent = 0; lista.length < (q.grupos ?? 12) && tent < 600; tent++) { const a = r() * 6.283, d = Math.sqrt(r()) * (q.raio ?? 24), p = [(q.centro?.[0] ?? cx) + Math.cos(a) * d, (q.centro?.[1] ?? cz) + Math.sin(a) * d]; if (livreAqui(p[0], p[1], 1.2)) lista.push({ a: p, b: null }); }
    return lista;
  };
  const lado = (def, sinal) => {
    const fil = def.fileiras, col = def.colunas, grupos = def.quebra ? gruposDe(def.quebra) : null;
    let ordem = 0;
    for (let f = 0; f < fil; f++) for (let c = 0; c < col; c++) {
      if (r() < 0.04) continue;
      const lat = (c - (col - 1) / 2) * esp + entre(-0.16, 0.16);
      const prof = gap / 2 + f * esp * 1.05 + entre(-0.16, 0.16);
      const x0 = cx - sinal * dx * prof + px * lat, z0 = cz - sinal * dz * prof + pz * lat;
      if (!livreAqui(x0, z0)) continue;      // ninguém em pé dentro de casa, barraca ou igreja
      const papel = f < def.melee ? 'espada' : (def.arqueiros && f >= fil - def.arqueiros) ? 'arco' : 'fuzil';
      const semTiro = def.atira !== undefined && r() >= def.atira;   // atira: fração com arma de fogo; o resto fica com armaSemTiro, sem clarão nem fumaça
      const avanco = papel === 'espada' ? (def.avancoMelee ?? gap / 2 - 0.34) : papel === 'fuzil' ? (def.avancoFuzil ?? 6) : 2;
      gente.push({
        lado: sinal, papel, f, c, x0, z0,
        avanco, vel: entre(3.2, 4.0) * (papel === 'espada' ? 1 : 0.55), inicio: (def.inicio ?? t0) + f * 0.05 + entre(0, 0.5),
        fase: r() * 6.283, periodo: entre(2.0, 3.4), ry: Math.atan2(sinal * dx, sinal * dz) + entre(-0.12, 0.12),
        porte: entre(0.86, 1.22), alto: entre(0.92, 1.08), def, ...vestir(def, escolha),
        semTiro, arma: semTiro && papel === 'fuzil' && def.armaSemTiro ? escolha(def.armaSemTiro) : papel === 'arco' ? 'arco' : papel === 'espada' ? (r() < (def.baioneta ?? 0) ? 'fuzilBaioneta' : (def.armaBranca || 'sabre')) : (def.armaFogo ? escolha(def.armaFogo) : 'fuzil'),
        morte: null, fo: [entre(-3, 3), entre(-3, 3)],
      });
      const s = gente[gente.length - 1];
      // quem leva a cruz alta vai na primeira fileira
      if (f === 0 && def.cruz && Math.abs(c - (col - 1) / 2) < def.cruz / 2) s.arma = 'cruzAlta';
      // entra {de, t, porSeg, vel}: o lado não surge pronto; cada um chega correndo do ponto "de" (a ponta da coluna), as fileiras da frente primeiro
      // entra {trilha: [[x, z], ...], colunas, espaco, vel, inicio}: o lado vem em coluna por esse caminho (é a própria coluna, ninguém troca
      // de boneco nem nasce do nada): a cabeça está a "inicio" do começo em t = 0, cada fileira atrás dela; na ponta, cada um sai correndo
      // para o lugar dele. Quem ainda não chegou ao começo do caminho não existe (ponha o começo fora do quadro).
      if (def.entra && def.entra.trilha) {
        const e = def.entra, tr = e._tr || (e._tr = (() => { const curva = new THREE.CatmullRomCurve3(e.trilha.map(([x, z]) => new THREE.Vector3(x, 0, z)), false, 'centripetal'), tg = curva.getTangentAt(1), pf = curva.getPointAt(1); return { curva, L: curva.getLength(), col: e.colunas ?? 6, esp: e.espaco ?? 0.9, vel: e.vel ?? 3.6, ini: e.inicio ?? 0, fim: pf, tgFim: tg }; })());
        const k = ordem++; s.tr = tr; s.trRow = Math.floor(k / tr.col); s.trLat = ((k % tr.col) - (tr.col - 1) / 2) * tr.esp + entre(-0.1, 0.1); s.trJz = entre(-0.1, 0.1);
        s.te = (tr.L + s.trRow * tr.esp * 1.15 - s.trJz - tr.ini) / tr.vel;
        s.ex = tr.fim.x - tr.tgFim.z * s.trLat; s.ez = tr.fim.z + tr.tgFim.x * s.trLat; s.ve = tr.vel; s.trRy = Math.atan2(tr.tgFim.x, tr.tgFim.z);
        s.inicio = Math.max(s.inicio, s.te + Math.hypot(x0 - s.ex, z0 - s.ez) / s.ve + 0.35);
      } else if (def.entra) {
        const e = def.entra; s.te = (e.t ?? 0) + (ordem++) / (e.porSeg ?? 20); s.ex = e.de[0] + entre(-1, 1); s.ez = e.de[1] + entre(-1, 1); s.ve = e.vel ?? 3.6;
        s.inicio = Math.max(s.inicio, s.te + Math.hypot(x0 - s.ex, z0 - s.ez) / s.ve + 0.35);
      }
      // quebra {t, vel, t2, pontos, fundos | raio, grupos, raio2, centro}: a formação se desfaz em grupos e, em t2, cada um vai por si
      if (grupos && grupos.length) {
        // grupo: com pontos dados (bocas de beco), um dos dois mais perto de onde ele está, para ninguém cruzar a praça; sorteados, qualquer um
        const q = def.quebra, sorte = r(), perto = q.pontos ? grupos.map((gg, k) => [Math.hypot(gg.a[0] - x0, gg.a[1] - z0), k]).sort((u, w) => u[0] - w[0]) : null;
        const g = perto ? grupos[perto[Math.min(perto.length - 1, sorte < 0.62 ? 0 : 1)][1]] : grupos[Math.floor(sorte * grupos.length)];
        let qa = [g.a[0] + entre(-1.4, 1.4), g.a[1] + entre(-1.4, 1.4)]; if (!livreAqui(qa[0], qa[1])) qa = [g.a[0], g.a[1]];
        let qb = [0, 0];
        if (g.b) { const u = entre(0.25, 1.0); qb = [g.a[0] + (g.b[0] - g.a[0]) * u + entre(-0.6, 0.6) - qa[0], g.a[1] + (g.b[1] - g.a[1]) * u + entre(-0.6, 0.6) - qa[1]]; }
        else for (let k2 = 0; k2 < 12; k2++) { const a2 = r() * 6.283, d2 = Math.sqrt(r()) * (q.raio2 ?? 6), c2 = [Math.cos(a2) * d2, Math.sin(a2) * d2]; if (livreAqui(qa[0] + c2[0], qa[1] + c2[1])) { qb = c2; break; } }
        s.qa = qa; s.qb = qb; s.qd = entre(0, 0.7);
        s.qry = Math.atan2(cx - (qa[0] + qb[0]), cz - (qa[1] + qb[1])) + entre(-0.5, 0.5);   // ao chegar, vira para o centro da luta
        // quem sai da coluna depois da hora da quebra não para num lugar de formação: corre da ponta da coluna direto para o
        // grupo, sem frear no meio (a coluna se abre em leque nos becos)
        if (s.te !== undefined && s.te + Math.hypot(x0 - s.ex, z0 - s.ez) / s.ve > q.t + s.qd) {
          s.direto = true; s.x0 = lerp(s.ex, qa[0], 0.4); s.z0 = lerp(s.ez, qa[1], 0.4);
          s.inicio = Math.max(s.inicio, s.te + Math.hypot(s.x0 - s.ex, s.z0 - s.ez) / s.ve + 0.35);
        }
      }
    }
  };
  lado(b.A, 1); lado(b.B, -1);
  // movimento: entrada, avanço em formação, quebra e fuga, em trechos retos com freada no fim. A distância andada é analítica,
  // e a fase da passada sai dela (o pé não desliza): ciclo = 4 · perna · sen(amplitude), com o ritmo limitado a 3,2 passos por segundo.
  const freia = 0.3;
  const sc = (x, T, d) => (x <= 0 ? 0 : x <= T - d ? x : x >= T + d ? T : x - (x - T + d) ** 2 / (4 * d));
  const scv = (x, T, d) => (x <= 0 ? 0 : x <= T - d ? 1 : x >= T + d ? 0 : 1 - (x - T + d) / (2 * d));
  const trecho = (D, v, ti, t, freio = true) => { if (D <= 1e-4) return [t > ti ? 1 : 0, 0]; const T = D / v, d = freio ? Math.min(freia, T / 2) : 0; return d > 0 ? [sc(t - ti, T, d) / T, v * scv(t - ti, T, d)] : [Math.min(1, Math.max(0, (t - ti) / T)), t > ti && t < ti + T ? v : 0]; };
  const Lw = 4 * QUADRIL * esc * Math.sin(0.5), Lr = 4 * QUADRIL * esc * Math.sin(0.85);
  const ciclo = (v) => (v / Lw > 2.4 ? Math.max(Lr, v / 3.2) : Lw);
  const avanca = (s, t) => {   // → [distância, velocidade, voltas da passada]
    const p = s.def.procissao, u = t - s.inicio; if (u <= 0) return [0, 0, 0];
    if (p) {
      const d1 = Math.min(s.avanco, p.vel * p.ate), ultimo = d1 >= s.avanco - 1e-6, [f1, v1] = trecho(d1, p.vel, 0, u, ultimo);
      const resto = s.avanco - d1, [f2, v2] = trecho(resto, s.vel, d1 / p.vel, u);
      return [f1 * d1 + f2 * resto, v1 + v2, f1 * d1 / ciclo(p.vel) + f2 * resto / ciclo(s.vel)];
    }
    const [f, v] = trecho(s.avanco, s.vel, 0, u); return [f * s.avanco, v, f * s.avanco / ciclo(s.vel)];
  };
  const andou = (s, t) => avanca(s, t)[0];
  const vC = new THREE.Vector3(), tC = new THREE.Vector3();
  const naColuna = (s, t) => s.tr.ini + s.tr.vel * t - s.trRow * s.tr.esp * 1.15 + s.trJz;   // onde ele está no caminho de entrada
  // fora do mundo: o lado ainda não apareceu (aparece por lado), ou ainda não chegou (entra)
  const fora = (s, t, tReal) => (s.def.aparece !== undefined && tReal < s.def.aparece) || (s.te !== undefined && t < s.te && (!s.tr || naColuna(s, t) < 0));
  const estado = (s, t) => {
    const q = s.qa ? s.def.quebra : null, fg = s.def.foge, tf = fg ? fg.t + s.fase * 0.05 : Infinity;
    let tq = q ? q.t + s.qd : Infinity;
    if (s.direto) tq = Math.max(tq, s.te + Math.hypot(s.x0 - s.ex, s.z0 - s.ez) / s.ve);
    const st = { x: s.x0, z: s.z0, dist: 0, fase: 0, vel: 0, ry: s.ry, visivel: true };
    if (s.te !== undefined) {
      if (s.tr && t < s.te) {
        const sk = naColuna(s, t), u = Math.min(1, Math.max(0, sk / s.tr.L)); s.tr.curva.getPointAt(u, vC); s.tr.curva.getTangentAt(u, tC);
        return { x: vC.x - tC.z * s.trLat, z: vC.z + tC.x * s.trLat, dist: sk, fase: sk / ciclo(s.ve), vel: s.ve, ry: Math.atan2(tC.x, tC.z), visivel: sk >= 0 };
      }
      const D = Math.hypot(s.x0 - s.ex, s.z0 - s.ez), [f, v] = trecho(D, s.ve, s.te, t, !s.direto), rumo0 = Math.atan2(s.x0 - s.ex, s.z0 - s.ez);
      const base = s.tr ? s.tr.L : 0, rumo = s.tr ? angLerp(s.trRy, rumo0, suave((t - s.te) / 0.35)) : rumo0;
      if (f < 1) return { x: lerp(s.ex, s.x0, f), z: lerp(s.ez, s.z0, f), dist: base + f * D, fase: (base + f * D) / ciclo(s.ve), vel: v, ry: s.direto ? rumo : angLerp(rumo, s.ry, suave((f - 0.8) / 0.2)), visivel: t >= s.te };
      st.dist = base + D; st.fase = (base + D) / ciclo(s.ve);
    }
    const tA = Math.min(t, tq, tf), [da, va, fa] = avanca(s, tA);
    st.x = s.x0 + s.lado * dx * da; st.z = s.z0 + s.lado * dz * da; st.dist += da; st.fase += fa; st.vel = t <= tA ? va : 0;
    if (q && t > tq && tq < tf) {
      const tQ = Math.min(t, tf), v = q.vel ?? 3.6, P0x = st.x, P0z = st.z, D1 = Math.hypot(s.qa[0] - P0x, s.qa[1] - P0z), [f1, v1] = trecho(D1, v, tq, tQ);
      st.x = lerp(P0x, s.qa[0], f1); st.z = lerp(P0z, s.qa[1], f1); st.dist += f1 * D1; st.fase += f1 * D1 / ciclo(v); st.vel = t <= tf ? v1 : 0;
      let ryM = D1 > 0.05 ? Math.atan2(s.qa[0] - P0x, s.qa[1] - P0z) : s.ry, tCh = tq + D1 / v + freia;
      if (q.t2 !== undefined && tQ > q.t2 + s.qd) {
        const D2 = Math.hypot(s.qb[0], s.qb[1]), [f2, v2] = trecho(D2, v, q.t2 + s.qd, tQ);
        st.x += s.qb[0] * f2; st.z += s.qb[1] * f2; st.dist += f2 * D2; st.fase += f2 * D2 / ciclo(v); if (t <= tf) st.vel += v2;
        if (D2 > 0.05) { ryM = Math.atan2(s.qb[0], s.qb[1]); tCh = q.t2 + s.qd + D2 / v + freia; }
      }
      st.ry = angLerp(ryM, s.qry, suave((tQ - tCh + 0.25) / 0.45));
    }
    if (fg && t > tf) {
      // fuga: acelera em 0,35 s; vai até o alvo (se houver) e segue em frente; senão, de costas para o inimigo
      const v = fg.vel ?? 4, dt = t - tf, ac = 0.35, d = dt < ac ? v * dt * dt / (2 * ac) : v * (dt - ac / 2);
      let ryF;
      if (fg.alvo) {
        const ax = fg.alvo[0] + s.fo[0], az = fg.alvo[1] + s.fo[1], D1 = Math.hypot(ax - st.x, az - st.z) || 0.01, dep = fg.depois || [-s.lado * dx, -s.lado * dz], dl = Math.hypot(dep[0], dep[1]) || 1;
        if (d < D1) { const ux = (ax - st.x) / D1, uz = (az - st.z) / D1; st.x += ux * d; st.z += uz * d; ryF = Math.atan2(ux, uz); }
        else { st.x = ax + dep[0] / dl * (d - D1); st.z = az + dep[1] / dl * (d - D1); ryF = angLerp(Math.atan2((ax - st.x) || 1e-3, (az - st.z) || 1e-3), Math.atan2(dep[0], dep[1]), suave((d - D1) / 1.5)); }
      } else { st.x += -s.lado * dx * d; st.z += -s.lado * dz * d; ryF = Math.atan2(-s.lado * dx, -s.lado * dz); }
      st.dist += d; st.fase += d / ciclo(v); st.vel = v * Math.min(1, dt / ac); st.ry = angLerp(st.ry, ryF, suave(dt / 0.35));
    }
    return st;
  };
  const xDe = (s, t) => estado(s, t).x;
  const zDe = (s, t) => estado(s, t).z;
  const contato = t0 + Math.max(...[b.A, b.B].map((d) => { const alc = d.avancoMelee ?? gap / 2; return d.procissao ? d.procissao.ate + (alc - d.procissao.vel * d.procissao.ate) / 3.6 : alc / 3.6; }));
  const dur = b.duracao ?? 20;

  // --- canhões, tiros e impactos ---
  const tiros = [];
  const canhoes = (b.canhoes || []).map((ca) => {
    const y = altura(ca.pos[0], ca.pos[1]);
    const ang = Math.atan2(ca.alvo[0] - ca.pos[0], ca.alvo[1] - ca.pos[1]);
    const madeira = matPadrao({ vertexColors: true });
    const g = juntar([cilindro(0.15, 0.22, 2.0, 0, 0.72, 0.25, '#3e3a34', 10, Math.PI / 2 - 0.22), esfera(0.24, 0, 0.56, -0.72, '#3e3a34', 1, 1, 1, 8), cilindro(0.19, 0.19, 0.08, 0, 0.94, 1.22, '#2c2a26', 10, Math.PI / 2 - 0.22), cilindro(0.5, 0.5, 0.08, -0.42, 0.5, 0, '#6a4a2c', 12, 0, Math.PI / 2), cilindro(0.5, 0.5, 0.08, 0.42, 0.5, 0, '#6a4a2c', 12, 0, Math.PI / 2), cilindro(0.06, 0.06, 0.9, 0, 0.5, 0, '#4a3420', 6, 0, Math.PI / 2), (() => { const t = new THREE.BoxGeometry(0.34, 0.14, 1.9); t.rotateX(0.2); t.translate(0, 0.38, -0.55); return pintar(t, '#5a3e24'); })()]);
    const m = new THREE.Mesh(g, madeira); m.castShadow = m.receiveShadow = true; m.position.set(ca.pos[0], y, ca.pos[1]); m.rotation.y = ang; m.scale.setScalar(ca.escala ?? 1.5); scene.add(m);
    const boca = new THREE.Vector3(ca.pos[0] + Math.sin(ang) * 2.0, y + 1.5, ca.pos[1] + Math.cos(ang) * 2.0);
    for (const tiro of ca.tiros) tiros.push({ t: tiro.t, voo: tiro.voo ?? 1.5, alvo: new THREE.Vector3(tiro.alvo[0], altura(tiro.alvo[0], tiro.alvo[1]), tiro.alvo[1]), raio: tiro.raio ?? 6.5, topo: tiro.topo ?? 13, boca, canhao: m, ang, base: new THREE.Vector3(ca.pos[0], y, ca.pos[1]) });
    // artilheiros
    for (let k = 0; k < 3; k++) {
      const q = k * 2.09 + 1, xa = ca.pos[0] + Math.cos(ang + q) * 1.6, za = ca.pos[1] + Math.sin(ang + q) * 1.6;
      gente.push({ lado: 1, papel: 'artilheiro', f: 0, c: 0, x0: xa, z0: za, avanco: 0, vel: 0, inicio: 0, fase: r() * 6.28, periodo: 3, ry: ang + entre(-0.5, 0.5), porte: entre(0.95, 1.2), alto: entre(0.95, 1.05), def: b.A, ...vestir({ ...b.A, mochila: false, cabecas: ['cab1', 'cab2', 'cab4'] }, escolha), arma: null, morte: null });
    }
    return { m, ang, base: m.position.clone() };
  });
  tiros.sort((a, c) => a.t - c.t);
  const lancados = (t, s) => s.morte && s.morte.tipo === 'voo' && t >= s.morte.t;
  for (const tiro of tiros) {
    const ti = tiro.t + tiro.voo;
    tiro.impacto = ti;
    for (const s of gente) {
      if (s.morte && s.morte.t < ti) continue;
      const x = xDe(s, ti), z = zDe(s, ti), ddx = x - tiro.alvo.x, ddz = z - tiro.alvo.z, d = Math.hypot(ddx, ddz);
      if (d < tiro.raio) {
        const q = d / tiro.raio, va = lerp(9.5, 3.5, q) * entre(0.7, 1.25), vup = lerp(10.5, 3.5, q) * entre(0.75, 1.2);
        const a = d > 0.05 ? Math.atan2(ddz, ddx) + entre(-0.35, 0.35) : r() * 6.28;
        const pouso = 2 * vup / GRAV + 0.001;
        s.morte = { tipo: 'voo', t: ti + q * 0.05, vx: Math.cos(a) * va, vz: Math.sin(a) * va, vy: vup, pouso,
          giroX: (-Math.PI / 2 - 6.283 * Math.round(entre(1, 2.4))) / pouso, giroZ: (6.283 * Math.round(entre(-1.4, 1.4))) / pouso, x0: x, z0: z, ry: r() * 6.28 };
      } else if (d < tiro.raio * 1.5 && r() < 0.5) {
        s.morte = { tipo: 'queda', t: ti + entre(0.02, 0.2), x0: x, z0: z, para: r() < 0.5 ? -1 : 1, ry0: estado(s, ti).ry };
      }
    }
  }
  // quedas ao longo da luta (espada no choque, fuzil e flecha nas fileiras)
  const cair = (s, t) => { if (!s.morte || s.morte.t > t) { const e = estado(s, t); if (s.te !== undefined && t < s.te + 0.1) return; s.morte = { tipo: 'queda', t, x0: e.x, z0: e.z, para: r() < 0.5 ? -1 : 1, ry0: e.ry }; } };
  for (const s of gente) {
    if (s.papel === 'artilheiro') continue;
    const chance = s.def.baixas ?? (s.papel === 'espada' ? (b.baixasEspada ?? 0.38) * (1 - s.f * 0.12) : (b.baixasFuzil ?? 0.1));
    if (r() < chance) cair(s, s.papel === 'espada' ? contato + entre(0.3, dur - contato) : t0 + entre(2.5, dur - t0));
  }

  // --- flechas ---
  const flechas = [];
  const arqueiros = gente.filter((s) => s.papel === 'arco');
  const alvosFlecha = gente.filter((s) => s.lado === 1 && s.papel !== 'artilheiro');
  for (const tv of (b.flechas?.tempos || [])) for (const s of arqueiros) {
    const tir = tv + entre(0, 0.35), voo = (b.flechas?.voo ?? 1.5) * entre(0.92, 1.08);
    const al = alvosFlecha[Math.floor(r() * alvosFlecha.length)], chega = tir + voo;
    const ini = new THREE.Vector3(xDe(s, tir), altura(xDe(s, tir), zDe(s, tir)) + 0.75, zDe(s, tir));
    const fim = new THREE.Vector3(xDe(al, chega) + entre(-0.4, 0.4), 0, zDe(al, chega) + entre(-0.4, 0.4)); fim.y = altura(fim.x, fim.z) + 0.12;
    flechas.push({ tir, voo, ini, fim, topo: entre(6, 9) });
    if (r() < (b.flechas?.acerto ?? 0.22)) cair(al, chega);
  }

  for (const s of gente) s._rotulo = `${s.lado > 0 ? 'A' : 'B'}/${s.papel}`;
  const elenco = new Elenco(gente, { scene, matPadrao, nome: 'batalha' });

  // --- efeitos ---
  const matFumaca = matPadrao({ vertexColors: false, color: '#ffffff', roughness: 1, transparent: true, opacity: 0.75, depthWrite: false });
  matFumaca.onBeforeCompile = (sh) => { sh.fragmentShader = sh.fragmentShader.replace('#include <opaque_fragment>', `diffuseColor.a *= pow(abs(dot(normalize(vNormal), normalize(vViewPosition))), 2.2);
    #include <opaque_fragment>`); };
  const nFuzil = gente.filter((s) => s.papel === 'fuzil').length;
  const puff = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.2, 2), matFumaca, Math.max(1, nFuzil + tiros.length * 190)); puff.frustumCulled = false; puff.castShadow = false; puff.userData.classe = 10; scene.add(puff);
  const clarao = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(0.1, 1), new THREE.MeshBasicMaterial({ color: new THREE.Color(5, 3.6, 1.6) }), Math.max(1, nFuzil + tiros.length * 2)); clarao.frustumCulled = false; clarao.userData.classe = 10; scene.add(clarao);
  const matTerra = matPadrao({ color: '#6a5234' });
  const torroes = new THREE.InstancedMesh(new THREE.DodecahedronGeometry(0.11, 0), matTerra, Math.max(1, tiros.length * 90)); torroes.frustumCulled = false; torroes.castShadow = true; scene.add(torroes);
  const bala = new THREE.InstancedMesh(new THREE.SphereGeometry(0.2, 10, 8), matPadrao({ color: '#17140f' }), Math.max(1, tiros.length)); bala.frustumCulled = false; bala.castShadow = true; scene.add(bala);
  const geoFlecha = juntar([cilindro(0.02, 0.02, 1.25, 0, 0, 0, '#3a2a18', 5, Math.PI / 2), cilindro(0, 0.05, 0.16, 0, 0, 0.7, '#e8e8e0', 5, Math.PI / 2), (() => { const g = new THREE.BoxGeometry(0.15, 0.02, 0.2); g.translate(0, 0, -0.56); return pintar(g, '#f2ead6'); })(), (() => { const g = new THREE.BoxGeometry(0.02, 0.15, 0.2); g.translate(0, 0, -0.56); return pintar(g, '#f2ead6'); })()]);
  const mFlecha = new THREE.InstancedMesh(geoFlecha, matPadrao({ vertexColors: true }), Math.max(1, flechas.length)); mFlecha.frustumCulled = false; mFlecha.castShadow = true; scene.add(mFlecha);
  // crateras: disco escuro com borda de terra, nascem no impacto
  const crateras = tiros.map((tiro) => {
    const cv = document.createElement('canvas'); cv.width = cv.height = 256; const g2 = cv.getContext('2d');
    const gr = g2.createRadialGradient(128, 128, 8, 128, 128, 126);
    gr.addColorStop(0, 'rgba(22,16,10,1)'); gr.addColorStop(0.42, 'rgba(38,27,16,0.98)'); gr.addColorStop(0.68, 'rgba(74,54,32,0.85)'); gr.addColorStop(1, 'rgba(96,74,46,0)');
    g2.fillStyle = gr; g2.fillRect(0, 0, 256, 256);
    // torrões e rasgos em volta
    for (let k = 0; k < 420; k++) {
      const a = r() * 6.283, d = 40 + r() * r() * 88, tam = 1 + r() * 5;
      g2.fillStyle = r() < 0.5 ? `rgba(30,21,12,${0.35 + r() * 0.5})` : `rgba(120,96,62,${0.25 + r() * 0.4})`;
      g2.beginPath(); g2.ellipse(128 + Math.cos(a) * d, 128 + Math.sin(a) * d, tam, tam * 0.7, a, 0, 6.283); g2.fill();
    }
    const tx = new THREE.CanvasTexture(cv); tx.colorSpace = THREE.SRGBColorSpace;
    const g = new THREE.PlaneGeometry(2, 2); g.rotateX(-Math.PI / 2);
    const m = new THREE.Mesh(g, matPadrao({ map: tx, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -4 }));
    m.position.copy(tiro.alvo); m.position.y += 0.05; m.rotation.y = r() * 6.28; m.receiveShadow = true; m.visible = false; scene.add(m);
    return { m, r: tiro.raio * 0.62 };
  });
  // sorteio de poeira e terra de cada tiro
  const poeira = tiros.map(() => Array.from({ length: 150 }, () => { const a = r() * 6.283, sobe = entre(0.15, 1); return { vx: Math.cos(a) * entre(1.5, 8.5) * (1.2 - sobe), vz: Math.sin(a) * entre(1.5, 8.5) * (1.2 - sobe), vy: sobe * entre(3, 13), vida: entre(1.2, 3.8), tam: entre(1.6, 4.6), tom: entre(0.75, 1), x: entre(-0.6, 0.6), z: entre(-0.6, 0.6) }; }));
  const terra = tiros.map(() => Array.from({ length: 90 }, () => { const a = r() * 6.283; const vy = entre(3, 13), va = entre(1, 8); return { vx: Math.cos(a) * va, vz: Math.sin(a) * va, vy, s: entre(0.2, 0.75), g: entre(3, 11), pouso: 2 * vy / GRAV }; }));
  const corF = new THREE.Color();
  // cores da poeira (uma vez)
  { let k = nFuzil; for (let i = 0; i < nFuzil; i++) puff.setColorAt(i, corF.set('#cfc8b6')); tiros.forEach((_, ti) => { for (let j = 0; j < 40; j++) puff.setColorAt(k++, corF.set('#d8d2c4')); for (const p of poeira[ti]) puff.setColorAt(k++, corF.set('#a58e66').multiplyScalar(p.tom)); }); puff.instanceColor.needsUpdate = true; }

  // bandeiras
  const bandeiras = (b.bandeiras || []).map((bd) => {
    const mastro = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 2.9, 6), matPadrao({ color: '#5a4028' }));
    const gp = new THREE.PlaneGeometry(1.3, 0.9, 8, 1); gp.translate(0.65, 0, 0);
    const pano = new THREE.Mesh(gp, bd.textura ? matPadrao({ map: texBandeira(bd.textura), side: THREE.DoubleSide }) : matPadrao({ color: bd.cor || '#efe8da', emissive: new THREE.Color(bd.cor || '#efe8da'), emissiveIntensity: 0.25, side: THREE.DoubleSide }));
    mastro.castShadow = pano.castShadow = true; scene.add(mastro, pano);
    const lista = gente.filter((s) => s.lado === (bd.lado === 'B' ? -1 : 1) && s.papel !== 'artilheiro' && s.f === 2);
    const dono = lista[Math.floor(lista.length * bd.posicao)];
    if (dono.morte && dono.morte.tipo === 'queda') dono.morte = null;
    return { mastro, pano, dono };
  });
  if (bandeiras.length) (globalThis.__figuras ||= []).push({ tipo: 'objetos', nome: 'bandeira da batalha', objs: bandeiras.map((f) => f.mastro) });

  // --- tempo com câmera lenta: [[tReal, tCena], ...] ---
  const pts = b.tempo;
  const cena = (t) => {
    if (!pts) return t;
    if (t <= pts[0][0]) return t - pts[0][0] + pts[0][1];
    for (let i = 1; i < pts.length; i++) if (t <= pts[i][0]) return lerp(pts[i - 1][1], pts[i][1], (t - pts[i - 1][0]) / (pts[i][0] - pts[i - 1][0]));
    const u = pts[pts.length - 1]; return u[1] + (t - u[0]);
  };

  // --- pose ---
  const o = new THREE.Object3D(); o.rotation.order = 'YXZ';
  const mq = new THREE.Matrix4(), v1 = new THREE.Vector3(), v2 = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), oF = new THREE.Object3D();
  const oculto = new THREE.Matrix4().makeScale(0, 0, 0);

  let escondida = false;
  return (tReal) => {
    const t = cena(tReal);
    // antes de "aparece" a batalha não está no mundo (a cena usa o mesmo mapa para outra coisa)
    if (b.aparece !== undefined && tReal < b.aparece) {
      if (!escondida) { for (const s of gente) elenco.esconder(s); elenco.fim(); for (const im of [puff, clarao, torroes, bala, mFlecha]) { for (let i = 0; i < im.count; i++) im.setMatrixAt(i, oculto); im.instanceMatrix.needsUpdate = true; } canhoes.forEach((c) => { c.m.visible = false; }); crateras.forEach((c) => { c.m.visible = false; }); bandeiras.forEach((f) => { f.mastro.visible = f.pano.visible = false; }); escondida = true; }
      return;
    }
    if (escondida) { canhoes.forEach((c) => { c.m.visible = true; }); escondida = false; }
    let iP = 0, iCl = 0;
    for (const s of gente) {
      // quem ainda não entrou não existe (a fumacinha do fuzil guarda o lugar dele na fila de instâncias)
      if (fora(s, t, tReal)) { elenco.esconder(s); if (s.papel === 'fuzil') puff.setMatrixAt(iP++, oculto); continue; }
      const P = { pE: 0, pD: 0, jE: 0, jD: 0, bE: -0.05, bD: -0.05, cE: -0.25, cD: -0.25, lean: 0 };
      let x, z, y;
      const m = s.morte && t >= s.morte.t ? s.morte : null;
      o.scale.set(esc * s.porte, esc * s.alto, esc * s.porte);
      if (m && m.tipo === 'voo') {
        const tau = t - m.t;
        if (tau < m.pouso) {
          x = m.x0 + m.vx * tau; z = m.z0 + m.vz * tau; y = altura(m.x0, m.z0) + m.vy * tau - GRAV * tau * tau / 2 + 0.06;
          o.rotation.set(m.giroX * tau, m.ry, m.giroZ * tau);
          const se = Math.sin(tau * 15 + s.fase);
          P.pE = se * 0.9; P.pD = -se * 0.9; P.jE = 0.9 + se * 0.5; P.jD = 0.9 - se * 0.5; P.bE = -1.6 + Math.sin(tau * 13 + s.fase) * 1.3; P.bD = -1.6 - Math.sin(tau * 11 + s.fase) * 1.3; P.cE = -0.8; P.cD = -0.6;
        } else {
          // pousou: deita, escorrega um pouco
          const d = Math.min(0.5, t - m.t - m.pouso), f = d * (1 - d) * 2;
          x = m.x0 + m.vx * (m.pouso + f * 0.2); z = m.z0 + m.vz * (m.pouso + f * 0.2); y = altura(x, z) + 0.09;
          o.rotation.set(-Math.PI / 2, m.ry, 0); P.pE = 0.3; P.pD = -0.3; P.jE = 0.5; P.jD = 0.1; P.bE = -2.4; P.bD = -0.6; P.cE = -0.5; P.cD = -0.3;
        }
      } else if (m) {
        const q = suave((t - m.t) / 0.42);
        // dobra os joelhos, cai sentado e deita (0,75 s), com um quique pequeno; nada de tábua girando no calcanhar
        const k = (t - m.t) / 0.75, q1 = suave(k / 0.4), q2 = suave((k - 0.25) / 0.75), bate = k > 1 && k < 1.2 ? Math.sin((k - 1) / 0.2 * Math.PI) * 0.025 : 0;
        x = m.x0; z = m.z0; y = altura(x, z) - 0.08 * esc * q1 * (1 - q2) + 0.09 * q2 + bate;
        o.rotation.set(m.para * q2 * q2 * Math.PI / 2, m.ry0 ?? s.ry, 0);
        P.jE = 1.1 * q1 * (1 - q2) + q2 * 0.5; P.jD = 0.9 * q1 * (1 - q2); P.pE = -0.5 * q1 * (1 - q2) + q2 * 0.25; P.pD = -0.4 * q1 * (1 - q2) - q2 * 0.25;
        P.bE = -q2 * 1.2 - q1 * 0.6 * (1 - q2); P.bD = -q2 * 2.2; P.cE = -q2 * 0.6; P.lean = 0.25 * q1 * (1 - q2);
      } else {
        const st = estado(s, t), correndo = st.vel > 0.05; s._mov = correndo;
        x = st.x; z = st.z;
        const ritmo = Math.min(1, st.vel / 1.0), amp = (st.vel > 1.8 ? 0.85 : 0.5) * ritmo, f = st.fase * 6.2832 + s.fase, sf = Math.sin(f);
        y = altura(x, z) + Math.abs(sf) * 0.05 * ritmo;
        if (correndo) {
          P.pE = sf * amp; P.pD = -sf * amp;
          P.jE = 0.2 + Math.max(0, Math.sin(f + 1.2)) * 1.3 * amp; P.jD = 0.2 + Math.max(0, -Math.sin(f + 1.2)) * 1.3 * amp;
        }
        const emLuta = s.papel === 'espada' && !correndo && t > s.inicio;
        if (s.papel === 'espada') {
          if (emLuta) {
            // golpe: desce rápido, sobe devagar; o corpo vai junto, com um passo à frente
            const ci = ((t * 1.7 + s.fase) % 1 + 1) % 1, golpe = ci < 0.2 ? ci / 0.2 : 1 - (ci - 0.2) / 0.8;
            const baioneta = s.arma === 'fuzilBaioneta';
            if (baioneta) { P.bD = lerp(-0.2, -0.95, golpe); P.cD = lerp(-1.25, -0.5, golpe); P.bE = lerp(-0.5, -1.1, golpe); P.cE = lerp(-1.1, -0.45, golpe); P.lean = 0.3 * golpe; }
            else { P.bD = -2.9 + golpe * 2.1; P.cD = -0.55 + golpe * 0.45; P.bE = -0.5 + golpe * 0.3; P.cE = -0.8; P.lean = 0.32 * golpe - 0.05; }
            P.pE = 0.35 * Math.sin(t * 1.7 * 6.283 + s.fase); P.pD = -0.3 - P.pE * 0.4; P.jD = 0.45; P.jE = 0.25;
            const av = 0.12 * golpe; x += s.lado * dx * av; z += s.lado * dz * av;
          } else if (correndo) {
            if (s.arma === 'fuzilBaioneta') { P.bD = -0.75; P.cD = -0.8; P.bE = -1.0; P.cE = -0.6; }
            else { P.bD = -2.4; P.cD = -0.5; P.bE = -sf * 0.7; P.cE = -1.1; }
            P.lean = 0.26;
          } else { P.bD = -1; P.cD = -0.4; }
        } else if (s.papel === 'fuzil') {
          if (correndo) { P.bD = -0.35; P.cD = -1.45; P.bE = -0.75; P.cE = -1.2; P.lean = 0.15; } else if (t > s.inicio) {
            const tau = ((t + s.fase) % s.periodo + s.periodo) % s.periodo, carregando = tau > 0.45 && tau < s.periodo - 0.55;
            if (carregando) { P.bD = -0.3; P.cD = -1.0; P.bE = -0.5; P.cE = -1.5; }
            else { P.bD = -0.82; P.cD = -0.78; P.bE = -1.15; P.cE = -0.42; }
            P.lean = -0.1 * Math.exp(-tau * 9) + (carregando ? 0.02 : 0.08); P.pD = -0.18; P.pE = 0.16; P.jE = 0.22;
          }
        } else if (s.papel === 'arco') {
          const fim = (b.flechas?.tempos || []).reduce((a, tv) => Math.min(a, Math.abs(t - tv - 0.2)), 9), tensao = suave(1 - fim / 0.7);
          P.bE = -1.55; P.cE = -0.1; P.bD = lerp(-1.2, -1.9, tensao); P.cD = lerp(-0.9, -1.6, tensao); P.lean = -0.1;
        } else if (s.papel === 'artilheiro') {
          P.bE = -0.3 + Math.sin(t * 2 + s.fase) * 0.1; P.bD = -0.4 - Math.sin(t * 2 + s.fase) * 0.1; P.cE = -0.5; P.cD = -0.5; P.pE = -0.1; P.pD = 0.1;
        }
        const pc = s.def.procissao, naProc = pc && t - s.inicio < pc.ate;
        if (naProc) { P.pE = sf * 0.34 * ritmo; P.pD = -sf * 0.34 * ritmo; P.jE = 0.1 + Math.max(0, Math.sin(f + 1.2)) * 0.5 * ritmo; P.jD = 0.1 + Math.max(0, -Math.sin(f + 1.2)) * 0.5 * ritmo; P.bE = -0.55; P.cE = -1.15; P.bD = -0.55; P.cD = -1.15; P.lean = 0.05; }
        if (s.arma === 'cruzAlta') { P.bD = -0.75; P.cD = -0.5; }
        const ry = st.ry;
        if (s.def.foge && t > s.def.foge.t + s.fase * 0.05) { const sp = sf; P.bD = -0.35; P.cD = -1.45; P.bE = -sp * 0.7; P.cE = -1.1; P.lean = 0.28; }
        o.rotation.set(0, ry, s.papel === 'espada' && !naProc ? Math.sin(t * 2.3 + s.fase) * 0.05 : 0);
      }
      o.position.set(x, y, z); o.updateMatrix();
      elenco.pose(s, o.matrix, P);
      // tiro de fuzil: fumacinha e clarão na boca da arma
      if (s.papel === 'fuzil') {
        const vivo = !s.semTiro && !m && !s._mov && andou(s, t) >= s.avanco && t > s.inicio;
        const tau = ((t + s.fase) % s.periodo + s.periodo) % s.periodo;
        if (vivo && tau < 0.75 && t - tau > s.inicio + 0.5) {
          const fx = Math.sin(s.ry), fz = Math.cos(s.ry), q = tau / 0.75, tam = (0.3 + q * 1.3) * (1 - q * q) * esc * 0.5;
          oF.position.set(x + fx * (0.9 + q * 0.5), y + 0.6 + q * 0.5, z + fz * (0.9 + q * 0.5)); oF.scale.setScalar(tam); oF.updateMatrix(); puff.setMatrixAt(iP++, oF.matrix);
          if (tau < 0.05) { oF.position.set(x + fx * 0.9, y + 0.55, z + fz * 0.9); oF.scale.setScalar(0.6); oF.updateMatrix(); clarao.setMatrixAt(iCl++, oF.matrix); }
        } else puff.setMatrixAt(iP++, oculto);
      }
    }
    elenco.fim();

    // tiros de canhão
    canhoes.forEach((c) => { c.m.position.copy(c.base); });
    let iT = 0;
    tiros.forEach((tiro, ti) => {
      const tau = t - tiro.t;
      // recuo do canhão e fumaça da boca
      if (tau >= 0 && tau < 0.9) { const re = Math.exp(-tau * 6) * Math.min(1, tau * 40) * 0.6; tiro.canhao.position.set(tiro.base.x - Math.sin(tiro.ang) * re, tiro.base.y, tiro.base.z - Math.cos(tiro.ang) * re); }
      if (tau >= 0 && tau < 0.09) { oF.position.copy(tiro.boca); oF.scale.setScalar(2.6); oF.updateMatrix(); clarao.setMatrixAt(iCl++, oF.matrix); }
      for (let j = 0; j < 40; j++) {
        // 18 da boca do canhão, 22 de rastro da bala
        const k = j / 40, da = ((j * 37) % 40) / 40;
        if (j < 18) {
          const vida = 1.1 + da * 2.2, q = (tau - k * 0.1) / vida;
          if (q > 0 && q < 1) { const ang = (j * 2.399), ad = (0.6 + da * 2.2) * (1 - Math.exp(-q * 3)) * 1.6; oF.position.set(tiro.boca.x + Math.sin(tiro.ang) * ad + Math.cos(ang) * ad * 0.45, tiro.boca.y + q * 2 + Math.sin(ang) * ad * 0.25, tiro.boca.z + Math.cos(tiro.ang) * ad + Math.sin(ang) * ad * 0.45); oF.scale.setScalar((b.fumaca ?? 1) * ((1.5 + da * 2.8) * Math.sin(Math.PI * Math.pow(q, 0.5)))); oF.updateMatrix(); puff.setMatrixAt(iP++, oF.matrix); } else puff.setMatrixAt(iP++, oculto);
        } else {
          const nasce = ((j - 18) / 22) * tiro.voo, q = (tau - nasce) / 0.9;
          if (q > 0 && q < 1 && nasce < tiro.voo) { const u = nasce / tiro.voo; v1.lerpVectors(tiro.boca, tiro.alvo, u); v1.y += 4 * tiro.topo * u * (1 - u); oF.position.copy(v1); oF.scale.setScalar(0.9 * (1 - q) * (0.4 + q)); oF.updateMatrix(); puff.setMatrixAt(iP++, oF.matrix); } else puff.setMatrixAt(iP++, oculto);
        }
      }
      // a bala
      if (tau >= 0 && tau < tiro.voo) { const u = tau / tiro.voo; v1.lerpVectors(tiro.boca, tiro.alvo, u); v1.y += 4 * tiro.topo * u * (1 - u); oF.position.copy(v1); oF.scale.setScalar(0.65); oF.updateMatrix(); bala.setMatrixAt(iT++, oF.matrix); } else bala.setMatrixAt(iT++, oculto);
      // impacto: clarão, poeira, torrões, cratera
      const ti2 = t - tiro.impacto;
      if (ti2 >= 0 && ti2 < 0.22) { const q = ti2 / 0.22; oF.position.copy(tiro.alvo); oF.position.y += 0.9; oF.scale.setScalar(3.5 + q * 5.5); oF.scale.multiplyScalar(1 - q * q * 0.8); oF.updateMatrix(); clarao.setMatrixAt(iCl++, oF.matrix); }
      for (const p of poeira[ti]) {
        if (ti2 >= 0 && ti2 < p.vida) {
          const q = ti2 / p.vida, ar = 1 - Math.exp(-ti2 * 1.8);
          oF.position.set(tiro.alvo.x + p.x + p.vx * ar * 0.75, tiro.alvo.y + 0.2 + p.vy * ar * 0.42, tiro.alvo.z + p.z + p.vz * ar * 0.75);
          oF.scale.setScalar(p.tam * (0.5 + q * 1.4) * Math.pow(1 - q, 0.7) * Math.min(1, ti2 * 14)); oF.updateMatrix(); puff.setMatrixAt(iP++, oF.matrix);
        } else puff.setMatrixAt(iP++, oculto);
      }
      terra[ti].forEach((p, j) => {
        const i = ti * 90 + j;
        if (ti2 < 0) { torroes.setMatrixAt(i, oculto); return; }
        const tt = Math.min(ti2, p.pouso);
        oF.position.set(tiro.alvo.x + p.vx * tt, tiro.alvo.y + 0.1 + p.vy * tt - GRAV * tt * tt / 2, tiro.alvo.z + p.vz * tt);
        oF.rotation.set(tt * p.g, tt * p.g * 0.7, 0); oF.scale.setScalar(p.s); oF.updateMatrix(); torroes.setMatrixAt(i, oF.matrix); oF.rotation.set(0, 0, 0);
      });
      const cr = crateras[ti];
      if (ti2 >= 0) { const q = suave(ti2 / 0.25) * cr.r; cr.m.visible = true; cr.m.scale.setScalar(q); } else cr.m.visible = false;
    });
    while (iCl < clarao.count) clarao.setMatrixAt(iCl++, oculto);
    while (iP < puff.count) puff.setMatrixAt(iP++, oculto);
    puff.instanceMatrix.needsUpdate = clarao.instanceMatrix.needsUpdate = torroes.instanceMatrix.needsUpdate = bala.instanceMatrix.needsUpdate = true;

    // flechas
    flechas.forEach((f, i) => {
      const tau = t - f.tir;
      if (tau < 0) { mFlecha.setMatrixAt(i, oculto); return; }
      const u = Math.min(1, tau / f.voo), arco = (x) => { v1.lerpVectors(f.ini, f.fim, x); v1.y += 4 * f.topo * x * (1 - x); return v1; };
      const p = arco(u).clone(), a2 = arco(Math.max(0, Math.min(1, u - 0.01))).clone(), a3 = arco(Math.min(1, u + 0.01)).clone();
      v2.subVectors(a3, a2).normalize();
      mq.lookAt(v2, v1.set(0, 0, 0), up);   // +z da flecha (a ponta) na direção do voo
      oF.quaternion.setFromRotationMatrix(mq); oF.position.copy(p); oF.scale.setScalar(esc); oF.updateMatrix(); mFlecha.setMatrixAt(i, oF.matrix); oF.quaternion.identity();
    });
    mFlecha.instanceMatrix.needsUpdate = true;

    // bandeiras seguem quem as carrega
    for (const f of bandeiras) {
      const s = f.dono, caido = s.morte && t >= s.morte.t, ausente = fora(s, t, tReal);
      f.mastro.visible = f.pano.visible = !caido && !ausente;
      if (caido || ausente) continue;
      const x = xDe(s, t), z = zDe(s, t), y = altura(x, z);
      f.mastro.position.set(x + 0.15, y + 1.45, z); f.pano.position.set(x + 0.15, y + 2.25, z);
      f.pano.rotation.y = Math.PI / 2 * -s.lado + Math.sin(t * 2) * 0.15;
      const pp = f.pano.geometry.attributes.position;
      for (let k = 0; k < pp.count; k++) { const xx = pp.getX(k); pp.setZ(k, Math.sin(xx * 4 - t * 6) * 0.1 * xx); }
      pp.needsUpdate = true;
    }
  };
}
