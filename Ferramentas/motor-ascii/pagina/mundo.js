// Mundo-diorama: terreno por semente, rio, trilhas, pontes, vegetação, arraial, exércitos, inscrições e câmera.
// Tudo depende só da semente e do tempo t (segundos): o quadro N sai sempre igual.
import * as THREE from 'three';
import { comHash } from './hash.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { Reflector } from 'three/addons/objects/Reflector.js';
import { TEMAS } from './temas.js';
import { construirBatalha } from './batalha.js';
import { Elenco, vestir } from './boneco.js';
import { construirObjetos } from './objetos.js';
import { construirFormacoes } from './formacoes.js';
import { construirCidade } from './cidade.js';

// Material padrão: PBR fosco, faces chapadas (low-poly), recebe a luz do céu (environment).
const matPadrao = (o = {}) => new THREE.MeshStandardMaterial({ roughness: 0.9, metalness: 0, ...o });

// ---------- acaso com semente ----------
function rngDe(semente) {
  let a = (semente >>> 0) || 1;
  return () => {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const entre = (r, a, b) => a + (b - a) * r();
const escolhe = (r, lista) => lista[Math.floor(r() * lista.length) % lista.length];

function ruidoDe(r) {
  const P = new Uint8Array(512), p = [...Array(256).keys()];
  for (let i = 255; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [p[i], p[j]] = [p[j], p[i]]; }
  for (let i = 0; i < 512; i++) P[i] = p[i & 255];
  const v = (i, j) => P[P[i & 255] + (j & 255)] / 255;
  const s = (t) => t * t * (3 - 2 * t);
  const n = (x, y) => {
    const i = Math.floor(x), j = Math.floor(y), fx = s(x - i), fy = s(y - j);
    const a = v(i, j), b = v(i + 1, j), c = v(i, j + 1), d = v(i + 1, j + 1);
    return (a + (b - a) * fx) + ((c + (d - c) * fx) - (a + (b - a) * fx)) * fy;
  };
  return (x, y) => n(x, y) * 0.5 + n(x * 2.1, y * 2.1) * 0.3 + n(x * 4.3, y * 4.3) * 0.2;
}

// ---------- geometria low-poly com cor por vértice ----------
function pintar(g, cor) {
  g = g.index ? g.toNonIndexed() : g;
  const c = new THREE.Color(cor), n = g.attributes.position.count, a = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { a[i * 3] = c.r; a[i * 3 + 1] = c.g; a[i * 3 + 2] = c.b; }
  g.setAttribute('color', new THREE.BufferAttribute(a, 3));
  g.deleteAttribute('uv');
  return g;
}
function caixa(w, h, d, x, y, z, cor = '#ffffff', ry = 0) {
  const g = new THREE.BoxGeometry(w, h, d);
  if (ry) g.rotateY(ry);
  g.translate(x, y, z);
  return pintar(g, cor);
}
function bolha(raio, x, y, z, cor = '#ffffff', sy = 1, det = 0) {
  const g = new THREE.DodecahedronGeometry(raio, det);
  g.scale(1, sy, 1); g.translate(x, y, z);
  return pintar(g, cor);
}
function telhado(w, h, d, x, y, z, cor) {
  // prisma triangular (duas águas) com a cumeeira ao longo de x
  const s = new THREE.Shape();
  s.moveTo(-d / 2, 0); s.lineTo(d / 2, 0); s.lineTo(0, h); s.lineTo(-d / 2, 0);
  const g = new THREE.ExtrudeGeometry(s, { depth: w, bevelEnabled: false });
  g.translate(0, 0, -w / 2); g.rotateY(Math.PI / 2); g.translate(x, y, z);
  return pintar(g, cor);
}
// Oclusão falsa: escurece a base de cada peça (pé do tronco, parte de baixo da copa, rodapé da casa). Dá volume.
function oclusao(g, forca = 0.45) {
  if (!forca || g.userData.ao) return g;
  g.computeBoundingBox();
  const { min, max } = g.boundingBox, h = Math.max(1e-3, max.y - min.y);
  const p = g.attributes.position, c = g.attributes.color;
  for (let i = 0; i < p.count; i++) {
    const t = Math.min(1, Math.max(0, (p.getY(i) - min.y) / (h * 0.65)));
    const k = 1 - forca * (1 - t * t * (3 - 2 * t));
    c.setXYZ(i, c.getX(i) * k, c.getY(i) * k, c.getZ(i) * k);
  }
  c.needsUpdate = true; g.userData.ao = true;
  return g;
}
const juntar = (lista) => mergeGeometries(lista.map((g) => (g.index ? g.toNonIndexed() : g)));

// Copa em cubinhos (voxel): só a casca de um elipsoide, cada cubo com um tom levemente diferente.
// É o que dá variação de célula para célula no filtro (lido como nitidez e volume).
function voxel(r, cx, cy, cz, rx, ry, rz, c = 0.42, tons = [0.8, 1.0]) {
  const cubos = [];
  const nx = Math.ceil(rx / c), ny = Math.ceil(ry / c), nz = Math.ceil(rz / c);
  const dentro = (i, j, k) => ((i * c) / rx) ** 2 + ((j * c) / ry) ** 2 + ((k * c) / rz) ** 2 <= 1;
  for (let i = -nx; i <= nx; i++) for (let j = -ny; j <= ny; j++) for (let k = -nz; k <= nz; k++) {
    if (!dentro(i, j, k)) continue;
    if (dentro(i + 1, j, k) && dentro(i - 1, j, k) && dentro(i, j + 1, k) && dentro(i, j - 1, k) && dentro(i, j, k + 1) && dentro(i, j, k - 1)) continue;
    if (r() < 0.05) continue; // falhas na copa
    const t = tons[0] + (tons[1] - tons[0]) * r(), lado = c * (0.92 + 0.2 * r());
    const v = Math.round(255 * t), cor = `rgb(${v},${v},${v})`;
    cubos.push(caixa(lado, lado, lado, cx + i * c, cy + j * c, cz + k * c, cor));
  }
  return cubos;
}
function coluna(r, x, y0, z, larg, alt, c = 0.34) {
  // cacto em gomos: cubos empilhados com tons alternados (dá as costelas do mandacaru)
  const g = [];
  for (let y = 0; y < alt; y += c) { const v = Math.round(255 * ((Math.round(y / c) % 2 ? 0.86 : 1) - 0.08 * r())); g.push(caixa(larg, Math.min(c, alt - y), larg, x, y0 + y + Math.min(c, alt - y) / 2, z, `rgb(${v},${v},${v})`)); }
  return g;
}

// Espécies: cada uma tem partes; cada parte vira um InstancedMesh com cor por instância.
// Cor de vértice branca = recebe a cor da instância; colorida = cor fixa multiplicada pela instância.
function especie(tipo, r) {
  const B = '#ffffff';
  switch (tipo) {
    case 'arvoreBloco': return {
      partes: [
        { geo: juntar([caixa(0.35, 1.6, 0.35, 0, 0.8, 0, '#6b4a2e')]), cor: ['#ffffff', '#e8dccc'] },
        { geo: juntar([...voxel(r, 0, 2.6, 0, 1.5 + 0.3 * r(), 1.3 + 0.3 * r(), 1.5 + 0.3 * r(), 0.42, [0.88, 1.0]), ...(r() < 0.6 ? voxel(r, 0.7, 3.3, -0.3, 0.9, 0.8, 0.9, 0.42, [0.9, 1.0]) : [])]), copa: true },
      ], raio: 1.4,
    };
    case 'umbuzeiro': return {
      partes: [
        { geo: juntar([caixa(0.4, 1.4, 0.4, 0, 0.7, 0, '#6b4f36'), caixa(0.25, 1.0, 0.25, 0.5, 1.5, 0, '#6b4f36', 0.3)]), cor: ['#ffffff'] },
        { geo: juntar([...voxel(r, 0, 2.3, 0, 2.0 + 0.4 * r(), 0.75, 1.9 + 0.4 * r(), 0.42, [0.88, 1.0]), ...voxel(r, 0.6, 2.8, 0.3, 1.1, 0.5, 1.1, 0.42, [0.9, 1.0])]), copa: true },
      ], raio: 1.8,
    };
    case 'arbusto': return { partes: [{ geo: juntar(voxel(r, 0, 0.42, 0, 0.62 + 0.2 * r(), 0.42, 0.62 + 0.2 * r(), 0.3, [0.86, 1.0])), cores: true }], raio: 0.6 };
    case 'garrancho': {
      // caatinga na seca: feixe de galhos finos saindo do chão, sem folha, abrindo para cima
      const g = [], n = 7 + Math.floor(r() * 5);
      for (let k = 0; k < n; k++) { const a = r() * 6.283, inc = 0.2 + r() * 0.5, h = 0.8 + r() * 0.9, x = Math.cos(a) * Math.sin(inc) * h / 2, z = Math.sin(a) * Math.sin(inc) * h / 2, ga = new THREE.BoxGeometry(0.06, h, 0.06); ga.rotateZ(-Math.cos(a) * inc); ga.rotateX(Math.sin(a) * inc); ga.translate(x, Math.cos(inc) * h / 2, z); g.push(pintar(ga, r() < 0.5 ? '#ffffff' : '#dcdcdc'));
        if (r() < 0.7) { const h2 = 0.35 + r() * 0.4, gb = new THREE.BoxGeometry(0.04, h2, 0.04); gb.rotateZ(-Math.cos(a + 1) * (inc + 0.5)); gb.rotateX(Math.sin(a + 1) * (inc + 0.5)); gb.translate(x * 1.5 + Math.cos(a + 1) * h2 * 0.2, Math.cos(inc) * h * 0.8, z * 1.5 + Math.sin(a + 1) * h2 * 0.2); g.push(pintar(gb, '#ffffff')); } }
      return { partes: [{ geo: juntar(g), cores: true }], raio: 0.5 };
    }
    case 'tufo': return { partes: [{ geo: juntar([caixa(0.12, 0.45, 0.12, 0, 0.22, 0, B, 0.3), caixa(0.12, 0.35, 0.12, 0.15, 0.17, 0.08, B, 0.9), caixa(0.12, 0.4, 0.12, -0.12, 0.2, 0.1, B)]), cores: true }], raio: 0.2 };
    case 'pedra': return { partes: [{ geo: bolha(0.5, 0, 0.18, 0, B, 0.6), cores: true }], raio: 0.5 };
    // centeio alto de Waterloo: touceira de hastes que passa da cintura de um homem
    case 'centeio': return { partes: [{ geo: juntar([caixa(0.05, 1.1, 0.05, 0, 0.55, 0, B, 0.1), caixa(0.05, 1.0, 0.05, 0.14, 0.5, 0.06, B, 0.18), caixa(0.05, 1.05, 0.05, -0.12, 0.52, 0.1, B, -0.12), caixa(0.05, 0.95, 0.05, 0.03, 0.48, -0.14, B, 0.08), caixa(0.09, 0.2, 0.09, 0, 1.12, 0, B, 0.1)]), cores: true }], raio: 0.22 };
    // ichu: capim duro da puna, em touceira redonda
    case 'ichu': return { partes: [{ geo: juntar(Array.from({ length: 7 }, (_, i) => { const a = (i / 7) * 6.283; return caixa(0.07, 0.6, 0.07, Math.cos(a) * 0.13, 0.3, Math.sin(a) * 0.13, B, Math.sin(a) * 0.35, 0, -Math.cos(a) * 0.35); })), cores: true }], raio: 0.25 };
    case 'mandacaru': {
      // candelabro: tronco curto e grosso, braços que saem em volta e sobem retos
      const g = [...coluna(r, 0, 0, 0, 0.5, 0.8 + 0.5 * r())], n = 4 + Math.floor(r() * 4);
      for (let k = 0; k < n; k++) {
        const a = (k / n) * 6.283 + r() * 0.6, d = 0.4 + r() * 0.45, y = 0.6 + r() * 0.5, x = Math.cos(a) * d, z = Math.sin(a) * d;
        g.push(caixa(d + 0.1, 0.26, 0.26, x / 2, y, z / 2, '#e6e6e6', -a), ...coluna(r, x, y - 0.12, z, 0.3, 1.3 + r() * 1.9));
      }
      return { partes: [{ geo: juntar(g), cores: true }], raio: 1.1 };
    }
    case 'xiquexique': return { partes: [{ geo: juntar([caixa(0.22, 0.9, 0.22, 0, 0.45, 0, B, 0.4), caixa(0.2, 0.7, 0.2, 0.25, 0.35, 0.1, B), caixa(0.2, 0.6, 0.2, -0.2, 0.3, -0.15, B, 0.8), caixa(0.5, 0.18, 0.18, 0.05, 0.12, 0.2, B)]), cores: true }], raio: 0.4 };
    default: throw new Error('espécie desconhecida: ' + tipo);
  }
}

// Boneco de ~0,55 de altura, em partes (pernas, corpo, cabeça, chapéu, arma) para colorir cada uma.
function partesBoneco(chapeu) {
  const B = '#ffffff';
  return {
    pernas: juntar([caixa(0.09, 0.24, 0.1, -0.06, 0.12, 0, B), caixa(0.09, 0.24, 0.1, 0.06, 0.12, 0, B)]),
    pernaE: caixa(0.09, 0.24, 0.1, -0.06, 0.12, 0, B), pernaD: caixa(0.09, 0.24, 0.1, 0.06, 0.12, 0, B),
    bracoE: juntar([caixa(0.07, 0.2, 0.08, -0.17, 0.34, 0, B), caixa(0.075, 0.05, 0.085, -0.17, 0.235, 0, '#e8d0b0')]),
    tronco: juntar([caixa(0.26, 0.22, 0.15, 0, 0.35, 0, B), caixa(0.07, 0.2, 0.08, 0.17, 0.34, 0, B), caixa(0.27, 0.04, 0.16, 0, 0.25, 0, '#3a2a1c'), caixa(0.06, 0.06, 0.02, -0.06, 0.38, 0.08, '#d9c27a')]),
    corpo: juntar([caixa(0.26, 0.22, 0.15, 0, 0.35, 0, B), caixa(0.07, 0.2, 0.08, -0.17, 0.34, 0, B), caixa(0.07, 0.2, 0.08, 0.17, 0.34, 0, B)]),
    cabeca: caixa(0.15, 0.14, 0.14, 0, 0.53, 0, B),
    chapeu: chapeu === 'aba'
      ? juntar([caixa(0.34, 0.03, 0.34, 0, 0.61, 0, B), caixa(0.17, 0.08, 0.17, 0, 0.66, 0, B)])
      : juntar([caixa(0.16, 0.09, 0.16, 0, 0.64, 0, B), caixa(0.17, 0.02, 0.08, 0, 0.6, 0.09, B)]),
    arma: (() => { const g = new THREE.BoxGeometry(0.035, 0.46, 0.035); g.rotateX(0.75); g.translate(0.15, 0.5, -0.1); return pintar(g, B); })(),
  };
}

// ---------- utilidades de curva ----------
function curvaXZ(pontos, fechada = false) {
  return new THREE.CatmullRomCurve3(pontos.map(([x, z]) => new THREE.Vector3(x, 0, z)), fechada, 'centripetal');
}
function amostras(curva, passo) {
  const L = curva.getLength(), n = Math.max(2, Math.ceil(L / passo));
  return curva.getSpacedPoints(n);
}
function cruzamento(a1, a2, b1, b2) {
  const d = (a2.x - a1.x) * (b2.z - b1.z) - (a2.z - a1.z) * (b2.x - b1.x);
  if (Math.abs(d) < 1e-9) return null;
  const t = ((b1.x - a1.x) * (b2.z - b1.z) - (b1.z - a1.z) * (b2.x - b1.x)) / d;
  const u = ((b1.x - a1.x) * (a2.z - a1.z) - (b1.z - a1.z) * (a2.x - a1.x)) / d;
  return t >= 0 && t <= 1 && u >= 0 && u <= 1 ? new THREE.Vector3(a1.x + t * (a2.x - a1.x), 0, a1.z + t * (a2.z - a1.z)) : null;
}

// Campo de distância em grade (carimbo dos pontos de amostra)
class Distancia {
  constructor(S, res = 0.5, max = 16) {
    this.S = S; this.res = res; this.n = Math.ceil(S / res); this.max = max;
    this.d = new Float32Array(this.n * this.n).fill(max);
  }
  carimbar(p, raio = this.max) {
    const { n, res, S, d } = this, r = Math.ceil(raio / res);
    const ci = Math.floor((p.x + S / 2) / res), cj = Math.floor((p.z + S / 2) / res);
    for (let j = Math.max(0, cj - r); j <= Math.min(n - 1, cj + r); j++)
      for (let i = Math.max(0, ci - r); i <= Math.min(n - 1, ci + r); i++) {
        const x = -S / 2 + (i + 0.5) * res - p.x, z = -S / 2 + (j + 0.5) * res - p.z;
        const v = Math.hypot(x, z), k = j * n + i;
        if (v < d[k]) d[k] = v;
      }
  }
  em(x, z) {
    const { n, res, S } = this;
    const i = Math.floor((x + S / 2) / res), j = Math.floor((z + S / 2) / res);
    if (i < 0 || j < 0 || i >= n || j >= n) return this.max;
    return this.d[j * n + i];
  }
}

// ---------- o mundo ----------
const lerpN = (a, b, x) => a + (b - a) * x;
export async function construirMundo(cena, renderer) {
  const tema = { ...TEMAS[cena.tema || 'campo'], ...(cena.temaExtra || {}) };
  // sombra com cor: onde o sol é bloqueado, sobra uma fração dele tingida (a sombra troca de matiz em vez de só escurecer)
  if (tema.corSombra && !THREE.ShaderChunk.lights_fragment_begin.includes('corSombraTema')) {
    const cs = new THREE.Color(tema.corSombra), v3 = `vec3(${cs.r.toFixed(4)}, ${cs.g.toFixed(4)}, ${cs.b.toFixed(4)})`;
    THREE.ShaderChunk.lights_fragment_begin = THREE.ShaderChunk.lights_fragment_begin.replace(/directLight\.color \*= \( directLight\.visible && receiveShadow \) \? (getShadow\( directionalShadowMap[^;]*?\)) : 1\.0;/, (t, g) => `\n#ifdef SEM_COR_SOMBRA\ndirectLight.color *= ( directLight.visible && receiveShadow ) ? ${g} : 1.0;\n#else\n/* corSombraTema */ directLight.color *= ( directLight.visible && receiveShadow ) ? mix(${v3}, vec3(1.0), ${g}) : vec3(1.0);\n#endif\n`);
  }
  const M = cena.mundo || {};
  const S = M.tamanho || 240;
  const r = rngDe(cena.semente ?? 1);
  const ruido = ruidoDe(rngDe((cena.semente ?? 1) * 7919 + 13));
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(tema.nevoa);
  scene.fog = new THREE.Fog(tema.nevoa, tema.nevoaPerto, tema.nevoaLonge);
  const atualizadores = [];

  // --- rio e trilhas ---
  const larguraRio = M.larguraRio ?? 7, margem = M.margem ?? 2.2;
  const rio = M.rio ? curvaXZ(M.rio) : null;
  const rioPts = rio ? amostras(rio, 0.5) : [];
  const dRio = new Distancia(S, 0.5, 20);
  rioPts.forEach((p) => dRio.carimbar(p, larguraRio / 2 + margem + 8));

  const trilhas = (M.trilhas || []).map((t) => {
    const curva = curvaXZ(t.pontos, !!t.fechada);
    return { ...t, curva, pts: amostras(curva, 0.5), L: curva.getLength(), largura: t.largura ?? 3, livre: t.livre ?? (t.largura ?? 3) / 2 + 1.5 };
  });
  const dTrilha = new Distancia(S, 0.5, 20);
  const livreTrilha = new Distancia(S, 0.5, 1); // 0 = área reservada (formação do exército passa)
  trilhas.forEach((t) => t.pts.forEach((p) => { dTrilha.carimbar(p, t.largura / 2 + 2); livreTrilha.carimbar(p, t.livre); }));
  // livreTrilha.d < 1 → dentro de "livre" de alguma trilha
  trilhas.forEach((t) => t.pts.forEach((p) => {
    const { n, res } = livreTrilha, rr = Math.ceil(t.livre / res);
    const ci = Math.floor((p.x + S / 2) / res), cj = Math.floor((p.z + S / 2) / res);
    for (let j = Math.max(0, cj - rr); j <= Math.min(n - 1, cj + rr); j++)
      for (let i = Math.max(0, ci - rr); i <= Math.min(n - 1, ci + rr); i++) {
        const x = -S / 2 + (i + 0.5) * res - p.x, z = -S / 2 + (j + 0.5) * res - p.z;
        if (Math.hypot(x, z) <= t.livre) livreTrilha.d[j * n + i] = 0;
      }
  }));

  // --- relevo ---
  const morros = M.morros || [];
  const suave01 = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
  // {irregular: true}: a borda do terraço ondula, em vez do disco perfeito
  const distTerraco = (tc, x, z) => { const dx = x - tc.pos[0], dz = z - tc.pos[1], d = Math.hypot(dx, dz) / tc.raio; if (!tc.irregular) return d; const a = Math.atan2(dz, dx); return d * (1 + 0.16 * Math.sin(a * 3 + tc.pos[0]) + 0.11 * Math.sin(a * 7 + tc.pos[1]) + 0.06 * Math.sin(a * 13)); };
  // mundo.gradeRelevo (true ou o passo em metros): a soma dos morros vem de uma grade, para serra de centenas de morros nascer em 1 s e não em 12. Só para cena nova: o chão muda alguns centímetros
  let gradeM = null, morrosFora = morros;
  const lerGrade = (x, z) => { const { G, n, p } = gradeM, u = Math.max(0, Math.min(n - 1.001, (x + S / 2) / p + 1)), v = Math.max(0, Math.min(n - 1.001, (z + S / 2) / p + 1)), i = Math.floor(u), j = Math.floor(v), a = u - i, b = v - j, q = j * n + i; return (G[q] * (1 - a) + G[q + 1] * a) * (1 - b) + (G[q + n] * (1 - a) + G[q + n + 1] * a) * b; };
  const altura = (x, z) => {
    let h = (ruido(x * 0.025 + 50, z * 0.025 + 50) - 0.5) * 2 * tema.relevo;
    if (gradeM) h += lerGrade(x, z);
    for (const m of morrosFora) {
      if (m.perfil === 'cone') {     // cerro isolado: cone de encosta reta, topo arredondado e sulcos descendo do cume
        const dx = x - m.pos[0], dz = z - m.pos[1], d = Math.hypot(dx, dz) / m.raio; if (d >= 1) continue;
        const a = Math.atan2(dz, dx), sulco = 1 + suave01(d / 0.35) * (0.022 * Math.sin(a * 11 + d * 4) + 0.014 * Math.sin(a * 29 - d * 7)), pe = suave01((1 - d) / 0.2), q = Math.sqrt(d * d + 0.016);
        h += (m.altura * Math.pow(Math.max(0, 1 - q), m.expoente ?? 1.05) * pe * sulco) / (1 - Math.sqrt(0.016)); continue;
      }
      const d2 = ((x - m.pos[0]) ** 2 + (z - m.pos[1]) ** 2) / (m.raio * m.raio);
      h += m.altura * Math.exp(-d2 * 2.2);
    }
    // vale fundo: paredões dos dois lados do caminho, estrada estreita no fundo. {pontos, largura, altura, rampa, plato}
    for (const vl of M.vales || []) {
      let d = 1e9; const P = vl.pontos;
      for (let i = 0; i < P.length - 1; i++) { const [ax, az] = P[i], [bx, bz] = P[i + 1], dx = bx - ax, dz = bz - az, u = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz))); d = Math.min(d, Math.hypot(x - ax - dx * u, z - az - dz * u)); }
      const w = (vl.largura ?? 8) / 2, ra = vl.rampa ?? 5, pl = vl.plato ?? 40, rug = 1 + 0.08 * Math.sin(x * 0.045 + z * 0.03) + 0.05 * Math.sin(x * 0.11 - z * 0.07);
      h += (vl.altura ?? 34) * rug * suave01((d - w) / ra) * (1 - suave01((d - w - ra - pl) / (pl * 2)));
    }
    // terraços (andenes): dentro do raio a encosta vira degraus de altura `passo`
    for (const tc of M.terracos || []) {
      const dT = distTerraco(tc, x, z); if (dT >= 1) continue;
      const pa = tc.passo ?? 1.1, deg = Math.round(h / pa) * pa + Math.max(-0.5, Math.min(0.5, (h / pa - Math.round(h / pa)) * 6)) * pa * 0.5;
      h += (deg - h) * suave01((1 - dT) / 0.25);
    }
    // ladeira: a faixa em volta da rua assenta numa rampa, sem inclinação de lado. {pontos: [[x, z, y], ...], banda, suave}
    for (const la of M.ladeiras || []) {
      let d = 1e9, yl = 0; const P = la.pontos;
      for (let i = 0; i < P.length - 1; i++) { const [ax, az, ay] = P[i], [bx, bz, by] = P[i + 1], dx = bx - ax, dz = bz - az, u = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz))), q = Math.hypot(x - ax - dx * u, z - az - dz * u); if (q < d) { d = q; yl = ay + (by - ay) * u; } }
      const k = 1 - suave01((d - (la.banda ?? 22)) / (la.suave ?? 16)); if (k > 0) h += (yl - h) * k;
    }
    if (rio) {
      const d = dRio.em(x, z), w = larguraRio / 2;
      const fundo = -1.1, k = d < w ? 1 : d < w + margem ? 1 - (d - w) / margem : 0;
      h = h * (1 - k) + fundo * k;
    }
    return h;
  };
  if (M.gradeRelevo) {
    const p = M.gradeRelevo === true ? 1 : M.gradeRelevo, n = Math.ceil(S / p) + 3, G = new Float32Array(n * n);
    for (const m of morros) { if (m.perfil) continue; const R = m.raio * 2.2, i0 = Math.max(0, Math.floor((m.pos[0] - R + S / 2) / p + 1)), i1 = Math.min(n - 1, Math.ceil((m.pos[0] + R + S / 2) / p + 1)), j0 = Math.max(0, Math.floor((m.pos[1] - R + S / 2) / p + 1)), j1 = Math.min(n - 1, Math.ceil((m.pos[1] + R + S / 2) / p + 1)), k = 2.2 / (m.raio * m.raio);
      for (let j = j0; j <= j1; j++) { const dz = (j - 1) * p - S / 2 - m.pos[1]; for (let i = i0; i <= i1; i++) { const dx = (i - 1) * p - S / 2 - m.pos[0]; G[j * n + i] += m.altura * Math.exp(-(dx * dx + dz * dz) * k); } } }
    gradeM = { G, n, p }; morrosFora = morros.filter((m) => m.perfil);
  }
  const nivelAgua = -0.45;

  // --- inscrições no chão (desenhadas na textura do terreno) e áreas reservadas ---
  const reservas = []; // {x,z,rx,rz} retângulos sem vegetação
  // o campo de batalha fica limpo (e cabe a massa de soldados)
  if (cena.batalha) reservas.push({ x: cena.batalha.centro[0], z: cena.batalha.centro[1], rx: cena.batalha.limpo?.[0] ?? 36, rz: cena.batalha.limpo?.[1] ?? 28 });
  for (const cl of M.clareiras || []) reservas.push({ x: cl.pos[0], z: cl.pos[1], rx: cl.rx ?? cl.raio, rz: cl.rz ?? cl.raio });
  // a rua não tem capim nem pedra solta: a faixa da ladeira fica limpa
  for (const la of M.ladeiras || []) for (let i = 0; i < la.pontos.length - 1; i++) { const [ax, az] = la.pontos[i], [bx, bz] = la.pontos[i + 1], w = la.banda ?? 22, n = Math.ceil(Math.hypot(bx - ax, bz - az) / w); for (let k = 0; k <= n; k++) reservas.push({ x: ax + (bx - ax) * k / n, z: az + (bz - az) * k / n, rx: w, rz: w }); }
  const inscricoes = cena.inscricoes || [];
  for (const ins of inscricoes) {
    if (ins.tipo === 'chao' || ins.tipo === 'relevo') reservas.push({ x: ins.pos[0], z: ins.pos[1], rx: ins.largura * 0.62, rz: ins.forma ? ins.largura * (ins.proporcao ?? 0.64) * 0.62 : ins.largura * 0.42 });
    if (ins.tipo === 'placa') reservas.push({ x: ins.pos[0], z: ins.pos[1], rx: (ins.largura || 10) * 0.7, rz: (ins.largura || 10) * 0.5 });
  }
  const arraial = M.arraial;
  // obstáculos {x, z, hx, hz, ry, dz}: retângulos girados de casa, barraca e igreja; ocupado(x, z) diz se um boneco cairia dentro de um
  const obst = [];
  for (const b of cena.barracas || []) { const c = b.colunas ?? 6, e = b.escala ?? 1.2; for (let i = 0; i < (b.n ?? 1); i++) obst.push({ x: b.pos[0] + (i % c) * (b.espaco ?? 3), z: b.pos[1] + Math.floor(i / c) * (b.espaco ?? 3) * 1.2, hx: 1.05 * e, hz: 1.65 * e, ry: THREE.MathUtils.degToRad(b.rot ?? 0) }); }
  for (const ig of cena.igrejas || []) { const e = ig.escala ?? 1.5; obst.push({ x: ig.pos[0], z: ig.pos[1], hx: 3.7 * e, hz: 5.6 * e, dz: -0.6 * e, ry: THREE.MathUtils.degToRad(ig.rot ?? 0) }); }
  for (const ca of cena.casas || []) { const e = ca.escala ?? 2.2; obst.push({ x: ca.pos[0], z: ca.pos[1], hx: 1.05 * e, hz: 0.95 * e, ry: THREE.MathUtils.degToRad(ca.rot ?? 0) }); }
  const bloco = (x, z, hx, hz, rot = 0) => { const ry = THREE.MathUtils.degToRad(rot), c = Math.abs(Math.cos(ry)), s = Math.abs(Math.sin(ry)); obst.push({ x, z, hx, hz, ry }); reservas.push({ x, z, rx: c * hx + s * hz, rz: s * hx + c * hz }); };
  for (const k of cena.kallankas || []) bloco(k.pos[0], k.pos[1], (k.comp ?? 26) / 2 + 0.6, (k.larg ?? 6) / 2 + 0.6, k.rot);
  for (const u of cena.ushnus || []) bloco(u.pos[0], u.pos[1], (u.lado ?? 9) / 2 + 0.3, (u.lado ?? 9) / 2 + 0.3, u.rot);
  for (const q of cena.quadrados || []) { const h = ((q.porLado ?? 14) - 1) * (q.espaco ?? 0.62) / 2 + (q.fileiras ?? 3) * (q.espaco ?? 0.62); bloco(q.centro[0], q.centro[1], h, h, q.rot); }
  const ocupado = (x, z, f = 0) => {
    for (const o of obst) {
      const ddx = x - o.x, ddz = z - o.z; if (Math.abs(ddx) > o.hx + o.hz + f + 1 || Math.abs(ddz) > o.hx + o.hz + f + 1) continue;
      const c = Math.cos(o.ry), sn = Math.sin(o.ry), lx = ddx * c - ddz * sn, lz = ddx * sn + ddz * c - (o.dz ?? 0);
      if (Math.abs(lx) < o.hx + f && Math.abs(lz) < o.hz + f) return true;
    }
    return false;
  };
  const livre = (x, z, raio = 0.5) => {
    if (Math.abs(x) > S / 2 - 2 || Math.abs(z) > S / 2 - 2) return false;
    if (rio && dRio.em(x, z) < larguraRio / 2 + margem + raio) return false;
    if (dTrilha.em(x, z) < 2.2 + raio) return false;
    if (livreTrilha.em(x, z) < 0.5) return false;
    for (const q of reservas) if (Math.abs(x - q.x) < q.rx + raio && Math.abs(z - q.z) < q.rz + raio) return false;
    return true;
  };

  // --- textura do chão ---
  const N = tema.chaoTextura ?? 4096, px = N / S;
  const cv = document.createElement('canvas'); cv.width = cv.height = N;
  const g = cv.getContext('2d');
  const W2C = (x, z) => [(x + S / 2) * px, (z + S / 2) * px];
  g.fillStyle = tema.chao; g.fillRect(0, 0, N, N);
  const camadasDeAltura = () => {
    // neve e rocha pela altura do terreno: a cordilheira ganha pico branco sem textura própria
    for (const ca of tema.alturas || []) {
      const p = ca.passo ?? 1.5; g.fillStyle = ca.cor;
      for (let zz = -S / 2; zz < S / 2; zz += p) for (let xx = -S / 2; xx < S / 2; xx += p) {
        const a = suave01((altura(xx, zz) + Math.sin(xx * 0.31 + zz * 0.17) * (ca.borda ?? 3) - ca.de) / Math.max(0.01, (ca.ate ?? ca.de + 4) - ca.de)); if (a <= 0.01) continue;
        const [cx, cz] = W2C(xx, zz); g.globalAlpha = a; g.fillRect(cx, cz, p * px + 1, p * px + 1);
      }
      g.globalAlpha = 1;
    }
  };
  for (let i = 0; i < 9000; i++) {
    const [cx, cz] = W2C(entre(r, -S / 2, S / 2), entre(r, -S / 2, S / 2));
    const ra0 = entre(r, 0.6, 5), al = entre(r, 0.12, 0.35) * (tema.graoChao ? Math.min(1, Math.max(0, (ra0 - 1.2) / 2)) : 1), cor = escolhe(r, tema.manchas), ra = ra0 * px, rb = entre(r, 0.5, 3.5) * px, an = r() * Math.PI;
    if (tema.graoChao) {
      // sem borda dura: as manchas não viram moedas no chão
      const c3 = new THREE.Color(cor).convertLinearToSRGB(), rgb = `${Math.round(c3.r * 255)},${Math.round(c3.g * 255)},${Math.round(c3.b * 255)}`;
      const ge = g.createRadialGradient(0, 0, 0, 0, 0, 1); ge.addColorStop(0, `rgba(${rgb},${al})`); ge.addColorStop(0.6, `rgba(${rgb},${al})`); ge.addColorStop(1, `rgba(${rgb},0)`);
      g.save(); g.translate(cx, cz); g.rotate(an); g.scale(ra, rb); g.globalAlpha = 1; g.fillStyle = ge; g.fillRect(-1, -1, 2, 2); g.restore();
    } else {
      g.globalAlpha = al; g.fillStyle = cor;
      g.beginPath(); g.ellipse(cx, cz, ra, rb, an, 0, Math.PI * 2); g.fill();
    }
  }
  for (let i = 0; i < 260000; i++) {
    const [cx, cz] = W2C(entre(r, -S / 2, S / 2), entre(r, -S / 2, S / 2));
    g.globalAlpha = entre(r, 0.03, 0.09) * (tema.texturaChao ?? 1); g.fillStyle = r() < 0.5 ? escolhe(r, tema.manchas) : (r() < 0.5 ? '#000000' : '#fff6e0');
    const w = entre(r, 0.18, 0.55) * px * (tema.graoChao ?? 1); if (tema.graoChao) { g.beginPath(); g.ellipse(cx, cz, w * 0.5, w * 0.5 * entre(r, 0.6, 1.4), r() * 3.14, 0, 6.283); g.fill(); } else g.fillRect(cx, cz, w, w * entre(r, 0.6, 1.4));
  }
  for (let i = 0; i < 60000; i++) {
    const [cx, cz] = W2C(entre(r, -S / 2, S / 2), entre(r, -S / 2, S / 2));
    g.globalAlpha = 0.06; g.fillStyle = r() < 0.5 ? '#000000' : '#ffffff';
    g.fillRect(cx, cz, entre(r, 1, 4), entre(r, 1, 4));
  }
  // campos: manchas grandes de capim dourado e de terra queimada, a estrutura de valor que se lê de longe
  if (tema.campos) for (let i = 0; i < tema.campos.n; i++) {
    const [cx, cz] = W2C(entre(r, -S / 2, S / 2), entre(r, -S / 2, S / 2)), R = entre(r, ...tema.campos.raio) * px, cor = new THREE.Color(escolhe(r, tema.campos.cores)), a = entre(r, ...tema.campos.alfa);
    cor.convertLinearToSRGB(); const srgb = `${Math.round(cor.r * 255)},${Math.round(cor.g * 255)},${Math.round(cor.b * 255)}`;
    const ge = g.createRadialGradient(0, 0, 0, 0, 0, R); ge.addColorStop(0, `rgba(${srgb},${a})`); ge.addColorStop(0.55, `rgba(${srgb},${a * 0.72})`); ge.addColorStop(1, `rgba(${srgb},0)`);
    g.save(); g.translate(cx, cz); g.rotate(r() * Math.PI); g.scale(1, entre(r, 0.45, 0.95)); g.globalAlpha = 1; g.fillStyle = ge; g.fillRect(-R, -R, 2 * R, 2 * R); g.restore();
  }
  // terra rachada: traços curtos que se ramificam
  if (tema.rachaduras) {
    g.strokeStyle = tema.rachaduras.cor; g.lineCap = 'round';
    for (let i = 0; i < tema.rachaduras.n; i++) {
      let [x, z] = W2C(entre(r, -S / 2, S / 2), entre(r, -S / 2, S / 2)), ang = r() * 6.283;
      g.globalAlpha = tema.rachaduras.alfa * entre(r, 0.4, 1); g.lineWidth = entre(r, 0.8, 2.4); g.beginPath(); g.moveTo(x, z);
      const passos = 2 + Math.floor(r() * 5);
      for (let k = 0; k < passos; k++) { ang += entre(r, -0.9, 0.9); const d = entre(r, 0.25, 0.9) * px; x += Math.cos(ang) * d; z += Math.sin(ang) * d; g.lineTo(x, z); }
      g.stroke();
    }
  }
  g.globalAlpha = 1;
  const tracar = (pts, largura, cor, alfa = 1) => {
    g.globalAlpha = alfa; g.strokeStyle = cor; g.lineWidth = largura * px; g.lineCap = 'round'; g.lineJoin = 'round';
    g.beginPath(); pts.forEach((p, i) => { const [a, b] = W2C(p.x, p.z); i ? g.lineTo(a, b) : g.moveTo(a, b); }); g.stroke(); g.globalAlpha = 1;
  };
  if (rio) { tracar(rioPts, larguraRio + margem * 2 + 1.5, tema.margem, 0.5); tracar(rioPts, larguraRio + margem * 2, tema.margem); tracar(rioPts, larguraRio + 0.6, tema.leito); }
  for (const t of trilhas) { tracar(t.pts, t.largura + 1.6, tema.trilha, 0.35); tracar(t.pts, t.largura, tema.trilha, 0.9); }
  // o chão debaixo da ladeira é de pedra: o verde não aparece entre um degrau e outro
  for (const la of M.ladeiras || []) tracar(la.pontos.map(([x, z]) => ({ x, z })), la.largura ?? 12, la.cor || '#5e5448');
  // pedrinhas na trilha
  for (const t of trilhas) for (let i = 0; i < t.pts.length; i += 2) {
    const p = t.pts[i]; const [a, b] = W2C(p.x + entre(r, -1, 1) * t.largura / 2, p.z + entre(r, -1, 1) * t.largura / 2);
    g.globalAlpha = 0.35; g.fillStyle = r() < 0.5 ? '#ffffff' : '#6b5a44'; g.fillRect(a, b, 5, 5);
  }
  g.globalAlpha = 1;
  // relevo que surge não vai pintado no chão: as letras nascem junto com ele (senão o número aparece antes de ser dito)
  if (tema.alturas) camadasDeAltura();
  // cerro pintado pelo terreno: tons em faixas descendo do cume, sem sorteio (não mexe no resto da cena)
  for (const m of morros) if (m.cor) {
    const R = m.raio, p = 0.8, tons = m.tons || [m.cor];
    for (let zz = m.pos[1] - R; zz < m.pos[1] + R; zz += p) for (let xx = m.pos[0] - R; xx < m.pos[0] + R; xx += p) {
      const dx = xx - m.pos[0], dz = zz - m.pos[1], d = Math.hypot(dx, dz) / R; if (d >= 1) continue;
      const a = Math.atan2(dz, dx), n = Math.sin(a * 17 + Math.sin(a * 5) * 2 + d * 2) * 0.45 + Math.sin(a * 43 - d * 3) * 0.3 + Math.sin(a * 101 + d * 6) * 0.25, i = Math.floor((n * 0.5 + 0.5) * tons.length * 0.999);
      const [cx, cz] = W2C(xx, zz); g.globalAlpha = 1 - suave01((d - 0.72) / 0.28); g.fillStyle = tons[Math.max(0, Math.min(tons.length - 1, i))]; g.fillRect(cx, cz, p * px + 1, p * px + 1);
    }
    g.globalAlpha = 1;
  }
  // terraços vistos de longe: cada degrau com muro de pedra e o patamar verde, pintados na textura
  for (const tc of M.terracos || []) {
    const pa = tc.passo ?? 1.1, p = 0.3;
    const alc = tc.raio * (tc.irregular ? 1.5 : 1);    // a borda ondulada passa do raio
    for (let zz = tc.pos[1] - alc; zz < tc.pos[1] + alc; zz += p) for (let xx = tc.pos[0] - alc; xx < tc.pos[0] + alc; xx += p) {
      const dT = distTerraco(tc, xx, zz); if (tc.irregular ? dT > 0.92 : Math.hypot(xx - tc.pos[0], zz - tc.pos[1]) > tc.raio * 0.92) continue;
      const a = altura(xx, zz), b = Math.max(altura(xx + p, zz), altura(xx, zz + p), altura(xx - p, zz), altura(xx, zz - p));
      g.fillStyle = b - a > pa * 0.24 ? (tc.muro || '#6e6456') : (tc.verde || '#6f8240'); if (tc.irregular) g.globalAlpha = Math.min(1, (0.92 - dT) / 0.14) * (tc.alfa ?? 0.85); const [cx, cz] = W2C(xx, zz); g.fillRect(cx, cz, p * px + 1, p * px + 1);
    }
    g.globalAlpha = 1;
  }
  // cor por inclinação: rocha nua onde é íngreme, capim onde é plano. tema.inclinacao [{de, ate, cor, alfa, passo}], em metro por metro
  // as duas passagens leem o terreno uma vez só, numa grade
  const gradesH = new Map(), gradeH = (p0) => { const n = Math.max(2, Math.round(S / p0)), p = S / n; if (gradesH.has(n)) return gradesH.get(n); const H = new Float32Array(n * n); let topo = -1e9; for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) { const h = altura(-S / 2 + (i + 0.5) * p, -S / 2 + (j + 0.5) * p); H[j * n + i] = h; if (h > topo) topo = h; } const o = { n, H, topo, p }; gradesH.set(n, o); return o; };
  for (const ic of tema.inclinacao || []) {
    const { n, H, p } = gradeH(ic.passo ?? 2), cvI = document.createElement('canvas'); cvI.width = cvI.height = n; const gi = cvI.getContext('2d'), im = gi.createImageData(n, n), c0 = new THREE.Color(ic.cor).convertLinearToSRGB();
    for (let j = 1; j < n - 1; j++) for (let i = 1; i < n - 1; i++) {
      const q = j * n + i, a = suave01((Math.hypot(H[q + 1] - H[q - 1], H[q + n] - H[q - n]) / (2 * p) - ic.de) / Math.max(0.01, (ic.ate ?? ic.de + 0.15) - ic.de)), w = q * 4;
      im.data[w] = 255 * c0.r; im.data[w + 1] = 255 * c0.g; im.data[w + 2] = 255 * c0.b; im.data[w + 3] = 255 * a * (ic.alfa ?? 1);
    }
    gi.putImageData(im, 0, 0); g.imageSmoothingEnabled = true; g.drawImage(cvI, 0, 0, N, N);
  }
  // sombra de relevo: marcha de raio pelo terreno na direção do sol, assada na textura do chão. A serra faz sombra no vale sem tocar no mapa de sombra.
  // tema.sombraRelevo: true ou {passo, forca, macio, cor}. O sol é o da cena: se ele andar, esta sombra não anda
  if (tema.sombraRelevo) {
    const o = tema.sombraRelevo === true ? {} : tema.sombraRelevo, { n, H, topo, p } = gradeH(o.passo ?? 2), su = new THREE.Vector3(...(cena.sol || [-0.6, 0.5, 0.5])).normalize(), L = Math.hypot(su.x, su.z) || 1, tg = su.y / L, dx = su.x / L, dz = su.z / L, macio = o.macio ?? 0.05, forca = o.forca ?? 0.55;
    const cvS = document.createElement('canvas'); cvS.width = cvS.height = n; const gs = cvS.getContext('2d'), im = gs.createImageData(n, n), c0 = new THREE.Color(o.cor || '#4a3f70').convertLinearToSRGB();
    const lum = (i, j) => { const h0 = H[j * n + i]; let k = 1; for (let d = p; ; d += p * (1 + d / 90)) { const y = h0 + 0.4 + d * tg; if (y > topo) break; const fu = i + (dx * d) / p, fv = j + (dz * d) / p, u = Math.floor(fu), v = Math.floor(fv); if (u < 0 || v < 0 || u >= n - 1 || v >= n - 1) break; const a = fu - u, b = fv - v, q = v * n + u, hh = (H[q] * (1 - a) + H[q + 1] * a) * (1 - b) + (H[q + n] * (1 - a) + H[q + n + 1] * a) * b; k = Math.min(k, (y - hh) / (d * macio)); if (k <= 0) return 0; } return Math.min(1, k); };
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) { const s = (1 - lum(i, j)) * forca, q = (j * n + i) * 4; im.data[q] = 255 * (1 - s + s * c0.r); im.data[q + 1] = 255 * (1 - s + s * c0.g); im.data[q + 2] = 255 * (1 - s + s * c0.b); im.data[q + 3] = 255; }
    gs.putImageData(im, 0, 0); g.save(); g.globalCompositeOperation = 'multiply'; g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high'; g.drawImage(cvS, 0, 0, N, N); g.restore();
  }
  for (const ins of inscricoes.filter((i) => i.tipo === 'chao' || (i.tipo === 'relevo' && !i.surge && !i.afunda))) desenharInscricao(g, ins, W2C, px, tema);
  // chão queimado: pintado na textura do chão (uma placa por cima fazia a oclusão e a sombra desenharem a borda reta dela)
  for (const qd of cena.queimados || []) { const [cq, zq] = W2C(qd.pos[0], qd.pos[1]), rq = qd.raio * px, gq = g.createRadialGradient(cq, zq, rq * 0.08, cq, zq, rq); gq.addColorStop(0, 'rgba(24,16,10,0.8)'); gq.addColorStop(0.6, 'rgba(38,26,16,0.5)'); gq.addColorStop(1, 'rgba(60,44,28,0)'); g.fillStyle = gq; g.fillRect(cq - rq, zq - rq, rq * 2, rq * 2); }
  const texChao = new THREE.CanvasTexture(cv);
  texChao.colorSpace = THREE.SRGBColorSpace;
  texChao.anisotropy = renderer.capabilities.getMaxAnisotropy();

  // --- terreno ---
  const segs = Math.round(S * 1.2);
  const geoChao = new THREE.PlaneGeometry(S, S, segs, segs);
  geoChao.rotateX(-Math.PI / 2);
  const pa = geoChao.attributes.position;
  for (let i = 0; i < pa.count; i++) pa.setY(i, altura(pa.getX(i), pa.getZ(i)));
  geoChao.computeVertexNormals();
  const chao = new THREE.Mesh(geoChao, matPadrao({ map: texChao }));
  chao.receiveShadow = true; chao.userData.classe = 2;
  scene.add(chao);

  // --- texto em relevo: um retalho denso do terreno com as letras levantadas (ou cavadas), pintado pela própria textura do chão ---
  for (const ins of inscricoes.filter((i) => i.tipo === 'relevo')) {
    const W = ins.largura * 1.14, D = ins.profundo ?? (ins.forma ? ins.largura * (ins.proporcao ?? 0.64) * 1.14 : ins.largura * (ins.sub ? 0.72 : 0.5)), dens = ins.densidade ?? 6;
    const nx = Math.min(700, Math.round(W * dens)), ny = Math.min(500, Math.round(D * dens));
    // máscara: as mesmas letras da pintura, em branco; o desfoque faz o chanfro
    const mw = nx * 2, mh = ny * 2, kx = mw / W, cvM = document.createElement('canvas'); cvM.width = mw; cvM.height = mh;
    const gm = cvM.getContext('2d', { willReadFrequently: true }); gm.fillStyle = '#000'; gm.fillRect(0, 0, mw, mh);
    gm.filter = `blur(${(ins.chanfro ?? 0.16) * kx}px)`;
    desenharInscricao(gm, { ...ins, pos: [W / 2, D / 2], rot: 0, cor: '#fff', borda: '#fff', _mascara: true }, (x, z) => [x * kx, z * kx], kx, tema);
    gm.filter = 'none';
    const dados = gm.getImageData(0, 0, mw, mh).data;
    const am = (u, v) => dados[(Math.min(mh - 1, Math.max(0, Math.round(v * (mh - 1)))) * mw + Math.min(mw - 1, Math.max(0, Math.round(u * (mw - 1))))) * 4] / 255;
    const geo = new THREE.PlaneGeometry(W, D, nx, ny); geo.rotateX(-Math.PI / 2);
    const p = geo.attributes.position, uv = geo.attributes.uv, n = p.count;
    const ang = THREE.MathUtils.degToRad(ins.rot || 0), ca = Math.cos(ang), sa = Math.sin(ang);
    const base = new Float32Array(n), alto = new Float32Array(n), H = ins.altura ?? 1.2, uvA = new Float32Array(n * 2);
    for (let i = 0; i < n; i++) {
      const a = p.getX(i), b = p.getZ(i), x = ins.pos[0] + ca * a - sa * b, z = ins.pos[1] + sa * a + ca * b; uvA[i * 2] = a; uvA[i * 2 + 1] = b;
      const q = am(a / W + 0.5, b / D + 0.5), perfil = q < 0.5 ? 0 : Math.min(1, (q - 0.5) * 2.4), perfilS = perfil * perfil * (3 - 2 * perfil);
      // na borda do retalho ele entra por baixo do terreno; o resto flutua um fio acima, para não brigar com o chão
      const borda = Math.min(1, Math.min(a / W + 0.5, 0.5 - a / W, b / D + 0.5, 0.5 - b / D) * 40);
      base[i] = altura(x, z) + (borda < 1 ? lerpN(-0.06, 0.05, borda) : 0.05); alto[i] = perfilS * H;
      p.setXYZ(i, x, base[i] + alto[i], z); uv.setXY(i, (x + S / 2) / S, 1 - (z + S / 2) / S);
    }
    geo.computeVertexNormals();
    const me = new THREE.Mesh(geo, matPadrao({ map: texChao, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 }));
    me.receiveShadow = me.castShadow = true; me.frustumCulled = false; me.userData.classe = 2; scene.add(me);
    // surgir: as letras sobem da terra no tempo pedido, e a tinta delas aparece junto (camada própria, por cima do chão)
    if (ins.afunda || ins.surge?.letras) {
      // letra a letra: cada letra sobe e afunda na sua vez, com a tinta junto. {surge: {t, dur, letras: true}, afunda: {t, dur, letras: false}}
      const cvL = document.createElement('canvas'); cvL.width = mw; cvL.height = mh; const gl = cvL.getContext('2d');
      desenharInscricao(gl, { ...ins, pos: [W / 2, D / 2], rot: 0 }, (x, z) => [x * kx, z * kx], kx, tema);
      const texL = new THREE.CanvasTexture(cvL); texL.colorSpace = THREE.SRGBColorSpace; texL.anisotropy = renderer.capabilities.getMaxAnisotropy();
      const geoL = new THREE.BufferGeometry(); geoL.setIndex(geo.index); geoL.setAttribute('position', p); geoL.setAttribute('normal', geo.attributes.normal);
      const uvL = new Float32Array(n * 2), cores = new Float32Array(n * 4).fill(1); for (let i = 0; i < n; i++) { const a0 = uvA[i * 2], b0 = uvA[i * 2 + 1]; uvL[i * 2] = a0 / W + 0.5; uvL[i * 2 + 1] = 0.5 - b0 / D; }
      geoL.setAttribute('uv', new THREE.BufferAttribute(uvL, 2)); geoL.setAttribute('color', new THREE.BufferAttribute(cores, 4));
      const meL = new THREE.Mesh(geoL, matPadrao({ map: texL, vertexColors: true, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 })); meL.receiveShadow = true; meL.frustumCulled = false; meL.userData.classe = 2; scene.add(meL);
      // onde termina cada letra, na largura do retalho
      const texto = (ins.texto || '').normalize('NFC'), letras = [...texto], med = document.createElement('canvas').getContext('2d'), fnt = ins.fonte || 'Georgia, "Times New Roman", serif'; med.font = `900 100px ${fnt}`;
      // mede o prefixo, não a letra solta: o kerning do texto desenhado entra na conta. Espaço e ponto não gastam vez
      const tot = med.measureText(texto).width || 1, cortes = letras.map((_, k) => (med.measureText(letras.slice(0, k + 1).join('')).width / tot - 0.5) * ins.largura); let nv = 0; const ordem = letras.map((l) => (/[\p{L}\p{N}]/u.test(l) ? nv++ : Math.max(0, nv - 1)));
      const qual = new Uint16Array(n); for (let i = 0; i < n; i++) { const a = uvA[i * 2]; let k = 0; while (k < cortes.length - 1 && a > cortes[k]) k++; qual[i] = k; }
      const N = Math.max(1, letras.length), V = Math.max(1, nv), sobe = new Float32Array(N), su = ins.surge, af = ins.afunda, S0 = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
      const vez = (m, j, t, porLetra) => { const d = m.dur ?? 1.6; if (!porLetra || V < 2) return S0((t - m.t) / d); const u = d / (1 + (V - 1) * 0.45); return S0((t - m.t - (ordem[j] ?? 0) * u * 0.45) / u); };
      let chave = null;
      atualizadores.push((t) => {
        let v = ''; for (let j = 0; j < N; j++) { sobe[j] = (su ? vez(su, j, t, su.letras === true) : 1) * (af ? 1 - vez(af, j, t, af.letras !== false) : 1); v += sobe[j] + ','; }
        if (v === chave) return; chave = v; const liga = sobe.some((x) => x > 0.001); me.visible = meL.visible = liga; if (!liga) return;
        for (let i = 0; i < n; i++) { const s = sobe[qual[i]]; p.setY(i, base[i] + alto[i] * s); cores[i * 4 + 3] = Math.min(1, s * 1.7); }
        p.needsUpdate = true; geoL.attributes.color.needsUpdate = true; geo.computeVertexNormals();
      });
    } else if (ins.surge) {
      const cvL = document.createElement('canvas'); cvL.width = mw; cvL.height = mh; const gl = cvL.getContext('2d');
      desenharInscricao(gl, { ...ins, pos: [W / 2, D / 2], rot: 0 }, (x, z) => [x * kx, z * kx], kx, tema);
      const texL = new THREE.CanvasTexture(cvL); texL.colorSpace = THREE.SRGBColorSpace; texL.anisotropy = renderer.capabilities.getMaxAnisotropy();
      const geoL = new THREE.BufferGeometry(); geoL.setIndex(geo.index); geoL.setAttribute('position', p); geoL.setAttribute('normal', geo.attributes.normal);
      const uvL = new Float32Array(n * 2); for (let i = 0; i < n; i++) { const a0 = uvA[i * 2], b0 = uvA[i * 2 + 1]; uvL[i * 2] = a0 / W + 0.5; uvL[i * 2 + 1] = 0.5 - b0 / D; }
      geoL.setAttribute('uv', new THREE.BufferAttribute(uvL, 2));
      const matL = matPadrao({ map: texL, transparent: true, opacity: 0, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
      const meL = new THREE.Mesh(geoL, matL); meL.receiveShadow = true; meL.frustumCulled = false; meL.userData.classe = 2; scene.add(meL);
      atualizadores.push((t) => { const q = Math.min(1, Math.max(0, (t - ins.surge.t) / ((ins.surge.dur ?? 1.2) * 0.6))); matL.opacity = q; meL.visible = q > 0.002; me.visible = t >= ins.surge.t - 0.05; });   // antes, nem o retalho: o chão liso
      let ult = -1;
      const ease = (x) => { x = Math.min(1, Math.max(0, x)); const c = 1.25; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
      atualizadores.push((t) => {
        const s = ease((t - ins.surge.t) / (ins.surge.dur ?? 1.2));
        if (s === ult) return; ult = s;
        for (let i = 0; i < n; i++) p.setY(i, base[i] + alto[i] * s);
        p.needsUpdate = true; geo.computeVertexNormals();
      });
    }
  }

  // --- água ---
  const tempo = { value: 0 };
  if (rio && !M.rioSeco) {
    // Água: espelho plano (Reflector) com ondulação, borda clara na beira e brilhos do sol.
    const pos = [], uv = [], idx = [];
    rioPts.forEach((p, i) => {
      const tg = rio.getTangentAt(Math.min(1, i / (rioPts.length - 1)));
      const nx = -tg.z, nz = tg.x, w = larguraRio / 2 + 0.9;
      // geometria no plano XY local (o Reflector espelha pelo +Z local); a malha é deitada depois
      pos.push(p.x + nx * w, -(p.z + nz * w), 0, p.x - nx * w, -(p.z - nz * w), 0);
      uv.push(i / 20, 0, i / 20, 1);
      if (i) { const k = i * 2; idx.push(k - 2, k, k - 1, k - 1, k, k + 1); }
    });
    const ga = new THREE.BufferGeometry();
    ga.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); ga.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); ga.setIndex(idx); ga.computeVertexNormals();
    const cAgua = new THREE.Color(tema.agua), cBorda = new THREE.Color(tema.aguaBorda || '#f4f0dc');
    const agua = new Reflector(ga, {
      textureWidth: 1024, textureHeight: 1024, clipBias: 0.01,
      shader: {
        name: 'AguaMotor',
        uniforms: { color: { value: null }, tDiffuse: { value: null }, textureMatrix: { value: null }, uT: tempo, corAgua: { value: cAgua }, corBorda: { value: cBorda }, reflexo: { value: tema.reflexo ?? 0.28 } },
        vertexShader: `uniform mat4 textureMatrix; varying vec4 vUvR; varying vec3 vW; varying float vB;
          void main(){ vUvR = textureMatrix * vec4(position, 1.0); vW = (modelMatrix * vec4(position, 1.0)).xyz; vB = uv.y; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
        fragmentShader: `uniform sampler2D tDiffuse; uniform vec3 corAgua, corBorda; uniform float uT, reflexo; varying vec4 vUvR; varying vec3 vW; varying float vB;
          void main(){
            vec2 ond = vec2(sin(vW.x*1.3 + uT*1.4) + sin(vW.z*1.7 - uT*1.1), cos(vW.z*1.1 + uT*1.2) + sin((vW.x + vW.z)*0.9 + uT)) * 0.010;
            vec4 p = vUvR; p.xy += ond * p.w;
            vec3 refl = texture2DProj(tDiffuse, p).rgb;
            float meio = 1.0 - abs(vB * 2.0 - 1.0);
            vec3 c = mix(corAgua, refl, reflexo);
            c *= 0.92 + 0.08 * sin(vW.x*0.8 + uT*1.3) * sin(vW.z*0.6 - uT);
            c = mix(c, corBorda, smoothstep(0.2, 0.02, meio) * 0.38);
            float brilho = pow(max(0.0, sin(vW.x*3.1 + uT*2.3) * sin(vW.z*2.7 - uT*1.9) * sin((vW.x - vW.z)*1.3 + uT)), 10.0);
            c += vec3(1.0, 0.95, 0.85) * brilho * 0.55;
            gl_FragColor = vec4(c, 0.9);
          }`,
      },
    });
    agua.material.transparent = true;
    agua.rotation.x = -Math.PI / 2; agua.position.y = nivelAgua; agua.userData.classe = 11;
    scene.add(agua);
    // pedras da margem
    const geoP = bolha(0.5, 0, 0, 0, '#ffffff', 0.55);
    const ped = [];
    rioPts.forEach((p, i) => {
      if (i % 2) return;
      const tg = rio.getTangentAt(Math.min(1, i / (rioPts.length - 1)));
      for (const lado of [-1, 1]) {
        const w = larguraRio / 2 + entre(r, 0.3, 1.6);
        const x = p.x - tg.z * w * lado, z = p.z + tg.x * w * lado;
        if (dTrilha.em(x, z) < 3) continue;
        ped.push([x, altura(x, z) + 0.05, z, entre(r, 0.5, 1.4), escolhe(r, ['#a19d92', '#b9b4a6', '#8c887e', '#c4bdab'])]);
      }
    });
    scene.add(instancias(geoP, ped.map(([x, y, z, s, c]) => ({ x, y, z, s, ry: r() * 6, cor: c }))));
  }

  // --- pontes onde trilha cruza rio ---
  const pontes = [];
  if (rio) for (const t of trilhas) {
    for (let i = 1; i < t.pts.length; i++) for (let j = 1; j < rioPts.length; j++) {
      const c = cruzamento(t.pts[i - 1], t.pts[i], rioPts[j - 1], rioPts[j]);
      if (M.rioSeco || M.semPonte || t.ponte === false || !c || pontes.some((p) => p.c.distanceTo(c) < 6)) continue;   // a vau: sem ponte
      const dir = new THREE.Vector3().subVectors(t.pts[i], t.pts[i - 1]).normalize();
      pontes.push({ c, dir, comp: larguraRio + margem * 2 + 4, larg: Math.max(t.largura + 1, t.ponteLargura || 0) });
    }
  }
  const alturaDeck = 0.35;
  for (const p of pontes) scene.add(construirPonte(p, alturaDeck, r));
  const sobrePonte = (x, z) => {
    for (const p of pontes) {
      const dx = x - p.c.x, dz = z - p.c.z, a = dx * p.dir.x + dz * p.dir.z, b = -dx * p.dir.z + dz * p.dir.x;
      if (Math.abs(a) < p.comp / 2 && Math.abs(b) < p.larg / 2 + 0.3) return true;
    }
    return false;
  };
  const pisada = (x, z) => (sobrePonte(x, z) ? alturaDeck + 0.12 : altura(x, z));

  // --- arraial ---
  if (arraial) {
    const [ax, az] = arraial.centro, R = arraial.raio || 22, n = arraial.casas || 350;
    const paredes = [], telhas = [];
    let feitos = 0;
    for (let k = 0; k < n * 6 && feitos < n; k++) {
      const ang = r() * Math.PI * 2, d = Math.sqrt(r()) * R;
      const x = ax + Math.cos(ang) * d, z = az + Math.sin(ang) * d;
      if (!livre(x, z, 1.4)) continue;
      if (arraial.igreja && Math.hypot(x - ax, z - az) < 6) continue;
      // ruas: alinha a casas em blocos tortos
      const ry = Math.round(entre(r, -0.2, 0.2) * 10) / 10 + (r() < 0.5 ? 0 : Math.PI / 2);
      const w = entre(r, 1.6, 2.6), d2 = entre(r, 1.4, 2.0), h = entre(r, 1.0, 1.4);
      const y = altura(x, z);
      if ([...paredes].some((p) => Math.hypot(p.x - x, p.z - z) < 2.2)) continue;
      const taipa = arraial.estilo === 'taipa';
      obst.push({ x, z, hx: w * 0.58, hz: d2 * 0.61, ry });
      paredes.push({ x, y, z, sx: w, sy: taipa ? h * 0.8 : h, sz: d2, ry, cor: escolhe(r, arraial.paredes || (taipa ? ['#b89c74', '#a88a62', '#c4aa80', '#9c8058', '#ae9470'] : ['#e2cfa8', '#d8bf92', '#eadcc0', '#cdb084', '#c9a678', '#efe6d2'])) });
      telhas.push({ x, y: y + (taipa ? h * 0.8 : h), z, sx: w * 1.12, sy: taipa ? entre(r, 0.22, 0.38) : entre(r, 0.55, 0.8), sz: d2 * 1.18, ry, cor: escolhe(r, arraial.telhados || (taipa ? ['#8c7454', '#9a8060', '#7c6648', '#a48a66', '#86704e'] : ['#8a5a3a', '#9c6844', '#7a4e33', '#a87650', '#6e4a30'])) });
      // ruína (arraial.ruina): sem telhado e com a parede quebrada numa altura qualquer; o sorteio do lugar não muda
      if (arraial.ruina) { const fr = (((Math.sin(k * 12.9898) * 43758.5453) % 1) + 1) % 1, f = 0.25 + 0.45 * fr; paredes[paredes.length - 1].sy *= f; const u = telhas[telhas.length - 1]; u.y = y - 0.5; u.sx = u.sy = u.sz = 0.001; }
      feitos++;
    }
    const mPar = instancias(caixa(1, 1, 1, 0, 0.5, 0), paredes, true), mTel = instancias(telhado(1, 1, 1, 0, 0, 0, '#ffffff'), telhas, true, 0.15);
    mPar.userData.classe = 8; mTel.userData.classe = 9; scene.add(mPar, mTel);
    // luzes acesas nas casas (a cidade que poderia existir)
    if (arraial.luzes) {
      const acesas = paredes.filter((_, k) => (((Math.sin(k * 78.233) * 43758.5453) % 1 + 1) % 1) < arraial.luzes);
      const tamL = arraial.tamLuz ?? 0.42, corL = new THREE.Color(arraial.corLuz || '#ffd98a').multiplyScalar(arraial.brilhoLuz ?? 1);
      const imL = new THREE.InstancedMesh(new THREE.BoxGeometry(tamL, tamL * 0.8, 0.06), new THREE.MeshBasicMaterial({ color: corL, toneMapped: false }), acesas.length), oL = new THREE.Object3D();
      acesas.forEach((pa, k) => { oL.position.set(pa.x + Math.sin(pa.ry) * pa.sz * 0.52, pa.y + pa.sy * 0.55, pa.z + Math.cos(pa.ry) * pa.sz * 0.52); oL.rotation.y = pa.ry; oL.updateMatrix(); imL.setMatrixAt(k, oL.matrix); });
      imL.frustumCulled = false; imL.userData.classe = 1; scene.add(imL);
    }
    // o arraial cresce: as casas surgem do centro para fora, no tempo pedido
    if (arraial.surge) {
      const { t: t0 = 0, dur = 8, base = 0.15 } = arraial.surge, ord = paredes.map((p, i) => ({ i, d: Math.hypot(p.x - ax, p.z - az) / R + r() * 0.12 })).sort((a, b) => a.d - b.d);
      const quando = new Float32Array(paredes.length); ord.forEach((o, k) => { quando[o.i] = k / ord.length < base ? -9 : t0 + dur * (k / ord.length); });
      const O = new THREE.Object3D(); let fim = false;
      atualizadores.push((t) => {
        if (fim) return;
        for (let i = 0; i < paredes.length; i++) {
          const q = Math.min(1, Math.max(0.0001, (t - quando[i]) / 0.5)), s = q * q * (3 - 2 * q), p = paredes[i], u = telhas[i];
          O.position.set(p.x, p.y, p.z); O.rotation.set(0, p.ry, 0); O.scale.set(p.sx * s, p.sy * s, p.sz * s); O.updateMatrix(); mPar.setMatrixAt(i, O.matrix);
          O.position.set(u.x, p.y + (u.y - p.y) * s, u.z); O.scale.set(u.sx * s, u.sy * s, u.sz * s); O.updateMatrix(); mTel.setMatrixAt(i, O.matrix);
        }
        mPar.instanceMatrix.needsUpdate = mTel.instanceMatrix.needsUpdate = true;
        if (t > t0 + dur + 0.6) fim = true;
      });
    }
    if (arraial.igreja) {
      const ig = new THREE.Group();
      const y = altura(ax, az);
      const geo = juntar([
        caixa(4.2, 3.0, 7.5, 0, 1.5, 0, '#efe8d8'), telhado(7.5, 1.6, 4.6, 0, 3.0, 0, '#9c6844').rotateY(Math.PI / 2),
        caixa(1.6, 5.4, 1.6, -1.6, 2.7, 3.6, '#f2ecde'), caixa(1.6, 5.4, 1.6, 1.6, 2.7, 3.6, '#f2ecde'),
        caixa(1.9, 0.5, 1.9, -1.6, 5.6, 3.6, '#d9cfbb'), caixa(1.9, 0.5, 1.9, 1.6, 5.6, 3.6, '#d9cfbb'),
        caixa(1.0, 1.6, 0.2, 0, 0.8, 3.76, '#5a4030'),
      ]);
      const m = new THREE.Mesh(geo, matPadrao({ vertexColors: true, flatShading: true }));
      m.position.set(ax, y, az); m.rotation.y = arraial.igrejaRot ? THREE.MathUtils.degToRad(arraial.igrejaRot) : 0;
      m.castShadow = m.receiveShadow = true; ig.add(m); scene.add(ig);
    }
  }

  // --- vegetação ---
  const dens = M.densidade ?? 1;
  for (const esp of tema.especies) {
    const variantes = Array.from({ length: esp.variantes ?? 4 }, () => especie(esp.tipo, r)), def = variantes[0];
    const alvo = Math.round(esp.n * dens * (S * S) / (240 * 240));
    const lista = [];
    for (let k = 0; k < alvo * 10 && lista.length < alvo; k++) {
      const x = entre(r, -S / 2, S / 2), z = entre(r, -S / 2, S / 2);
      if (!livre(x, z, def.raio)) continue;
      if (arraial && Math.hypot(x - arraial.centro[0], z - arraial.centro[1]) < (arraial.raio || 22) + 2 && def.raio > 0.5) continue;
      // aglomera: mais denso onde o ruído é alto
      if (ruido(x * 0.05 + 9, z * 0.05 - 3) < (esp.aglomera ?? 0.25) + 0.25 * r()) continue;
      lista.push({ x, z, y: altura(x, z), s: entre(r, ...esp.escala), ry: Math.round(r() * 4) * Math.PI / 2 + entre(r, -0.15, 0.15), k: r(), v: r() });
    }
    variantes.forEach((v, iv) => {
      const sub = lista.filter((o) => Math.floor(o.v * variantes.length) === iv);
      if (!sub.length) return;
      for (const parte of v.partes) {
        const cores = parte.copa ? esp.copas : parte.cores ? esp.cores : parte.cor;
        const bal = parte.copa ? { base: 1.2, amp: 0.025 } : ['arbusto', 'tufo', 'garrancho'].includes(esp.tipo) ? { base: 0, amp: 0.05 } : 0;
        const imv = instancias(parte.geo, sub.map((o) => ({ x: o.x, y: o.y, z: o.z, s: o.s, ry: o.ry, cor: cores[Math.floor(o.k * cores.length) % cores.length] })), false, cena.oclusao ?? 0.45, bal);
        imv.userData.classe = { centeio: 5, mandacaru: 3, xiquexique: 3, arbusto: 4, tufo: 5, garrancho: 5, pedra: 6, arvoreBloco: parte.copa ? 4 : 7, umbuzeiro: parte.copa ? 4 : 7 }[esp.tipo] ?? 1;
        scene.add(imv);
      }
    });
  }

  // --- placas (inserts) ---
  // placas: guardamos centro, normal e tamanho da imagem de cada uma (a câmera usa para "entrar" nela)
  const placas = [];
  for (const ins of inscricoes.filter((i) => i.tipo === 'placa')) {
    const g = await construirPlaca(ins, altura); scene.add(g); g.updateMatrixWorld(true);
    const img = g.children[1], q = new THREE.Quaternion();
    img.getWorldQuaternion(q);
    placas.push({ centro: img.getWorldPosition(new THREE.Vector3()), normal: new THREE.Vector3(0, 0, 1).applyQuaternion(q), cima: new THREE.Vector3(0, 1, 0).applyQuaternion(q), w: img.geometry.parameters.width, h: img.geometry.parameters.height });
  }
  const temMascara = inscricoes.some((i) => i.tipo === 'placa' && i.detalhe !== false);

  // --- exércitos e povo ---
  const meiaLarguraMax = (x, z) => {
    let m = Infinity;
    for (const p of pontes) {
      const d = Math.hypot(x - p.c.x, z - p.c.z), f = THREE.MathUtils.smoothstep(d, p.comp / 2, p.comp / 2 + 7);
      m = Math.min(m, (p.larg / 2 - 0.35) + f * 1000);
    }
    return m;
  };
  for (const ex of cena.exercitos || []) atualizadores.push(construirExercito(ex, trilhas, pisada, meiaLarguraMax, scene, r, ocupado));
  // ponto da tropa para a câmera seguir: fileira f do exército e (posição e direção no tempo t)
  const pontoTropa = (ie, fileira, t, alvoP, alvoT) => {
    const ex = (cena.exercitos || [])[ie], tr = trilhas[ex.trilha ?? 0];
    const s = (ex.inicio ?? 0) + (ex.velocidade ?? 2) * t - fileira * (ex.espaco ?? 0.75) * 1.15;
    const u = Math.min(1, Math.max(0, s / tr.L));
    tr.curva.getPointAt(u, alvoP); tr.curva.getTangentAt(u, alvoT); alvoP.y = pisada(alvoP.x, alvoP.z);
  };
  for (const pv of cena.povo || []) atualizadores.push(construirPovo(pv, livre, altura, scene, r, ocupado));
  construirObjetos(cena, { scene, altura, r, matPadrao, texBandeira, atualizadores });
  construirFormacoes(cena, { scene, altura, matPadrao, atualizadores, ocupado });
  construirCidade(cena, { scene, altura, matPadrao, atualizadores, ocupado });
  if (cena.batalha) atualizadores.push(construirBatalha({ duracao: cena.duracao, ...cena.batalha }, { scene, altura, r, matPadrao, texBandeira, ocupado }));

  // --- luz ---
  // Céu em degradê (com um sol quente) vira luz ambiente rebatida (environment): sombras com cor, volume macio.
  const dirSol = new THREE.Vector3(...(cena.sol || [-0.6, 0.5, 0.5])).normalize();
  {
    const ceuCena = new THREE.Scene();
    const zen = new THREE.Color(tema.ambZen || tema.ceuAlto || '#9cc4e4'), hor = new THREE.Color(tema.ambHor || tema.nevoa), chaoC = new THREE.Color(tema.chaoLuz), solC = new THREE.Color(tema.sol);
    ceuCena.add(new THREE.Mesh(new THREE.SphereGeometry(50, 32, 16), new THREE.ShaderMaterial({
      side: THREE.BackSide, uniforms: { zen: { value: zen }, hor: { value: hor }, chao: { value: chaoC }, solC: { value: solC }, dirSol: { value: dirSol } },
      vertexShader: 'varying vec3 vD; void main(){ vD = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: `uniform vec3 zen, hor, chao, solC, dirSol; varying vec3 vD;
        void main(){ float y = vD.y; vec3 c = y > 0.0 ? mix(hor, zen, pow(y, 0.55)) : mix(hor, chao, pow(-y, 0.4));
          c += solC * (pow(max(dot(vD, dirSol), 0.0), 64.0) * 6.0 + pow(max(dot(vD, dirSol), 0.0), 4.0) * 0.4);
          gl_FragColor = vec4(c, 1.0); }`,
    })));
    const pm = new THREE.PMREMGenerator(renderer);
    scene.environment = pm.fromScene(ceuCena, 0.02).texture;
    scene.environmentIntensity = tema.ambiente ?? 0.7;
    pm.dispose();
  }
  const hemi = new THREE.HemisphereLight(tema.ceu, tema.chaoLuz, tema.ceuForca * 0.25);
  scene.add(hemi);
  const sol = new THREE.DirectionalLight(tema.sol, tema.solForca);
  sol.castShadow = true;
  sol.shadow.mapSize.set(4096, 4096);
  const sc = sol.shadow.camera; sc.left = sc.bottom = -75; sc.right = sc.top = 75; sc.near = 1; sc.far = 400;
  sol.shadow.bias = -0.0006; sol.shadow.normalBias = 0.05; sol.shadow.radius = cena.sombraMacia ?? 8; sol.shadow.blurSamples = 24;
  scene.add(sol, sol.target);

  // --- céu visível: cúpula em degradê com nuvens (segue a câmera) ---
  if (tema.ceuVisivel) {
    const tCeu = { value: 0 };
    const cupula = new THREE.Mesh(new THREE.SphereGeometry(480, 48, 24), new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false, fog: false,
      uniforms: { zen: { value: new THREE.Color(tema.ceuAlto) }, hor: { value: new THREE.Color(tema.nevoa) }, nuvem: { value: new THREE.Color(tema.nuvem || '#fff4e0') }, solC: { value: new THREE.Color(tema.sol) }, dirSol: { value: dirSol }, uT: tCeu, sem: { value: (cena.semente ?? 1) % 97 } },
      vertexShader: 'varying vec3 vD; void main(){ vD = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: comHash(`uniform vec3 zen, hor, nuvem, solC, dirSol; uniform float uT, sem; varying vec3 vD;
        float h(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
        float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
        float fbm(vec2 p){ float v = 0.0, a = 0.5; for (int i = 0; i < 5; i++) { v += a * n(p); p = p * 2.03 + 17.0; a *= 0.5; } return v; }
        void main(){
          vec3 d = normalize(vD); float y = max(d.y, 0.0);
          vec3 c = mix(hor, zen, 1.0 - pow(1.0 - min(y * 5.0, 1.0), 2.4));
          // nuvens numa camada plana no alto; somem no horizonte
          vec2 p = d.xz / (d.y + 0.16) * 1.25 + vec2(uT * 0.006, sem);
          float a = smoothstep(${(tema.nuvemBorda?.[0] ?? 0.54).toFixed(3)}, ${(tema.nuvemBorda?.[1] ?? 0.74).toFixed(3)}, fbm(p)) * smoothstep(0.02, 0.18, d.y);
          float sombra = smoothstep(0.54, 0.8, fbm(p + vec2(0.05, 0.03)));
          c = mix(c, mix(nuvem, nuvem * vec3(0.72, 0.72, 0.82), sombra), a);
          float s = max(dot(d, dirSol), 0.0); c += solC * (pow(s, 90.0) * 2.2 + pow(s, 7.0) * 0.16);
          gl_FragColor = vec4(c, 1.0); }`, cena),
    }));
    cupula.renderOrder = -10; cupula.frustumCulled = false; cupula.userData.classe = 0;
    scene.add(cupula);
    atualizadores.push((t) => { tCeu.value = t; if (camera) cupula.position.copy(camera.position); });
  }

  // --- salas de foto (2.5D) ---
  // Cada foto vira um relevo: a malha é empurrada na direção do ponto de vista inicial pela profundidade,
  // então desse ponto ela é idêntica à foto chapada; quando a câmera anda, aparece o volume.
  const formato = cena._tamanho, aspTela = formato[0] / formato[1];
  const fovBase = cena.camera?.fov ?? 30;
  const salas = [];
  for (const [i, sl] of (cena.salas || []).entries()) salas.push(await construirSala(sl, i, scene, fovBase, aspTela));

  // --- câmera ---
  const camera = new THREE.PerspectiveCamera(fovBase, aspTela, 0.05, 600);
  const easeS = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * x * (x * (x * 6 - 15) + 10); };
  // acelera (chega em velocidade), desacelera (sai em velocidade), linear, ou suave (para nas duas pontas)
  const EASE = { suave: easeS, linear: (x) => Math.min(1, Math.max(0, x)),
    acelera: (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (2 - x); },
    desacelera: (x) => { x = Math.min(1, Math.max(0, x)); return 1 - (1 - x) * (1 - x) * (1 + x); } };
  // pose que enche a tela com a imagem da placa (de frente, centrada)
  const poseEnche = (pl, fov = fovBase) => {
    const v = THREE.MathUtils.degToRad(fov) / 2, hz = Math.atan(Math.tan(v) * aspTela);
    const d = Math.min((pl.w / 2) / Math.tan(hz), (pl.h / 2) / Math.tan(v)) * ENCHE;
    return { pos: pl.centro.clone().addScaledVector(pl.normal, d), alvo: pl.centro.clone(), cima: pl.cima.clone(), fov };
  };
  const mergulho = (mg) => {
    // do plano aberto (de) até perto da tropa (ate), num movimento só; o alvo trava na tropa antes da câmera chegar
    // origem/destino (em cena.camera.mergulho também valem de/ate, como objetos)
    const a = mg.destino || mg.ate, o0 = mg.origem || mg.de, P = new THREE.Vector3(), T = new THREE.Vector3();
    const pw = new THREE.Vector3(...o0.pos), aw = new THREE.Vector3(...o0.alvo);
    const fov1 = a.fov ?? fovBase;
    return (t) => {
      pontoTropa(a.exercito ?? 0, a.fileira ?? 30, t, P, T);
      const pf = new THREE.Vector3(P.x - T.x * (a.atras ?? 6) - T.z * (a.lado ?? 4), P.y + (a.altura ?? 3), P.z - T.z * (a.atras ?? 6) + T.x * (a.lado ?? 4));
      const af = new THREE.Vector3(P.x + T.x * (a.frente ?? 1.5), P.y + 0.35, P.z + T.z * (a.frente ?? 1.5));
      const x = Math.min(1, Math.max(0, (t - (mg.inicio ?? 0)) / ((mg.fim ?? cena.duracao) - (mg.inicio ?? 0))));
      const herm = (a, b) => { const x2 = x * x, x3 = x2 * x; return (x3 - 2 * x2 + x) * a + (-2 * x3 + 3 * x2) + (x3 - x2) * b; };
      const f = (mg.velIni !== undefined || mg.velFim !== undefined) ? herm(mg.velIni ?? 0, mg.velFim ?? 0) : easeS(x), fa = easeS(x * 1.5);
      const pos = pw.clone().lerp(pf, f); pos.y += Math.sin(f * Math.PI) * (mg.arco ?? 0);
      return { pos, alvo: aw.clone().lerp(af, fa), fov: fovBase + (fov1 - fovBase) * f };
    };
  };
  // voo por pontos-chave; um ponto pode ser "anterior" (onde o segmento anterior terminou) ou {placa: i} (enchendo a tela)
  const voo = (seg, anterior) => {
    const resolve = (k) => {
      if (k.pos === 'anterior') return anterior(seg.de);
      if (k.pos === 'continua') {
        const a = anterior(seg.de), b = anterior(seg.de - 1 / 30), dt = (k.t - seg.de) * 30;
        const v = a.pos.clone().sub(b.pos); v.y = Math.max(v.y, 0);   // segue em frente, sem descer mais
        const p = a.pos.clone().add(v.multiplyScalar(dt)); p.y += k.subir ?? 0;
        let al = a.alvo.clone().add(a.alvo.clone().sub(b.alvo).multiplyScalar(dt));
        // mira: já começa a virar para a placa seguinte (o giro se espalha pelo voo, sem virar de uma vez)
        const prox = seg.chaves.find((c2) => c2.placa !== undefined);
        if (prox && k.mira) al = al.lerp(placas[prox.placa].centro, k.mira);
        return { pos: p, alvo: al, fov: a.fov ?? fovBase };
      }
      if (k.placa !== undefined) {
        const e = poseEnche(placas[k.placa], k.fov ?? fovBase);
        if (k.recuo) { e.pos.addScaledVector(placas[k.placa].normal, k.recuo); e.pos.y += k.subir ?? 0; }
        return e;
      }
      return { pos: new THREE.Vector3(...k.pos), alvo: new THREE.Vector3(...k.alvo), fov: k.fov ?? fovBase };
    };
    let ch = null, cp, ca, vi, tab;
    return (t) => {
      if (!ch) {
        ch = seg.chaves.map((k) => ({ t: k.t, ...resolve(k) }));
        cp = new THREE.CatmullRomCurve3(ch.map((k) => k.pos), false, 'centripetal'); ca = new THREE.CatmullRomCurve3(ch.map((k) => k.alvo), false, 'centripetal');
        const dur = ch[ch.length - 1].t - ch[0].t;
        // velocidade de tela constante: perto do chão a câmera anda devagar, no alto anda mais (passo / altura)
        tab = [0]; const N = 240; let prev = cp.getPointAt(0);
        const hh = (q) => Math.max(1.5, q.y - altura(q.x, q.z));
        for (let j = 1; j <= N; j++) { const q = cp.getPointAt(j / N); tab.push(tab[j - 1] + q.distanceTo(prev) / hh(q)); prev = q; }
        const Wt = tab[N];
        vi = seg.velIni;
        if (vi === 'casa') { const a = anterior(seg.de - 2 / 60).pos, b = anterior(seg.de - 1 / 60).pos; vi = (a.distanceTo(b) * 60 / hh(b)) / (Wt / dur); }
      }
      const n = ch.length;
      const xr = Math.min(1, Math.max(0, (t - ch[0].t) / (ch[n - 1].t - ch[0].t)));
      // velIni/velFim: velocidade nas pontas (1 = a média do segmento); senão, a curva nomeada
      const x = (vi !== undefined || seg.velFim !== undefined)
        ? (() => { const a = vi ?? 0, b = seg.velFim ?? 0, x2 = xr * xr, x3 = x2 * xr; return (x3 - 2 * x2 + xr) * a + (-2 * x3 + 3 * x2) + (x3 - x2) * b; })()
        : EASE[seg.curva || 'suave'](xr);
      // x é a fração do comprimento do caminho: a velocidade não muda de repente ao passar por um ponto-chave
      const alvoW = Math.min(1, Math.max(0, x)) * tab[tab.length - 1];
      let j = 1; while (j < tab.length - 1 && tab[j] < alvoW) j++;
      const ua = (j - 1 + (alvoW - tab[j - 1]) / Math.max(1e-9, tab[j] - tab[j - 1])) / (tab.length - 1);
      const u = cp.getUtoTmapping(Math.min(1, Math.max(0, ua)));
      const i = Math.min(n - 2, Math.floor(u * (n - 1))), f = u * (n - 1) - i;
      const cima = ch[i].cima && ch[i + 1].cima ? ch[i].cima.clone().lerp(ch[i + 1].cima, f) : null;
      const pos = cp.getPoint(u);
      let alvo = ca.getPoint(u);
      // mira suave: começa olhando na direção do fim do segmento anterior e vira aos poucos até o alvo final, sem
      // salto de giro nas pontas
      if (seg.mira === 'suave') {
        const d0 = ch[0].alvo.clone().sub(ch[0].pos).normalize(), fim = ch[n - 1].alvo, d1 = fim.clone().sub(pos).normalize();
        const w = easeS(xr), dir = d0.lerp(d1, w).normalize();
        alvo = pos.clone().add(dir.multiplyScalar(fim.distanceTo(pos)));
      }
      let fov = ch[i].fov + (ch[i + 1].fov - ch[i].fov) * f;
      // funde: no começo o voo ainda acompanha o segmento anterior (que segue andando) e se solta aos poucos
      if (seg.funde) {
        const a = anterior(t), w = easeS(Math.min(1, (t - seg.de) / seg.funde));
        return { pos: a.pos.clone().lerp(pos, w), alvo: a.alvo.clone().lerp(alvo, w), fov: (a.fov ?? fovBase) + (fov - (a.fov ?? fovBase)) * w, cima };
      }
      return { pos, alvo, fov, cima };
    };
  };
  // dentro de uma sala: dolly reto do ponto de vista da foto (f=0) em direção a um ponto da imagem (uv).
  // Com "casa": a velocidade de zoom na entrada e na saída é igual à do segmento vizinho (sem tranco na costura).
  const sala = (seg, vizinho) => {
    const S = salas[seg.sala];
    let m0 = null, m1 = null;
    const dur = seg.ate - seg.de, df = seg.f[1] - seg.f[0];
    // taxa de zoom = quanto a distância à placa muda por segundo, dividido pela distância (o que se vê na tela)
    const taxaZoom = (fn, t0, t1) => { const a = fn(t0), b = fn(t1), c = vizinho.placaCentro(b.pos);
      return Math.abs(a.pos.distanceTo(c) - b.pos.distanceTo(c)) / Math.abs(t1 - t0) / Math.max(0.1, b.pos.distanceTo(c)); };
    const prepara = () => {
      // na sala a distância à foto é D(f) = dS (1 - f a), com a = |C0→p| / dS; a taxa de zoom é f' a / (1 - f a)
      const p = S.pontoUV(seg.uv[0], seg.uv[1]), a = S.C0.distanceTo(p) / S.dS;
      const lim = (m) => Math.sign(m) * Math.min(Math.abs(m), Math.abs(df) * 3);
      m0 = df; m1 = df;
      if (seg.casa?.includes('entrada') && vizinho.antes) { const z = taxaZoom(vizinho.antes, seg.de - 1 / 30, seg.de - 1e-4); m0 = lim(Math.sign(df || 1) * z * (1 - seg.f[0] * a) / a * dur); }
      if (seg.casa?.includes('saida') && vizinho.depois) { const z = taxaZoom(vizinho.depois, seg.ate + 1e-4, seg.ate + 1 / 30); m1 = lim(Math.sign(df || -1) * z * (1 - seg.f[1] * a) / a * dur); }
      if (seg.m) { m0 = seg.m[0]; m1 = seg.m[1]; }   // m: tangentes explícitas [início, fim], para o movimento não parar na costura
    };
    return (t) => {
      if (m0 === null) prepara();
      const x = Math.min(1, Math.max(0, (t - seg.de) / dur)), x2 = x * x, x3 = x2 * x;
      const f = (2 * x3 - 3 * x2 + 1) * seg.f[0] + (x3 - 2 * x2 + x) * m0 + (-2 * x3 + 3 * x2) * seg.f[1] + (x3 - x2) * m1;
      // uvFim: o alvo anda dentro da foto durante o segmento (de um rosto até a crista do morro)
      const xu = seg.uvFim ? easeS(x) : 0;
      const p = S.pontoUV(seg.uv[0] + ((seg.uvFim?.[0] ?? seg.uv[0]) - seg.uv[0]) * xu, seg.uv[1] + ((seg.uvFim?.[1] ?? seg.uv[1]) - seg.uv[1]) * xu);
      const pos = S.C0.clone().lerp(p, f);
      // centra: desliza de lado para o alvo ir ao meio da tela (a câmera sala nunca gira); [de, até] no segmento, 0 na costura
      if (seg.centra) { const c = seg.centra[0] + (seg.centra[1] - seg.centra[0]) * easeS(x); pos.x += (p.x - pos.x) * c; pos.y += (p.y - pos.y) * c; }
      S.ajustar(f);
      // deriva [dx, dy] (em larguras de foto): deslize de lado para a paralaxe aparecer, parado nas pontas (costura sem
      // tranco); "arco" vai e volta ao eixo (saída por uma placa), "ida" termina deslocado
      if (seg.deriva) {
        const b = seg.formaDeriva === 'ida' ? easeS(x) : 16 * x2 * (1 - x) * (1 - x);
        pos.x += seg.deriva[0] * 10 * b; pos.y += (seg.deriva[1] ?? 0) * 10 * b;
      }
      return { pos, alvo: pos.clone().add(S.centro.clone().sub(S.C0)), fov: fovBase, cima: new THREE.Vector3(0, 1, 0) };
    };
  };
  let caminho;
  const seq = cena.camera?.sequencia;
  if (seq) {
    const fns = [];
    seq.forEach((seg, i) => {
      const anterior = (t) => fns[i - 1](t);
      const placaPerto = (pos) => placas.reduce((a, b) => (b.centro.distanceTo(pos) < a.centro.distanceTo(pos) ? b : a)).centro;
      const viz = { antes: i > 0 ? (t) => fns[i - 1](t) : null, depois: (t) => fns[i + 1](t), placaCentro: placaPerto };
      fns.push(seg.tipo === 'mergulho' ? mergulho(seg) : seg.tipo === 'sala' ? sala(seg, viz) : voo(seg, anterior));
    });
    caminho = (t) => {
      let i = seq.findIndex((g) => t < g.ate); if (i < 0) i = seq.length - 1;
      const r = fns[i](t); r.sala = seq[i].tipo === 'sala';
      // fusão: quando a próxima sala começa antes desta acabar, as duas aparecem misturadas (sem corte nem preto)
      const nx = seq[i + 1];
      if (nx && nx.tipo === 'sala' && r.sala && t >= nx.de) { r.b = fns[i + 1](t); const x = (t - nx.de) / (seq[i].ate - nx.de); r.fusao = x * x * (3 - 2 * x); }
      return r;
    };
  } else if (cena.camera?.mergulho) caminho = mergulho(cena.camera.mergulho);
  else caminho = caminhoCamera(cena.camera || {}, cena.duracao);

  const estado = { emSala: false, fusao: 0, cameraB: null };
  const cameraB = new THREE.PerspectiveCamera(fovBase, aspTela, 0.05, 600);
  return {
    scene, camera, temMascara, tempo, estado, agua: rio ? scene.children.find((o) => o.isMesh && o.material?.uniforms?.corBorda) : null,
    atualizar(t) {
      tempo.value = t;
      const r = caminho(t), { pos, alvo } = r;
      if (r.fov && r.fov !== camera.fov) { camera.fov = r.fov; camera.updateProjectionMatrix(); }
      camera.up.copy(r.cima || new THREE.Vector3(0, 1, 0));
      camera.position.copy(pos); camera.lookAt(alvo);
      estado.alvo = alvo;
      estado.emSala = !!r.sala;
      estado.fusao = r.b ? r.fusao : 0; estado.cameraB = r.b ? cameraB : null;
      if (r.b) {
        if (r.b.fov && r.b.fov !== cameraB.fov) { cameraB.fov = r.b.fov; cameraB.updateProjectionMatrix(); }
        cameraB.up.copy(r.b.cima || new THREE.Vector3(0, 1, 0)); cameraB.position.copy(r.b.pos); cameraB.lookAt(r.b.alvo);
      }
      // sombra segue o alvo, presa à grade do mapa de sombra (sem tremer)
      const passo = 150 / 4096, ax = Math.round(alvo.x / passo) * passo, az = Math.round(alvo.z / passo) * passo;
      sol.target.position.set(ax, 0, az); sol.position.set(ax + dirSol.x * 150, dirSol.y * 150, az + dirSol.z * 150);
      for (const f of atualizadores) f(t);
    },
    altura,
  };

  // ---------- auxiliares que dependem do escopo ----------
  function instancias(geo, lista, comEscalaXYZ = false, ao = cena.oclusao ?? 0.45, balanco = 0) {
    oclusao(geo, ao);
    const mat = matPadrao({ vertexColors: true, flatShading: true });
    if (balanco) mat.onBeforeCompile = (sh) => {
      // vento: a copa balança devagar, cada árvore na sua fase
      sh.uniforms.uT = tempo;
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nuniform float uT;').replace('#include <begin_vertex>', `#include <begin_vertex>
        #ifdef USE_INSTANCING
        vec3 ip = instanceMatrix[3].xyz;
        float hb = max(0.0, position.y - ${(balanco.base ?? 0).toFixed(2)});
        float wv = sin(uT * 1.1 + ip.x * 0.21 + ip.z * 0.17) + 0.5 * sin(uT * 2.3 + ip.x * 0.5 + ip.z * 0.3);
        transformed.x += wv * ${(balanco.amp ?? 0.03).toFixed(3)} * hb; transformed.z += wv * ${(balanco.amp ?? 0.03).toFixed(3)} * 0.6 * hb;
        #endif`);
    };
    const m = new THREE.InstancedMesh(geo, mat, Math.max(1, lista.length));
    const o = new THREE.Object3D(), c = new THREE.Color();
    lista.forEach((it, i) => {
      o.position.set(it.x, it.y, it.z); o.rotation.set(0, it.ry || 0, 0);
      if (comEscalaXYZ) o.scale.set(it.sx, it.sy, it.sz); else o.scale.setScalar(it.s ?? 1);
      o.updateMatrix(); m.setMatrixAt(i, o.matrix); m.setColorAt(i, c.set(it.cor || '#ffffff'));
    });
    m.count = lista.length; m.castShadow = m.receiveShadow = true;
    if (m.instanceColor) m.instanceColor.needsUpdate = true;
    return m;
  }
}

function desenharInscricao(g, ins, W2C, px, tema) {
  const [cx, cz] = W2C(ins.pos[0], ins.pos[1]);
  g.save(); g.translate(cx, cz); g.rotate(THREE.MathUtils.degToRad(ins.rot || 0));
  if (ins.forma) {       // forma no lugar de texto: {forma: 'losango', largura, proporcao, cor, borda, fundo}; fundo é o campo em volta, de borda macia
    const a = (ins.largura * px) / 2, b = a * (ins.proporcao ?? 0.64);
    if (ins.fundo && !ins._mascara) { g.save(); g.filter = `blur(${a * 0.05}px)`; g.fillStyle = ins.fundo; g.fillRect(-a * 1.04, -a * (ins.proporcao ?? 0.64) * 1.08, a * 2.08, a * (ins.proporcao ?? 0.64) * 2.16); g.restore(); }
    g.beginPath(); g.moveTo(0, -b); g.lineTo(a, 0); g.lineTo(0, b); g.lineTo(-a, 0); g.closePath(); g.fillStyle = ins.cor || tema.inscricao; g.fill();
    if (!ins._mascara && ins.borda) { g.strokeStyle = ins.borda; g.lineWidth = a * 0.012; g.stroke(); }
    g.restore(); return;
  }
  const fonte = ins.fonte || 'Georgia, "Times New Roman", serif';
  const larg = ins.largura * px;
  let tam = larg * 0.4;
  g.font = `900 ${tam}px ${fonte}`;
  const med = g.measureText(ins.texto).width; tam *= larg / med; g.font = `900 ${tam}px ${fonte}`;
  g.textAlign = 'center'; g.textBaseline = 'middle';
  const sub = ins.sub, tamSub = tam * (ins.tamanhoSub ?? 0.5), dy = sub ? -tamSub * 0.6 : 0;
  // sombra (relevo), borda escura e miolo claro: legível através do filtro
  if (!ins._mascara) { g.fillStyle = 'rgba(40,25,10,0.45)'; g.fillText(ins.texto, tam * 0.035, dy + tam * 0.05); }
  g.lineJoin = 'round'; g.strokeStyle = ins.borda || tema.inscricaoBorda; g.lineWidth = tam * 0.07; g.strokeText(ins.texto, 0, dy);
  g.fillStyle = ins.cor || tema.inscricao; g.fillText(ins.texto, 0, dy);
  if (sub) {
    g.font = `900 ${tamSub}px ${ins.fonteSub || '"Arial Black", "Helvetica Neue", Arial, sans-serif'}`;
    const esp = ins.espacamento ?? 0.08;
    const letras = [...sub], wl = letras.map((l) => g.measureText(l).width), total = wl.reduce((a, b) => a + b, 0) + esp * tamSub * (letras.length - 1);
    let x = -total / 2; const y = dy + tam * 0.5 + tamSub * 0.75;
    letras.forEach((l, i) => {
      g.textAlign = 'left'; g.lineWidth = tamSub * 0.16; g.strokeText(l, x, y); g.fillText(l, x, y); x += wl[i] + esp * tamSub;
    });
  }
  g.restore();
}

function construirPonte(p, deck, r) {
  const grupo = new THREE.Group();
  const partes = [];
  const n = Math.round(p.comp / 0.55);
  for (let i = 0; i < n; i++) {
    const a = -p.comp / 2 + (i + 0.5) * (p.comp / n);
    partes.push(caixa(p.comp / n * 0.9, 0.22, p.larg, a, deck, 0, escolhe(r, ['#8a6440', '#7a5636', '#94704a', '#6e4c30'])));
  }
  for (const lado of [-1, 1]) {
    partes.push(caixa(p.comp, 0.12, 0.14, 0, deck + 0.75, lado * p.larg / 2, '#6a4a2e'));
    for (let a = -p.comp / 2; a <= p.comp / 2 + 0.01; a += 1.6) partes.push(caixa(0.18, 1.6, 0.18, a, deck - 0.1, lado * p.larg / 2, '#5e4128'));
  }
  const m = new THREE.Mesh(juntar(partes), matPadrao({ vertexColors: true, flatShading: true }));
  m.castShadow = m.receiveShadow = true;
  m.rotation.y = Math.atan2(-p.dir.z, p.dir.x);
  m.position.set(p.c.x, 0, p.c.z);
  grupo.add(m);
  return grupo;
}

// Gradação comum das fotos de arquivo (sala e placa-portal): luminância com curva (gama) tingida de sépia.
function gradeFoto(mat, o = {}) {
  // cada gradação é um shader próprio: sem isto, o three.js reaproveita o programa da primeira foto em todas
  mat.customProgramCacheKey = () => JSON.stringify([o.tons, o.pontos, o.gama, o.tom, o.sepia, o.corAr, o.fator, !!o._camadas]);
  const tom = new THREE.Color(o.tom || '#ffe9c8'), gama = o.gama ?? 1.0, forca = o.sepia ?? 1.0;
  // tons: [escuro, meio, claro] (rampa de três cores pela luminância, com ponto de preto e de branco): o look escuro
  // e quente de arquivo (preto de verdade), em vez do sépia claro
  if (o.tons) {
    const [e, m, c] = o.tons.map((x) => new THREE.Color(x)), [p0, p1] = o.pontos || [0.08, 0.92];
    const v = (k) => `vec3(${k.r.toFixed(4)}, ${k.g.toFixed(4)}, ${k.b.toFixed(4)})`;
    mat.onBeforeCompile = (sh) => {
      sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
        float lumF = pow(clamp((dot(diffuseColor.rgb, vec3(0.299, 0.587, 0.114)) - ${p0.toFixed(3)}) / ${(p1 - p0).toFixed(3)}, 0.0, 1.0), ${gama.toFixed(3)});
        diffuseColor.rgb = lumF < 0.5 ? mix(${v(e)}, ${v(m)}, lumF * 2.0) : mix(${v(m)}, ${v(c)}, lumF * 2.0 - 1.0);`);
    };
    return mat;
  }
  mat.onBeforeCompile = (sh) => {
    sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
      float lumF = pow(clamp(dot(diffuseColor.rgb, vec3(0.299, 0.587, 0.114)), 0.0, 1.0), ${gama.toFixed(3)});
      diffuseColor.rgb = mix(diffuseColor.rgb, lumF * vec3(${tom.r.toFixed(3)}, ${tom.g.toFixed(3)}, ${tom.b.toFixed(3)}), ${forca.toFixed(3)});`);
  };
  return mat;
}
// quanto da tela a foto ocupa no ponto de vista (abaixo de 1 = sobra de imagem fora do quadro, para a câmera andar sem mostrar a borda)
const ENCHE = 0.84;

async function construirSala(sl, i, scene, fov, aspTela) {
  const carrega = (u) => new Promise((ok, erro) => { const im = new Image(); im.onload = () => ok(im); im.onerror = erro; im.src = '/midia?p=' + encodeURIComponent(u); });
  // em camadas: o fundo é a foto sem os objetos (preenchida) com a profundidade só do chão, que é contínua e aguenta
  // relevo forte sem rasgar; cada objeto é um cartão em pé na profundidade dele
  const cam = sl._camadas;
  const [foto, prof] = await Promise.all([carrega(cam ? cam.fundo : sl.imagem), carrega(cam ? cam.chao : sl.profundidade)]);
  const asp = foto.width / foto.height, Ws = 10, Hs = Ws / asp;
  const orig = new THREE.Vector3(...(sl.pos || [4000 + i * 200, 50, 0]));
  // ponto de vista que enche a tela com a foto (mesma conta da placa)
  const v = THREE.MathUtils.degToRad(fov) / 2, hz = Math.atan(Math.tan(v) * aspTela);
  const dS = Math.min((Ws / 2) / Math.tan(hz), (Hs / 2) / Math.tan(v)) * (sl.enche ?? ENCHE);
  const C0 = orig.clone().add(new THREE.Vector3(0, 0, dS));
  const nx = 360, ny = Math.round(nx / asp);
  const cv = document.createElement('canvas'); cv.width = nx + 1; cv.height = ny + 1;
  // profundidade suavizada: menos rasgo onde ela salta (borda de objeto)
  const g = cv.getContext('2d'); g.filter = `blur(${sl.suaviza ?? (cam ? 2 : 3)}px)`; g.drawImage(prof, 0, 0, nx + 1, ny + 1);
  const px = g.getImageData(0, 0, nx + 1, ny + 1).data;
  const k = sl.relevo ?? (cam ? 0.45 : 0.16);
  const geo = new THREE.PlaneGeometry(Ws, Hs, nx, ny);
  const pa = geo.attributes.position, uv = geo.attributes.uv;
  const plano = new Float32Array(pa.array);   // a foto chapada (para a separação crescer aos poucos)
  const desloca = (x, y, d) => { const pf = new THREE.Vector3(orig.x + x, orig.y + y, orig.z); return C0.clone().add(pf.sub(C0).multiplyScalar(1 - k * d)); };
  const profEm = (u, vv) => { const ix = Math.round(u * nx), iy = Math.round((1 - vv) * ny); return px[(iy * (nx + 1) + ix) * 4] / 255; };
  for (let j = 0; j < pa.count; j++) {
    const p = desloca(pa.getX(j), pa.getY(j), profEm(uv.getX(j), uv.getY(j)));
    pa.setXYZ(j, p.x - orig.x, p.y - orig.y, p.z - orig.z);
  }
  geo.computeVertexNormals();
  geo.setAttribute('plano', new THREE.BufferAttribute(plano, 3));
  const tex = new THREE.Texture(foto); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8; tex.needsUpdate = true;
  const mat = gradeFoto(new THREE.MeshBasicMaterial({ map: tex, color: new THREE.Color(1, 1, 1).multiplyScalar(sl.fator ?? 0.8), fog: false }), sl);
  // ar no fundo (só em camadas): desfoque e névoa quente que entram conforme a câmera avança (zero na costura com a
  // placa), para os planos se separarem como na referência
  const uAr = { value: 0 }, ares = [];
  const nev = new THREE.Color(sl.corAr || '#efe2c8');
  // o mesmo ar vale para os cartões, pela profundidade: o que está longe fica tão macio quanto o chão aos pés dele
  const comAr = (mt, u, ud = { value: 0 }) => {
    if (!cam || !sl.ar) return;
    const antes = mt.onBeforeCompile;
    mt.onBeforeCompile = (sh) => {
      antes(sh); sh.uniforms.uAr = u; sh.uniforms.uDes = ud;
      sh.fragmentShader = 'uniform float uAr, uDes;\n' + sh.fragmentShader
        .replace('#include <map_fragment>', 'diffuseColor *= texture2D(map, vMapUv, max(uAr * 3.5, uDes));')
        .replace('#include <alphamap_fragment>', `diffuseColor.rgb = mix(diffuseColor.rgb, vec3(${nev.r.toFixed(3)}, ${nev.g.toFixed(3)}, ${nev.b.toFixed(3)}) * ${(sl.fator ?? 0.8).toFixed(3)}, uAr * 0.25);
        #include <alphamap_fragment>`);
    };
  };
  comAr(mat, uAr);
  // separação gradual: na costura com a placa tudo é a foto original chapada; conforme a câmera avança, o fundo
  // passa para o preenchido e ganha relevo e as figuras se descolam até a profundidade delas (sem pulo)
  const uSep = { value: cam ? 0 : 1 };
  if (cam) {
    const orig2 = await carrega(sl.imagem);
    const tOrig = new THREE.Texture(orig2); tOrig.colorSpace = THREE.SRGBColorSpace; tOrig.anisotropy = 8; tOrig.needsUpdate = true;
    const antes = mat.onBeforeCompile;
    mat.onBeforeCompile = (sh) => {
      antes(sh); sh.uniforms.uSep = uSep; sh.uniforms.tOrig = { value: tOrig };
      sh.vertexShader = 'attribute vec3 plano;\nuniform float uSep;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n  transformed = mix(plano, transformed, uSep);');
      const comArLinha = 'diffuseColor *= texture2D(map, vMapUv, max(uAr * 3.5, uDes));';
      const novo = 'diffuseColor *= mix(texture2D(tOrig, vMapUv), texture2D(map, vMapUv, max(uAr * 3.5, uDes)), uSep);';
      sh.fragmentShader = 'uniform float uSep;\nuniform sampler2D tOrig;\n' + (sh.fragmentShader.includes(comArLinha)
        ? sh.fragmentShader.replace(comArLinha, novo)
        : sh.fragmentShader.replace('#include <map_fragment>', 'diffuseColor *= mix(texture2D(tOrig, vMapUv), texture2D(map, vMapUv), uSep);'));
    };
  }
  const m = new THREE.Mesh(geo, mat); m.position.copy(orig); scene.add(m);
  const cartoes = [];
  // cartões: plano na caixa do objeto, encolhido na direção do ponto de vista pela profundidade dele
  // (de C0 ele cobre na tela exatamente o lugar dele na foto; quando a câmera anda, corre contra o fundo)
  for (const c of cam ? cam.cartoes : []) {
    const im = await carrega(c.arquivo);
    const [cx, cy, cw, ch] = c.caixa, s = 1 - k * c.prof;
    const t = new THREE.Texture(im); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; t.needsUpdate = true;
    const mc = gradeFoto(new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false, color: new THREE.Color(1, 1, 1).multiplyScalar(sl.fator ?? 0.8), fog: false }), sl);
    mc.polygonOffset = true; mc.polygonOffsetFactor = -1; mc.polygonOffsetUnits = -4;   // chapado no plano do fundo, fica por cima
    const uc = { value: 0 }, ud = { value: 0 }; comAr(mc, uc, ud);
    ares.push({ u: uc, d: ud, peso: Math.min(1, Math.max(0, (0.75 - c.prof) / 0.4)), perto: Math.min(1, Math.max(0, (c.prof - 0.72) / 0.12)) });
    const card = new THREE.Mesh(new THREE.PlaneGeometry(cw * Ws, ch * Hs), mc);
    const p = new THREE.Vector3(orig.x + (cx + cw / 2 - 0.5) * Ws, orig.y + (0.5 - cy - ch / 2) * Hs, orig.z);
    card.position.copy(C0.clone().add(p.clone().sub(C0).multiplyScalar(s))); card.scale.setScalar(s);
    card.renderOrder = Math.round(c.prof * 1000);
    scene.add(card); cartoes.push({ card, p, prof: c.prof });
  }
  return {
    C0, centro: orig.clone(), dS,
    // quanto de ar o fundo leva, pela distância da câmera ao ponto de vista da foto (f)
    ajustar: (f) => {
      if (cam) {
        const x = Math.min(1, Math.max(0, f / (sl.separa ?? 0.22))); uSep.value = x * x * (3 - 2 * x);
        for (const c of cartoes) { const se = 1 - k * c.prof * uSep.value; c.card.position.copy(C0.clone().add(c.p.clone().sub(C0).multiplyScalar(se))); c.card.scale.setScalar(se); }
      }
      uAr.value = (sl.ar ?? 0) * Math.min(1, Math.max(0, f / 0.3)); for (const a of ares) { a.u.value = uAr.value * a.peso; a.d.value = (sl.desfocoFrente ?? 0) * a.perto * Math.min(1, Math.max(0, f / 0.3)); } },
    // ponto da imagem (u da esquerda, v de cima) já deslocado pelo relevo
    pontoUV: (u, vv) => desloca((u - 0.5) * Ws, (0.5 - vv) * Hs, profEm(u, 1 - vv)),
  };
}

async function construirPlaca(ins, altura) {
  const grupo = new THREE.Group();
  const larg = ins.largura || 10;
  let tex, asp = 0.75;
  if (ins.imagem) {
    const img = await new Promise((ok, erro) => { const i = new Image(); i.onload = () => ok(i); i.onerror = erro; i.src = '/midia?p=' + encodeURIComponent(ins.imagem); });
    // recorte [x, y, largura, altura] em fração da imagem (a partir do canto de cima à esquerda)
    const [rx, ry, rw, rh] = ins.recorte || [0, 0, 1, 1];
    const sw = img.width * rw, sh = img.height * rh, esc = Math.min(1, 2048 / Math.max(sw, sh));
    const c = document.createElement('canvas'); c.width = Math.round(sw * esc); c.height = Math.round(sh * esc);
    const g = c.getContext('2d');
    g.filter = `contrast(${ins.contraste ?? 1}) brightness(${ins.brilho ?? 1})`;
    g.drawImage(img, img.width * rx, img.height * ry, sw, sh, 0, 0, c.width, c.height);
    tex = new THREE.CanvasTexture(c); asp = c.height / c.width;
  } else {
    const c = document.createElement('canvas'); c.width = 1024; c.height = Math.round(1024 * (ins.proporcao || 0.5));
    const g = c.getContext('2d'); g.fillStyle = ins.fundo || '#efe6d0'; g.fillRect(0, 0, c.width, c.height);
    g.fillStyle = ins.cor || '#3a2a1a'; g.font = `900 ${c.height * 0.4}px Georgia, serif`; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillText(ins.texto || '', c.width / 2, c.height / 2);
    tex = new THREE.CanvasTexture(c); asp = c.height / c.width;
  }
  tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
  const alt = larg * asp, base = ins.elevacao ?? 1.4, moldura = larg * 0.035;
  const madeira = matPadrao({ color: ins.moldura || '#6a4a2e', flatShading: true });
  const quadro = new THREE.Mesh(new THREE.BoxGeometry(larg + moldura * 2, alt + moldura * 2, 0.3), madeira);
  quadro.position.y = base + alt / 2; quadro.castShadow = quadro.receiveShadow = true;
  // a imagem tem luz própria (não some na sombra) e entra na máscara de detalhe (célula menor no filtro)
  // placa-portal (a câmera entra nela): imagem sem luz da cena, com o mesmo tom da sala, para o corte não aparecer
  const matImg = ins.portal
    ? gradeFoto(new THREE.MeshBasicMaterial({ map: tex, color: new THREE.Color(1, 1, 1).multiplyScalar(ins.fator ?? 0.8), fog: false }), ins)
    : matPadrao({ map: tex, emissiveMap: tex, emissive: new THREE.Color(1, 1, 1).multiplyScalar(ins.luzPropria ?? 0.06) });
  // afastada da tábua e com deslocamento de profundidade: de longe a precisão do z não separa 1 cm (piscava em blocos)
  matImg.polygonOffset = true; matImg.polygonOffsetFactor = -2; matImg.polygonOffsetUnits = -4;
  const img = new THREE.Mesh(new THREE.PlaneGeometry(larg, alt), matImg);
  img.position.set(0, base + alt / 2, 0.2); img.receiveShadow = true;
  if (ins.detalhe !== false) img.layers.enable(1);
  grupo.add(quadro, img);
  for (const lado of [-1, 1]) {
    const poste = new THREE.Mesh(new THREE.BoxGeometry(0.45, base + alt + 0.6, 0.45), madeira);
    poste.position.set(lado * (larg / 2 - larg * 0.12), (base + alt + 0.6) / 2 - 0.3, -0.25); poste.castShadow = true;
    grupo.add(poste);
  }
  const [x, z] = ins.pos;
  grupo.position.set(x, altura(x, z), z);
  grupo.rotation.order = 'YXZ';
  grupo.rotation.y = THREE.MathUtils.degToRad(ins.rot || 0);
  if (ins.inclinacao) grupo.rotation.x = THREE.MathUtils.degToRad(-ins.inclinacao);
  return grupo;
}

function texBandeira(def) {
  const c = document.createElement('canvas'); c.width = 280; c.height = 192; const g = c.getContext('2d');
  if (def === 'brasil' || def == null) {
    g.fillStyle = '#1f8a3a'; g.fillRect(0, 0, 280, 192);
    g.fillStyle = '#f6d321'; g.beginPath(); g.moveTo(140, 14); g.lineTo(266, 96); g.lineTo(140, 178); g.lineTo(14, 96); g.fill();
    g.fillStyle = '#1e3f9a'; g.beginPath(); g.arc(140, 96, 40, 0, Math.PI * 2); g.fill();
    g.save(); g.beginPath(); g.arc(140, 96, 40, 0, Math.PI * 2); g.clip();
    g.strokeStyle = '#f4f4ec'; g.lineWidth = 9; g.beginPath(); g.arc(150, 168, 82, Math.PI * 1.22, Math.PI * 1.8); g.stroke(); g.restore();
  } else if (def === 'divino') {
    // vermelha com a pomba branca
    g.fillStyle = '#8a3a2a'; g.fillRect(0, 0, 280, 192); g.strokeStyle = '#f2c94c'; g.lineWidth = 10; g.strokeRect(8, 8, 264, 176);
    g.fillStyle = '#fbf6e8'; g.beginPath(); g.ellipse(140, 100, 46, 20, 0.2, 0, 6.283); g.fill(); g.beginPath(); g.moveTo(132, 96); g.quadraticCurveTo(84, 30, 66, 48); g.quadraticCurveTo(90, 92, 120, 108); g.fill(); g.beginPath(); g.moveTo(150, 96); g.quadraticCurveTo(198, 30, 216, 48); g.quadraticCurveTo(192, 92, 162, 108); g.fill(); g.beginPath(); g.ellipse(100, 112, 16, 10, 0, 0, 6.283); g.fill();
  } else if (def === '1804') {
    // modelo de 1804: losango branco no meio, triângulos azuis e vermelhos nos cantos, coroa dourada em cada canto. Reconstrução
    const W = 280, H = 192, canto = (x, y, cor) => { g.fillStyle = cor; g.beginPath(); g.moveTo(x, y); g.lineTo(140, y); g.lineTo(x, 96); g.fill(); };
    g.fillStyle = '#f4f0e4'; g.fillRect(0, 0, W, H); canto(0, 0, '#23366e'); canto(W, 0, '#a7281f'); canto(0, H, '#a7281f'); canto(W, H, '#23366e');
    g.strokeStyle = '#d8b040'; g.lineWidth = 5; for (const [x, y] of [[34, 28], [W - 34, 28], [34, H - 28], [W - 34, H - 28]]) { g.beginPath(); g.arc(x, y, 13, 0, 6.283); g.stroke(); }
    g.strokeStyle = '#d8b040'; g.lineWidth = 6; g.strokeRect(3, 3, W - 6, H - 6);
    g.fillStyle = '#1a1a20'; for (let i = 0; i < 3; i++) g.fillRect(90, 70 + i * 24, 100, 7);     // as linhas do lema, de longe só um traço; sem letra, para não entrar em tradução
  } else { g.fillStyle = def; g.fillRect(0, 0, 280, 192); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

function bonecosCaixa(scene, n, chapeu, cores, membros = false) {
  const p = partesBoneco(chapeu);
  const malhas = {};
  const partes = membros ? ['pernaE', 'pernaD', 'tronco', 'bracoE', 'cabeca', 'chapeu', 'arma'] : ['pernas', 'corpo', 'cabeca', 'chapeu', 'arma'];
  for (const k of partes) {
    if (k === 'arma' && !cores.arma) continue;
    const m = new THREE.InstancedMesh(p[k], matPadrao({ vertexColors: true, flatShading: true }), n);
    m.castShadow = true; m.receiveShadow = true; m.frustumCulled = false;
    malhas[k] = m; scene.add(m);
  }
  return malhas;
}
function corDe(lista, k) { return Array.isArray(lista) ? lista[Math.floor(k * lista.length) % lista.length] : lista; }

// Exército em coluna por um caminho (trilha do mapa ou "pontos" próprios). Ninguém some na frente da câmera:
//   fim do caminho (fim): 'para' (padrão; a coluna inteira freia junto, a cabeça no fim do caminho ou em "ate" metros dele), {espalha: {centro, raio | rx, rz},
//     vel, olha} (cada um sai da ponta e vai a pé até um lugar livre na área, e fica ali, virado para "olha"), ou 'some' (o jeito antigo).
//   começo: quem ainda não chegou ao começo do caminho não existe (ponha o começo fora do quadro). Com "desde" (s) e
//     de: {centro, raio | rx, rz}, a coluna não nasce no caminho: cada um espera de pé num lugar livre da área e, na vez dele, anda até o
//     caminho e entra na fila (a tropa saindo do acampamento).
const _sc = (x, T, d) => (d <= 0 ? Math.min(x, T) : x <= T - d ? x : x >= T + d ? T : x - (x - T + d) ** 2 / (4 * d));
const _scv = (x, T, d) => (d <= 0 ? (x < T ? 1 : 0) : x <= T - d ? 1 : x >= T + d ? 0 : 1 - (x - T + d) / (2 * d));
const _sb = (x, d) => (x <= -d ? 0 : x >= d ? x : (x + d) ** 2 / (4 * d));        // arranque suave em 0: parado até -d, no passo cheio a partir de d
const _sbv = (x, d) => (x <= -d ? 0 : x >= d ? 1 : (x + d) / (2 * d));
const _ang = (a, c, k) => { const d = ((c - a + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI; return a + d * k; };
const _suave = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
// lugares livres numa área (círculo ou elipse), longe uns dos outros e com caminho reto até "de" sem atravessar casa
const _tomados = [];   // lugares já dados a alguém neste mundo (uma página = um mundo)
// sorteio próprio, a partir dos dados da área: escolher lugares não muda o sorteio do mundo (roupas, quedas e povo seguem iguais)
function _sorteioDe(chave) { let h = 2166136261; for (const c of chave) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } let a = h >>> 0; return () => { a = (a + 0x6D2B79F5) >>> 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
function lugaresLivres(area, n, _r, ocupado, { de = null, minimo = 0.8, ordem = 'perto', evita = null } = {}) {
  const r = _sorteioDe(JSON.stringify([area, n, de && de.map((q) => +q.toFixed(2))]));
  const [cx, cz] = area.centro, rx = area.rx ?? area.raio ?? 6, rz = area.rz ?? area.raio ?? 6, lista = [];
  const passa = (x, z) => { if (!de) return true; for (let k = 1; k < 8; k++) { const q = k / 8; if (ocupado(de[0] + (x - de[0]) * q, de[1] + (z - de[1]) * q, 0.25)) return false; } return true; };
  for (let tent = 0; lista.length < n && tent < n * 60; tent++) {
    const a = r() * 6.2832, d = Math.sqrt(r()), x = cx + Math.cos(a) * rx * d, z = cz + Math.sin(a) * rz * d;
    if (ocupado(x, z, 0.4)) continue;
    if (evita && evita(x, z)) continue;
    const perto = (p) => Math.abs(p[0] - x) < minimo && Math.abs(p[1] - z) < minimo && Math.hypot(p[0] - x, p[1] - z) < minimo;
    if (lista.some(perto) || _tomados.some(perto)) continue;
    if (!passa(x, z)) continue;
    lista.push([x, z]);
  }
  _tomados.push(...lista);
  if (lista.length < n) console.warn(`[motor] área ${JSON.stringify(area)}: só ${lista.length} de ${n} lugares livres`);
  if (de) lista.sort((p, q) => (ordem === 'longe' ? -1 : 1) * (Math.hypot(p[0] - de[0], p[1] - de[1]) - Math.hypot(q[0] - de[0], q[1] - de[1])));
  return lista;
}

function construirExercito(ex, trilhas, pisada, meiaLarguraMax, scene, r, ocupado = () => false) {
  const t = ex.pontos ? (() => { const curva = curvaXZ(ex.pontos); return { curva, L: curva.getLength(), fechada: false }; })() : trilhas[ex.trilha ?? 0];
  const fil = ex.fileiras ?? 100, col = ex.colunas ?? 12, esp = ex.espaco ?? 0.75, n = fil * col;
  const def = { tronco: ex.tronco || 'troncoFarda', chapeus: ex.chapeus || [ex.chapeu || 'quepe'], roupa: [].concat(ex.farda || '#3f5f92'), calca: [].concat(ex.calca || '#e2dccb'), pele: [].concat(ex.pele || ['#c99a74', '#a8795a', '#8a5e44', '#d8b08c']), corChapeu: [].concat(ex.quepe || '#2c3346'), mochila: ex.mochila, cabecas: ex.cabecas };
  const escolha = (l) => l[Math.floor(r() * l.length) % l.length];
  const membros = Array.from({ length: n }, () => ({ ...vestir(def, escolha), arma: ex.arma === false ? null : (ex.armas ? escolha(ex.armas) : (ex.armaTipo || 'fuzil')) }));
  // à frente, quem carrega a cruz alta
  if (ex.cruz) for (let k = 0; k < Math.min(ex.cruz, col); k++) membros[k].arma = 'cruzAlta';
  const elenco = new Elenco(membros, { scene, matPadrao, nome: `exército (${ex.pontos ? 'caminho próprio' : 'trilha ' + (ex.trilha ?? 0)})` });
  // o sorteio do mundo é o mesmo de antes (5 números por membro): o resto da cena não muda; o desvio do olhar sai da fase
  const sorteio = Array.from({ length: n }, () => ({ jx: entre(r, -0.12, 0.12), jz: entre(r, -0.12, 0.12), fase: r() * 6.28, k: r(), v: entre(r, 0.97, 1.03) })).map((q) => ({ ...q, olha: Math.sin(q.fase * 3.7) * 0.5 }));
  // bandeiras
  const nb = ex.bandeiras ? Math.max(1, Math.floor(fil / (ex.cadaBandeira || 30))) : 0;
  const mastros = [], panos = [];
  for (let b = 0; b < nb; b++) {
    const mastro = new THREE.Mesh(new THREE.BoxGeometry(0.06, 2.4, 0.06), matPadrao({ color: '#5a4028' }));
    const geoPano = new THREE.PlaneGeometry(1.7, 1.19, 6, 1); geoPano.translate(0.85, 0, 0);
    const pano = new THREE.Mesh(geoPano, matPadrao({ map: texBandeira(ex.bandeiras[b % ex.bandeiras.length]), side: THREE.DoubleSide }));
    mastro.castShadow = pano.castShadow = true;
    scene.add(mastro, pano); mastros.push(mastro); panos.push(pano);
  }
  if (mastros.length) (globalThis.__figuras ||= []).push({ tipo: 'objetos', nome: `bandeira do exército (trilha ${ex.trilha ?? 0})`, objs: mastros });
  const o = new THREE.Object3D();
  const pos = new THREE.Vector3(), tg = new THREE.Vector3();
  // passada: ciclo = 4 · perna · sen(amplitude) na escala da tropa; acima de ~2,4 passos/s vira corrida, e o ritmo não passa de 3,2/s
  const V = ex.velocidade ?? 2, vEx = Math.abs(V), esEx = ex.escala ?? 1, LwEx = 4 * 0.27 * esEx * Math.sin(0.5), correEx = vEx / LwEx > 2.4;
  const ampEx = vEx < 0.05 ? 0 : correEx ? 0.8 : 0.5, cicloEx = correEx ? Math.max(4 * 0.27 * esEx * Math.sin(0.8), vEx / 3.2) : LwEx;
  const latDe = (ci, sd, x, z) => { const meia = ((col - 1) / 2) * esp, lim = meiaLarguraMax(x, z); return ((ci - (col - 1) / 2) * esp) * (meia > lim ? lim / meia : 1) + sd.jx * (meia > lim ? 0.3 : 1); };
  const noCaminho = (s, lat, out) => {   // ponto a s do começo, desviado "lat" para o lado; devolve o rumo
    const u = Math.min(1, Math.max(0, s / t.L)); t.curva.getPointAt(u, pos); t.curva.getTangentAt(u, tg);
    out.x = pos.x - tg.z * lat; out.z = pos.z + tg.x * lat; out.ry = Math.atan2(tg.x, tg.z); return out;
  };
  const fim = t.fechada ? 'laço' : (ex.fim ?? 'para'), tipoFim = typeof fim === 'string' ? fim : fim.espalha ? 'espalha' : 'para';
  const freioD = vEx * 0.28;                     // freada de ~0,55 s, em distância
  const fs = (ex.fileiras ?? 100), dFil = (fi) => fi * esp * 1.15;
  // espalha: cada um sai da ponta e vai a um lugar livre; os primeiros a chegar vão mais fundo (ninguém atravessa quem já parou)
  let alvosFim = null, vEsp = vEx, olhaFim = null;
  if (tipoFim === 'espalha') {
    const E = noCaminho(t.L, 0, {}), area = fim.espalha;
    const lug = lugaresLivres(area, n, r, ocupado, { de: [E.x, E.z], minimo: area.minimo ?? 0.85, ordem: 'longe' });
    alvosFim = Array.from({ length: n }, (_, i) => lug[i] || lug[lug.length - 1 - (i % Math.max(1, lug.length))] || [E.x, E.z]);
    vEsp = fim.vel ?? vEx; olhaFim = fim.olha ?? area.centro;
  }
  // começo pela área "de": cada um espera num lugar e entra no caminho em "desde"
  let lugaresDe = null;
  if (ex.de && ex.desde !== undefined) {
    const J = noCaminho(ex.desde, 0, {}), corr = [], meia = ((col - 1) / 2) * esp + 1.6;
    for (let q = ex.desde - 1; q <= Math.min(t.L, ex.desde + 70); q += 0.8) { const c = noCaminho(q, 0, {}); corr.push([c.x, c.z]); }
    const evita = (x, z) => corr.some((c) => Math.abs(c[0] - x) < meia && Math.abs(c[1] - z) < meia && Math.hypot(c[0] - x, c[1] - z) < meia);
    lugaresDe = lugaresLivres(ex.de, n, r, ocupado, { de: [J.x, J.z], minimo: ex.de.minimo ?? 0.85, ordem: 'perto', evita });
  }
  const st = { x: 0, z: 0, ry: 0, dist: 0, k: 0, vis: true }, aux = {};
  const estado = (i, tempo) => {
    const fi = Math.floor(i / col), ci = i % col, sd = sorteio[i];
    let s = (ex.inicio ?? 0) + V * tempo - dFil(fi) + sd.jz, k = 1;
    st.vis = true; st.k = 1;
    if (t.fechada) { const u = (((s / t.L) % 1) + 1) % 1; noCaminho(u * t.L, latDe(ci, sd, pos.x, pos.z), st); st.dist = s; return st; }
    // fim 'para': a coluna inteira freia junto quando a cabeça chega ao fim (cada fileira para no lugar dela)
    if (tipoFim === 'para') { const Tp = Math.min(t.L, ex.ate ?? t.L) - dFil(fi) + sd.jz - 0.2 - freioD; k = _scv(s, Tp, freioD); s = _sc(s, Tp, freioD); }
    // começo pela área
    if (lugaresDe && s < ex.desde) {
      const P = lugaresDe[i] || lugaresDe[lugaresDe.length - 1], J = noCaminho(ex.desde, latDe(ci, sd, P[0], P[1]), aux), D = Math.hypot(J.x - P[0], J.z - P[1]) || 1e-3;
      const falta = ex.desde - s, x = D - falta, dA = Math.min(0.6, D / 2), andou = Math.max(0, Math.min(D, _sb(x, dA)));
      const rumo = Math.atan2(J.x - P[0], J.z - P[1]);
      st.x = P[0] + (J.x - P[0]) * andou / D; st.z = P[1] + (J.z - P[1]) * andou / D; st.dist = ex.desde - D + andou; st.k = x >= D ? 1 : _sbv(x, dA);
      st.ry = rumo + sd.olha * 0.6 * (1 - _suave(andou / 0.6)); if (andou >= D - 0.6) st.ry = _ang(rumo, J.ry, _suave((andou - (D - 0.6)) / 0.6));
      return st;
    }
    if (s < 0 || (ex.desde !== undefined && !lugaresDe && s < ex.desde)) { st.vis = false; return st; }
    if (s <= t.L || tipoFim === 'para') { const lat = latDe(ci, sd, ...(() => { noCaminho(s, 0, aux); return [aux.x, aux.z]; })()); noCaminho(s, lat, st); st.dist = s; st.k = k; return st; }
    if (tipoFim === 'some') { st.vis = false; return st; }
    // espalha: sai da ponta (no lado dele da fila) e anda até o lugar dele, freando no fim; parado, vira para "olha"
    noCaminho(t.L, 0, aux); const E = noCaminho(t.L, latDe(ci, sd, aux.x, aux.z), aux), Q = alvosFim[i], D = Math.hypot(Q[0] - E.x, Q[1] - E.z) || 1e-3;
    const alem = (s - t.L) * vEsp / vEx, dF = Math.min(0.35 * vEsp, D / 2), andou = _sc(alem, D, dF), rumo = Math.atan2(Q[0] - E.x, Q[1] - E.z);
    st.x = E.x + (Q[0] - E.x) * andou / D; st.z = E.z + (Q[1] - E.z) * andou / D; st.dist = t.L + andou; st.k = _scv(alem, D, dF);
    const olhar = Array.isArray(olhaFim) ? Math.atan2(olhaFim[0] - Q[0], olhaFim[1] - Q[1]) + sd.olha * 0.5 : THREE.MathUtils.degToRad(olhaFim) + sd.olha;
    st.ry = _ang(_ang(E.ry, rumo, _suave(andou / 0.8)), olhar, _suave((alem - D) / (0.9 * vEsp)));
    return st;
  };
  return (tempo) => {
    if (ex.some !== undefined && tempo > ex.some) { membros.forEach((mb) => elenco.esconder(mb)); elenco.fim(); mastros.forEach((mt, b) => { mt.visible = panos[b].visible = false; }); return; }
    for (let i = 0; i < n; i++) {
      const sd = sorteio[i], e = estado(i, tempo);
      if (!e.vis) { elenco.esconder(membros[i]); continue; }
      const passo = (e.dist / cicloEx) * 6.2832 * sd.v + sd.fase, amp = ampEx * e.k;
      // parado: respira e passa o peso de leve
      const vivo = e.k < 0.05 ? Math.sin(tempo * 0.9 + sd.fase) : 0;
      o.position.set(e.x, pisada(e.x, e.z) + Math.abs(Math.sin(passo)) * 0.05 * (amp / 0.55), e.z);
      o.rotation.set(0, e.ry + vivo * 0.04, Math.sin(passo) * 0.04 * e.k + vivo * 0.012);
      o.scale.setScalar((ex.escala ?? 1) * (0.93 + 0.14 * sd.k));
      o.updateMatrix();
      const ab = Math.sin(passo) * amp;
      const mem = membros[i], pernas = { pE: ab, pD: -ab, jE: (0.15 + Math.max(0, Math.sin(passo + 1.2)) * 0.75) * Math.max(0.15, e.k), jD: (0.15 + Math.max(0, -Math.sin(passo + 1.2)) * 0.75) * Math.max(0.15, e.k) };
      if (mem.arma === 'cruzAlta') elenco.pose(mem, o.matrix, { ...pernas, bD: -0.75, cD: -0.5, bE: -0.7, cE: -0.8, lean: 0.03 });
      else if (ex.pose === 'reza') elenco.pose(mem, o.matrix, { ...pernas, bE: -0.55, cE: -1.15, bD: -0.55, cD: -1.15, lean: 0.05 });
      else if (mem.arma === 'foice' || mem.arma === 'facao' || mem.arma === 'sabre') elenco.pose(mem, o.matrix, { ...pernas, bD: -0.4, cD: -1.3, bE: -ab * 0.8, cE: -0.3, lean: 0.03 });
      else if (!mem.arma) elenco.pose(mem, o.matrix, { ...pernas, bE: -ab * 0.8 + vivo * 0.04, cE: -0.3, bD: ab * 0.8 - vivo * 0.04, cD: -0.3 });
      // fuzil no ombro, o outro braço balançando
      else elenco.pose(mem, o.matrix, { ...pernas, bE: -ab * 0.8, cE: -0.3, bD: 0.12, cD: -2.75, lean: 0.03 });
    }
    elenco.fim();
    // bandeira: vai com quem a carrega (o do meio da fileira dela)
    mastros.forEach((mastro, b) => {
      const fi = Math.min(fil - 1, Math.round((b + 0.5) * fil / nb)), e = estado(fi * col + Math.floor(col / 2), tempo);
      if (!e.vis) { mastro.visible = panos[b].visible = false; return; }
      mastro.visible = panos[b].visible = true;
      const y = pisada(e.x, e.z);
      mastro.position.set(e.x, y + 1.2, e.z);
      panos[b].position.set(e.x, y + 1.8, e.z);
      panos[b].rotation.set(0, e.ry + Math.sin(tempo * 3 + b) * 0.12, 0);
      const pp = panos[b].geometry.attributes.position;
      for (let k = 0; k < pp.count; k++) { const xx = pp.getX(k); pp.setZ(k, Math.sin(xx * 5 - tempo * 6 + b) * 0.08 * xx); }
      pp.needsUpdate = true;
    });
  };
}

function construirPovo(pv, livre, altura, scene, r, ocupado = () => false) {
  const n = pv.n ?? 40, [ax, az, R] = pv.area;
  const def = { tronco: pv.tronco || ['troncoCouro', 'troncoCamisa', 'troncoCamisa'], chapeus: pv.chapeus || ['couro', 'couro', 'palha', 'lenco'], roupa: pv.roupa || ['#f2ead8', '#e6d8b8', '#c9ad80', '#3f5f92', '#b98a54'], calca: pv.calca || ['#8c6a44', '#6e5234', '#d9cdb5', '#4d5a78'], pele: pv.pele || ['#a8795a', '#8a5e44', '#c99a74', '#6e4a36'], corChapeu: pv.chapeuCor || ['#7a4e26', '#955f2e', '#5e3a1c', '#d8b256'], cabecas: pv.cabecas };
  const escolha = (l) => l[Math.floor(r() * l.length) % l.length];
  const gente = [];
  for (let k = 0; k < n * 20 && gente.length < n; k++) {
    const a = r() * 6.28, d = Math.sqrt(r()) * R, x = ax + Math.cos(a) * d, z = az + Math.sin(a) * d;
    if (!pv.ignorarRuas && !livre(x, z, 0.2)) continue;
    if (ocupado(x, z, 0.35)) continue;
    gente.push({ ...vestir(def, escolha), arma: pv.armados && r() < (pv.armados === true ? 0.6 : pv.armados) ? escolha(pv.armas || ['trabuco', 'fuzil', 'facao']) : null, x, z, y: altura(x, z), ry: pv.olhando != null ? THREE.MathUtils.degToRad(pv.olhando) + entre(r, -0.5, 0.5) : r() * 6.28, fase: r() * 6.28, k: r() });
  }
  const elenco = new Elenco(gente, { scene, matPadrao, nome: 'povo' });
  const o = new THREE.Object3D();
  return (t) => {
    for (const p of gente) {
      o.position.set(p.x, p.y + Math.max(0, Math.sin(t * 2 + p.fase)) * 0.008, p.z);
      o.rotation.set(0, p.ry + Math.sin(t * 0.5 + p.fase) * 0.3, 0); o.scale.setScalar(pv.escala ?? 1); o.updateMatrix();
      const bal = Math.sin(t * 1.1 + p.fase) * 0.08;
      elenco.pose(p, o.matrix, p.arma === 'fuzil' || p.arma === 'trabuco' ? { bD: 0.1, cD: -2.6, bE: bal, cE: -0.25, lean: 0.02 } : { bD: -bal, cD: -0.3, bE: bal, cE: -0.3, pE: 0.05, pD: -0.05 });
    }
    elenco.fim();
  };
}

// Caminho de câmera: pontos-chave {t,pos,alvo} em curva suave, ou órbita {centro,raio,altura,de,ate}.
export function caminhoCamera(cam, duracao) {
  const suave = (x) => (cam.suave === false ? x : x * x * (3 - 2 * x));
  if (cam.orbita) {
    const o = cam.orbita;
    return (t) => {
      const f = suave(Math.min(1, Math.max(0, t / duracao)));
      const ang = THREE.MathUtils.degToRad(o.de + (o.ate - o.de) * f);
      const R = o.raio + ((o.raioFim ?? o.raio) - o.raio) * f, H = o.altura + ((o.alturaFim ?? o.altura) - o.altura) * f;
      return { pos: new THREE.Vector3(o.centro[0] + Math.sin(ang) * R, H, o.centro[1] + Math.cos(ang) * R), alvo: new THREE.Vector3(o.centro[0], o.alvoY ?? 0, o.centro[1]) };
    };
  }
  const ch = (cam.chaves || [{ t: 0, pos: [0, 60, 60], alvo: [0, 0, 0] }]).slice().sort((a, b) => a.t - b.t);
  // corte: uma chave com "corte": true começa um plano novo. A câmera pula para ela, sem voo; cada plano tem o seu caminho
  const iCorte = ch.findIndex((k, i) => i > 0 && k.corte);
  if (iCorte > 0) {
    const antes = caminhoCamera({ ...cam, chaves: ch.slice(0, iCorte) }, duracao), depois = caminhoCamera({ ...cam, chaves: ch.slice(iCorte) }, duracao), tCorte = ch[iCorte].t;
    return (t) => (t < tCorte ? antes(t) : depois(t));
  }
  if (ch.length === 1) ch.push({ ...ch[0], t: Math.max(duracao, ch[0].t + 1) });
  const cp = new THREE.CatmullRomCurve3(ch.map((k) => new THREE.Vector3(...k.pos)), false, 'centripetal');
  const ca = new THREE.CatmullRomCurve3(ch.map((k) => new THREE.Vector3(...k.alvo)), false, 'centripetal');
  const t0 = ch[0].t, t1 = ch[ch.length - 1].t;
  // fluido: a posição no caminho é uma curva contínua do tempo (sem degrau de velocidade ao passar por um ponto-chave)
  if (cam.fluido) {
    const n = ch.length, us = ch.map((_, i) => i / (n - 1));
    const ms = ch.map((_, i) => (i === 0 ? (us[1] - us[0]) / (ch[1].t - ch[0].t) : i === n - 1 ? (us[n - 1] - us[n - 2]) / (ch[n - 1].t - ch[n - 2].t) : (us[i + 1] - us[i - 1]) / (ch[i + 1].t - ch[i - 1].t)));
    return (t) => {
      const tc = Math.min(t1, Math.max(t0, t));
      let i = 0; while (i < n - 2 && tc > ch[i + 1].t) i++;
      const h = ch[i + 1].t - ch[i].t, x = (tc - ch[i].t) / h, x2 = x * x, x3 = x2 * x;
      const u = (2 * x3 - 3 * x2 + 1) * us[i] + (x3 - 2 * x2 + x) * h * ms[i] + (-2 * x3 + 3 * x2) * us[i + 1] + (x3 - x2) * h * ms[i + 1];
      return { pos: cp.getPoint(u), alvo: ca.getPoint(u) };
    };
  }
  return (t) => {
    const tt = t0 + (t1 - t0) * suave(Math.min(1, Math.max(0, (t - t0) / (t1 - t0))));
    let i = 0; while (i < ch.length - 2 && tt > ch[i + 1].t) i++;
    const f = Math.min(1, Math.max(0, (tt - ch[i].t) / (ch[i + 1].t - ch[i].t)));
    const u = (i + f) / (ch.length - 1);
    return { pos: cp.getPoint(u), alvo: ca.getPoint(u) };
  };
}
