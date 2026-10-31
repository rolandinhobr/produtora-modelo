from contextlib import closing
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.request import Request

from media_resolver.cache import Cache
from media_resolver.clipping import probe
from media_resolver.config import Config
from media_resolver.net import HTTP, SafeRedirect
from media_resolver.setup import import_addons, stremio_result
from media_resolver.sources import Candidate, Media, Sources
from media_resolver.torbox import TorBox
from media_resolver.util import AcquisitionPending, ResolverError, file_hash


class FailureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()

    def test_http_truncated_media_not_accepted(self):
        class Response(io.BytesIO):
            headers = {"Content-Length":"30", "Content-Type":"video/mp4"}
        http=HTTP()
        with patch.object(http,"open",return_value=Response(b"short")):
            with self.assertRaises(ResolverError):
                http.download("https://publisher/media", self.root/"part", reserve=0)

    def test_http_download_limit(self):
        class Response(io.BytesIO):
            headers={"Content-Type":"video/mp4"}
        http=HTTP()
        with patch.object(http,"open",return_value=Response(b"large")):
            with self.assertRaises(ResolverError):
                http.download("https://publisher/media",self.root/"part",max_bytes=3,reserve=0)

    def test_redirect_drops_credentials_across_origins(self):
        request=Request("https://addon.example/play",headers={"Authorization":"private", "Cookie":"private", "X-Api-Key":"private", "User-Agent":"test"})
        redirected=SafeRedirect().redirect_request(request,None,302,"Found",{},"https://cdn.example/file")
        self.assertNotIn("Authorization",redirected.headers)
        self.assertNotIn("Cookie",redirected.headers)
        self.assertNotIn("X-api-key",redirected.headers)
        self.assertEqual(redirected.headers["User-agent"],"test")

    def test_redirect_https_downgrade_blocked(self):
        with self.assertRaises(ResolverError):
            SafeRedirect().redirect_request(Request("https://publisher/file"),None,302,"Found",{},"http://publisher/file")

    def test_manifest_input_not_executed_by_ffmpeg(self):
        p=self.root/"malicious.mp4"
        p.write_text("ffconcat version 1.0\nfile /private/media.mov\n")
        with patch("media_resolver.clipping.run", side_effect=AssertionError("Must not run ffmpeg")), self.assertRaises(ResolverError):
            probe(p)

    def test_existing_torbox_job_resumed_without_create(self):
        t=TorBox("test", wait_seconds=0)
        routes=[]
        def api(route,params=None,**kwargs):
            routes.append(route)
            if route.endswith("mylist") and (not params or "id" not in params):
                return [{"id":99,"hash":"a"*40}]
            return {"id":99,"download_finished":False,"download_present":False}
        t.api=api
        c=Candidate("s","test","publisher","movie","torrent","a"*40)
        with self.assertRaises(AcquisitionPending):
            t.acquire_url(c,Media("Movie","tt0"))
        self.assertNotIn("/torrents/createtorrent",routes)

    def test_torbox_readiness_requires_present_and_finished(self):
        t=TorBox("test",wait_seconds=0)
        t._existing=lambda _: {"id":1}
        t.api=lambda *a,**kw: {"download_finished":True,"download_present":False,"files":[]}
        with self.assertRaises(AcquisitionPending):
            t.acquire_url(Candidate("s","test","publisher","movie","torrent","a"*40),Media("Movie","tt0"))

    def test_orphan_cleanup_is_restricted_to_managed_objects(self):
        c=Cache(self.root/"buffer")
        orphan=c.objects/("b"*64+".media")
        orphan.write_bytes(b"orphan")
        keep=c.objects/"user-file.media"
        keep.write_bytes(b"preserve")
        old=time.time()-15*86400
        os.utime(orphan,(old,old));os.utime(keep,(old,old))
        report=c.cleanup(apply=True)
        self.assertEqual(report["orphans"],["b"*64])
        self.assertTrue(keep.exists())

    def test_export_import_preserves_disabled_authorization(self):
        cfg=Config(self.root/"private/config.json").initialize()
        item={"transportUrl":"https://publisher.example/stremio?key=secret", "manifest":{"name":"Publisher","resources":["stream"],"types":["series"]}}
        import_addons(cfg,{"addons":[item]})
        self.assertEqual(cfg.data["sources"][0]["manifest_url"],"https://publisher.example/stremio/manifest.json?key=secret")
        cfg.update(lambda d:d["sources"][0].update(enabled=False))
        import_addons(cfg,{"addons":[item]})
        self.assertEqual(cfg.authorized_sources(),[])
        self.assertEqual(cfg.path.stat().st_mode & 0o777,0o600)

    def test_stremio_expired_link_is_readable_error(self):
        expired={"result":None,"error":{"code":101,"message":"Invalid or expired token"}}
        with self.assertRaises(ResolverError) as e:
            stremio_result(expired,"Vínculo vencido.")
        self.assertIn("Invalid or expired token",str(e.exception))
        self.assertEqual(stremio_result({"result":{"authKey":"x"},"error":None},"falha"),{"authKey":"x"})

    def test_ambiguous_title_does_not_choose_first(self):
        cfg=Config(self.root/"private/config.json").initialize()
        source=Sources(cfg)
        source.search=lambda *a:[{"id":"tt1","title":"Same Name"},{"id":"tt2","title":"Same Name"}]
        with self.assertRaises(ResolverError):
            source.media("Same Name",1,1)

    def test_mediafusion_http_adapter_preserves_torrent_identity(self):
        cfg=Config(self.root/"private/config.json").initialize()
        cfg.update(lambda d:d.update(sources=[{"id":"s","type":"stremio","authorized":True,"authorization":"test", "manifest_url":"https://publisher.example/manifest.json",
            "manifest":{"id":"stremio.addons.mediafusion|test","resources":["stream"],"types":["movie"]}}]))
        http=HTTP()
        http.json=lambda *a,**kw:{"streams":[{"name":"1080p", "url":"https://publisher.example/private/playback/torbox/"+"f"*40}]}
        candidates=Sources(cfg,http).candidates(Media("Movie","tt1"))
        self.assertEqual(candidates[0].kind,"torrent")
        self.assertEqual(candidates[0].locator,"f"*40)


if __name__ == '__main__':
    unittest.main()
