import concurrent.futures
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import unittest
from urllib.parse import urlsplit, parse_qs

from media_resolver.cache import Cache
from media_resolver.clipping import probe, executable
from media_resolver.config import Config
from media_resolver.net import HTTP, checked_url
from media_resolver.service import Resolver
from media_resolver.setup import embedded_torbox_key, import_addons
from media_resolver.sources import Candidate, Media, Sources, rank
from media_resolver.torbox import TorBox, select_file
from media_resolver.util import ResolverError, atomic_json, file_hash, lock, seconds


class CoreTests(unittest.TestCase):
    def test_timestamp_formats(self):
        self.assertEqual(seconds("01:02:03.5"), 3723.5)
        self.assertEqual(seconds("02:03"), 123)
        for value in ("nan", "inf", -1, "1:60:00", "1:-2:00", "x"):
            with self.subTest(value=value), self.assertRaises(ResolverError):
                seconds(value)

    def test_https_validation(self):
        for u in ("file:///etc/passwd", "http://example.com/a", "https://user:password@example.com/a"):
            with self.assertRaises(ResolverError):
                checked_url(u)
        checked_url("http://127.0.0.1:1234/a", True)

    def test_rank(self):
        def c(label):
            return Candidate("s", "permission", "publisher", label, "torrent", "a"*40)
        ranked = rank([c("1080p CAM"), c("2160p HDR AV1"), c("1080p WEB-DL x264")])
        self.assertEqual(len(ranked), 2)
        self.assertIn("WEB-DL", ranked[0].label)

    def test_public_candidate_hides_signed_url(self):
        c = Candidate("s", "authorized", "provider", "1080p", "http", "https://x/path?token=SECRET", headers={"Authorization":"SECRET"})
        self.assertNotIn("SECRET", json.dumps(c.public()))

    def test_torbox_key_only_explicit(self):
        from urllib.parse import quote
        url = "https://x/" + quote(json.dumps({"debrid": [{"provider": "torbox", "apiKey": "private-test-key"}]})) + "/manifest.json"
        self.assertEqual(embedded_torbox_key(url), "private-test-key")
        self.assertIsNone(embedded_torbox_key("https://x/opaque-random-token/manifest.json"))

    def test_episode_selection_not_torrent_id_index(self):
        media = Media("Show", "tt000", 1, 2)
        c = Candidate("s", "permission", "publisher", "1080p", "torrent", "a"*40, file_idx=0)
        files = [{"id": 1, "name":"Show.S01E01.mkv", "size":9999}, {"id":42, "name":"Show.S01E02.mkv", "size":100}]
        self.assertEqual(select_file(files, c, media)["id"], 42)
        with self.assertRaises(ResolverError):
            select_file(files[:1], c, media)

    def test_ambiguous_pack_is_rejected(self):
        c = Candidate("s", "permission", "publisher", "1080p", "torrent", "a"*40)
        with self.assertRaises(ResolverError):
            select_file([{"id":0,"name":"video1.mkv"},{"id":1,"name":"video2.mkv"}], c, Media("Show","tt0",1,1))

    def test_episode_mismatch_even_filename_hint(self):
        c = Candidate("s", "permission", "publisher", "1080p", "torrent", "a"*40, filename="Show.S01E03.mkv")
        with self.assertRaises(ResolverError):
            select_file([{"id":0,"name":c.filename}], c, Media("Show","tt0",1,2))

    def test_episode_mismatch_in_x_notation(self):
        c = Candidate("s", "permission", "publisher", "1080p", "torrent", "a"*40, filename="Show.1x03.mkv")
        with self.assertRaises(ResolverError):
            select_file([{"id":0,"name":c.filename}], c, Media("Show","tt0",1,2))


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root_temp = tempfile.TemporaryDirectory()
        cls.video = Path(cls.root_temp.name) / "fixture.mp4"
        subprocess.run([executable("ffmpeg"), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24",
                        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "12", "-c:v", "libx264", "-c:a", "aac", str(cls.video)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.root_temp.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cfg = Config(self.root / "private/config.json").initialize()
        self.cfg.update(lambda d: d.update(cache_root=str(self.root/"buffer"), min_free_gb=0,
            title_overrides={"sample":"tt0000001"}, sources=[{"id":"publisher","type":"catalog","enabled":True,"authorized":True,
            "authorization":"Generated audiovisual test fixture", "items":{"tt0000001:1:1":[{"path":str(self.video),"name":"1080p WEB-DL H264"}]}}]))
        self.resolver = Resolver(self.cfg.path)

    def tearDown(self):
        self.tmp.cleanup()

    def clip(self, resolver=None, project="ProjectA", **kwargs):
        return (resolver or self.resolver).get_clip("Sample",1,1,"00:00:03","00:00:06",self.root/project/"assets",**kwargs)

    def expire(self):
        with closing(self.resolver.cache.connect()) as db, db:
            db.execute("UPDATE blobs SET last_used=?", (time.time()-15*86400,))

    def test_real_clip_prores_pcm_and_margins(self):
        result = self.clip()
        data = json.loads(Path(result["provenance"]).read_text())
        p = probe(Path(result["clip"]))
        self.assertEqual(p["video"]["codec_name"], "prores")
        self.assertEqual(p["audio"][0]["codec_name"], "pcm_s24le")
        self.assertAlmostEqual(p["duration"], 7, delta=0.05)
        self.assertEqual(data["clip"]["actual_start"], 1)
        self.assertEqual(data["clip"]["actual_end"], 8)
        self.assertEqual(file_hash(Path(result["clip"])), data["clip"]["sha256"])
        self.assertEqual(file_hash(self.video), data["episode"]["sha256"])

    def test_reuse_between_projects_without_reacquisition(self):
        self.clip()
        self.resolver._download = lambda *a: self.fail("Repeated acquisition")
        self.resolver.sources.candidates = lambda *a: self.fail("Repeated source lookup")
        second = self.clip(project="ProjectB")
        self.assertTrue(second["cache_hit"])
        self.assertEqual(len(self.resolver.cache.status()), 1)

    def test_identical_request_reuses_clip(self):
        first = self.clip()
        second = self.clip()
        self.assertEqual(first["clip"], second["clip"])
        self.assertTrue(second["clip_reused"])

    def test_changed_project_clip_is_never_overwritten(self):
        first = self.clip()
        Path(first["clip"]).write_bytes(b"user edit")
        with self.assertRaises(ResolverError):
            self.clip()
        self.assertEqual(Path(first["clip"]).read_bytes(), b"user edit")

    def test_cleanup_preserves_projects_and_source(self):
        result = self.clip()
        hash_before = file_hash(Path(result["clip"]))
        self.expire()
        preview = self.resolver.cache.cleanup()
        self.assertEqual(len(preview["expired"]), 1)
        self.assertEqual(len(self.resolver.cache.status()), 1)
        cleanup = self.resolver.cache.cleanup(apply=True)
        self.assertEqual(len(cleanup["removed"]), 1)
        self.assertTrue(self.video.exists())
        self.assertEqual(file_hash(Path(result["clip"])), hash_before)
        self.assertTrue(Path(result["provenance"]).exists())

    def test_reuse_renews_ttl(self):
        self.clip()
        self.expire()
        self.clip(project="ProjectB")
        self.assertEqual(self.resolver.cache.cleanup(apply=True)["removed"], [])
        self.assertGreater(self.resolver.cache.status()[0]["expires_at"], time.time()+13.99*86400)

    def test_live_lease_blocks_cleanup(self):
        self.clip()
        row = self.resolver.cache.find("tt0000001:1:1", {"publisher"})
        with self.resolver.cache.lease(row):
            self.expire()
            result = self.resolver.cache.cleanup(apply=True)
            self.assertEqual(len(result["busy"]), 1)
            self.assertEqual(result["removed"], [])

    def test_symlink_cache_object_never_deleted(self):
        clip = self.clip()
        sha = self.resolver.cache.status()[0]["sha256"]
        path = self.resolver.cache.object_path(sha)
        path.unlink()
        path.symlink_to(clip["clip"])
        self.expire()
        result = self.resolver.cache.cleanup(apply=True)
        self.assertEqual(result["unsafe"], [sha])
        self.assertTrue(Path(clip["clip"]).exists())

    def test_cache_cannot_be_project_assets(self):
        with self.assertRaises(ResolverError):
            self.resolver.get_clip("Sample",1,1,1,2,self.root/"buffer/assets")

    def test_invalid_range_no_output(self):
        with self.assertRaises(ResolverError):
            self.resolver.get_clip("Sample",1,1,10,20,self.root/"ProjectA/assets")
        self.assertEqual(list((self.root/"ProjectA/assets").glob("*/clip.*")), [])

    def test_concurrent_projects_single_acquisition(self):
        count = [0]
        counter_lock = threading.Lock()
        original = Resolver._download
        def download(instance, *args):
            with counter_lock:
                count[0] += 1
            time.sleep(0.1)
            return original(instance, *args)
        from unittest.mock import patch
        with patch.object(Resolver, "_download", download), concurrent.futures.ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda project: self.clip(Resolver(self.cfg.path), project), ["ProjectA","ProjectB"]))
        self.assertEqual(count[0], 1)
        self.assertTrue(all(Path(r["clip"]).exists() for r in results))

    def test_disabled_source_not_resolved_or_reused(self):
        self.clip()
        self.cfg.update(lambda d: d["sources"][0].update(enabled=False))
        with self.assertRaises(ResolverError):
            self.clip(Resolver(self.cfg.path), "ProjectB")

    def test_corrupt_cached_bytes_are_reacquired(self):
        self.clip()
        sha = self.resolver.cache.status()[0]["sha256"]
        path = self.resolver.cache.object_path(sha)
        with path.open("r+b") as f:
            f.write(b"corrupt")
        self.clip(project="ProjectB")
        self.assertEqual(file_hash(path), sha)

    def test_stale_partial_cleaned_unknown_preserved(self):
        partial = self.resolver.cache.parts / ("a"*32+".part")
        partial.write_bytes(b"unfinished")
        unknown = self.resolver.cache.parts / "keep.txt"
        unknown.write_bytes(b"user data")
        old = time.time()-15*86400
        os.utime(partial, (old,old))
        self.resolver.cache.cleanup(apply=True)
        self.assertFalse(partial.exists())
        self.assertTrue(unknown.exists())

    def test_margin_clamps_to_episode_boundaries(self):
        result = self.resolver.get_clip("Sample",1,1,0.25,11.5,self.root/"A/assets",before=5,after=5)
        data = json.loads(Path(result["provenance"]).read_text())
        self.assertEqual(data["clip"]["actual_start"],0)
        self.assertEqual(data["clip"]["actual_end"],12)


class APITests(unittest.TestCase):
    setUpClass = classmethod(PipelineTests.setUpClass.__func__)
    tearDownClass = classmethod(PipelineTests.tearDownClass.__func__)
    setUp = PipelineTests.setUp
    tearDown = PipelineTests.tearDown
    clip = PipelineTests.clip
    # Independent tests use real HTTP against a local fake API, never paid resources.
    def test_addon_torbox_download_clip_contract(self):
        calls = []
        video_bytes = self.video.read_bytes()
        infohash = "f"*40
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*a): pass
            def do_GET(self):
                parsed = urlsplit(self.path)
                calls.append(("GET",parsed.path,parse_qs(parsed.query)))
                if parsed.path.endswith(".media"):
                    self.send_response(200);self.send_header("Content-Type","video/mp4");self.send_header("Content-Length",str(len(video_bytes)));self.end_headers();self.wfile.write(video_bytes);return
                if parsed.path.startswith("/stream/"):
                    data = {"streams":[{"name":"1080p WEB-DL x264", "infoHash":infohash,"fileIdx":0,"behaviorHints":{"filename":"Demo.S01E01.mp4"}}]}
                elif parsed.path.endswith("checkcached"):
                    data = {"success":True,"data":{infohash:{"hash":infohash}}}
                elif parsed.path.endswith("mylist"):
                    if parsed.query and "id" in parse_qs(parsed.query):
                        data = {"success":True,"data":{"id":17,"hash":infohash,"download_finished":True,"download_present":True,"files":[{"id":91,"name":"Demo.S01E01.mp4","size":len(video_bytes)}]}}
                    else: data = {"success":True,"data":[]}
                elif parsed.path.endswith("requestdl"):
                    self.assert_key = parse_qs(parsed.query)
                    data = {"success":True,"data":"http://127.0.0.1:%d/video.media" % self.server.server_port}
                else: data = {"success":False}
                b=json.dumps(data).encode(); self.send_response(200);self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
            def do_POST(self):
                body=self.rfile.read(int(self.headers['Content-Length']))
                calls.append(("POST",self.path,body))
                b=json.dumps({"success":True,"data":{"torrent_id":17}}).encode()
                self.send_response(200);self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base="http://127.0.0.1:%d" % server.server_port
        try:
            self.cfg.update(lambda d:d.update(sources=[{"id":"test-addon","type":"stremio","authorized":True,"authorization":"Synthetic local API fixture",
                "manifest_url":base+"/manifest.json","manifest":{"resources":["stream"],"types":["series"]}}]))
            http=HTTP(allow_loopback=True)
            resolver=Resolver(self.cfg.path,http,TorBox("test-secret-key",http,base,wait_seconds=1,poll_seconds=1))
            result=self.clip(resolver)
            data=json.loads(Path(result["provenance"]).read_text())
            self.assertEqual(data["acquisition"]["torbox_file_id"],91)
            self.assertNotIn("test-secret-key",Path(result["provenance"]).read_text())
            self.assertEqual(sum(x[0]=="POST" for x in calls),1)
            self.clip(resolver,"ProjectB")
            self.assertEqual(sum(x[1]=="/video.media" for x in calls),1)
            dl=next(c for c in calls if c[1].endswith("requestdl"))
            self.assertEqual(dl[2]["file_id"],["91"])
        finally:
            server.shutdown();server.server_close();thread.join()


if __name__ == "__main__":
    unittest.main()
