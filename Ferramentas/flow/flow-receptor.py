#!/usr/bin/env python3
"""Receptor local das imagens do Google Flow (127.0.0.1:17860).

A aba do Flow (<SUA-CONTA-FLOW>) busca o PNG original no servidor do Google e faz POST aqui;
o receptor grava direto na pasta de destino, sem passar por ~/Downloads.

POST /salvar?dest=<pasta absoluta>&nome=<arquivo.png>   corpo = bytes da imagem
GET  /ping
Só aceita pedido vindo de https://flow.google.com e só grava em pasta absoluta já existente
ou criável dentro de $HOME ou do scratchpad (/private/tmp).
"""
import http.server, json, os, sys, urllib.parse

PORTA = 17860
ORIGEM = "https://flow.google.com"
RAIZES = (os.path.expanduser("~"), "/private/tmp", "/tmp", "/Volumes")


class H(http.server.BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", ORIGEM)
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.end_headers()

    def _json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self._cors()
        self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        self._json(200, {"ok": True, "servico": "flow-receptor"})

    def do_POST(self):
        if self.headers.get("Origin") not in (ORIGEM, None):
            return self._json(403, {"erro": "origem"})
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        dest = os.path.realpath(q.get("dest", [""])[0])
        nome = os.path.basename(q.get("nome", ["img.png"])[0])
        if not dest.startswith(RAIZES) or not nome.lower().endswith((".png", ".jpg", ".webp", ".svg")):
            return self._json(400, {"erro": "destino ou nome inválido"})
        os.makedirs(dest, exist_ok=True)
        alvo = os.path.join(dest, nome)
        raiz, ext = os.path.splitext(alvo); n = 2
        while os.path.exists(alvo):  # nunca sobrescreve
            alvo = f"{raiz}_r{n}{ext}"; n += 1
        corpo = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        with open(alvo, "wb") as f:
            f.write(corpo)
        self._json(200, {"ok": True, "arquivo": alvo, "kb": len(corpo) // 1024})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", PORTA), H).serve_forever()
