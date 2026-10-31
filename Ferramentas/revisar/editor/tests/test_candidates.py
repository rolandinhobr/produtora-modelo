"""Candidates: query merging, variant sweeps, and a whole run against a fake project whose `still` command paints a
colour taken from the query."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _offdisk  # noqa: E402,F401  (temp files off the system disk)

from super_parallax.candidates import merge_query, run, variants_from  # noqa: E402

try:
    import PIL  # noqa: F401
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

FAKE_STILL = '''
import sys
from pathlib import Path
from urllib.parse import parse_qsl
from PIL import Image
scene, ts, query, outdir = sys.argv[1:5]
q = dict(parse_qsl(query))
for t in ts.split(","):
    f = Path(outdir) / f"{scene}_t{t}.png"
    Image.new("RGB", (320, 180), (int(q.get("r", 0)), 80, 80)).save(f)
    print("rendered:")
    print(f)
'''


class QueryTest(unittest.TestCase):
    def test_merge(self):
        self.assertEqual(merge_query("soft=0.8&haze=0.1", "haze=0.3"), "soft=0.8&haze=0.3")
        self.assertEqual(merge_query("soft=0.8&haze=0.1", "haze="), "soft=0.8")  # empty = the scene's default
        self.assertEqual(merge_query("", "a=1&b=x,y"), "a=1&b=x,y")

    def test_sweeps_and_named(self):
        vs = variants_from(["haze=0,0.2", "soft=0,1"], [], "len=5", None)
        self.assertEqual([v["label"] for v in vs], ["A", "B", "C", "D"])
        self.assertEqual(vs[3]["query"], "len=5&haze=0.2&soft=1")
        vs = variants_from([], ["now=", "flip=balloon=flip"], "", None)
        self.assertEqual([(v["label"], v["query"]) for v in vs], [("now", ""), ("flip", "balloon=flip")])
        with self.assertRaises(SystemExit):
            variants_from(["a=" + ",".join(map(str, range(20)))], [], "", None)


@unittest.skipUnless(HAVE_PIL, "Pillow needed")
class RunTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "fake_still.py").write_text(FAKE_STILL)
        (self.root / "superparallax.json").write_text(json.dumps(
            {"still": f"{sys.executable} fake_still.py {{scene}} {{t}} {{query}} {{outdir}}"}))

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_stills_and_closeups(self):
        m = run("harbour", [2.0, 5.0], ["r=50,200"], [], "", crop="0.25,0.25,0.75,0.75", project=str(self.root),
                review=False)
        self.assertEqual([v["label"] for v in m["variants"]], ["A", "B"])
        b = m["variants"][1]
        self.assertEqual(len(b["stills"]), 2)
        self.assertTrue(all(Path(f).exists() for f in b["stills"] + b["closeups"]))
        from PIL import Image
        with Image.open(b["stills"][0]) as im:
            self.assertEqual(im.getpixel((5, 5))[0], 200)
        with Image.open(b["closeups"][0]) as im:
            self.assertEqual(im.size, (160, 90))
        self.assertTrue((Path(m["folder"]) / "candidates.json").exists())


if __name__ == "__main__":
    unittest.main()
