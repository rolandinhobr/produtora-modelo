// The renderer's watchdog: keeps a render from freezing the person's computer.
//
// Every few seconds it reads headless Chrome's physical footprint (its whole process tree, GPU memory included: what
// Activity Monitor shows as Memory, not ps's RSS) and the system's memory pressure. The render pauses while pressure
// is high, and stops when pressure turns critical or stays high, when Chrome grows past its budget (a leak in the
// scene), or when the process that started the render is gone.
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';

const run = promisify(execFile);
const UNIT = { B: 1 / 1048576, K: 1 / 1024, M: 1, G: 1024 };

export class Abort extends Error {}

export async function treePids(root) {
  const { stdout } = await run('ps', ['-axo', 'pid=,ppid=']);
  const kids = new Map();
  for (const line of stdout.trim().split('\n')) {
    const [p, pp] = line.trim().split(/\s+/).map(Number);
    if (!kids.has(pp)) kids.set(pp, []);
    kids.get(pp).push(p);
  }
  const out = [], todo = [root];
  while (todo.length) { const p = todo.pop(); out.push(p); todo.push(...(kids.get(p) || [])); }
  return out;
}

// the physical footprint of these processes, in MB (macOS top's MEM column)
export async function footprintMB(pids) {
  const want = new Set(pids);
  const { stdout } = await run('top', ['-l', '1', '-stats', 'pid,mem'], { maxBuffer: 1 << 24 });
  let mb = 0;
  for (const line of stdout.split('\n')) {
    const m = line.trim().match(/^(\d+)\s+([\d.]+)([BKMG])/);
    if (m && want.has(Number(m[1]))) mb += parseFloat(m[2]) * UNIT[m[3]];
  }
  return Math.round(mb);
}

// 1 normal, 2 warning, 4 critical (macOS's memorystatus); 1 where it can't be read
export async function pressure() {
  if (process.env.SUPER_PARALLAX_IGNORE_PRESSURE) return 1;          // tests that are about something else
  try { return Number((await run('sysctl', ['-n', 'kern.memorystatus_vm_pressure_level'])).stdout) || 1; }
  catch { return 1; }
}

export function watch({ browser, budgetMB, log = console.error, patience = 90000,
  interval = Number(process.env.SUPER_PARALLAX_WATCH_MS || 3000) }) {
  const st = { last: 0, peak: 0, pressure: 1, high: null, abort: null };
  let busy = false;
  const tick = async () => {
    if (busy || st.abort) return;
    busy = true;
    try {
      if (process.ppid === 1) st.abort = 'the process that started this render is gone';
      const mb = await footprintMB(await treePids(browser.process().pid));
      st.last = mb; st.peak = Math.max(st.peak, mb);
      if (budgetMB && mb > budgetMB) {
        st.abort = `headless Chrome reached ${mb} MB, over its ${budgetMB} MB budget: probably a leak in the scene `
          + '(measure it with `super-parallax stage probe SCENE --scale …`; --budget raises the limit)';
      }
      st.pressure = await pressure();
      if (st.pressure >= 4) st.abort = `the system's memory pressure is critical (Chrome at ${mb} MB)`;
      st.high = st.pressure >= 2 ? (st.high ?? Date.now()) : null;
      if (st.high && Date.now() - st.high > patience) st.abort = `memory pressure stayed high for ${patience / 1000} s`;
    } catch { /* a missed sample is fine */ }
    busy = false;
  };
  const timer = setInterval(tick, interval);
  tick();
  return {
    st,
    tick,
    // before each frame: waits while memory pressure is high; throws Abort when the render must stop
    async gate() {
      let paused = false;
      while (!st.abort && st.pressure >= 2) {
        if (!paused) { log(`memory pressure is high: paused (Chrome at ${st.last} MB)`); paused = true; }
        await new Promise((r) => setTimeout(r, 2000));
        await tick();
      }
      if (st.abort) throw new Abort(st.abort);
      if (paused) log('memory pressure back to normal: resumed');
    },
    stop() { clearInterval(timer); },
  };
}
