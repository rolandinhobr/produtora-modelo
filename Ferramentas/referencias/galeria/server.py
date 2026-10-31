#!/usr/bin/env python3
"""Galeria de referências: página local para ver, organizar em pastas, apagar e escolher referências para o chat.

Duas fontes: o acervo das aprendidas (../acervo.py) e as estantes dos projetos, com as referências juntadas e ainda
não analisadas (../estante.py). Serve `index.html`, os arquivos de cada referência e uma API mínima sobre as duas.
"Usar no chat" grava a seleção e deixa um aviso para o vigia (../vigia.py), que acorda a sessão.

Uso:  python3 server.py [--port 8768]
URL:  http://localhost:8768/[?estante=<id>][&sessao=<id>]
Só usa a biblioteca padrão do Python 3. Escuta só em 127.0.0.1.
"""
import argparse
import json
import mimetypes
import os
import re
import sys
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import acervo  # noqa: E402
import estante as est  # noqa: E402

ARQUIVO_OK = re.compile(r"^(capa\.jpg|previa\.mp4|receita\.md|quadros/[A-Za-z0-9_.-]+\.(jpg|png))$")


class Galeria(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def responde(self, dados, status=HTTPStatus.OK):
        corpo = json.dumps(dados, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def erro(self, msg, status=HTTPStatus.BAD_REQUEST):
        self.responde({"erro": msg}, status)

    def arquivo(self, p, tipo=None):
        tamanho = os.path.getsize(p)
        tipo = tipo or mimetypes.guess_type(p)[0] or "application/octet-stream"
        inicio, fim = 0, tamanho - 1
        faixa = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if faixa and (faixa.group(1) or faixa.group(2)):
            if faixa.group(1):
                inicio = int(faixa.group(1))
                fim = int(faixa.group(2)) if faixa.group(2) else fim
            else:
                inicio = max(0, tamanho - int(faixa.group(2)))
            fim = min(fim, tamanho - 1)
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self.send_header("Content-Range", f"bytes {inicio}-{fim}/{tamanho}")
        else:
            self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(fim - inicio + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        with open(p, "rb") as f:
            f.seek(inicio)
            resta = fim - inicio + 1
            while resta > 0:
                bloco = f.read(min(resta, 1 << 16))
                if not bloco:
                    break
                try:
                    self.wfile.write(bloco)
                except (BrokenPipeError, ConnectionResetError):
                    return
                resta -= len(bloco)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            return self.arquivo(os.path.join(AQUI, "index.html"), "text/html; charset=utf-8")
        if u.path == "/api/acervo":
            return self.responde({"referencias": acervo.lista(), "pastas": acervo.pastas(),
                                  "lixeira": acervo.lista(lixeira=True), "raiz": acervo.RAIZ})
        if u.path == "/api/estantes":
            return self.responde({"estantes": [{"id": i, "rotulo": r, "n": sum(1 for x in est.indice(c)["itens"].values()
                                                                              if not x.get("lixeira"))}
                                               for i, r, c in est.estantes()]})
        if u.path == "/api/estante":
            try:
                caminho = est.abre(q.get("id", [""])[0])
            except ValueError as e:
                return self.erro(str(e), HTTPStatus.NOT_FOUND)
            return self.responde({**est.lista(caminho), "caminho": caminho})
        if u.path == "/estante/arquivo":
            try:
                caminho = est.abre(q.get("id", [""])[0])
                item = est.indice(caminho)["itens"][q.get("item", [""])[0]]
            except (ValueError, KeyError):
                return self.erro("não encontrado", HTTPStatus.NOT_FOUND)
            if q.get("qual") == ["miniatura"]:
                p = os.path.join(caminho, ".miniaturas", item.get("miniatura") or "")
            elif item.get("na_lixeira"):
                p = os.path.join(caminho, ".lixeira", item["na_lixeira"])
            else:
                p = est._seguro(caminho, item.get("caminho") or "")
            if not os.path.isfile(p):
                return self.erro("não encontrado", HTTPStatus.NOT_FOUND)
            tipo = "text/plain; charset=utf-8" if p.lower().endswith((".txt", ".md")) else None
            return self.arquivo(p, tipo)
        m = re.match(r"^/ref/([a-z0-9-]+)/(.+)$", u.path)
        if m:
            ref_id, nome = m.group(1), urllib.parse.unquote(m.group(2))
            if not ARQUIVO_OK.match(nome):
                return self.erro("arquivo não permitido", HTTPStatus.FORBIDDEN)
            try:
                base = acervo.caminho(ref_id, lixeira=q.get("lixeira") == ["1"])
            except ValueError as e:
                return self.erro(str(e))
            p = os.path.join(base, nome)
            if not os.path.isfile(p):
                return self.erro("não encontrado", HTTPStatus.NOT_FOUND)
            tipo = "text/markdown; charset=utf-8" if nome.endswith(".md") else None
            return self.arquivo(p, tipo)
        self.erro("não encontrado", HTTPStatus.NOT_FOUND)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            d = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self.erro("JSON inválido")
        acoes = {
            "/api/mover": lambda: [acervo.move(i, d.get("pasta", "")) for i in d["ids"]],
            "/api/apagar": lambda: [acervo.apaga(i) for i in d["ids"]],
            "/api/restaurar": lambda: [acervo.restaura(i) for i in d["ids"]],
            "/api/apagar-de-vez": lambda: [acervo.apaga_de_vez(i) for i in d["ids"]],
            "/api/pasta/criar": lambda: acervo.cria_pasta(d["nome"]),
            "/api/pasta/renomear": lambda: acervo.renomeia_pasta(d["de"], d["para"]),
            "/api/pasta/apagar": lambda: acervo.apaga_pasta(d["nome"]),
            "/api/editar": lambda: acervo.atualiza(d["id"], **{k: d[k] for k in ("titulo", "tags") if k in d}),
            "/api/usar": lambda: acervo.seleciona(d["ids"], d.get("pedido", ""), d.get("estante"), d.get("sessao")),
        }
        if u.path.startswith("/api/estante/"):
            try:
                caminho = est.abre(d.get("estante", ""))
            except ValueError as e:
                return self.erro(str(e))
            acoes = {
                "/api/estante/mover": lambda: est.move(caminho, d["ids"], d.get("pasta", "")),
                "/api/estante/apagar": lambda: est.apaga(caminho, d["ids"]),
                "/api/estante/restaurar": lambda: est.restaura(caminho, d["ids"]),
                "/api/estante/apagar-de-vez": lambda: est.apaga_de_vez(caminho, d["ids"]),
                "/api/estante/pasta/criar": lambda: est.cria_pasta(caminho, d["nome"]),
                "/api/estante/pasta/renomear": lambda: est.renomeia_pasta(caminho, d["de"], d["para"]),
                "/api/estante/pasta/apagar": lambda: est.apaga_pasta(caminho, d["nome"]),
                "/api/estante/editar": lambda: est.edita(caminho, d["id"], **{k: d[k] for k in ("titulo", "nota", "tags") if k in d}),
                "/api/estante/varrer": lambda: est.varre(caminho),
            }
        if u.path not in acoes:
            return self.erro("não encontrado", HTTPStatus.NOT_FOUND)
        try:
            r = acoes[u.path]()
        except KeyError as e:
            return self.erro(f"falta {e}")
        except (ValueError, FileNotFoundError, FileExistsError, OSError) as e:
            return self.erro(str(e))
        self.responde({"ok": True, "resultado": r if isinstance(r, (str, list)) else None})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8768)
    a = ap.parse_args()
    os.makedirs(acervo.ACERVO, exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Galeria)
    print(f"Galeria de referências em http://localhost:{a.port}/  (acervo: {acervo.ACERVO})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
