// Super Parallax's renderer: a scene through headless Chrome, as stills, a video or a scene description.
//
//   node render.mjs still    <scene> --t 0[,2,4] [--scale 2] [--query q] [--out dir]           prints each PNG path
//   node render.mjs video    <scene> --from 0 --to 12 [--speed 1] [--fps 24] [--crf 20] [--threads 4] [--scale 2] [--query q]
//                             [--audio file --audioAt 0] [--out file.mp4]
//   node render.mjs describe <scene> [--samples 25 | --times 0,2,4] [--query q] [--out file.json]
//   node render.mjs probe    <scene> [--scale 2] [--query q] [--seconds 1] [--out file.json]   memory and speed, before a
//                             long render: three short stretches (start, middle, end), Chrome's footprint per frame
//
// A scene is a module in the project's scenes folder (<scene>.js). The project is the folder holding
// superparallax.json (or --root). Its "stage" entry says where scenes and stylesheets are:
//   "stage": {"scenes": "scenes", "css": ["assets/fonts.css"]}
// A local server gives the page the project's files at / and this folder at /sp/ (the engine, its frame page and
// lib/). Scenes import the engine from "/sp/stage.js" and helpers from "/sp/lib/…".
//
// --scale 2 renders at device pixel ratio 2 (3840×2160 from a 1920×1080 frame). Temporary files (Chrome's profile)
// go to <project>/.superparallax/tmp. Chrome: $SUPER_PARALLAX_CHROME, else Google Chrome's usual macOS path.
//
// Videos and probes run under a watchdog (watch.mjs): they pause while the system's memory pressure is high, and stop
// (exit 75, no partial file left) when it turns critical, when headless Chrome grows past --budget MB (default 6000
// at 4K, 3000 at 1080p: past that it is a leak in the scene), or when the process that started them is gone. Chrome
// runs on a pipe, so it can never outlive this process, and its profile is deleted however the render ends.
import http from 'node:http';
import { spawn } from 'node:child_process';
import { readFile, writeFile, mkdir, access, rm, readdir } from 'node:fs/promises';
import { extname, join, resolve, dirname } from 'node:path';
import puppeteer from 'puppeteer-core';
import { watch, Abort, footprintMB, treePids } from './watch.mjs';

const HERE = import.meta.dirname;
const [mode, scene, ...rest] = process.argv.slice(2);
const opt = {};
for (let i = 0; i < rest.length; i += 2) opt[rest[i].replace(/^--/, '')] = rest[i + 1] ?? '';
if (!['still', 'video', 'describe', 'probe'].includes(mode) || !scene) {
  console.error('usage: node render.mjs still|video|describe|probe <scene> [options] (see the top of this file)');
  process.exit(2);
}

async function exists(p) { try { await access(p); return true; } catch { return false; } }
async function findRoot(start) {
  for (let d = resolve(start); ; d = dirname(d)) {
    if (await exists(join(d, 'superparallax.json'))) return d;
    if (dirname(d) === d) return resolve(start);
  }
}
const ROOT = opt.root ? resolve(opt.root) : await findRoot(process.cwd());
const CFG = (await exists(join(ROOT, 'superparallax.json'))) ? JSON.parse(await readFile(join(ROOT, 'superparallax.json'), 'utf8')) : {};
const ST = typeof CFG.stage === 'object' && CFG.stage ? CFG.stage : {};
const SCENES = (opt.scenes ?? ST.scenes ?? 'scenes').replace(/^\/|\/$/g, '');
const CSS = (opt.css !== undefined ? opt.css.split(',') : ST.css || []).filter(Boolean).map((c) => '/' + c.replace(/^\//, ''));
const [FW, FH] = [1920, 1080];          // the stage's frame (stage.js W, H); --scale 2 makes 3840×2160
process.env.TMPDIR = join(ROOT, '.superparallax', 'tmp');                // never the system disk's /tmp
await mkdir(process.env.TMPDIR, { recursive: true });

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.png': 'image/png',
  '.webp': 'image/webp', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.woff2': 'font/woff2', '.woff': 'font/woff',
  '.ttf': 'font/ttf', '.svg': 'image/svg+xml', '.json': 'application/json' };
const fileFor = (urlPath) => {
  const p = decodeURIComponent(urlPath);
  return p.startsWith('/sp/') ? join(HERE, p.slice(4)) : join(ROOT, p);
};
const server = http.createServer(async (req, res) => {
  try { const p = fileFor(new URL(req.url, 'http://x').pathname); const body = await readFile(p); res.writeHead(200, { 'Content-Type': MIME[extname(p)] || 'application/octet-stream' }); res.end(body); }
  catch { res.writeHead(404); res.end(); }
}).listen(0);
const port = server.address().port;
const query = opt.query || '';
const frameUrl = (t) => `http://localhost:${port}/sp/frame.html?scene=${encodeURIComponent(`/${SCENES}/${scene}.js`)}`
  + `${CSS.length ? `&css=${encodeURIComponent(CSS.join(','))}` : ''}&t=${t}${query ? '&' + query : ''}`;

// Chrome's profile: one per render, deleted at the end; ones left by renders that were killed are cleared here
const alive = (pid) => { try { process.kill(pid, 0); return true; } catch { return false; } };
for (const d of await readdir(process.env.TMPDIR).catch(() => [])) {
  const m = d.match(/^sp-chrome-(\d+)$/);
  if (m && !alive(Number(m[1]))) await rm(join(process.env.TMPDIR, d), { recursive: true, force: true });
}
const PROFILE = join(process.env.TMPDIR, `sp-chrome-${process.pid}`);
const args = ['--force-gpu-mem-available-mb=2048', '--force-color-profile=srgb', ...(mode === 'still' ? ['--disable-gpu-vsync'] : [])];
const browser = await puppeteer.launch({ executablePath: process.env.SUPER_PARALLAX_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  headless: true, args, pipe: true, userDataDir: PROFILE });          // on a pipe, Chrome quits when this process does
let ffProc = null, partial = null;                                   // the encoder and its unfinished output, if any
async function cleanup() {
  try { ffProc?.kill('SIGKILL'); } catch { /* gone */ }
  try { browser.process()?.kill('SIGKILL'); } catch { /* gone */ }
  if (partial) await rm(partial, { force: true });
  await rm(PROFILE, { recursive: true, force: true });
}
for (const sig of ['SIGTERM', 'SIGINT', 'SIGHUP']) {
  process.on(sig, async () => { console.error(`${scene}: stopped (${sig})`); await cleanup(); process.exit(sig === 'SIGINT' ? 130 : 143); });
}
const page = await browser.newPage();
page.on('console', (m) => mode === 'still' && m.type() === 'error' && !/404/.test(m.text()) && console.error('[page]', m.text()));
page.on('pageerror', (e) => { console.error('[page]', e.message); process.exit(1); });
const scale = Number(opt.scale || 1);
await page.setViewport({ width: FW, height: FH, deviceScaleFactor: mode === 'describe' ? 1 : scale });
// the frame is the viewport: capture it as it is. (puppeteer's default captureBeyondViewport resizes the page for
// every screenshot, so Chrome rasterizes every layer whole, off-frame parts too: at 4K that took gigabytes of GPU memory)
const CLIP = { x: 0, y: 0, width: FW, height: FH };
const done = async (code = 0) => {
  await browser.close(); await rm(PROFILE, { recursive: true, force: true });
  server.closeAllConnections(); server.close(); process.exit(code);
};
const budgetMB = Number(opt.budget || process.env.SUPER_PARALLAX_CHROME_BUDGET_MB || (scale > 1 ? 6000 : 3000));
const stopped = async (e) => {                         // the watchdog stopped the render: say why, leave nothing behind
  console.error(`${scene}: STOPPED by the watchdog: ${e.message}`);
  await cleanup(); server.closeAllConnections(); server.close(); process.exit(75);
};

if (mode === 'still') {
  const times = String(opt.t ?? '0').split(',').map(Number);
  const out = resolve(opt.out || join(ROOT, '.superparallax', 'stills'));
  await page.goto(frameUrl(times[0]));
  await page.waitForFunction('window.__ready === true', { timeout: 60000 });
  await mkdir(out, { recursive: true });
  for (const t of times) {
    await page.evaluate((t) => window.renderAt(t), t);
    const f = join(out, `${scene}_t${String(t).replace('.', '_')}${scale > 1 ? '_4k' : ''}.png`);
    await page.screenshot({ path: f, clip: CLIP, captureBeyondViewport: false });
    console.log(f);
  }
  await done();
}

if (mode === 'video') {
  const from = Number(opt.from || 0), to = Number(opt.to || 10), fps = Number(opt.fps || 24);
  const speed = Number(opt.speed || 1);        // scene seconds per output second (below 1 stretches a scene to fill a longer slot)
  const out = resolve(opt.out || join(ROOT, '.superparallax', 'video', `${scene}_${from}-${to}.mp4`));
  await mkdir(dirname(out), { recursive: true });
  await page.goto(frameUrl(from));
  await page.waitForFunction('window.__ready === true', { timeout: 60000 });
  const audio = opt.audio ? ['-itsoffset', String(-(Number(opt.audioAt || 0))), '-i', resolve(opt.audio)] : [];
  partial = out;
  const ff = spawn('ffmpeg', ['-y', '-v', 'error', '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'png', '-i', '-', ...audio,
    '-map', '0:v', ...(opt.audio ? ['-map', '1:a', '-c:a', 'aac', '-b:a', '160k', '-shortest'] : []),
    // x264 on every core holds frames per thread: 2.4 GB at 4K. Four threads keep it under 1 GB (--threads to change)
    '-c:v', 'libx264', '-preset', 'medium', '-crf', String(opt.crf || 20), '-threads', String(opt.threads || 4),
    '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out], { stdio: ['pipe', 'inherit', 'inherit'] });
  ffProc = ff;
  const closed = new Promise((r, j) => ff.on('close', (c) => (c === 0 ? r() : j(new Error('ffmpeg ' + c)))));
  closed.catch(() => {});                  // when the watchdog or a signal kills the encoder, that is not a crash
  const n = Math.round((to - from) / speed * fps), t0 = Date.now();
  const dog = watch({ browser, budgetMB });
  try {
    for (let f = 0; f < n; f++) {
      await dog.gate();
      await page.evaluate((t) => window.renderAt(t), from + (f / fps) * speed);
      const png = await page.screenshot({ type: 'png', clip: CLIP, captureBeyondViewport: false, optimizeForSpeed: true });
      if (!ff.stdin.write(png)) await new Promise((r) => ff.stdin.once('drain', r));
      if (f % 96 === 0) console.log(`${scene} frame ${f}/${n} ${((Date.now() - t0) / (f + 1)) | 0}ms/f, Chrome ${dog.st.last} MB`);
    }
  } catch (e) {
    if (e instanceof Abort) await stopped(e);
    throw e;
  }
  dog.stop();
  ff.stdin.end(); await closed;
  partial = null;
  console.log(out);
  await done();
}

if (mode === 'describe') {
  // every layer's placement in the frame at sample times through the shot (format super-parallax/scene/1)
  await page.goto(frameUrl(0));
  await page.waitForFunction('window.__ready === true', { timeout: 60000 });
  const info = await page.evaluate(() => window.sceneInfo);
  const n = Number(opt.samples || 25), last = Math.max(0, info.duration - 1 / info.fps);
  const times = opt.times ? String(opt.times).split(',').map(Number) : Array.from({ length: n }, (_, i) => +(last * i / Math.max(1, n - 1)).toFixed(4));
  const layers = [];
  // fields that change over time become per-sample lists (affine, opacity, alpha, rect, zoom, blur); the rest are fixed
  const PER_T = { affine: 'affine', opacity: 'opacity', alpha: 'alpha', rect: 'rects', zoom: 'zooms', blur: 'blurs' };
  for (const [i, t] of times.entries()) {
    const ls = await page.evaluate((t) => window.describeAt(t), t);
    ls.forEach((l, j) => {
      if (!layers[j]) {
        layers[j] = {};
        for (const [k, v] of Object.entries(l)) if (!(k in PER_T) && v !== false && v !== null && v !== undefined) layers[j][k] = v;
        if (l.src) layers[j].src = fileFor(new URL(l.src).pathname);           // a served URL back to a file on disk
        for (const k of Object.keys(PER_T)) if (k in l) layers[j][PER_T[k]] = [];
      }
      for (const [k, list] of Object.entries(PER_T)) if (k in l) (layers[j][list] ||= [])[i] = l[k];   // (a draw places its image only once it shows)
    });
  }
  const seen = {};  // two layers from one file get distinct names
  for (const l of layers) { seen[l.name] = (seen[l.name] || 0) + 1; if (seen[l.name] > 1) l.name += `_${seen[l.name]}`; }
  const out = { schema: 'super-parallax/scene/1', scene, query, frame: [FW, FH], duration: info.duration, fps: info.fps, background: info.background, times, layers };
  const file = resolve(opt.out || join(ROOT, '.superparallax', 'frames', `${scene}.scene.json`));
  await mkdir(dirname(file), { recursive: true });
  await writeFile(file, JSON.stringify(out));
  console.log(file);
  await done();
}

if (mode === 'probe') {
  // memory and speed of this scene at this scale, before a long render: three short stretches (start, middle, end),
  // each frame rendered and captured as a video would be (not encoded), and Chrome's footprint every few frames
  await page.goto(frameUrl(0));
  await page.waitForFunction('window.__ready === true', { timeout: 60000 });
  const info = await page.evaluate(() => window.sceneInfo);
  const fps = Number(opt.fps || info.fps || 24), n = Math.max(2, Math.round(Number(opt.seconds || 1) * fps));
  const last = Math.max(0, info.duration - n / fps);
  const starts = [...new Set([0, last / 2, last].map((t) => +t.toFixed(3)))];
  const mem = async () => footprintMB(await treePids(browser.process().pid));
  const base = await mem();
  const dog = watch({ browser, budgetMB });
  const windows = [];
  let frames = 0, ms = 0;
  try {
    for (const from of starts) {
      const pts = [];
      for (let f = 0; f < n; f++) {
        await dog.gate();
        const t1 = Date.now();
        await page.evaluate((t) => window.renderAt(t), from + f / fps);
        await page.screenshot({ type: 'png', clip: CLIP, captureBeyondViewport: false, optimizeForSpeed: true });
        ms += Date.now() - t1; frames++;
        if (f % 6 === 0 || f === n - 1) pts.push([f, await mem()]);
      }
      // growth per frame: the least-squares slope through the samples
      const mx = pts.reduce((a, p) => a + p[0], 0) / pts.length, my = pts.reduce((a, p) => a + p[1], 0) / pts.length;
      const slope = pts.reduce((a, p) => a + (p[0] - mx) * (p[1] - my), 0) / (pts.reduce((a, p) => a + (p[0] - mx) ** 2, 0) || 1);
      windows.push({ from, to: +(from + n / fps).toFixed(3), start_mb: pts[0][1], end_mb: pts.at(-1)[1],
        peak_mb: Math.max(...pts.map((p) => p[1])), mb_per_frame: +slope.toFixed(1) });
    }
  } catch (e) {
    if (e instanceof Abort) await stopped(e);
    throw e;
  }
  dog.stop();
  const total = Math.round(info.duration * fps), msf = Math.round(ms / frames);
  const peak = Math.max(base, ...windows.map((w) => w.peak_mb));
  const worst = windows.reduce((a, w) => (w.mb_per_frame > a.mb_per_frame ? w : a));
  const leak = worst.mb_per_frame > 10 || peak > budgetMB;
  const verdict = leak
    ? `LEAK: Chrome grows ${worst.mb_per_frame} MB a frame at ${worst.from}–${worst.to} s (peak ${peak} MB, budget ${budgetMB}). `
      + 'Look for what the scene allocates every frame there: a canvas resized each frame, a filter or shadow on many '
      + 'separate draws, new images. Paint unfiltered and filter once; keep canvases at a fixed size.'
    : `ok: Chrome peaks at ${peak} MB and stays flat (worst ${worst.mb_per_frame} MB a frame), budget ${budgetMB} MB`;
  const res = { schema: 'super-parallax/probe/1', scene, query, scale, frame: [FW * scale, FH * scale], base_mb: base,
    peak_mb: peak, budget_mb: budgetMB, ms_per_frame: msf, frames: total, minutes: +(total * msf / 60000).toFixed(1),
    windows, leak, verdict };
  const file = resolve(opt.out || join(ROOT, '.superparallax', 'probe', `${scene}${scale > 1 ? '_' + scale + 'x' : ''}.json`));
  await mkdir(dirname(file), { recursive: true });
  await writeFile(file, JSON.stringify(res, null, 1));
  console.log(`${scene} at ${FW * scale}×${FH * scale}: ${verdict}`);
  console.log(`  ${msf} ms a frame without encoding: the whole scene (${total} frames) takes about ${res.minutes} min to render`);
  for (const w of windows) console.log(`  ${w.from}–${w.to} s: ${w.start_mb} → ${w.end_mb} MB (${w.mb_per_frame} MB a frame)`);
  console.log(file);
  await done(leak ? 3 : 0);
}
