"""Render slots: weights, all-or-nothing, waiting, and slots given back when the holder dies (even by exec + exit);
any job, guarded: stopped past its memory budget, its exit code passed through otherwise."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _offdisk  # noqa: E402,F401  (temp files off the system disk)

from super_parallax import guard  # noqa: E402

HOLD = """
import sys, time
sys.path.insert(0, {root!r})
from super_parallax.guard import Slots
s = Slots({w}, "test holder", inheritable=True).acquire()
print("held", flush=True)
os = __import__("os")
os.execvp("sleep", ["sleep", "30"])        # the slots stay with the exec'd process
"""


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.env = {k: os.environ.get(k) for k in ("SUPER_PARALLAX_SLOTS_DIR", "SUPER_PARALLAX_RENDER_SLOTS")}
        os.environ["SUPER_PARALLAX_SLOTS_DIR"] = self.dir
        os.environ["SUPER_PARALLAX_RENDER_SLOTS"] = "4"

    def tearDown(self):
        for k, v in self.env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def test_weights(self):
        self.assertEqual((guard.weight_for(1), guard.weight_for(2)), (1, 4))
        with guard.Slots(1, "a 1080p video"):
            with guard.Slots(3, "three more"):
                self.assertEqual(len(guard.busy()), 4)
                with self.assertRaises(guard.Busy):
                    guard.Slots(1, "one too many", wait=False).acquire()
            with self.assertRaises(guard.Busy):          # a 4K video needs all four: never part of them
                guard.Slots(4, "a 4K video", wait=False).acquire()
            self.assertEqual(guard.busy(), [f"{os.getpid()} a 1080p video"])
        with guard.Slots(4, "a 4K video", wait=False):
            pass

    def test_held_through_exec_and_given_back_on_death(self):
        root = str(Path(__file__).resolve().parent.parent)
        p = subprocess.Popen([sys.executable, "-c", HOLD.format(root=root, w=4)], stdout=subprocess.PIPE, text=True,
                             env=os.environ.copy())
        try:
            self.assertEqual(p.stdout.readline().strip(), "held")
            time.sleep(0.3)
            with self.assertRaises(guard.Busy):
                guard.Slots(1, "x", wait=False).acquire()
            self.assertTrue(all("test holder" in b for b in guard.busy()))
        finally:
            p.kill()
            p.wait()
        with guard.Slots(4, "after", wait=False):        # killed: everything back
            pass

    def test_guarded_job_stopped_past_its_budget(self):
        os.environ["SUPER_PARALLAX_IGNORE_PRESSURE"] = "1"
        try:
            grow = "import time\nb = []\nfor _ in range(60):\n    b.append(bytearray(20 << 20)); time.sleep(.05)\ntime.sleep(5)"
            t0 = time.monotonic()
            self.assertEqual(guard.run_guarded([sys.executable, "-c", grow], budget_mb=300, log=lambda m: None), 75)
            self.assertLess(time.monotonic() - t0, 4)          # stopped as it passed 300 MB, not after its sleep
            self.assertEqual(guard.run_guarded([sys.executable, "-c", "raise SystemExit(3)"], budget_mb=300), 3)
            with guard.Slots(4, "after", wait=False):          # its slot came back
                pass
        finally:
            os.environ.pop("SUPER_PARALLAX_IGNORE_PRESSURE", None)

    def test_footprint_and_signals_to_a_gone_job(self):
        self.assertGreater(guard._footprint_mb([os.getpid()]), 5)       # this interpreter, compressed pages included
        p = subprocess.Popen(["sleep", "30"], start_new_session=True)
        os.kill(p.pid, 9)
        time.sleep(.2)                                                   # a zombie: its group can't be signalled
        guard._signal(p.pid, 18)                                         # SIGCONT, no exception
        p.wait()
        guard._signal(p.pid, 9)                                          # reaped: still none


if __name__ == "__main__":
    unittest.main()
