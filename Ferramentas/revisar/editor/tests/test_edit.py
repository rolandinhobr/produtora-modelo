"""The editor view's data: edits per clip id, rounds and the digest, and the plan re-running after an edit (a fake
project whose plan reads edits.json and rewrites the timeline)."""
import json
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _offdisk  # noqa: E402,F401  (temp files off the system disk)

from super_parallax.edit.media import PlanRunner  # noqa: E402
from super_parallax.edit.store import Session, round_digest  # noqa: E402

PLAN = '''
import json, os
here = os.path.dirname(os.path.abspath(__file__))
d = os.path.join(here, "edit", "t")
try:
    E = json.load(open(os.path.join(d, "edits.json")))["clips"]
except FileNotFoundError:
    E = {}
dt = lambda cid: E.get(cid, {}).get("dt", 0.0)
line = 10.0 + dt("nar.1")                      # a sentence; the door hangs on it, the cut too
tl = {"schema": "super-parallax/timeline/1", "title": "Test", "fps": 24, "length": 30,
      "tracks": [
        {"id": "picture", "kind": "picture", "clips": [
            {"id": "shot.a", "start": 0, "end": line, "label": "a"},
            {"id": "shot.b", "start": line, "end": 30, "label": "b",
         **({"stale": "its cut moved"} if line != 10.0 else {})}]},
        {"id": "narration", "kind": "audio", "clips": [
            {"id": "nar.1", "src": "take.wav", "from": 0, "to": 4, "at": line, "label": "the harbour at dawn"}]},
        {"id": "sfx", "kind": "audio", "clips": [
            {"id": "sfx.door", "src": "door.wav", "from": 0, "to": 1, "at": line + 1.5 + dt("sfx.door"), "label": "door"}]}]}
os.makedirs(d, exist_ok=True)
json.dump(tl, open(os.path.join(d, "timeline.json"), "w"))
'''


class EditTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "plan.py").write_text(PLAN)
        (self.root / "superparallax.json").write_text(json.dumps(
            {"timeline": "edit/t/timeline.json", "plan": f"{sys.executable} plan.py"}))
        import subprocess
        subprocess.run([sys.executable, "plan.py"], cwd=self.root, check=True)
        self.s = Session(self.root / "edit" / "t" / "timeline.json")

    def tearDown(self):
        shutil.rmtree(self.root)

    def at(self, cid):
        return self.s.clips()[cid].get("at", self.s.clips()[cid].get("start"))

    def test_ops_rounds_and_digest(self):
        s = self.s
        self.assertEqual(s.problems(), [])
        with self.assertRaises(KeyError):
            s.apply({"op": "set_clip", "clip": "sfx.nope", "values": {"dt": 1}})
        s.apply({"op": "set_clip", "clip": "sfx.door", "values": {"dt": 0.4}})
        s.apply({"op": "set_clip", "clip": "sfx.door", "values": {"gain_db": -3}})
        s.apply({"op": "set_clip", "clip": "shot.b", "values": {"disable": True}})
        self.assertEqual(s.load()["clips"]["sfx.door"], {"dt": 0.4, "gain_db": -3.0})
        self.assertEqual(s.unsent(), ["sfx.door", "shot.b"])
        s.apply({"op": "send", "message": "door later", "by": "Ana"})
        self.assertEqual(s.unsent(), [])
        md = round_digest(s, s.load(), 1)
        self.assertIn("message with it: “door later”", md)
        self.assertIn("sfx.door “door”: moved +0.40 s", md)
        self.assertIn("volume -3.0 dB", md)
        self.assertIn("shot.b “b”: switched off", md)
        # round 2: undo one, change another; the digest shows only what changed since round 1
        s.apply({"op": "reset_clip", "clip": "shot.b"})
        s.apply({"op": "set_clip", "clip": "sfx.door", "values": {"dt": 0.5}})
        s.apply({"op": "send", "by": "Ana"})
        md = round_digest(s, s.load(), 2)
        self.assertIn("shot.b “b”: back to the plan", md)
        self.assertIn("moved +0.10 s", md)
        self.assertIn("+0.50 s from the plan in all", md)
        self.assertNotIn("volume", md)
        # an approval: a round with no changes
        s.apply({"op": "send", "by": "Ana"})
        self.assertIn("no changes", round_digest(s, s.load(), 3))

    def test_zero_values_drop_out(self):
        self.s.apply({"op": "set_clip", "clip": "sfx.door", "values": {"dt": 0.3, "mute": True}})
        self.s.apply({"op": "set_clip", "clip": "sfx.door", "values": {"dt": 0, "mute": False}})
        self.assertNotIn("sfx.door", self.s.load()["clips"])

    def test_plan_reruns_and_ripples(self):
        from super_parallax import adapter
        runner = PlanRunner()
        cfg = adapter.load(self.root)
        self.s.apply({"op": "set_clip", "clip": "nar.1", "values": {"dt": 0.5}})
        self.assertTrue(runner.request(self.s.id, self.root, cfg, self.s.timeline_path, delay=0.05))
        for _ in range(100):
            st = runner.status(self.s.id)
            if st.get("ok") and not st.get("running") and not st.get("pending"):
                break
            time.sleep(0.05)
        self.assertTrue(runner.status(self.s.id)["ok"])
        self.assertEqual(self.at("nar.1"), 10.5)
        self.assertEqual(self.at("sfx.door"), 12.0)        # it hangs on the sentence: it moved too
        self.assertEqual(self.at("shot.b"), 10.5)           # and so did the cut

    def test_trims_fades_query_tracks(self):
        s = self.s
        s.apply({"op": "set_clip", "clip": "sfx.door", "values": {"trim_in": 0.3, "fade_in": 1.0}})
        s.apply({"op": "set_clip", "clip": "shot.a", "values": {"query": {"frame": "0:1.2,0,0"}}})
        s.apply({"op": "set_clip", "clip": "shot.a", "values": {"query": {"hide": "veil"}}})   # query keys merge
        self.assertEqual(s.load()["clips"]["shot.a"]["query"], {"frame": "0:1.2,0,0", "hide": "veil"})
        s.apply({"op": "set_track", "track": "sfx", "values": {"gain_db": -2}})
        with self.assertRaises(KeyError):
            s.apply({"op": "set_track", "track": "nope", "values": {"mute": True}})
        self.assertEqual(s.unsent(), ["sfx.door", "shot.a", "track:sfx"])
        s.apply({"op": "send", "by": "Ana"})
        md = round_digest(s, s.load(), 1)
        self.assertIn("trimmed 0.30 s at the head, fade-in 1.00 s", md)
        self.assertIn("framing 120% +0,+0 px at 0.00 s, hid layer(s) veil", md)
        self.assertIn("track sfx: whole track volume -2.0 dB from the plan", md)
        # removing: an empty query value, null fades, zero track volume
        s.apply({"op": "set_clip", "clip": "shot.a", "values": {"query": {"frame": ""}}})
        s.apply({"op": "set_clip", "clip": "sfx.door", "values": {"fade_in": None}})
        s.apply({"op": "set_track", "track": "sfx", "values": {"gain_db": 0}})
        doc = s.load()
        self.assertEqual(doc["clips"]["shot.a"], {"query": {"hide": "veil"}})
        self.assertEqual(doc["clips"]["sfx.door"], {"trim_in": 0.3})
        self.assertEqual(doc["tracks"], {})
        s.apply({"op": "send", "by": "Ana"})
        md = round_digest(s, s.load(), 2)
        self.assertIn("framing removed", md)
        self.assertIn("fade-in back to the plan", md)
        self.assertIn("track sfx: back to the plan", md)

    def test_stale_shots_in_digest(self):
        import subprocess
        self.s.apply({"op": "set_clip", "clip": "nar.1", "values": {"dt": 0.5}})
        subprocess.run([sys.executable, "plan.py"], cwd=self.root, check=True)
        self.s.apply({"op": "send", "by": "Ana"})
        md = round_digest(self.s, self.s.load(), 1)
        self.assertIn("shots to render again", md)
        self.assertIn("- shot.b: its cut moved", md)

    def test_mix_kept_when_only_the_picture_changes(self):
        from super_parallax.edit.media import audio_key
        tl = self.s.timeline_path
        k0 = audio_key(tl)
        doc = json.loads(tl.read_text())
        doc["tracks"][0]["clips"][0]["query"] = "frame=0:1.2,0,0"        # picture only
        tl.write_text(json.dumps(doc))
        self.assertEqual(audio_key(tl), k0)
        doc["tracks"][2]["clips"][0]["at"] += 0.5                          # a sound moved
        tl.write_text(json.dumps(doc))
        self.assertNotEqual(audio_key(tl), k0)

    def test_payload_paths_are_absolute(self):
        from super_parallax.server import allowed_files, resolved
        tl = resolved(self.s, self.s.timeline())
        srcs = [c["src"] for tr in tl["tracks"] for c in tr.get("clips", []) if c.get("src")]
        self.assertTrue(all(Path(p).is_absolute() for p in srcs))
        self.assertIn((self.root / "door.wav").resolve(), allowed_files(self.s))


RENDER_PLAN = '''
import json, os
here = os.path.dirname(os.path.abspath(__file__))
try:
    E = json.load(open(os.path.join(here, "edit", "edits.json")))["clips"]
except FileNotFoundError:
    E = {}
try:
    R = json.load(open(os.path.join(here, "rendered.json")))
except FileNotFoundError:
    R = {}
q = E.get("shot.a", {}).get("query", {}).get("frame", "")
shot = {"id": "shot.a", "scene": "a", "start": 0, "end": 5, "src": "a.mp4"}
if R.get("a") != q:
    shot["stale"] = "its scene query changed"
tl = {"schema": "super-parallax/timeline/1", "title": "T", "fps": 24, "length": 5,
      "tracks": [{"id": "picture", "kind": "picture", "clips": [shot]}]}
os.makedirs(os.path.join(here, "edit"), exist_ok=True)
json.dump(tl, open(os.path.join(here, "edit", "timeline.json"), "w"))
'''
RENDER = '''
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
E = json.load(open(os.path.join(here, "edit", "edits.json")))["clips"]
R = {s: E.get("shot." + s, {}).get("query", {}).get("frame", "") for s in sys.argv[1].split(",")}
json.dump(R, open(os.path.join(here, "rendered.json"), "w"))
print("rendered", sys.argv[1], os.environ.get("TMPDIR"))
'''


class RenderTest(unittest.TestCase):
    """Stale shots render themselves once the edits settle, and the plan then clears them."""
    def setUp(self):
        import subprocess
        self.root = Path(tempfile.mkdtemp())
        (self.root / "plan.py").write_text(RENDER_PLAN)
        (self.root / "render.py").write_text(RENDER)
        (self.root / "mix.py").write_text("import sys; open(sys.argv[1] + '.wav', 'w').write('RIFF')\n")
        (self.root / "superparallax.json").write_text(json.dumps({
            "timeline": "edit/timeline.json", "plan": f"{sys.executable} plan.py", "mix": f"{sys.executable} mix.py {{out}}",
            "render": {"src": f"{sys.executable} render.py {{shots}}"}, "render_delay": 0.2}))
        subprocess.run([sys.executable, "plan.py"], cwd=self.root, check=True)
        self.s = Session(self.root / "edit" / "timeline.json")

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_stale_shot_renders_itself(self):
        from super_parallax import adapter
        from super_parallax.edit.media import stale_shots
        runner = PlanRunner()
        cfg = adapter.load(self.root)
        self.s.apply({"op": "set_clip", "clip": "shot.a", "values": {"query": {"frame": "0:1.2,0,0"}}})
        runner.request(self.s.id, self.root, cfg, self.s.timeline_path, delay=0.05)
        seen_stale = False
        for _ in range(200):
            seen_stale = seen_stale or bool(stale_shots(self.s.timeline_path))
            r = runner.status(self.s.id).get("render", {})
            if r.get("ok") and not r.get("running") and not stale_shots(self.s.timeline_path):
                break
            time.sleep(0.05)
        self.assertTrue(seen_stale)
        self.assertEqual(stale_shots(self.s.timeline_path), {})
        r = runner.status(self.s.id)["render"]
        self.assertEqual(r["rendered"], ["a"])
        self.assertIn(".superparallax/tmp", r["log"])          # the project's temp dir, not the system disk's
        mix = runner.status(self.s.id)["mix"]                    # the mix ran after the plan, before the render
        self.assertTrue(mix["ok"] and Path(mix["file"]).exists())


class SplitMoveRemoveTest(unittest.TestCase):
    """split / after / remove: a split clip's id still takes edits (its parts inherit them), a move names a clip that
    exists, set_clips is all or nothing."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        d = self.root / "edit" / "t"
        d.mkdir(parents=True)
        (self.root / "superparallax.json").write_text(json.dumps({"timeline": "edit/t/timeline.json"}))
        tl = {"schema": "super-parallax/timeline/1", "title": "T", "fps": 24, "length": 30, "split": True,
              "picture_order": True,
              "tracks": [{"id": "picture", "kind": "picture", "clips": [
                  {"id": "shot.a", "start": 0, "end": 10, "label": "a", "seq": 0},
                  {"id": "shot.b~1", "start": 10, "end": 14, "label": "b · parte 1", "seq": 1},
                  {"id": "shot.b~2~1", "start": 14, "end": 16, "label": "b · parte 2.1", "seq": 2},
                  {"id": "shot.b~2~2", "start": 16, "end": 20, "label": "b · parte 2.2", "seq": 3}]}]}
        (d / "timeline.json").write_text(json.dumps(tl))
        self.s = Session(d / "timeline.json")

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_known_ids_include_the_clips_a_part_came_from(self):
        self.assertEqual(self.s.known_ids(), {"shot.a", "shot.b", "shot.b~1", "shot.b~2", "shot.b~2~1", "shot.b~2~2"})

    def test_split_is_sorted_unique_and_kept_on_the_parent(self):
        doc, res = self.s.apply({"op": "set_clip", "clip": "shot.b", "values": {"split": [14.00004, 12.5, 12.5, 14.0]}})
        self.assertEqual(doc["clips"]["shot.b"]["split"], [12.5, 14.0])
        doc, _ = self.s.apply({"op": "set_clip", "clip": "shot.b", "values": {"trim_out": 0.3}})
        self.assertEqual(doc["clips"]["shot.b"], {"split": [12.5, 14.0], "trim_out": 0.3})   # merged, not replaced
        doc, _ = self.s.apply({"op": "set_clip", "clip": "shot.b", "values": {"split": None, "trim_out": None}})
        self.assertNotIn("shot.b", doc["clips"])
        with self.assertRaises(ValueError):
            self.s.apply({"op": "set_clip", "clip": "shot.b", "values": {"split": 3}})
        with self.assertRaises(ValueError):
            self.s.apply({"op": "set_clip", "clip": "shot.b", "values": {"split": [-1]}})

    def test_after_needs_a_clip_that_exists_and_not_itself(self):
        s = self.s
        doc, _ = s.apply({"op": "set_clip", "clip": "shot.a", "values": {"after": "shot.b~1"}})
        self.assertEqual(doc["clips"]["shot.a"], {"after": "shot.b~1"})
        doc, _ = s.apply({"op": "set_clip", "clip": "shot.a", "values": {"after": "^"}})
        self.assertEqual(doc["clips"]["shot.a"], {"after": "^"})
        with self.assertRaises(KeyError):
            s.apply({"op": "set_clip", "clip": "shot.a", "values": {"after": "shot.zzz"}})
        with self.assertRaises(ValueError):
            s.apply({"op": "set_clip", "clip": "shot.b~1", "values": {"after": "shot.b~1"}})
        with self.assertRaises(ValueError):
            s.apply({"op": "set_clip", "clip": "shot.b", "values": {"after": "shot.b~2~1"}})   # inside its own parts
        with self.assertRaises(KeyError):
            s.apply({"op": "set_clip", "clip": "shot.nope", "values": {"remove": True}})      # never applied in silence
        self.assertEqual(s.load()["clips"], {"shot.a": {"after": "^"}})

    def test_remove_and_set_clips_all_or_nothing(self):
        s = self.s
        doc, res = s.apply({"op": "set_clips", "items": [
            {"clip": "shot.b~2~2", "values": {"remove": True}},
            {"clip": "shot.a", "values": {"after": "shot.b~1"}}]})
        self.assertEqual(doc["clips"], {"shot.b~2~2": {"remove": True}, "shot.a": {"after": "shot.b~1"}})
        with self.assertRaises(KeyError):
            s.apply({"op": "set_clips", "items": [
                {"clip": "shot.b~1", "values": {"remove": True}}, {"clip": "shot.zzz", "values": {"mute": True}}]})
        self.assertEqual(s.load()["clips"], doc["clips"])                 # the good item was not applied either
        with self.assertRaises(ValueError):
            s.apply({"op": "set_clips", "items": []})

    def test_digest_and_orphans(self):
        from super_parallax.edit.store import lost_moves
        s = self.s
        s.apply({"op": "set_clips", "items": [
            {"clip": "shot.b", "values": {"split": [12.5]}},
            {"clip": "shot.a", "values": {"after": "shot.b~1"}},
            {"clip": "shot.b~2~2", "values": {"remove": True}}]})
        s.apply({"op": "send", "by": "o dono"})
        text = round_digest(s, s.load(), 1)
        self.assertIn("split into 2 parts", text)
        self.assertIn("moved to just after shot.b~1", text)
        self.assertIn("removed, the gap closed", text)
        self.assertNotIn("no longer in the timeline", text)              # shot.b is a parent, not an orphan
        doc = s.load()
        doc["clips"]["shot.a"]["after"] = "shot.gone"
        self.assertEqual(lost_moves(doc["clips"], s.known_ids()), [("shot.a", "shot.gone")])


class PageTextTest(unittest.TestCase):
    """The page shows the session's messages in Portuguese; the CLI and the digest keep them in English."""

    def test_tela(self):
        from super_parallax.server import tela
        self.assertEqual(tela("no clip 'x' in the timeline"), "não há clipe 'x' na linha do tempo")
        self.assertEqual(tela("x.1: an audio clip needs src, from, to and at"),
                         "x.1: um clipe de áudio precisa de src, from, to e at")
        self.assertEqual(tela("super-parallax: /a/t.json is not valid JSON: Expecting value: line 3 column 7 (char 9)"),
                         "/a/t.json não é um JSON válido (linha 3, coluna 7)")
        self.assertEqual(tela("shot.a cannot go after itself"), "shot.a não pode ficar depois dele mesmo")
        self.assertEqual(tela("something new"), "something new")


if __name__ == "__main__":
    unittest.main()
