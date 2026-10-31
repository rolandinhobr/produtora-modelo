import json
import os
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from .util import ResolverError


def checked_url(url, allow_loopback=False):
    p = urllib.parse.urlsplit(url)
    local = p.hostname in ("127.0.0.1", "localhost", "::1")
    if p.username or p.password or not p.hostname or (p.scheme != "https" and
            not (allow_loopback and local and p.scheme == "http")):
        raise ResolverError("Fonte deve usar HTTPS (HTTP apenas em testes locais explícitos).")
    return url


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, allow_loopback=False):
        self.allow_loopback = allow_loopback

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        checked_url(newurl, self.allow_loopback)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            # Never forward provider secrets across origins.
            for key in list(new.headers):
                if key.lower() not in ("user-agent", "accept", "accept-encoding", "range"):
                    new.remove_header(key)
        return new


class HTTP:
    def __init__(self, allow_loopback=False):
        self.allow_loopback = allow_loopback
        self.opener = urllib.request.build_opener(SafeRedirect(allow_loopback))

    def open(self, url, data=None, headers=None, timeout=40):
        checked_url(url, self.allow_loopback)
        request_headers = {"User-Agent": "Mozilla/5.0 MediaResolver/0.1", "Accept-Encoding": "identity"}
        request_headers.update(headers or {})
        try:
            return self.opener.open(urllib.request.Request(url, data=data, headers=request_headers), timeout=timeout)
        except urllib.error.HTTPError as e:
            raise ResolverError("Serviço remoto respondeu HTTP %d; verifique conexão/autorização." % e.code) from None
        except (OSError, ValueError):
            raise ResolverError("Não foi possível conectar ao serviço remoto.") from None

    def json(self, url, data=None, headers=None):
        if isinstance(data, dict):
            data = json.dumps(data).encode()
            headers = dict(headers or {}, **{"Content-Type": "application/json"})
        with self.open(url, data, headers) as r:
            raw = r.read(8 * 1024 * 1024 + 1)
        try:
            if len(raw) > 8 * 1024 * 1024:
                raise ValueError()
            return json.loads(raw)
        except (ValueError, UnicodeError):
            raise ResolverError("Resposta JSON inválida ou excessiva do serviço remoto.") from None

    def download(self, url, target, headers=None, max_bytes=100*10**9, reserve=5*10**9, deadline=14400):
        started = time.monotonic()
        count = 0
        with self.open(url, headers=headers, timeout=45) as r:
            ctype = r.headers.get("Content-Type", "").lower()
            if any(x in ctype for x in ("text/", "json", "mpegurl", "dash+xml")):
                raise ResolverError("A fonte retornou página/playlist; é necessário um arquivo de mídia completo.")
            try:
                length = int(r.headers.get("Content-Length", 0))
            except ValueError:
                length = 0
            if length > max_bytes or shutil.disk_usage(target.parent).free < length + reserve:
                raise ResolverError("Download excede limite de tamanho ou espaço disponível.")
            with target.open("xb") as f:
                while True:
                    block = r.read(4 * 1024 * 1024)
                    if not block:
                        break
                    count += len(block)
                    if count > max_bytes or time.monotonic() - started > deadline:
                        raise ResolverError("Download interrompido por limite de tamanho/tempo.")
                    if shutil.disk_usage(target.parent).free < reserve + len(block):
                        raise ResolverError("Espaço livre abaixo da reserva configurada.")
                    f.write(block)
                f.flush()
                os.fsync(f.fileno())
            if not count or (length and count != length):
                raise ResolverError("Download incompleto; arquivo não foi adicionado ao cache.")
        return count
