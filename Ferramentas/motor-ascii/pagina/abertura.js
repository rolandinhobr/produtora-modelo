// Abertura: de um texto impresso para o mundo. Página de livro → zoom na frase → zoom na palavra → cada letra numa
// caixa (uma célula ASCII gigante) → as caixas se colorem com o mundo e encolhem até o tamanho normal da grade.
// A primeira parte é desenhada em 2D a cada quadro; a segunda é o próprio filtro (pos.js), com a mesma geometria.
// Cada passagem tem a sua página e a sua palavra: a entrada usa "abertura" e a saída, "abertura.saida" (true repete a
// entrada; um objeto traz outra página e outra palavra). Antes da entrada pode vir o livro 3D em cima da mesa.
import * as THREE from 'three';
import { Folhas, PW, PH } from './livro.js';
import { palavraLapis } from './lapis.js';

const suave = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const lerp = (a, b, x) => a + (b - a) * x;
const sRGB = (hex) => { const n = parseInt(hex.slice(1), 16); return new THREE.Vector3((n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255); };

// a forma antiga da cena (a.texto, a.cabecalho) vira um espalho com a página à direita
function espalhoDe(a) {
  if (a.espalho) return a.espalho;
  return { esq: { blocos: [{ tipo: 'espaco', alto: 530 }, { tipo: 'vinheta' }] }, dir: { cabecalho: a.cabecalho || 'OS SERTÕES', topo: a.topo ?? 440, blocos: [{ tipo: 'texto', texto: a.texto }] } };
}

function passagem(a, cena, celula, folhas, tela, g, indice) {
  const [W, H] = cena._tamanho, esc = Math.min(W, H) / 1080;
  const T = { frase: a.frase ?? 2.0, palavra: a.palavra_t ?? 3.7, caixas: a.caixas ?? 4.5, cor: a.cor ?? 5.3, fim: a.fim ?? 7.8 };
  const palavra = Array.from(a.palavra || 'Canudos');
  const achado = folhas.achar(a.espalhoIndice ?? indice, a.lado ?? 'dir', palavra.join(''), a.fraseTexto);
  // palavra escrita a lápis: as letras e as caixas saem na cor e na letra do lápis
  const papel = folhas.papel, tinta = achado.alvo.cor || folhas.tinta;
  // fonte da palavra: a da própria linha (itálico, peso e família), dentro e fora das caixas
  const mFonte = achado.alvo.font.match(/^(.*?)([\d.]+)px\s+(.*)$/), estilo = mFonte ? mFonte[1] : '', fonte = a.fonte || (mFonte ? mFonte[3] : (achado.alvo.mao ? folhas.mao : folhas.fonte));
  const S0 = a.escala ?? Math.round((W / (palavra.length + 0.3)) / celula[0]);
  const cw = celula[0] * S0, ch = celula[1] * S0;
  // centro da célula 0 da grade em S0: precisa bater com o pos.js (âncora alinhada à grade normal)
  // número par de letras: o centro da palavra é a divisa entre duas caixas, a meia célula da célula central (igual ao pos.js)
  const ax = Math.floor(W * 0.5 / celula[0]) * celula[0] + (palavra.length % 2 === 0 ? 0 : celula[0] / 2), ay = H - (Math.floor(H * 0.5 / celula[1]) * celula[1] + celula[1] / 2);
  const tamFinal = ch * 0.62;   // corpo da letra na caixa (igual ao atlas)
  const e = a.espalhoIndice ?? indice, lado = a.lado ?? 'dir', dx = lado === 'esq' ? -PW : 0;

  const pal = palavra.join('');
  const { alvo, frase, segs } = achado;
  g.font = alvo.font;
  const corpo = alvo.tam, iPal = alvo.t.indexOf(pal), antesTok = alvo.t.slice(0, iPal), depoisTok = alvo.t.slice(iPal + pal.length);
  let xPal = alvo.x + g.measureText(antesTok).width, wPal = g.measureText(pal).width;
  if (alvo.lap) { const i0 = [...antesTok].length, a0 = alvo.lap.letras[i0], a1 = alvo.lap.letras[i0 + palavra.length - 1]; if (a0 && a1) { xPal = alvo.x - alvo.lap.margem + a0.x0; wPal = a1.x1 - a0.x0; } }
  let xLetra = palavra.map((_, i) => xPal + g.measureText(pal.slice(0, i)).width + g.measureText(palavra[i]).width / 2);
  // palavra a lápis: cada letra é um recorte da palavra composta, e é ela que anda até a caixa (a pontuação em volta fica na linha)
  // a mesma palavra, recomposta com o dobro de pixel: no zoom ela chega a mais de 2x em 4K. Mesmas letras e versões; o grão muda, mas ali a palavra ainda é pequena
  const lap = alvo.lap && folhas.lapis ? palavraLapis(folhas.lapis, alvo.t, alvo.tam, alvo.cor || '#bf2a1c', alvo.semL ?? 1, 11.2) : alvo.lap;
  if (lap && iPal < 0) throw new Error(`palavra "${pal}" não está inteira no token "${alvo.t}" do lápis`);
  // recorte com folga: as passadas do lápis deslocam a tinta para os lados da caixa da letra
  const folga = lap ? lap.alt * 0.04 : 0, recorte = (k) => { const l = lap.letras[k]; if (!l) return null; const c = document.createElement('canvas'), E = lap.cv.width / lap.w, x0 = l.x0 - folga; c.width = Math.max(1, Math.ceil((l.x1 - l.x0 + 2 * folga) * E)); c.height = lap.cv.height; c.getContext('2d').drawImage(lap.cv, -x0 * E, 0); return { cv: c, w: l.x1 - l.x0 + 2 * folga, x: alvo.x - lap.margem + x0 }; };
  const chars = [...alvo.t], pecasL = lap ? chars.map((_, k) => recorte(k)) : null, iPalC = [...alvo.t.slice(0, iPal)].length;
  if (lap) xLetra = palavra.map((_, i) => { const p = pecasL[iPalC + i]; return p ? p.x + p.w / 2 : alvo.x; });
  const s0 = segs[0], xFrase = s0.x0, wFrase = s0.x1 - s0.x0, yFrase = s0.y;
  // distância entre a linha de base e o meio da letra, em fração do corpo (para a letra não pular ao entrar na caixa)
  g.font = `${estilo}100px ${fonte}`; g.textBaseline = 'alphabetic'; const altBase = g.measureText('H').actualBoundingBoxAscent; g.textBaseline = 'middle'; const altMeio = g.measureText('H').actualBoundingBoxAscent; g.textBaseline = 'alphabetic';
  const meioParaBase = (altBase - altMeio) / 100; g.font = alvo.font;

  // grão de papel preso à tela (segura o detalhe quando o zoom é grande)
  const gc = document.createElement('canvas'); gc.width = gc.height = 512; const gg = gc.getContext('2d');
  let sem = 1897 + indice; const rnd = () => { sem = (sem * 16807) % 2147483647; return sem / 2147483647; };
  for (let i = 0; i < 16000; i++) { gg.fillStyle = rnd() < 0.5 ? `rgba(90,66,36,${rnd() * 0.05})` : `rgba(255,252,240,${rnd() * 0.05})`; gg.fillRect(rnd() * 512, rnd() * 512, 1 + rnd() * 2.4, 1 + rnd() * 2.4); }

  // --- câmera da página ---
  // z em px por unidade de página, na medida de 1080p; a escala acompanha a resolução, senão a prévia pequena vê o livro de mais perto
  const zIni = a.zIni !== undefined ? a.zIni * esc : (H / PH) * (a.zoomIni ?? 0.92), zFrase = Math.min((W * 0.72) / wFrase, (a.zFraseMax ?? 3.2) * esc), zPal = tamFinal / corpo;
  const cIni = a.cIni || [0, PH / 2], cFrase = [dx + xFrase + wFrase / 2, yFrase], cPal = [dx + xPal + wPal / 2, alvo.y];
  // um movimento só, sem parada: o livro chega andando (vIni), passa pela frase sem frear de todo e assenta na palavra
  const vIni = a.vIni ?? 1;
  const trilho = (v0, v1, v2) => {
    const t1 = T.frase, t2 = T.palavra, s1 = (v1 - v0) / t1, s2 = (v2 - v1) / (t2 - t1);
    const m0 = vIni * s1, m1 = s1 * s2 > 0 ? (2 * s1 * s2) / (s1 + s2) : 0;
    const herm = (u0, u1, y0, y1, d0, d1, u) => { const h = u1 - u0, x = (u - u0) / h, x2 = x * x, x3 = x2 * x; return (2 * x3 - 3 * x2 + 1) * y0 + (x3 - 2 * x2 + x) * h * d0 + (-2 * x3 + 3 * x2) * y1 + (x3 - x2) * h * d1; };
    return (u) => (u <= 0 ? v0 + m0 * u : u < t1 ? herm(0, t1, v0, v1, m0, m1, u) : u < t2 ? herm(t1, t2, v1, v2, m1, 0, u) : v2);
  };
  const tLz = trilho(Math.log(zIni), Math.log(zFrase), Math.log(zPal)), tCx = trilho(cIni[0], cFrase[0], cPal[0]), tCy = trilho(cIni[1], cFrase[1], cPal[1]);
  const pose = (u) => ({ z: Math.exp(tLz(u)), cx: tCx(u), cy: tCy(u) });

  const desenha = (u, tMarcas = 1e9) => {
    const { z, cx, cy } = pose(u);
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.fillStyle = '#100a05'; g.fillRect(0, 0, W, H);   // o que fica além da folha
    const sx = W / 2 + (0 - cx) * z, sy = H / 2 + (0 - cy) * z;
    const plano = suave((u - (T.palavra - 0.5)) / (T.caixas - (T.palavra - 0.5)));   // o papel fica liso na chegada à caixa
    g.drawImage(folhas.papelD, sx, sy, PW * z, PH * z); g.drawImage(folhas.papelE, sx - PW * z, sy, PW * z, PH * z);
    for (let k = 1; k <= 5; k++) { g.fillStyle = k % 2 ? '#cfc4a8' : '#b5a98c'; g.fillRect(sx + PW * z + (k - 1) * 3 * z, sy + k * 2 * z, 3 * z, PH * z - k * 2 * z); g.fillRect(sx - PW * z - k * 3 * z, sy + k * 2 * z, 3 * z, PH * z - k * 2 * z); }
    g.globalAlpha = 1 - plano; g.drawImage(gc, 0, 0, W, H); g.globalAlpha = 1;
    if (plano > 0) { g.globalAlpha = plano; g.fillStyle = papel; g.fillRect(0, 0, W, H); g.globalAlpha = 1; }
    // texto em volta some aos poucos; a frase fica um pouco mais; a palavra vira as letras grandes
    const emFrase = suave((u - T.frase * 0.55) / (T.frase * 0.45)), emPal = suave((u - T.frase * 1.05) / (T.palavra - T.frase * 1.05));
    const aFundo = (1 - emFrase * 0.72) * (1 - emPal), aFrase = 1 - suave((u - T.frase * 1.15) / (T.palavra - T.frase * 1.15));
    const naFrase = new Set(frase);
    g.setTransform(z, 0, 0, z, W / 2 + (-PW - cx) * z, H / 2 - cy * z);
    folhas.pintarTexto(g, e, 'esq', () => aFundo, lado === 'esq' ? (o) => o === alvo : null);
    if (aFundo > 0.01) folhas.pintarMarcas(g, e, 'esq', tMarcas, aFundo);
    g.setTransform(z, 0, 0, z, W / 2 - cx * z, H / 2 - cy * z);
    folhas.pintarTexto(g, e, 'dir', (o) => (naFrase.has(o) ? aFrase : aFundo), lado === 'dir' ? (o) => o === alvo : null);
    if (aFundo > 0.01) folhas.pintarMarcas(g, e, 'dir', tMarcas, aFundo);
    // o que sobra do token da palavra (pontuação), que acompanha a frase
    g.setTransform(z, 0, 0, z, W / 2 + (dx - cx) * z, H / 2 - cy * z);
    g.font = alvo.font; g.textAlign = 'left'; g.textBaseline = 'alphabetic'; g.fillStyle = tinta; g.globalAlpha = aFrase;
    if (lap) { g.imageSmoothingQuality = 'high'; chars.forEach((_, k) => { if (k >= iPalC && k < iPalC + palavra.length) return; const p = pecasL[k]; if (p) g.drawImage(p.cv, p.x, alvo.y - lap.asc, p.w, lap.h); }); }
    else { if (antesTok) g.fillText(antesTok, alvo.x, alvo.y); if (depoisTok) g.fillText(depoisTok, xPal + wPal, alvo.y); }
    g.globalAlpha = 1;
    // a palavra: as letras se abrem até o espaçamento das caixas e as caixas se desenham
    g.setTransform(1, 0, 0, 1, 0, 0);
    const abre = suave((u - T.palavra + 0.15) / (T.caixas - T.palavra + 0.15));
    g.fillStyle = tinta; g.textAlign = 'center'; g.textBaseline = 'alphabetic';
    const tamAgora = tamFinal * (z / zPal);
    g.font = `${estilo}${tamAgora}px ${fonte}`;
    palavra.forEach((l, i) => {
      // linha de base da linha do texto até a linha de base que centra a letra na caixa (igual ao atlas)
      const xNaLinha = W / 2 + (dx + xLetra[i] - cx) * z, yNaLinha = H / 2 + (alvo.y - cy) * z;
      const xCaixa = ax + (i - (palavra.length - 1) / 2) * cw, yCaixa = ay + ch * 0.02 + meioParaBase * tamAgora;
      if (lap) { const p = pecasL[iPalC + i]; if (!p) return; const yb = lerp(yNaLinha, ay + lap.alt * 0.5 * z, abre), xc = lerp(xNaLinha, xCaixa, abre); g.imageSmoothingQuality = 'high'; g.drawImage(p.cv, xc - p.w * z / 2, yb - lap.asc * z, p.w * z, lap.h * z); return; }
      g.fillText(l, lerp(xNaLinha, xCaixa, abre), lerp(yNaLinha, yCaixa, abre));
    });
    if (abre > 0) {
      g.strokeStyle = tinta; g.lineWidth = 2 * esc; g.globalAlpha = abre;
      const n = palavra.length, fr = abre;
      for (let i = 0; i <= n; i++) { const x = ax + (i - n / 2) * cw; g.beginPath(); g.moveTo(x, ay - ch / 2 * fr); g.lineTo(x, ay + ch / 2 * fr); g.stroke(); }
      for (const s of [-1, 1]) { const yy = ay + s * ch / 2; g.beginPath(); g.moveTo(ax - n / 2 * cw * fr, yy); g.lineTo(ax + n / 2 * cw * fr, yy); g.stroke(); }
      g.globalAlpha = 1;
    }
    tela.needsUpdate = true;
  };

  // --- atlas das letras da palavra, igual ao desenho 2D ---
  const AW = 256 * Math.max(1, Math.round(esc)), AH = Math.round(AW * celula[1] / celula[0]);
  const ac = document.createElement('canvas'); ac.width = AW * palavra.length; ac.height = AH; const ag = ac.getContext('2d');
  ag.fillStyle = '#000'; ag.fillRect(0, 0, ac.width, ac.height); ag.fillStyle = '#fff'; ag.textAlign = 'center'; ag.textBaseline = 'middle'; ag.font = `${estilo}${AH * 0.62}px ${fonte}`;
  if (lap) {     // o mesmo recorte a lápis, em branco, no corpo da letra impressa
    const k = (AH * 0.62 * 0.8) / lap.alt;     // a mesma altura que a letra tem no 2D quando chega à caixa
    palavra.forEach((_, i) => { const p = pecasL[iPalC + i]; if (!p) return; const t = document.createElement('canvas'); t.width = Math.max(1, Math.ceil(p.w * k)); t.height = Math.max(1, Math.ceil(lap.h * k)); const tg = t.getContext('2d'); tg.drawImage(p.cv, 0, 0, t.width, t.height); tg.globalCompositeOperation = 'source-in'; tg.fillStyle = '#fff'; tg.fillRect(0, 0, t.width, t.height); ag.drawImage(t, i * AW + AW / 2 - t.width / 2, AH * 0.52 + lap.alt * 0.5 * k - lap.asc * k); });
  } else palavra.forEach((l, i) => ag.fillText(l, i * AW + AW / 2, AH * 0.52));
  const tPal = new THREE.CanvasTexture(ac); tPal.colorSpace = THREE.NoColorSpace; tPal.generateMipmaps = true; tPal.minFilter = THREE.LinearMipmapLinearFilter; tPal.magFilter = THREE.LinearFilter;

  return {
    T, Tc: T.caixas, desenha, pose, tPal, nPal: palavra.length, papel: sRGB(papel), tinta: sRGB(tinta),
    grade: (u) => {
      const cor = suave((u - T.caixas) / (T.cor - T.caixas));
      const x = suave((u - (T.cor - 0.25)) / (T.fim - (T.cor - 0.25)));
      return { S: Math.exp(lerp(Math.log(S0), 0, x)), cor };
    },
  };
}

export async function construirAbertura(a, cena, celula, folhasExternas = null) {
  const [W, H] = cena._tamanho;
  const cv = document.createElement('canvas'); cv.width = W; cv.height = H; const g = cv.getContext('2d');
  const tela = new THREE.CanvasTexture(cv); tela.colorSpace = THREE.NoColorSpace; tela.minFilter = tela.magFilter = THREE.LinearFilter; tela.generateMipmaps = false;
  const cenaQ = new THREE.Scene(), camQ = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  cenaQ.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ uniforms: { t: { value: tela } }, vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }', fragmentShader: 'uniform sampler2D t; varying vec2 vUv; void main(){ gl_FragColor = vec4(texture2D(t, vUv).rgb, 1.0); }' })));

  // as páginas: as do livro da cena, ou um espalho só para a entrada e outro para a saída
  const saidaDef = a.saida && a.saida !== true ? a.saida : null;
  let folhas = folhasExternas;
  if (!folhas || a.espalho || a.texto) {
    folhas = new Folhas({ ...(cena.livro || {}), espalhos: [espalhoDe(a), ...(saidaDef ? [espalhoDe(saidaDef)] : [])], marcas: a.marcas || cena.livro?.marcas });
    await folhas.carregar();
  }
  const ent = passagem({ ...a, espalhoIndice: a.espalhoIndice ?? 0 }, cena, celula, folhas, tela, g, 0);
  const sai = saidaDef ? passagem({ ...a, ...saidaDef, espalhoIndice: saidaDef.espalhoIndice ?? (folhas === folhasExternas ? a.espalhoIndice ?? 0 : 1) }, cena, celula, folhas, tela, g, 1) : a.saida ? ent : null;
  const dur = cena.duracao, P = a.prelude ?? 0, Q = a.poslude ?? 0;
  const T = ent.T, TS = sai ? sai.T : null;
  // tempo da passagem: no começo cresce; com saída, no fim decresce (mesmo caminho ao contrário)
  const naSaida = (t) => sai && t > dur - Q - TS.fim;
  return {
    P, cenaQ, camQ, tela, folhas, ent, sai,
    qual: (t) => (naSaida(t) ? sai : ent),
    u: (t) => {
      if (t < P) return null;
      if (t - P < T.fim) return t - P;
      if (naSaida(t)) return dur - Q - t;
      return null;
    },
    // o mundo só começa a andar perto de ser revelado
    tMundo: (t) => {
      const base = (x) => Math.max(0, x - P - (T.fim - (a.adiantaMundo ?? 1.0)));
      if (!sai || t <= dur - Q - TS.fim) return base(t);
      // na saída o mundo desacelera até parar (com as caixas grandes, movimento vira troca brusca de cor)
      const d = a.freia ?? 1.4, x = Math.min(t - (dur - Q - TS.fim), d);
      return base(dur - Q - TS.fim) + x - x * x / (2 * d);
    },
  };
}
