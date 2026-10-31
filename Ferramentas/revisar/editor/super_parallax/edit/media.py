"""What the editor page needs besides the timeline: waveform peaks, thumbnails, re-running the project's plan, and
rendering its mix and its stale shots.

Peaks and thumbnails come from ffmpeg and are cached in <project>/.superparallax/edit-cache/. The plan runs in a
background thread after the director's edits settle (a short debounce), so dragging stays smooth and the page then
reloads the timeline the plan rewrote. If the project has a `mix` command, the exact mix follows the plan (about as
long as the project's mixer takes); a newer edit cancels a mix in progress and starts again. If the project has a
`render` command, shots whose render no longer matches the plan (`stale`) render themselves once the edits have
settled (`render_delay`, 20 s by default); the plan then re-runs, and the page shows the new renders.
"""
from __future__ import annotations

import array
import hashlib
import json
import os
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path

from .. import adapter

PEAK_RATE = 100     # peaks per second of audio


def audio_key(timeline: Path) -> str | None:
    """A digest of everything in the timeline that the mix depends on (the sound tracks, length, ducking), so a change
    that only touches the picture (a moved cut with nothing hanging on it, a reframing) keeps the mix it has."""
    try:
        tl = json.loads(Path(timeline).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    keep = {k: tl.get(k) for k in ("length", "duck")}
    keep["tracks"] = [t for t in tl.get("tracks", []) if t.get("kind") == "audio"]
    return hashlib.sha1(json.dumps(keep, sort_keys=True).encode()).hexdigest()


def cache_dir(root: Path) -> Path:
    d = root / ".superparallax" / "edit-cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _key(p: Path, extra: str = "") -> str:
    st = p.stat()
    return hashlib.sha1(f"{p}|{st.st_size}|{st.st_mtime}|{extra}".encode()).hexdigest()[:16]


def peaks(root: Path, src: Path) -> dict:
    """{"rate": 100, "peaks": [0..255, …]}: the loudest sample in each 10 ms, for the whole file."""
    out = cache_dir(root) / f"peaks_{_key(src)}.json"
    if out.exists():
        return json.loads(out.read_text())
    if not shutil.which("ffmpeg"):
        return {"rate": PEAK_RATE, "peaks": []}
    sr = 8000
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                         capture_output=True).stdout
    a = array.array("h")
    a.frombytes(raw[: len(raw) // 2 * 2])
    step = sr // PEAK_RATE
    pk = []
    for i in range(0, len(a), step):
        chunk = a[i:i + step]
        m = max(max(chunk), -min(chunk)) if chunk else 0
        pk.append(min(255, round((m / 32768) ** 0.6 * 255)))   # a gentle curve so quiet passages still show
    res = {"rate": PEAK_RATE, "peaks": pk, "duration": len(a) / sr}
    out.write_text(json.dumps(res))
    return res


def thumb(root: Path, video: Path, t: float, height: int = 90) -> Path | None:
    out = cache_dir(root) / f"thumb_{_key(video, f'{t:.2f}|{height}')}.jpg"
    if out.exists():
        return out
    if not shutil.which("ffmpeg"):
        return None
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0, t):.3f}", "-i", str(video), "-frames:v", "1",
                    "-vf", f"scale=-2:{height}", "-q:v", "4", str(out)], capture_output=True)
    return out if out.exists() else None


class PlanRunner:
    """Run the project's `plan` command after edits settle, then its `mix`. One run at a time; edits during a run
    queue one more (and cancel a mix in progress, which would be stale anyway)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.state: dict[str, dict] = {}     # session id -> {"running", "pending", "at", "ok", "error", "secs", "mix"}
        self.procs: dict[str, subprocess.Popen] = {}

    def status(self, sid: str) -> dict:
        out = {k: v for k, v in self.state.get(sid, {}).items() if k not in ("pending_since", "render")}
        r = self.state.get(sid, {}).get("render")
        if r:
            out["render"] = {k: v for k, v in r.items() if k not in ("thread",)}
            out["render"]["waiting"] = bool(r.get("thread") and not r.get("running"))
        return out

    def request(self, sid: str, root: Path, cfg: dict, timeline: Path, delay: float = 0.35, plan: bool = True) -> bool:
        if not cfg.get("plan" if plan else "mix"):
            return False
        with self.lock:
            st = self.state.setdefault(sid, {})
            st["pending_since"] = time.time()
            st["skip_plan"] = not plan and not st.get("pending")
            proc = self.procs.get(sid)
            if proc and proc.poll() is None:            # a mix of the old plan: stop it
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    pass
            if st.get("running") or st.get("pending"):
                st["pending"] = True
                return True
            st["pending"] = True
        threading.Thread(target=self._loop, args=(sid, root, cfg, timeline, delay), daemon=True).start()
        return True

    def _loop(self, sid, root, cfg, timeline, delay):
        while True:
            while time.time() - self.state[sid]["pending_since"] < delay:   # let a drag settle
                time.sleep(0.05)
            with self.lock:
                st = self.state[sid]
                skip_plan = st.pop("skip_plan", False)
                st.update(pending=False, running=True, planning=not skip_plan)
            ok, err, t0 = True, None, time.time()
            if not skip_plan:
                try:
                    adapter.run(root, cfg, "plan", timeline=timeline)
                except SystemExit as e:
                    ok, err = False, str(e)[-1500:]
                with self.lock:                          # still `running` while the mix follows
                    st.update(planning=False, ok=ok, error=err, at=time.time(), secs=round(time.time() - t0, 2))
            if ok and cfg.get("mix") and not st.get("pending"):
                self._mix(sid, root, cfg, timeline)
            with self.lock:
                st["running"] = False
                if not st.get("pending"):
                    break
        if ok:
            self.poke_render(sid, root, cfg, timeline)

    # ------------------------------------------------------------------ stale shots render themselves
    def poke_render(self, sid, root, cfg, timeline):
        """(Re)start the wait before rendering stale shots: the director may still be editing."""
        if not cfg.get("auto_render", True) or not adapter.render_command(cfg, "src"):
            return
        with self.lock:
            st = self.state.setdefault(sid, {})
            r = st.setdefault("render", {})
            r["due"] = time.time() + float(cfg.get("render_delay", 20))
            if r.get("thread"):
                return
            r["thread"] = True
        threading.Thread(target=self._render_loop, args=(sid, root, cfg, timeline), daemon=True).start()

    def _render_loop(self, sid, root, cfg, timeline):
        st = self.state[sid]
        r = st["render"]
        tried: dict[str, str] = {}
        try:
            while True:
                while time.time() < r["due"] or st.get("running") or st.get("pending"):
                    time.sleep(0.5)
                todo = stale_shots(timeline)
                todo = {k: v for k, v in todo.items() if tried.get(k) != v}   # a render that didn't clear it: stop
                if not todo:
                    r.update(running=False, waiting=False)
                    return
                shots = sorted(todo)
                with self.lock:
                    r.update(running=True, shots=shots, started=time.time(), log="", error=None)
                t0 = time.time()
                cmd = adapter.command(root, cfg, "render", template=adapter.render_command(cfg, "src"),
                                      shots=",".join(shots), timeline=timeline, version="src")
                proc = subprocess.Popen(cmd, shell=True, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, start_new_session=True, preexec_fn=adapter.gentle, env=adapter.env(root))
                tail = []
                for line in proc.stdout:
                    tail = (tail + [line.rstrip()])[-40:]
                    r["log"] = line.strip()[-200:]
                proc.wait()
                tried.update(todo)
                with self.lock:
                    r.update(running=False, at=time.time(), secs=round(time.time() - t0, 1), ok=proc.returncode == 0,
                             error=None if proc.returncode == 0 else "\n".join(tail)[-1500:], rendered=shots)
                if proc.returncode:
                    return
                # the plan compares the new renders with itself; the page reloads the timeline it writes
                try:
                    adapter.run(root, cfg, "plan", timeline=timeline)
                except SystemExit as e:
                    r.update(ok=False, error=str(e)[-1500:])
                    return
        finally:
            with self.lock:
                r["thread"] = False
                r["running"] = False


    def _mix(self, sid, root, cfg, timeline):
        st = self.state[sid]
        d = cache_dir(root) / "mix"
        d.mkdir(exist_ok=True)
        n = st.get("mix", {}).get("n", 0) + 1
        out = d / f"{sid}_{n}"
        try:
            tl_rev = Path(timeline).stat().st_mtime
        except FileNotFoundError:
            tl_rev = 0.0
        key, prev = audio_key(timeline), st.get("mix", {})
        if key and prev.get("ok") and prev.get("key") == key and Path(prev.get("file", "")).exists():
            with self.lock:                                # the sound didn't change: the mix still holds
                prev["tl_rev"] = tl_rev
            return
        mix = {**prev, "running": True, "n": n, "started": time.time()}
        with self.lock:
            st["mix"] = mix
        t0 = time.time()
        try:
            cmd = adapter.command(root, cfg, "mix", out=out, timeline=timeline)
        except SystemExit as e:
            mix.update(running=False, ok=False, error=str(e))
            return
        proc = subprocess.Popen(cmd, shell=True, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                start_new_session=True, preexec_fn=adapter.gentle, env=adapter.env(root))
        self.procs[sid] = proc
        _, errout = proc.communicate()
        wav = Path(f"{out}.wav")
        with self.lock:
            if proc.returncode == 0 and wav.exists():
                mix.update(running=False, ok=True, error=None, file=str(wav), tl_rev=tl_rev, at=time.time(),
                           secs=round(time.time() - t0, 1), key=key)
                for old in d.glob(f"{sid}_*"):            # keep this mix and the one before it
                    try:
                        k = int(old.name.split("_")[1].split(".")[0])
                    except (IndexError, ValueError):
                        continue
                    if k < n - 1:
                        old.unlink(missing_ok=True)
            elif proc.returncode in (-signal.SIGTERM, 143):
                mix.update(running=False)                  # cancelled by a newer edit
            else:
                mix.update(running=False, ok=False, error=(errout or "")[-1500:])


def stale_shots(timeline) -> dict:
    """{scene: why} for the shots switched on whose render no longer matches the plan"""
    try:
        tl = json.loads(Path(timeline).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {c["scene"]: c["stale"] for t in tl.get("tracks", []) if t.get("kind") == "picture"
            for c in t.get("clips", []) if c.get("stale") and c.get("scene") and not c.get("disabled")}


RUNNER = PlanRunner()
