"""Explicit, reversible import into the current DaVinci Resolve media pool."""
import importlib.util
import json
from pathlib import Path
from .util import ResolverError, file_hash


def import_clip(provenance_path, expected_project=None):
    manifest = Path(provenance_path).expanduser().resolve()
    data = json.loads(manifest.read_text())
    name = data["clip"]["file"]
    if Path(name).name != name:
        raise ResolverError("Nome do clipe inválido na proveniência.")
    clip = manifest.parent / name
    if clip.is_symlink() or file_hash(clip) != data["clip"]["sha256"]:
        raise ResolverError("Hash do clipe diverge da proveniência; importação cancelada.")
    module = Path("/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting/Modules/DaVinciResolveScript.py")
    if not module.exists():
        raise ResolverError("API de scripting do Resolve não encontrada. O clipe pode ser importado manualmente.")
    spec = importlib.util.spec_from_file_location("DaVinciResolveScript", module)
    api = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)
    resolve = api.scriptapp("Resolve")
    project = resolve.GetProjectManager().GetCurrentProject() if resolve else None
    if not project:
        raise ResolverError("Abra o projeto no DaVinci Resolve e habilite scripting local.")
    if expected_project and project.GetName() != expected_project:
        raise ResolverError("O projeto aberto no Resolve não corresponde ao solicitado.")
    imported = project.GetMediaPool().ImportMedia([str(clip)])
    if not imported:
        raise ResolverError("Resolve não confirmou a importação do clipe.")
    return {"imported": True, "project": project.GetName(), "clip": str(clip), "items": len(imported)}
