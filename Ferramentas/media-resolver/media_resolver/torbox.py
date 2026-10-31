from pathlib import PurePosixPath
import re
import time
import uuid
from urllib.parse import urlencode, quote
from .net import HTTP
from .util import ResolverError, AcquisitionPending


def select_file(files, candidate, media):
    videos = [f for f in files if PurePosixPath(f.get("name", "").lower()).suffix in
              (".mkv", ".mp4", ".mov", ".m4v", ".avi", ".ts", ".m2ts", ".webm")
              and not re.search(r"\b(sample|trailer)\b", f.get("name", ""), re.I)]
    if candidate.filename:
        name = PurePosixPath(candidate.filename).name.casefold()
        exact = [f for f in videos if PurePosixPath(f["name"]).name.casefold() == name]
        if len(exact) == 1:
            chosen = exact[0]
            # A filename containing another episode is never accepted.
            matches = re.findall(r"S(\d{1,2})E(\d{1,3})", chosen["name"], re.I)
            matches += re.findall(r"(?<!\d)(\d{1,2})x(\d{1,3})(?!\d)", chosen["name"], re.I)
            if media.kind == "series" and matches and (str(media.season), str(media.episode)) not in [(str(int(s)), str(int(e))) for s, e in matches]:
                raise ResolverError("Arquivo retornado pertence a outro episódio.")
            return chosen
    if media.kind == "series":
        pattern = r"(?i)(?:S0*%d[ ._-]*E0*%d(?!\d)|(?<!\d)0*%dx0*%d(?!\d))" % (media.season, media.episode, media.season, media.episode)
        matches = [f for f in videos if re.search(pattern, f["name"])]
        if len(matches) == 1:
            return matches[0]
        if not matches and len(videos) == 1 and not re.search(r"(?i)S\d+E\d+|\d+x\d+", videos[0]["name"]):
            return videos[0]
    elif len(videos) == 1:
        return videos[0]
    # TorBox file.id and Stremio fileIdx belong to different namespaces.
    raise ResolverError("Seleção de arquivo ambígua; informe filename no catálogo. Não foi escolhido o maior arquivo do pacote.")


class TorBox:
    def __init__(self, key, http=None, base="https://api.torbox.app/v1/api", wait_seconds=900, poll_seconds=10):
        self.key = key
        self.http = http or HTTP()
        self.base = base.rstrip("/")
        self.wait_seconds = wait_seconds
        self.poll_seconds = max(1, poll_seconds)

    def api(self, route, params=None, body=None, headers=None):
        if not self.key:
            raise ResolverError("TorBox ainda não conectado. Use setup e informe a chave apenas na página local.")
        url = self.base + route
        if params:
            url += "?" + urlencode(params)
        hdr = {"Authorization": "Bearer " + self.key}
        hdr.update(headers or {})
        data = self.http.json(url, data=body, headers=hdr)
        if data.get("success") is not True:
            raise ResolverError("TorBox não concluiu a solicitação; verifique conta, cota e disponibilidade no painel.")
        return data.get("data")

    def check_connection(self):
        self.api("/user/me", {"settings": "false"})
        return True

    def cached_hashes(self, hashes):
        cached = set()
        for start in range(0, len(hashes), 80):
            data = self.api("/torrents/checkcached", {"hash": ",".join(hashes[start:start+80]), "format": "object"})
            if isinstance(data, dict):
                cached.update(k.lower() for k, value in data.items() if value)
            elif isinstance(data, list):
                cached.update(x["hash"].lower() for x in data if isinstance(x, dict) and x.get("hash"))
        return cached

    def _existing(self, info_hash):
        offset = 0
        while True:
            items = self.api("/torrents/mylist", {"limit": 1000, "offset": offset}) or []
            if not isinstance(items, list):
                raise ResolverError("Formato inesperado da lista TorBox.")
            for item in items:
                if item.get("hash", "").lower() == info_hash:
                    return item
            if len(items) < 1000:
                return None
            offset += len(items)

    def acquire_url(self, candidate, media):
        torrent = self._existing(candidate.locator)
        if torrent is None:
            boundary = "MediaResolver" + uuid.uuid4().hex
            magnet = "magnet:?xt=urn:btih:" + candidate.locator
            body = ("--%s\r\nContent-Disposition: form-data; name=\"magnet\"\r\n\r\n%s\r\n--%s--\r\n" % (boundary, magnet, boundary)).encode()
            created = self.api("/torrents/createtorrent", body=body,
                               headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
            tid = created.get("torrent_id") if isinstance(created, dict) else None
            if tid is None:
                torrent = self._existing(candidate.locator)
                tid = torrent.get("id") if torrent else None
            if tid is None:
                raise ResolverError("TorBox não retornou o identificador da aquisição.")
        else:
            tid = torrent["id"]
        deadline = time.monotonic() + self.wait_seconds
        while True:
            torrent = self.api("/torrents/mylist", {"id": tid, "bypass_cache": "true"})
            if isinstance(torrent, list):
                torrent = next((t for t in torrent if t.get("id") == tid), {})
            torrent = torrent or {}
            if torrent.get("hash") and torrent["hash"].lower() != candidate.locator:
                raise ResolverError("TorBox retornou um torrent diferente do solicitado; aquisição interrompida.")
            if torrent.get("download_finished") is True and torrent.get("download_present") is True:
                break
            if time.monotonic() >= deadline:
                raise AcquisitionPending("TorBox ainda está preparando o episódio. Tente novamente; a aquisição existente será reutilizada.")
            time.sleep(min(self.poll_seconds, max(0.01, deadline-time.monotonic())))
        chosen = select_file(torrent.get("files", []), candidate, media)
        url = self.api("/torrents/requestdl", {"token": self.key, "torrent_id": tid,
                      "file_id": chosen["id"], "redirect": "false"})
        if not isinstance(url, str):
            raise ResolverError("TorBox não retornou um link de arquivo válido.")
        return url, {"torbox_torrent_id": tid, "torbox_file_id": chosen["id"],
                     "selected_filename": chosen["name"], "size": chosen.get("size")}
