"""Render slots: heavy jobs share the machine instead of piling up on it.

The person works on the same computer while renders run, so every heavy job takes slots from one machine-wide pool
before it starts, and waits when there aren't enough. A 1080p video takes one slot, a 4K video four (it has four
times the pixels), and an upscale takes them all. The pool is sized to the machine: one slot per 4 GB of memory, at
most half the cores (4 on a 16 GB Mac, so one 4K video or four 1080p videos at a time). $SUPER_PARALLAX_RENDER_SLOTS
overrides it.

Slots are flock()ed files, so a job that dies, however it dies, gives its slots back. A process that holds slots and
then execs (the `stage video` command becomes node) keeps them until it exits.

Any other job (a script, an ffmpeg graph, something new) runs through `run_guarded` (`super-parallax guard`): a slot,
low priority, and a watch on its memory every quarter second. A job that runs away with the memory (one wrong numpy
broadcast asked for 190 GB and crashed the person's session, 2026-10-15) is stopped in under a second.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import fcntl
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

TOOL = Path(__file__).resolve().parent.parent


def state_dir() -> Path:
    d = Path(os.environ.get("SUPER_PARALLAX_SLOTS_DIR") or TOOL / ".state" / "slots")
    d.mkdir(parents=True, exist_ok=True)
    return d


def capacity() -> int:
    env = os.environ.get("SUPER_PARALLAX_RENDER_SLOTS")
    if env:
        return max(1, int(env))
    try:
        mem_gb = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout) / 2**30
    except (ValueError, OSError):
        mem_gb = (os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")) / 2**30
    return max(1, min((os.cpu_count() or 2) // 2, int(mem_gb // 4)))


def weight_for(scale: float) -> int:
    """slots for one video at this scale (pixels relative to 1080p)"""
    return max(1, round(scale * scale))


class Busy(Exception):
    pass


class Slots:
    """with Slots(4, "video passy 4K"): …  (or .acquire() and keep them across exec with inheritable=True)"""

    def __init__(self, weight: int, what: str, wait: bool = True, log=None, inheritable: bool = False):
        self.cap = capacity()
        self.weight = max(1, min(int(weight), self.cap))
        self.what, self.wait, self.inheritable = what, wait, inheritable
        self.log = log or (lambda m: print(m, file=sys.stderr))
        self.fds: list[int] = []

    def _try(self) -> bool:
        got = []
        for i in range(self.cap):
            fd = os.open(state_dir() / f"slot{i}", os.O_RDWR | os.O_CREAT, 0o644)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                os.close(fd)
                continue
            os.ftruncate(fd, 0)
            os.write(fd, f"{os.getpid()} {self.what}\n".encode())
            got.append(fd)
            if len(got) == self.weight:
                self.fds = got
                return True
        for fd in got:                                       # all or nothing: never sit on part of what we need
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
        return False

    def acquire(self) -> "Slots":
        told = False
        while not self._try():
            if not self.wait:
                raise Busy(busy())
            if not told:
                self.log(f"super-parallax: waiting for {self.weight} of {self.cap} render slots "
                         f"(busy: {'; '.join(busy()) or 'freeing'})")
                told = True
            time.sleep(2)
        for fd in self.fds:
            os.set_inheritable(fd, self.inheritable)
        return self

    def release(self) -> None:
        for fd in self.fds:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
            except OSError:
                pass
        self.fds = []

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *exc):
        self.release()


def busy() -> list[str]:
    """what holds slots now"""
    out = []
    for f in sorted(state_dir().glob("slot*")):
        fd = os.open(f, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
        except BlockingIOError:
            text = f.read_text(errors="replace").strip()
            if text:
                out.append(text)
        finally:
            os.close(fd)
    return out


# ── any job, guarded

def _tree(root: int) -> list[int]:
    out = subprocess.run(["ps", "-axo", "pid=,ppid="], capture_output=True, text=True).stdout
    kids: dict[int, list[int]] = {}
    for line in out.splitlines():
        f = line.split()
        if len(f) == 2:
            kids.setdefault(int(f[1]), []).append(int(f[0]))
    seen, todo = [], [root]
    while todo:
        p = todo.pop()
        seen.append(p)
        todo.extend(kids.get(p, []))
    return seen


class _RUsage(ctypes.Structure):                  # rusage_info_v0 (<libproc.h>)
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(n, ctypes.c_uint64) for n in (
        "user_time", "system_time", "pkg_idle_wkups", "interrupt_wkups", "pageins", "wired_size", "resident_size",
        "phys_footprint", "proc_start_abstime", "proc_exit_abstime")]


try:
    _libproc = ctypes.CDLL(ctypes.util.find_library("proc") or "/usr/lib/libSystem.B.dylib")
except OSError:
    _libproc = None


def _footprint_mb(pids: list[int]) -> int:
    """the physical footprint of these processes in MB (Activity Monitor's Memory, compressed pages included). ps's RSS
    misses what macOS has compressed: a paused 4K encode showed 19 MB of RSS and held 5 GB."""
    total, ru = 0, _RUsage()
    for pid in pids:
        if _libproc is not None and _libproc.proc_pid_rusage(pid, 0, ctypes.byref(ru)) == 0:
            total += ru.phys_footprint
        else:                                            # no libproc: the resident size, the best ps knows
            out = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
            total += int(out) * 1024 if out.isdigit() else 0
    return total >> 20


def _signal(pid: int, sig) -> None:
    try:
        os.killpg(pid, sig)
    except (ProcessLookupError, PermissionError):     # the group is gone already (or only its zombie is left)
        pass


def pressure() -> int:
    """1 normal, 2 warning, 4 critical (macOS's memorystatus); 1 where it can't be read"""
    if os.environ.get("SUPER_PARALLAX_IGNORE_PRESSURE"):
        return 1
    try:
        r = subprocess.run(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"], capture_output=True, text=True)
        return int(r.stdout) or 1
    except (ValueError, OSError):
        return 1


SMALL_MB = 400   # a job this small runs on through memory pressure: pausing it would free nothing


def run_guarded(cmd: list[str], budget_mb: int = 3000, weight: int = 1, patience: float = 60.0,
                interval: float = .25, log=None, ride_high: bool = False) -> int:
    """Run cmd under nice, holding `weight` render slots, and watch its process tree's memory footprint: stopped for good
    (SIGKILL, exit 75) when it grows past budget_mb or the system's memory pressure turns critical. While pressure is
    high it waits to start; once running, it is paused (SIGSTOP) and stopped if pressure stays high for `patience` seconds; a job holding more than half
    its budget is stopped at once, since a paused job keeps its memory, and one under SMALL_MB runs on. weight 0 takes
    no render slot (for small jobs that shouldn't queue behind renders). ride_high: the person said go ahead, so high
    pressure neither pauses nor stops it (critical pressure and the budget still do). Returns the command's exit code."""
    log = log or (lambda m: print(m, file=sys.stderr))
    what = " ".join(cmd).replace("\n", " ")
    from contextlib import nullcontext
    with Slots(weight, f"guard: {what[:80]}", log=log) if weight > 0 else nullcontext():
        # start when the computer is calm: a job paused while it starts (a browser loading its page) often can't recover
        t0, told = time.monotonic(), False
        while not ride_high and pressure() >= 2:
            if time.monotonic() - t0 > patience:
                log(f"super-parallax guard: not started {what[:120]}: memory pressure stayed high for {patience:.0f} s")
                return 75
            if not told:
                log("super-parallax guard: memory pressure is high: waiting for it to ease before starting")
                told = True
            time.sleep(2)
        p = subprocess.Popen(["nice", "-n", "10", *cmd], start_new_session=True)
        high, paused, why = None, False, None
        try:
            while p.poll() is None:
                mb, level = _footprint_mb(_tree(p.pid)), pressure()
                if mb > budget_mb:
                    why = f"it reached {mb} MB, over its {budget_mb} MB budget (--budget raises it)"
                elif level >= 4:
                    why = f"the system's memory pressure turned critical (the job at {mb} MB)"
                elif ride_high:
                    pass
                elif level >= 2 and mb > budget_mb / 2:
                    why = (f"the system's memory pressure is high and the job holds {mb} MB, more than half its "
                           "budget (a paused job keeps its memory; run it when the computer is freer, or lighter)")
                elif level >= 2 and (paused or mb >= SMALL_MB):
                    high = high or time.monotonic()
                    if time.monotonic() - high > patience:
                        why = f"the system's memory pressure stayed high for {patience:.0f} s"
                    elif not paused:
                        _signal(p.pid, signal.SIGSTOP)
                        paused = True
                        log(f"super-parallax guard: memory pressure is high: paused ({mb} MB)")
                elif paused and level < 2:
                    _signal(p.pid, signal.SIGCONT)
                    high, paused = None, False
                    log("super-parallax guard: memory pressure back to normal: resumed")
                if why:
                    _signal(p.pid, signal.SIGKILL)
                    p.wait()
                    log(f"super-parallax guard: stopped {what[:120]}: {why}")
                    return 75
                time.sleep(interval)
        except BaseException:
            if p.poll() is None:
                _signal(p.pid, signal.SIGKILL)
                p.wait()
            raise
        return p.returncode
