"""Sharing: a package with macOS junk in it ("._x" files, .DS_Store) goes to a drive without it. The drive here is an
rclone remote of the local kind, in a config of the test's own, so nothing reaches a real drive. Local remotes can't
make links, so the share ends with that error, after the upload this test checks."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _offdisk  # noqa: E402,F401  (temp files off the system disk)

from super_parallax.edit.share import ShareError, share  # noqa: E402


@unittest.skipUnless(shutil.which("rclone"), "needs rclone")
class ShareTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        conf = self.root / "rclone.conf"
        conf.write_text("[t]\ntype = local\n")
        self.env = {k: os.environ.get(k) for k in ("RCLONE_CONFIG", "RCLONE_CACHE_DIR")}
        os.environ["RCLONE_CONFIG"] = str(conf)
        os.environ["RCLONE_CACHE_DIR"] = str(self.root / "cache")

    def tearDown(self):
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.root)

    def test_no_macos_junk(self):
        pkg = self.root / "pkg"
        (pkg / "media").mkdir(parents=True)
        (pkg / "Cut.xml").write_text("<xmeml/>")
        (pkg / "export.json").write_text(json.dumps({"xml": str(pkg / "Cut.xml")}))
        (pkg / "media" / "a.mp4").write_bytes(b"x" * 100)
        for junk in ("._Cut.xml", ".DS_Store", "media/._a.mp4", "media/.DS_Store", "._media"):
            (pkg / junk).write_bytes(b"\0\5\26\7")
        (pkg / "__MACOSX").mkdir()
        (pkg / "__MACOSX" / "x").write_text("x")
        drive = self.root / "drive"
        (drive / "Cut").mkdir(parents=True)
        (drive / "Cut" / "._stale").write_text("from an older upload")     # junk already on the drive
        with self.assertRaises(ShareError) as e:
            share(pkg, f"t:{drive}", log=lambda m: None)
        self.assertIn("no link", str(e.exception))                         # the upload itself went through
        on_drive = sorted(str(p.relative_to(drive / "Cut")) for p in (drive / "Cut").rglob("*"))
        self.assertEqual(on_drive, ["Cut.xml", "export.json", "media", "media/a.mp4"])
        left = sorted(str(p.relative_to(pkg)) for p in pkg.rglob("*"))
        self.assertEqual(left, ["Cut.xml", "export.json", "media", "media/a.mp4"])   # and the package is clean

    def test_shared_before_keeps_its_link(self):
        pkg = self.root / "pkg"
        pkg.mkdir()
        (pkg / "Cut.xml").write_text("<xmeml/>")
        drive = self.root / "drive"
        drive.mkdir()
        old = {"to": f"t:{drive}/Cut", "link": "https://example.org/the-old-link", "at": "earlier"}
        (pkg / "export.json").write_text(json.dumps({"xml": str(pkg / "Cut.xml"), "shared": old}))
        rep = share(pkg, f"t:{drive}", log=lambda m: None)           # the local remote can't link: the old link holds
        self.assertEqual(rep["shared"]["link"], old["link"])
        self.assertTrue((drive / "Cut" / "Cut.xml").exists())


if __name__ == "__main__":
    unittest.main()
