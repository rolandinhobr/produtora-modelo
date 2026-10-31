"""The layer inspector on a synthetic scene with planted problems: a hole, doubled content, a layer that is never
seen, an upscaled layer, and fill the camera shows."""
import json
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _offdisk  # noqa: E402,F401  (temp files off the system disk)

try:
    from PIL import Image
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

W, H = 800, 450


def texture(size, seed):
    rnd = random.Random(seed)
    im = Image.new("RGB", size)
    px = im.load()
    for y in range(size[1]):
        for x in range(size[0]):
            v = (x * 7 + y * 3 + rnd.randint(0, 90)) % 255
            px[x, y] = (v, (v * 3) % 255, (255 - v))
    return im


def move(dx, dy=0.0, s=1.0):
    return [s, 0, 0, s, dx, dy]


@unittest.skipUnless(HAVE_PIL, "Pillow needed")
class LayersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        back = texture((W, H), 1).convert("RGBA")
        back.save(self.tmp / "back.png")
        # the front plate: the bottom half of the SAME picture (so back still holds what front shows: doubled)
        front = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        front.paste(back.crop((0, H // 2, W, H)), (0, H // 2))
        front.save(self.tmp / "front.png")
        # a small layer hidden behind the front plate the whole time
        Image.new("RGBA", (100, 50), (200, 30, 30, 255)).save(self.tmp / "hidden.png")
        # a small, low-resolution object drawn twice its size
        Image.new("RGBA", (60, 60), (240, 240, 240, 255)).save(self.tmp / "sun.png")
        times = [0, 1, 2, 3, 4]
        self.desc = {
            "schema": "super-parallax/scene/1", "scene": "test", "frame": [W, H], "duration": 4, "fps": 24,
            "background": "#000", "times": times,
            "layers": [
                {"name": "back", "kind": "image", "src": "back.png", "size": [W, H], "z": 10,
                 "rest": move(0), "affine": [move(6 * t) for t in times]},          # slides right: a hole on the left
                {"name": "hidden", "kind": "image", "src": "hidden.png", "size": [100, 50], "z": 6,
                 "rest": move(300, 280), "affine": [move(300, 280) for t in times]},
                {"name": "sun", "kind": "image", "src": "sun.png", "size": [60, 60], "z": 9, "animated": True,
                 "rest": move(600, 40, 2), "affine": [move(600, 40, 2) for t in times]},
                {"name": "front", "kind": "image", "src": "front.png", "size": [W, H], "z": 3,
                 "rest": move(0), "affine": [move(0, -10 * t) for t in times]},     # rises: uncovers back's bottom
            ]}
        (self.tmp / "test.scene.json").write_text(json.dumps(self.desc))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_planted_problems(self):
        from super_parallax.layers.analyze import analyse
        res = analyse(self.desc, self.tmp)
        kinds = {}
        for w in res["warnings"]:
            kinds.setdefault(w["kind"], []).append(w)
        rows = {r["name"]: r for r in res["layers"]}
        # the back plate slides 6 px a second: a strip on the left (at t=1 it's a sliver, which doesn't count)
        self.assertIn("hole", kinds)
        hole = kinds["hole"][0]
        self.assertEqual((hole["t0"], hole["t1"]), (2, 4))
        self.assertLess(hole["bbox"][2], 0.06)
        # back holds the front's picture; the front rises, and its bottom edge uncovers back's copy: doubled
        self.assertTrue(any(w["back"] == "back" and w["front"] == "front" for w in kinds.get("doubled", [])))
        # the hidden layer is never seen
        self.assertTrue(any(w["layer"] == "hidden" for w in kinds.get("unseen", [])))
        # the sun is drawn at 2x its pixels, and it is an object (own box, moves): no fill figures
        self.assertTrue(any(w["layer"] == "sun" and w["scale"] == 2 for w in kinds.get("upscaled", [])))
        self.assertEqual(rows["sun"]["role"], "object")
        self.assertNotIn("fill_on_px", rows["sun"])
        # back and front share the painting's box: plates; the rising front uncovers fill in back
        self.assertEqual((rows["back"]["role"], rows["front"]["role"]), ("plate", "plate"))
        self.assertGreater(rows["back"]["fill_on_px"], 0)
        self.assertGreater(rows["back"]["fill_on_bbox"][1], 0.85)  # the band the front's bottom edge uncovers

    def test_clean_scene_has_no_warnings(self):
        from super_parallax.layers.analyze import analyse
        d = json.loads(json.dumps(self.desc))
        d["layers"] = [d["layers"][0]]
        d["layers"][0]["affine"] = [move(0) for _ in d["times"]]
        self.assertEqual(analyse(d, self.tmp)["warnings"], [])

    def test_resolution_of_drawn_and_blurred_layers(self):
        from super_parallax.layers.analyze import analyse
        from super_parallax.layers.resolution import tier
        d = json.loads(json.dumps(self.desc))
        n = len(d["times"])
        # a code-drawn layer that paints a 100 px image 150 px wide, once it shows (after the first sample)
        d["layers"].append({"name": "drawn", "kind": "draw", "size": [100, 50], "src": "x.png",
                            "affine": [None] + [[1.5, 0, 0, 1.5, 10, 10]] * (n - 1)})
        # the sun again, blurred by 4 element px; at rest its element is 2 px per image px: 2 px of its own
        sun = next(l for l in d["layers"] if l["name"] == "sun")
        sun["blurs"] = [4] * n
        # and one that paints its image at a third of its pixels: its canvas (at the delivered resolution) doesn't limit it
        d["layers"].append({"name": "small", "kind": "draw", "size": [300, 150], "src": "y.png",
                            "affine": [[1 / 3, 0, 0, 1 / 3, 0, 0]] * n})
        res = analyse(d, self.tmp, out_scale=2)
        rows = {r["name"]: r for r in res["layers"]}
        self.assertEqual(rows["drawn"]["max_scale"], 1.5)
        self.assertAlmostEqual(rows["small"]["max_scale_out"], 0.667, places=2)
        self.assertEqual(rows["drawn"]["max_scale_out"], 3.0)
        self.assertEqual(rows["sun"]["blur_px"], 2)
        ups = {w["layer"] for w in res["warnings"] if w["kind"] == "upscaled"}
        self.assertIn("drawn", ups)
        self.assertNotIn("sun", ups)                         # blurred more than its pixels: not a defect
        self.assertIn("back", ups)                           # 1:1 in the frame is 2× in the delivered picture
        self.assertEqual([tier(1.3, 2.6), tier(0.8, 1.6), tier(0.5, 1.0), tier(1.3, 2.6, 1.5)],
                         ["below HD", "HD only", "holds", "blurred"])
        from super_parallax.layers.resolution import digest
        row = {"layer": "hill", "shots": ["s1"], "size": [100, 50], "on_screen": 0.5, "t": 1, "hd": 0.4, "out": 0.8,
               "tier": "holds", "need_out": 80, "upscaled": {"model": "remacri-4x", "factor": 2.5, "from_size": [40, 20]}}
        text = digest([row], "Cut", 3840, 1)
        self.assertIn("AI upscales 1", text)
        self.assertIn("hill (s1, ×2.5 remacri-4x)", text)

    def test_sheet_digest_and_context(self):
        from super_parallax.layers.inspect import run
        out, text, sheet = run(str(self.tmp / "test.scene.json"))
        self.assertTrue(sheet.exists())
        ctx = json.loads((out / "context.json").read_text())
        self.assertEqual([p["name"] for p in ctx["panels"]], ["back", "hidden", "sun", "front"])
        for p in ctx["panels"]:
            x0, y0, x1, y1 = p["rect"]
            self.assertTrue(0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1)
        self.assertIn("hole at 2–4 s", text)
        self.assertIn("doubled: back repeats front", text)
        self.assertIn("hidden is almost never on screen", text)
        self.assertTrue((out / "LAYERS.md").exists() and (out / "layers.json").exists())


if __name__ == "__main__":
    unittest.main()
