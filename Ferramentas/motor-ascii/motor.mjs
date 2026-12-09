#!/usr/bin/env node
// Motor ASCII: mundo-diorama 3D ou filtro sobre vídeo/imagem → vídeo quadro a quadro, determinístico.
//   motor mundo <cena.json> [--saida x.mp4] [--formato 9:16] [--duracao s] [--semente n] [--celula px]
//                           [--quadro n --png x.png] [--de n --ate n] [--perfil master|previa] [--sem-ascii]
//                           [--sumicos [lista.json]]   (lista quem some ou surge dentro do quadro, sem renderizar)
//   motor filtro <vídeo|imagem> [--saida x] [--celula px] [--rampa "..."] [--perfil ...]
//   motor ver <cena.json>        abre um servidor para ver a cena tocando ao vivo no navegador
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawn, execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const RAIZ = process.env.MOTOR_RAIZ || path.resolve(AQUI, '../..');
const FERR = path.join(RAIZ, '.ferramentas/motor-ascii');
const require = createRequire(path.join(FERR, 'package.json'));
const FFMPEG = process.env.MOTOR_FFMPEG || 'ffmpeg';
const FFPROBE = process.env.MOTOR_FFPROBE || 'ffprobe';
const WIN = process.platform === 'win32';
// No PC, as cenas trazem caminhos do Mac: o clone da produtora tem o mesmo caminho, e a mídia de Projetos/ (atalhos no Mac) mora no NAS.
const NAS_PC = '//<IP-DO-NAS>/NAS ROLANDINHO';
function noPC(p) {
  if (!WIN || typeof p !== 'string') return p;
  p = p.normalize('NFC').replaceAll('\\', '/');
  if (p.startsWith('/Volumes/NAS ROLANDINHO/')) return NAS_PC + p.slice('/Volumes/NAS ROLANDINHO'.length);
  const m = p.match(/\/PRODUTORA ROLANDINHO\/Projetos\/(.+)$/), r = m && m[1];
  if (r && /(^|\/)(trabalho|BRUTOS|ARTE|ROTEIRO|saida)(\/|$)/.test(r)) return `${NAS_PC}/PRODUTORA ROLANDINHO/${/(^|\/)trabalho(\/|$)/.test(r) ? 'BANCADA' : 'ACERVO'}/${r}`;
  return p.startsWith('/Users/') ? 'C:' + p : p;
}

// ---------- argumentos ----------
const [cmd, alvo, ...resto] = process.argv.slice(2);
const op = {};
for (let i = 0; i < resto.length; i++) {
  const a = resto[i];
  if (!a.startsWith('--')) continue;
  const k = a.slice(2), v = resto[i + 1];
  if (v === undefined || v.startsWith('--')) op[k] = true; else { op[k] = v; i++; }
}
if (!cmd || !['mundo', 'filtro', 'ver'].includes(cmd) || !alvo) {
  console.log(fs.readFileSync(fileURLToPath(import.meta.url), 'utf8').split('\n').slice(1, 8).map((l) => l.replace(/^\/\/ ?/, '')).join('\n'));
  process.exit(1);
}

function tamanhoDe(formato, altura = 1080) {
  const [a, b] = String(formato || '16:9').split(':').map(Number);
  return a >= b ? [Math.round((altura * a) / b / 2) * 2, altura] : [altura, Math.round((altura * b) / a / 2) * 2];
}
function encodeOpcoes(perfil) {
  if (op.enc) return String(op.enc).split(/\s+/);   // opções de encode à mão (teste de codificador)
  try {
    const j = JSON.parse(WIN ? execFileSync('python', [path.join(RAIZ, 'Ferramentas/gpu/gpu.py'), 'encode', perfil, '--json'], { encoding: 'utf8' }) : execFileSync(path.join(RAIZ, 'Ferramentas/gpu/gpu'), ['encode', perfil, '--json'], { encoding: 'utf8' }));
    if (j.codificador?.startsWith('lib')) console.error(`[motor] encode na CPU (${j.codificador}): o /gpu ainda não tem veredito para "${perfil}" nesta máquina.`);
    return j.opcoes;
  } catch (e) {
    console.error('[motor] /gpu não respondeu; usando libx264.');
    return ['-c:v', 'libx264', '-preset', 'medium', '-crf', '14', '-pix_fmt', 'yuv420p'];
  }
}
function sonda(arq) {
  const j = JSON.parse(execFileSync(FFPROBE, ['-v', 'error', '-print_format', 'json', '-show_streams', '-show_format', arq], { encoding: 'utf8' }));
  const v = j.streams.find((s) => s.codec_type === 'video');
  const [a, b] = (v.avg_frame_rate || v.r_frame_rate || '30/1').split('/').map(Number);
  const qps = b ? a / b : 30;
  const quadros = Number(v.nb_frames) || Math.round(Number(j.format.duration || 0) * qps);
  return { w: v.width, h: v.height, qps, quadros, audio: j.streams.some((s) => s.codec_type === 'audio'), imagem: /png|mjpeg|webp|bmp|tiff/.test(v.codec_name) && quadros <= 1 };
}

// ---------- montar a cena ----------
let cena, saida, total, de = 0, ent = null;
if (cmd === 'filtro') {
  const info = sonda(alvo);
  const escalaSaida = op.altura ? Number(op.altura) / info.h : 1;
  const H = Math.round((info.h * escalaSaida) / 2) * 2, W = Math.round((info.w / info.h) * H / 2) * 2;
  cena = { modo: 'filtro', _tamanho: [W, H], qps: info.qps, filtro: {}, tiltshift: { forca: Number(op.tiltshift || 0) } };
  if (op.celula) cena.filtro.celula = Number(op.celula);
  if (op.rampa) cena.filtro.rampa = op.rampa;
  total = info.imagem ? 1 : info.quadros;
  const base = path.basename(alvo).replace(/\.[^.]+$/, '');
  saida = op.saida || path.join(path.dirname(alvo), `${base}_ascii.${info.imagem ? 'png' : 'mp4'}`);
  ent = { arq: alvo, info, W, H };
} else {
  cena = JSON.parse(fs.readFileSync(alvo, 'utf8'));
  if (cena.herda) {
    // a cena pode herdar o mundo de outra (mesmo mapa, outra câmera)
    const base = JSON.parse(fs.readFileSync(path.resolve(path.dirname(alvo), cena.herda), 'utf8'));
    cena = { ...base, ...cena, mundo: { ...base.mundo, ...cena.mundo }, filtro: { ...base.filtro, ...cena.filtro }, tiltshift: { ...base.tiltshift, ...cena.tiltshift } };
  }
  cena.formato = op.formato || cena.formato || '16:9';
  cena.qps = Number(op.qps || cena.qps || 60);
  cena.duracao = Number(op.duracao || cena.duracao || 5);
  if (op.semente) cena.semente = Number(op.semente);
  cena.filtro = cena.filtro || {};
  if (op.celula) cena.filtro.celula = Number(op.celula);
  if (op['sem-ascii']) cena.filtro.ascii = false;
  if (op.hash) cena.filtro.hash = op.hash;
  cena._medir = !!op.medir;
  cena._tamanho = tamanhoDe(cena.formato, op['4k'] ? 2160 : Number(op.altura || 1080));   // altura é o lado menor: 2160 dá 3840×2160 e 2160×3840
  // caminhos de mídia relativos à cena
  const abs = (q) => noPC(q.startsWith('/') ? q : path.resolve(path.dirname(alvo), q));
  for (const ins of cena.inscricoes || []) if (ins.imagem) ins.imagem = abs(ins.imagem);
  for (const sl of cena.salas || []) for (const k of ['imagem', 'profundidade', 'camadas']) if (sl[k]) sl[k] = abs(sl[k]);
  // imagens do livro (nas páginas do livro e das passagens)
  const imagensLivro = [];
  const blocosDe = (es) => (es || []).flatMap((e) => [...(e.esq?.blocos || []), ...(e.dir?.blocos || [])]).filter((b) => b.tipo === 'imagem');
  for (const b of [...blocosDe(cena.livro?.espalhos), ...blocosDe(cena.abertura?.espalho ? [cena.abertura.espalho] : []), ...blocosDe(cena.abertura?.saida?.espalho ? [cena.abertura.saida.espalho] : [])]) { b.arquivo = abs(b.arquivo); imagensLivro.push(b.arquivo); }
  cena._imagensLivro = imagensLivro;
  // foto cortada em camadas (camadas.py + preencher.py): fundo limpo, profundidade do chão e cartões
  for (const sl of cena.salas || []) if (sl.camadas) {
    const c = JSON.parse(fs.readFileSync(path.join(sl.camadas, 'cartoes.json'), 'utf8'));
    sl._camadas = { fundo: path.join(sl.camadas, 'fundo.png'), chao: path.join(sl.camadas, 'chao_prof.png'),
      cartoes: c.cartoes.map((k) => ({ ...k, arquivo: path.join(sl.camadas, k.arquivo) })) };
  }
  // Baskerville e Bradley Hand só existem no Mac: no PC o texto cairia em outra fonte, sem aviso. Cena do EP 01 fica no Mac; episódio novo usa cena.fontes
  if (WIN && !cena.fontes && !op['fonte-livre'] && (cena.livro || cena.abertura || (cena.inscricoes || []).some((i) => !i.forma))) { console.error('[motor] esta cena usa fonte do macOS: renderize no Mac, ou use cena.fontes (kit do formato).'); process.exit(3); }
  total = Math.round(cena.duracao * cena.qps);
  if (op.quadro !== undefined) { de = Number(op.quadro); total = de + 1; }
  if (op.de !== undefined) de = Number(op.de);
  if (op.ate !== undefined) total = Number(op.ate) + 1;
  saida = op.png || op.saida || alvo.replace(/\.json$/, '') + (op.quadro !== undefined ? `_q${de}.png` : '.mp4');
}
const midiaPermitida = new Set([...(cena._imagensLivro || []), ...(cena.inscricoes || []).filter((i) => i.imagem).map((i) => i.imagem), ...(cena.salas || []).flatMap((s) => [s.imagem, s.profundidade, ...(s._camadas ? [s._camadas.fundo, s._camadas.chao, ...s._camadas.cartoes.map((k) => k.arquivo)] : [])])]);

// ---------- ffmpeg: entrada (filtro) e saída ----------
const [W, H] = cena._tamanho;
const TAM = W * H * 4;
let leitor = null;
if (ent) {
  const dec = spawn(FFMPEG, ['-v', 'error', '-i', ent.arq, '-vf', `scale=${W}:${H}:flags=lanczos,vflip`, '-f', 'rawvideo', '-pix_fmt', 'rgba', '-'], { stdio: ['ignore', 'pipe', 'inherit'] });
  let fila = [], tamFila = 0, esperando = null, fim = false;
  dec.stdout.on('data', (b) => { fila.push(b); tamFila += b.length; if (tamFila > TAM * 4) dec.stdout.pause(); acorda(); });
  dec.stdout.on('end', () => { fim = true; acorda(); });
  function acorda() { if (esperando && (tamFila >= TAM || fim)) { const f = esperando; esperando = null; f(); } }
  leitor = async () => {
    while (tamFila < TAM && !fim) await new Promise((r) => { esperando = r; });
    if (tamFila < TAM) return null;
    const tudo = Buffer.concat(fila); const q = tudo.subarray(0, TAM); const sobra = tudo.subarray(TAM);
    fila = sobra.length ? [Buffer.from(sobra)] : []; tamFila = sobra.length;
    if (tamFila < TAM * 2) dec.stdout.resume();
    return Buffer.from(q);
  };
}

let enc = null, encFim = null;
function abrirSaida() {
  const ehPng = saida.endsWith('.png');
  const args = ['-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', `${W}x${H}`, '-r', String(cena.qps), '-i', '-'];
  if (ent && !ent.info.imagem && ent.info.audio && !ehPng) args.push('-i', ent.arq, '-map', '0:v', '-map', '1:a', '-c:a', 'aac', '-b:a', '256k', '-shortest');
  args.push('-vf', 'vflip');
  if (ehPng) args.push('-frames:v', '1', saida);
  else args.push(...encodeOpcoes(op.perfil || 'master'), '-movflags', '+faststart', saida);
  fs.mkdirSync(path.dirname(path.resolve(saida)), { recursive: true });
  enc = spawn(FFMPEG, args, { stdio: ['pipe', 'inherit', 'inherit'] });
  encFim = new Promise((r) => enc.on('close', r));
}

// ---------- servidor local ----------
const TIPOS = { '.ttf': 'font/ttf', '.js': 'text/javascript', '.mjs': 'text/javascript', '.html': 'text/html; charset=utf-8', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.glb': 'model/gltf-binary', '.gltf': 'model/gltf+json', '.bin': 'application/octet-stream', '.webp': 'image/webp' };
function servir(res, arq) {
  if (!fs.existsSync(arq) || fs.statSync(arq).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': TIPOS[path.extname(arq).toLowerCase()] || 'application/octet-stream', 'Cache-Control': 'no-store' });
  fs.createReadStream(arq).pipe(res);
}
const dentro = (base, rel) => { const p = path.resolve(base, '.' + path.posix.normalize('/' + rel)); return p.startsWith(base) ? p : null; };
const servidor = http.createServer(async (req, res) => {
  const u = new URL(req.url, 'http://x');
  const p = decodeURIComponent(u.pathname);
  try {
    if (p === '/' || p === '/index.html') return servir(res, path.join(AQUI, 'pagina/index.html'));
    if (p === '/cena.json') { res.writeHead(200, { 'Content-Type': 'application/json' }); return res.end(JSON.stringify(cena)); }
    if (p.startsWith('/pagina/')) return servir(res, dentro(path.join(AQUI, 'pagina'), p.slice(8)));
    if (p.startsWith('/three/')) return servir(res, dentro(path.join(FERR, 'node_modules/three'), p.slice(7)));
    if (p.startsWith('/fontes/')) return servir(res, dentro(path.join(AQUI, 'fontes'), p.slice(8)));
    if (p.startsWith('/assets/')) return servir(res, dentro(path.join(FERR, 'assets'), p.slice(8)));
    if (p === '/midia') { const m = u.searchParams.get('p'); if (!midiaPermitida.has(m)) { res.writeHead(403); return res.end(); } return servir(res, m); }
    if (p === '/entrada' && leitor) {
      const q = await leitor();
      if (!q) { res.writeHead(410); return res.end(); }
      res.writeHead(200, { 'Content-Type': 'application/octet-stream' }); return res.end(q);
    }
    res.writeHead(404); res.end();
  } catch (e) { console.error(e); res.writeHead(500); res.end(String(e)); }
});
// Quadros prontos chegam por WebSocket, em ordem; o socket pausa quando o ffmpeg não dá conta.
let recebidos = 0, avisaRecebidos = null;
const { WebSocketServer } = require('ws');
new WebSocketServer({ server: servidor, path: '/quadros', maxPayload: 1 << 30 }).on('connection', (ws) => {
  ws.on('message', (dado) => {
    if (!enc) return;
    if (!enc.stdin.write(dado)) { ws._socket.pause(); enc.stdin.once('drain', () => ws._socket.resume()); }
    recebidos++; if (avisaRecebidos) avisaRecebidos();
  });
});
await new Promise((r) => servidor.listen(Number(op.porta || 0), '127.0.0.1', r));
const URLBASE = `http://127.0.0.1:${servidor.address().port}`;

if (cmd === 'ver') {
  console.log(`Ao vivo: ${URLBASE}/?ao_vivo   (Ctrl+C para parar)`);
} else {
  // ---------- Chrome sem janela, com GPU ----------
  const puppeteer = require('puppeteer-core');
  const chrome = process.env.MOTOR_CHROME || (() => {
    const base = path.join(RAIZ, '.ferramentas/chrome/chrome-headless-shell');
    const ach = (d) => { for (const f of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, f.name); if (f.isDirectory()) { const r = ach(p); if (r) return r; } else if (f.name === 'chrome-headless-shell' || f.name === 'chrome-headless-shell.exe') return p; } };
    return ach(base);
  })();
  const nav = await puppeteer.launch({
    executablePath: chrome, headless: 'shell',
    args: [WIN ? '--use-angle=d3d11' : '--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-webgl', '--disable-gpu-sandbox', `--window-size=${W},${H}`, '--disable-background-timer-throttling', '--disable-renderer-backgrounding'],
    defaultViewport: { width: W, height: H },
    protocolTimeout: 600000,
  });
  const pag = await nav.newPage();
  pag.on('console', (m) => { if (['error', 'warn'].includes(m.type())) console.error('[página]', m.text()); });
  pag.on('pageerror', (e) => console.error('[página]', e.message));
  // sem sorteio do relógio: o ruído do GTAO (three) usa Math.random, e cada execução saía com pixels diferentes
  await pag.evaluateOnNewDocument(() => { let s = 1897; window.__sementeFixa = () => { s = 1897; }; Math.random = () => { s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; });
  await pag.goto(URLBASE + '/', { waitUntil: 'load' });
  await pag.waitForFunction('window.motor && window.motor.pronto', { timeout: 300000 });
  const gpu = await pag.evaluate('window.motor.gpu');
  console.error(`[motor] ${W}x${H} @ ${cena.qps} qps, quadros ${de}..${total - 1}, GPU: ${gpu}`);
  if (/swiftshader|llvmpipe/i.test(gpu)) console.error('[motor] AVISO: WebGL em software; vai ficar lento.');
  if (op.sumicos) {
    // verificador: só atualiza o mundo, sem renderizar, e lista quem some ou surge dentro do quadro
    const passo = Number(op.passo || 2), lista = [];
    for (let k = de; k < total; k += 600) lista.push(...await pag.evaluate((a, b, c) => window.motor.sumicosLote(a, b, c), k, Math.min(total - 1, k + 599), passo));
    const evs = lista.flatMap((q) => q.ev.map((e) => ({ n: q.n, t: q.t, tm: q.tm, ...e })));
    // agrupa: mesmo grupo e tipo, a menos de 0,6 s um do outro
    const blocos = [];
    for (const e of evs) { const b = blocos.find((x) => x.grupo === e.grupo && x.tipo === e.tipo && e.t - x.ate <= 0.6); if (b) { b.ate = e.t; b.n++; b.quem.add(String(e.quem).split(':').slice(-1)[0]); b.tela.push(e.tela); } else blocos.push({ grupo: e.grupo, tipo: e.tipo, de: e.t, ate: e.t, n: 1, quem: new Set([String(e.quem).split(':').slice(-1)[0]]), tela: [e.tela], pos: e.pos }); }
    const resumo = blocos.map((b) => ({ grupo: b.grupo, tipo: b.tipo, de: b.de, ate: b.ate, n: b.n, papeis: [...b.quem].slice(0, 6), tela: [Math.min(...b.tela.map((q) => q[0])), Math.max(...b.tela.map((q) => q[0])), Math.min(...b.tela.map((q) => q[1])), Math.max(...b.tela.map((q) => q[1]))].map((q) => +q.toFixed(2)), pos: b.pos }));
    const out = { cena: path.resolve(alvo), quadros: [de, total - 1], qps: cena.qps, passo, eventos: evs.length, blocos: resumo, todos: op.todos ? evs : undefined };
    if (typeof op.sumicos === 'string') fs.writeFileSync(op.sumicos, JSON.stringify(out, null, 1));
    console.log(JSON.stringify({ cena: path.basename(alvo), eventos: evs.length, blocos: resumo.map((b) => `${b.de.toFixed(2)}–${b.ate.toFixed(2)} s · ${b.tipo} · ${b.grupo} · ${b.n}× (${b.papeis.join(', ')}) · tela x ${b.tela[0]}..${b.tela[1]} y ${b.tela[2]}..${b.tela[3]}`) }, null, 1));
    await nav.close(); servidor.close(); process.exit(0);
  }
  abrirSaida();
  const t0 = Date.now();
  for (let n = de; n < total; n++) {
    await pag.evaluate((k) => window.motor.quadro(k), n);
    if ((n - de) % 60 === 0 || n === total - 1) {
      const fps = (n - de + 1) / ((Date.now() - t0) / 1000);
      process.stderr.write(`\r[motor] quadro ${n + 1}/${total}  ${fps.toFixed(1)} q/s   `);
    }
  }
  while (recebidos < total - de) await new Promise((r) => { avisaRecebidos = r; });
  process.stderr.write('\n');
  if (op.medir) console.error('[motor] ms por quadro:', JSON.stringify(await pag.evaluate(() => { const t = window.motor.tempos; return Object.fromEntries(Object.entries(t).map(([k, v]) => [k, k === 'n' ? v : +(v / t.n).toFixed(1)])); })));
  enc.stdin.end();
  await encFim;
  await nav.close();
  servidor.close();
  console.log(path.resolve(saida));
  process.exit(0);
}
