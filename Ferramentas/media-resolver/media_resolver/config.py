import json
import os
from pathlib import Path
from .util import ResolverError, atomic_json, private_dir, lock

# na produtora, o atalho Ferramentas/media-resolver/media-resolver aponta os dois para .ferramentas/ dentro da pasta
DEFAULT_CONFIG = Path(os.environ.get("MEDIA_RESOLVER_CONFIG", Path.home() / "Library/Application Support/MediaResolver/config.json"))
DEFAULT_CACHE = Path(os.environ.get("MEDIA_RESOLVER_CACHE", Path.home() / "Library/Caches/MediaResolver"))


def defaults():
    return {"version": 1, "cache_root": str(DEFAULT_CACHE), "ttl_days": 14,
            "margin_before": 2, "margin_after": 2, "preset": "prores", "fps": None,
            "preferred_height": 1080, "min_free_gb": 5, "max_download_gb": 100,
            "download_timeout_seconds": 14400, "torbox_wait_seconds": 900,
            "torbox_poll_seconds": 10, "sources": [], "title_overrides": {},
            "metadata_url": "https://v3-cinemeta.strem.io"}


class Config:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("MEDIA_RESOLVER_CONFIG", DEFAULT_CONFIG)).expanduser()
        self.data = defaults()
        if self.path.exists():
            if self.path.is_symlink() or self.path.stat().st_mode & 0o077:
                raise ResolverError("Configuração deve ser arquivo privado (permissões 600).")
            with self.path.open() as f:
                self.data.update(json.load(f))
        self.cache_root = Path(self.data["cache_root"]).expanduser().resolve()
        if self.cache_root in (Path("/"), Path.home()) or len(self.cache_root.parts) < 4:
            raise ResolverError("Escolha um diretório de cache exclusivo e separado dos projetos.")
        if not 1 <= float(self.data["ttl_days"]) <= 365:
            raise ResolverError("TTL deve ficar entre 1 e 365 dias.")

    def initialize(self):
        private_dir(self.path.parent)
        with lock(self.path.parent / ".config.lock"):
            if not self.path.exists():
                atomic_json(self.path, self.data)
        return self

    def update(self, callback):
        private_dir(self.path.parent)
        with lock(self.path.parent / ".config.lock"):
            current = Config(self.path)
            callback(current.data)
            atomic_json(self.path, current.data)
            self.data = current.data

    def torbox_key(self):
        return os.environ.get("TORBOX_API_KEY") or self.data.get("torbox_api_key", "")

    def authorized_sources(self):
        return [s for s in self.data["sources"] if s.get("enabled", True)
                and s.get("authorized") is True and s.get("authorization")]
