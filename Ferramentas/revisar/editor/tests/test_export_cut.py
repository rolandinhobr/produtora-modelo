"""The export of a cut assembled by a script: shots from their sources with fades from and to black, a black gap, a
still at the end, a title over the picture, the rendered video as a reference, a sound that starts between two frames
at the head of its file, and two parallel cuts exported into one folder."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _offdisk  # noqa: E402,F401  (temp files off the system disk)

from super_parallax.edit.export import STILL_SECONDS, export  # noqa: E402
from super_parallax.edit.store import Session  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def timeline(title, first):
    return {"schema": "super-parallax/timeline/1", "title": title, "fps": 24, "length": 6.0, "frame": [320, 180],
            "reference": {"label": "v1", "video": "renders/cut.mp4"},
            "tracks": [
                {"id": "picture", "kind": "picture", "clips": [
                    {"id": "a", "start": 0, "end": 2, "src": first, "src_from": 0.5, "fade_in": 0.5},
                    {"id": "black.1", "start": 2, "end": 3, "black": True},
                    {"id": "b", "start": 3, "end": 5, "src": "renders/b.mp4", "fade_out": 0.25},
                    {"id": "card", "start": 5, "end": 6, "src": "renders/card.png"}]},
                {"id": "titles", "kind": "overlay", "label": "TITLE", "clips": [
                    {"id": "title", "src": "renders/title.png", "start": 0.51, "end": 2.3, "fade_in": 0.25,
                     "fade_out": 0.25}]},
                {"id": "fx", "kind": "audio", "label": "EFFECTS", "clips": [
                    {"id": "hit", "src": "audio/hit.wav", "from": 0, "to": 0.5, "at": 1.01, "fade_in": 0,
                     "fade_out": 0}]}]}


@unittest.skipUnless(HAVE_FFMPEG, "needs ffmpeg")
class CutExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = r = Path(tempfile.mkdtemp())
        (r / "renders").mkdir()
        (r / "audio").mkdir()
        for name, src in (("a", "testsrc"), ("b", "testsrc2"), ("c", "smptebars")):
            ff("-f", "lavfi", "-i", f"{src}=size=320x180:rate=24:duration=3", "-pix_fmt", "yuv420p", r / f"renders/{name}.mp4")
        ff("-f", "lavfi", "-i", "color=c=red:s=320x180", "-frames:v", 1, r / "renders/card.png")
        ff("-f", "lavfi", "-i", "color=c=white@0.5:s=320x180,format=rgba", "-frames:v", 1, r / "renders/title.png")
        ff("-f", "lavfi", "-i", "testsrc=size=320x180:rate=24:duration=6", "-pix_fmt", "yuv420p", r / "renders/cut.mp4")
        ff("-f", "lavfi", "-i", "sine=f=660:d=0.5", "-ac", "2", r / "audio/hit.wav")
        for d, title, first in (("cut", "Scripted cut", "renders/a.mp4"), ("cut_b", "Scripted cut B", "renders/c.mp4")):
            (r / d).mkdir()
            (r / d / "timeline.json").write_text(json.dumps(timeline(title, first)))
        (r / "superparallax.json").write_text("{}")
        cls.out = r / "package"
        cls.rep = export(Session(r / "cut/timeline.json"), cls.out, "src", log=lambda m: None)
        cls.xml = ET.parse(cls.rep["xml"]).getroot()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root)

    def clip(self, name):
        return next(c for c in self.xml.iter("clipitem") if c.findtext("name") == name)

    def keys(self, item):
        return [(int(k.findtext("when")), float(k.findtext("value")))
                for k in item.findall("filter/effect[effectid='opacity']/parameter/keyframe")]

    def test_black_is_a_gap(self):
        v1 = self.xml.findall("sequence/media/video/track")[0]
        items = [(c.findtext("name"), c.findtext("start"), c.findtext("end")) for c in v1.findall("clipitem")]
        self.assertEqual(items, [("a", "0", "48"), ("b", "72", "120"), ("card", "120", "144")])
        self.assertEqual(self.rep["picture"]["blacks"], 1)

    def test_fades_as_opacity(self):
        # a fades in over 12 frames from its media frame 12; b fades out over 6, its last frame at 1/6
        self.assertEqual(self.keys(self.clip("a")), [(12, 0.0), (24, 100.0), (59, 100.0)])
        k = self.keys(self.clip("b"))
        self.assertEqual(k[:2], [(0, 100.0), (42, 100.0)])
        self.assertEqual(k[-1][0], 47)
        self.assertAlmostEqual(k[-1][1], 100 / 6, places=3)
        self.assertEqual(self.rep["picture"]["faded"], 2)

    def test_still_lasts_its_clip(self):
        card = self.clip("card")
        self.assertEqual((card.findtext("in"), card.findtext("out")), ("0", "24"))
        f = self.xml.find(".//file[name='pic_card.png']")
        self.assertEqual(f.findtext("duration"), str(STILL_SECONDS * 24))

    def test_title_over_the_picture(self):
        v = self.xml.findall("sequence/media/video/track")
        self.assertEqual([t.get("MZ.TrackName") for t in v], ["Picture", "TITLE", "Reference"])
        title = v[1].find("clipitem")
        self.assertEqual((title.findtext("start"), title.findtext("end"), title.findtext("alphatype")), ("12", "55", "straight"))
        k = self.keys(title)
        self.assertEqual(k[0], (0, 0.0))                       # frame 12 is before 0.51 s: still transparent
        self.assertTrue(any(v_ == 100.0 for _, v_ in k))
        self.assertLess(k[-1][1], 100.0)

    def test_reference_video_switched_off(self):
        ref = self.xml.findall("sequence/media/video/track")[2].find("clipitem")
        self.assertEqual((ref.findtext("enabled"), ref.findtext("end")), ("FALSE", "144"))
        self.assertTrue(any(r.startswith("REFERENCE video") for r in self.rep["reference"]))
        self.assertEqual(len(self.xml.findall("sequence/media/audio/track")), 2)   # the video brings no sound

    def test_sound_padded_to_its_frame(self):
        hit = next(c for c in self.xml.iter("clipitem") if c.findtext("name").startswith("hit"))
        self.assertEqual((hit.findtext("start"), hit.findtext("in")), ("24", "0"))
        self.assertTrue((self.out / "media/pad_hit.wav").exists())
        d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                  self.out / "media/pad_hit.wav"], capture_output=True, text=True).stdout)
        self.assertAlmostEqual(d, 0.51, places=2)                 # 10 ms of silence, then the half second
        self.assertEqual(self.rep["sound"]["padded"], 1)

    def test_parallel_cuts_share_one_folder(self):
        rep_b = export(Session(self.root / "cut_b/timeline.json"), self.out, "src", log=lambda m: None)
        media = {p.name for p in (self.out / "media").iterdir()}
        self.assertTrue({"pic_a.mp4", "pic_c.mp4", "pic_b.mp4"} <= media, media)   # B's export keeps A's media
        self.assertEqual([Path(r["xml"]).name for r in rep_b["package"]], ["Scripted_cut.xml", "Scripted_cut_B.xml"])
        export(Session(self.root / "cut/timeline.json"), self.out, "src", log=lambda m: None)
        self.assertIn("pic_c.mp4", {p.name for p in (self.out / "media").iterdir()})   # and A's keeps B's
        leia = (self.out / "LEIA-ME.txt").read_text()
        self.assertTrue(leia.startswith("Esta pasta tem 2 sequências"), leia[:80])
        self.assertIn("Scripted cut B: o corte para o Premiere Pro", leia)
        self.assertIn("1 preto(s)", leia)


if __name__ == "__main__":
    unittest.main()
