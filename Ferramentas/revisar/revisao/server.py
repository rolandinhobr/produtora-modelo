#!/usr/bin/env python3
"""Servidor local da ferramenta de revisão/aprovação de vídeos (estilo Frame.io).

Serve `app.html`, o vídeo (com suporte a Range, para o player buscar) e uma API mínima
que grava o feedback do Lucas no blackboard:

    ~/EDIT_WORK/<SLUG>/revisao/revisao_<ID>.json   estado completo (fonte de verdade)
    ~/EDIT_WORK/<SLUG>/revisao/revisao_<ID>.md     resumo legível para o orquestrador
    ~/EDIT_WORK/<SLUG>/revisao/stills/<ID>/<c>.jpg frame de cada comentário, com o desenho
    ~/EDIT_WORK/_revisao/ultima.json               ponteiro para a última sessão

Sem `slug`, grava em ~/EDIT_WORK/_revisao/<ID>/. Com `destino` (caminho absoluto), grava ali mesmo: na produtora,
a pasta `revisao/<versão>/` da entrega, para a revisão morar no projeto. Os avisos ao vigia e o `ultima.json`
continuam em ~/EDIT_WORK/_revisao/.

Uso:  python3 server.py [--port 8765] [--saida ~/EDIT_WORK]
URL:  http://localhost:8765/?video=<caminho absoluto>&slug=<SLUG>[&destino=<pasta absoluta>]
Só usa a biblioteca padrão do Python 3. `ffprobe` é opcional (sem ele assume 30 fps).
"""
import argparse
import base64
import datetime as dt
import glob
import json
import os
import re
import subprocess
import sys
import threading
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
EDIT_WORK = os.environ.get("REVISAO_SAIDA") or os.path.join(HOME, "EDIT_WORK")  # --saida sobrescreve
PROJETOS = os.path.abspath(os.path.join(HERE, "..", "..", ".."))  # a produtora (Ferramentas/revisar/revisao/ → raiz)
RAIZES_PERMITIDAS = [PROJETOS, EDIT_WORK, HOME, "/Volumes"]
FFPROBE = next((p for p in ("/usr/local/bin/ffprobe", "/opt/homebrew/bin/ffprobe", "/usr/bin/ffprobe") if os.path.exists(p)),
               "ffprobe")
LOCK = threading.Lock()
CACHE_INFO = {}


def agora():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def caminho_permitido(p):
    p = os.path.realpath(p)
    return any(p == r or p.startswith(r + os.sep) for r in map(os.path.realpath, RAIZES_PERMITIDAS))


def id_do_video(video):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.splitext(os.path.basename(video))[0])


def pasta_saida(video, slug, destino=""):
    if destino:
        destino = os.path.abspath(os.path.expanduser(destino))
        if caminho_permitido(destino):
            return destino
    if slug:
        slug = re.sub(r"[^A-Za-z0-9_-]+", "_", slug)
        return os.path.join(EDIT_WORK, slug, "revisao")
    return os.path.join(EDIT_WORK, "_revisao", id_do_video(video))


def pasta_eventos():
    return os.path.join(EDIT_WORK, "_revisao", "eventos")


def evento(tipo, **dados):
    """Deixa um aviso para o vigia (../vigia.py), que acorda a sessão do Claude: revisão enviada ou editor pedido."""
    pasta = pasta_eventos()
    os.makedirs(pasta, exist_ok=True)
    nome = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f") + f"-{tipo}.json"
    with open(os.path.join(pasta, nome), "w", encoding="utf-8") as f:
        json.dump({"tipo": tipo, "hora": agora(), **dados}, f, ensure_ascii=False, indent=1)


def arquivo_editor(video, slug, destino=""):
    """Estado do editor deste vídeo: nenhum → pedido (pela página) → preparando / pronto / erro (pelo Claude)."""
    return os.path.join(pasta_saida(video, slug, destino), f"editor_{id_do_video(video)}.json")


def info_video(video):
    if video in CACHE_INFO:
        return CACHE_INFO[video]
    info = {"fps": 30.0, "duracao": None, "largura": 1080, "altura": 1920}
    try:
        out = subprocess.run(
            [FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=r_frame_rate,width,height:format=duration", "-of", "json", video],
            capture_output=True, text=True, timeout=20).stdout
        j = json.loads(out)
        st = j["streams"][0]
        num, den = st["r_frame_rate"].split("/")
        info["fps"] = float(num) / float(den or 1)
        info["largura"], info["altura"] = int(st["width"]), int(st["height"])
        info["duracao"] = float(j["format"]["duration"])
    except Exception as e:  # noqa: BLE001
        info["erro_ffprobe"] = str(e)
    CACHE_INFO[video] = info
    return info


def tc(t, fps):
    """mm:ss.ff (frames)."""
    if t is None:
        return "--:--"
    m = int(t // 60)
    s = int(t % 60)
    f = int(round((t - int(t)) * fps))
    if f >= round(fps):
        f = int(round(fps)) - 1
    return f"{m:02d}:{s:02d}.{f:02d}"


def descreve_desenho(d, W, H):
    cor = d.get("cor", "")
    tipo = d.get("tipo")
    px = lambda x: int(round(x * W))  # noqa: E731
    py = lambda y: int(round(y * H))  # noqa: E731
    if tipo == "circulo":
        return f"círculo {cor} centro ({px(d['cx'])},{py(d['cy'])}) raio {px(d['rx'])}×{py(d['ry'])} px"
    if tipo == "retangulo":
        return f"retângulo {cor} de ({px(d['x'])},{py(d['y'])}) tamanho {px(d['w'])}×{py(d['h'])} px"
    if tipo == "seta":
        return f"seta {cor} de ({px(d['x1'])},{py(d['y1'])}) para ({px(d['x2'])},{py(d['y2'])})"
    if tipo == "caneta":
        pts = d.get("pts", [])
        if not pts:
            return f"traço {cor}"
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return (f"traço livre {cor} na região ({px(min(xs))},{py(min(ys))})–({px(max(xs))},{py(max(ys))})")
    return tipo or "desenho"


DECISOES = {"aprovado": "APROVADO", "ajustes": "APROVADO COM AJUSTES", "nova_versao": "REPROVADO · nova versão",
            None: "sem decisão", "": "sem decisão"}


def escreve_markdown(estado, pasta):
    fps = estado.get("fps") or 30
    W, H = estado.get("largura") or 1080, estado.get("altura") or 1920
    cs = sorted(estado.get("comentarios", []), key=lambda c: c.get("t") or 0)
    n_res = sum(1 for c in cs if c.get("resolvido"))
    linhas = [f"# Revisão · {estado.get('id')} · {estado.get('atualizado', agora())}", "",
              f"- Vídeo: `{estado.get('video')}`",
              f"- Decisão: **{DECISOES.get(estado.get('decisao'), estado.get('decisao'))}**",
              f"- Enviado ao {estado.get('agente') or 'Claude'}: {estado.get('enviado') or 'ainda não'}",
              f"- Comentários: {len(cs)} ({n_res} resolvidos)", ""]
    if (estado.get("notas") or "").strip():
        linhas += ["## Notas gerais", "", estado["notas"].strip(), ""]
    linhas += ["## Comentários por timecode", ""]
    if not cs:
        linhas.append("_(nenhum)_")
    for c in cs:
        t, tf = c.get("t"), c.get("t_fim")
        faixa = f"{tc(t, fps)}" + (f" → {tc(tf, fps)}" if tf is not None else "")
        box = "[x]" if c.get("resolvido") else "[ ]"
        seg = f"{t:.2f}s" + (f"–{tf:.2f}s" if tf is not None else "")
        linhas.append(f"- {box} **{faixa}** ({seg}) — {(c.get('texto') or '').strip() or '(sem texto)'}")
        for d in c.get("desenhos", []):
            linhas.append(f"    - desenho: {descreve_desenho(d, W, H)}")
        if c.get("still"):
            linhas.append(f"    - still: `{os.path.join(pasta, c['still'])}`")
    linhas.append("")
    with open(os.path.join(pasta, f"revisao_{estado['id']}.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(linhas))


def lista_videos():
    padroes = [os.path.join(PROJETOS, "*", "*", "EDIT_CLAUDE", "*.mp4"),
               os.path.join(PROJETOS, "*", "EDIT_CLAUDE", "*.mp4"),
               os.path.join(EDIT_WORK, "*", "renders", "*.mp4"),
               os.path.join(EDIT_WORK, "*", "*.mp4")]
    vistos = set()
    out = []
    for pat in padroes:
        for p in glob.glob(pat):
            if p in vistos:
                continue
            vistos.add(p)
            slug = ""
            if p.startswith(EDIT_WORK + os.sep):
                slug = p[len(EDIT_WORK) + 1:].split(os.sep)[0]
                if slug.startswith("_"):
                    slug = ""
            rev = None
            arq = os.path.join(pasta_saida(p, slug), f"revisao_{id_do_video(p)}.json")
            if os.path.exists(arq):
                try:
                    with open(arq, encoding="utf-8") as f:
                        j = json.load(f)
                    rev = {"comentarios": len(j.get("comentarios", [])), "decisao": j.get("decisao"),
                           "enviado": j.get("enviado"), "atualizado": j.get("atualizado")}
                except Exception:  # noqa: BLE001
                    rev = None
            out.append({"caminho": p, "nome": os.path.basename(p), "slug": slug, "revisao": rev,
                        "mtime": os.path.getmtime(p), "tamanho": os.path.getsize(p)})
    out.sort(key=lambda v: -v["mtime"])
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = "RevisaoLA/1.0"

    def log_message(self, fmt, *args):  # silencia GETs de mídia
        if self.path.startswith("/media"):
            return
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ---------- utilitários ----------
    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _erro(self, msg, status=400):
        self._json({"erro": msg}, status)

    def _corpo_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n).decode("utf-8") or "{}")

    def _query(self):
        u = urllib.parse.urlparse(self.path)
        return u.path, {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}

    # ---------- GET ----------
    def do_GET(self):
        path, q = self._query()
        if path in ("/", "/index.html"):
            return self._arquivo(os.path.join(HERE, "app.html"), "text/html; charset=utf-8")
        if path == "/media":
            return self._media(q.get("p", ""))
        if path == "/api/sessao":
            return self._sessao(q.get("video", ""), q.get("slug", ""), q.get("destino", ""))
        if path == "/api/videos":
            return self._json({"videos": lista_videos()})
        if path == "/api/editor":
            return self._editor_estado(q.get("video", ""), q.get("slug", ""), q.get("destino", ""))
        if path == "/api/ping":
            return self._json({"ok": True, "hora": agora()})
        self._erro("não encontrado", 404)

    def _arquivo(self, p, ctype):
        with open(p, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _media(self, p):
        if not p or not os.path.isfile(p) or not caminho_permitido(p):
            return self._erro("vídeo não encontrado ou fora das pastas permitidas", 404)
        tam = os.path.getsize(p)
        ctype = "video/mp4" if p.lower().endswith((".mp4", ".m4v")) else "application/octet-stream"
        if p.lower().endswith(".mov"):
            ctype = "video/quicktime"
        rng = self.headers.get("Range")
        ini, fim = 0, tam - 1
        status = 200
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                a, b = m.groups()
                if a:
                    ini = int(a)
                    fim = int(b) if b else tam - 1
                elif b:  # sufixo
                    ini = max(0, tam - int(b))
                fim = min(fim, tam - 1)
                if ini > fim or ini >= tam:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{tam}")
                    self.end_headers()
                    return
                status = 206
        n = fim - ini + 1
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(n))
        if status == 206:
            self.send_header("Content-Range", f"bytes {ini}-{fim}/{tam}")
        self.end_headers()
        try:
            with open(p, "rb") as f:
                f.seek(ini)
                resto = n
                while resto > 0:
                    chunk = f.read(min(1 << 20, resto))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    resto -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _sessao(self, video, slug, destino=""):
        if not video or not os.path.isfile(video):
            return self._erro("vídeo não encontrado", 404)
        if not caminho_permitido(video):
            return self._erro("vídeo fora das pastas permitidas", 403)
        vid = id_do_video(video)
        pasta = pasta_saida(video, slug, destino)
        os.makedirs(pasta, exist_ok=True)
        arq = os.path.join(pasta, f"revisao_{vid}.json")
        info = info_video(video)
        if os.path.exists(arq):
            with open(arq, encoding="utf-8") as f:
                estado = json.load(f)
        else:
            estado = {"id": vid, "video": video, "slug": slug, "decisao": None, "notas": "",
                      "comentarios": [], "enviado": None, "criado": agora(), "atualizado": None}
        estado.update({"video": video, "slug": slug, "destino": destino, "pasta": pasta, "fps": info["fps"],
                       "duracao": info["duracao"], "largura": info["largura"], "altura": info["altura"]})
        # o que mudou nesta versão, para o painel marcar na linha do tempo: [{"t": s, "fim": s, "texto": "..."}]
        estado["mudancas"] = []
        arq_m = os.path.join(pasta, "mudancas.json")
        if os.path.exists(arq_m):
            with open(arq_m, encoding="utf-8") as f:
                estado["mudancas"] = json.load(f)
        self._json(estado)

    # ---------- POST ----------
    def do_POST(self):
        path, _ = self._query()
        try:
            corpo = self._corpo_json()
        except Exception as e:  # noqa: BLE001
            return self._erro(f"JSON inválido: {e}")
        if path == "/api/salvar":
            return self._salvar(corpo)
        if path == "/api/still":
            return self._still(corpo)
        if path == "/api/editor":
            return self._editor_pedir(corpo)
        self._erro("não encontrado", 404)

    def _editor_estado(self, video, slug, destino=""):
        if not video or not caminho_permitido(video):
            return self._erro("vídeo inválido")
        try:
            with open(arquivo_editor(video, slug, destino), encoding="utf-8") as f:
                return self._json(json.load(f))
        except FileNotFoundError:
            return self._json({"estado": "nenhum"})

    def _editor_pedir(self, corpo):
        video, slug, destino = corpo.get("video") or "", corpo.get("slug") or "", corpo.get("destino") or ""
        if not video or not caminho_permitido(video):
            return self._erro("vídeo inválido")
        arq = arquivo_editor(video, slug, destino)
        with LOCK:
            try:
                with open(arq, encoding="utf-8") as f:
                    atual = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                atual = {"estado": "nenhum"}
            if atual.get("estado") in ("pedido", "preparando", "pronto"):
                return self._json(atual)  # já pedido: um clique a mais não acorda o Claude de novo
            atual = {"estado": "pedido", "pedido_em": agora(), "video": video, "slug": slug}
            os.makedirs(os.path.dirname(arq), exist_ok=True)
            with open(arq, "w", encoding="utf-8") as f:
                json.dump(atual, f, ensure_ascii=False, indent=1)
            evento("editor_pedido", video=video, slug=slug, estado=arq)
        self._json(atual)

    def _salvar(self, estado):
        video = estado.get("video") or ""
        if not video or not caminho_permitido(video):
            return self._erro("vídeo inválido")
        vid = id_do_video(video)
        pasta = pasta_saida(video, estado.get("slug") or "", estado.get("destino") or "")
        os.makedirs(pasta, exist_ok=True)
        estado["id"] = vid
        estado["pasta"] = pasta
        estado["atualizado"] = agora()
        try:
            with open(os.path.join(pasta, f"revisao_{vid}.json"), encoding="utf-8") as f:
                enviado_antes = json.load(f).get("enviado")
        except (FileNotFoundError, json.JSONDecodeError):
            enviado_antes = None
        with LOCK:
            tmp = os.path.join(pasta, f".revisao_{vid}.json.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(estado, f, ensure_ascii=False, indent=1)
            os.replace(tmp, os.path.join(pasta, f"revisao_{vid}.json"))
            escreve_markdown(estado, pasta)
            os.makedirs(os.path.join(EDIT_WORK, "_revisao"), exist_ok=True)
            with open(os.path.join(EDIT_WORK, "_revisao", "ultima.json"), "w", encoding="utf-8") as f:
                json.dump({"id": vid, "video": video, "slug": estado.get("slug") or "", "pasta": pasta,
                           "json": os.path.join(pasta, f"revisao_{vid}.json"),
                           "md": os.path.join(pasta, f"revisao_{vid}.md"),
                           "atualizado": estado["atualizado"], "enviado": estado.get("enviado")}, f,
                          ensure_ascii=False, indent=1)
            if estado.get("enviado") and estado.get("enviado") != enviado_antes:
                evento("revisao_enviada", video=video, slug=estado.get("slug") or "",
                       md=os.path.join(pasta, f"revisao_{vid}.md"), decisao=estado.get("decisao"))
        self._json({"ok": True, "atualizado": estado["atualizado"],
                    "md": os.path.join(pasta, f"revisao_{vid}.md")})

    def _still(self, corpo):
        video = corpo.get("video") or ""
        cid = re.sub(r"[^A-Za-z0-9_-]+", "", corpo.get("comentario") or "")
        data = corpo.get("dados") or ""
        if not video or not caminho_permitido(video) or not cid or "," not in data:
            return self._erro("still inválido")
        vid = id_do_video(video)
        pasta = pasta_saida(video, corpo.get("slug") or "", corpo.get("destino") or "")
        rel = os.path.join("stills", vid, f"{cid}.jpg")
        os.makedirs(os.path.dirname(os.path.join(pasta, rel)), exist_ok=True)
        with open(os.path.join(pasta, rel), "wb") as f:
            f.write(base64.b64decode(data.split(",", 1)[1]))
        self._json({"ok": True, "still": rel})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--saida", help="pasta onde o feedback é gravado (padrão: ~/EDIT_WORK)")
    ap.add_argument("--projetos", help="pasta extra para procurar vídeos no seletor")
    a = ap.parse_args()
    global EDIT_WORK, PROJETOS
    if a.saida:
        EDIT_WORK = os.path.abspath(os.path.expanduser(a.saida)); RAIZES_PERMITIDAS.append(EDIT_WORK)
    if a.projetos:
        PROJETOS = os.path.abspath(os.path.expanduser(a.projetos)); RAIZES_PERMITIDAS.append(PROJETOS)
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    srv.daemon_threads = True
    print(f"Revisão LA em http://localhost:{a.port}/  (saída em {EDIT_WORK}/<SLUG>/revisao/)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
