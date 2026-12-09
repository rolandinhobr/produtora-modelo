#!/usr/bin/env python3
"""Servidor local de vídeo: serve a mídia do NAS (e de Projetos/) direto, em qualidade original, sem copiar nada.

Escuta só em 127.0.0.1:17850. Dois caminhos:
  /v/<caminho>   página com o player (o vídeo original, em streaming, com busca/seek)
  /f/<caminho>   o arquivo cru, com Range (para o player e para abrir direto)
O <caminho> é absoluto (/Volumes/NAS ROLANDINHO/...) ou relativo à raiz da Produtora (Projetos/...).
Só entrega mídia (vídeo, áudio, imagem, PDF) de dentro das raízes permitidas.
"""
import mimetypes, os, re, sys, unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, quote, urlsplit
from html import escape

PORTA = 17850
PRODUTORA = os.path.expanduser("~/Arquivos/PRODUTORA ROLANDINHO")
NAS = "/Volumes/NAS ROLANDINHO/PRODUTORA ROLANDINHO"
# Bancada local: onde o trabalho/ mora enquanto o NAS está cheio.
BANCADA_LOCAL = os.path.expanduser("~/Movies/BANCADA LOCAL")
# ~/Arquivos/.bancada-local: renders e peças locais do JV com o NAS cheio
BANCADA_ARQ = os.path.expanduser("~/Arquivos/.bancada-local")
RAIZES = [os.path.realpath(PRODUTORA), NAS, os.path.realpath(NAS), os.path.realpath(BANCADA_LOCAL),
          os.path.realpath(BANCADA_ARQ)]
EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".mp3", ".wav", ".m4a", ".aac", ".flac",
       ".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf"}
mimetypes.add_type("video/mp4", ".m4v")
mimetypes.add_type("video/x-matroska", ".mkv")


def _variantes(p):
    yield p
    yield unicodedata.normalize("NFD", p)
    yield unicodedata.normalize("NFC", p)


def resolver(caminho):
    """Devolve o caminho real do arquivo se for mídia permitida; senão None."""
    # o link vem como /v/Volumes/... ou /v/Users/... (absoluto sem a barra inicial) ou relativo à Produtora
    candidatos = [caminho] if caminho.startswith("/") else ["/" + caminho, os.path.join(PRODUTORA, caminho)]
    for c in candidatos:
        for v in _variantes(os.path.normpath(c)):
            if os.path.isfile(v):
                real = os.path.realpath(v)
                if os.path.splitext(real)[1].lower() not in EXT:
                    return None
                for r in RAIZES:
                    if real == r or real.startswith(r.rstrip("/") + "/"):
                        return real
                return None
    return None


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "VideoNAS/1"

    def log_message(self, *a):
        pass

    def _host_ok(self):
        h = (self.headers.get("Host") or "").split(":")[0]
        return h in ("127.0.0.1", "localhost")

    def _erro(self, code, msg):
        b = msg.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._host_ok():
            return self._erro(403, "host")
        path = unquote(urlsplit(self.path).path)
        if path == "/":
            return self._erro(200, "Servidor de vídeo do NAS no ar.")
        m = re.match(r"^/([vf])/(.+)$", path)
        if not m:
            return self._erro(404, "rota")
        real = resolver(m.group(2))
        if not real:
            return self._erro(404, "arquivo não encontrado ou fora das pastas permitidas")
        if m.group(1) == "v":
            return self._pagina(m.group(2), real)
        return self._arquivo(real)

    def _pagina(self, rel, real):
        nome = os.path.basename(real)
        src = "/f/" + quote(rel if rel.startswith("/") else rel, safe="/")
        ext = os.path.splitext(real)[1].lower()
        if ext in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
            corpo = f'<img src="{src}" style="max-width:100%;max-height:92vh">'
        elif ext == ".pdf":
            corpo = f'<iframe src="{src}" style="width:100%;height:92vh;border:0"></iframe>'
        elif ext in (".mp3", ".wav", ".m4a", ".aac", ".flac"):
            corpo = f'<audio src="{src}" controls autoplay style="width:100%"></audio>'
        else:
            corpo = f'<video src="{src}" controls autoplay playsinline style="max-width:100%;max-height:92vh;background:#000"></video>'
        tam = os.path.getsize(real) / 1e6
        html = (f'<!doctype html><meta charset="utf-8"><title>{escape(nome)}</title>'
                '<style>body{margin:0;background:#111;color:#ddd;font:14px -apple-system,sans-serif;'
                'display:flex;flex-direction:column;align-items:center;gap:8px;padding:8px}</style>'
                f'{corpo}<div>{escape(nome)} · {tam:,.0f} MB · original, direto do NAS</div>').encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(html)

    def _arquivo(self, real):
        tam = os.path.getsize(real)
        tipo = mimetypes.guess_type(real)[0] or "application/octet-stream"
        ini, fim, code = 0, tam - 1, 200
        r = self.headers.get("Range")
        if r:
            mm = re.match(r"bytes=(\d*)-(\d*)$", r.strip())
            if mm and (mm.group(1) or mm.group(2)):
                if mm.group(1):
                    ini = int(mm.group(1))
                    fim = int(mm.group(2)) if mm.group(2) else tam - 1
                else:
                    ini = max(0, tam - int(mm.group(2)))
                fim = min(fim, tam - 1)
                if ini > fim or ini >= tam:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{tam}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                code = 206
        self.send_response(code)
        self.send_header("Content-Type", tipo)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(fim - ini + 1))
        if code == 206:
            self.send_header("Content-Range", f"bytes {ini}-{fim}/{tam}")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with open(real, "rb") as f:
                f.seek(ini)
                resta = fim - ini + 1
                while resta > 0:
                    b = f.read(min(1 << 20, resta))
                    if not b:
                        break
                    self.wfile.write(b)
                    resta -= len(b)
        except (BrokenPipeError, ConnectionResetError):
            pass


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORTA), H)
    srv.daemon_threads = True
    srv.serve_forever()
