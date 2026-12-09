// Formações e construções dos episódios novos: quadrado de infantaria (1815), liteira carregada (Cajamarca), kallanka e ushnu.
// Tudo aqui tem sorteio próprio: a cena que não usa estes campos continua igual, quadro a quadro.
import * as THREE from 'three';
import { Elenco, vestir, caixa, cilindro, juntar, QUADRIL } from './boneco.js';
import { panoLavrado, LAVRADA } from './cidade.js';

const rad = (g) => (g * Math.PI) / 180;
const suave = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const sorteio = (s) => () => { s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };

// Quadrado de infantaria: {centro, def, porLado, fileiras, espaco, escala, rot, inicio, salvas: [t], baixas: [{t, frac, dur}]}.
// Cada um dos 4 lados olha para fora; a primeira fileira ajoelha com a baioneta para cima, as de trás apontam. Quem cai, cai e fica no chão.
function quadrados(cena, { scene, altura, matPadrao, atualizadores }) {
  for (const [iq, q] of (cena.quadrados || []).entries()) {
    const r = sorteio((cena.semente ?? 1) * 31 + iq * 977 + 7), escolha = (l) => l[Math.floor(r() * l.length) % l.length];
    const nL = q.porLado ?? 14, nF = q.fileiras ?? 3, esp = q.espaco ?? 0.62, es = q.escala ?? 1.35, [cx, cz] = q.centro, rot = rad(q.rot ?? 0);
    const membros = [], metade = ((nL - 1) * esp) / 2 + (nF - 1) * esp;
    for (let lado = 0; lado < 4; lado++) {
      const ang = rot + lado * Math.PI / 2, nx = Math.sin(ang), nz = Math.cos(ang), tx = nz, tz = -nx;
      for (let f = 0; f < nF; f++) for (let c = 0; c < nL; c++) {
        if (f === nF - 1 && c === nL - 1) continue;      // na última fileira, o canto é o mesmo ponto do lado seguinte
        const lat = (c - (nL - 1) / 2) * esp + (r() - 0.5) * 0.1, prof = metade - f * esp + (r() - 0.5) * 0.08;
        const x = cx + nx * prof + tx * lat, z = cz + nz * prof + tz * lat;
        const b = (q.baixas || []).find((k) => r() < (k.frac ?? 0.1));
        membros.push({ ...vestir(q.def, escolha), arma: 'fuzilBaioneta', x, z, y: altura(x, z), ry: ang + (r() - 0.5) * 0.14, f, porte: 0.92 + r() * 0.2, cai: b ? b.t + r() * (b.dur ?? 1.2) : null, fase: r() * 6.28, atraso: r() * 0.35, tomba: f === 0 ? 1 : f === nF - 1 ? -1 : 0 });   // a primeira cai para fora, a última para dentro; a do meio desaba no lugar, sem cruzar a vizinha
      }
    }
    const elenco = new Elenco(membros, { scene, matPadrao, nome: `quadrado ${iq}` });
    const Mt = new THREE.Matrix4(), P = new THREE.Vector3(), Q = new THREE.Quaternion(), E = new THREE.Euler(0, 0, 0, 'YXZ'), S = new THREE.Vector3();
    const salvas = q.salvas || [];
    atualizadores.push((t) => {
      const antes = t < (q.inicio ?? -1e9);
      for (const m of membros) {
        const aj = m.f === 0, k = m.cai === null ? 0 : suave((t - m.cai) / 0.7);
        let coice = 0; for (const s of salvas) { const d = t - s - m.atraso * 0.3; if (d >= 0 && d < 0.5) coice = Math.max(coice, 1 - d / 0.5); }
        const resp = Math.sin(t * 1.3 + m.fase) * 0.012 * (1 - k); coice *= 1 - k;
        const pose = aj ? { pE: -1.35, pD: 0.25, jE: 1.5, jD: 1.95, bE: -1.15, bD: -1.0, cE: -0.55, cD: -0.55, lean: 0.12 } : { pE: -0.14, pD: 0.14, jE: 0.1, jD: 0.1, bE: -1.05, bD: antes ? -0.95 : -1.32, cE: -0.55, cD: -0.28, lean: resp - coice * 0.09 };
        const desce = aj ? (QUADRIL - 0.17) * es * m.porte : 0;
        P.set(m.x, m.y - desce * (1 - k) + (m.tomba ? 0.06 * es * k : -0.13 * es * m.porte * k), m.z); E.set(k * (m.tomba ? Math.PI / 2 * m.tomba : 0.45), m.ry, 0); Q.setFromEuler(E); S.setScalar(es * m.porte);
        elenco.pose(m, Mt.compose(P, Q, S), k > 0 ? { ...pose, bE: pose.bE * (1 - k) - 2.2 * k, bD: pose.bD * (1 - k) - 0.5 * k, ...(m.tomba ? {} : { pE: -1.2 * k, pD: -1.3 * k, jE: 1.7 * k, jD: 1.8 * k }) } : pose);
      }
      elenco.fim();
    });
  }
}

// Liteira: plataforma nos ombros dos heróis da lista `seguir` (os carregadores), que andam por fora dela, debaixo das varas. A lista vai da frente para trás.
function liteiras(cena, { scene, matPadrao, atualizadores }) {
  for (const l of cena.liteiras || []) {
    const es = l.escala ?? 1.35, E = es * 0.8, cor = l.cor || '#c9a23a', ouro = l.ouro || '#f1cf5e', c = l.comprimento ?? 3.2, w = l.largura ?? 1.2, v = (l.lat ?? 1.0) / E;
    const geo = juntar([caixa(w, 0.1, c, 0, 0, 0, cor), caixa(v * 2, 0.07, 0.09, 0, -0.03, c * 0.42, '#6e4522'), caixa(v * 2, 0.07, 0.09, 0, -0.03, -c * 0.42, '#6e4522'), caixa(0.09, 0.09, c * 1.7, -v, -0.03, 0, '#6e4522'), caixa(0.09, 0.09, c * 1.7, v, -0.03, 0, '#6e4522'),
      caixa(w, 0.55, 0.08, 0, 0.3, -c * 0.46, ouro), caixa(0.07, 0.26, c, -w * 0.47, 0.17, 0, ouro), caixa(0.07, 0.26, c, w * 0.47, 0.17, 0, ouro), caixa(w * 0.62, 0.1, 0.8, 0, 0.1, 0, '#a8291c')]);
    const me = new THREE.Mesh(geo, matPadrao({ vertexColors: true })); me.castShadow = me.receiveShadow = true; me.userData.classe = 7; me.frustumCulled = false; me.scale.setScalar(E); scene.add(me);
    (globalThis.__figuras ||= []).push({ tipo: 'objetos', nome: 'liteira', objs: [me] });
    const fig = (globalThis.__figuras || []).find((f) => f.nome === 'heróis'), ms = () => (l.seguir || []).map((i) => fig?.membros[i]).filter(Boolean);
    let ry = l.ry ?? 0;
    atualizadores.push(() => {
      const lista = ms(); if (!lista.length) return; let x = 0, y = 0, z = 0;
      for (const m of lista) { x += m._x; y += m._y; z += m._z; } x /= lista.length; y /= lista.length; z /= lista.length;
      if (lista.length >= 4) { const n = lista.length, a = lista[0], b = lista[1], c2 = lista[n - 2], d = lista[n - 1], dx = (a._x + b._x - c2._x - d._x) / 2, dz = (a._z + b._z - c2._z - d._z) / 2; if (Math.hypot(dx, dz) > 0.3) ry = Math.atan2(dx, dz); }
      me.position.set(x, y + (l.altura ?? 0.37) * es + 0.14, z); me.rotation.y = ry;
    });
  }
}

// Kallanka: salão inca comprido, de pedra, com telhado de palha e portas trapezoidais. {pos, rot, comp, larg, alt, portas, cor, palha, lados}
function kallankas(cena, { scene, altura, matPadrao }) {
  const mat = matPadrao({ vertexColors: true });
  for (const k of cena.kallankas || []) {
    const comp = k.comp ?? 26, larg = k.larg ?? 6, alt = k.alt ?? 3.2, cor = k.cor || '#9c8f7a', palha = k.palha || '#a8843e', n = k.portas ?? 7;
    const pecas = [caixa(comp, alt, 0.5, 0, alt / 2, -larg / 2, cor), caixa(0.5, alt, larg, -comp / 2, alt / 2, 0, cor), caixa(0.5, alt, larg, comp / 2, alt / 2, 0, cor)];
    // parede da frente com vão de verdade (quem sai a cavalo passa por ele), de jamba inclinada, e o escuro do salão por dentro
    const vao = k.vao ?? 2.2, altV = k.altVao ?? Math.min(alt - 0.4, 2.7), ESC = '#0a0705', zF = larg / 2; let esq = -comp / 2;
    for (let i = 0; i < n; i++) {
      const x = ((i + 0.5) / n - 0.5) * comp;
      pecas.push(caixa(x - vao / 2 - esq, alt, 0.5, (x - vao / 2 + esq) / 2, alt / 2, zF, cor), caixa(vao, alt - altV, 0.5, x, (alt + altV) / 2, zF, cor), caixa(0.3, altV, 0.52, x - vao / 2 + 0.05, altV / 2, zF, cor, 0, 0, -0.09), caixa(0.3, altV, 0.52, x + vao / 2 - 0.05, altV / 2, zF, cor, 0, 0, 0.09));
      esq = x + vao / 2;
    }
    pecas.push(caixa(comp / 2 - esq, alt, 0.5, (comp / 2 + esq) / 2, alt / 2, zF, cor), caixa(comp, 0.06, larg, 0, 0.04, 0, ESC), caixa(comp, 0.06, larg, 0, alt - 0.04, 0, ESC), caixa(comp - 0.6, alt, 0.05, 0, alt / 2, -zF + 0.28, ESC), caixa(0.05, alt, larg - 0.5, -comp / 2 + 0.28, alt / 2, 0, ESC), caixa(0.05, alt, larg - 0.5, comp / 2 - 0.28, alt / 2, 0, ESC));
    const teto = new THREE.BufferGeometry(), a = comp / 2 + 0.7, b = larg / 2 + 0.9, h = alt, t = alt + larg * 0.55;
    teto.setAttribute('position', new THREE.Float32BufferAttribute([-a, h, b, a, h, b, a, t, 0, -a, h, b, a, t, 0, -a, t, 0, a, h, -b, -a, h, -b, -a, t, 0, a, h, -b, -a, t, 0, a, t, 0], 3)); teto.computeVertexNormals();
    const c = new THREE.Color(palha), cs = []; for (let i = 0; i < 12; i++) cs.push(c.r, c.g, c.b); teto.setAttribute('color', new THREE.Float32BufferAttribute(cs, 3));
    const fixo = new Float32Array(12).fill(1); teto.setAttribute('fixo', new THREE.BufferAttribute(fixo, 1));
    const me = new THREE.Mesh(juntar(pecas), mat), te = new THREE.Mesh(teto, mat);
    for (const m of [me, te]) { m.position.set(k.pos[0], altura(k.pos[0], k.pos[1]), k.pos[1]); m.rotation.y = rad(k.rot ?? 0); m.castShadow = m.receiveShadow = true; scene.add(m); }
    me.userData.classe = 6; te.userData.classe = 9;
  }
  // ushnu: plataforma de degraus no meio da praça
  for (const u of cena.ushnus || []) {
    const n = u.degraus ?? 3, L = u.lado ?? 9, h = u.alt ?? 0.8, cor = u.cor || '#a89a84', p = [];
    for (let i = 0; i < n; i++) { const l = L * (1 - i / (n + 0.5)); p.push(caixa(l, h, l, 0, h * (i + 0.5), 0, cor)); }
    if (u.escada) { const nd = Math.round(n * h / 0.3), lar = u.larguraEscada ?? 1.6; for (let i = 0; i < nd; i++) { const q = i / nd; p.push(caixa(lar, 0.3, 0.42, 0, 0.15 + i * 0.3, L / 2 + 0.2 - q * (L / 2) * (n / (n + 0.5)), cor)); } }   // escada na face +z
    const me = new THREE.Mesh(juntar(p), mat); me.position.set(u.pos[0], altura(u.pos[0], u.pos[1]), u.pos[1]); me.rotation.y = rad(u.rot ?? 0); me.castShadow = me.receiveShadow = true; me.userData.classe = 6; scene.add(me);
    if (u.lavrada) {     // cada degrau com pedra lavrada nos quatro lados (a escada fica lisa, por cima)
      const r = sorteio(Math.round(u.pos[0] * 13 + u.pos[1] * 29) + 3), lav = [], o = { pedra: u.pedra ?? [1.2, 0.5], cores: u.cores || LAVRADA, inclina: 0.0 };
      for (let i = 0; i < n; i++) { const l = L * (1 - i / (n + 0.5)); for (let s = 0; s < 4; s++) { const Mf = new THREE.Matrix4().makeRotationY(s * Math.PI / 2); Mf.multiply(new THREE.Matrix4().makeTranslation(0, 0, l / 2 + 0.005)); panoLavrado(lav, Mf, -l / 2, l / 2, h * i, h, r, o); } }
      const ml = new THREE.Mesh(juntar(lav), mat); ml.position.copy(me.position); ml.rotation.copy(me.rotation); ml.castShadow = ml.receiveShadow = true; ml.userData.classe = 6; scene.add(ml);
    }
  }
}

// Fogueiras: muitos pontos de fogo no chão, nascendo e apagando um a um. {anel: {centro, raio, largura}} ou {area: [x, z, rx, rz]} ou {pontos}; n, tam, surge {t, dur}, apaga {t, dur}, ordem 'angulo' ou 'sorte'.
// O sumiço é a ideia da cena, como o lápis que apaga; não entra no verificador.
function fogueiras(cena, { scene, altura, atualizadores }) {
  for (const [ifg, f] of (cena.fogueiras || []).entries()) {
    const r = sorteio((cena.semente ?? 1) * 17 + ifg * 131 + 3), n = f.pontos ? f.pontos.length : f.n ?? 3000, tam = f.tam ?? 0.7, L = [];
    for (let i = 0; i < n; i++) {
      let x, z, ang = r() * 6.2832;
      if (f.pontos) [x, z] = f.pontos[i];
      else if (f.anel) { const { centro: c, raio: ra, largura: w = ra * 0.25 } = f.anel, d = ra + (r() - 0.5) * w; x = c[0] + Math.cos(ang) * d; z = c[1] + Math.sin(ang) * d; }
      else { const [cx, cz, rx, rz] = f.area, d = Math.sqrt(r()); x = cx + Math.cos(ang) * d * rx; z = cz + Math.sin(ang) * d * rz; }
      L.push({ x, z, y: altura(x, z) + 0.2 * tam, ang, sorte: r(), s: tam * (0.7 + r() * 0.7), f1: 5 + r() * 6, f2: r() * 6.28 });
    }
    L.sort((a, b) => (f.ordem === 'sorte' ? a.sorte - b.sorte : a.ang - b.ang));
    const mat = new THREE.MeshBasicMaterial({ color: '#ffffff', toneMapped: false, fog: false }), im = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 0), mat, n), c = new THREE.Color(), cs = f.cores || ['#ffb040', '#ff8a2a', '#ffd070', '#ff6a20'];
    L.forEach((p, i) => im.setColorAt(i, c.set(cs[Math.floor(p.sorte * 977) % cs.length]))); im.frustumCulled = false; im.userData.classe = 1; scene.add(im);
    const O = new THREE.Object3D(), sg = f.surge, ap = f.apaga, tq = f.nasce ?? 0.5;
    atualizadores.push((t) => {
      L.forEach((p, i) => {
        const u = n > 1 ? i / (n - 1) : 0, a = sg ? suave((t - (sg.t + sg.dur * u)) / tq) : 1, b = ap ? 1 - suave((t - (ap.t + ap.dur * u)) / tq) : 1, k = a * b;
        O.position.set(p.x, p.y, p.z); O.scale.setScalar(k <= 0.001 ? 0 : p.s * k * (1 + 0.16 * Math.sin(t * p.f1 + p.f2))); O.updateMatrix(); im.setMatrixAt(i, O.matrix);
      });
      im.instanceMatrix.needsUpdate = true;
    });
  }
}

// Acampamento: barraca às milhares, numa malha só. {area: [x, z, rx, rz], n, tam, cores, passo}; `barracas` é uma por uma e serve para poucas.
function acampamentos(cena, { scene, altura, matPadrao, ocupado }) {
  for (const [ia, a] of (cena.acampamentos || []).entries()) {
    const r = sorteio((cena.semente ?? 1) * 23 + ia * 211 + 5), [cx, cz, rx, rz] = a.area, n = a.n ?? 4000, tam = a.tam ?? 1.5, ps = [];
    const lado = Math.sqrt((Math.PI * rx * rz) / n);        // malha torta: acampamento tem rua, não é chuva de barraca
    for (let z = -rz; z < rz && ps.length < n; z += lado) for (let x = -rx; x < rx && ps.length < n; x += lado) {
      if ((x * x) / (rx * rx) + (z * z) / (rz * rz) > 1) continue;
      const px = cx + x + (r() - 0.5) * lado * 0.55, pz = cz + z + (r() - 0.5) * lado * 0.55;
      if (ocupado && ocupado(px, pz, 0.4)) continue; ps.push([px, pz]);
    }
    const geo = new THREE.CylinderGeometry(0.03, 1, 1.2, 4, 1); geo.rotateY(Math.PI / 4); geo.translate(0, 0.6, 0);
    const im = new THREE.InstancedMesh(geo, matPadrao({}), ps.length), O = new THREE.Object3D(), c = new THREE.Color(), cs = a.cores || ['#efe6d0', '#e4d8bc', '#f4ecd8', '#d8c8a6'];
    ps.forEach(([x, z], i) => { O.position.set(x, altura(x, z), z); O.rotation.y = r() * 1.2; O.scale.setScalar(tam * (0.8 + r() * 0.45)); O.updateMatrix(); im.setMatrixAt(i, O.matrix); im.setColorAt(i, c.set(cs[Math.floor(r() * cs.length) % cs.length])); });
    im.castShadow = im.receiveShadow = true; im.frustumCulled = false; im.userData.classe = 8; scene.add(im);
  }
}

// Pedra rolando encosta abaixo: {de: [x, z], ate: [x, z], t, dur, tam}. Acelera, gira pelo caminho, para e levanta poeira.
function pedras(cena, { scene, altura, matPadrao, atualizadores }) {
  for (const [ip, q] of (cena.pedras || []).entries()) {
    const tam = q.tam ?? 1.6, dur = q.dur ?? 3, g = new THREE.IcosahedronGeometry(tam, 1), r = sorteio((cena.semente ?? 1) * 7 + ip * 53), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) { const k = 0.82 + 0.3 * Math.abs(Math.sin(p.getX(i) * 3.1 / tam + p.getY(i) * 5.3 / tam + ip)); p.setXYZ(i, p.getX(i) * k, p.getY(i) * k, p.getZ(i) * k); } g.computeVertexNormals();
    const me = new THREE.Mesh(g, matPadrao({ color: q.cor || '#847c6e', flatShading: true })); me.castShadow = me.receiveShadow = true; me.userData.classe = 6; scene.add(me);
    const dx = q.ate[0] - q.de[0], dz = q.ate[1] - q.de[1], L = Math.hypot(dx, dz), eixo = new THREE.Vector3(dz / L, 0, -dx / L);
    const n = 26, puffs = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 1), matPadrao({ color: q.poeira || '#c8b48c', roughness: 1, transparent: true, opacity: 0.55, depthWrite: false }), n), O = new THREE.Object3D(), itens = Array.from({ length: n }, () => ({ a: r() * 6.283, v: 1.5 + r() * 5, u: 1 + r() * 4, s: 0.8 + r() * 2 }));
    puffs.frustumCulled = false; scene.add(puffs);
    atualizadores.push((t) => {
      const u = Math.min(1, Math.max(0, (t - q.t) / dur)), s = u * u, x = q.de[0] + dx * s, z = q.de[1] + dz * s;
      me.position.set(x, altura(x, z) + tam * 0.8 + Math.abs(Math.sin(s * 14)) * tam * 0.4 * (1 - s), z); me.setRotationFromAxisAngle(eixo, (s * L) / tam);
      const d = t - (q.t + dur);
      itens.forEach((it, i) => { const k = d > 0 ? Math.min(1, d / 2.4) : 0; O.position.set(q.ate[0] + Math.cos(it.a) * it.v * k * 1.4, altura(q.ate[0], q.ate[1]) + 0.4 + it.u * k, q.ate[1] + Math.sin(it.a) * it.v * k * 1.4); O.scale.setScalar(d > 0 ? it.s * Math.sin(Math.min(1, k * 1.05) * Math.PI) + 0.001 : 0); O.updateMatrix(); puffs.setMatrixAt(i, O.matrix); });
      puffs.instanceMatrix.needsUpdate = true;
    });
  }
}

// Porta de pedra inca que abre por dentro: muro com vão trapezoidal e folha numa dobradiça. {pos, rot, largura, altura, comp, abre, abreDur, cor, folha, deFora}
function portasIncas(cena, { scene, altura, matPadrao, atualizadores }) {
  const mat = matPadrao({ vertexColors: true });
  for (const k of cena.portasIncas || []) {
    const v = k.largura ?? 1.6, h = k.altura ?? 2.6, H = k.alturaMuro ?? 4, C = k.comp ?? 18, e = 0.9, cor = k.cor || '#8e8270', folha = k.folha || '#5a4630';
    const parede = juntar([caixa((C - v) / 2, H, e, -(C + v) / 4, H / 2, 0, cor), caixa((C - v) / 2, H, e, (C + v) / 4, H / 2, 0, cor), caixa(v, H - h, e, 0, (H + h) / 2, 0, cor), caixa(0.34, h, e, -v / 2 + 0.1, h / 2, 0, cor, 0, 0, -0.1), caixa(0.34, h, e, v / 2 - 0.1, h / 2, 0, cor, 0, 0, 0.1)]);
    const g0 = new THREE.Group(); g0.position.set(k.pos[0], altura(k.pos[0], k.pos[1]), k.pos[1]); g0.rotation.y = rad(k.rot ?? 0); scene.add(g0);
    const me = new THREE.Mesh(parede, mat); me.castShadow = me.receiveShadow = true; me.userData.classe = 6; g0.add(me);
    if (k.pedra) {     // pedra lavrada nas duas faces, encaixada na própria parede: de perto não vira chapa
      const r = sorteio(Math.round(k.pos[0] * 31 + k.pos[1] * 17) + 5), lav = [], o = { pedra: k.pedra, cores: k.cores || LAVRADA, inclina: 0 };
      for (const s of [1, -1]) { const Mf = new THREE.Matrix4().makeRotationY(s > 0 ? 0 : Math.PI).setPosition(0, 0, s * e / 2 + 0.01); panoLavrado(lav, Mf, -C / 2, -v / 2, -0.6, H + 0.6, r, o); panoLavrado(lav, Mf, v / 2, C / 2, -0.6, H + 0.6, r, o); panoLavrado(lav, Mf, -v / 2 - 0.15, v / 2 + 0.15, h + 0.05, H - h - 0.05, r, o); }
      const ml = new THREE.Mesh(juntar(lav), mat); ml.castShadow = ml.receiveShadow = true; ml.userData.classe = 6; g0.add(ml);
    }
    const dob = new THREE.Group(); dob.position.set(-v / 2 + 0.22, 0, -e / 2); g0.add(dob);
    const fo = new THREE.Mesh(caixa(v - 0.4, h - 0.1, 0.1, (v - 0.4) / 2, h / 2, 0, folha), mat); fo.castShadow = fo.receiveShadow = true; fo.userData.classe = 7; dob.add(fo);
    atualizadores.push((t) => { dob.rotation.y = 1.75 * suave((t - (k.abre ?? 1e9)) / (k.abreDur ?? 1.4)); });
  }
}

// Qollqa: armazéns redondos em fileira na encosta. {de: [x, z], ate: [x, z], n, raio, alt, cor, palha}
function qollqas(cena, { scene, altura, matPadrao }) {
  for (const q of cena.qollqas || []) {
    const n = q.n ?? 12, ra = q.raio ?? 1.5, al = q.alt ?? 2.4, g = juntar([cilindroQ(ra, ra * 1.05, al, al / 2, q.cor || '#a89a84'), cilindroQ(0.05, ra * 1.25, ra * 1.1, al + ra * 0.55, q.palha || '#a8843e')]), im = new THREE.InstancedMesh(g, matPadrao({ vertexColors: true }), n), O = new THREE.Object3D();
    for (let i = 0; i < n; i++) { const u = n > 1 ? i / (n - 1) : 0, x = q.de[0] + (q.ate[0] - q.de[0]) * u, z = q.de[1] + (q.ate[1] - q.de[1]) * u; O.position.set(x, altura(x, z), z); O.updateMatrix(); im.setMatrixAt(i, O.matrix); }
    im.castShadow = im.receiveShadow = true; im.frustumCulled = false; im.userData.classe = 6; scene.add(im);
  }
}
const cilindroQ = (rt, rb, h, y, cor) => cilindro(rt, rb, h, 0, y, 0, cor, 12);

// Lajes: estrada de pedra com degraus. {pontos, largura, passo, cor}
function lajes(cena, { scene, altura, matPadrao }) {
  for (const l of cena.lajes || []) {
    const curva = l.reta ? new THREE.CatmullRomCurve3(l.pontos.map(([x, z]) => new THREE.Vector3(x, 0, z)), false, 'catmullrom', 0) : new THREE.CatmullRomCurve3(l.pontos.map(([x, z]) => new THREE.Vector3(x, 0, z))), L = curva.getLength(), pa = l.passo ?? 1.1, n = Math.floor(L / pa), w = l.largura ?? 2.6, r = sorteio(n * 7 + 1);
    const nc = l.colunas ?? 1, im = new THREE.InstancedMesh(new THREE.BoxGeometry(1, l.alto ?? 0.22, 1), matPadrao({}), nc === 1 ? n : n * (nc + 1)), O = new THREE.Object3D(), c = new THREE.Color(), v = new THREE.Vector3(), tg = new THREE.Vector3(), cs = l.cores || ['#a89a84', '#988a74', '#b4a68e', '#8e8270'];
    for (let i = 0; i < n; i++) { const u = (i + 0.5) / n; curva.getPointAt(u, v); curva.getTangentAt(u, tg); O.rotation.y = Math.atan2(tg.x, tg.z); const y = altura(v.x, v.z) + (l.sobe ?? 0.08);
      if (nc === 1) { O.position.set(v.x, y, v.z); O.scale.set(w * (0.92 + r() * 0.12), 1, pa * 0.9); O.updateMatrix(); im.setMatrixAt(i, O.matrix); im.setColorAt(i, c.set(cs[Math.floor(r() * cs.length) % cs.length])); }
      else { let x = -w / 2 + (i % 2 ? w / nc / 2 : 0) - (i % 2 ? w / nc : 0); for (let q = 0; q < nc + 1; q++) { const lg = w / nc * (0.75 + r() * 0.5), x0 = Math.max(-w / 2, x), x1 = Math.min(w / 2, x + lg), id = i * (nc + 1) + q; x += lg; if (x1 <= x0) { O.position.set(0, -50, 0); O.scale.setScalar(0); O.updateMatrix(); im.setMatrixAt(id, O.matrix); im.setColorAt(id, c.set(cs[0])); continue; } const m = (x0 + x1) / 2; O.position.set(v.x + tg.z * m, y + (r() - 0.5) * 0.03, v.z - tg.x * m); O.scale.set((x1 - x0) * 0.96, 1, pa * (l.funda ?? 0.9)); O.updateMatrix(); im.setMatrixAt(id, O.matrix); im.setColorAt(id, c.set(cs[Math.floor(r() * cs.length) % cs.length])); } }
    }
    im.castShadow = im.receiveShadow = true; im.frustumCulled = false; im.userData.classe = l.classe ?? 6; scene.add(im);
  }
}

// Buraco coberto na rua: boca escura com a beira de terra e galhos caídos. {pos, largura, comp, rot}
function buracos(cena, { scene, altura, matPadrao }) {
  const mat = matPadrao({ vertexColors: true });
  for (const b of cena.buracos || []) {
    const w = b.largura ?? 3, c = b.comp ?? 2.2, r = sorteio(Math.round(b.pos[0] * 13 + b.pos[1] * 7) + 11), p = [caixa(w, 0.03, c, 0, 0.03, 0, '#080504')];
    for (let i = 0; i < 9; i++) { const a = r() * 6.283; p.push(caixa(0.09, 0.08, 1 + r(), Math.cos(a) * w * 0.55, 0.07, Math.sin(a) * c * 0.55, '#6e4f30', r() * 0.3, a)); }
    p.push(caixa(w + 0.5, 0.1, 0.3, 0, 0.05, c / 2 + 0.1, '#7a6444'), caixa(w + 0.5, 0.1, 0.3, 0, 0.05, -c / 2 - 0.1, '#7a6444'), caixa(0.3, 0.1, c, w / 2 + 0.1, 0.05, 0, '#7a6444'), caixa(0.3, 0.1, c, -w / 2 - 0.1, 0.05, 0, '#7a6444'));
    const me = new THREE.Mesh(juntar(p), mat); me.position.set(b.pos[0], altura(b.pos[0], b.pos[1]), b.pos[1]); me.rotation.y = rad(b.rot ?? 0); me.receiveShadow = true; me.userData.classe = 2; scene.add(me);
  }
}

export function construirFormacoes(cena, ctx) {
  if (cena.pedras) pedras(cena, ctx);
  if (cena.portasIncas) portasIncas(cena, ctx);
  if (cena.qollqas) qollqas(cena, ctx);
  if (cena.lajes) lajes(cena, ctx);
  if (cena.buracos) buracos(cena, ctx);
  if (cena.fogueiras) fogueiras(cena, ctx);
  if (cena.acampamentos) acampamentos(cena, ctx);
  if (cena.quadrados) quadrados(cena, ctx);
  if (cena.kallankas || cena.ushnus) kallankas(cena, ctx);
  if (cena.liteiras) liteiras(cena, ctx);
}
