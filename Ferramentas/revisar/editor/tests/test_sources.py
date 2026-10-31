"""The fetcher: which source a link is, IIIF at full size (Presentation 2 and 3, with and without an image service,
size caps), metadata, the manifest line, the 4K flag and --add. A local server plays the IIIF side; nothing here
touches the internet (SUPER_PARALLAX_NET_TESTS=1 adds one real Commons lookup)."""
import http.server
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _offdisk  # noqa: E402,F401  (temp files off the system disk)

from PIL import Image  # noqa: E402

from super_parallax import sources  # noqa: E402


def png(w, h, colour=(200, 120, 40)):
    b = io.BytesIO()
    Image.new("RGB", (w, h), colour).save(b, "PNG")
    return b.getvalue()


class Server(http.server.ThreadingHTTPServer):
    routes: dict = {}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = self.server.routes.get(self.path.split("?")[0])
        if body is None:
            self.send_response(404); self.end_headers(); return
        self.send_response(200)
        self.send_header("Content-Type", "application/json" if body[:1] in b"{[" else "image/png")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class OfflineTest(unittest.TestCase):
    def test_kinds(self):
        k = sources.kind_of
        self.assertEqual(k("File:A b.jpg"), "commons")
        self.assertEqual(k("https://commons.wikimedia.org/wiki/File:A_b.jpg"), "commons")
        self.assertEqual(k("https://upload.wikimedia.org/wikipedia/commons/thumb/d/de/A_b.jpg/800px-A_b.jpg"), "commons")
        self.assertEqual(k("https://www.metmuseum.org/art/collection/search/356928"), "met")
        self.assertEqual(k("https://www.loc.gov/item/2002717347/"), "loc")
        self.assertEqual(k("https://gallica.bnf.fr/ark:/12148/btv1b550014819.item"), "gallica")
        self.assertEqual(k("https://gallica.bnf.fr/iiif/ark:/12148/btv1b550014819/manifest.json"), "iiif")
        self.assertEqual(k("https://iiif.example.org/image/X1/info.json"), "iiif")
        self.assertEqual(k("https://example.org/a.jpg"), "direct")

    def test_commons_titles(self):
        t = sources.commons_title
        self.assertEqual(t("https://commons.wikimedia.org/wiki/File:Ascension_de_Gay-Lussac.jpg"), "File:Ascension de Gay-Lussac.jpg")
        self.assertEqual(t("https://upload.wikimedia.org/wikipedia/commons/thumb/d/de/A%C3%A9_b.jpg/800px-A%C3%A9_b.jpg"),
                         "File:Aé b.jpg")                      # a thumbnail link still means the original

    def test_full_size_urls(self):
        f = sources.iiif_full
        self.assertEqual(f({"@context": "http://iiif.io/api/image/3/context.json", "id": "https://x/i", "width": 4000,
                            "height": 3000}), ("https://x/i/full/max/0/default.jpg", (4000, 3000)))
        self.assertEqual(f({"@context": "http://iiif.io/api/image/2/context.json", "@id": "https://x/i/", "width": 100,
                            "height": 50}), ("https://x/i/full/full/0/default.jpg", (100, 50)))
        self.assertEqual(f({"@context": "http://library.stanford.edu/iiif/image-api/1.1/context.json", "@id": "https://g/f1",
                            "width": 10, "height": 20})[0], "https://g/f1/full/full/0/native.jpg")
        self.assertEqual(f({"@context": "http://iiif.io/api/image/3/context.json", "id": "https://x/i", "width": 8000,
                            "height": 4000, "maxWidth": 4000})[1], (4000, 2000))      # the server's cap

    def test_slugs(self):
        self.assertEqual(sources.slugify("Vue de la terrasse de Mr. Franklin à Passi"), "vue_de_la_terrasse_de_mr_franklin_a_passi")


class FetchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = Server(("127.0.0.1", 0), Handler)
        base = cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        v3 = {"@context": "http://iiif.io/api/image/3/context.json", "id": f"{base}/img/big", "width": 400, "height": 300}
        cls.srv.routes = {
            "/img/big/info.json": json.dumps(v3).encode(),
            "/img/big/full/max/0/default.jpg": png(400, 300),
            "/img/small/info.json": json.dumps({**v3, "id": f"{base}/img/small", "width": 40, "height": 30}).encode(),
            "/img/small/full/max/0/default.jpg": png(40, 30),
            "/plain.png": png(4000, 100),
            # Presentation 2: two canvases, the second the larger; French metadata; a canvas with only an image link
            "/m2/manifest": json.dumps({"@context": "http://iiif.io/api/presentation/2/context.json", "label": "Shelf 1",
                "license": "https://creativecommons.org/publicdomain/zero/1.0/",
                "metadata": [{"label": "Titre", "value": ["Vue de Passy"]}, {"label": "Auteur", "value": ["Anonyme"]}],
                "sequences": [{"canvases": [
                    {"width": 40, "height": 30, "images": [{"resource": {"@id": f"{base}/x.jpg",
                                                                         "service": {"@id": f"{base}/img/small"}}}]},
                    {"width": 400, "height": 300, "images": [{"resource": {"@id": f"{base}/x2.jpg",
                                                                           "service": {"@id": f"{base}/img/big"}}}]}]}]}).encode(),
            "/m3/manifest": json.dumps({"@context": "http://iiif.io/api/presentation/3/context.json",
                "label": {"en": ["A plain one"]}, "items": [{"width": 4000, "height": 100, "items": [{"items": [
                    {"body": {"id": f"{base}/plain.png", "type": "Image"}}]}],
                    "metadata": [{"label": {"en": ["Rights"]}, "value": {"en": ["CC0"]}}]}]}).encode(),
        }
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.out = Path(tempfile.mkdtemp())

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        shutil.rmtree(cls.out)

    def rows(self):
        return [json.loads(l) for l in (self.out / "manifest.jsonl").read_text().splitlines()]

    def test_presentation_2_takes_the_largest_canvas(self):
        row = sources.fetch(f"{self.base}/m2/manifest", self.out, log=lambda m: None)
        self.assertEqual((row["file"], row["orig_size"]), ("vue_de_passy.png", [400, 300]))
        self.assertEqual((row["title"], row["artist"]), ("Vue de Passy", "Anonyme"))
        self.assertIn("publicdomain/zero", row["license"])
        self.assertIn("2 images", " ".join(row["notes"]))
        self.assertEqual(self.rows()[-1]["slug"], "vue_de_passy")
        row = sources.fetch(f"{self.base}/m2/manifest", self.out, name="first", canvas=1, log=lambda m: None)
        self.assertEqual(row["orig_size"], [40, 30])

    def test_presentation_3_without_a_service_and_the_4k_flag(self):
        said = []
        row = sources.fetch(f"{self.base}/m3/manifest", self.out, name="plain", log=said.append)
        self.assertEqual((row["orig_size"], row["license"], row["title"]), ([4000, 100], "CC0", "A plain one"))
        self.assertNotIn("smaller than 4K", said[0])                  # 4000 px long: it can fill a 4K frame
        said = []
        sources.fetch(f"{self.base}/img/small/info.json", self.out, name="tiny", log=said.append)
        self.assertIn("smaller than 4K", said[0])

    def test_info_downloads_nothing(self):
        before = set(self.out.iterdir())
        row = sources.fetch(f"{self.base}/img/big/info.json", self.out, info_only=True, log=lambda m: None)
        self.assertEqual(row["orig_size"], [400, 300])
        self.assertEqual(set(self.out.iterdir()), before)

    def test_add_by_hand(self):
        f = self.out / "loc_print.tif"
        Image.new("RGB", (5000, 3000)).save(f)
        row = sources.add(f, "https://www.loc.gov/item/123/", license="No known restrictions", log=lambda m: None)
        self.assertEqual((row["orig_size"], row["source"]), ([5000, 3000], "www.loc.gov (downloaded by hand)"))
        self.assertEqual(self.rows()[-1]["file"], "loc_print.tif")


@unittest.skipUnless(os.environ.get("SUPER_PARALLAX_NET_TESTS"), "set SUPER_PARALLAX_NET_TESTS=1 to reach Commons")
class NetTest(unittest.TestCase):
    def test_commons_info(self):
        row = sources.fetch("https://commons.wikimedia.org/wiki/File:Ascension_de_Gay-Lussac.jpg", info_only=True,
                            log=lambda m: None)
        self.assertEqual(row["orig_size"], [1137, 1430])


if __name__ == "__main__":
    unittest.main()
