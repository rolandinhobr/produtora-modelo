"""The stage: a tiny project with one scene (a coloured plane that the camera moves over, and a hidden layer), rendered
through stage/render.mjs as a still and described as a scene. Needs node, the installed renderer and Chrome."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _offdisk  # noqa: E402,F401  (temp files off the system disk)

from super_parallax import adapter  # noqa: E402

CHROME = os.environ.get("SUPER_PARALLAX_CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
# the watchdog samples every second; the system's own memory pressure is left out of these tests (it pauses renders)
ENV = {**os.environ, "SUPER_PARALLAX_WATCH_MS": "1000", "SUPER_PARALLAX_IGNORE_PRESSURE": "1"}
READY = bool(shutil.which("node")) and (adapter.STAGE_DIR / "node_modules" / "puppeteer-core").exists() and Path(CHROME).exists()

SCENE = """
import { track } from '/sp/stage.js';
import { clamp } from '/sp/lib/fx.js';
import { paintReveal } from '/sp/lib/reveal.js';
export default {
  duration: 4, background: '#000000',
  camera: track([[0, { x: 0, y: 0, dolly: 0 }], [4, { x: 400, y: 0, dolly: 0 }]]),
  layers: [
    { name: 'red', html: '', z: 1, box: [-1000, -200, 3920, 1480], css: { background: 'rgb(200, 30, 30)' } },
    { name: 'green', html: '', z: 1, box: [860, 440, 200, 200], css: { background: 'rgb(30, 200, 30)' },
      opacity: clamp(2) },                                             // a helper from /sp/lib/fx.js
    { ...paintReveal({ src: '../dot.png', box: [100, 100, 200, 100], z: 1, t0: 1, dur: 1 }), name: 'reveal' },
  ],
};
"""


# layers with their own css.transform under a camera that pans and dollies: the stage composes the two. One image, its
# left half blue and its right half yellow, drawn 10× its size; `plain` has no transform of its own
MIRROR = """
import { track } from '/sp/stage.js';
export default {
  duration: 4, background: '#000000', grain: 0, vignette: 0,
  camera: track([[0, { x: 0, y: 0, dolly: 0 }], [4, { x: 400, y: 0, dolly: 0.5 }]]),
  layers: [
    { name: 'plain', src: '../halves.svg', z: 4, box: [1100, 300, 600, 400] },
    { name: 'mirrored', src: '../halves.svg', z: 4, box: [200, 300, 600, 400], css: { transform: 'scaleX(-1)' } },
    { name: 'pinned', src: '../halves.svg', z: 4, box: [1100, 800, 600, 400],
      css: { transformOrigin: '0 0', transform: 'scale(0.5)' } },
    { name: 'tilted', src: '../halves.svg', z: 4, box: [200, 800, 600, 400],
      css: { transform: 'perspective(800px) rotateY(20deg)' } },
  ],
};
"""
HALVES = ('<svg xmlns="http://www.w3.org/2000/svg" width="60" height="40"><rect width="30" height="40" fill="rgb(30,30,200)"/>'
          '<rect x="30" width="30" height="40" fill="rgb(230,230,30)"/></svg>')
BLUE, YELLOW, BLACK = (30, 30, 200), (230, 230, 30), (0, 0, 0)


# leaks on purpose: every frame keeps MB more memory, and takes SLOW ms (so the watchdog sees it happen)
LEAKY = """
const hoard = [];
export default {
  duration: 4, background: '#000',
  layers: [{ name: 'hoard', draw: (ctx, t) => {
    hoard.push(new Uint8Array(MB * 1e6).fill(1));
    const t0 = performance.now(); while (performance.now() - t0 < SLOW) {}
    ctx.fillStyle = '#246'; ctx.fillRect(0, 0, 100, 100);
  } }],
};
"""


@unittest.skipUnless(READY, "needs node, the installed renderer (install.sh) and Google Chrome")
class StageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp())
        (cls.root / "scenes").mkdir()
        (cls.root / "scenes" / "plane.js").write_text(SCENE)
        (cls.root / "superparallax.json").write_text(json.dumps({"stage": {"scenes": "scenes"}}))
        (cls.root / "scenes" / "leaky.js").write_text(LEAKY.replace("MB", "12").replace("SLOW", "0"))
        (cls.root / "scenes" / "leakyslow.js").write_text(LEAKY.replace("MB", "40").replace("SLOW", "150"))
        (cls.root / "scenes" / "slow.js").write_text(LEAKY.replace("MB", "0").replace("SLOW", "150"))
        (cls.root / "scenes" / "mirror.js").write_text(MIRROR)
        (cls.root / "halves.svg").write_text(HALVES)
        (cls.root / "scenes" / "badcss.js").write_text(MIRROR.replace("scaleX(-1)", "mirror(1)"))
        try:
            from PIL import Image
            Image.new("RGB", (50, 25), (20, 20, 200)).save(cls.root / "dot.png")   # the reveal paints it 4× its size
        except ImportError:
            pass

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root)

    def render(self, *args, code=0):
        r = subprocess.run(["node", str(adapter.RENDER), *args], cwd=self.root, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=120, env=ENV)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout.strip().splitlines()[-1] if code == 0 else r.stdout + r.stderr

    def chrome_left(self, pid):
        """headless Chrome processes still running with this render's profile"""
        r = subprocess.run(["pgrep", "-f", f"sp-chrome-{pid}"], capture_output=True, text=True)
        return r.stdout.split()

    def test_probe(self):
        out = self.render("probe", "plane", "--seconds", "0.25", "--out", str(self.root / "plane.probe.json"))
        d = json.loads(Path(out).read_text())
        self.assertFalse(d["leak"], d["verdict"])
        self.assertEqual(len(d["windows"]), 3)
        self.assertGreater(d["peak_mb"], 50)                      # the footprint is read (GPU memory included)
        text = self.render("probe", "leaky", "--seconds", "0.5", "--out", str(self.root / "leaky.probe.json"), code=3)
        self.assertIn("LEAK", text)

    def test_watchdog_stops_a_leak_and_leaves_nothing(self):
        out = self.root / "leak.mp4"
        text = self.render("video", "leakyslow", "--from", "0", "--to", "4", "--fps", "6", "--budget", "900",
                           "--out", str(out), code=75)
        self.assertIn("STOPPED by the watchdog", text)
        self.assertIn("budget", text)
        self.assertFalse(out.exists())                            # no partial file
        self.assertFalse(list((self.root / ".superparallax" / "tmp").glob("sp-chrome-*")))   # no profile left

    def test_killed_render_takes_chrome_with_it(self):
        env = ENV
        for sig, code in ((signal.SIGTERM, -1), (signal.SIGKILL, None)):
            out = self.root / f"killed_{sig}.mp4"
            p = subprocess.Popen(["node", str(adapter.RENDER), "video", "slow", "--from", "0", "--to", "4", "--fps", "6",
                                  "--out", str(out)], cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 stdin=subprocess.DEVNULL, env=env)
            deadline = time.time() + 30
            while not self.chrome_left(p.pid) and time.time() < deadline:
                time.sleep(0.2)
            time.sleep(1.5)                                       # mid-render
            p.send_signal(sig)
            p.wait(timeout=30)
            deadline = time.time() + 10                           # Chrome is on a pipe: it goes when node goes
            while self.chrome_left(p.pid) and time.time() < deadline:
                time.sleep(0.2)
            self.assertEqual(self.chrome_left(p.pid), [], f"Chrome outlived node after {sig.name}")
            if sig == signal.SIGTERM:
                self.assertEqual(p.returncode, 143)
                self.assertFalse(out.exists())
                self.assertFalse((self.root / ".superparallax" / "tmp" / f"sp-chrome-{p.pid}").exists())

    def near(self, png, x, y, rgb):
        """the pixel within a few levels of rgb (the stage adds grain and a vignette)"""
        from PIL import Image
        got = Image.open(png).convert("RGB").getpixel((x, y))
        self.assertTrue(all(abs(a - b) <= 25 for a, b in zip(got, rgb)), f"{got} is not near {rgb} at ({x}, {y})")

    def test_still_and_hide(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("needs Pillow")
        out = self.render("still", "plane", "--t", "0", "--out", str(self.root / "out"))
        self.near(out, 960, 540, (30, 200, 30))       # the green square in the middle
        self.near(out, 700, 540, (200, 30, 30))       # the red plane around it
        out = self.render("still", "plane", "--t", "0", "--query", "hide=green", "--out", str(self.root / "hid"))
        self.near(out, 960, 540, (200, 30, 30))       # `hide` switched the square off
        out = self.render("still", "plane", "--t", "0", "--query", "frame=0:1,-300,0", "--out", str(self.root / "fr"))
        self.near(out, 960, 540, (200, 30, 30))       # `frame` moved the picture 300 px left…
        self.near(out, 660, 540, (30, 200, 30))       # …and the square with it

    def test_describe(self):
        out = self.render("describe", "plane", "--samples", "3", "--out", str(self.root / "plane.scene.json"))
        d = json.loads(Path(out).read_text())
        self.assertEqual(d["schema"], "super-parallax/scene/1")
        self.assertEqual([l["name"] for l in d["layers"]], ["red", "green", "reveal"])
        rv = d["layers"][2]                                  # a drawn layer says where it painted its image
        self.assertEqual(rv["kind"], "draw")
        self.assertIsNone(rv["affine"][0])                   # not yet: the reveal starts at 1 s
        self.assertAlmostEqual(rv["affine"][-1][0], 4.0, places=3)
        self.assertEqual(d["frame"], [1920, 1080])
        self.assertEqual(len(d["times"]), 3)

    def test_own_transform_under_the_camera(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("needs Pillow")
        # at 4 s: z 4 with the camera 400 px right and dollied 0.5 in, so ×4/3.5 about the frame's centre, 400/3.5 px
        # left. `mirrored` (box x 200–800) is flipped in its own box first, then moved: yellow from −23 to 320, blue
        # to 663. Without its mirror it would be blue first; mirrored about the frame's centre, past 1000; without the
        # camera, still blue at 750
        out = self.render("still", "mirror", "--t", "4", "--out", str(self.root / "mirror"))
        self.near(out, 150, 540, YELLOW)
        self.near(out, 500, 540, BLUE)
        self.near(out, 750, 540, BLACK)
        self.near(out, 1200, 540, BLUE)               # a layer without its own transform: as before (1006–1349 blue)
        self.near(out, 1500, 540, YELLOW)
        # `pinned` scales about its own top left, the camera's ×4/3.5 too: x 986–1329 (about the frame's centre: 1006–1349)
        self.near(out, 995, 900, BLUE)
        self.near(out, 1250, 900, YELLOW)
        self.near(out, 1340, 900, BLACK)

    def test_describe_own_transform(self):
        out = self.render("describe", "mirror", "--times", "0,4", "--out", str(self.root / "mirror.scene.json"))
        L = {l["name"]: l for l in json.loads(Path(out).read_text())["layers"]}
        k, tx = 4 / 3.5, -400 / 3.5                          # the camera at 4 s, for z 4

        def same(got, want):
            self.assertEqual(len(got), 6)
            for g, w in zip(got, want):
                self.assertAlmostEqual(g, w, places=3, msg=f"{got} != {want}")
        same(L["plain"]["affine"][1], [10 * k, 0, 0, 10 * k, 960 + tx + k * (1100 - 960), 540 + k * (300 - 540)])
        same(L["plain"]["rest"], [10, 0, 0, 10, 1100, 300])
        # mirrored in its box: the image's x runs right to left from the box's right edge
        same(L["mirrored"]["rest"], [-10, 0, 0, 10, 800, 300])
        same(L["mirrored"]["affine"][0], [-10, 0, 0, 10, 800, 300])
        same(L["mirrored"]["affine"][1], [-10 * k, 0, 0, 10 * k, 960 + tx + k * (800 - 960), 540 + k * (300 - 540)])
        # its own origin (top left) for both its transform and the camera's scale
        same(L["pinned"]["rest"], [5, 0, 0, 5, 1100, 800])
        same(L["pinned"]["affine"][1], [5 * k, 0, 0, 5 * k, 1100 + tx, 800])
        for name in ("plain", "mirrored", "pinned"):
            self.assertNotIn("approx", L[name])
        self.assertEqual(L["tilted"]["approx"], "its css.transform is 3D")

    def test_bad_own_transform_is_an_error(self):
        text = self.render("still", "badcss", "--t", "0", "--out", str(self.root / "bad"), code=1)
        self.assertIn('layer "mirrored": css.transform "mirror(1)" is not a CSS transform', text)

    def test_builtin_adapter_commands(self):
        cfg = adapter.load(self.root)
        import shlex  # a pasta pode ter espaços no nome: o caminho do render.mjs vem entre aspas
        partes = shlex.split(adapter.command(self.root, cfg, "describe", scene="plane", query="", samples=3, out="x.json"))
        i = next(k for k, x in enumerate(partes) if x.endswith("render.mjs"))
        self.assertEqual(partes[i + 1:i + 3], ["describe", "plane"])
        url = adapter.stage_url(cfg, "plane", "a=1", prefix="/p/abc/")
        self.assertEqual(url, "/sp/frame.html?scene=/p/abc/scenes/plane.js&a=1")


if __name__ == "__main__":
    unittest.main()
