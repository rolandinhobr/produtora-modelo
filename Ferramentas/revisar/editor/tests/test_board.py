import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from super_parallax.board import spec as spec_mod
from super_parallax.board.digest import digest, ratings_export, usable
from super_parallax.board.images import BACKEND, Cache
from super_parallax.board.store import Board


def png(path: Path, w: int, h: int, rgb=(120, 90, 60)) -> Path:
    """A plain RGB PNG written with the standard library."""
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return path


class BoardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        img = self.root / "img"
        img.mkdir()
        for name, w, h in [("harbour", 40, 30), ("fort", 30, 40), ("cliff", 50, 20), ("storm", 20, 20)]:
            png(img / f"{name}.png", w, h)
        self.dir = self.root / "board"
        self.dir.mkdir()
        self.write_spec()

    def tearDown(self):
        self.tmp.cleanup()

    def write_spec(self, **extra):
        item = lambda i, **kw: {"id": i, "file": f"../img/{i}.png", "license": "Public domain",
                                "source": f"https://example.org/{i}", **kw}
        spec = {"title": "Test board", "about": "Pick the harbour.", "min_px": 35, "sections": [
            {"id": "harbour", "title": "The harbour", "line": "a line", "items": [
                item("harbour", why="the only view"), item("fort", tags=["in the cut"])]},
            {"id": "sea", "title": "The sea", "items": [item("cliff"), item("storm")]},
        ], **extra}
        (self.dir / "board.json").write_text(json.dumps(spec))

    # ------------------------------------------------------------------ spec
    def test_spec_requires_licence_and_source_and_unique_ids(self):
        spec = {"sections": [{"title": "A", "items": [
            {"file": "../img/harbour.png", "source": "x"},
            {"id": "fort", "file": "../img/fort.png", "licence": "CC0"},
            {"id": "fort", "file": "../img/missing.png", "license": "CC0", "source": "y"},
        ]}]}
        with self.assertRaises(spec_mod.SpecError) as cm:
            spec_mod.normalise(spec, self.dir)
        errs = "\n".join(cm.exception.errors)
        self.assertIn("harbour: missing 'license'", errs)
        self.assertIn("fort: missing 'source'", errs)
        self.assertIn("duplicate id", errs)
        self.assertIn("file not found", errs)

    def test_import_cleans_commons_metadata(self):
        man = self.root / "manifest.jsonl"
        rows = [
            {"slug": "harbour", "file": "img/harbour.png", "title": "File:Jan Smit - The Harbour.jpg",
             "artist": "Jan Smit", "date": "between 1824 and 1825date QS:P,+1824-00-00T00:00:00Z/8",
             "license": "Public domain", "page": "https://commons.example/File:Harbour.jpg"},
            {"slug": "harbour_old", "file": "img/harbour.png", "title": "older row for the same file", "license": "x",
             "page": "p"},
        ]
        man.write_text("\n".join(json.dumps(r) for r in rows))
        spec = spec_mod.spec_from_rows(spec_mod.read_manifest(man), self.dir)
        items = spec["sections"][0]["items"]
        self.assertEqual(len(items), 1)  # later row wins for the same file
        self.assertEqual(items[0]["title"], "older row for the same file")
        row = spec_mod.spec_from_rows([{**rows[0], "file": str(self.root / "img/harbour.png")}], self.dir)
        it = row["sections"][0]["items"][0]
        self.assertEqual((it["title"], it["date"], it["file"]), ("The Harbour", "between 1824 and 1825",
                                                                 "../img/harbour.png"))
        self.assertEqual(spec_mod.clean_title("File:Cloud Study - Google Art Project (2443587).jpg", "", "x"),
                         "Cloud Study")
        self.assertEqual(spec_mod.clean_title("Brooklyn Museum - Kero MET DP-13440-026", "", "x"), "Kero")
        self.assertEqual(spec_mod.clean('<span title="French'), "")
        self.assertEqual(spec_mod.clean("Unknown authorUnknown author"), "")

    # ------------------------------------------------------------------ ops + digest
    def test_rounds_digest_and_usable(self):
        b = Board(self.dir)
        b.apply({"op": "rate", "id": "harbour", "rating": "love"})
        b.apply({"op": "rate", "id": "fort", "rating": "veto"})
        b.apply({"op": "note", "id": "fort", "text": "too dark"})
        with self.assertRaises(KeyError):
            b.apply({"op": "rate", "id": "nope", "rating": "love"})
        with self.assertRaises(ValueError):
            b.apply({"op": "rate", "id": "cliff", "rating": "meh"})
        doc, res = b.apply({"op": "send", "message": "looks good", "by": "Director"})
        self.assertEqual(res["round"], 1)

        text = digest(b, b.spec(), doc, round_n=1)
        self.assertIn('# Board “Test board” · round 1', text)
        self.assertIn("by Director", text)
        self.assertIn("message with it: “looks good”", text)
        self.assertIn("4 images: love 1 · like 0 · dislike 0 · veto 1 · untouched 2", text)
        self.assertIn("love      harbour\n", text)
        self.assertIn("veto      fort “too dark”", text)
        self.assertIn("## all untouched: The sea (2)", text)

        b.apply({"op": "rate", "id": "fort", "rating": None})     # un-veto
        b.apply({"op": "rate", "id": "cliff", "rating": "like"})
        doc, _ = b.apply({"op": "send"})
        text = digest(b, b.spec(), doc, round_n=2)
        self.assertIn("2 changed since round 1", text)
        self.assertIn("like      cliff (was untouched)", text)
        self.assertIn("cleared   fort “too dark” (was veto)", text)

        picks = {p["section"]: p for p in usable(b.spec(), doc)}
        self.assertEqual([u["id"] for u in picks["sea"]["usable"]], ["cliff", "storm"])
        b.apply({"op": "rate", "id": "storm", "rating": "veto"})
        picks = {p["section"]: p for p in usable(b.spec(), b.load())}
        self.assertEqual(picks["sea"]["vetoed"], ["storm"])

        exp = ratings_export(b, b.spec(), b.load())
        self.assertEqual(exp["rated"]["harbour"]["rating"], "love")
        self.assertEqual(exp["unsent_changes"], 1)
        self.assertTrue((self.dir / "BOARD.md").read_text().startswith("# Board “Test board” · current ratings, 1 change"))

    def test_read_marks_rounds(self):
        b = Board(self.dir)
        b.apply({"op": "send"})
        doc, res = b.apply({"op": "read", "by": "Agent"})
        self.assertEqual(res["read"], [1])
        self.assertEqual(doc["rounds"][0]["read_by"], "Agent")

    # ------------------------------------------------------------------ images
    @unittest.skipIf(BACKEND == "none", "no image backend")
    def test_thumbnails_sizes_and_cache(self):
        b = Board(self.dir)
        items = list(b.spec()["items"].values())
        idx = Cache(self.dir).prepare(items)
        self.assertEqual((idx["fort"]["w"], idx["fort"]["h"]), (30, 40))
        self.assertTrue((self.dir / ".cache" / idx["fort"]["thumb"]).exists())
        calls = []
        Cache(self.dir).prepare(items, progress=lambda *a: calls.append(a))
        self.assertEqual(calls, [])  # nothing changed, nothing redone


if __name__ == "__main__":
    unittest.main()
