// Pós-processamento: tilt-shift (faixa nítida no meio) e passe ASCII (cor média por célula + glifo por brilho).
// Entra uma textura em luz linear; sai na tela em sRGB.
import * as THREE from 'three';
import { comHash } from './hash.js';

const VERT = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;
const NEUTRO = `vec3 neutro(vec3 c){
  const float ini = 0.76, desat = 0.15;
  float x = min(c.r, min(c.g, c.b)); float off = x < 0.08 ? x - 6.25 * x * x : 0.04; c -= off;
  float pico = max(c.r, max(c.g, c.b)); if (pico < ini) return c;
  float d = 1.0 - ini; float novo = 1.0 - d * d / (pico + d - ini); c *= novo / pico;
  float g = 1.0 - 1.0 / (desat * (pico - novo) + 1.0); return mix(c, vec3(novo), g); }`;
const SRGB = `vec3 paraSRGB(vec3 c){ c = max(c, 0.0); return mix(c*12.92, 1.055*pow(c, vec3(1.0/2.4)) - 0.055, step(0.0031308, c)); }`;

const BORRA = `
uniform sampler2D tFonte, tCoc; uniform vec2 dir; uniform vec2 res;
uniform float forca, centro, faixa, suave, comFoco;
varying vec2 vUv;
void main(){
  float r = forca * (comFoco > 0.5 ? texture2D(tCoc, vUv).r : smoothstep(faixa, faixa + suave, abs(vUv.y - centro)));
  if (r < 0.05) { gl_FragColor = texture2D(tFonte, vUv); return; }
  vec4 acc = vec4(0.0); float ws = 0.0;
  for (int i = -10; i <= 10; i++) {
    float f = float(i) / 10.0; float w = exp(-f * f * 2.5);
    acc += texture2D(tFonte, vUv + dir * f * r / res) * w; ws += w;
  }
  gl_FragColor = acc / ws;
}`;

const CELULA = `
uniform sampler2D tCor, tNitida; uniform vec2 res, cel; uniform float centro;
void main(){
  vec2 base = floor(gl_FragCoord.xy) * cel;
  vec3 acc = vec3(0.0); float l1 = 0.0, l2 = 0.0;
  for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) {
    vec2 p = (base + (vec2(float(i), float(j)) + 0.5) * cel / 4.0) / res;
    acc += texture2D(tCor, p).rgb;
    float l = dot(texture2D(tCor, p).rgb, vec3(0.2126, 0.7152, 0.0722));
    l1 += l; l2 += l * l;
  }
  acc /= 16.0; l1 /= 16.0;
  if (centro > 0.5 && centro < 1.5) acc = texture2D(tCor, (base + cel * 0.5) / res).rgb;
  if (centro > 1.5) {
    // medoide: a amostra da célula mais próxima da média; é uma cor que existe na cena (borda limpa) e não pisca com o ruído da textura
    vec3 melhor = acc; float dm = 1e9;
    for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) {
      vec2 p = (base + (vec2(float(i), float(j)) + 0.5) * cel / 4.0) / res; vec3 q = texture2D(tCor, p).rgb;
      vec3 dq = pow(max(q, 0.0), vec3(0.45)) - pow(max(acc, 0.0), vec3(0.45)); float dd = dot(dq, dq);
      if (dd < dm) { dm = dd; melhor = q; }
    }
    acc = melhor;
  }
  gl_FragColor = vec4(acc, sqrt(max(l2 / 16.0 - l1 * l1, 0.0)));
}`;

const FINAL = `
uniform sampler2D tCel, tCelFino, tMascara, tAtlas, tAtlasFino, tFonte, tDir, tAtlasT; uniform vec2 celT; uniform float modoPerto, temDir, nT, lodT, escalaT, fundoT, brilhoT, claroT, cristaMin, cristaMax, florT; uniform vec2 res, grade, gradeFina;
uniform vec2 cel, celFino; uniform float nGlifos, lumMin, lumMax, brilho, forcaGlifo, base, detalhe, lodAtlas, lodFino, ascii, saturacao, temMascara;
uniform float focoForca; uniform float comFoco, materiais, forcaChao, forcaCeu, forcaObj, pisoObj, tetoChao, somaFoco; uniform sampler2D tClasse, tAtlasC; uniform float temClasse, nGC, nC, jitter, densC[12], forcaC[12]; uniform vec3 corGlifo; uniform vec4 foco; uniform float focoAtivo, focoProf, focoFaixa, focoFora, focoSatFora, focoPapelFora, focoNest; uniform vec3 corPapel; uniform vec3 tintaSombra; uniform float ceuMolha; uniform sampler2D tAtlasP; uniform float palavraN, palavraC, palavraF, palavraC2, focoSoGente; uniform float bordaAtiva; uniform vec3 corBorda; uniform float jitterChao, nuvemForca; uniform vec3 nuvemCor; uniform float jitterMundo; uniform float pertoDe, pertoAte; uniform float agudo, aditivo, meioTom; uniform vec3 corClara; uniform float escPx, ladoPal; uniform float escalaCel, corCaixa, nPal, grandeG; uniform sampler2D tPal, tAtlasG; uniform vec3 papel, tinta; uniform float asciiMix, mundoMix, expMult, vinheta, grao, semente; uniform float tsForca, centro, faixa, suave, exposicao, tonal, veuForca, veuRaio, levantar, satFinal; uniform vec2 veuPos; uniform vec3 veuCor, corLevantar;
${SRGB}
${NEUTRO}
vec3 ombro(vec3 c){ const float ini = 0.76, desat = 0.15; float pico = max(c.r, max(c.g, c.b)); if (pico < ini) return c; float d = 1.0 - ini; float novo = 1.0 - d * d / (pico + d - ini); c *= novo / pico; float g = 1.0 - 1.0 / (desat * (pico - novo) + 1.0); return mix(c, vec3(novo), g); }
float hs(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float cobertura(float gi){ return (gi + 1.0) / max(nGC, 1.0) * 0.45; }
vec3 acabar(vec3 c, vec2 uv){
  // a luz do mundo (véu, exposição, rolagem, sombra levantada) sai junto com o ASCII: as fotos ficam só com a gradação delas
  vec3 cru = c;
  c += veuCor * veuForca * pow(1.0 - smoothstep(0.0, veuRaio, distance(uv * vec2(res.x / res.y, 1.0), veuPos * vec2(res.x / res.y, 1.0))), 1.6);
  c *= exposicao;
  c = tonal > 1.5 ? ombro(c) : (tonal > 0.5 ? neutro(c) : c);
  // sombras levantadas: o escuro nunca vai a preto (luz difusa, como a referência)
  c = c * (1.0 - levantar) + corLevantar * levantar;
  float lc = dot(c, vec3(0.2126, 0.7152, 0.0722));
  float mk = temMascara > 0.5 ? texture2D(tMascara, uv).r : 0.0;
  c = mix(cru, mix(vec3(lc), c, satFinal), mundoMix * (1.0 - 0.85 * mk));
  vec2 dv = (uv - 0.5) * vec2(res.x / res.y, 1.0);
  c *= mix(1.0, smoothstep(1.15, 0.25, length(dv)), vinheta);
  return max(c, 0.0) * expMult;
}
// glifo por material: o chão só sussurra (sinais pequenos e discretos), o objeto fala (glifo cheio, pelo brilho)
float escolheGlifo(float k, vec4 dd){
  if (materiais < 0.5) return floor(k * (nGlifos - 0.001));
  if (dd.a < 0.5) return floor(k * 2.0);
  if (dd.b > 0.5) return 1.0 + floor(k * (tetoChao - 0.001));
  return floor(mix(pisoObj, 1.0, k) * (nGlifos - 0.001));
}
float forcaMaterial(vec4 dd){
  if (materiais < 0.5) return 1.0;
  float m = dd.a < 0.5 ? forcaCeu : (dd.b > 0.5 ? forcaChao : forcaObj);
  return m;
}
void main(){
  if (ascii < 0.5) { gl_FragColor = vec4(paraSRGB(acabar(texture2D(tFonte, gl_FragCoord.xy / res).rgb, gl_FragCoord.xy / res)), 1.0); return; }
  vec2 px = gl_FragCoord.xy;
  // grade em escala (abertura): a célula cresce em volta do centro; cada caixa tem a cor média do mundo embaixo dela,
  // e as caixas da fileira central trazem as letras da palavra. Em escala 1 coincide com a grade normal.
  vec3 zoomCor = vec3(0.0);
  if (escalaCel > 1.0005) {
    vec2 tz = cel * escalaCel, A = floor(res * 0.5 / cel) * cel, off = tz * 0.5 * (1.0 - 1.0 / escalaCel);
    if (mod(nPal, 2.0) < 0.5) off.x = 0.0;   // número par de letras: a palavra fica centrada numa divisa de caixas, como no desenho 2D (abertura.js)
    vec2 qz = (px - A + off) / tz, cz = floor(qz), gz = fract(qz);
    vec3 somaZ = vec3(0.0);
    for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) somaZ += texture2D(tFonte, (A - off + (cz + (vec2(float(i), float(j)) + 0.5) / 4.0) * tz) / res).rgb;
    vec3 sz = paraSRGB(acabar(somaZ / 16.0, (A - off + (cz + 0.5) * tz) / res));
    float cinzaZ = dot(sz, vec3(0.299, 0.587, 0.114));
    float giZ = floor(clamp((cinzaZ - lumMin) / (lumMax - lumMin), 0.0, 1.0) * (nGlifos - 0.001));
    float lodZ = max(0.0, log2(grandeG / tz.x));
    float mG = textureLod(tAtlasG, vec2((giZ + gz.x) / nGlifos, gz.y), lodZ).r;
    float colP = cz.x + floor(nPal / 2.0);
    bool ehLetra = abs(cz.y) < 0.5 && colP >= 0.0 && colP < nPal;
    float grande = smoothstep(14.0 * escPx, 44.0 * escPx, tz.x);     // de perto, a letra; de longe, o glifo da rampa como qualquer célula
    float mL = ehLetra ? textureLod(tPal, vec2((colP + gz.x) / nPal, gz.y), max(0.0, log2(ladoPal / tz.x))).r : 0.0;
    // na troca de cor, o fundo escurece um pouco e a letra clareia antes: letra e fundo nunca ficam no mesmo tom
    vec3 fundoZ = mix(papel, sz, corCaixa) * (1.0 - 0.38 * sin(3.14159 * corCaixa));
    vec3 corG = mix(tinta, min(sz * brilho + 0.05, vec3(1.0)), smoothstep(0.08, 0.42, corCaixa));
    float forcaZ = ehLetra ? mix(mG * forcaGlifo * base, mL, grande) : mG * forcaGlifo * base * corCaixa;
    zoomCor = mix(fundoZ, corG, forcaZ);
    // linhas das caixas: as da palavra desde o começo, as outras nascem com a cor; somem quando a célula fica pequena
    vec2 dz = min(gz, 1.0 - gz) * tz;
    float linhaZ = (1.0 - smoothstep(escPx, 2.0 * escPx, min(dz.x, dz.y))) * smoothstep(12.0 * escPx, 60.0 * escPx, tz.x) * (ehLetra ? 1.0 : corCaixa);
    zoomCor = mix(zoomCor, mix(tinta, sz * 0.45, corCaixa), linhaZ * 0.85);
  }
  // máscara de detalhe (placas e inserts): célula menor, alinhada à grade fina
  vec2 cf = floor(px / celFino);
  bool fino = temMascara > 0.5 && texture2D(tMascara, (cf + 0.5) * celFino / res).r > 0.5;
  // foco: f = 1 dentro do que está em atenção; cada célula grossa decide sozinha (sem transparência, sem fantasma)
  float focoG = 1.0, focoL = 1.0;
  if (focoAtivo > 0.5) {
    vec2 cG = floor(px / cel), cenG = (cG + 0.5) * cel / res, dvF = (cenG - foco.xy) * vec2(res.x / res.y, 1.0);
    float fr = 1.0 - smoothstep(foco.z, foco.z + foco.w, length(dvF));
    float fd = 1.0;
    if (focoFaixa > 0.0 && temClasse > 0.5) { float lg = texture2D(tClasse, cenG).g; fd = 1.0 - smoothstep(focoFaixa * 0.45, focoFaixa, abs(lg - focoProf)); }
    focoG = fr * fd * focoForca;
    focoL = mix(1.0, (1.0 - smoothstep(foco.z + foco.w * 0.6, foco.z + foco.w * 1.9, length(dvF))) * fd, focoForca);
  }
  // grade aninhada: a célula grossa se divide em 4 onde há foco ou onde o assunto está perto da câmera; cada célula grossa decide sozinha, sem mistura de grades
  if (focoNest > 0.5) {
    vec2 cGn = floor(px / cel); float fw = focoAtivo > 0.5 ? focoG : 0.0;
    if (pertoAte > 0.0 && temClasse > 0.5) { vec4 tc = texture2D(tClasse, (cGn + 0.5) * cel / res); if (tc.r * 255.0 > 0.5) fw = max(fw, 1.0 - smoothstep(pertoDe, pertoAte, tc.g)); }
    if (fw > hs(cGn + 3.1) * 0.98 + 0.01) {
      // focoSoGente: a grade só se divide onde há gente; o resto do foco fica em letra cheia (a letra é o desenho, não pode sumir no ponto de atenção)
      if (focoSoGente > 0.5 && temClasse > 0.5) {
        float temGente = 0.0;
        for (int iq = 0; iq < 5; iq++) { vec2 oq = iq == 0 ? vec2(0.5) : vec2(iq == 1 || iq == 3 ? 0.15 : 0.85, iq < 3 ? 0.15 : 0.85); if (abs(texture2D(tClasse, (cGn + oq) * cel / res).r * 255.0 - 1.0) < 0.5) temGente = 1.0; }
        if (temGente > 0.5) fino = true;
      } else fino = true;
    }
  }
  vec2 tam = fino ? celFino : cel;
  vec2 c = floor(px / tam);
  vec4 cd = fino ? texture2D(tCelFino, (c + 0.5) / gradeFina) : texture2D(tCel, (c + 0.5) / grade);
  // agudo de célula: separa a célula das vizinhas (borda limpa sem amostrar um ponto só, então não pisca)
  if (agudo > 0.0) {
    vec2 gr = fino ? gradeFina : grade; vec2 pc = (c + 0.5) / gr, ec = 1.0 / gr;
    vec3 viz;
    if (fino) viz = (texture2D(tCelFino, pc + vec2(ec.x, 0.0)).rgb + texture2D(tCelFino, pc - vec2(ec.x, 0.0)).rgb + texture2D(tCelFino, pc + vec2(0.0, ec.y)).rgb + texture2D(tCelFino, pc - vec2(0.0, ec.y)).rgb) * 0.25;
    else viz = (texture2D(tCel, pc + vec2(ec.x, 0.0)).rgb + texture2D(tCel, pc - vec2(ec.x, 0.0)).rgb + texture2D(tCel, pc + vec2(0.0, ec.y)).rgb + texture2D(tCel, pc - vec2(0.0, ec.y)).rgb) * 0.25;
    vec3 raiz = sqrt(max(cd.rgb, 0.0)), raizV = sqrt(max(viz, 0.0));
    vec3 ag = raiz + agudo * (raiz - raizV);
    cd.rgb = max(ag * ag * sign(ag), 0.0);
  }
  vec3 s = paraSRGB(acabar(cd.rgb, (c + 0.5) * tam / res));
  float cinza = dot(s, vec3(0.299, 0.587, 0.114));
  s = clamp(mix(vec3(cinza), s, saturacao), 0.0, 1.0);
  s = clamp(s + tintaSombra * (1.0 - cinza) * (1.0 - cinza), 0.0, 1.0);
  if (nuvemForca > 0.0 && temClasse > 0.5) { float shN = texture2D(tClasse, (c + 0.5) * tam / res).b; s *= mix(vec3(1.0), nuvemCor, shN * nuvemForca); }
  float k = clamp((cinza - lumMin) / (lumMax - lumMin), 0.0, 1.0);
  if (ceuMolha < 1.5 && temClasse > 0.5 && floor(texture2D(tClasse, (c + 0.5) * tam / res).r * 255.0 + 0.5) < 0.5) { float yy = (c.y + 0.5) * tam.y / res.y; float lim = ceuMolha * 1.35 - 0.2; float borda = lim - yy + (hs(c + 21.7) - 0.5) * 0.09; s = mix(corPapel, s, step(0.0, borda)); }
  float bdC = temClasse > 0.5 && bordaAtiva > 0.5 ? 1.0 - texture2D(tClasse, (floor(px / cel) + 0.5) * cel / res).a : 0.0;
  if (bdC > hs(floor(px / cel) + 31.7) * 0.92 + 0.04) { gl_FragColor = vec4(corBorda, 1.0); return; }
  // fora do foco a tinta recua: menos saturação, um pouco de papel
  if (focoAtivo > 0.5) { s = mix(mix(mix(vec3(cinza), s, focoSatFora), corPapel, focoPapelFora), s, focoL); }
  vec4 ddC = temDir > 0.5 ? texture2D(tDir, (c + 0.5) * tam / res) : vec4(0.0);
  float gi = temDir > 0.5 ? escolheGlifo(k, ddC) : floor(k * (nGlifos - 0.001));
  vec2 g = fract(px / tam);
  float m;
  float forcaCl = 1.0;
  float palavraUsada = 0.0;
  if (temClasse > 0.5) {
    float cl = floor(texture2D(tClasse, (c + 0.5) * tam / res).r * 255.0 + 0.5);
    int ci = int(clamp(cl, 0.0, 11.0));
    bool ehChao = cl > 1.5 && cl < 2.5;
    float kj = (ehChao && jitterMundo > 0.5) ? fract(k * 23.0 + cd.a * 7.0) : clamp(k + (hs(c + 11.3) - 0.5) * (ehChao ? jitterChao : jitter), 0.0, 1.0);
    gi = floor(kj * (nGC - 0.001));
    float vis = step((ehChao && jitterMundo > 0.5) ? fract(k * 57.0) : hs(c + 5.7), densC[ci]);
    float visFoco = focoAtivo > 0.5 ? step(hs(floor(px / cel) + 9.2), mix(focoFora, 1.0, focoL)) : 1.0;
    vis *= visFoco;
    if (fino) { m = texture2D(tAtlasFino, vec2((gi + g.x) / nGC, (nC - 1.0 - cl + g.y) / nC)).r; }
    else m = texture2D(tAtlasC, vec2((gi + g.x) / nGC, (nC - 1.0 - cl + g.y) / nC)).r;
    forcaCl = forcaC[ci] * vis;
    if (palavraN > 0.0 && (abs(cl - palavraC) < 0.5 || abs(cl - palavraC2) < 0.5) && !fino) { float pi = mod(c.x + c.y * 3.0, palavraN); m = texture2D(tAtlasP, vec2((pi + g.x) / palavraN, g.y)).r; forcaCl = palavraF * visFoco; palavraUsada = 1.0; }
  } else {
    m = fino ? texture2D(tAtlasFino, vec2((gi + g.x) / nGlifos, g.y)).r : texture2D(tAtlas, vec2((gi + g.x) / nGlifos, g.y)).r;
  }
  float yc = px.y / res.y;
  float nitidez = comFoco > 0.5 ? 1.0 - somaFoco * ddC.r : (tsForca > 0.05 ? 1.0 - 0.9 * smoothstep(faixa * 0.6, faixa + suave * 0.6, abs(yc - centro)) : 1.0);
  nitidez *= temDir > 0.5 ? forcaMaterial(ddC) : 1.0;
  float det = clamp(base + cd.a * detalhe, 0.0, 1.0);
  float adi = aditivo * forcaCl;
  vec3 cg = aditivo > 0.0 ? min(s + corGlifo * adi, corClara) : min(s * brilho + 0.05, corClara);
  float mg = aditivo > 0.0 ? m * forcaGlifo : m * forcaGlifo * (fino ? 0.6 : nitidez * det);
  // meio-tom: o fundo da célula desce um pouco, para o conjunto (fundo + glifo) manter a cor média original
  vec3 sf = aditivo > 0.0 ? max(s - corGlifo * adi * meioTom * cobertura(gi), 0.0) : s;
  vec3 og = mix(sf, cg, mg);
  if (modoPerto > 0.5 && temDir > 0.5 && !fino) {
    // modo detalhe: perto da câmera a grade fica mais fina (mesma estética do ASCII, com mais glifos por objeto)
    vec2 cf2 = floor(px / celFino);
    float wP = texture2D(tDir, (cf2 + 0.5) * celFino / res).g;
    if (wP > 0.01) {
      vec4 cdF = texture2D(tCelFino, (cf2 + 0.5) / gradeFina);
      vec3 sF = paraSRGB(acabar(cdF.rgb, (cf2 + 0.5) * celFino / res));
      float cz = dot(sF, vec3(0.299, 0.587, 0.114)); sF = clamp(mix(vec3(cz), sF, saturacao), 0.0, 1.0);
      vec4 ddF = texture2D(tDir, (cf2 + 0.5) * celFino / res);
      float giF = escolheGlifo(clamp((cz - lumMin) / (lumMax - lumMin), 0.0, 1.0), ddF);
      vec2 gF = fract(px / celFino);
      float mF = texture2D(tAtlasFino, vec2((giF + gF.x) / nGlifos, gF.y)).r;
      vec3 ogF = mix(sF, min(sF * brilho + 0.05, corClara), mF * forcaGlifo * forcaMaterial(ddF) * clamp(base + cdF.a * detalhe, 0.0, 1.0));
      og = mix(og, ogF, wP);
    }
  } else if (temDir > 0.5 && !fino) {
    // modo textura: fileiras desencontradas meia célula, glifo girado pela direção da superfície, só a crista acende
    float lin = floor(px.y / celT.y), des = mod(lin, 2.0) * 0.5 * celT.x;
    float col = floor((px.x + des) / celT.x);
    vec2 cen = vec2((col + 0.5) * celT.x - des, (lin + 0.5) * celT.y);
    vec4 dd = texture2D(tDir, cen / res);
    if (dd.g > 0.01) {
      vec3 s2 = paraSRGB(acabar(texture2D(tFonte, cen / res).rgb, cen / res));
      float a = dd.r * 6.2831853, ca = cos(a), sa = sin(a);
      vec2 q = px - cen; q = vec2(ca * q.x - sa * q.y, sa * q.x + ca * q.y);
      vec2 uv = q / (celT * escalaT) + 0.5;
      float h = fract(sin(dot(vec2(col, lin), vec2(12.9898, 78.233))) * 43758.5453);
      float gi = dd.b > 0.5 ? (h < florT ? (h < florT * 0.5 ? 2.0 : 3.0) : 0.0) : 1.0;
      float mt = (uv.x > 0.0 && uv.x < 1.0 && uv.y > 0.0 && uv.y < 1.0) ? textureLod(tAtlasT, vec2((gi + uv.x) / nT, uv.y), lodT).r : 0.0;
      float l2 = dot(s2, vec3(0.299, 0.587, 0.114));
      float crista = smoothstep(cristaMin, cristaMax, l2) + (gi > 1.5 ? 1.0 : 0.0);
      vec3 fundo = s2 * fundoT;
      vec3 corG = gi > 1.5 ? vec3(0.95, 0.95, 0.9) : mix(min(s2 * brilhoT + 0.06, vec3(1.0)), vec3(0.93, 0.92, 0.86), claroT);
      // o contorno do corpo acende (o soldado se lê pela borda)
      vec3 ot = mix(fundo, corG, mt * clamp(0.25 + 0.8 * crista + 1.1 * dd.a * (1.0 - dd.b), 0.0, 1.0));
      og = mix(og, ot, dd.g);
    }
  }
  // mistura com a imagem sem ASCII (entrar e sair das fotos)
  if (asciiMix < 0.999) og = mix(paraSRGB(acabar(texture2D(tFonte, px / res).rgb, px / res)), og, asciiMix);
  // grão de película único sobre a parte fotográfica (fundo e cartões com a mesma textura); muda a cada quadro
  if (grao > 0.0 && asciiMix < 0.999) {
    vec2 q = floor(px / (1.6 * escPx)) + vec2(semente * 37.0, semente * 91.0);
    float g = fract(sin(dot(q, vec2(12.9898, 78.233))) * 43758.5453) + fract(sin(dot(q + 17.0, vec2(39.346, 11.135))) * 24634.6345) - 1.0;
    float lg = dot(og, vec3(0.299, 0.587, 0.114));
    og = clamp(og + g * grao * (1.0 - asciiMix) * (0.35 + 1.3 * lg * (1.0 - lg)), 0.0, 1.0);
  }
  if (escalaCel > 1.0005) og = mix(og, zoomCor, smoothstep(1.0, 1.6, escalaCel));
  gl_FragColor = vec4(og, 1.0);
}`;

// Atlas do modo textura: traço de grama, escama (^), flor (o) e brilho (*), desenhados grandes e girados no shader.
function atlasTextura() {
  const G = 64, glifos = ['|', '^', 'o', '*'];
  const cv = document.createElement('canvas'); cv.width = G * glifos.length; cv.height = G;
  const g = cv.getContext('2d');
  g.fillStyle = '#000'; g.fillRect(0, 0, cv.width, cv.height);
  g.fillStyle = '#fff'; g.textAlign = 'center'; g.textBaseline = 'middle';
  glifos.forEach((ch, i) => {
    if (ch === '|') { g.fillRect(i * G + G * 0.44, G * 0.04, G * 0.12, G * 0.92); return; } // lâmina fina e longa
    g.font = `bold ${Math.round(G * 0.9)}px Menlo, monospace`; g.fillText(ch, i * G + G / 2, G * 0.56);
  });
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.NoColorSpace; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter;
  return { tex: t, n: glifos.length, G };
}

// Atlas em bitmap do tamanho exato da célula (amostragem sem filtro): o glifo sai nítido como na referência.
// A célula tem a proporção de um caractere de terminal (largura × altura, ~10 × 14 px em 1080p), e o glifo é fino.
// Atlas grande da rampa, com mipmaps: para as células gigantes da abertura.
function atlasGrande(rampa, cel, fonte, peso, tamanho, esc = 1) {
  const glifos = Array.from(rampa), GW = 128 * esc, GH = Math.round(GW * cel[1] / cel[0]);
  const cv = document.createElement('canvas'); cv.width = GW * glifos.length; cv.height = GH;
  const g = cv.getContext('2d');
  g.fillStyle = '#000'; g.fillRect(0, 0, cv.width, cv.height);
  g.fillStyle = '#fff'; g.font = `${peso} ${Math.round(GH * tamanho)}px ${fonte}`; g.textAlign = 'center'; g.textBaseline = 'middle';
  glifos.forEach((ch, i) => g.fillText(ch, i * GW + GW / 2, GH * 0.52));
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.NoColorSpace; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter;
  return { tex: t, G: GW };
}


// Glifos desenhados à mão numa matriz 5x7 (como os mostradores antigos): nítidos em qualquer canal, sem meio-tom de antialias.
const B57 = {
  '!':['..#..','..#..','..#..','..#..','.....','.....','..#..'], '"':['.#.#.','.#.#.','.....','.....','.....','.....','.....'],
  '#':['.#.#.','.#.#.','#####','.#.#.','#####','.#.#.','.#.#.'], '%':['##...','##..#','...#.','..#..','.#...','#..##','...##'],
  '&':['.##..','#..#.','#.#..','.#...','#.#.#','#..#.','.##.#'], "'":['..#..','..#..','.....','.....','.....','.....','.....'],
  '*':['.....','..#..','#.#.#','.###.','#.#.#','..#..','.....'], '+':['.....','..#..','..#..','#####','..#..','..#..','.....'],
  ',':['.....','.....','.....','.....','.....','..#..','.#...'], '-':['.....','.....','.....','.###.','.....','.....','.....'],
  '.':['.....','.....','.....','.....','.....','.....','..#..'], '/':['.....','....#','...#.','..#..','.#...','#....','.....'],
  '0':['.###.','#...#','#..##','#.#.#','##..#','#...#','.###.'], '1':['..#..','.##..','..#..','..#..','..#..','..#..','.###.'],
  ':':['.....','..#..','.....','.....','.....','..#..','.....'], '=':['.....','.....','#####','.....','#####','.....','.....'],
  '@':['.###.','#...#','#.###','#.#.#','#.###','#....','.###.'], 'H':['#...#','#...#','#...#','#####','#...#','#...#','#...#'],
  'I':['.###.','..#..','..#..','..#..','..#..','..#..','.###.'], 'O':['.###.','#...#','#...#','#...#','#...#','#...#','.###.'],
  'Q':['.###.','#...#','#...#','#...#','#.#.#','#..#.','.##.#'], '\\':['.....','#....','.#...','..#..','...#.','....#','.....'],
  '^':['..#..','.#.#.','#...#','.....','.....','.....','.....'], '`':['.#...','..#..','.....','.....','.....','.....','.....'],
  'l':['.##..','..#..','..#..','..#..','..#..','..#..','.###.'], 'o':['.....','.....','.###.','#...#','#...#','#...#','.###.'],
  '|':['..#..','..#..','..#..','..#..','..#..','..#..','..#..'], '~':['.....','.....','.#...','#.#.#','...#.','.....','.....'],
  'a':['.....','.....','.....','.....','..#..','.....','.....'], 'b':['.....','.....','...#.','..#..','.....','.....','.....'], 'c':['.....','.....','...#.','..#..','.#...','.....','.....'], 'd':['.....','...#.','.....','.....','.#...','.....','.....'], 'e':['.....','..#.#','.#.#.','#.#..','.....','.....','.....'],
  'x':['.....','.....','#...#','.#.#.','..#..','.#.#.','#...#'], 'v':['.....','.....','#...#','#...#','#...#','.#.#.','..#..'],
};

Object.assign(B57, {
  'A':['.###.','#...#','#...#','#####','#...#','#...#','#...#'],'B':['####.','#...#','#...#','####.','#...#','#...#','####.'],'C':['.###.','#...#','#....','#....','#....','#...#','.###.'],
  'D':['####.','#...#','#...#','#...#','#...#','#...#','####.'],'E':['#####','#....','#....','####.','#....','#....','#####'],'F':['#####','#....','#....','####.','#....','#....','#....'],
  'G':['.###.','#...#','#....','#.###','#...#','#...#','.###.'],'J':['..###','...#.','...#.','...#.','...#.','#..#.','.##..'],'K':['#...#','#..#.','#.#..','##...','#.#..','#..#.','#...#'],
  'L':['#....','#....','#....','#....','#....','#....','#####'],'M':['#...#','##.##','#.#.#','#.#.#','#...#','#...#','#...#'],'N':['#...#','##..#','#.#.#','#.#.#','#..##','#...#','#...#'],
  'P':['####.','#...#','#...#','####.','#....','#....','#....'],'R':['####.','#...#','#...#','####.','#.#..','#..#.','#...#'],'S':['.####','#....','#....','.###.','....#','....#','####.'],
  'T':['#####','..#..','..#..','..#..','..#..','..#..','..#..'],'U':['#...#','#...#','#...#','#...#','#...#','#...#','.###.'],'V':['#...#','#...#','#...#','#...#','#...#','.#.#.','..#..'],
  'W':['#...#','#...#','#...#','#.#.#','#.#.#','##.##','#...#'],'X':['#...#','#...#','.#.#.','..#..','.#.#.','#...#','#...#'],'Y':['#...#','#...#','.#.#.','..#..','..#..','..#..','..#..'],'Z':['#####','....#','...#.','..#..','.#...','#....','#####'],
  ';':['.....','..#..','.....','.....','.....','..#..','.#...'],
});
// Amplia a matriz do glifo sem mudar o desenho: Scale2x a cada dobra (a diagonal fica limpa, a reta continua reta); fator ímpar repete o pixel.
function ampliaGlifo(b, esc) {
  let m = b.map((l) => Array.from(l).map((c) => c === '#'));
  for (let e = esc; e > 1 && e % 2 === 0; e /= 2) {
    const h = m.length, w = m[0].length, o = Array.from({ length: h * 2 }, () => Array(w * 2).fill(false));
    const q = (x, y) => m[Math.max(0, Math.min(h - 1, y))][Math.max(0, Math.min(w - 1, x))];
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const A = q(x, y - 1), B = q(x + 1, y), C = q(x - 1, y), D = q(x, y + 1), P = q(x, y);
      const dif = A !== D && C !== B;
      o[y * 2][x * 2] = dif && C === A ? C : P; o[y * 2][x * 2 + 1] = dif && A === B ? B : P;
      o[y * 2 + 1][x * 2] = dif && D === C ? C : P; o[y * 2 + 1][x * 2 + 1] = dif && B === D ? B : P;
    }
    m = o;
  }
  return { m, passo: esc / (m[0].length / 5) };   // passo: pixels de tela por pixel da matriz (1 quando o Scale2x cobriu a escala toda)
}
function atlasBitmap(rampas, [GW0, GH0], esc = 1) {
  const GW = GW0 * esc, GH = GH0 * esc;
  const nG = Array.from(rampas[0]).length, nC = rampas.length;
  const cv = document.createElement('canvas'); cv.width = GW * nG; cv.height = GH * nC;
  const g = cv.getContext('2d'); g.fillStyle = '#000'; g.fillRect(0, 0, cv.width, cv.height); g.fillStyle = '#fff';
  const pequeno = GW0 < 5 || GH0 < 8;
  rampas.forEach((r, lin) => Array.from(r).forEach((ch, i) => {
    if (ch === ' ') return;
    if (pequeno) { const x0 = (i * GW0 + (GW0 >> 1)) * esc, y0 = (lin * GH0 + (GH0 >> 1)) * esc; g.fillRect(x0, y0, esc, esc); if (i >= 3) g.fillRect(x0, y0 - esc, esc, esc); return; } // grade fina: só um ponto
    const b = B57[ch] ?? B57[ch.normalize('NFD')[0]]; if (!b) return;   // letra acentuada usa a base; o conferir.py acusa o que não existe
    const ox = Math.floor((GW0 - 5) / 2 + 0.5) * esc, oy = Math.floor((GH0 - 7) / 2) * esc;
    if (esc === 1) { b.forEach((l, y) => { for (let x = 0; x < 5; x++) if (l[x] === '#') g.fillRect(i * GW + ox + x, lin * GH + oy + y, 1, 1); }); return; }
    const { m, passo } = ampliaGlifo(b, esc);
    m.forEach((l, y) => l.forEach((v, x) => { if (v) g.fillRect(i * GW + ox + x * passo, lin * GH + oy + y * passo, passo, passo); }));
  }));
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.NoColorSpace; t.generateMipmaps = false; t.minFilter = t.magFilter = THREE.NearestFilter;
  return { tex: t, nG, nC };
}

function atlasClasses(rampas, [GW, GH], fonte, peso, tamanho, limiar = 0) {
  const nG = Array.from(rampas[0]).length, nC = rampas.length;
  const cv = document.createElement('canvas'); cv.width = GW * nG; cv.height = GH * nC;
  const g = cv.getContext('2d', { willReadFrequently: true });
  g.fillStyle = '#000'; g.fillRect(0, 0, cv.width, cv.height);
  g.fillStyle = '#fff'; g.font = `${peso} ${Math.max(5, Math.round(GH * tamanho))}px ${fonte}`; g.textAlign = 'center'; g.textBaseline = 'middle';
  rampas.forEach((r, lin) => Array.from(r).forEach((ch, i) => { if (ch !== ' ') g.fillText(ch, i * GW + GW / 2, lin * GH + GH * 0.52); }));
  if (limiar > 0) { const d = g.getImageData(0, 0, cv.width, cv.height); for (let i = 0; i < d.data.length; i += 4) { const v = d.data[i] >= limiar * 255 ? 255 : 0; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; } g.putImageData(d, 0, 0); }
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.NoColorSpace; t.generateMipmaps = false; t.minFilter = t.magFilter = THREE.NearestFilter;
  return { tex: t, nG, nC };
}

function atlas(rampa, [GW, GH], fonte, peso, tamanho, limiar = 0) {
  const glifos = Array.from(rampa);
  const cv = document.createElement('canvas'); cv.width = GW * glifos.length; cv.height = GH;
  const g = cv.getContext('2d', { willReadFrequently: true });
  g.fillStyle = '#000'; g.fillRect(0, 0, cv.width, cv.height);
  g.fillStyle = '#fff'; g.font = `${peso} ${Math.max(5, Math.round(GH * tamanho))}px ${fonte}`;
  g.textAlign = 'center'; g.textBaseline = 'middle';
  glifos.forEach((ch, i) => g.fillText(ch, i * GW + GW / 2, GH * 0.52));
  if (limiar > 0) { const d = g.getImageData(0, 0, cv.width, cv.height); for (let i = 0; i < d.data.length; i += 4) { const v = d.data[i] >= limiar * 255 ? 255 : 0; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; } g.putImageData(d, 0, 0); }
  const G = GW;
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.NoColorSpace; t.generateMipmaps = false;
  t.minFilter = t.magFilter = THREE.NearestFilter;
  return { tex: t, n: glifos.length, G };
}

export class Pos {
  constructor(renderer, W, H, filtro = {}, ts = {}, escala = 1, foco = null) {
    this.r = renderer; this.W = W; this.H = H;
    const f = { celula: 7, proporcao: 1.5, pesoGlifo: 'normal', tamanhoGlifo: 0.78, rampa: " .':;⁞+*o%0@", lum: [0.36, 0.95], brilho: 1.65, forca: 1.0, base: 0.75, detalhe: 8, celulaFina: 0.5, saturacao: 1.0, ascii: true, ...filtro };
    const t = { forca: 9, centro: 0.5, faixa: 0.1, suave: 0.32, ...ts };
    // Em escala inteira (4K = 2) a célula é exatamente N vezes a de 1080p: mesmas colunas e linhas, e o sorteio por célula continua o mesmo.
    const inteira = Number.isInteger(escala) && escala >= 1;
    const cel0 = [Math.max(2, Math.round(f.celula)), Math.max(2, Math.round(f.celula * f.proporcao))];
    const cel = inteira ? cel0.map((v) => v * escala) : [Math.max(2, Math.round(f.celula * escala)), Math.max(2, Math.round(f.celula * f.proporcao * escala))];
    this.cols = Math.ceil(W / cel[0]); this.rows = Math.ceil(H / cel[1]);
    const op = { type: THREE.HalfFloatType, depthBuffer: false };
    this.rtA = new THREE.WebGLRenderTarget(W, H, op);
    this.rtB = new THREE.WebGLRenderTarget(W, H, op);
    this.rtCel = new THREE.WebGLRenderTarget(this.cols, this.rows, { ...op, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
    const celFino0 = (inteira ? cel0 : cel).map((v) => Math.max(2, Math.round(v * f.celulaFina)));
    const celFino = inteira ? celFino0.map((v) => v * escala) : celFino0, escA = inteira ? escala : 1;   // escA: o atlas em bitmap é desenhado na medida de 1080p e ampliado
    const fonte = f.fonte || 'Menlo, "DejaVu Sans Mono", monospace';
    const at = atlas(f.rampa, cel, fonte, f.pesoGlifo, f.tamanhoGlifo, f.limiarGlifo ?? 0);
    const RAMPAS = f.classes?.rampas || ['      ', ' .:+*#', " .'`,:", '!|l1I|', '.o*%&@', ",'\"^/|", '.oO0Q@', '.-=|/H', '.:=+#H', '.-~^/#', '.:+#%@', '      '];
    const atC = f.classes?.bitmap ? atlasBitmap(RAMPAS, inteira ? cel0 : cel, escA) : atlasClasses(RAMPAS, cel, fonte, f.pesoGlifo, f.tamanhoGlifo, f.limiarGlifo ?? 0);
    const atFino = f.classes ? (f.classes.bitmap ? atlasBitmap(RAMPAS, celFino0, escA) : atlasClasses(RAMPAS, celFino, fonte, f.pesoGlifo, f.tamanhoGlifo, f.limiarFino ?? f.limiarGlifo ?? 0)) : atlas(f.rampa, celFino, fonte, f.pesoGlifo, f.tamanhoGlifo, f.limiarGlifo ?? 0);
    this.colsF = Math.ceil(W / celFino[0]); this.rowsF = Math.ceil(H / celFino[1]);
    this.rtCelFino = new THREE.WebGLRenderTarget(this.colsF, this.rowsF, { ...op, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
    const res = new THREE.Vector2(W, H);
    const tx = { celula: [8, 9], escala: 1.35, fundo: 0.55, brilho: 1.7, claro: 0, crista: [0.35, 0.75], flores: 0.025, ...(filtro.textura || {}) };
    const celT = tx.celula.map((v) => Math.max(3, Math.round(v * escala)));
    const atT = atlasTextura();
    const atG = atlasGrande(f.rampa, cel, fonte, f.pesoGlifo, f.tamanhoGlifo, Math.max(1, Math.round(escala)));
    const tsU = { forca: { value: t.forca * escala }, centro: { value: t.centro }, faixa: { value: t.faixa }, suave: { value: t.suave } };
    this.temTS = t.forca > 0;
    this.borra = new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: BORRA, uniforms: { tFonte: { value: null }, tCoc: { value: null }, comFoco: { value: foco ? 1 : 0 }, dir: { value: new THREE.Vector2(1, 0) }, res: { value: res }, ...tsU } });
    this.celula = new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: CELULA, uniforms: { tCor: { value: null }, tNitida: { value: null }, res: { value: res }, cel: { value: new THREE.Vector2(...cel) }, centro: { value: f.amostra === 'centro' ? 1 : (f.amostra === 'medoide' ? 2 : 0) } } });
    this.celulaFina = new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: CELULA, uniforms: { tCor: { value: null }, tNitida: { value: null }, res: { value: res }, cel: { value: new THREE.Vector2(...celFino) }, centro: { value: f.amostra === 'centro' ? 1 : (f.amostra === 'medoide' ? 2 : 0) } } });
    this.final = new THREE.ShaderMaterial({
      vertexShader: VERT, fragmentShader: comHash(FINAL, { filtro: f }),
      uniforms: {
        escPx: { value: escala }, ladoPal: { value: 256 * Math.max(1, Math.round(escala)) }, tCel: { value: this.rtCel.texture }, tCelFino: { value: this.rtCelFino.texture }, tMascara: { value: null }, temMascara: { value: 0 },
        celFino: { value: new THREE.Vector2(...celFino) }, gradeFina: { value: new THREE.Vector2(this.colsF, this.rowsF) }, lodFino: { value: 0 },
        tAtlas: { value: at.tex }, tAtlasFino: { value: atFino.tex }, tFonte: { value: null }, res: { value: res }, grade: { value: new THREE.Vector2(this.cols, this.rows) },
        cel: { value: new THREE.Vector2(...cel) }, nGlifos: { value: at.n }, lumMin: { value: f.lum[0] }, lumMax: { value: f.lum[1] }, brilho: { value: f.brilho },
        forcaGlifo: { value: f.forca }, base: { value: f.base }, detalhe: { value: f.detalhe }, lodAtlas: { value: 0 },
        ascii: { value: f.ascii ? 1 : 0 }, saturacao: { value: f.saturacao },
        exposicao: { value: f.exposicao ?? 0.92 }, levantar: { value: f.levantar ?? 0.035 }, corLevantar: { value: new THREE.Color(f.corLevantar ?? '#a8c8a0') }, satFinal: { value: f.satFinal ?? 1.05 }, tonal: { value: f.tonal === false ? 0 : (f.tonal === 'ombro' ? 2 : 1) },
        veuForca: { value: (f.veu?.forca ?? 0.18) }, veuRaio: { value: f.veu?.raio ?? 1.1 }, veuPos: { value: new THREE.Vector2(...(f.veu?.pos ?? [0.95, 1.05])) },
        veuCor: { value: new THREE.Color(f.veu?.cor ?? '#ffe2b0') },
        tClasse: { value: null }, temClasse: { value: 0 }, tAtlasC: { value: atC.tex }, nGC: { value: atC.nG }, nC: { value: atC.nC }, jitter: { value: f.classes?.jitter ?? 0.25 },
        densC: { value: f.classes?.dens || [0, 1, 0.62, 1, 1, 1, 1, 1, 1, 1, 1, 0] }, forcaC: { value: f.classes?.forca || [0, 0.35, 0.75, 1, 1, 1, 1, 0.8, 0.8, 0.8, 1, 0] },
        corGlifo: { value: new THREE.Vector3(...(f.corGlifo || [1, 0.94, 0.82])) },
        foco: { value: new THREE.Vector4(0.5, 0.5, 0.3, 0.3) }, focoForca: { value: 1 }, focoAtivo: { value: 0 }, focoProf: { value: 0 }, focoFaixa: { value: 0 }, focoFora: { value: f.foco?.fora ?? 0.35 }, focoSatFora: { value: f.foco?.satFora ?? 0.85 }, focoPapelFora: { value: f.foco?.papelFora ?? 0.0 }, focoNest: { value: f.foco?.nest ? 1 : 0 }, corPapel: { value: new THREE.Vector3(...(f.foco?.papel || [0.88, 0.8, 0.66])) },
        tintaSombra: { value: new THREE.Vector3(...(f.tintaSombra || [0, 0, 0])) }, ceuMolha: { value: f.ceuMolha ?? 2 }, tAtlasP: { value: f.palavra ? atlasBitmap([f.palavra.texto], inteira ? cel0 : cel, escA).tex : null }, palavraN: { value: f.palavra ? Array.from(f.palavra.texto).length : 0 }, palavraC: { value: f.palavra?.classe ?? 8 }, palavraC2: { value: f.palavra?.classe2 ?? -9 }, focoSoGente: { value: f.foco?.soGente ? 1 : 0 }, palavraF: { value: f.palavra?.forca ?? 1 }, bordaAtiva: { value: f.borda ? 1 : 0 }, corBorda: { value: new THREE.Vector3(...(f.borda?.cor || [0.925, 0.875, 0.753])) }, jitterChao: { value: f.classes?.jitterChao ?? 0.6 }, nuvemForca: { value: f.nuvem?.forca ?? 0 }, nuvemCor: { value: new THREE.Vector3(...(f.nuvem?.cor || [0.62, 0.62, 0.74])) }, jitterMundo: { value: f.classes?.jitterMundo ? 1 : 0 }, pertoDe: { value: f.perto ? Math.log(1 + f.perto[0]) / Math.log(701) : 0 }, pertoAte: { value: f.perto ? Math.log(1 + f.perto[1]) / Math.log(701) : 0 }, agudo: { value: f.agudo ?? 0 }, aditivo: { value: f.aditivo ?? 0 }, meioTom: { value: f.meioTom ?? 0 }, corClara: { value: new THREE.Color(f.corClara ?? '#ffffff') }, escalaCel: { value: 1 }, corCaixa: { value: 0 }, nPal: { value: 1 }, tPal: { value: null }, papel: { value: new THREE.Vector3(1, 1, 1) }, tinta: { value: new THREE.Vector3() }, tAtlasG: { value: atG.tex }, grandeG: { value: atG.G }, asciiMix: { value: 1 }, mundoMix: { value: 1 }, expMult: { value: 1 }, vinheta: { value: 0 }, grao: { value: f.grao ?? 0 }, semente: { value: 0 },
        tDir: { value: null }, temDir: { value: 0 }, modoPerto: { value: tx.modo === 'detalhe' ? 1 : 0 }, tAtlasT: { value: atT.tex }, nT: { value: atT.n }, celT: { value: new THREE.Vector2(...celT) },
        lodT: { value: Math.max(0, Math.log2(atT.G / (celT[1] * tx.escala)) - 0.5) }, escalaT: { value: tx.escala }, fundoT: { value: tx.fundo }, brilhoT: { value: tx.brilho }, claroT: { value: tx.claro },
        cristaMin: { value: tx.crista[0] }, cristaMax: { value: tx.crista[1] }, florT: { value: tx.flores },
        tsForca: { value: t.forca }, centro: { value: t.centro }, faixa: { value: t.faixa }, suave: { value: t.suave },
        comFoco: { value: foco ? 1 : 0 }, somaFoco: { value: foco?.somaGlifo ?? 0.8 }, materiais: { value: f.materiais ? 1 : 0 }, forcaChao: { value: f.materiais?.chao ?? 0.4 }, forcaCeu: { value: f.materiais?.ceu ?? 0.2 }, forcaObj: { value: f.materiais?.objeto ?? 1 }, pisoObj: { value: f.materiais?.pisoObjeto ?? 0.5 }, tetoChao: { value: f.materiais?.tetoChao ?? 4 },
      },
    });
    this.quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2));
    this.cena = new THREE.Scene(); this.cena.add(this.quad);
    this.cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  }
  passe(mat, alvo) { this.quad.material = mat; this.r.setRenderTarget(alvo); this.r.render(this.cena, this.cam); }
  render(entrada, mascara = null, dir = null, classe = null, extra = {}) {
    this.final.uniforms.temClasse.value = classe ? 1 : 0; this.final.uniforms.tClasse.value = classe;
    // foco: chaves no tempo {t, tela:[u,v] ou mundo:[x,y,z], raio, suave, faixa}; projeta o ponto do mundo na tela e a distância vira faixa de profundidade
    const F = extra.foco; const U = this.final.uniforms;
    if (F && F.chaves && F.chaves.length) {
      const ks = F.chaves, t = extra.t; let i = 0; while (i < ks.length - 1 && ks[i + 1].t <= t) i++;
      const a = ks[i], b = ks[Math.min(i + 1, ks.length - 1)], dur = Math.max(1e-3, (b.dur ?? 0.9)); let q = t < b.t - dur ? 0 : Math.min(1, (t - (b.t - dur)) / dur); q = q * q * (3 - 2 * q); if (a === b) q = 0;
      const proj = (k) => { if (k.mundo && extra.camera) { const v = new THREE.Vector3(...k.mundo); const dist = v.distanceTo(extra.camera.position); v.project(extra.camera); return { u: v.x * 0.5 + 0.5, v: v.y * 0.5 + 0.5, lg: Math.log(1 + dist) / Math.log(701) }; } return { u: k.tela[0], v: k.tela[1], lg: 0 }; };
      // {nada: true}: sem assunto; o foco vai ao ponto da chave vizinha e só a força muda
      const kA = a.nada ? b : a, kB = b.nada ? a : b, pa = kA.nada ? { u: 0.5, v: 0.5, lg: 0 } : proj(kA), pb = kB.nada ? pa : proj(kB);
      U.focoForca.value = (a.nada ? 0 : a.forca ?? 1) + ((b.nada ? 0 : b.forca ?? 1) - (a.nada ? 0 : a.forca ?? 1)) * q;
      U.foco.value.set(pa.u + (pb.u - pa.u) * q, pa.v + (pb.v - pa.v) * q, (kA.raio ?? 0.3) + ((kB.raio ?? 0.3) - (kA.raio ?? 0.3)) * q, (kA.suave ?? 0.3) + ((kB.suave ?? 0.3) - (kA.suave ?? 0.3)) * q);
      U.focoProf.value = pa.lg + (pb.lg - pa.lg) * q; U.focoFaixa.value = (kA.faixa ?? 0) + ((kB.faixa ?? 0) - (kA.faixa ?? 0)) * q; U.focoAtivo.value = U.focoForca.value > 0.001 ? 1 : 0;
    } else U.focoAtivo.value = 0;
    this.final.uniforms.temDir.value = dir ? 1 : 0; this.final.uniforms.tDir.value = dir;
    let borrada = entrada;
    this.borra.uniforms.tCoc.value = dir;
    if (this.temTS) {
      this.borra.uniforms.tFonte.value = entrada; this.borra.uniforms.dir.value.set(0, 1); this.passe(this.borra, this.rtA);
      this.borra.uniforms.tFonte.value = this.rtA.texture; this.borra.uniforms.dir.value.set(1, 0); this.passe(this.borra, this.rtB);
      borrada = this.rtB.texture;
    }
    this.celula.uniforms.tCor.value = borrada; this.celula.uniforms.tNitida.value = entrada;
    this.passe(this.celula, this.rtCel);
    this.final.uniforms.temMascara.value = mascara ? 1 : 0;
    if (mascara) this.final.uniforms.tMascara.value = mascara;
    if (mascara || dir || (F && F.chaves) || this.final.uniforms.pertoAte.value > 0) {
      this.celulaFina.uniforms.tCor.value = borrada; this.celulaFina.uniforms.tNitida.value = entrada;
      this.passe(this.celulaFina, this.rtCelFino);
    }
    this.final.uniforms.tFonte.value = borrada;
    this.passe(this.final, null);
  }
}
