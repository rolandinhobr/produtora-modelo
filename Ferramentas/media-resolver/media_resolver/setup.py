"""Local setup only; Stremio authentication happens on its official link page."""
import base64
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
import threading
from urllib.parse import unquote, urlencode, urlsplit, urlunsplit
from .config import Config
from .net import HTTP, checked_url
from .torbox import TorBox
from .util import ResolverError, digest, clean_label, utc


def embedded_torbox_key(url):
    """Recognize explicit TorBox fields in JSON addon config, never guess opaque tokens."""
    def walk(obj, provider=""):
        if isinstance(obj, dict):
            provider = str(obj.get("provider", obj.get("service", obj.get("id", provider)))).lower()
            for k, v in obj.items():
                key = k.lower().replace("_", "").replace("-", "")
                if isinstance(v, str) and (("torbox" in key and ("key" in key or "token" in key)) or
                      (provider in ("torbox", "tb") and key in ("apikey", "token", "key"))):
                    return v
                found = walk(v, "torbox" if key == "torbox" else provider)
                if found:
                    return found
        elif isinstance(obj, list):
            for item in obj:
                found = walk(item, provider)
                if found:
                    return found
        return None
    for segment in urlsplit(url).path.split("/"):
        segment = unquote(segment)
        trials = [segment]
        try:
            trials.append(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)).decode())
        except (ValueError, UnicodeError):
            pass
        for raw in trials:
            try:
                found = walk(json.loads(raw))
                if found:
                    return found
            except (ValueError, TypeError):
                pass
    return None


def stremio_result(data, failure):
    """Unwrap a Stremio API reply; an error or a null result becomes a readable ResolverError."""
    if not isinstance(data, dict):
        raise ResolverError(failure)
    result = data.get("result", data)
    if data.get("error") or not isinstance(result, dict):
        message = (data.get("error") or {}).get("message") if isinstance(data.get("error"), dict) else None
        raise ResolverError(failure + (" (Stremio: %s)" % clean_label(message) if message else ""))
    return result


def import_addons(config, payload):
    addons = payload if isinstance(payload, list) else payload.get("addons", payload.get("result", {}).get("addons", []))
    if not isinstance(addons, list) or not addons:
        raise ResolverError("Exportação não contém addons do Stremio.")
    sources, discovered, skipped = [], None, []
    for addon in addons:
        url = addon.get("transportUrl", addon.get("manifest_url", ""))
        try:
            checked_url(url)
        except ResolverError:
            skipped.append({"name": clean_label(addon.get("manifest", {}).get("name", "addon")), "reason": "Endpoint sem HTTPS"})
            continue
        parts = urlsplit(url)
        path = parts.path.rstrip("/")
        if not path.endswith("/manifest.json"):
            path += "/manifest.json"
        url = urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))
        manifest = addon.get("manifest", {})
        sources.append({"id": "stremio-" + digest(url)[:20], "type": "stremio",
                        "name": clean_label(manifest.get("name", "Stremio addon")),
                        "manifest_url": url, "manifest": manifest,
                        "authorized": True, "enabled": True,
                        "authorization": "Configuração Stremio autorizada pelo usuário para seu fluxo editorial",
                        "imported_at": utc()})
        discovered = discovered or embedded_torbox_key(url)
    def update(data):
        existing = {s["id"]: s for s in data["sources"]}
        for source in sources:
            old = existing.get(source["id"], {})
            for field in ("enabled", "authorized", "authorization", "allowed_ids"):
                if field in old:
                    source[field] = old[field]
            existing[source["id"]] = source
        data["sources"] = list(existing.values())
        if discovered and not data.get("torbox_api_key"):
            data["torbox_api_key"] = discovered
    config.update(update)
    return {"imported": len(sources), "skipped": skipped, "torbox_key_available": bool(config.torbox_key())}


def status(config):
    return {"sources": [{"name": s.get("name", s["id"]), "id": s["id"],
                          "enabled": s.get("enabled", True), "authorized": s.get("authorized", False)}
                         for s in config.data["sources"]],
            "torbox_key_available": bool(config.torbox_key()), "cache_root": str(config.cache_root),
            "ttl_days": config.data["ttl_days"]}


PAGE = '''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Media Resolver · Conexões</title>
<style>[hidden]{display:none!important}body{background:#12151b;color:#eff2f7;font:17px system-ui;margin:0}main{max-width:780px;margin:48px auto;padding:0 24px}h1{font-size:38px}h2{font-size:23px}p{color:#bfc9d8;line-height:1.6}section{border:1px solid #364153;border-radius:16px;padding:24px;margin:20px 0}button,a.action{background:#b9f484;color:#15240e;border:0;padding:13px 19px;border-radius:9px;font-size:16px;cursor:pointer;text-decoration:none;display:inline-block}input,textarea{box-sizing:border-box;width:100%;background:#1b2330;color:white;border:1px solid #56647a;border-radius:8px;padding:12px;margin:12px 0;font:inherit}#message{white-space:pre-wrap;line-height:1.6}a{color:#b9f484}.muted{font-size:14px;color:#a1aebe}label{display:block}</style>
<main><p>FLUXO EDITORIAL · SERVIÇO LOCAL</p><h1>Media Resolver</h1><p>Um episódio no buffer. Só o trecho na pasta do projeto.</p>
<section><h2>1. Conectar Stremio</h2><p>Faça login no site oficial pelo vínculo abaixo. A configuração dos seus addons será importada para este Mac.</p><button id="connect">Criar vínculo com Stremio</button><p id="pair"></p><button id="finish" hidden>Já conectei · importar addons</button></section>
<section><h2>2. Conectar TorBox</h2><p>A chave será aproveitada da configuração do addon quando possível. Caso necessário, copie sua API key no <a href="https://torbox.app/settings" target="_blank" rel="noreferrer">painel oficial do TorBox</a> e cole aqui.</p><label for="key">Chave da API TorBox</label><input id="key" type="password" autocomplete="off" placeholder="Cole a chave apenas aqui"><button id="save">Verificar e salvar chave</button><button id="check">Testar conexão atual</button><p class="muted">Credenciais ficam em arquivo privado neste Mac; as senhas de login não são armazenadas pelo serviço.</p></section>
<section><h2>Configuração e fontes</h2><div id="state"></div><details><summary>Importar configuração exportada do Stremio</summary><label for="export">JSON dos addons autorizados</label><textarea id="export" rows="5" spellcheck="false"></textarea><button id="import">Importar addons</button></details><p class="muted">O serviço consulta apenas as fontes habilitadas. Use conteúdo e fontes cujo acesso esteja autorizado.</p></section><div role="status" id="message">Pronto para conectar.</div></main>
<script>const csrf=__CSRF__;async function call(path,data={}){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Setup-Token':csrf},body:JSON.stringify(data)});const v=await r.json();if(!r.ok)throw Error(v.error);return v}const msg=document.querySelector('#message');async function refresh(){const v=await call('/api/status');const e=document.querySelector('#state');e.replaceChildren();for(const text of ['Buffer: '+v.cache_root,'Retenção: '+v.ttl_days+' dias após o último uso','TorBox: '+(v.torbox_key_available?'chave configurada':'aguardando conexão'),...v.sources.map(s=>s.name+' · '+(s.enabled&&s.authorized?'habilitado':'desabilitado'))]){const p=document.createElement('p');p.textContent=text;e.append(p)}}async function task(fn){try{msg.textContent='Processando…';await fn();await refresh()}catch(e){msg.textContent=e.message}}
document.querySelector('#connect').onclick=()=>task(async()=>{const v=await call('/api/stremio/start');const a=document.createElement('a');a.href=v.link;a.target='_blank';a.rel='noreferrer';a.className='action';a.textContent='Abrir login oficial do Stremio';document.querySelector('#pair').replaceChildren(a);document.querySelector('#finish').hidden=false;msg.textContent='Conecte no site oficial e depois clique em importar addons.'});document.querySelector('#finish').onclick=()=>task(async()=>{const v=await call('/api/stremio/finish');msg.textContent=v.imported+' addons importados.'});document.querySelector('#save').onclick=()=>task(async()=>{const e=document.querySelector('#key');await call('/api/torbox',{key:e.value});e.value='';msg.textContent='TorBox conectado e verificado.'});document.querySelector('#check').onclick=()=>task(async()=>{await call('/api/torbox/check');msg.textContent='Conexão TorBox verificada.'});document.querySelector('#import').onclick=()=>task(async()=>{const e=document.querySelector('#export');const v=await call('/api/import',JSON.parse(e.value));e.value='';msg.textContent=v.imported+' addons importados.'});refresh().catch(e=>msg.textContent=e.message);</script></html>'''


def serve(config_path=None, port=17844):
    cfg = Config(config_path).initialize()
    csrf = secrets.token_urlsafe(32)
    state = {"code": None}
    http = HTTP()
    mutation = threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Never record URLs, form bodies, keys or pairing data.

        def reply(self, value, code=200, html=False):
            body = value.encode() if html else json.dumps(value, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8" if html else "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def valid_host(self):
            return self.headers.get("Host") in ("127.0.0.1:%d" % port, "localhost:%d" % port)

        def do_GET(self):
            if self.path == "/" and self.valid_host():
                self.reply(PAGE.replace("__CSRF__", json.dumps(csrf)), html=True)
            else:
                self.reply({"error": "Não encontrado."}, 404)

        def do_POST(self):
            origin = self.headers.get("Origin")
            if (not self.valid_host() or (origin and origin not in ("http://127.0.0.1:%d" % port, "http://localhost:%d" % port))
                    or not hmac.compare_digest(self.headers.get("X-Setup-Token", ""), csrf)):
                self.reply({"error": "Requisição local não autorizada."}, 403)
                return
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 2*1024*1024:
                    raise ResolverError("Tamanho da solicitação inválido.")
                payload = json.loads(self.rfile.read(length))
                with mutation:
                    config = Config(cfg.path)
                    if self.path == "/api/status":
                        result = status(config)
                    elif self.path == "/api/stremio/start":
                        data = http.json("https://link.stremio.com/api/create?type=Create")
                        data = data.get("result", data)
                        state["code"] = data["code"]
                        link = data["link"]
                        if urlsplit(link).hostname != "link.stremio.com" or urlsplit(link).scheme != "https":
                            raise ResolverError("Link de autenticação inesperado.")
                        result = {"link": link}
                    elif self.path == "/api/stremio/finish":
                        if not state["code"]:
                            raise ResolverError("Crie primeiro o vínculo do Stremio.")
                        data = http.json("https://link.stremio.com/api/read?" + urlencode({"type": "Read", "code": state["code"]}))
                        data = stremio_result(data, "Vínculo ainda não concluído ou vencido. Termine o login no "
                                              "link mais recente ou clique em \"Criar vínculo com Stremio\" de novo.")
                        auth = data.get("authKey") or (data.get("data") or {}).get("authKey")
                        if not auth:
                            raise ResolverError("Vínculo ainda não concluído ou expirado; abra o site oficial e conecte.")
                        data = http.json("https://api.strem.io/api/addonCollectionGet",
                                         {"type": "AddonCollectionGet", "authKey": auth, "update": True})
                        result = import_addons(config, stremio_result(data, "O Stremio não devolveu a lista de addons."))
                        state["code"] = None
                    elif self.path == "/api/torbox":
                        key = payload.get("key", "").strip()
                        if not key:
                            raise ResolverError("Informe a chave da API TorBox.")
                        TorBox(key).check_connection()
                        config.update(lambda data: data.update(torbox_api_key=key))
                        result = {"connected": True}
                    elif self.path == "/api/torbox/check":
                        TorBox(config.torbox_key()).check_connection()
                        result = {"connected": True}
                    elif self.path == "/api/import":
                        result = import_addons(config, payload)
                    else:
                        self.reply({"error": "Não encontrado."}, 404)
                        return
                self.reply(result)
            except ResolverError as e:
                self.reply({"error": str(e)}, 400)
            except Exception:
                self.reply({"error": "Resposta inválida ou serviço indisponível; nenhum segredo foi exibido."}, 400)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("Configuração local: http://127.0.0.1:%d" % port, flush=True)
    server.serve_forever()
