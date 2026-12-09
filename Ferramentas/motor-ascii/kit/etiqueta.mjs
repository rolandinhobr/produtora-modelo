#!/usr/bin/env node
// Etiqueta "E SE" por língua: papel rasgado com a palavra a lápis, em PNG transparente do tamanho do quadro.
//   node kit/etiqueta.mjs "WHAT IF" saida.png [--altura 2160] [--formato 9:16]
import fs from 'node:fs'; import path from 'node:path'; import { createRequire } from 'node:module'; import { fileURLToPath } from 'node:url';
const AQUI = path.dirname(fileURLToPath(import.meta.url)), RAIZ = process.env.MOTOR_RAIZ || path.resolve(AQUI, '../../..'), FERR = path.join(RAIZ, '.ferramentas/motor-ascii');
const require = createRequire(path.join(FERR, 'package.json')), puppeteer = require('puppeteer-core');
const [texto, saida, ...r] = process.argv.slice(2), op = (n, d) => (r.includes(n) ? r[r.indexOf(n) + 1] : d);
const alt = Number(op('--altura', 2160)), vert = op('--formato', '16:9') === '9:16', W = vert ? alt : Math.round(alt * 16 / 9), H = vert ? Math.round(alt * 16 / 9) : alt, e = alt / 1080;
const chrome = process.env.MOTOR_CHROME || (() => { const ach = (d) => { for (const f of fs.readdirSync(d, { withFileTypes: true })) { const p = path.join(d, f.name); if (f.isDirectory()) { const q = ach(p); if (q) return q; } else if (/^chrome-headless-shell(\.exe)?$/.test(f.name)) return p; } }; return ach(path.join(RAIZ, '.ferramentas/chrome/chrome-headless-shell')); })();
const fonte = fs.readFileSync(path.join(AQUI, '../fontes/Caveat.ttf')).toString('base64');
const nav = await puppeteer.launch({ executablePath: chrome, headless: 'shell' }), pag = await nav.newPage();
await pag.setViewport({ width: W, height: H });
await pag.setContent(`<style>@font-face{font-family:Caveat;src:url(data:font/ttf;base64,${fonte});font-weight:400 700}html,body{margin:0;background:transparent}</style><canvas id=c width=${W} height=${H}></canvas>`);
await pag.evaluate(async (texto, W, H, e) => {
  await document.fonts.load('700 80px Caveat'); const g = document.getElementById('c').getContext('2d');
  let s = 1815; const rnd = () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
  g.font = `700 ${84 * e}px Caveat`; const tw = g.measureText(texto).width, w = Math.max(280 * e, tw + 90 * e), h = 138 * e, x = W - w - 66 * e, y = 58 * e;
  g.save(); g.translate(x + w / 2, y + h / 2); g.rotate(0.012); g.translate(-w / 2, -h / 2);
  const borda = (px, py, qx, qy, n) => { for (let i = 1; i <= n; i++) { const u = i / n; g.lineTo(px + (qx - px) * u + (rnd() - 0.5) * 5 * e, py + (qy - py) * u + (rnd() - 0.5) * 5 * e); } };
  g.shadowColor = 'rgba(40,24,10,.45)'; g.shadowBlur = 8 * e; g.shadowOffsetX = 3 * e; g.shadowOffsetY = 6 * e; g.fillStyle = '#ecdfc0';
  g.beginPath(); g.moveTo(0, 0); borda(0, 0, w, 0, 40); borda(w, 0, w, h, 16); borda(w, h, 0, h, 40); borda(0, h, 0, 0, 16); g.closePath(); g.fill();
  g.shadowColor = 'transparent'; g.fillStyle = '#c0281c'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(texto, w / 2, h * 0.46);
  g.strokeStyle = '#c0281c'; g.lineWidth = 4 * e; g.lineCap = 'round'; g.beginPath(); g.moveTo((w - tw) / 2 - 8 * e, h * 0.76); g.quadraticCurveTo(w / 2, h * 0.82, (w + tw) / 2 + 8 * e, h * 0.74); g.stroke(); g.restore();
}, texto, W, H, e);
await pag.screenshot({ path: saida, omitBackground: true, type: 'png' }); await nav.close(); console.log(path.resolve(saida));
