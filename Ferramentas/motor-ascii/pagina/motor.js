// Página do motor: monta o mundo (ou recebe quadros de um vídeo) e passa pelo tilt-shift e pelo ASCII.
// O Node chama window.motor.quadro(n); cada quadro depende só de n. Com ?ao_vivo, toca em tempo real no navegador.
import * as THREE from 'three';
import { construirMundo } from './mundo.js';
import { Pos } from './pos.js';
import { comHash } from './hash.js';
import { construirAbertura } from './abertura.js';
import { Folhas, construirLivro } from './livro.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';

const cena = await (await fetch('/cena.json')).json();
// fontes livres que vão junto com o motor (fontes/): o texto sai igual no Mac e no PC. Precisa estar carregada antes de qualquer canvas.
for (const f of cena.fontes || []) { const ff = new FontFace(f.familia, `url(/fontes/${f.arquivo})`, { style: f.estilo || 'normal', weight: f.peso || '400 700' }); await ff.load(); document.fonts.add(ff); }
const [W, H] = cena._tamanho;
const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(1); renderer.setSize(W, H, false);
renderer.shadowMap.enabled = true; renderer.shadowMap.type = cena.sombra === 'pcf' ? THREE.PCFShadowMap : THREE.VSMShadowMap; // VSM: penumbra larga (luz difusa)
document.body.appendChild(renderer.domElement);

const escala = Math.min(W, H) / 1080;
const pos = new Pos(renderer, W, H, cena.modo === 'filtro' ? { tonal: false, veu: { forca: 0 }, exposicao: 1, levantar: 0, satFinal: 1, ...cena.filtro } : cena.filtro, cena.modo === 'filtro' ? { forca: 0, ...cena.tiltshift } : cena.tiltshift, escala, cena.foco);

let mundo = null, rtCena = null, texEntrada = null;
if (cena.modo === 'filtro') {
  texEntrada = new THREE.DataTexture(new Uint8Array(W * H * 4), W, H, THREE.RGBAFormat);
  texEntrada.colorSpace = THREE.SRGBColorSpace;
  texEntrada.minFilter = texEntrada.magFilter = THREE.LinearFilter;
} else if (cena.abertura || !cena.livro) {
  mundo = await construirMundo(cena, renderer);
  rtCena = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, samples: 4 });
}
// Acabamento de luz antes do filtro: oclusão de ambiente (GTAO) e brilho suave nas altas luzes (bloom).
let composer = null;
if (mundo) {
  const L = { oclusao: 1.0, raioOclusao: 1.4, bloom: 0.5, raioBloom: 0.85, limiarBloom: 0.6, ...(cena.luz || {}) };
  composer = new EffectComposer(renderer, rtCena);
  composer.renderToScreen = false;
  composer.addPass(new RenderPass(mundo.scene, mundo.camera));
  if (L.oclusao > 0) {
    window.__sementeFixa?.();   // o ruído do GTAO não pode depender de quantos objetos o three criou antes
    const ao = new GTAOPass(mundo.scene, mundo.camera, W, H);
    ao.output = GTAOPass.OUTPUT.Default; ao.blendIntensity = L.oclusao;
    ao.updateGtaoMaterial({ radius: L.raioOclusao, distanceExponent: 1.5, thickness: 1.5, scale: 1.0, samples: 16 });
    ao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6 * escala, rings: 2, samples: 16 });
    composer.addPass(ao);
  }
  if (L.bloom > 0) { const pb = new UnrealBloomPass(new THREE.Vector2(W, H), L.bloom, L.raioBloom, L.limiarBloom); composer.addPass(pb); if (escala > 1) pb.setSize(Math.round(W / escala), Math.round(H / escala)); }   // o raio do bloom é em pixels: mede em 1080p
  composer._luz = L;
}
// fusão de duas câmeras (passagem entre fotos)
const rtFusao = mundo ? new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, samples: 4 }) : null;
const rtMistura = mundo ? new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType }) : null;
const matFusao = new THREE.ShaderMaterial({ uniforms: { tA: { value: null }, tB: { value: null }, m: { value: 0 }, raioF: { value: 26 * escala } },
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
  fragmentShader: `uniform sampler2D tA, tB; uniform float m, raioF; varying vec2 vUv;
    // fusão pelo desfoque (cortina de fumaça): as duas fotos se desfocam no meio da passagem, então nada se lê sobreposto
    vec4 borra(sampler2D t, float r) {
      vec2 px = r / vec2(textureSize(t, 0)); vec4 acc = texture2D(t, vUv); float n = 1.0;
      for (int i = 1; i < 24; i++) { float fi = float(i), ang = fi * 2.39996, rr = sqrt(fi / 23.0); acc += texture2D(t, vUv + vec2(cos(ang), sin(ang)) * rr * px); n += 1.0; }
      return acc / n;
    }
    void main(){
      float r = raioF * sin(3.14159 * m);
      gl_FragColor = mix(borra(tA, r), borra(tB, r), smoothstep(0.3, 0.7, m));
    }` });
const cenaFusao = new THREE.Scene(), camFusao = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
cenaFusao.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), matFusao));
// Curvas no tempo: [[t, valor], ...], linear entre os pontos (ASCII ligado/desligado, escurecimento, vinheta).
const curva = (pts, t, padrao) => {
  if (!pts || !pts.length) return padrao;
  if (t <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) if (t <= pts[i][0]) { const [t0, v0] = pts[i - 1], [t1, v1] = pts[i]; const x = (t - t0) / (t1 - t0); return v0 + (v1 - v0) * x * x * (3 - 2 * x); }
  return pts[pts.length - 1][1];
};
// dentro das salas de foto: sem oclusão (o relevo é falso) e com menos brilho
function luzDaSala(emSala, ascii) {
  if (!composer) return;
  for (const ps of composer.passes) {
    if (ps instanceof GTAOPass) ps.blendIntensity = emSala ? 0 : composer._luz.oclusao;
    // o bloom acompanha a curva do ASCII: igual dos dois lados do corte placa → sala
    if (ps instanceof UnrealBloomPass) ps.strength = composer._luz.bloom * ascii;
  }
}
// Máscara de detalhe: objetos na camada 1 (placas) saem brancos, o resto preto, respeitando a profundidade.
const temMascara = mundo && mundo.temMascara;
const rtMascara = temMascara ? new THREE.WebGLRenderTarget(W, H, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }) : null;
const preto = new THREE.MeshBasicMaterial({ color: 0x000000 }), branco = new THREE.MeshBasicMaterial({ color: 0xffffff, depthFunc: THREE.LessEqualDepth });
function renderMascara() {
  const { scene, camera } = mundo, fundo = scene.background, nevoa = scene.fog;
  scene.background = new THREE.Color(0); scene.fog = null;
  renderer.setRenderTarget(rtMascara);
  scene.overrideMaterial = preto; camera.layers.enableAll(); renderer.render(scene, camera);
  renderer.autoClear = false; scene.overrideMaterial = branco; camera.layers.set(1); renderer.render(scene, camera);
  renderer.autoClear = true; camera.layers.enableAll(); scene.overrideMaterial = null; scene.background = fundo; scene.fog = nevoa;
}
// Modo textura (perto da câmera): cada pixel guarda para onde a superfície aponta na tela e quanto de textura leva.
// Chão vira traços de grama inclinados pelo vento; corpos e objetos, glifos que sobem pela superfície (escamas).
const T = { ativo: false, perto: 6, longe: 22, forca: 1, ...(cena.textura || {}) };
const temDir = !!(mundo && T.ativo);
const rtDir = temDir ? new THREE.WebGLRenderTarget(W, H, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }) : null;
const matDir = temDir ? new THREE.ShaderMaterial({
  uniforms: { uT: mundo.tempo, upV: { value: new THREE.Vector3() }, perto: { value: T.perto }, longe: { value: T.longe }, forca: { value: T.forca }, comFoco: { value: cena.foco ? 1 : 0 }, foco: { value: new THREE.Vector3() }, fR0: { value: 1 }, fR1: { value: 2 }, fFina: { value: cena.foco?.fina ?? 1 } },
  vertexShader: `#include <common>
    varying vec3 vNv; varying vec3 vW; varying float vDist;
    void main(){
      #include <beginnormal_vertex>
      #include <defaultnormal_vertex>
      #include <begin_vertex>
      #include <project_vertex>
      vNv = normalize(transformedNormal);
      vec4 wp = vec4(transformed, 1.0);
      #ifdef USE_INSTANCING
        wp = instanceMatrix * wp;
      #endif
      vW = (modelMatrix * wp).xyz; vDist = -mvPosition.z;
    }`,
  fragmentShader: `uniform float uT, perto, longe, forca, comFoco, fR0, fR1, fFina; uniform vec3 upV, foco;
    varying vec3 vNv; varying vec3 vW; varying float vDist;
    void main(){
      vec3 n = normalize(vNv); float chao = step(0.8, dot(n, upV));
      if (comFoco > 0.5) {
        // foco: quanto mais longe do ponto de atenção, mais desfoque e menos grade fina
        float coc = smoothstep(fR0, fR1, distance(vW, foco));
        float ceu = step(350.0, vDist);   // a cúpula de céu segue a câmera: não tem foco nem grade fina
        gl_FragColor = vec4(coc * (1.0 - ceu), fFina * (1.0 - smoothstep(0.0, 0.55, coc)) * forca * (1.0 - ceu), chao, 1.0 - ceu);
        return;
      }
      float ang;
      if (chao > 0.5) {
        // grama: traços quase verticais na tela, inclinados por um vento que ondula
        ang = 0.35 * sin(vW.x * 0.35 + vW.z * 0.22 + uT * 1.6) + 0.15 * sin(vW.x * 1.7 - vW.z * 1.3 + uT * 2.7) + 0.25;
      } else {
        // escamas: o glifo gira com o contorno (a normal na tela), como as escamas do dragão da referência
        vec2 d = n.xy + vec2(1e-4);
        ang = atan(d.x, d.y);
      }
      float w = forca * smoothstep(longe, perto, vDist);
      float borda = chao > 0.5 ? 0.0 : 1.0 - abs(n.z);
      gl_FragColor = vec4(fract(ang / 6.2831853), w, chao, borda);
    }`,
}) : null;
// Foco: o ponto de atenção da cena. Sem chaves, é o centro da câmera; com chaves, salta de um assunto a outro com uma troca suave.
const focoDef = cena.foco ? { raio: 0.3, raioFim: 1.1, troca: 1.2, ...cena.foco } : null, vFocoA = new THREE.Vector3(), vFocoB = new THREE.Vector3();
function atualizarFoco(t) {
  const ch = focoDef.chaves, alvo = matDir.uniforms.foco.value;
  if (ch && ch.length) {
    let i = 0; while (i < ch.length - 1 && t >= ch[i + 1].t) i++;
    vFocoA.set(...ch[i].alvo);
    if (i < ch.length - 1 && t > ch[i + 1].t - focoDef.troca) { const x = (t - (ch[i + 1].t - focoDef.troca)) / focoDef.troca; vFocoB.set(...ch[i + 1].alvo); vFocoA.lerp(vFocoB, x * x * (3 - 2 * x)); }
    alvo.copy(vFocoA);
  } else alvo.copy(mundo.estado.alvo);
  const D = mundo.camera.position.distanceTo(alvo);
  matDir.uniforms.fR0.value = focoDef.raio * D; matDir.uniforms.fR1.value = focoDef.raioFim * D;
}
function renderDir() {
  const { scene, camera } = mundo, fundo = scene.background, nevoa = scene.fog;
  const ag = mundo.agua; if (ag) ag.visible = false;
  matDir.uniforms.upV.value.set(0, 1, 0).transformDirection(camera.matrixWorldInverse);
  scene.background = new THREE.Color(0); scene.fog = null; scene.overrideMaterial = matDir;
  renderer.setRenderTarget(rtDir); renderer.render(scene, camera);
  scene.overrideMaterial = null; scene.background = fundo; scene.fog = nevoa; if (ag) ag.visible = true;
}
// Passe de material: R = classe do material (0 céu, 1 gente/objeto, 2 chão, 3 cacto, 4 folha, 5 capim, 6 pedra, 7 madeira, 8 parede, 9 telhado, 10 inscrição), G = distância em log.
const temClasse = !!(mundo && cena.filtro?.classes);
const rtClasse = temClasse ? new THREE.WebGLRenderTarget(W, H, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }) : null;
const matClasse = temClasse ? new THREE.ShaderMaterial({ uniforms: { classe: { value: 1 }, uT: { value: 0 }, clar: { value: new THREE.Vector3(0, 0, 0) }, escN: { value: cena.filtro?.nuvem?.escala ?? 0.016 }, velN: { value: cena.filtro?.nuvem?.vel ?? 0.018 }, cob: { value: cena.filtro?.nuvem?.cobertura ?? 0.5 }, bdDe: { value: cena.filtro?.borda?.de ?? 0 }, bdAte: { value: cena.filtro?.borda?.ate ?? 0 }, bdRuido: { value: cena.filtro?.borda?.ruido ?? 16 } },
  vertexShader: `#include <common>
    varying float vD; varying vec3 vW;
    void main(){
      #include <begin_vertex>
      #include <project_vertex>
      vec4 wp = vec4(transformed, 1.0);
      #ifdef USE_INSTANCING
        wp = instanceMatrix * wp;
      #endif
      vW = (modelMatrix * wp).xyz; vD = -mvPosition.z; }`,
  fragmentShader: comHash(`uniform float classe, uT, escN, velN, cob, bdDe, bdAte, bdRuido; uniform vec3 clar; varying float vD; varying vec3 vW;
    float h1(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float n1(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(h1(i), h1(i + vec2(1, 0)), f.x), mix(h1(i + vec2(0, 1)), h1(i + vec2(1, 1)), f.x), f.y); }
    float fb(vec2 p){ float v = 0.0, a = 0.5; for (int i = 0; i < 4; i++) { v += a * n1(p); p = p * 2.03 + 17.0; a *= 0.5; } return v; }
    void main(){
      float sh = 0.0;
      if (classe > 0.5) {
        sh = smoothstep(cob - 0.05, cob + 0.09, fb(vW.xz * escN + vec2(uT * velN, uT * velN * 0.45)));
        if (clar.z > 0.0) sh *= smoothstep(clar.z, clar.z * 2.2, distance(vW.xz, clar.xy));   // a clareira de sol abre em volta do assunto
      }
      // borda da gravura: perto do limite do mapa o mundo se dissolve na página
      float bd = 0.0;
      if (bdAte > 0.0 && classe > 0.5) bd = smoothstep(bdDe, bdAte, max(abs(vW.x), abs(vW.z)) + (fb(vW.xz * 0.06) - 0.5) * bdRuido);
      gl_FragColor = vec4(classe / 255.0, log(1.0 + max(vD, 0.0)) / log(701.0), sh, 1.0 - bd); }`, cena),
}) : null;
function classeDe(o) { let p = o; while (p) { if (p.userData && p.userData.classe !== undefined) return p.userData.classe; p = p.parent; } return 1; }
function renderClasse() {
  const { scene, camera } = mundo, fundo = scene.background, nevoa = scene.fog;
  scene.traverse((o) => { if (o.isMesh && !o.userData._cl) { o.userData._cl = true; const antes = o.onBeforeRender; o.onBeforeRender = function (r, s, c, g, mt, gr) { if (mt === matClasse) { mt.uniforms.classe.value = classeDe(o); mt.uniformsNeedUpdate = true; } else antes.call(this, r, s, c, g, mt, gr); }; } });
  matClasse.uniforms.uT.value = mundo.tempo.value;
  const cl = cena.filtro?.nuvem?.clareira; if (cl) { let k = cl[0]; for (const q of cl) if (q.t <= mundo.tempo.value) k = q; matClasse.uniforms.clar.value.set(k.pos[0], k.pos[1], k.raio); }
  scene.background = new THREE.Color(0); scene.fog = null; scene.overrideMaterial = matClasse;
  renderer.setRenderTarget(rtClasse); renderer.render(scene, camera);
  scene.overrideMaterial = null; scene.background = fundo; scene.fog = nevoa;
}
// abertura: página escrita → caixas → mundo (e o inverso no fim); antes dela, o livro 3D em cima da mesa
let abertura = null, livro = null, folhasLivro = null;
if (cena.livro) { folhasLivro = new Folhas(cena.livro); await folhasLivro.carregar(); livro = await construirLivro({ duracao: cena.duracao, ...cena.livro }, cena, renderer, folhasLivro); }
if (cena.abertura && mundo) abertura = await construirAbertura(cena.abertura, cena, [pos.final.uniforms.cel.value.x, pos.final.uniforms.cel.value.y], folhasLivro);
const P = abertura ? abertura.P : (livro ? cena.duracao : 0), XF = cena.livro?.costura ?? 0.5;
// na costura, a câmera do livro 3D anda junto com a do zoom 2D: as duas imagens coincidem e o movimento não para
if (abertura && livro) livro.seguirPose(P - XF, (t) => abertura.ent.pose(t - P));
const usarPassagem = (ps) => { const U = pos.final.uniforms; U.tPal.value = ps.tPal; U.nPal.value = ps.nPal; U.papel.value = ps.papel; U.tinta.value = ps.tinta; };
if (abertura) usarPassagem(abertura.ent);
const gl = renderer.getContext();
const pixels = new Uint8Array(W * H * 4);
let ws = null;
const canal = () => ws || (ws = new Promise((ok) => { const s = new WebSocket(`ws://${location.host}/quadros`); s.binaryType = 'arraybuffer'; s.onopen = () => ok(s); }));

const tempos = { mundo: 0, cena: 0, pos: 0, leitura: 0, envio: 0, n: 0 };
async function quadro(n, enviar = true) {
  let entrada; let t0m = performance.now(); const marca = (k) => { gl.finish(); const a = performance.now(); tempos[k] += a - t0m; t0m = a; };
  const tq = n / cena.qps;
  // o livro em cima da mesa; no fim, o zoom vetorial entra por cima dele
  if (livro && tq < P) {
    let m = 0;
    if (abertura && tq > P - XF) { abertura.ent.desenha(tq - P, tq); m = Math.min(1, Math.max(0, (tq - (P - XF)) / XF)); m = m * m * (3 - 2 * m); }
    livro.render(tq, abertura ? abertura.tela : null, m);
    if (!enviar) return;
    gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    const sL = await canal();
    while (sL.bufferedAmount > 64 * 1024 * 1024) await new Promise((r) => setTimeout(r, 2));
    sL.send(pixels); return;
  }
  // trecho só de página: nem precisa do mundo
  const psAb = abertura ? abertura.qual(tq) : null;
  const uAb = abertura ? abertura.u(tq) : null;
  if (psAb) usarPassagem(psAb);
  if (uAb !== null && uAb < psAb.Tc) {
    psAb.desenha(uAb, tq);
    renderer.setRenderTarget(null); renderer.render(abertura.cenaQ, abertura.camQ);
    if (!enviar) return;
    gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    const s0 = await canal();
    while (s0.bufferedAmount > 64 * 1024 * 1024) await new Promise((r) => setTimeout(r, 2));
    s0.send(pixels); return;
  }
  if (mundo) {
    if (abertura) {
      const gr = uAb !== null ? psAb.grade(uAb) : { S: 1, cor: 1 };
      pos.final.uniforms.escalaCel.value = gr.S; pos.final.uniforms.corCaixa.value = gr.cor;
    }
    mundo.atualizar(abertura ? abertura.tMundo(n / cena.qps) : n / cena.qps);
    const t = abertura ? abertura.tMundo(n / cena.qps) : n / cena.qps, am = curva(cena.asciiCurva, t, 1);
    luzDaSala(mundo.estado.emSala, am); if (cena._medir) marca('mundo');
    // quanto do modo textura entra, no tempo (o close inteiro vira textura e sai suave, sem faixa)
    if (matDir) matDir.uniforms.forca.value = T.forca * curva(cena.texturaCurva, t, 1);
    pos.final.uniforms.asciiMix.value = am;
    if (cena.ceuMolhaCurva) pos.final.uniforms.ceuMolha.value = curva(cena.ceuMolhaCurva, t, 2);
    pos.final.uniforms.mundoMix.value = am;
    pos.final.uniforms.expMult.value = 1 - curva(cena.escurecer, t, 0);
    pos.final.uniforms.vinheta.value = curva(cena.vinhetaCurva, t, 0);
    pos.final.uniforms.semente.value = n % 997;
    if (focoDef && temDir) atualizarFoco(t);
    composer.render(); if (temMascara) renderMascara(); if (temDir) renderDir(); if (temClasse) renderClasse(); if (cena._medir) marca('cena');
    entrada = composer.readBuffer.texture;
    // fusão entre duas salas: a segunda câmera renderiza à parte e as duas imagens se misturam
    if (mundo.estado.fusao > 0) {
      renderer.setRenderTarget(rtFusao); renderer.render(mundo.scene, mundo.estado.cameraB);
      matFusao.uniforms.tA.value = entrada; matFusao.uniforms.tB.value = rtFusao.texture; matFusao.uniforms.m.value = mundo.estado.fusao;
      renderer.setRenderTarget(rtMistura); renderer.render(cenaFusao, camFusao);
      entrada = rtMistura.texture;
    }
  } else {
    const buf = await (await fetch('/entrada')).arrayBuffer();
    texEntrada.image.data = new Uint8Array(buf); texEntrada.needsUpdate = true;
    entrada = texEntrada;
  }
  pos.render(entrada, temMascara ? rtMascara.texture : null, temDir ? rtDir.texture : null, temClasse ? rtClasse.texture : null, { foco: cena.focoTipo, t: n / cena.qps, camera: mundo ? mundo.camera : null }); if (cena._medir) marca('pos');
  if (!enviar) return;
  gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, pixels); if (cena._medir) marca('leitura');
  const s = await canal();
  while (s.bufferedAmount > 64 * 1024 * 1024) await new Promise((r) => setTimeout(r, 2));
  s.send(pixels); if (cena._medir) { marca('envio'); tempos.n++; }
}

// --- verificador de sumiços (motor mundo ... --sumicos): quem some ou surge dentro do quadro, sem renderizar ---
// Compara o estado de cada boneco, burro, carro e bandeira com o da amostra anterior; o que mudou e está na tela vira um evento.
const antesS = new Map(), vS = new THREE.Vector3(), dS = new THREE.Vector3();
function naTela(x, y, z) {
  const cam = mundo.camera; cam.getWorldDirection(dS);
  if (dS.dot(vS.set(x - cam.position.x, y - cam.position.y, z - cam.position.z)) <= 0) return null;
  vS.set(x, y, z).project(cam);
  return Math.abs(vS.x) <= 1 && Math.abs(vS.y) <= 1 ? [+vS.x.toFixed(3), +vS.y.toFixed(3)] : null;
}
function sumicos(n) {
  const tq = n / cena.qps;
  if (!mundo || (livro && tq < P)) { antesS.clear(); return null; }
  const psAb = abertura ? abertura.qual(tq) : null, uAb = abertura ? abertura.u(tq) : null;
  if (uAb !== null && uAb < psAb.Tc) { antesS.clear(); return null; }
  const t = abertura ? abertura.tMundo(tq) : tq;
  mundo.atualizar(t); mundo.camera.updateMatrixWorld();
  const sala = mundo.estado.emSala, ev = [];
  const marca = (k, nome, quem, vis, x, y, z) => {
    const a = antesS.get(k);
    if (a && a.vis !== vis && !sala) {
      const p = vis ? [x, y, z] : [a.x, a.y, a.z], tela = p[0] === undefined ? null : naTela(p[0], p[1] + 0.5, p[2]);
      if (tela) ev.push({ grupo: nome, quem, tipo: vis ? 'surge' : 'some', pos: p.map((q) => +q.toFixed(2)), tela });
    }
    antesS.set(k, vis ? { vis, x, y, z } : { vis, x: a?.x, y: a?.y, z: a?.z });
  };
  (globalThis.__figuras || []).forEach((g, gi) => {
    if (g.tipo === 'elenco') g.membros.forEach((m, i) => marca(gi + ':' + i, g.nome, m._rotulo ?? i, !!m._vis, m._x, m._y, m._z));
    else if (g.tipo === 'instancias') { const A = g.im.instanceMatrix.array; for (let i = 0; i < g.n; i++) { const e = i * 16, vis = !(A[e] === 0 && A[e + 5] === 0 && A[e + 10] === 0); marca(gi + ':' + i, g.nome, i, vis, A[e + 12], A[e + 13], A[e + 14]); } }
    else g.objs.forEach((o, i) => marca(gi + ':' + i, g.nome, i, o.visible, o.position.x, o.position.y, o.position.z));
  });
  return { t: +tq.toFixed(3), tm: +t.toFixed(3), ev };
}
const sumicosLote = (de, ate, passo = 2) => { const r = []; for (let n = de; n <= ate; n += passo) { const x = sumicos(n); if (x && x.ev.length) r.push({ n, ...x }); } return r; };

window.motor = { quadro, tempos, sumicosLote, pronto: true, gpu: (() => { const d = gl.getExtension('WEBGL_debug_renderer_info'); return d ? gl.getParameter(d.UNMASKED_RENDERER_WEBGL) : '?'; })() };

if (new URLSearchParams(location.search).has('ao_vivo') && mundo) {
  const t0 = performance.now(), total = Math.round(cena.duracao * cena.qps);
  const laco = () => { const n = Math.floor(((performance.now() - t0) / 1000) * cena.qps) % total; quadro(n, false); requestAnimationFrame(laco); };
  laco();
}
