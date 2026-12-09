// Boneco articulado com personalidade: joelho e cotovelo, farda ou roupa de sertanejo, rosto de caricatura, chapéus e
// armas. Peça pintada de branco pega a cor da instância (farda, calça, pele); as outras guardam a cor própria (botão,
// gola, cinto, olho, bigode), pelo atributo "fixo". Exércitos, batalha e povo usam todos o mesmo elenco.
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

const B = '#ffffff';
const pintar = (g, cor = B) => {
  g = g.index ? g.toNonIndexed() : g;
  const c = new THREE.Color(cor), n = g.attributes.position.count, a = new Float32Array(n * 3), f = new Float32Array(n).fill(cor === B ? 0 : 1);
  for (let i = 0; i < n; i++) { a[i * 3] = c.r; a[i * 3 + 1] = c.g; a[i * 3 + 2] = c.b; }
  g.setAttribute('color', new THREE.BufferAttribute(a, 3)); g.setAttribute('fixo', new THREE.BufferAttribute(f, 1)); g.deleteAttribute('uv');
  return g;
};
const juntar = (lista) => mergeGeometries(lista);
const esfera = (r, x, y, z, cor, sx = 1, sy = 1, sz = 1, seg = 8) => { const g = new THREE.SphereGeometry(r, seg, Math.max(4, seg - 2)); g.scale(sx, sy, sz); g.translate(x, y, z); return pintar(g, cor); };
const capsula = (r, comp, x, y, z, cor, rx = 0, rz = 0) => { const g = new THREE.CapsuleGeometry(r, comp, 2, 8); if (rx) g.rotateX(rx); if (rz) g.rotateZ(rz); g.translate(x, y, z); return pintar(g, cor); };
const cilindro = (rt, rb, h, x, y, z, cor, seg = 9, rx = 0, rz = 0) => { const g = new THREE.CylinderGeometry(rt, rb, h, seg); if (rx) g.rotateX(rx); if (rz) g.rotateZ(rz); g.translate(x, y, z); return pintar(g, cor); };
const caixa = (w, h, d, x, y, z, cor, rx = 0, ry = 0, rz = 0) => { const g = new THREE.BoxGeometry(w, h, d); if (rx) g.rotateX(rx); if (ry) g.rotateY(ry); if (rz) g.rotateZ(rz); g.translate(x, y, z); return pintar(g, cor); };

// alturas das juntas (boneco de ~0,74 com o chapéu)
export const QUADRIL = 0.27, JOELHO = 0.14, OMBRO = 0.47, OX = 0.112, COTOVELO = 0.355, MAO = 0.235;
const Y_CAB = 0.59;
const ESC = '#17110b', COURO = '#5a3a20', COURO_E = '#37220f', GOLA = '#7a2a22', OCRE = '#b7862f', LATAO = '#e6c25a', PANO_CLARO = '#e4dcc4', CANO = '#26262b', MADEIRA = '#6e4522', ACO = '#d9dbd6';

// meia-lua do bicorne: a metade de cima de um disco achatado, com as pontas caídas dos lados (de frente, o chapéu de Napoleão)
function meiaLua(e = 1) {
  const g = new THREE.SphereGeometry(0.2, 18, 12), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) { const x = p.getX(i) * 0.98 * e, y = Math.max(0, p.getY(i)) * 0.5, z = p.getZ(i) * 0.2; p.setXYZ(i, x, y - 1.2 * x * x + 0.03, z); }
  g.translate(0, Y_CAB + 0.075, 0); g.computeVertexNormals(); return pintar(g);
}
function pecas() {
  const coxa = (x) => capsula(0.044, 0.085, x, (QUADRIL + JOELHO) / 2, 0, B);
  // canela de soldado: calça, polaina clara e bota; de sertanejo: calça dobrada, canela de pele e alpercata
  const canelaBota = (x) => juntar([capsula(0.037, 0.03, x, JOELHO - 0.03, 0, B), cilindro(0.04, 0.038, 0.08, x, 0.055, 0, PANO_CLARO), esfera(0.042, x, 0.024, 0.024, ESC, 1, 0.62, 1.55, 8)]);
  const canelaAlper = (x) => juntar([capsula(0.037, 0.045, x, JOELHO - 0.035, 0, B), cilindro(0.028, 0.026, 0.05, x, 0.04, 0, '#8d5d3f'), esfera(0.04, x, 0.016, 0.024, COURO, 1, 0.34, 1.6, 8), caixa(0.05, 0.008, 0.012, x, 0.038, 0.018, COURO_E)]);
  const canelaMeia = (x) => juntar([capsula(0.033, 0.03, x, JOELHO - 0.03, 0, B), cilindro(0.036, 0.034, 0.08, x, 0.055, 0, '#f4efe2'), esfera(0.04, x, 0.022, 0.022, ESC, 1, 0.6, 1.5, 8)]);
  const braco = (x) => capsula(0.033, 0.07, x, (OMBRO + COTOVELO) / 2, 0, B);
  const anteFarda = (x) => juntar([capsula(0.029, 0.08, x, (COTOVELO + MAO) / 2, 0, B), cilindro(0.034, 0.034, 0.03, x, MAO + 0.02, 0, GOLA)]);
  const anteCamisa = (x) => juntar([capsula(0.029, 0.08, x, (COTOVELO + MAO) / 2, 0, B), cilindro(0.033, 0.033, 0.012, x, MAO + 0.012, 0, COURO_E)]);
  const mao = (x) => juntar([esfera(0.031, x, MAO - 0.012, 0.004, B, 1, 1.1, 0.95, 7), esfera(0.012, x - Math.sign(x) * 0.024, MAO - 0.006, 0.014, B, 1, 1.3, 1, 5)]);

  // rosto: ovo, nariz grande, orelhas, olhos com pupila, sobrancelha pesada, cabelo atrás
  const olhos = (y = Y_CAB + 0.012, tam = 0.0165) => [
    esfera(tam, -0.031, y, 0.066, '#f4efe0', 1, 1.1, 0.55, 6), esfera(tam, 0.031, y, 0.066, '#f4efe0', 1, 1.1, 0.55, 6),
    esfera(tam * 0.58, -0.03, y, 0.076, '#120c07', 1, 1.1, 0.6, 5), esfera(tam * 0.58, 0.03, y, 0.076, '#120c07', 1, 1.1, 0.6, 5)];
  const sobr = (cor = ESC, ang = 0.28, y = Y_CAB + 0.036) => [caixa(0.038, 0.011, 0.012, -0.032, y, 0.072, cor, 0, 0, -ang), caixa(0.038, 0.011, 0.012, 0.032, y, 0.072, cor, 0, 0, ang)];
  const rosto = (nariz = 0.02, largura = 1, cabelo = ESC) => [
    esfera(0.082, 0, Y_CAB, 0, B, largura, 1.08, 0.98, 12), esfera(0.06, 0, Y_CAB - 0.04, 0.012, B, largura, 0.8, 0.9, 9),
    esfera(nariz, 0, Y_CAB - 0.006, 0.08, B, 0.9, 1.05, 1.15, 7), esfera(0.019, -0.083 * largura, Y_CAB - 0.002, 0, B, 0.55, 1, 0.9, 6), esfera(0.019, 0.083 * largura, Y_CAB - 0.002, 0, B, 0.55, 1, 0.9, 6),
    esfera(0.08, 0, Y_CAB + 0.022, -0.016, cabelo, largura * 1.02, 0.94, 0.96, 10)];
  const boca = (y = Y_CAB - 0.04, l = 1) => caixa(0.032 * l, 0.007, 0.01, 0, y, 0.07, '#4a1c14');
  const bigode = (cor = ESC, g = 1) => [esfera(0.032 * g, -0.021, Y_CAB - 0.03, 0.074, cor, 1.1, 0.42, 0.55, 6), esfera(0.032 * g, 0.021, Y_CAB - 0.03, 0.074, cor, 1.1, 0.42, 0.55, 6)];
  const barba = (cor = ESC, g = 1) => [esfera(0.07 * g, 0, Y_CAB - 0.06, 0.03, cor, 1.02, 0.86, 0.82, 8), ...bigode(cor)];
  const cabecas = {
    cab0: juntar([...rosto(0.021), ...olhos(), ...sobr(), boca()]),                                   // liso, nariz grande
    cab1: juntar([...rosto(0.019), ...olhos(), ...sobr(ESC, 0.34), ...bigode()]),                     // bigodão bravo
    cab2: juntar([...rosto(0.018, 1.04), ...olhos(), ...sobr(), ...barba()]),                         // barba cheia
    cab3: juntar([...rosto(0.02), ...olhos(Y_CAB + 0.01, 0.014), ...sobr('#b9b2a4', 0.1), esfera(0.05, 0, Y_CAB - 0.066, 0.045, '#c8c2b4', 1.0, 0.75, 0.7, 8), ...bigode('#c8c2b4', 0.9)]), // velho de cavanhaque branco
    cab6: juntar([...rosto(0.029, 1.06), ...olhos(Y_CAB + 0.012, 0.015), caixa(0.1, 0.016, 0.014, 0, Y_CAB + 0.04, 0.074, ESC), boca(Y_CAB - 0.045, 1.4)]),   // narigão, sobrancelha unida
    cab7: juntar([...rosto(0.022, 0.9), esfera(0.02, 0, Y_CAB - 0.016, 0.084, B, 0.8, 1.5, 1.1, 6), ...olhos(Y_CAB + 0.014, 0.013), ...sobr(ESC, 0.5), caixa(0.07, 0.008, 0.01, 0, Y_CAB - 0.04, 0.072, ESC)]),   // rosto fino, nariz comprido, bigode ralo
    cab8: juntar([...rosto(0.026, 1.12), esfera(0.03, -0.09, Y_CAB, 0, B, 0.5, 1.2, 1, 6), esfera(0.03, 0.09, Y_CAB, 0, B, 0.5, 1.2, 1, 6), ...olhos(Y_CAB + 0.008, 0.017), ...sobr('#3a2a1c', -0.2), boca(Y_CAB - 0.044, 0.8)]),   // orelhudo, cara redonda
    // mulher: rosto mais fino, sem barba, cabelo preso atrás
    cabMulher: juntar([...rosto(0.016, 0.92), ...olhos(Y_CAB + 0.012, 0.016), ...sobr('#2a1c12', 0.05, Y_CAB + 0.038), boca(Y_CAB - 0.04, 0.6), esfera(0.04, 0, Y_CAB + 0.01, -0.085, ESC, 1, 1, 0.8, 7)]),
    cab4: juntar([...rosto(0.023, 0.95), ...olhos(), ...sobr(ESC, 0.42), ...bigode(ESC, 1.3), boca(Y_CAB - 0.052)]), // bigode de pontas, cara de poucos amigos
    cab5: juntar([...rosto(0.016, 0.96), ...olhos(Y_CAB + 0.012, 0.02), ...sobr(ESC, -0.1), boca(Y_CAB - 0.04, 0.7)]), // moço de olho arregalado
    // Conselheiro: magro, olho fundo, barba comprida até o peito, cabelo comprido
    // Napoleão: rosto cheio, sem barba, mecha na testa. Ney: cabelo e costeletas ruivos
    cabNapoleao: juntar([...rosto(0.018, 1.04, '#2a1c12'), ...olhos(Y_CAB + 0.01, 0.016), ...sobr('#2a1c12', 0.12), boca(Y_CAB - 0.042, 0.8), esfera(0.03, 0.02, Y_CAB + 0.058, 0.066, '#2a1c12', 1.2, 0.6, 0.5, 6)]),
    cabRuivo: juntar([...rosto(0.02, 1, '#a8481c'), ...olhos(), ...sobr('#8a3a18', 0.26), boca(), esfera(0.026, -0.08, Y_CAB - 0.03, 0.022, '#a8481c', 0.6, 1.6, 1, 6), esfera(0.026, 0.08, Y_CAB - 0.03, 0.022, '#a8481c', 0.6, 1.6, 1, 6)]),
    // menina: cabeça maior em relação ao corpo, olho grande, duas tranças com fita na ponta
    cabMenina: (() => { const g = juntar([...rosto(0.014, 0.94), ...olhos(Y_CAB + 0.006, 0.021), ...sobr('#2a1c12', 0.04, Y_CAB + 0.038), boca(Y_CAB - 0.042, 0.55), capsula(0.024, 0.15, -0.078, Y_CAB - 0.1, -0.03, ESC), capsula(0.024, 0.15, 0.078, Y_CAB - 0.1, -0.03, ESC), esfera(0.03, -0.078, Y_CAB - 0.205, -0.03, '#a8291c', 1, 0.7, 1, 6), esfera(0.03, 0.078, Y_CAB - 0.205, -0.03, '#a8291c', 1, 0.7, 1, 6)]); g.translate(0, 0.5 - Y_CAB, 0); g.scale(1.2, 1.2, 1.2); g.translate(0, Y_CAB - 0.5, 0); return g; })(),
    cabProfeta: juntar([...rosto(0.021, 0.86), esfera(0.022, -0.05, Y_CAB - 0.03, 0.06, '#7a5038', 0.7, 1.2, 0.4, 6), esfera(0.022, 0.05, Y_CAB - 0.03, 0.06, '#7a5038', 0.7, 1.2, 0.4, 6), ...olhos(Y_CAB + 0.008, 0.014), ...sobr('#2a2018', 0.2), esfera(0.075, 0, Y_CAB - 0.105, 0.03, '#2e241a', 0.95, 1.7, 0.72, 9), ...bigode('#2e241a'), esfera(0.09, 0, Y_CAB - 0.04, -0.045, '#2e241a', 1.0, 1.5, 0.7, 9)]),
  };
  const fuzil = (ponta) => {
    const l = [cilindro(0.017, 0.022, 0.2, OX, COTOVELO + 0.02, 0.012, MADEIRA, 6), caixa(0.03, 0.05, 0.045, OX, COTOVELO + 0.13, 0.012, MADEIRA, 0.1), cilindro(0.014, 0.016, 0.24, OX, COTOVELO - 0.2, 0.012, MADEIRA, 6), cilindro(0.008, 0.008, 0.5, OX, COTOVELO - 0.27, 0.024, CANO, 6), caixa(0.012, 0.03, 0.04, OX + 0.014, COTOVELO - 0.03, 0.02, '#8f8f92')];
    if (ponta) l.push(cilindro(0.002, 0.007, 0.16, OX, COTOVELO - 0.6, 0.024, ACO, 4));
    return juntar(l);
  };
  return {
    coxaE: coxa(-0.056), coxaD: coxa(0.056),
    canelaBotaE: canelaBota(-0.056), canelaBotaD: canelaBota(0.056), canelaAlperE: canelaAlper(-0.056), canelaAlperD: canelaAlper(0.056), canelaMeiaE: canelaMeia(-0.056), canelaMeiaD: canelaMeia(0.056),
    bracoE: braco(-OX), bracoD: braco(OX), anteFardaE: anteFarda(-OX), anteFardaD: anteFarda(OX), anteCamisaE: anteCamisa(-OX), anteCamisaD: anteCamisa(OX), maoE: mao(-OX), maoD: mao(OX),
    ...cabecas,
    // farda: túnica de abas, gola vermelha, duas fileiras de botões, cinto largo, correia cruzada e cartucheiras
    troncoFarda: juntar([esfera(0.112, 0, 0.385, 0, B, 1.02, 1.0, 0.72, 11), cilindro(0.105, 0.128, 0.11, 0, 0.26, 0, B, 11), cilindro(0.05, 0.058, 0.03, 0, 0.495, 0, GOLA, 9),
      cilindro(0.1, 0.104, 0.028, 0, 0.312, 0, ESC, 11), caixa(0.036, 0.03, 0.012, 0, 0.312, 0.078, LATAO),
      ...[0.35, 0.385, 0.42, 0.455].flatMap((y) => [esfera(0.0075, -0.024, y, 0.08, LATAO, 1, 1, 0.5, 4), esfera(0.0075, 0.024, y, 0.08, LATAO, 1, 1, 0.5, 4)]),
      capsula(0.009, 0.25, 0, 0.395, 0.066, PANO_CLARO, 0, 0.62), caixa(0.045, 0.032, 0.022, -0.052, 0.293, 0.086, COURO_E), caixa(0.045, 0.032, 0.022, 0.052, 0.293, 0.086, COURO_E),
      esfera(0.034, -0.112, 0.468, 0, B, 1.12, 0.72, 1.05, 7), esfera(0.034, 0.112, 0.468, 0, B, 1.12, 0.72, 1.05, 7)]),
    // oficial: dragonas douradas, faixa no peito, sem mochila
    troncoOficial: juntar([esfera(0.112, 0, 0.385, 0, B, 1.02, 1.0, 0.72, 11), cilindro(0.105, 0.128, 0.11, 0, 0.26, 0, B, 11), cilindro(0.05, 0.058, 0.03, 0, 0.495, 0, LATAO, 9),
      cilindro(0.1, 0.104, 0.03, 0, 0.312, 0, '#a8291c', 11), ...[0.35, 0.385, 0.42, 0.455].map((y) => esfera(0.009, 0, y, 0.082, LATAO, 1, 1, 0.5, 4)),
      esfera(0.04, -0.112, 0.472, 0, LATAO, 1.2, 0.5, 1.15, 7), esfera(0.04, 0.112, 0.472, 0, LATAO, 1.2, 0.5, 1.15, 7)]),
    mochila: juntar([esfera(0.075, 0, 0.388, -0.098, B, 1.0, 1.02, 0.5, 9), caixa(0.1, 0.012, 0.052, 0, 0.385, -0.128, COURO_E), caixa(0.012, 0.03, 0.01, 0, 0.372, -0.14, LATAO), cilindro(0.028, 0.028, 0.175, 0, 0.462, -0.1, '#857c68', 7, 0, Math.PI / 2), cilindro(0.026, 0.026, 0.05, -0.122, 0.285, 0.015, '#6d7359', 8), caixa(0.05, 0.05, 0.03, 0.118, 0.29, 0.02, '#8a7758')]),
    // sertanejo: gibão de couro aberto sobre a camisa, lenço vermelho, cartucheira cruzada, faca no cinto
    troncoCouro: juntar([esfera(0.112, 0, 0.38, 0, B, 1.04, 1.04, 0.74, 10), cilindro(0.105, 0.12, 0.1, 0, 0.265, 0, B, 10),
      esfera(0.114, -0.062, 0.385, -0.008, COURO, 0.62, 1.05, 0.78, 8), esfera(0.114, 0.062, 0.385, -0.008, COURO, 0.62, 1.05, 0.78, 8),
      cilindro(0.052, 0.062, 0.035, 0, 0.495, 0, OCRE, 9), esfera(0.026, 0, 0.462, 0.058, OCRE, 1, 1.1, 0.5, 5),
      cilindro(0.104, 0.108, 0.024, 0, 0.306, 0, COURO_E, 10), capsula(0.012, 0.245, 0, 0.39, 0.074, COURO_E, 0, 0.66), ...[-0.06, -0.03, 0, 0.03, 0.06].map((d) => esfera(0.0085, d * 1.05, 0.39 + d * 1.22, 0.086, LATAO, 1, 1, 0.8, 4)),
      caixa(0.014, 0.12, 0.012, 0.085, 0.27, 0.058, '#cfc9b8', 0, 0, 0.12), caixa(0.02, 0.04, 0.02, 0.078, 0.332, 0.058, COURO_E, 0, 0, 0.12)]),
    // sertanejo de camisa, com bornal atravessado
    troncoCamisa: juntar([esfera(0.112, 0, 0.38, 0, B, 1.04, 1.04, 0.74, 10), cilindro(0.105, 0.128, 0.12, 0, 0.26, 0, B, 10), cilindro(0.05, 0.056, 0.024, 0, 0.495, 0, OCRE, 9),
      cilindro(0.104, 0.108, 0.018, 0, 0.312, 0, COURO_E, 10), capsula(0.008, 0.25, 0, 0.385, 0.072, '#7e5a34', 0, -0.68), caixa(0.07, 0.07, 0.034, -0.1, 0.27, 0.05, '#9c7a4a')]),
    // vestido de chita com avental e xale por cima dos ombros
    troncoSaia: juntar([esfera(0.1, 0, 0.385, 0, B, 0.98, 1.0, 0.72, 10), cilindro(0.1, 0.19, 0.34, 0, 0.16, 0, B, 12), esfera(0.122, 0, 0.44, -0.01, '#d8cbb0', 1.05, 0.55, 0.85, 9)]),
    // bata comprida azul de Conselheiro, com corda na cintura (magro)
    troncoBata: juntar([esfera(0.112, 0, 0.38, 0, B, 0.82, 1.08, 0.66, 10), cilindro(0.1, 0.17, 0.3, 0, 0.17, 0, B, 12), cilindro(0.1, 0.1, 0.016, 0, 0.312, 0, '#b9a97c', 9), capsula(0.007, 0.13, 0.03, 0.235, 0.098, '#b9a97c')]),
    // Cajamarca, 1532: couraça de aço sobre gibão; túnica inca (unku) com faixa de tocapu
    troncoCouraca: juntar([esfera(0.112, 0, 0.385, 0, B, 1.02, 1.0, 0.72, 11), cilindro(0.105, 0.135, 0.13, 0, 0.25, 0, B, 11), esfera(0.116, 0, 0.395, 0.012, ACO, 1.0, 0.96, 0.72, 10), cilindro(0.052, 0.058, 0.03, 0, 0.495, 0, ACO, 9), cilindro(0.102, 0.106, 0.02, 0, 0.312, 0, COURO_E, 11), esfera(0.04, -0.112, 0.47, 0, ACO, 1.15, 0.7, 1.05, 7), esfera(0.04, 0.112, 0.47, 0, ACO, 1.15, 0.7, 1.05, 7)]),
    troncoUnku: juntar([esfera(0.112, 0, 0.38, 0, B, 1.02, 1.04, 0.74, 10), cilindro(0.108, 0.155, 0.27, 0, 0.21, 0, B, 11), cilindro(0.118, 0.122, 0.05, 0, 0.3, 0, '#2a2018', 12),
      ...[-0.09, -0.054, -0.018, 0.018, 0.054, 0.09].map((x, i) => caixa(0.034, 0.034, 0.012, x, 0.3, 0.11 - Math.abs(x) * 0.28, i % 2 ? '#c9a23a' : '#a8291c'))]),
    // 1815: casaca curta com peito de cor, correias brancas cruzadas e barriga de calça clara
    troncoCasaca: juntar([esfera(0.112, 0, 0.385, 0, B, 1.02, 1.0, 0.72, 11), cilindro(0.1, 0.112, 0.08, 0, 0.285, 0, B, 11), cilindro(0.05, 0.058, 0.03, 0, 0.495, 0, GOLA, 9), caixa(0.075, 0.17, 0.016, 0, 0.395, 0.08, PANO_CLARO),
      capsula(0.011, 0.26, 0, 0.392, 0.082, '#f0ead8', 0, 0.62), capsula(0.011, 0.26, 0, 0.392, 0.082, '#f0ead8', 0, -0.62), caixa(0.03, 0.03, 0.012, 0, 0.392, 0.092, LATAO),
      esfera(0.036, -0.112, 0.468, 0, GOLA, 1.15, 0.6, 1.05, 7), esfera(0.036, 0.112, 0.468, 0, GOLA, 1.15, 0.6, 1.05, 7), caixa(0.05, 0.2, 0.02, -0.05, 0.2, -0.08, B), caixa(0.05, 0.2, 0.02, 0.05, 0.2, -0.08, B)]),
    // criança de escola: blusa, gola branca, saia até o joelho com barra de tocapu; mochila escolar com alças
    troncoUniforme: juntar([esfera(0.1, 0, 0.385, 0, B, 0.92, 1.0, 0.7, 10), cilindro(0.046, 0.054, 0.03, 0, 0.495, 0, '#f4efe2', 9), cilindro(0.09, 0.16, 0.18, 0, 0.225, 0, '#27304e', 12), cilindro(0.091, 0.095, 0.022, 0, 0.318, 0, '#1a2036', 12),
      ...[-0.11, -0.066, -0.022, 0.022, 0.066, 0.11].map((x, i) => caixa(0.04, 0.036, 0.012, x, 0.17, 0.152 - Math.abs(x) * 0.42, i % 2 ? '#c9a23a' : '#a8291c'))]),
    mochilaEscolar: juntar([esfera(0.082, 0, 0.385, -0.112, B, 1.0, 1.25, 0.58, 10), esfera(0.052, 0, 0.335, -0.152, B, 1.05, 0.75, 0.5, 8), caixa(0.1, 0.008, 0.01, 0, 0.42, -0.156, ESC), capsula(0.0105, 0.13, -0.06, 0.41, 0.07, B), capsula(0.0105, 0.13, 0.06, 0.41, 0.07, B), caixa(0.03, 0.03, 0.02, 0, 0.48, -0.09, ESC)]),
    // capote de campanha: abas até a canela, gola, abotoado na frente, costura atrás
    troncoCapote: juntar([esfera(0.114, 0, 0.385, 0, B, 1.04, 1.02, 0.76, 11), cilindro(0.108, 0.138, 0.26, 0, 0.225, 0, B, 12), cilindro(0.058, 0.066, 0.05, 0, 0.495, 0, B, 9), esfera(0.04, -0.114, 0.468, 0, B, 1.15, 0.72, 1.05, 7), esfera(0.04, 0.114, 0.468, 0, B, 1.15, 0.72, 1.05, 7),
      caixa(0.018, 0.34, 0.012, 0, 0.3, 0.1, '#17110b'), ...[0.34, 0.39, 0.44].flatMap((y) => [esfera(0.008, -0.03, y, 0.083, LATAO, 1, 1, 0.5, 4), esfera(0.008, 0.03, y, 0.083, LATAO, 1, 1, 0.5, 4)]), caixa(0.012, 0.15, 0.01, 0, 0.17, -0.126, '#17110b')]),
    // mochila de 1815 vista de perto: caixa de couro, capote enrolado em cima, correias nos ombros, marmita e sabre curto do lado
    mochilaLona: juntar([caixa(0.17, 0.15, 0.06, 0, 0.385, -0.105, B), caixa(0.178, 0.018, 0.066, 0, 0.42, -0.105, COURO_E), caixa(0.178, 0.018, 0.066, 0, 0.35, -0.105, COURO_E), cilindro(0.033, 0.033, 0.19, 0, 0.482, -0.098, '#857c68', 8, 0, Math.PI / 2), capsula(0.009, 0.15, -0.07, 0.42, 0.076, '#f0ead8'), capsula(0.009, 0.15, 0.07, 0.42, 0.076, '#f0ead8'), cilindro(0.026, 0.026, 0.05, -0.122, 0.285, 0.015, '#6d7359', 8), caixa(0.018, 0.2, 0.024, 0.122, 0.22, -0.03, COURO_E, 0, 0, -0.1)]),
    // chapéus (o branco pega a cor da instância)
    morriao: (() => { const g = new THREE.SphereGeometry(0.17, 16, 7); g.scale(1, 0.1, 1.28); const p = g.attributes.position; for (let i = 0; i < p.count; i++) { const z = p.getZ(i) / 0.218; p.setY(i, p.getY(i) + z * z * 0.09); } g.translate(0, Y_CAB + 0.066, 0); g.computeVertexNormals(); return juntar([pintar(g, ACO), esfera(0.086, 0, Y_CAB + 0.082, 0, ACO, 1, 0.92, 1.08, 10), caixa(0.012, 0.075, 0.17, 0, Y_CAB + 0.17, 0, ACO)]); })(),
    llautu: juntar([cilindro(0.086, 0.086, 0.03, 0, Y_CAB + 0.05, 0, B, 11), esfera(0.08, 0, Y_CAB + 0.03, -0.012, ESC, 1, 0.9, 1, 9), caixa(0.05, 0.05, 0.012, 0, Y_CAB + 0.02, 0.088, '#b5281c')]),
    mascapaicha: juntar([cilindro(0.088, 0.088, 0.036, 0, Y_CAB + 0.05, 0, '#c9a23a', 11), esfera(0.08, 0, Y_CAB + 0.03, -0.012, ESC, 1, 0.9, 1, 9), caixa(0.1, 0.075, 0.014, 0, Y_CAB - 0.015, 0.09, '#b5281c'), caixa(0.016, 0.1, 0.016, 0, Y_CAB + 0.115, 0.05, '#f1cf5e')]),
    shako: juntar([cilindro(0.09, 0.08, 0.13, 0, Y_CAB + 0.115, -0.004, B, 11), esfera(0.08, 0, Y_CAB + 0.058, 0.06, ESC, 1, 0.12, 0.8, 7), caixa(0.05, 0.06, 0.012, 0, Y_CAB + 0.115, 0.088, LATAO), esfera(0.018, 0, Y_CAB + 0.2, 0.05, PANO_CLARO, 0.8, 1.6, 0.8, 6)]),
    ursa: juntar([esfera(0.1, 0, Y_CAB + 0.13, -0.004, B, 1, 1.5, 1, 11), esfera(0.012, 0.09, Y_CAB + 0.17, 0.02, '#a8291c', 1, 3.4, 1, 5)]),
    capaceteCrina: juntar([esfera(0.09, 0, Y_CAB + 0.08, 0, ACO, 1, 0.92, 1.05, 10), caixa(0.02, 0.05, 0.17, 0, Y_CAB + 0.17, -0.01, LATAO), esfera(0.03, 0, Y_CAB + 0.11, -0.13, ESC, 0.6, 2.3, 0.7, 6), esfera(0.08, 0, Y_CAB + 0.055, 0.06, ACO, 1, 0.13, 0.8, 7)]),
    bicorne: juntar([meiaLua(), esfera(0.086, 0, Y_CAB + 0.06, 0, ESC, 1, 0.6, 1, 8), esfera(0.018, 0.07, Y_CAB + 0.14, 0.04, '#a8291c', 1, 1, 0.5, 5)]),
    bicorneFrente: (() => { const g = meiaLua(); g.translate(0, -Y_CAB, 0); g.rotateY(Math.PI / 2); g.translate(0, Y_CAB, 0); return juntar([g, esfera(0.086, 0, Y_CAB + 0.06, 0, ESC, 1, 0.6, 1, 8)]); })(),
    bicorneMarechal: juntar([meiaLua(1.04), esfera(0.086, 0, Y_CAB + 0.06, 0, ESC, 1, 0.6, 1, 8), esfera(0.012, 0, Y_CAB + 0.2, 0, '#f4efe2', 15, 1.2, 1.6, 6), caixa(0.012, 0.09, 0.012, 0.07, Y_CAB + 0.12, 0.05, LATAO)]),
    quepe: juntar([cilindro(0.08, 0.087, 0.085, 0, Y_CAB + 0.098, -0.008, B, 11, -0.14), esfera(0.08, 0, Y_CAB + 0.062, 0.06, ESC, 1, 0.14, 0.82, 7), cilindro(0.088, 0.088, 0.02, 0, Y_CAB + 0.058, 0, OCRE, 11), esfera(0.013, 0, Y_CAB + 0.092, 0.08, LATAO, 1, 1, 0.4, 5)]),
    quepeOficial: juntar([cilindro(0.083, 0.087, 0.095, 0, Y_CAB + 0.104, -0.01, B, 11, -0.16), esfera(0.08, 0, Y_CAB + 0.062, 0.06, ESC, 1, 0.14, 0.82, 7), cilindro(0.09, 0.09, 0.028, 0, Y_CAB + 0.06, 0, LATAO, 11), cilindro(0.082, 0.082, 0.008, 0, Y_CAB + 0.15, -0.016, LATAO, 11)]),
    // chapéu de couro de vaqueiro: aba larga virada para cima na frente, estrela costurada
    couro: (() => {
      const g = new THREE.SphereGeometry(0.178, 18, 8); g.scale(1, 0.08, 1);
      const p = g.attributes.position;
      for (let i = 0; i < p.count; i++) { const x = p.getX(i), z = p.getZ(i), d = Math.hypot(x, z) / 0.178; p.setY(i, p.getY(i) + d * d * (0.05 * Math.max(0, z / 0.178) + 0.018 * Math.max(0, -z / 0.178) - 0.012 * (x * x) / (0.178 * 0.178))); }
      g.translate(0, Y_CAB + 0.056, 0); g.computeVertexNormals();
      return juntar([pintar(g), esfera(0.09, 0, Y_CAB + 0.082, 0, B, 1, 0.82, 1.02, 10), cilindro(0.091, 0.091, 0.016, 0, Y_CAB + 0.07, 0, COURO_E, 11), esfera(0.022, 0, Y_CAB + 0.105, 0.143, LATAO, 1, 1, 0.3, 5), capsula(0.004, 0.12, 0, Y_CAB - 0.03, 0.05, COURO_E, 0, Math.PI / 2 * 0.04)]);
    })(),
    palha: juntar([esfera(0.2, 0, Y_CAB + 0.058, 0, B, 1, 0.075, 1, 14), esfera(0.086, 0, Y_CAB + 0.08, 0, B, 1, 0.78, 1, 9), cilindro(0.088, 0.088, 0.012, 0, Y_CAB + 0.074, 0, '#4a2a16', 10)]),
    xale: juntar([esfera(0.094, 0, Y_CAB + 0.02, -0.01, B, 1.05, 1.0, 1.05, 10), cilindro(0.06, 0.13, 0.16, 0, Y_CAB - 0.1, -0.03, B, 10), esfera(0.03, 0, Y_CAB - 0.02, -0.1, B, 0.9, 1.6, 0.7, 6)]),
    lenco: juntar([esfera(0.088, 0, Y_CAB + 0.03, -0.01, B, 1, 0.9, 1, 9), esfera(0.026, 0.02, Y_CAB + 0.012, -0.095, B, 0.8, 1.2, 0.7, 5), esfera(0.018, 0.03, Y_CAB - 0.03, -0.1, B, 0.7, 1.5, 0.6, 5)]),
    semChapeu: esfera(0.001, 0, Y_CAB, 0, B, 1, 1, 1, 4),
    // armas, presas ao antebraço direito: com o antebraço na horizontal, a coronha encosta no ombro
    fuzil: fuzil(false), fuzilBaioneta: fuzil(true),
    trabuco: juntar([cilindro(0.016, 0.022, 0.15, OX, COTOVELO + 0.01, 0.012, MADEIRA, 6), cilindro(0.015, 0.012, 0.11, OX, COTOVELO - 0.11, 0.015, MADEIRA, 6), cilindro(0.011, 0.011, 0.22, OX, COTOVELO - 0.2, 0.02, '#4c4034', 6), cilindro(0.03, 0.011, 0.06, OX, COTOVELO - 0.33, 0.02, '#a58f54', 7)]),
    facao: juntar([caixa(0.012, 0.32, 0.038, OX, MAO - 0.018, 0.16, ACO, Math.PI / 2 - 0.08), caixa(0.02, 0.09, 0.03, OX, MAO - 0.012, 0.018, COURO_E, Math.PI / 2 - 0.08)]),
    foice: (() => { const c = new THREE.TorusGeometry(0.12, 0.016, 4, 14, Math.PI * 1.1); c.scale(1, 0.8, 0.6); c.rotateY(Math.PI / 2); c.translate(0, 0, 0.1); c.rotateX(Math.PI / 2 - 0.1); c.translate(OX, MAO + 0.3, 0.13); return juntar([cilindro(0.012, 0.014, 0.7, OX, MAO + 0.12, 0.02, '#6a4524', 6, 0.1), pintar(c, '#6f6e6a')]); })(),
    // cruz alta da procissão: em pé na pose de cajado
    cruzAlta: (() => { const a = new THREE.CylinderGeometry(0.02, 0.022, 1.9, 6); a.translate(0, 0.55, 0); a.rotateX(1.25); a.translate(OX, MAO, 0.014); const t = new THREE.BoxGeometry(0.62, 0.05, 0.05); t.translate(0, 1.18, 0); t.rotateX(1.25); t.translate(OX, MAO, 0.014); return juntar([pintar(a, '#6a4524'), pintar(t, '#6a4524')]); })(),
    sabre: juntar([caixa(0.007, 0.42, 0.022, OX, MAO - 0.02, 0.22, ACO, Math.PI / 2 - 0.1), cilindro(0.03, 0.03, 0.01, OX, MAO - 0.012, 0.012, LATAO, 8, Math.PI / 2 - 0.1), cilindro(0.01, 0.01, 0.05, OX, MAO - 0.012, -0.012, COURO_E, 5, Math.PI / 2 - 0.1)]),
    // arcabuz (longo, com pavio) e maça inca de cabeça de pedra em estrela
    arcabuz: juntar([cilindro(0.015, 0.022, 0.17, OX, COTOVELO + 0.01, 0.012, MADEIRA, 6), cilindro(0.012, 0.012, 0.42, OX, COTOVELO - 0.24, 0.016, CANO, 6), esfera(0.012, OX, COTOVELO + 0.02, 0.05, '#ff7a30', 1, 1, 1, 4)]),
    maca: juntar([caixa(0.015, 0.34, 0.015, OX, MAO - 0.02, 0.17, MADEIRA, Math.PI / 2 - 0.1), esfera(0.042, OX, MAO + 0.01, 0.34, '#8a8478', 1, 1, 1, 5)]),
    lanca: (() => { const g = new THREE.CylinderGeometry(0.008, 0.011, 1.9, 5); g.translate(0, 0.42, 0); g.rotateX(1.3); g.translate(OX, MAO, 0.014); const p = new THREE.ConeGeometry(0.02, 0.1, 5); p.translate(0, 1.4, 0); p.rotateX(1.3); p.translate(OX, MAO, 0.014); return juntar([pintar(g, MADEIRA), pintar(p, ACO)]); })(),
    // cajado: em pé quando o antebraço está na pose "bastao"
    bastao: (() => { const g = new THREE.CylinderGeometry(0.012, 0.015, 1.05, 6); g.translate(0, 0.14, 0); g.rotateX(1.25); g.translate(OX, MAO, 0.014); return pintar(g, '#6a4c28'); })(),
    arco: (() => { const g = new THREE.TorusGeometry(0.22, 0.008, 4, 14, Math.PI * 0.9); g.rotateZ(Math.PI / 2 + Math.PI * 0.05); g.translate(-OX - 0.12, MAO, 0.004); return pintar(g, '#5a3c20'); })(),
  };
}

// Elenco: lista de membros com {tronco, canela, ante, cabeca, chapeu, arma, mochila, cores:{roupa, calca, pele, chapeu, mochila}}.
export class Elenco {
  constructor(membros, { scene, matPadrao, sombra = true, nome = '?' }) {
    const geo = pecas();
    // registro para o verificador de sumiços (motor mundo ... --sumicos): quem está de pé em cada quadro e onde
    this.membros = membros; (globalThis.__figuras ||= []).push({ tipo: 'elenco', nome, membros });
    const conta = {}, soma = (k) => { conta[k] = (conta[k] || 0) + 1; return conta[k] - 1; };
    for (const m of membros) {
      const canela = m.canela || 'canelaBota', ante = m.ante || 'anteFarda';
      m._p = { coxaE: soma('coxaE'), coxaD: soma('coxaD'), canE: soma(canela + 'E'), canD: soma(canela + 'D'), braE: soma('bracoE'), braD: soma('bracoD'), antE: soma(ante + 'E'), antD: soma(ante + 'D'), maoE: soma('maoE'), maoD: soma('maoD'), tronco: soma(m.tronco), cab: soma(m.cabeca), chap: soma(m.chapeu) };
      m._moch = typeof m.mochila === 'string' ? m.mochila : 'mochila';
      if (m.mochila) m._p.moch = soma(m._moch);
      if (m.arma) m._p.arma = soma(m.arma);
      m._can = canela; m._ant = ante;
    }
    const mat = matPadrao({ vertexColors: true });
    mat.onBeforeCompile = (sh) => {
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nattribute float fixo;').replace('#include <color_vertex>', `#include <color_vertex>
        vColor.xyz = mix(vColor.xyz, color.xyz, fixo);`);
    };
    this.malhas = {};
    for (const [k, n] of Object.entries(conta)) {
      const im = new THREE.InstancedMesh(geo[k], mat, n); im.castShadow = sombra; im.receiveShadow = true; im.frustumCulled = false; scene.add(im); this.malhas[k] = im;
    }
    const c = new THREE.Color(), pinta = (k, i, cor) => this.malhas[k].setColorAt(i, c.set(cor));
    for (const m of membros) {
      const p = m._p, co = m.cores;
      pinta('coxaE', p.coxaE, co.calca); pinta('coxaD', p.coxaD, co.calca); pinta(m._can + 'E', p.canE, co.calca); pinta(m._can + 'D', p.canD, co.calca);
      pinta('bracoE', p.braE, co.roupa); pinta('bracoD', p.braD, co.roupa); pinta(m._ant + 'E', p.antE, co.roupa); pinta(m._ant + 'D', p.antD, co.roupa);
      pinta('maoE', p.maoE, co.pele); pinta('maoD', p.maoD, co.pele); pinta(m.tronco, p.tronco, co.roupa); pinta(m.cabeca, p.cab, co.pele); pinta(m.chapeu, p.chap, co.chapeu);
      if (p.moch !== undefined) pinta(m._moch, p.moch, co.mochila || '#7a5c3a');
      if (p.arma !== undefined) pinta(m.arma, p.arma, B);
    }
    for (const im of Object.values(this.malhas)) if (im.instanceColor) im.instanceColor.needsUpdate = true;
    this.mS = new THREE.Matrix4(); this.mTr = new THREE.Matrix4(); this.a = new THREE.Matrix4(); this.b = new THREE.Matrix4(); this.c = new THREE.Matrix4(); this.d = new THREE.Matrix4();
    this.oculto = new THREE.Matrix4().makeScale(0, 0, 0);
  }
  _pivo(saida, base, x, y, ang) { this.a.makeTranslation(x, y, 0); this.b.makeRotationX(ang); this.c.makeTranslation(-x, -y, 0); return saida.copy(base).multiply(this.a).multiply(this.b).multiply(this.c); }
  // T: matriz do corpo. Pose: pE/pD quadril, jE/jD joelho (positivo dobra para trás), bE/bD ombro (negativo vai para a frente), cE/cD cotovelo, lean tronco.
  pose(m, T, { pE = 0, pD = 0, jE = 0, jD = 0, bE = 0, bD = 0, cE = 0, cD = 0, lean = 0, abre = 0 }) {
    const p = m._p, M = this.malhas, S = this.mS, Q = this.d;
    m._vis = 1; m._x = T.elements[12]; m._y = T.elements[13]; m._z = T.elements[14];
    this._pivo(Q, T, 0, QUADRIL, pE); M.coxaE.setMatrixAt(p.coxaE, Q); this._pivo(S, Q, 0, JOELHO, jE); M[m._can + 'E'].setMatrixAt(p.canE, S);
    this._pivo(Q, T, 0, QUADRIL, pD); M.coxaD.setMatrixAt(p.coxaD, Q); this._pivo(S, Q, 0, JOELHO, jD); M[m._can + 'D'].setMatrixAt(p.canD, S);
    const Tr = this._pivo(this.mTr, T, 0, QUADRIL, lean);
    M[m.tronco].setMatrixAt(p.tronco, Tr); if (p.moch !== undefined) M[m._moch].setMatrixAt(p.moch, Tr); M[m.cabeca].setMatrixAt(p.cab, Tr); M[m.chapeu].setMatrixAt(p.chap, Tr);
    this._pivo(Q, Tr, -OX, OMBRO, bE); M.bracoE.setMatrixAt(p.braE, Q); this._pivo(S, Q, -OX, COTOVELO, cE); M[m._ant + 'E'].setMatrixAt(p.antE, S); M.maoE.setMatrixAt(p.maoE, S);
    if (m.arma === 'arco') M.arco.setMatrixAt(p.arma, S);
    this._pivo(Q, Tr, OX, OMBRO, bD); M.bracoD.setMatrixAt(p.braD, Q); this._pivo(S, Q, OX, COTOVELO, cD); M[m._ant + 'D'].setMatrixAt(p.antD, S); M.maoD.setMatrixAt(p.maoD, S);
    if (m.arma && m.arma !== 'arco') M[m.arma].setMatrixAt(p.arma, S);
  }
  esconder(m) {
    const p = m._p, M = this.malhas, O = this.oculto;
    m._vis = 0;
    M.coxaE.setMatrixAt(p.coxaE, O); M.coxaD.setMatrixAt(p.coxaD, O); M[m._can + 'E'].setMatrixAt(p.canE, O); M[m._can + 'D'].setMatrixAt(p.canD, O);
    M[m.tronco].setMatrixAt(p.tronco, O); M[m.cabeca].setMatrixAt(p.cab, O); M[m.chapeu].setMatrixAt(p.chap, O); if (p.moch !== undefined) M[m._moch].setMatrixAt(p.moch, O);
    M.bracoE.setMatrixAt(p.braE, O); M.bracoD.setMatrixAt(p.braD, O); M[m._ant + 'E'].setMatrixAt(p.antE, O); M[m._ant + 'D'].setMatrixAt(p.antD, O); M.maoE.setMatrixAt(p.maoE, O); M.maoD.setMatrixAt(p.maoD, O);
    if (p.arma !== undefined) M[m.arma].setMatrixAt(p.arma, O);
  }
  fim() { for (const im of Object.values(this.malhas)) im.instanceMatrix.needsUpdate = true; }
}

// Sorteia a roupa de um membro a partir da definição do lado {tronco, chapeus, roupa, calca, pele, corChapeu, cabecas, canela, ante, mochila}.
const CABECAS = ['cab0', 'cab1', 'cab2', 'cab3', 'cab4', 'cab5', 'cab6', 'cab7', 'cab8'];
export function vestir(def, escolha) {
  const tronco = Array.isArray(def.tronco) ? escolha(def.tronco) : (def.tronco || 'troncoFarda');
  const farda = tronco === 'troncoFarda' || tronco === 'troncoOficial' || tronco === 'troncoCasaca' || tronco === 'troncoCouraca';
  if (tronco === 'troncoSaia') return { tronco, canela: 'canelaAlper', ante: 'anteCamisa', cabeca: 'cabMulher', chapeu: 'xale', mochila: false,
    cores: { roupa: escolha(def.vestido || ['#d9c6a0', '#c4a878', '#e6d7b6', '#b8956a', '#8c6a4a']), calca: escolha(def.pele), pele: escolha(def.pele), chapeu: escolha(def.xale || ['#ece2cc', '#d8cbb0', '#f2ead8', '#c8b898']), mochila: '#7a5c3a' } };
  return {
    tronco, canela: def.canela || (farda ? 'canelaBota' : 'canelaAlper'), ante: def.ante || (farda ? 'anteFarda' : 'anteCamisa'),
    cabeca: escolha(def.cabecas || CABECAS), chapeu: escolha(def.chapeus || [farda ? 'quepe' : 'couro']), mochila: def.mochila ?? tronco === 'troncoFarda',
    cores: { roupa: escolha(def.roupa), calca: escolha(def.calca), pele: escolha(def.pele), chapeu: escolha(def.corChapeu), mochila: escolha(def.corMochila || ['#7a5c3a', '#6b5236', '#8a6a44']) },
  };
}

export { pintar, esfera, capsula, cilindro, caixa, juntar };
