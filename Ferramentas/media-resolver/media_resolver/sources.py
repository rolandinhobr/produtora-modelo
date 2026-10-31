from dataclasses import dataclass, field
import json
import re
import unicodedata
from urllib.parse import quote, urlsplit, urlunsplit, urlencode, unquote
from .net import HTTP, checked_url
from .util import ResolverError, digest, clean_label


def normalized(text):
    text = unicodedata.normalize("NFKD", text).casefold()
    return re.sub(r"[^a-z0-9]+", "", text)


@dataclass
class Media:
    title: str
    media_id: str
    season: object = None
    episode: object = None

    @property
    def kind(self):
        return "movie" if self.season is None else "series"

    @property
    def video_id(self):
        return self.media_id if self.kind == "movie" else "%s:%d:%d" % (self.media_id, self.season, self.episode)

    def public(self):
        return {"title": self.title, "id": self.media_id, "video_id": self.video_id,
                "type": self.kind, "season": self.season, "episode": self.episode}


@dataclass
class Candidate:
    source_id: str
    authorization: str
    origin: str
    label: str
    kind: str
    locator: str = field(repr=False)
    filename: str = ""
    file_idx: object = None
    headers: dict = field(default_factory=dict, repr=False)
    cached: bool = False
    score: int = 0
    reasons: list = field(default_factory=list)

    @property
    def key(self):
        # Direct expiring URLs use the stable provider filename where available.
        identity = self.locator
        if self.kind == "http" and self.filename:
            identity = self.source_id + ":" + self.filename
        return digest(json.dumps([self.kind, identity, self.file_idx], sort_keys=True))

    def public(self):
        return {"candidate_id": self.key, "source_id": self.source_id,
                "authorization": clean_label(self.authorization), "origin": self.origin,
                "label": clean_label(self.label), "filename": clean_label(self.filename),
                "kind": self.kind, "torbox_cached": self.cached,
                "score": self.score, "ranking_reasons": self.reasons,
                "info_hash": self.locator if self.kind == "torrent" else None,
                "stremio_file_index": self.file_idx}


def rank(candidates, preferred=1080):
    ranked = []
    for c in candidates:
        text = (c.label + " " + c.filename).upper()
        c.score, c.reasons = 0, []
        if re.search(r"\b(CAM|HDCAM|HDTS|TELESYNC|TELECINE|SCR)\b", text):
            continue
        rules = [(r"\b1080[PI]?\b", 55 if preferred == 1080 else 35, "1080p"),
                 (r"\b(2160P?|4K)\b", 55 if preferred == 2160 else 30, "2160p"),
                 (r"\b720P?\b", 10, "720p"), (r"WEB[ ._-]?DL", 30, "WEB-DL"),
                 (r"BLU[ ._-]?RAY|BDREMUX", 30, "BluRay"), (r"REMUX", 10, "remux"),
                 (r"PRORES|DNXHR", 45, "codec de edição"),
                 (r"H[ .]?264|X264|AVC", 15, "H.264"),
                 (r"H[ .]?265|X265|HEVC", 5, "HEVC"),
                 (r"AV1", -5, "AV1: decodificação mais pesada"),
                 (r"\b(HDR|DV|DOVI|DOLBY.VISION)\b", -25, "HDR: exige gestão de cor"),
                 (r"HARDCODED|HC[ ._-]?SUB", -40, "legendas incorporadas")]
        for pattern, points, reason in rules:
            if re.search(pattern, text):
                c.score += points
                c.reasons.append(reason)
        if c.cached:
            c.score += 20
            c.reasons.append("disponível no TorBox")
        if c.kind == "local":
            c.score += 100
            c.reasons.append("arquivo local autorizado")
        ranked.append(c)
    return sorted(ranked, key=lambda c: (-c.score, c.key))


class Sources:
    def __init__(self, config, http=None):
        self.config = config
        self.http = http or HTTP()
        self.warnings = []

    def search(self, title, kind):
        base = self.config.data["metadata_url"].rstrip("/")
        data = self.http.json(base + "/catalog/%s/top/search=%s.json" % (kind, quote(title, safe="")))
        return [{"id": m["id"], "title": m.get("name", ""), "year": m.get("releaseInfo", "")}
                for m in data.get("metas", []) if m.get("id") and m.get("type", kind) == kind]

    def media(self, title, season, episode, media_id=None):
        if not isinstance(title, str) or not title.strip():
            raise ResolverError("Informe o título.")
        if (season is None) != (episode is None):
            raise ResolverError("Temporada e episódio devem ser informados juntos.")
        if season is not None and (type(season) is not int or type(episode) is not int or season < 0 or episode < 1):
            raise ResolverError("Temporada/episódio inválidos.")
        kind = "movie" if season is None else "series"
        media_id = media_id or self.config.data["title_overrides"].get(title.casefold())
        if not media_id:
            matches = self.search(title, kind)
            exact = [m for m in matches if normalized(m["title"]) == normalized(title)]
            ids = set(m["id"] for m in exact)
            if len(ids) != 1:
                raise ResolverError("Título ambíguo/não encontrado. Use search e informe --imdb-id para escolher a obra.")
            media_id = exact[0]["id"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", media_id):
            raise ResolverError("ID de obra inválido; informe apenas o ID base.")
        return Media(title.strip(), media_id, season, episode)

    def candidates(self, media):
        result = []
        for source in self.config.authorized_sources():
            sid = source["id"]
            scope = source.get("allowed_ids")
            if scope is not None and media.media_id not in scope and media.video_id not in scope:
                continue
            try:
                if source["type"] == "catalog":
                    streams = source.get("items", {}).get(media.video_id, [])
                    origin = "catálogo local autorizado"
                elif source["type"] == "stremio":
                    url = source["manifest_url"]
                    checked_url(url, self.http.allow_loopback)
                    manifest = source.get("manifest") or self.http.json(url)
                    resources = manifest.get("resources", [])
                    stream_resource = next((r for r in resources if (r if isinstance(r, str) else r.get("name")) == "stream"), None)
                    if stream_resource is None:
                        continue
                    hints = stream_resource if isinstance(stream_resource, dict) else manifest
                    if media.kind not in hints.get("types", manifest.get("types", [])):
                        continue
                    prefixes = hints.get("idPrefixes", manifest.get("idPrefixes"))
                    if prefixes and not any(media.video_id.startswith(p) for p in prefixes):
                        continue
                    parsed = urlsplit(url)
                    base = parsed.path.rstrip("/").removesuffix("/manifest.json")
                    path = base + "/stream/%s/%s.json" % (media.kind, quote(media.video_id, safe=":"))
                    endpoint = urlunsplit((parsed.scheme, parsed.netloc, path, parsed.query, ""))
                    streams = self.http.json(endpoint).get("streams", [])
                    origin = "https://" + urlsplit(url).netloc
                else:
                    continue
                for stream in streams:
                    hints = stream.get("behaviorHints") or {}
                    locator, kind = "", ""
                    if stream.get("infoHash"):
                        locator, kind = stream["infoHash"].lower(), "torrent"
                        if not re.fullmatch(r"[0-9a-f]{40}", locator):
                            continue
                    elif stream.get("url"):
                        locator, kind = stream["url"], "http"
                        try:
                            checked_url(locator, self.http.allow_loopback)
                        except ResolverError:
                            continue
                        # MediaFusion exposes the torrent identity in its TorBox
                        # playback route. Resolve through TorBox directly so a
                        # "download pending" placeholder is never treated as the episode.
                        manifest_id = source.get("manifest", {}).get("id", "")
                        torrent_route = re.search(r"/playback/torbox/([0-9a-fA-F]{40})/?$", urlsplit(locator).path)
                        if manifest_id.startswith("stremio.addons.mediafusion") and torrent_route:
                            locator, kind = torrent_route.group(1).lower(), "torrent"
                    elif stream.get("path") and source["type"] == "catalog":
                        locator, kind = stream["path"], "local"
                    else:
                        continue
                    idx = stream.get("fileIdx")
                    if idx is not None and (type(idx) is not int or idx < 0):
                        continue
                    result.append(Candidate(sid, source["authorization"], origin,
                        str(stream.get("name", "")) + " " + str(stream.get("description", stream.get("title", ""))),
                        kind, locator, hints.get("filename", stream.get("filename", "")), idx,
                        hints.get("proxyHeaders", {}).get("request", {})))
            except (ResolverError, KeyError, TypeError, ValueError):
                self.warnings.append("Fonte %s indisponível ou com resposta inválida." % clean_label(sid))
        # Deduplicate equivalent releases exposed by different addons.
        return list({c.key: c for c in result}.values())
