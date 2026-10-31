"""The upscale: colours bled under transparency (no dark fringe), alpha kept, the size asked for. The end-to-end test
needs Upscayl's engine and a model."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _offdisk  # noqa: E402,F401  (temp files off the system disk)

from PIL import Image, ImageDraw  # noqa: E402

from super_parallax import upscale  # noqa: E402


def disc():
    im = Image.new("RGBA", (64, 48), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([16, 8, 48, 40], fill=(200, 40, 40, 255))
    return im


class BleedTest(unittest.TestCase):
    def test_colour_under_transparency(self):
        out = upscale.bleed(disc())
        self.assertEqual(out.getchannel("A").getextrema(), (255, 255))
        r, g, b, _ = out.getpixel((2, 2))                       # far from the disc: its colour, not black
        self.assertGreater(r, 150)
        self.assertEqual(out.getpixel((32, 24))[:3], (200, 40, 40))


def have_engine():
    try:
        exe, models = upscale.engine()
        return (models / "remacri-4x.param").exists()
    except SystemExit:
        return False


@unittest.skipUnless(have_engine(), "needs upscayl-bin and the remacri-4x model")
class UpscaleTest(unittest.TestCase):
    def test_rgba(self):
        d = Path(tempfile.mkdtemp())
        try:
            disc().save(d / "disc.png")
            size = upscale.upscale(d / "disc.png", d / "big.webp", 150, "remacri-4x", log=lambda m: None)
            self.assertEqual(size, (150, 112))
            big = Image.open(d / "big.webp").convert("RGBA")
            self.assertEqual(big.size, (150, 112))
            self.assertLess(big.getpixel((3, 3))[3], 10)        # still transparent outside
            self.assertGreater(big.getpixel((75, 56))[3], 245)  # opaque inside, and red
            self.assertGreater(big.getpixel((75, 56))[0], 150)
            info = upscale.lookup(d / "big.png")                  # recorded beside it, for any extension
            self.assertEqual((info["model"], info["factor"], info["from_size"]), ("remacri-4x", 2.34, [64, 48]))
            self.assertEqual(upscale.label(info), "AI upscale ×2.34 (remacri-4x)")
            self.assertIsNone(upscale.lookup(d / "disc.png"))
            with self.assertRaises(SystemExit):
                upscale.upscale(d / "disc.png", d / "x.png", 300, "remacri-4x", log=lambda m: None)   # over 4×
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
