"""The export for Premiere (FCP7 XML): a small fake project with two rendered shots that dissolve, a mono narration
take, a reversed effect and a reference mix, made with ffmpeg; the XML is checked the way Premiere reads it."""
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

from super_parallax.edit.export import TICKS, export  # noqa: E402
from super_parallax.edit.store import Session  # noqa: E402

HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


@unittest.skipUnless(HAVE_FFMPEG, "needs ffmpeg")
class ExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp())
        r = cls.root
        (r / "renders").mkdir()
        (r / "audio").mkdir()
        # shot a plays 0–3 s and carries 0.5 s more for the dissolve into b; b plays 3–6 s
        ff("-f", "lavfi", "-i", "testsrc=size=320x180:rate=24:duration=3.5", "-pix_fmt", "yuv420p", r / "renders/a.mp4")
        ff("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24:duration=3", "-pix_fmt", "yuv420p", r / "renders/b.mp4")
        ff("-f", "lavfi", "-i", "sine=f=220:d=4", "-ac", "1", r / "audio/take.wav")          # mono: becomes stereo
        ff("-f", "lavfi", "-i", "sine=f=880:d=2", "-c:a", "aac", r / "audio/door.m4a")      # not a WAV
        ff("-f", "lavfi", "-i", "sine=f=440:d=6", "-ac", "2", r / "audio/mix.wav")
        tl = {"schema": "super-parallax/timeline/1", "title": "Test cut", "fps": 24, "length": 6.0,
              "frame": [320, 180], "fade_in": 0, "fade_out": 0.5,
              "reference": {"label": "v1", "mix": "audio/mix.wav"},
              "tracks": [
                  {"id": "picture", "kind": "picture", "clips": [
                      {"id": "shot.a", "label": "a", "start": 0, "end": 3, "src": "renders/a.mp4", "xf": 0},
                      {"id": "shot.b", "label": "b", "start": 3, "end": 6, "src": "renders/b.mp4", "xf": 0.5,
                       "transition": "fade", "stale": "its cut moved"}]},
                  {"id": "narration", "kind": "audio", "clips": [
                      {"id": "nar.1", "src": "audio/take.wav", "from": 0.3, "to": 2.3, "at": 1.01, "gain_db": -3,
                       "label": "the harbour"}]},
                  {"id": "sfx", "kind": "audio", "gain_db": -2, "clips": [
                      {"id": "sfx.door", "src": "audio/door.m4a", "from": 0.2, "to": 1.2, "at": 2.0, "reverse": True,
                       "fade_out": 0.3, "label": "door"},
                      {"id": "sfx.door.2", "src": "audio/door.m4a", "from": 0, "to": 1.5, "at": 2.5, "muted": True,
                       "label": "door again"}]},
                  {"id": "markers", "kind": "markers", "items": [{"t": 3.0, "label": "b"}]}]}
        (r / "edit").mkdir()
        (r / "edit/timeline.json").write_text(json.dumps(tl))
        (r / "superparallax.json").write_text(json.dumps({"timeline": "edit/timeline.json"}))
        # the project's last resolution check: one layer below HD, one AI upscale
        (r / ".superparallax/resolution").mkdir(parents=True)
        (r / ".superparallax/resolution/resolution.json").write_text(json.dumps({
            "timeline": str(r / "edit/timeline.json"), "deliver": 3840, "layers": [
                {"layer": "soft_sky", "shots": ["a"], "tier": "below HD", "hd": 1.4, "out": 2.8},
                {"layer": "big_hill", "shots": ["b"], "tier": "holds", "hd": 0.4, "out": 0.8,
                 "upscaled": {"model": "high-fidelity-4x", "factor": 2.9, "from_size": [1000, 800]}}]}))
        (r / "out/media").mkdir(parents=True)
        for junk in ("._old.mp4", ".DS_Store"):                     # macOS's junk from an earlier export: cleared
            (r / "out/media" / junk).write_bytes(b"\0")
        cls.rep = export(Session(r / "edit/timeline.json"), r / "out", "src", path_prefix=None, log=lambda m: None)
        cls.xml = ET.parse(cls.rep["xml"]).getroot()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root)

    def items(self, track):
        return [e for e in track if e.tag in ("clipitem", "transitionitem")]

    def test_picture_and_dissolve(self):
        vt = self.xml.findall("sequence/media/video/track")
        self.assertEqual(len(vt), 1)
        a, t, b, black = self.items(vt[0])
        self.assertEqual([a.tag, t.tag, b.tag, black.tag], ["clipitem", "transitionitem", "clipitem", "transitionitem"])
        # a center-aligned 12-frame dissolve starting at b's cut (frame 72): a runs on into it, b starts at its 1st frame
        self.assertEqual((t.findtext("start"), t.findtext("end"), t.findtext("alignment")), ("72", "84", "center"))
        self.assertEqual((a.findtext("end"), a.findtext("in"), a.findtext("out")), ("-1", "0", "84"))
        self.assertEqual((b.findtext("start"), b.findtext("in"), b.findtext("out")), ("-1", "0", "72"))
        self.assertEqual(black.findtext("alignment"), "end-black")
        self.assertEqual(self.xml.find("sequence/media/video/format/samplecharacteristics/width").text, "320")
        self.assertIn("shot.b", self.rep["picture"]["stale"])
        names = [m.findtext("name") for m in self.xml.findall("sequence/marker")]
        self.assertEqual(names, ["b", "RENDER AGAIN: b"])

    def test_stereo_pairs_and_sub_frame_in(self):
        tracks = self.xml.findall("sequence/media/audio/track")
        # narration, effects on 2 lanes (the two doors overlap), the reference: each an exploded stereo pair
        self.assertEqual(len(tracks), 8)
        self.assertTrue(all(t.get("premiereTrackType") == "Stereo" for t in tracks))
        self.assertEqual([t.get("currentExplodedTrackIndex") for t in tracks[:2]], ["0", "1"])
        n1, n2 = (t.find("clipitem") for t in tracks[:2])
        self.assertEqual([n1.findtext("sourcetrack/trackindex"), n2.findtext("sourcetrack/trackindex")], ["1", "2"])
        # it lands on frame 24 (1.0 s), so its source starts 0.01 s earlier than `from`, to the tick
        self.assertEqual(n1.findtext("start"), "24")
        self.assertEqual(int(n1.findtext("pproTicksIn")), round((0.3 - 0.01) * TICKS))
        f = self.xml.find(".//file[pathurl]")
        self.assertIsNotNone(f)
        self.assertEqual(self.xml.find(".//clipitem[@id='%s']/file/media/audio/channelcount" % n1.get("id")).text, "2")

    def test_levels_keyframes_in_media_frames(self):
        n1 = self.xml.find("sequence/media/audio/track/clipitem")
        lo, hi = int(n1.findtext("in")), int(n1.findtext("out"))
        whens = [int(k.findtext("when")) for k in n1.findall(".//keyframe")]
        self.assertTrue(whens and all(lo <= w <= hi for w in whens), (lo, hi, whens))
        # -3 dB of its own, no ducking (no `levels` command): 0.708 between the fades
        vals = [float(k.findtext("value")) for k in n1.findall(".//keyframe")]
        self.assertAlmostEqual(max(vals), 10 ** (-3 / 20), places=3)

    def test_processed_muted_and_media(self):
        media = sorted(p.name for p in (Path(self.rep["xml"]).parent / "media").iterdir() if not p.name.startswith("."))
        self.assertIn("bounce_sfx.door.wav", media)
        self.assertIn("snd_take.wav", media)
        self.assertIn("snd_door.wav", media)
        self.assertTrue(any(m.startswith("pic_") for m in media))
        self.assertIn("ref_mix.wav", media)
        door2 = next(c for c in self.xml.iter("clipitem") if c.findtext("name").startswith("sfx.door.2"))
        self.assertEqual(door2.findtext("enabled"), "FALSE")
        ref = next(c for c in self.xml.iter("clipitem") if c.findtext("name").startswith("REFERENCE"))
        self.assertEqual(ref.findtext("enabled"), "FALSE")
        self.assertTrue((Path(self.rep["xml"]).parent / "README.txt").read_text().startswith("Test cut"))

    def test_resolution_in_the_package(self):
        self.assertTrue(any("soft_sky (a) is below HD" in w for w in self.rep["warnings"]))
        self.assertEqual(self.rep["upscaled"][0]["layer"], "big_hill")
        self.assertTrue(any(n.startswith("Resolution check of") and "1 layer(s) below HD" in n for n in self.rep["notes"]))
        out = Path(self.rep["xml"]).parent
        self.assertIn("big_hill (b): x2.9", (out / "README.txt").read_text())
        self.assertIn("IMAGENS AMPLIADAS POR IA", (out / "LEIA-ME.txt").read_text())

    def test_files_in_skips_junk(self):
        from super_parallax.edit.export import files_in
        d = self.root / "bounced"
        d.mkdir(exist_ok=True)
        for n in ("a.wav", "._a.wav", "b.wav", ".DS_Store", "c.txt"):
            (d / n).write_bytes(b"x")
        self.assertEqual([f.name for f in files_in(d, ".wav")], ["a.wav", "b.wav"])

    def test_no_macos_junk(self):
        names = [p.name for p in (self.root / "out").rglob("*")]
        self.assertFalse([n for n in names if n.startswith("._") or n == ".DS_Store"], names)

    def test_path_prefix(self):
        rep = export(Session(self.root / "edit/timeline.json"), self.root / "out2", "src", path_prefix="/Users/ana/Jobs/cut",
                     log=lambda m: None)
        urls = [e.text for e in ET.parse(rep["xml"]).getroot().iter("pathurl")]
        self.assertTrue(urls and all(u.startswith("file://localhost/Users/ana/Jobs/cut/media/") for u in urls), urls)


    def test_premiere_has_no_pan(self):
        self.assertEqual(self.rep["nle"], "premiere")
        self.assertIsNone(self.xml.find(".//effect[effectid='audiopan']"))
        self.assertFalse((Path(self.rep["xml"]).parent / "resolve_names.py").exists())

    def test_resolve_package(self):
        rep = export(Session(self.root / "edit/timeline.json"), self.root / "out_resolve", "src", path_prefix=None,
                     log=lambda m: None, nle="resolve")
        out = Path(rep["xml"]).parent
        tracks = ET.parse(rep["xml"]).getroot().findall("sequence/media/audio/track")
        # every clip on a pair's left track is panned hard left, on its right track hard right
        for t in tracks:
            want = "-1" if t.get("currentExplodedTrackIndex") == "0" else "1"
            pans = [c.findtext("filter/effect[effectid='audiopan']/parameter/value") for c in t.findall("clipitem")]
            self.assertTrue(pans and all(v == want for v in pans), (want, pans))
        lay = rep["layout"]
        self.assertEqual([t["name"] for t in lay["audio"][:2]], ["narration L", "narration R"])
        self.assertEqual(len(lay["audio"]), len(tracks))
        self.assertEqual(lay["video"][0]["clips"][1]["color"], "Pink")            # shot b is out of date
        script = (out / "resolve_names.py").read_text()
        compile(script, "resolve_names.py", "exec")
        self.assertIn("narration L", script)
        self.assertTrue((out / "README.txt").read_text().startswith("Test cut: the cut for DaVinci Resolve"))
        self.assertIn("resolve_names.py", (out / "LEIA-ME.txt").read_text())

if __name__ == "__main__":
    unittest.main()
