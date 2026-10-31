import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from media_resolver.resolve import import_clip
from media_resolver.util import ResolverError, file_hash


class ResolveImportTests(unittest.TestCase):
    def test_changed_asset_is_rejected_before_contacting_resolve(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/"clip.mov").write_bytes(b"changed by editor")
            manifest=root/"provenance.json"
            manifest.write_text(json.dumps({"clip":{"file":"clip.mov","sha256":"0"*64}}))
            with patch("media_resolver.resolve.importlib.util.spec_from_file_location") as loader:
                with self.assertRaises(ResolverError):
                    import_clip(manifest,"Expected")
                loader.assert_not_called()

    def test_project_mismatch_cannot_import(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);clip=root/"clip.mov";clip.write_bytes(b"fixture")
            manifest=root/"provenance.json"
            manifest.write_text(json.dumps({"clip":{"file":"clip.mov","sha256":file_hash(clip)}}))
            project=Mock();project.GetName.return_value="Another project"
            app=Mock();app.GetProjectManager.return_value.GetCurrentProject.return_value=project
            api=SimpleNamespace(scriptapp=lambda _:app)
            spec=SimpleNamespace(loader=Mock())
            with patch("media_resolver.resolve.importlib.util.spec_from_file_location",return_value=spec), patch("media_resolver.resolve.importlib.util.module_from_spec",return_value=api), patch.object(Path,"exists",return_value=True):
                with self.assertRaises(ResolverError):
                    import_clip(manifest,"Expected")
                project.GetMediaPool.assert_not_called()

    def test_success_requires_resolve_confirmation(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);clip=root/"clip.mov";clip.write_bytes(b"fixture")
            manifest=root/"provenance.json"
            manifest.write_text(json.dumps({"clip":{"file":"clip.mov","sha256":file_hash(clip)}}))
            project=Mock();project.GetName.return_value="Expected"
            project.GetMediaPool.return_value.ImportMedia.return_value=[object()]
            app=Mock();app.GetProjectManager.return_value.GetCurrentProject.return_value=project
            api=SimpleNamespace(scriptapp=lambda _:app)
            spec=SimpleNamespace(loader=Mock())
            with patch("media_resolver.resolve.importlib.util.spec_from_file_location",return_value=spec), patch("media_resolver.resolve.importlib.util.module_from_spec",return_value=api), patch.object(Path,"exists",return_value=True):
                result=import_clip(manifest,"Expected")
                self.assertTrue(result["imported"])
                project.GetMediaPool.return_value.ImportMedia.assert_called_once_with([str(clip.resolve())])


if __name__=='__main__':
    unittest.main()
