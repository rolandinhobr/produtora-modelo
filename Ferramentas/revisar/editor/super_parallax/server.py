"""Tiny local server: the web app, a JSON API, and the images of registered boards.

Only boards registered with `super-parallax board open` are served, and only the files they list.
Binds to 127.0.0.1. Exits by itself after SUPER_PARALLAX_IDLE_HOURS (default 6) without requests, but never while a
board or an edit session waits for the director (opened after its last sent round, within 14 days).
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import APP, DEFAULT_PORT, __version__, adapter, state_dir
from .board import spec as spec_mod
from .board.images import Cache
from .board.store import Board
from .edit import media as edit_media
from .edit.store import Session, TimelineError, last_snapshot, lost_moves, state
from .util import now_iso, write_json

WEB = Path(__file__).resolve().parent.parent / "web"
HOME = state_dir()
REGISTRY = HOME / "registry.json"
MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
        ".gif": "image/gif", ".avif": "image/avif", ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8", ".svg": "image/svg+xml",
        ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
        ".wav": "audio/wav", ".aac": "audio/aac", ".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".flac": "audio/flac",
        ".ogg": "audio/ogg", ".aif": "audio/aiff", ".aiff": "audio/aiff", ".mjs": "text/javascript; charset=utf-8",
        ".json": "application/json", ".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf"}
_last_request = time.time()
_names: dict = {}


def names() -> dict:
    """How the page names the two sides: $SUPER_PARALLAX_REVIEWER (else git user.name's first word)
    and $SUPER_PARALLAX_AGENT (else "Claude")."""
    if not _names:
        who = os.environ.get("SUPER_PARALLAX_REVIEWER")
        if not who:
            try:
                import subprocess
                who = subprocess.run(["git", "config", "--global", "user.name"], capture_output=True,
                                     text=True, timeout=2).stdout.strip().split(" ")[0]
            except Exception:
                who = ""
        _names.update(reviewer=who or "Reviewer", agent=os.environ.get("SUPER_PARALLAX_AGENT", "Claude"))
    return _names


# ---------------------------------------------------------------------- registry
def load_registry() -> dict:
    try:
        return json.loads(REGISTRY.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def register(board: Board, title: str) -> str:
    HOME.mkdir(parents=True, exist_ok=True)
    reg = load_registry()
    entry = reg.get(board.id, {"added": now_iso()})
    entry.update(kind="board", path=str(board.dir), title=title, seen=now_iso())
    reg[board.id] = entry
    write_json(REGISTRY, reg)
    return board.id


def forget(board: Board) -> bool:
    reg = load_registry()
    if reg.pop(board.id, None) is None:
        return False
    write_json(REGISTRY, reg)
    return True


def board_for(bid: str) -> Board | None:
    entry = load_registry().get(bid)
    return Board(entry["path"]) if entry and entry.get("kind", "board") == "board" else None


def register_edit(sess: Session, title: str) -> str:
    HOME.mkdir(parents=True, exist_ok=True)
    reg = load_registry()
    entry = reg.get(sess.id, {"added": now_iso()})
    entry.update(kind="edit", path=str(sess.timeline_path), title=title, seen=now_iso())
    reg[sess.id] = entry
    write_json(REGISTRY, reg)
    return sess.id


def edit_for(sid: str) -> Session | None:
    entry = load_registry().get(sid)
    return Session(entry["path"]) if entry and entry.get("kind") == "edit" else None


def awaiting_director(days: float = 14) -> bool:
    """Is a board or edit session waiting for the director? (opened after its last sent round, recently)"""
    import datetime
    cutoff = datetime.datetime.now().astimezone() - datetime.timedelta(days=days)
    for entry in load_registry().values():
        try:
            seen = datetime.datetime.fromisoformat(entry.get("seen", ""))
            if seen < cutoff:
                continue
            if entry.get("kind") == "edit":
                rounds = Session(entry["path"]).load()["rounds"]
            else:
                rounds = Board(entry["path"]).load()["rounds"]
            sent = [datetime.datetime.fromisoformat(r["sent"]) for r in rounds if r.get("sent")]
            if not sent or seen > max(sent):
                return True
        except Exception:
            continue
    return False


# ---------------------------------------------------------------------- payloads
def board_payload(board: Board) -> dict:
    spec = board.spec()
    idx = Cache(board.dir).prepare(list(spec["items"].values()))
    doc = board.load()
    rounds = doc["rounds"]
    last_items = set(rounds[-1]["items"]) if rounds else None
    sections = []
    for sec in spec["sections"]:
        items = []
        for it in sec["items"]:
            e = idx.get(it["id"], {})
            v = e.get("mtime", 0)
            long_edge = max(e.get("w") or 0, e.get("h") or 0)
            items.append({
                **{k: it[k] for k in ("id", "title", "artist", "date", "license", "source", "why", "tags")},
                "w": e.get("w") or 0, "h": e.get("h") or 0, "tw": e.get("tw") or 0, "th": e.get("th") or 0,
                "small": bool(long_edge and long_edge < spec["min_px"]),
                "new": last_items is not None and it["id"] not in last_items,
                "error": e.get("error"),
                "thumb": f"/img/{board.id}/thumb/{it['id']}?v={v}",
                "view": f"/img/{board.id}/view/{it['id']}?v={v}",
            })
        sections.append({k: sec[k] for k in ("id", "title", "line", "note")} | {"items": items})
    return {
        "id": board.id, "title": spec["title"], "about": spec["about"], "min_px": spec["min_px"],
        "folder": str(board.dir), "sections": sections, **names(),
        "state": state_payload(board, doc), "spec_rev": board.spec_mtime(), "version": __version__,
    }


def state_payload(board: Board, doc: dict) -> dict:
    return {"rev": doc.get("rev", 0),
            "ratings": {k: {"r": v.get("r"), "note": v.get("note")} for k, v in doc["ratings"].items()},
            "rounds": [{"n": r["n"], "sent": r["sent"], "message": r.get("message", ""), "read": r.get("read")}
                       for r in doc["rounds"]],
            "unsent": board.unsent_changes(doc), "waiting": bool(board.waiting())}


def edit_summary(sid: str, entry: dict) -> dict:
    sess = Session(entry["path"])
    out = {"id": sid, "kind": "edit", "path": entry["path"], "title": entry.get("title") or sess.dir.name,
           "exists": sess.timeline_path.exists(), "updated": entry.get("seen")}
    if out["exists"]:
        try:
            doc = sess.load()
            out.update(edits=len(state(doc)), rounds=sum(1 for r in doc["rounds"] if r.get("sent")),
                       updated=doc.get("updated") or entry.get("seen"))
        except (OSError, json.JSONDecodeError):
            pass
    return out


def resolved(sess: Session, tl: dict, cfg: dict | None = None) -> dict:
    """The timeline with every file path absolute, as the page asks for files by path; picture clips get `stage`, the
    URL of the project's frame page for their scene (served under /p/<id>/), when the project has one."""
    tl = json.loads(json.dumps(tl))
    if (tl.get("proxy") or {}).get("video"):
        tl["proxy"]["video"] = str(sess.path(tl["proxy"]["video"]))
    ref = tl.get("reference") or {}
    if ref.get("mix"):
        ref["mix"] = str(sess.path(ref["mix"]))
    for k, v in (ref.get("stems") or {}).items():
        ref["stems"][k] = str(sess.path(v))
    for tr in tl.get("tracks", []):
        for c in tr.get("clips", []):
            for k in ("src", "thumb"):
                if c.get(k):
                    c[k] = str(sess.path(c[k]))
            if tr.get("kind") == "picture" and c.get("src"):
                try:                                       # a new render of the shot gets a new URL
                    c["src_rev"] = int(Path(c["src"]).stat().st_mtime)
                except OSError:
                    pass
            for k, v in (c.get("versions") or {}).items():
                c["versions"][k] = str(sess.path(v))
            if tr.get("kind") == "picture" and c.get("scene") and cfg:
                url = adapter.stage_url(cfg, c["scene"], c.get("query", ""), prefix=f"/p/{sess.id}/")
                if url:
                    c["stage"] = url if url.startswith("/") else f"/p/{sess.id}/{url}"
    return tl


def project_cfg(sess: Session) -> dict:
    return adapter.load(sess.root) if (sess.root / adapter.CONFIG).exists() else {}


# What the editor page shows the director is in Brazilian Portuguese. The edit session's messages are written once, in
# English, for the CLI and the agent's digest; the page's routes pass them through tela() on the way out.
TELA = [
    (r"unknown edit session", "esta edição não está aberta no Editor"),
    (r"not found", "não encontrado"),
    (r"not a file of this timeline", "este arquivo não é da linha do tempo"),
    (r"no proxy video", "sem o vídeo do último render"),
    (r"no thumbnail", "sem miniatura"),
    (r"the page may only set or reset clips and tracks, and send",
     "a página só pode mudar ou desfazer clipes e faixas, e enviar"),
    (r"super-parallax: no timeline at (.+)", r"não há linha do tempo em \1"),
    (r"super-parallax: (.+) is not valid JSON: .*line (\d+) column (\d+).*", r"\1 não é um JSON válido (linha \2, coluna \3)"),
    (r"super-parallax: (.+) is not valid JSON: .*", r"\1 não é um JSON válido"),
    (r"super-parallax: (.+) is not a timeline \(schema (.+)\)", r"\1 não é uma linha do tempo (esquema \2)"),
    (r"a track without id/kind: (.+)", r"uma faixa sem id/kind: \1"),
    (r"track (.+): a clip without an id", r"faixa \1: um clipe sem id"),
    (r"clip id (.+) appears twice \(ids must be unique and stable\)",
     r"o id de clipe \1 aparece duas vezes (os ids precisam ser únicos e estáveis)"),
    (r"(.+): an audio clip needs src, from, to and at", r"\1: um clipe de áudio precisa de src, from, to e at"),
    (r"(.+): a picture clip needs start and end", r"\1: um clipe de imagem precisa de start e end"),
    (r"unknown op (.+); known: (.+)", r"operação desconhecida \1; as conhecidas: \2"),
    (r"unknown edit field (.+); known: (.+)", r"campo de edição desconhecido \1; os conhecidos: \2"),
    (r"query must be an object of scene query keys", "query precisa ser um objeto com chaves de query da cena"),
    (r"no clip (.+) in the timeline", r"não há clipe \1 na linha do tempo"),
    (r"no track (.+) in the timeline", r"não há faixa \1 na linha do tempo"),
    (r"(.+) cannot go after itself", r"\1 não pode ficar depois dele mesmo"),
    (r"split must be a list of source times", "a divisão precisa ser uma lista de tempos da mídia de origem"),
    (r"split times must not be negative", "os tempos da divisão não podem ser negativos"),
    (r"set_clips needs a list of items", "set_clips precisa de uma lista de itens"),
]


def tela(msg: str) -> str:
    for pat, pt in TELA:
        m = re.fullmatch(pat, msg, re.S)
        if m:
            return m.expand(pt)
    return msg


# ---------------------------------------------------------------- alternativas de um som
# A página pede ("Encontrar alternativas" num clipe de áudio): o pedido vira <timeline>/alternativas/<clipe>.json com
# estado "pedido". O vigia da revisão acorda a sessão do Claude, que busca nos bancos de áudio, baixa os candidatos em
# <timeline>/alternativas/<clipe>/ e grava o mesmo arquivo com estado "pronto" e a lista "candidatos". A página só lê.

def _alt_dir(sess: Session) -> Path:
    return sess.dir / "alternativas"


def alternativas(sess: Session) -> dict:
    out = {}
    for f in sorted(_alt_dir(sess).glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out[d.get("clip") or f.stem] = d
    return out


def pedir_alternativas(sess: Session, body: dict) -> dict:
    cid = str(body.get("clip") or "")
    clip = sess.clips().get(cid)
    if not clip or clip.get("kind") != "audio":
        raise ValueError("alternativas só para clipes de áudio da linha do tempo")
    arq = _alt_dir(sess) / (re.sub(r"[^A-Za-z0-9_.-]+", "_", cid) + ".json")
    atual = {}
    if arq.exists():
        try:
            atual = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            atual = {}
    if atual.get("estado") in ("pedido", "buscando"):
        return atual                      # já pedido: um clique a mais não acorda o Claude de novo
    if atual.get("estado") == "pronto" and not body.get("mais"):
        return atual
    pedido = {"clip": cid, "estado": "pedido", "pedido_em": now_iso(), "faixa": clip.get("track"),
              "label": clip.get("label"), "src": str(sess.path(clip.get("src"))) if clip.get("src") else None,
              "from": clip.get("from"), "to": clip.get("to"), "timeline": str(sess.timeline_path),
              "mais": bool(body.get("mais")), "candidatos": atual.get("candidatos", [])}
    _alt_dir(sess).mkdir(parents=True, exist_ok=True)
    write_json(arq, pedido)
    return pedido


def edit_payload(sess: Session) -> dict:
    cfg = project_cfg(sess)
    tl = resolved(sess, sess.timeline(), cfg)
    doc = sess.load()
    if cfg.get("mix") and "mix" not in edit_media.RUNNER.status(sess.id):     # the exact mix of the plan as it is
        edit_media.RUNNER.request(sess.id, sess.root, cfg, sess.timeline_path, delay=0, plan=False)
    return {"id": sess.id, "title": tl.get("title") or sess.dir.name, "timeline": tl, "tl_rev": sess.timeline_mtime(),
            "edits": {"clips": doc["clips"], "tracks": doc.get("tracks", {}), "rev": doc.get("rev", 0),
                      "unsent": sess.unsent(doc), "sent": last_snapshot(doc),
                      "rounds": [{"n": r["n"], "sent": r.get("sent"), "message": r.get("message", ""),
                                  "read": r.get("read")} for r in doc["rounds"]]},
            "has_plan": bool(cfg.get("plan")), "has_mix": bool(cfg.get("mix")), "has_stage": bool(cfg.get("stage")),
            "auto_render": bool(adapter.render_command(cfg, "src")) and cfg.get("auto_render", True),
            "can_inspect": bool(cfg.get("describe")), "frame": cfg.get("frame") or tl.get("frame") or [1920, 1080],
            "plan": edit_media.RUNNER.status(sess.id), "problems": [tela(p) for p in sess.problems(tl)] + [
                f"{cid} foi movido para depois de {tgt}, que não existe mais na linha do tempo: o movimento não foi aplicado"
                for cid, tgt in lost_moves(doc["clips"], sess.known_ids(tl))],
            "folder": str(sess.dir),
            "timeline_path": str(sess.timeline_path), **names(), "version": __version__}


def allowed_files(sess: Session) -> set:
    tl = resolved(sess, sess.timeline())
    files = set()
    proxy = tl.get("proxy") or {}
    if proxy.get("video"):
        files.add(Path(proxy["video"]))
    ref = tl.get("reference") or {}
    files |= {Path(p) for p in [ref.get("mix"), *(ref.get("stems") or {}).values()] if p}
    for tr in tl.get("tracks", []):
        for c in tr.get("clips", []):
            for k in ("src", "thumb"):
                if c.get(k):
                    files.add(Path(c[k]))
            files |= {Path(p) for p in (c.get("versions") or {}).values()}
    return {f.resolve() for f in files if f}


def summary(bid: str, entry: dict) -> dict:
    if entry.get("kind") == "edit":
        return edit_summary(bid, entry)
    b = Board(entry["path"])
    out = {"id": bid, "path": entry["path"], "title": entry.get("title") or Path(entry["path"]).name,
           "exists": b.spec_path.exists()}
    if out["exists"]:
        try:
            spec, doc = b.spec(), b.load()
        except (spec_mod.SpecError, OSError, json.JSONDecodeError):
            return out
        rated = sum(1 for i in spec["items"] if (doc["ratings"].get(i) or {}).get("r"))
        out.update(title=spec["title"], items=len(spec["items"]), rated=rated, rounds=len(doc["rounds"]),
                   updated=doc.get("updated") or entry.get("seen"), waiting=bool(b.waiting()))
    return out


# ---------------------------------------------------------------------- handler
class Handler(BaseHTTPRequestHandler):
    server_version = f"{APP}/{__version__}"

    def log_message(self, fmt, *args):
        if os.environ.get("SUPER_PARALLAX_DEBUG"):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status, msg):
        self._json({"error": msg}, status)

    def _file(self, path: Path, cache: str = "no-cache"):
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", MIME.get(path.suffix.lower(), "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _stream(self, path: Path, ctype: str | None = None):
        """A file with HTTP Range support (video and audio seek with it)."""
        size = path.stat().st_size
        start, end, status = 0, size - 1, 200
        m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if m:
            if m.group(1):
                start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), size - 1)
            elif m.group(2):
                start = max(0, size - int(m.group(2)))
            if start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = 206
        self.send_response(status)
        self.send_header("Content-Type", ctype or MIME.get(path.suffix.lower(), "application/octet-stream"))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "private, max-age=600")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with open(path, "rb") as f:
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        global _last_request
        _last_request = time.time()
        path = unquote(urlparse(self.path).path)
        try:
            if path in ("/", "/index.html"):
                return self._file(WEB / "index.html")
            if path.startswith("/static/"):
                f = (WEB / path[len("/static/"):]).resolve()
                if WEB not in f.parents or not f.is_file():
                    return self._error(404, "not found")
                return self._file(f)
            if re.match(r"^/e/[0-9a-f]{12}$", path):
                return self._file(WEB / "edit.html")
            m = re.match(r"^/p/([0-9a-f]{12})/(.+)$", path)
            if m:
                return self._project_file(m.group(1), m.group(2))
            if path.startswith("/sp/"):                     # the engine itself, for the live stage
                f = (adapter.STAGE_DIR / path[4:]).resolve()
                if adapter.STAGE_DIR.resolve() not in f.parents or "node_modules" in f.parts or not f.is_file():
                    return self._error(404, "not found")
                return self._file(f)
            m = re.match(r"^/api/edit/([0-9a-f]{12})(/rev|/peaks|/thumb|/file|/alternativas)?$", path)
            if m:
                return self._edit_get(m.group(1), m.group(2))
            if path == "/api/ping":
                return self._json({"app": APP, "version": __version__, "pid": os.getpid(), **names()})
            if path == "/api/list":
                items = [summary(k, v) for k, v in load_registry().items()]
                items.sort(key=lambda x: x.get("updated") or "", reverse=True)
                return self._json({"items": items, **names()})
            m = re.match(r"^/api/board/([0-9a-f]{12})(/rev)?$", path)
            if m:
                b = board_for(m.group(1))
                if not b or not b.spec_path.exists():
                    return self._error(404, "unknown board")
                if m.group(2):
                    doc = b.load()
                    return self._json({"rev": doc.get("rev", 0), "spec_rev": b.spec_mtime(),
                                       "waiting": bool(b.waiting()), "unsent": b.unsent_changes(doc)})
                try:
                    return self._json(board_payload(b))
                except spec_mod.SpecError as e:
                    return self._json({"error": "board.json has problems", "problems": e.errors}, 422)
            m = re.match(r"^/img/([0-9a-f]{12})/(thumb|view)/([A-Za-z0-9_.\-]+)$", path)
            if m:
                b = board_for(m.group(1))
                if not b:
                    return self._error(404, "unknown board")
                item = b.spec()["items"].get(m.group(3))
                if not item:
                    return self._error(404, "unknown item")
                cache = Cache(b.dir)
                e = cache.prepare([item]).get(item["id"], {})
                rel = e.get(m.group(2)) if m.group(2) == "thumb" else (e.get("view") or None)
                f = (cache.dir / rel) if rel else Path(item["path"])
                if not f.exists():
                    return self._error(404, "image missing")
                return self._file(f, cache="private, max-age=86400")
            return self._error(404, "not found")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # keep the server alive
            return self._error(500, f"{type(e).__name__}: {e}")

    def _project_file(self, sid: str, rel: str):
        """The project's own files, for its frame page (the live stage): only under the project root, no dot-files,
        and only for a registered edit session whose project names a `stage`."""
        sess = edit_for(sid)
        if not sess or not project_cfg(sess).get("stage"):
            return self._error(404, "no stage for this session")
        root = sess.root.resolve()
        f = (root / rel).resolve()
        if root not in f.parents or any(part.startswith(".") for part in f.relative_to(root).parts) or not f.is_file():
            return self._error(404, "not found")
        if f.suffix.lower() in (".html", ".js", ".mjs", ".css", ".json"):
            return self._file(f)                       # no-cache: the agent edits scenes while the page is open
        return self._stream(f)

    def _edit_get(self, sid: str, what: str | None):
        from urllib.parse import parse_qs
        sess = edit_for(sid)
        if not sess:
            return self._error(404, tela("unknown edit session"))
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        try:
            if not what:
                return self._json(edit_payload(sess))
            if what == "/rev":
                doc = sess.load()
                return self._json({"rev": doc.get("rev", 0), "tl_rev": sess.timeline_mtime(),
                                   "plan": edit_media.RUNNER.status(sid), "unsent": sess.unsent(doc)})
            if what in ("/file", "/peaks"):
                f = Path(q.get("p", "")).resolve()
                ours = [(sess.root / ".superparallax" / d).resolve() for d in ("layers", "edit-cache/mix")]
                ours.append((sess.dir / "alternativas").resolve())  # sons que a busca de alternativas baixou
                if (f not in allowed_files(sess) and not any(d in f.parents for d in ours)) or not f.exists():
                    return self._error(404, tela("not a file of this timeline"))
                if what == "/peaks":
                    return self._json(edit_media.peaks(sess.root, f))
                return self._stream(f)
            if what == "/alternativas":
                return self._json({"alternativas": alternativas(sess)})
            if what == "/thumb":
                if q.get("p"):                       # a frame of one shot's own render (shots that moved from where the proxy has them)
                    f = Path(q["p"]).resolve()
                    if f not in allowed_files(sess) or not f.exists():
                        return self._error(404, tela("not a file of this timeline"))
                else:
                    proxy = (sess.timeline().get("proxy") or {}).get("video")
                    f = sess.path(proxy) if proxy else None
                if not f or not f.exists():
                    return self._error(404, tela("no proxy video"))
                th = edit_media.thumb(sess.root, f, float(q.get("t", 0)), int(q.get("h", 90)))
                return self._file(th, cache="private, max-age=86400") if th else self._error(404, tela("no thumbnail"))
        except TimelineError as e:
            return self._json({"error": tela(str(e))}, 422)
        except (BrokenPipeError, ConnectionResetError):
            raise
        except Exception as e:
            return self._error(500, f"erro interno: {type(e).__name__}: {e}")

    def _edit_post(self, sid: str, what: str, body: dict):
        sess = edit_for(sid)
        if not sess:
            return self._error(404, tela("unknown edit session"))
        try:
            return self._edit_op(sid, sess, what, body)
        except TimelineError as e:
            return self._json({"error": tela(str(e))}, 422)
        except (ValueError, KeyError) as e:
            return self._error(400, tela(str(e).strip("'\"")))
        except Exception as e:
            return self._error(500, f"erro interno: {type(e).__name__}: {e}")

    def _edit_op(self, sid: str, sess: Session, what: str, body: dict):
        if what == "/op":
            if body.get("op") not in ("set_clip", "set_clips", "reset_clip", "set_track", "send"):
                return self._error(400, tela("the page may only set or reset clips and tracks, and send"))
            if body["op"] == "send":
                body["by"] = names()["reviewer"]
            doc, result = sess.apply(body)
            planned = False
            if body["op"] != "send" and (sess.root / adapter.CONFIG).exists():
                planned = edit_media.RUNNER.request(sid, sess.root, adapter.load(sess.root), sess.timeline_path)
            return self._json({"result": result, "rev": doc["rev"], "clips": doc["clips"], "tracks": doc["tracks"],
                               "planned": planned, "unsent": sess.unsent(doc)})
        if what == "/alternativas":
            return self._json(pedir_alternativas(sess, body))
        if what == "/layers":
            from .layers.inspect import run
            out, text, sheet = run(body["scene"], body.get("query") or "", project=str(sess.root))
            return self._json({"digest": text, "sheet": str(sheet), "folder": str(out)})
        return self._error(404, tela("not found"))

    def do_POST(self):
        global _last_request
        _last_request = time.time()
        path = urlparse(self.path).path
        try:
            m = re.match(r"^/api/edit/([0-9a-f]{12})(/op|/layers|/alternativas)$", path)
            if m:
                n = int(self.headers.get("Content-Length") or 0)
                return self._edit_post(m.group(1), m.group(2), json.loads(self.rfile.read(n) if n else b"{}"))
            m = re.match(r"^/api/board/([0-9a-f]{12})/op$", path)
            if m:
                b = board_for(m.group(1))
                if not b or not b.spec_path.exists():
                    return self._error(404, "unknown board")
                n = int(self.headers.get("Content-Length") or 0)
                op = json.loads(self.rfile.read(n) if n else b"{}")
                if op.get("op") not in ("rate", "note", "send"):
                    return self._error(400, "the page may only rate, note and send")
                if op["op"] == "send":
                    op["by"] = names()["reviewer"]
                doc, result = b.apply(op)
                return self._json({"state": state_payload(b, doc), "result": result})
            return self._error(404, "not found")
        except (ValueError, KeyError) as e:
            return self._error(400, str(e).strip("'\""))
        except Exception as e:
            return self._error(500, f"{type(e).__name__}: {e}")


def serve(port: int = DEFAULT_PORT, idle_hours: float | None = None) -> None:
    idle = float(os.environ.get("SUPER_PARALLAX_IDLE_HOURS", idle_hours or 6)) * 3600
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.daemon_threads = True

    def watchdog():
        while True:
            time.sleep(60)
            if time.time() - _last_request > idle and not awaiting_director():
                httpd.shutdown()
                return

    threading.Thread(target=watchdog, daemon=True).start()
    print(f"{APP} {__version__} on http://127.0.0.1:{port}/", flush=True)
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
