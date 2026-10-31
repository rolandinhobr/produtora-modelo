import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from . import __version__
from .cache import Cache
from .clipping import probe, extract
from .config import Config
from .net import HTTP
from .sources import Sources, rank
from .torbox import TorBox
from .util import ResolverError, AcquisitionPending, atomic_json, digest, file_hash, seconds, slug, utc, lock, clean_label


class Resolver:
    def __init__(self, config_path=None, http=None, torbox=None):
        self.config = Config(config_path).initialize()
        self.http = http or HTTP()
        self.sources = Sources(self.config, self.http)
        self.cache = Cache(self.config.cache_root, self.config.data["ttl_days"])
        self.torbox = torbox or TorBox(self.config.torbox_key(), self.http,
            wait_seconds=self.config.data["torbox_wait_seconds"],
            poll_seconds=self.config.data["torbox_poll_seconds"])

    def resolve(self, title, season=None, episode=None, media_id=None):
        media = self.sources.media(title, season, episode, media_id)
        candidates = self.sources.candidates(media)
        torrents = [c for c in candidates if c.kind == "torrent"]
        if torrents and self.torbox.key:
            try:
                cached = self.torbox.cached_hashes([c.locator for c in torrents])
                for c in torrents:
                    c.cached = c.locator in cached
            except ResolverError:
                self.sources.warnings.append("Disponibilidade TorBox não pôde ser verificada.")
        return media, rank(candidates, self.config.data["preferred_height"])

    def _download(self, candidate, media, target):
        if candidate.kind == "local":
            path = Path(candidate.locator).expanduser().resolve()
            if not path.is_file():
                raise ResolverError("Arquivo local autorizado não encontrado.")
            size = path.stat().st_size
            if size > self.config.data["max_download_gb"]*10**9 or shutil.disk_usage(target.parent).free < size+self.config.data["min_free_gb"]*10**9:
                raise ResolverError("Arquivo local excede limite de tamanho/espaço do cache.")
            with path.open("rb") as src, target.open("xb") as out:
                shutil.copyfileobj(src, out, 4*1024*1024)
                out.flush()
                os.fsync(out.fileno())
            return {"method": "local_copy", "origin_reference_sha256": digest(str(path)), "downloaded_at": utc()}
        details = {"method": "https", "origin_reference_sha256": digest(candidate.locator)}
        url = candidate.locator
        headers = candidate.headers
        if candidate.kind == "http" and any(marker in candidate.label for marker in ("[TB download]", "[TB⬇", "⏳")):
            raise ResolverError("O addon informa download pendente; use um candidato já disponível ou um torrent resolvido pela API TorBox.")
        if candidate.kind == "torrent":
            url, torbox_details = self.torbox.acquire_url(candidate, media)
            details.update(torbox_details)
            details["method"] = "torbox_api"
            headers = {}
        self.http.download(url, target, headers=headers,
            max_bytes=self.config.data["max_download_gb"]*10**9,
            reserve=self.config.data["min_free_gb"]*10**9,
            deadline=self.config.data["download_timeout_seconds"])
        if details.get("size") and details["size"] != target.stat().st_size:
            raise ResolverError("Tamanho baixado não corresponde ao arquivo no TorBox.")
        if details.get("selected_filename"):
            details["selected_filename"] = clean_label(details["selected_filename"])
        details["downloaded_at"] = utc()
        return details

    def get_clip(self, title, season, episode, start, end, project_assets,
                 media_id=None, candidate_id=None, before=None, after=None,
                 preset=None, fps=None, audio_track=0):
        start, end = seconds(start), seconds(end)
        before = seconds(self.config.data["margin_before"] if before is None else before)
        after = seconds(self.config.data["margin_after"] if after is None else after)
        preset = preset or self.config.data["preset"]
        fps = fps or self.config.data["fps"]
        if start >= end:
            raise ResolverError("O final deve vir depois do início.")
        if preset not in ("prores", "dnxhr", "h264"):
            raise ResolverError("Preset inválido.")
        assets = Path(project_assets).expanduser().resolve()
        cache = self.cache.root
        if assets == cache or cache in assets.parents or assets in cache.parents:
            raise ResolverError("Assets e cache devem ficar em diretórios separados.")
        media = self.sources.media(title, season, episode, media_id)
        allowed = {s["id"] for s in self.config.authorized_sources()
                   if s.get("allowed_ids") is None or media.media_id in s["allowed_ids"] or media.video_id in s["allowed_ids"]}
        if not allowed:
            raise ResolverError("Nenhuma fonte autorizada para esta obra; conecte o Stremio ou importe um catálogo local.")
        with self.cache.episode_lock(media.video_id):
            entry = self.cache.find(media.video_id, allowed, candidate_id)
            if entry:
                with self.cache.lease(entry) as cached:
                    if cached:
                        return self._deliver(media, cached, assets, start, end, before, after, preset, fps, audio_track, True)
            _, candidates = self.resolve(title, season, episode, media.media_id)
            if candidate_id:
                candidates = [c for c in candidates if c.key == candidate_id]
            if not candidates:
                raise ResolverError("Nenhuma mídia utilizável nas fontes autorizadas. Consulte resolve para diagnóstico.")
            failures = []
            for candidate in candidates[:5]:
                try:
                    with self.cache.acquire(media, candidate,
                            lambda path: self._download(candidate, media, path), probe) as cached:
                        return self._deliver(media, cached, assets, start, end, before, after, preset, fps, audio_track, False)
                except AcquisitionPending:
                    raise
                except ResolverError as error:
                    failures.append(str(error))
                    # Input/render failures must not trigger another complete episode acquisition.
                    if self.cache.find(media.video_id, allowed, candidate.key):
                        raise
            raise ResolverError("Não foi possível adquirir os candidatos selecionados. " + "; ".join(dict.fromkeys(failures)))

    def _deliver(self, media, cached, assets, start, end, before, after, preset, fps, audio_track, cache_hit):
        assets.mkdir(parents=True, exist_ok=True)
        identity = digest(json.dumps([cached["sha256"], start, end, before, after, preset, fps, audio_track, __version__]))
        episode = "movie" if media.season is None else "S%02dE%02d" % (media.season, media.episode)
        name = "%s_%s_%s-%s_%s" % (slug(media.title), episode, slug(start), slug(end), identity[:16])
        # Directory rename publishes clip + provenance atomically. Existing clips are never overwritten.
        final = assets / name
        with lock(self.cache.locks / ("clip-" + digest(str(final)) + ".lock")):
            if final.exists():
                manifest = final / "provenance.json"
                if not final.is_symlink() and manifest.is_file() and not manifest.is_symlink():
                    data = json.loads(manifest.read_text())
                    clip = final / ("clip.mp4" if preset == "h264" else "clip.mov")
                    if data.get("request_id") == identity and clip.is_file() and not clip.is_symlink() and file_hash(clip) == data.get("clip", {}).get("sha256"):
                        return {"clip": str(clip), "provenance": str(manifest), "cache_hit": True, "clip_reused": True}
                raise ResolverError("Já existe uma entrega alterada nesse destino; preservada sem substituição. Escolha outra pasta de assets.")
            staging = Path(tempfile.mkdtemp(prefix=".media-resolver-", dir=assets))
            try:
                clip = staging / ("clip.mp4" if preset == "h264" else "clip.mov")
                cut = extract(cached["path"], clip, cached["probe"], start, end,
                              before, after, preset, fps, audio_track)
                provenance = {"schema_version": 1, "resolver_version": __version__,
                    "request_id": identity, "created_at": utc(), "media": media.public(),
                    "episode": {"sha256": cached["sha256"], "bytes": cached["size"], "probe": cached["probe"]},
                    **cached["provenance"], "clip": {"file": clip.name, "sha256": file_hash(clip),
                    "bytes": clip.stat().st_size, **cut},
                    "retention": {"episode_ttl_days": self.config.data["ttl_days"],
                                  "clip_policy": "project_owned_never_auto_deleted"},
                    "cache_hit": cache_hit}
                atomic_json(staging / "provenance.json", provenance)
                os.rename(staging, final)
                return {"clip": str(final / clip.name), "provenance": str(final / "provenance.json"),
                        "cache_hit": cache_hit, "clip_reused": False}
            finally:
                # Only the temporary directory created by this call can be removed here.
                if staging.exists():
                    shutil.rmtree(staging)
